from copy import deepcopy
from unittest.mock import Mock

import pytest
from pydantic import TypeAdapter

from app.schemas.incident_report_ai_schema import ReporteEjecutivoIAIn, DisponibilidadReporte
from app.services import incident_report_ai_service as svc

ADAPTER = TypeAdapter(ReporteEjecutivoIAIn)
F = {'desde':'2026-01-01','hasta':'2026-02-28','grupo_resolutor':'BASE DE DATOS Y EBS'}
D = {'fecha_min':'2026-01-01','fecha_max':'2026-02-28'}
V = [{'anio':2026,'mes':1,'periodo':'ENE-26','tickets':10},{'anio':2026,'mes':2,'periodo':'FEB-26','tickets':20}]
K = {'total_tickets':30,'total_proyectos':1,'alta_criticidad':0,'porcentaje_alta_criticidad':0}
TOP = {'periodos':[{'anio':v['anio'],'mes':v['mes'],'periodo':v['periodo']} for v in V],
       'proyectos':[{'proyecto':'PROYECTO PRIVADO','total_tickets':30,'mensual':[{'periodo':v['periodo'],'tickets':v['tickets']} for v in V]}]}
A = {'total_general':30,'limite':5,'descripciones':[{'descripcion':'servidor-privado','cantidad':20,'porcentaje':66.67},{'descripcion':'Sin especificar','cantidad':10,'porcentaje':33.33}]}


def solicitud(reporte):
    f = dict(F)
    if reporte == 'R01': d = {'volumen':V,'disponibilidad':D}
    elif reporte == 'R02': d = {'kpis':K,'proyectos':[{'proyecto':'PROYECTO PRIVADO','cantidad':30}],'top':TOP,'volumen':V,'disponibilidad':D}
    elif reporte == 'R03':
        f['proyecto']='PROYECTO PRIVADO'; d={'kpis':K,'top':TOP,'disponibilidad':D}
    else: d={'porcentajes':A}
    return ADAPTER.validate_python(deepcopy({'reporte':reporte,'filtros':f,'datos':d}))


@pytest.fixture
def fuentes(monkeypatch):
    monkeypatch.setattr(svc,'_disponibilidad',lambda db:DisponibilidadReporte.model_validate(D))
    monkeypatch.setattr(svc.base,'obtener_volumen_mensual',lambda db,f:deepcopy(V))
    monkeypatch.setattr(svc.base,'obtener_kpis',lambda db,f:deepcopy(K))
    monkeypatch.setattr(svc.base,'obtener_proyectos',lambda db,f:[{'proyecto':'PROYECTO PRIVADO','cantidad':30}])
    monkeypatch.setattr(svc.base,'obtener_top_proyectos',lambda db,f:deepcopy(TOP))
    monkeypatch.setattr(svc.base,'obtener_incidentes_porcentajes',lambda db,f,limite:deepcopy(A))


def respuesta(contexto,*args):
    assert 'PROYECTO PRIVADO' not in str(contexto) and 'servidor-privado' not in str(contexto)
    r=['Revisar los registros del período.','Contrastar los datos disponibles.','Documentar el seguimiento operativo.']
    return {'hallazgos':[{'id':h['id'],'texto':'Conviene revisar el comportamiento observado.'} for h in contexto['evidencias']],
            'conclusion':'El volumen observado requiere seguimiento contextual.',
            'recomendaciones':r[:contexto['numero_recomendaciones']]},'modelo-simulado'


@pytest.mark.parametrize('reporte',['R01','R02','R03','R04'])
def test_ia_valida(reporte,fuentes,monkeypatch):
    monkeypatch.setattr(svc.proveedor,'solicitar_json_reporte',respuesta)
    out=svc.generar_reporte_ejecutivo_ia(Mock(),solicitud(reporte))
    assert out.origen=='ia' and out.reporte==reporte
    assert len(out.recomendaciones)==(1 if reporte=='R01' else 3)


def test_credencial_ausente(fuentes,monkeypatch):
    monkeypatch.delenv('OPENAI_API_KEY',raising=False)
    with pytest.raises(svc.ReporteIANoDisponible,match='OPENAI_API_KEY_NO_CARGADA'):
        svc.generar_reporte_ejecutivo_ia(Mock(),solicitud('R04'))


@pytest.mark.parametrize('clase,codigo',[('AuthenticationError','OPENAI_CREDENCIAL_INVALIDA'),('RateLimitError','OPENAI_LIMITE_O_CUOTA'),('APITimeoutError','OPENAI_TIMEOUT')])
def test_error_proveedor(clase,codigo,fuentes,monkeypatch):
    exc=type(clase,(Exception,),{})('mensaje sensible no debe salir')
    monkeypatch.setattr(svc.proveedor,'solicitar_json_reporte',Mock(side_effect=exc))
    with pytest.raises(svc.ReporteIANoDisponible,match=codigo):
        svc.generar_reporte_ejecutivo_ia(Mock(),solicitud('R02'))


def test_instantanea_desactualizada(fuentes,monkeypatch):
    llamada=Mock(); monkeypatch.setattr(svc.proveedor,'solicitar_json_reporte',llamada)
    s=solicitud('R01'); s.datos.volumen[0].tickets=999
    with pytest.raises(svc.ReporteDesactualizado,match='REPORTE_INSTANTANEA_DESACTUALIZADA'):
        svc.generar_reporte_ejecutivo_ia(Mock(),s)
    llamada.assert_not_called()


def test_filtro_invalido(fuentes,monkeypatch):
    llamada=Mock(); monkeypatch.setattr(svc.proveedor,'solicitar_json_reporte',llamada)
    s=solicitud('R02'); s.filtros.proyecto='residual'
    with pytest.raises(svc.ReporteInvalido,match='REPORTE_R02_SIN_PROYECTO'):
        svc.generar_reporte_ejecutivo_ia(Mock(),s)
    llamada.assert_not_called()


def test_respuesta_incompleta(fuentes,monkeypatch):
    monkeypatch.setattr(svc.proveedor,'solicitar_json_reporte',lambda *a:({'hallazgos':[]},'modelo'))
    with pytest.raises(svc.ReporteIANoDisponible,match='NARRATIVA_IA_INVALIDA'):
        svc.generar_reporte_ejecutivo_ia(Mock(),solicitud('R01'))


def test_cifra_inventada(fuentes,monkeypatch):
    def incorrecta(*args):
        obj,modelo=respuesta(*args); obj['conclusion']='Se registraron 999 incidentes.'; return obj,modelo
    monkeypatch.setattr(svc.proveedor,'solicitar_json_reporte',incorrecta)
    with pytest.raises(svc.ReporteIANoDisponible,match='NARRATIVA_IA_INVALIDA'):
        svc.generar_reporte_ejecutivo_ia(Mock(),solicitud('R03'))


def test_sin_datos(fuentes,monkeypatch):
    s=solicitud('R01'); s.datos.volumen=[]
    monkeypatch.setattr(svc.base,'obtener_volumen_mensual',lambda *a:[])
    llamada=Mock(); monkeypatch.setattr(svc.proveedor,'solicitar_json_reporte',llamada)
    with pytest.raises(svc.ReporteInvalido,match='REPORTE_SIN_DATOS'):
        svc.generar_reporte_ejecutivo_ia(Mock(),s)
    llamada.assert_not_called()
