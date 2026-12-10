"""Pruebas de la narrativa V2. No requieren una API key ni consultas SQL reales."""
import json
import sys
from types import SimpleNamespace
from unittest.mock import Mock, MagicMock

import pytest
from app.services import incident_report_ai_service as svc
from app.services import incident_consolidated_ai_provider as proveedor


def test_alertas_categoria_segura_y_no_envio_de_nombres():
    datos = SimpleNamespace(porcentajes=SimpleNamespace(
        total_general=1000, limite=5, descripciones=[
            SimpleNamespace(descripcion='ALERTA Sesiones Alto Tiempo Ejecución HOST_PRIVADO', cantidad=100, porcentaje=10),
            SimpleNamespace(descripcion='ALERTA Sesiones Alto Tiempo Ejecucion HOST_PRIVADO', cantidad=90, porcentaje=9),
            SimpleNamespace(descripcion='JVM Deadlocked Threads HOST_PRIVADO', cantidad=80, porcentaje=8),
            SimpleNamespace(descripcion='ALERTA BLOQUEO HOST_PRIVADO A', cantidad=70, porcentaje=7),
            SimpleNamespace(descripcion='ALERTA BLOQUEO HOST_PRIVADO B', cantidad=60, porcentaje=6),
        ]))
    solicitud = SimpleNamespace(reporte='R04', filtros=SimpleNamespace(proyecto=None))
    hechos, contexto = svc._evidencias(solicitud, datos)
    assert 'HOST_PRIVADO' not in json.dumps(contexto)
    assert 'HOST_PRIVADO' in hechos[0][0]
    categorias = {x['categoria']: x['cantidad'] for x in contexto['detalle_analitico']['categorias_visibles']}
    assert categorias == {'Sesiones de alto tiempo de ejecución':190, 'Interbloqueo de hilos JVM':80, 'Bloqueos':130}
    assert contexto['detalle_analitico']['persistencia_evaluada'] is False
    assert 'máximo compartido' not in hechos[0][0]


def test_hilos_sin_jvm_no_inventa_tecnologia():
    assert svc._categoria_alerta('Deadlocked Threads') == 'Interbloqueo de hilos'
    assert svc._categoria_alerta('HOST_PRIVADO') == 'Descripción sin categoría técnica reconocida'


def test_hallazgo_sin_complemento_y_no_repite():
    hechos = [('Hecho local.', {'id':'H1'}), ('Otro hecho local.', {'id':'H2'})]
    obj = {'hallazgos':[{'id':'H1','texto':''},{'id':'H2','texto':''}],
           'conclusion':'El volumen observado presenta fluctuaciones.',
           'recomendaciones':['Comparar las categorías entre los meses observados.']}
    h,_,_ = svc._validar_narrativa(obj, hechos, {'numero_recomendaciones':1})
    assert h == ['Hecho local.', 'Otro hecho local.']
    for x in obj['hallazgos']:
        x['texto'] = 'Conviene contrastar la distribución observada.'
    h,_,_ = svc._validar_narrativa(obj, hechos, {'numero_recomendaciones':1})
    assert h[0].endswith(obj['hallazgos'][0]['texto']) and h[1] == hechos[1][0]


@pytest.mark.parametrize('texto', ['El aumento superó el promedio de variación.',
    'El volumen sugiere un uso limitado de recursos.',
    'No se ha evidenciado persistencia en el ranking.'])
def test_rechaza_frases_no_sustentadas(texto):
    with pytest.raises(ValueError, match='NARRATIVA_IA_NO_SUSTENTADA'):
        svc._texto_validado(texto, 15, 310)


def test_prompts_diferenciados():
    instrucciones = [svc._instrucciones_reporte(r) for r in ('R01','R02','R03','R04')]
    assert len(set(instrucciones)) == 4
    assert all('texto vacío' in i and 'no instrucciones' in i for i in instrucciones)


@pytest.mark.parametrize('modelo,timeout,tokens,es_luna', [
    ('gpt-5.6-luna',40.0,2500,True), ('gpt-4o-mini',20.0,1400,False)])
def test_configuracion_modelo(monkeypatch,modelo,timeout,tokens,es_luna):
    monkeypatch.setenv('OPENAI_API_KEY','clave-simulada')
    monkeypatch.setenv('OPENAI_MODEL_INCIDENTES',modelo)
    cliente = MagicMock()
    cliente.__enter__.return_value = cliente
    cliente.responses.create.return_value = SimpleNamespace(status='completed',output=[],output_text='{}')
    OpenAI = Mock(return_value=cliente)
    monkeypatch.setitem(sys.modules,'openai',SimpleNamespace(OpenAI=OpenAI))
    objeto,modelo_devuelto = proveedor.solicitar_json_reporte({},'instrucciones',{})
    assert objeto == {} and modelo_devuelto == modelo
    OpenAI.assert_called_once_with(api_key='clave-simulada',timeout=timeout,max_retries=0)
    args = cliente.responses.create.call_args.kwargs
    assert args['max_output_tokens']==tokens and args['store'] is False
    assert args.get('reasoning') == ({'effort':'low'} if es_luna else None)
