"""Pruebas de Fase 1 sin conexiones a SQL Server ni consumo de OpenAI.

Ejecutar desde Gestión_tickets: python -m pytest test/test_incident_consolidated_ia_fase1.py -q
"""
import json
from datetime import date
from unittest.mock import patch

import pytest

from app.schemas.consolidated_import_schema import IncidentConsolidatedDashboardFilters
from app.schemas.incident_consolidated_ai_schema import (
    DiagnosticoTendenciasIAIn, DiagnosticoTendenciasIAOut,
    MitigacionAlertasIAIn, MitigacionAlertasIAOut,
)
from app.services import incident_consolidated_ai_service as servicio
from app.services import incident_consolidated_ai_provider as proveedor


@pytest.fixture
def filtros():
    return IncidentConsolidatedDashboardFilters(
        desde=date(2026, 1, 1), hasta=date(2026, 11, 30),
        grupo_resolutor="BASE DE DATOS Y EBS",
    )


@pytest.fixture
def datos_mensuales(monkeypatch):
    """Aumenta un proyecto y disminuye otro: 10 + (-2) = 8."""
    monkeypatch.setattr(servicio.repo, "totales_comparacion", lambda *a: {
        "anterior": 12, "actual": 20, "fecha_ultima": date(2026, 11, 30),
    })

    def comparar(_db, _filtros, _inicio_prev, _inicio_actual, _fin, dimensiones, limite=None):
        datos = {
            ("proyecto",): [
                {"proyecto": "PROYECTO PRIVADO", "anterior": 4, "actual": 14, "delta": 10},
                {"proyecto": "PROYECTO B", "anterior": 8, "actual": 6, "delta": -2},
            ],
            ("tipo_incidente",): [
                {"tipo_incidente": "CATEGORIA PRIVADA", "anterior": 5, "actual": 15, "delta": 10},
                {"tipo_incidente": "Tipo B", "anterior": 7, "actual": 5, "delta": -2},
            ],
            ("descripcion",): [
                {"descripcion": "DESCRIPCION LIBRE CONFIDENCIAL", "anterior": 2, "actual": 9, "delta": 7},
            ],
            ("proyecto", "tipo_incidente"): [
                {"proyecto": "PROYECTO PRIVADO", "tipo_incidente": "CATEGORIA PRIVADA",
                 "anterior": 1, "actual": 7, "delta": 6},
            ],
            ("proyecto", "descripcion"): [
                {"proyecto": "PROYECTO PRIVADO", "descripcion": "DESCRIPCION LIBRE CONFIDENCIAL",
                 "anterior": 1, "actual": 6, "delta": 5},
            ],
        }
        filas = datos[dimensiones]
        return filas[:limite] if limite else filas

    monkeypatch.setattr(servicio.repo, "comparar_dimensiones", comparar)

    def patrones(_db, filtros, limite):
        # Datos libres solo en memoria local. El modelo no debe recibirlos.
        if filtros.desde.month == 10:
            return [{"ticket_id": "T-1", "prioridad": "2-High",
                     "descripcion": "timeout en host PRIVADO", "detalle": "", "causa": "", "solucion": ""}]
        return [{"ticket_id": "T-2", "prioridad": "2-High",
                 "descripcion": "timeout en host PRIVADO", "detalle": "", "causa": "", "solucion": "reinicio"}]

    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", patrones)


def test_diagnostico_concilia_proyectos_y_usa_fallback(filtros, datos_mensuales, monkeypatch):
    def falla(*_args):
        raise RuntimeError("OPENAI_API_KEY_NO_CARGADA")
    monkeypatch.setattr(proveedor, "solicitar_json", falla)

    respuesta = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11", limite_proyectos=1,
    ))
    validada = DiagnosticoTendenciasIAOut.model_validate(respuesta)
    assert validada.comparacion.delta == 8
    assert validada.proyectos[0].delta == 10
    assert validada.otros_proyectos_delta == -2
    assert validada.conciliacion_proyectos is True
    assert validada.origen == "reglas"
    assert len(validada.evidencias_tecnicas) == 2
    assert "OPENAI_API_KEY_NO_CARGADA" in validada.advertencia


def test_diagnostico_prompt_anonimo_y_narrativa_validada(filtros, datos_mensuales, monkeypatch):
    recibido = {}

    def modelo_simulado(contexto, tarea):
        recibido["contexto"] = contexto
        recibido["tarea"] = tarea
        return ({
            "hallazgos": [{"evidencia_id": "P01", "interpretacion":
                "La mayor contribución requiere revisar la concentración de alertas por servicio."}],
            "hipotesis": [{"evidencia_id": "S01", "hipotesis":
                "Las menciones de espera podrían señalar eventos relacionados que deben verificarse.",
                "como_verificar": "Contrastar los registros y las métricas de cada evento con sus horarios."}],
            "acciones": [{"evidencia_id": "X01", "accion":
                "Agrupar los tickets de ese cruce y revisar las coincidencias técnicas.",
                "entregable_verificable": "Presentar una matriz de coincidencias validadas por el especialista."}],
        }, "gpt-4o-mini")

    monkeypatch.setattr(proveedor, "solicitar_json", modelo_simulado)
    respuesta = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11",
    ))
    validada = DiagnosticoTendenciasIAOut.model_validate(respuesta)
    assert validada.origen == "ia"
    assert validada.hallazgos[0].evidencia_id == "P01"
    assert "PROYECTO PRIVADO" in validada.hallazgos[0].hecho_verificado
    prompt = json.dumps(recibido["contexto"], ensure_ascii=False)
    for secreto in ["PROYECTO PRIVADO", "CATEGORIA PRIVADA", "DESCRIPCION LIBRE CONFIDENCIAL",
                    "host PRIVADO", "T-1", "T-2"]:
        assert secreto not in prompt
    assert recibido["tarea"] == "tendencias"
    assert "Lentitud o tiempo de espera mencionado" in prompt


def test_diagnostico_rechaza_mes_incompleto_y_alcance_incorrecto(filtros):
    with pytest.raises(ValueError, match="mes calendario completo"):
        servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2030-12",
        ))
    with pytest.raises(ValueError, match="seleccionar un proyecto"):
        servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2026-11", alcance="proyecto",
        ))


def test_contribucion_porciento_no_inventa_causalidad():
    datos, resto = servicio._contribuciones([
        {"nombre": "A", "anterior": 4, "actual": 14, "delta": 10},
        {"nombre": "B", "anterior": 8, "actual": 6, "delta": -2},
    ], "P", 2)
    assert datos[0]["porcentaje_incrementos_positivos"] == 100.0
    assert datos[1]["porcentaje_incrementos_positivos"] == 0.0
    assert resto == 0


def test_mitigacion_no_envia_descripciones_a_openai(filtros, monkeypatch):
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 20)
    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", lambda *a, **k: [
        {"descripcion": "ALERTA PRIVADA SQL", "tickets": 12},
        {"descripcion": "ALERTA PRIVADA RED", "tickets": 8},
    ])

    def desgloses(_db, _filtros, _nombres, dimension):
        return [
            {"descripcion": "ALERTA PRIVADA SQL", "categoria": "NOMBRE PRIVADO", "tickets": 12},
            {"descripcion": "ALERTA PRIVADA RED", "categoria": "NOMBRE PRIVADO", "tickets": 8},
        ]

    monkeypatch.setattr(servicio.repo, "desgloses_alertas", desgloses)
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda _db, filt, limite: [
        {"ticket_id": "PRIVADO", "prioridad": "2-High",
         "descripcion": "ORA-12345 acceso denegado", "detalle": "", "causa": "", "solucion": ""}
    ])
    recibido = {}

    def fake(contexto, tarea):
        recibido["contexto"] = contexto
        return ({"recomendaciones": [
            {"evidencia_id": x["evidencia_id"],
             "hipotesis": "La recurrencia podría reflejar eventos independientes de un mismo servicio.",
             "accion": "Contrastar eventos y registros de aplicación con el equipo técnico.",
             "como_verificar": "Registrar una matriz de eventos verificados con sus trazas y cronología."}
            for x in contexto["evidencias"]
        ]}, "gpt-4o-mini")

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    respuesta = servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros))
    validada = MitigacionAlertasIAOut.model_validate(respuesta)
    assert validada.origen == "ia"
    assert len(validada.alertas) == 2
    assert sum(x.total_tickets for x in validada.alertas) == 20
    assert all(x.origen_recomendacion == "ia" for x in validada.alertas)
    serializado = json.dumps(recibido["contexto"], ensure_ascii=False)
    assert "ALERTA PRIVADA" not in serializado
    assert "NOMBRE PRIVADO" not in serializado
    assert "PRIVADO" not in serializado
    assert "Error Oracle mencionado" in serializado


def test_mitigacion_sin_datos_no_llama_openai(filtros, monkeypatch):
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 0)
    monkeypatch.setattr(proveedor, "solicitar_json", lambda *_: (_ for _ in ()).throw(AssertionError("No LLM")))
    respuesta = servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros))
    assert MitigacionAlertasIAOut.model_validate(respuesta).origen == "sin_datos"


def test_texto_ia_rechaza_cifras_no_verificadas():
    with pytest.raises(ValueError, match="NARRATIVA_IA_INVALIDA"):
        proveedor.validar_texto("Hubo 4 incidentes adicionales que deben revisarse.")


def test_sqlserver_compila_agrupaciones_y_conserva_filtros(filtros):
    """Comprueba sintaxis SQLAlchemy MSSQL sin conectarse a producción."""
    from sqlalchemy.dialects import mssql

    class Resultado:
        def mappings(self):
            return self

        def all(self):
            return [{"proyecto": "A", "anterior": 3, "actual": 5, "delta": 2}]

    class Captura:
        sentencia = None

        def execute(self, stmt):
            self.sentencia = stmt
            return Resultado()

    db = Captura()
    filas = servicio.repo.comparar_dimensiones(
        db, filtros, date(2026, 10, 1), date(2026, 11, 1),
        date(2026, 12, 1), ("proyecto",),
    )
    sql = str(db.sentencia.compile(dialect=mssql.dialect()))
    assert filas[0]["delta"] == 2
    assert "GROUP BY" in sql
    assert "sum(" in sql
    assert "incident_consolidated" in sql
    assert "Grupo_Resolutor" in sql
    assert "Fecha_Apertura" in sql


def test_conciliacion_incorrecta_no_envia_prompt(filtros, datos_mensuales, monkeypatch):
    def datos_que_no_concilian(*args, **kwargs):
        d = ("proyecto",)
        if args[5] == d:
            return [{"proyecto": "A", "anterior": 1, "actual": 2, "delta": 1}]
        return []

    monkeypatch.setattr(servicio.repo, "comparar_dimensiones", datos_que_no_concilian)
    monkeypatch.setattr(proveedor, "solicitar_json", lambda *_: (_ for _ in ()).throw(AssertionError("No usar IA")))
    with pytest.raises(RuntimeError, match="CONCILIACION_MENSUAL_INCORRECTA"):
        servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2026-11",
        ))


def test_proveedor_responses_api_store_false_y_json(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace

    capturado = {}

    class FakeResponses:
        def create(self, **kwargs):
            capturado.update(kwargs)
            return SimpleNamespace(
                status="completed",
                output_text='{"hallazgos":[],"hipotesis":[],"acciones":[]}',
                model="gpt-4o-mini",
            )

    class FakeOpenAI:
        def __init__(self, **kwargs):
            capturado["api_key_configurada"] = bool(kwargs.get("api_key"))
            self.responses = FakeResponses()

    monkeypatch.setenv("OPENAI_API_KEY", "sk-prueba-no-real")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4o-mini")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    data, modelo = proveedor.solicitar_json({"evidencias": []}, "tendencias")
    assert modelo == "gpt-4o-mini"
    assert data["hallazgos"] == []
    assert capturado["store"] is False
    assert capturado["text"] == {"format": {"type": "json_object"}}
    assert capturado["api_key_configurada"] is True


# Fase 1.1 — regresiones detectadas al probar contra SQL Server real.

def test_mes_sin_aperturas_no_se_interpreta_como_caida(
    filtros, monkeypatch
):
    monkeypatch.setattr(servicio.repo, "totales_comparacion", lambda *a: {
        "anterior": 890, "actual": 0, "fecha_ultima": date(2026, 10, 31),
    })
    monkeypatch.setattr(
        servicio.repo, "comparar_dimensiones",
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("No agrupar")),
    )
    monkeypatch.setattr(
        proveedor, "solicitar_json",
        lambda *_: (_ for _ in ()).throw(AssertionError("No usar OpenAI")),
    )
    r = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11",
    ))
    validado = DiagnosticoTendenciasIAOut.model_validate(r)
    assert validado.origen == "sin_datos"
    assert validado.comparacion.tickets_anterior == 890
    assert validado.comparacion.tickets_actual == 0
    assert validado.comparacion.delta is None
    assert validado.comparacion.variacion_porcentual is None
    assert not validado.comparacion.comparacion_valida
    assert validado.conciliacion_proyectos is None
    assert not validado.hallazgos
    assert "cobertura" in validado.advertencia


def test_contribucion_descendente_prioriza_mayor_reduccion():
    datos, resto = servicio._contribuciones([
        {"nombre": "A", "anterior": 2, "actual": 1, "delta": -1},
        {"nombre": "B", "anterior": 90, "actual": 10, "delta": -80},
        {"nombre": "C", "anterior": 20, "actual": 15, "delta": -5},
    ], "P", 2, sentido=-1)
    assert datos[0]["nombre"] == "B"
    assert datos[1]["nombre"] == "C"
    assert resto == -1


def test_mitigacion_no_prioriza_mencion_aislada():
    patrones = [
        {"patron": "Error Oracle mencionado", "tickets": 1},
        {"patron": "Lentitud o tiempo de espera mencionado", "tickets": 15},
    ]
    hipotesis, accion, _ = servicio._accion_por_sintoma(patrones, 100)
    assert "lentitud" in hipotesis.lower()
    assert "latencia" in accion.lower()
    hipotesis, _, _ = servicio._accion_por_sintoma(
        [{"patron": "Error Oracle mencionado", "tickets": 1}], 100,
    )
    assert "descripción se repite" in hipotesis


def test_modelo_independiente_para_nuevos_endpoints(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace

    argumentos = {}

    class FakeResponses:
        def create(self, **kwargs):
            argumentos.update(kwargs)
            return SimpleNamespace(status="completed", output_text="{}", model=kwargs["model"])

    class FakeOpenAI:
        def __init__(self, **kwargs):
            self.responses = FakeResponses()

    monkeypatch.setenv("OPENAI_API_KEY", "sk-ficticia")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5.6-luna")
    monkeypatch.setenv("OPENAI_MODEL_INCIDENTES", "gpt-4o-mini")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    _, modelo = proveedor.solicitar_json({"evidencias": []}, "tendencias")
    assert modelo == "gpt-4o-mini"
    assert argumentos["model"] == "gpt-4o-mini"
    assert argumentos["store"] is False
    assert argumentos["text"] == {"format": {"type": "json_object"}}


def test_metadatos_error_400_sin_cuerpo_ni_secretos():
    class BadRequestError(Exception):
        code = "unsupported_parameter"
        param = "text.format"
        message = "CLAVE_SECRETA_NO_DEBE_SALIR"

    datos = proveedor.detalle_error_seguro(BadRequestError())
    assert "code=unsupported_parameter" in datos
    assert "param=text.format" in datos
    assert "CLAVE_SECRETA" not in datos

# Fase 1.2: inferencia real con lotes anónimos y reintentos de input.

def test_proveedor_reintenta_tendencias_con_evidencia_compacta(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace

    solicitudes = []

    class BadRequestError(Exception):
        param = "input"
        code = None

    class FakeResponses:
        def create(self, **kwargs):
            contexto = json.loads(kwargs["input"])
            solicitudes.append(contexto)
            if len(contexto["evidencias"]) > 8:
                raise BadRequestError("error simulado - input")
            return SimpleNamespace(
                status="completed", model=kwargs["model"],
                output_text=json.dumps({
                    "hallazgos": [{"evidencia_id": "T01", "interpretacion":
                                    "La variación debe investigarse antes de inferir causa."}],
                    "hipotesis": [],
                    "acciones": [{"evidencia_id": "P01", "accion":
                                 "Revisar diferencias y evidencias en el conjunto afectado.",
                                 "entregable_verificable":
                                 "Entregar una matriz técnica revisada por el especialista."}],
                }),
            )

    class FakeOpenAI:
        def __init__(self, **_kwargs):
            self.responses = FakeResponses()

    monkeypatch.setenv("OPENAI_API_KEY", "sk-prueba")
    monkeypatch.setenv("OPENAI_MODEL_INCIDENTES", "gpt-4o-mini")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    contexto = {"variacion_global": {"anterior": 747, "actual": 890, "delta": 143},
                "evidencias": [{"evidencia_id": f"P{x:02d}", "dimension": "proyecto_anonimo",
                                "anterior": x, "actual": x + 2, "delta": 2} for x in range(1, 11)] + [
                                    {"evidencia_id": "T01", "dimension": "volumen_global",
                                     "anterior": 747, "actual": 890, "delta": 143},
                                    {"evidencia_id": "S01", "dimension": "menciones_tecnicas_locales",
                                     "ambito": "filtros_aplicados", "patrones": []},
                                ]}
    data, modelo = proveedor.solicitar_json(contexto, "tendencias")
    assert modelo == "gpt-4o-mini"
    assert data["hallazgos"][0]["evidencia_id"] == "T01"
    assert len(solicitudes) >= 2
    assert len(solicitudes[0]["evidencias"]) > len(solicitudes[1]["evidencias"])
    assert any(e["evidencia_id"] == "S01" for e in solicitudes[1]["evidencias"])


def test_proveedor_mitigacion_10_alertas_generadas_por_ia_en_lotes(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace

    lotes = []

    class FakeResponses:
        def create(self, **kwargs):
            data = json.loads(kwargs["input"])
            lotes.append(data)
            return SimpleNamespace(status="completed", model=kwargs["model"],
                output_text=json.dumps({"recomendaciones": [
                    {"evidencia_id": x["evidencia_id"],
                     "hipotesis": "El patrón requiere verificación con datos de operación.",
                     "accion": "Contrastar registros técnicos y revisar recurrencias documentadas.",
                     "como_verificar": "Generar matriz validada de evidencia técnica y eventos."}
                    for x in data["evidencias"]
                ]}, ensure_ascii=False))

    class FakeOpenAI:
        def __init__(self, **_kwargs):
            self.responses = FakeResponses()

    monkeypatch.setenv("OPENAI_API_KEY", "sk-prueba")
    monkeypatch.setenv("OPENAI_MODEL_INCIDENTES", "gpt-4o-mini")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    contexto = {"total_incidentes": 7365, "evidencias": [
        {"evidencia_id": f"A{x:02d}", "tickets": 15 + x,
         "sintomas": [{"patron": "Bloqueos o deadlocks mencionados", "tickets": x}],
         "examinados": 15 + x, "universo": 15 + x, "cobertura_completa": True}
        for x in range(1, 11)
    ]}
    resultado, modelo = proveedor.solicitar_json(contexto, "mitigacion")
    assert modelo == "gpt-4o-mini"
    assert len(resultado["recomendaciones"]) == 10
    assert {x["evidencia_id"] for x in resultado["recomendaciones"]} == {
        f"A{x:02d}" for x in range(1, 11)
    }
    assert len(lotes) == 4
    assert all(len(lote["evidencias"]) <= 3 for lote in lotes)
    assert all(lote["tarea"] == "mitigacion_alertas" for lote in lotes)
    assert all(lote["evidencias"][0].get("descripcion") is None for lote in lotes)


def test_proveedor_mitigacion_recupera_lote_rechazado_en_solicitudes_individuales(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace

    consultas = []

    class BadRequestError(Exception):
        param = "input"
        code = None

    class FakeResponses:
        def create(self, **kwargs):
            data = json.loads(kwargs["input"])
            consultas.append(data)
            if len(data["evidencias"]) > 1:
                raise BadRequestError("simulación: input")
            return SimpleNamespace(status="completed", model=kwargs["model"],
                output_text=json.dumps({"recomendaciones": [{
                    "evidencia_id": data["evidencias"][0]["evidencia_id"],
                    "hipotesis": "Analizar eventos recurrentes sin afirmar una causa común.",
                    "accion": "Verificar métricas y registros con el especialista responsable.",
                    "como_verificar": "Preparar una matriz validada de comprobaciones técnicas.",
                }]}))

    class FakeOpenAI:
        def __init__(self, **_kwargs):
            self.responses = FakeResponses()

    monkeypatch.setenv("OPENAI_API_KEY", "sk-prueba")
    monkeypatch.setenv("OPENAI_MODEL_INCIDENTES", "gpt-4o-mini")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    data, _ = proveedor.solicitar_json({"evidencias": [
        {"evidencia_id": f"A{i:02d}", "tickets": i}
        for i in range(1, 4)
    ]}, "mitigacion")
    assert len(data["recomendaciones"]) == 3
    assert len(consultas) == 5  # dos intentos de lote + tres solicitudes individuales


def test_proveedor_no_reintenta_error_no_relacionado_con_input(monkeypatch):
    import sys
    import types

    contador = {"llamadas": 0}

    class BadRequestError(Exception):
        param = "text.format"

    class FakeResponses:
        def create(self, **_kwargs):
            contador["llamadas"] += 1
            raise BadRequestError("formato rechazado")

    class FakeOpenAI:
        def __init__(self, **_kwargs):
            self.responses = FakeResponses()

    monkeypatch.setenv("OPENAI_API_KEY", "sk-prueba")
    monkeypatch.setenv("OPENAI_MODEL_INCIDENTES", "gpt-4o-mini")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    with pytest.raises(BadRequestError):
        proveedor.solicitar_json({"evidencias": [
            {"evidencia_id": "T01", "delta": 30}
        ]}, "tendencias")
    assert contador["llamadas"] == 1


def test_mitigacion_integracion_servicio_proveedor_ia_realmente_aplicada(filtros, monkeypatch):
    """El servicio utiliza el proveedor real con cliente HTTP simulado, no reglas."""
    import sys
    import types
    from types import SimpleNamespace

    entradas_llm = []

    class FakeResponses:
        def create(self, **kwargs):
            contexto = json.loads(kwargs["input"])
            entradas_llm.append(contexto)
            return SimpleNamespace(status="completed", model=kwargs["model"],
                output_text=json.dumps({"recomendaciones": [
                    {"evidencia_id": item["evidencia_id"],
                     "hipotesis": "Los eventos pueden compartir un síntoma, aún no confirmado.",
                     "accion": "Contrastar bitácoras técnicas y periodos de incidencia con especialistas.",
                     "como_verificar": "Entregar una matriz de eventos y registros confirmados."}
                    for item in contexto["evidencias"]
                ]}, ensure_ascii=False))

    class FakeOpenAI:
        def __init__(self, **_kwargs):
            self.responses = FakeResponses()

    monkeypatch.setenv("OPENAI_API_KEY", "sk-prueba")
    monkeypatch.setenv("OPENAI_MODEL_INCIDENTES", "gpt-4o-mini")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 36)
    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", lambda *a, **k: [
        {"descripcion": f"DESCRIPCION PRIVADA {i}", "tickets": 9} for i in range(1, 5)
    ])
    monkeypatch.setattr(servicio.repo, "desgloses_alertas", lambda *a: [])
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda *a, **k: [])
    respuesta = servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros, limite=4))
    assert MitigacionAlertasIAOut.model_validate(respuesta).origen == "ia"
    assert respuesta["modelo"] == "gpt-4o-mini"
    assert len(entradas_llm) == 2
    assert all(alerta["origen_recomendacion"] == "ia" for alerta in respuesta["alertas"])
    assert "DESCRIPCION PRIVADA" not in json.dumps(entradas_llm, ensure_ascii=False)


def test_tendencias_integracion_servicio_proveedor_ia_realmente_aplicada(
    filtros, datos_mensuales, monkeypatch
):
    """Asegura que los hechos SQL se combinan con narrativa OpenAI válida."""
    import sys
    import types
    from types import SimpleNamespace

    class FakeResponses:
        def create(self, **kwargs):
            contexto = json.loads(kwargs["input"])
            ids = {item["evidencia_id"] for item in contexto["evidencias"]}
            assert {"T01", "P01", "S01"}.issubset(ids)
            return SimpleNamespace(status="completed", model=kwargs["model"],
                output_text=json.dumps({
                    "hallazgos": [{"evidencia_id": "P01",
                                   "interpretacion": "El incremento se concentra en un conjunto que requiere revisión técnica."}],
                    "hipotesis": [{"evidencia_id": "S01",
                                   "hipotesis": "Las menciones repetidas podrían representar eventos distintos.",
                                   "como_verificar": "Contrastar bitácoras y cronología del servicio involucrado."}],
                    "acciones": [{"evidencia_id": "T01",
                                 "accion": "Priorizar la comparación por categorías y servicios afectados.",
                                 "entregable_verificable": "Presentar una matriz de recurrencias con validación del especialista."}],
                }, ensure_ascii=False))

    class FakeOpenAI:
        def __init__(self, **_kwargs):
            self.responses = FakeResponses()

    monkeypatch.setenv("OPENAI_API_KEY", "sk-prueba")
    monkeypatch.setenv("OPENAI_MODEL_INCIDENTES", "gpt-4o-mini")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    respuesta = servicio.diagnosticar_tendencias(
        None, DiagnosticoTendenciasIAIn(filtros=filtros, periodo_objetivo="2026-11")
    )
    validada = DiagnosticoTendenciasIAOut.model_validate(respuesta)
    assert validada.origen == "ia"
    assert validada.modelo == "gpt-4o-mini"
    assert validada.hallazgos[0].evidencia_id == "P01"
    assert "PROYECTO PRIVADO" in validada.hallazgos[0].hecho_verificado


def test_proveedor_error_input_clasifica_sin_publicar_mensaje_privado():
    class BadRequestError(Exception):
        code = "invalid_request_error"
        param = "input"
        message = "This request is too long and contains a SECRET_PRIVATE_PROJECT"

    diagnostico = proveedor.detalle_error_seguro(BadRequestError())
    assert "param=input" in diagnostico
    assert "categoria=contexto_excesivo" in diagnostico
    assert "SECRET_PRIVATE_PROJECT" not in diagnostico



# Fase 1.3: segunda ruta de inferencia tras un HTTP 400 con param=input.

def test_proveedor_cambia_a_chat_si_responses_rechaza_input(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace

    capturas = {"responses": 0, "chat": 0}

    class BadRequestError(Exception):
        param = "input"
        code = None
        message = "Invalid input structure"

    class FakeResponses:
        def create(self, **kwargs):
            capturas["responses"] += 1
            raise BadRequestError("input")

    class FakeCompletions:
        def create(self, **kwargs):
            capturas["chat"] += 1
            assert kwargs["store"] is False
            assert kwargs["response_format"] == {"type": "json_object"}
            assert kwargs["messages"][1]["role"] == "user"
            contenido = json.loads(kwargs["messages"][1]["content"])
            assert contenido["evidencias"][0]["evidencia_id"] == "T01"
            return SimpleNamespace(choices=[SimpleNamespace(
                finish_reason="stop", message=SimpleNamespace(content=json.dumps({
                    "hallazgos": [{"evidencia_id": "T01",
                                   "interpretacion": "Debe investigarse la diferencia antes de atribuir una causa."}],
                    "hipotesis": [],
                    "acciones": [{"evidencia_id": "T01",
                                 "accion": "Contrastar alertas y registros de los meses analizados.",
                                 "entregable_verificable": "Registrar una matriz de variaciones verificadas."}],
                }))
            )])

    class FakeOpenAI:
        def __init__(self, **kwargs):
            self.responses = FakeResponses()
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setenv("OPENAI_API_KEY", "sk-ficticia")
    monkeypatch.setenv("OPENAI_MODEL_INCIDENTES", "gpt-4o-mini")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    narrativa, modelo = proveedor.solicitar_json({
        "evidencias": [{"evidencia_id": "T01", "delta": 143}]
    }, "tendencias")
    assert modelo == "gpt-4o-mini"
    assert narrativa["hallazgos"][0]["evidencia_id"] == "T01"
    assert capturas == {"responses": 1, "chat": 1}


def test_proveedor_no_bypassea_bloqueo_de_contenido(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace

    capturas = {"responses": 0, "chat": 0}

    class BadRequestError(Exception):
        param = "input"
        code = "invalid_prompt"
        message = "Blocked for content policy"

    class FakeResponses:
        def create(self, **kwargs):
            capturas["responses"] += 1
            raise BadRequestError("Bloqueo")

    class FakeCompletions:
        def create(self, **kwargs):
            capturas["chat"] += 1
            raise AssertionError("No debe invocarse ante bloqueo")

    class FakeOpenAI:
        def __init__(self, **kwargs):
            self.responses = FakeResponses()
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setenv("OPENAI_API_KEY", "sk-ficticia")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    with pytest.raises(BadRequestError):
        proveedor.solicitar_json({"evidencias": [{"evidencia_id": "T01"}]}, "tendencias")
    assert capturas == {"responses": 1, "chat": 0}


def test_proveedor_chat_mitigacion_no_revela_descripciones(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace

    capturado = []

    class BadRequestError(Exception):
        param = "input"
        code = None
        message = "Invalid input"

    class FakeResponses:
        def create(self, **kwargs):
            raise BadRequestError("input")

    class FakeCompletions:
        def create(self, **kwargs):
            capturado.append(json.loads(kwargs["messages"][1]["content"]))
            recomendaciones = []
            for dato in capturado[-1]["evidencias"]:
                recomendaciones.append({
                    "evidencia_id": dato["evidencia_id"],
                    "hipotesis": "La recurrencia puede corresponder a eventos distintos.",
                    "accion": "Revisar registros y contrastar horarios con el equipo técnico.",
                    "como_verificar": "Elaborar una matriz de eventos y causas comprobadas.",
                })
            return SimpleNamespace(choices=[SimpleNamespace(
                finish_reason="stop", message=SimpleNamespace(
                    content=json.dumps({"recomendaciones": recomendaciones})
                )
            )])

    class FakeOpenAI:
        def __init__(self, **kwargs):
            self.responses = FakeResponses()
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setenv("OPENAI_API_KEY", "sk-ficticia")
    monkeypatch.setenv("OPENAI_MODEL_INCIDENTES", "gpt-4o-mini")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    contexto = {"tarea": "mitigacion_alertas", "total_incidentes": 12, "evidencias": [
        {"evidencia_id": "A01", "tickets": 8, "sintomas": []},
        {"evidencia_id": "A02", "tickets": 4, "sintomas": []},
    ]}
    narrativa, _ = proveedor.solicitar_json(contexto, "mitigacion")
    assert len(narrativa["recomendaciones"]) == 2
    assert len(capturado) == 1
    assert "descripcion" not in json.dumps(capturado, ensure_ascii=False)


# Fase 1.4: calidad semántica DBA y contratos estables.
@pytest.mark.parametrize("frase", [
    "El proyecto anónimo presenta un crecimiento de actividades.",
    "El cambio refleja las preferencias de los usuarios finales.",
    "Aumentó la cantidad de actividades registradas en el sistema.",
    "La variación fue estadísticamente significativa en este periodo.",
])
def test_fase14_rechaza_interpretaciones_no_sustentadas(frase):
    with pytest.raises(ValueError, match="NARRATIVA_IA_NO_SUSTENTADA"):
        proveedor.validar_texto(frase)


def test_fase14_prompt_dba_y_sin_nombres_privados():
    prompt = proveedor._INSTRUCCIONES
    assert "operaciones DBA" in prompt
    assert "NO preferencias del usuario" in prompt
    assert "no aleatoria" in prompt
    assert "NO menciones" in prompt or "NO menciones" in prompt.upper()
    assert "PROYECTO PRIVADO" not in prompt


def test_fase14_narrativa_ia_incorrecta_retorna_a_reglas(filtros, datos_mensuales, monkeypatch):
    monkeypatch.setattr(proveedor, "solicitar_json", lambda *_: ({
        "hallazgos": [{"evidencia_id": "T01", "interpretacion":
                      "El crecimiento refleja las preferencias de los usuarios."}],
        "hipotesis": [],
        "acciones": [{"evidencia_id": "T01", "accion":
                     "Comparar las categorías de incidentes y revisar eventos técnicos.",
                     "entregable_verificable":
                     "Matriz de incidentes relacionados revisada por un especialista."}],
    }, "gpt-4o-mini"))
    respuesta = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11"
    ))
    validada = DiagnosticoTendenciasIAOut.model_validate(respuesta)
    assert validada.origen == "reglas"
    assert validada.modelo is None
    assert "NARRATIVA_IA_NO_SUSTENTADA" in validada.advertencia


def test_fase14_conserva_textos_tecnicos_validos():
    texto = ("El crecimiento de incidentes se concentra en esta categoría; "
             "es necesario contrastar alertas con registros técnicos.")
    assert proveedor.validar_texto(texto) == texto


# Alcance funcional: por qué suben por mes/proyecto y cómo mitigar el Top del explorador.
def test_alcance_real_clasifica_sesiones_y_deadlock_jvm_de_forma_distinta():
    sesiones = servicio._perfil_alerta("[LPS] - ALERTA Sesiones Alto Tiempo Ejecución - servidor BD")
    jvm = servicio._perfil_alerta("[Instana] JVM Deadlocked Threads on servicio")
    assert sesiones["categoria"] == "sesiones_largas"
    assert jvm["categoria"] == "deadlock_jvm"
    assert jvm["tecnologia"] == "jvm"
    assert "SQL_ID" not in servicio._plan_por_perfil(jvm, [], 0)[1]
    assert "thread dumps" in servicio._plan_por_perfil(jvm, [], 0)[1]
    assert "sesiones" in servicio._plan_por_perfil(sesiones, [], 0)[1]


def test_alcance_real_rechaza_ia_jvm_que_recomienda_sesiones_sql():
    perfil = servicio._perfil_alerta("JVM Deadlocked Threads")
    recomendacion = {
        "hipotesis": "Se mencionan deadlocks no confirmados.",
        "accion_sugerida": "Investigar sesiones bloqueadoras de base de datos.",
        "como_verificar": "Consultar logs de SQL para comprobar bloqueos.",
    }
    assert not servicio._recomendacion_pertinente(perfil, recomendacion)


def test_alcance_real_proyectos_con_factores_especificos(filtros, datos_mensuales, monkeypatch):
    monkeypatch.setattr(proveedor, "solicitar_json", lambda *_: (_ for _ in ()).throw(
        RuntimeError("OPENAI_API_KEY_NO_CARGADA")))
    respuesta = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11"))
    validada = DiagnosticoTendenciasIAOut.model_validate(respuesta)
    assert validada.resumen_ejecutivo
    assert "PROYECTO PRIVADO" in validada.resumen_ejecutivo
    assert len(validada.explicaciones_por_proyecto) == 1
    p = validada.explicaciones_por_proyecto[0]
    assert p.delta == 10
    assert any(f.dimension == "tipo_incidente" and f.delta == 6 for f in p.factores)
    assert any(f.dimension == "descripcion" and f.delta == 5 for f in p.factores)
    assert "no una causa raíz" in p.interpretacion


def test_alcance_real_contexto_relaciona_evidencias_anonimas(filtros, datos_mensuales, monkeypatch):
    capturado = {}

    def modelo(contexto, _tarea):
        capturado.update(contexto)
        return ({"hallazgos": [{"evidencia_id": "T01", "interpretacion":
                   "La concentración por proyecto requiere contrastar incidentes y alertas."}],
                 "hipotesis": [],
                 "acciones": [{"evidencia_id": "X01", "accion":
                   "Comparar tipos de incidentes y patrones de sus alertas.",
                   "entregable_verificable": "Entregar matriz de eventos validada por el especialista."}]}, "gpt-4o-mini")

    monkeypatch.setattr(proveedor, "solicitar_json", modelo)
    servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11"))
    x = next(e for e in capturado["evidencias"] if e["evidencia_id"] == "X01")
    assert x["proyecto_ref"] == "P01"
    assert x["categoria_ref"] == "K01"
    serializado = json.dumps(capturado, ensure_ascii=False)
    assert "PROYECTO PRIVADO" not in serializado
    assert "DESCRIPCION LIBRE CONFIDENCIAL" not in serializado


def test_alcance_real_mitigacion_respeta_busqueda_del_explorador(filtros, monkeypatch):
    parametros = {}
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 100)

    def top(_db, _filtros, limite=10, buscar=None):
        parametros["limite"] = limite
        parametros["buscar"] = buscar
        return [{"descripcion": "JVM Deadlocked Threads", "tickets": 9}]

    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", top)
    monkeypatch.setattr(servicio.repo, "desgloses_alertas", lambda *a: [])
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda *a, **k: [])
    monkeypatch.setattr(proveedor, "solicitar_json", lambda *_: (_ for _ in ()).throw(
        RuntimeError("OPENAI_API_KEY_NO_CARGADA")))
    respuesta = servicio.mitigar_alertas(None, MitigacionAlertasIAIn(
        filtros=filtros, limite=3, buscar=" JVM "))
    validada = MitigacionAlertasIAOut.model_validate(respuesta)
    assert parametros == {"limite": 3, "buscar": "JVM"}
    assert validada.busqueda_aplicada == "JVM"
    assert "thread dumps" in validada.alertas[0].accion_sugerida
    assert "sincronización" in validada.alertas[0].accion_preventiva


def test_alcance_real_no_marca_ia_si_omite_tecnologia_jvm(filtros, monkeypatch):
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 11)
    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", lambda *a, **k: [
        {"descripcion": "JVM Deadlocked Threads", "tickets": 11}])
    monkeypatch.setattr(servicio.repo, "desgloses_alertas", lambda *a: [])
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda *a, **k: [])
    monkeypatch.setattr(proveedor, "solicitar_json", lambda contexto, tarea: (
        {"recomendaciones": [{"evidencia_id": "A01",
          "hipotesis": "Los jobs programados podrían causar lentitud en el motor.",
          "accion": "Revisar logs y fallas de jobs en el servidor de base de datos.",
          "como_verificar": "Obtener bitácora de ejecución de jobs y correlacionar horarios."}]}, "gpt-4o-mini"))
    validada = MitigacionAlertasIAOut.model_validate(servicio.mitigar_alertas(
        None, MitigacionAlertasIAIn(filtros=filtros)))
    assert validada.origen == "reglas"
    assert validada.alertas[0].origen_recomendacion == "reglas"
    assert "thread dumps" in validada.alertas[0].accion_sugerida


def test_alcance_real_serie_de_seis_meses_sin_modificar_comparacion(filtros, datos_mensuales, monkeypatch):
    monkeypatch.setattr(proveedor, "solicitar_json", lambda *_: (_ for _ in ()).throw(
        RuntimeError("OPENAI_API_KEY_NO_CARGADA")))
    monkeypatch.setattr(servicio.repo, "evolucion_mensual", lambda *a: [
        {"anio": 2026, "mes": 10, "tickets": 12},
        {"anio": 2026, "mes": 11, "tickets": 20},
    ])
    monkeypatch.setattr(servicio.repo, "cruces_principales_por_proyecto", lambda *a: [])
    monkeypatch.setattr(servicio.repo, "muestras_documentales_proyectos", lambda *a: [])
    validada = DiagnosticoTendenciasIAOut.model_validate(servicio.diagnosticar_tendencias(
        object(), DiagnosticoTendenciasIAIn(filtros=filtros, periodo_objetivo="2026-11")))
    assert len(validada.evolucion_mensual) == 6
    assert validada.evolucion_mensual[-1].periodo == "2026-11"
    assert validada.evolucion_mensual[-1].delta == 8
    assert validada.comparacion.delta == 8


def test_alcance_real_sql_top_mismo_filtro_busqueda_y_orden_mssql(filtros):
    from sqlalchemy.dialects import mssql

    class Resultado:
        def mappings(self): return self
        def all(self): return []
        def scalar_one(self): return 0

    class DB:
        sentencia = None
        def execute(self, sentencia):
            self.sentencia = sentencia
            return Resultado()

    db = DB()
    servicio.repo.alertas_mas_frecuentes(db, filtros, limite=3, buscar="deadlock")
    sql = str(db.sentencia.compile(dialect=mssql.dialect(), compile_kwargs={"literal_binds": True}))
    assert "LIKE" in sql.upper()
    assert "deadlock" in sql
    assert "DESC" in sql.upper()
    assert "MSSQL_RN <= 3" in sql.upper() or "TOP 3" in sql.upper()
    assert "incident_consolidated" in sql

# Correcciones de cierre funcional del backend (Fase 2B).

def test_cierre_delta_del_tipo_no_reutiliza_delta_del_proyecto():
    """Caso reproducido: proyecto +84, Indisponibilidad BD +34."""
    proyecto = {"nombre": "LA POSITIVA", "anterior": 360, "actual": 444, "delta": 84}
    resultado = {"proyectos": [proyecto]}
    tipos = [
        {"proyecto": "LA POSITIVA", "categoria": "Indisponibilidad de BD",
         "anterior": 100, "actual": 134, "delta": 34},
        {"proyecto": "LA POSITIVA", "categoria": "Lentitud de BD",
         "anterior": 21, "actual": 40, "delta": 19},
        {"proyecto": "LA POSITIVA", "categoria": "Tablespace de BD Lleno",
         "anterior": 5, "actual": 19, "delta": 14},
    ]
    descripciones = [
        {"proyecto": "LA POSITIVA", "categoria": "ALERTA BLOQUEO",
         "anterior": 15, "actual": 22, "delta": 7},
    ]
    item = servicio._explicaciones_proyecto(resultado, tipos, descripciones)[0]
    assert item["delta"] == 84
    assert item["factores"][0]["delta"] == 34
    assert "Indisponibilidad de BD' cambió de 100 a 134 (+34)" in item["interpretacion"]
    assert "Indisponibilidad de BD' cambió de 100 a 134 (+84)" not in item["interpretacion"]
    assert item["otros_tipos_delta"] == 17
    assert item["otras_descripciones_delta"] == 77
    assert "Causa" not in item["evidencia_documental"]  # estructura, no texto libre


def test_cierre_contribuciones_mayores_que_delta_neto_compensan_disminuciones():
    item = servicio._explicaciones_proyecto(
        {"proyectos": [{"nombre": "SEDAPAL", "anterior": 126, "actual": 154, "delta": 28}]},
        [{"proyecto": "SEDAPAL", "categoria": "Indisponibilidad de BD",
          "anterior": 47, "actual": 82, "delta": 35}],
        [],
    )[0]
    assert item["delta"] == 28
    assert item["otros_tipos_delta"] == -7
    assert "(+35)" in item["interpretacion"]
    assert "(+28)" not in item["interpretacion"]


def test_cierre_rechaza_delta_de_cruce_incoherente():
    with pytest.raises(RuntimeError, match="INCONSISTENCIA_DELTA_CRUCE_PROYECTO"):
        servicio._explicaciones_proyecto(
            {"proyectos": [{"nombre": "A", "anterior": 10, "actual": 94, "delta": 84}]},
            [{"proyecto": "A", "categoria": "X", "anterior": 20, "actual": 54, "delta": 84}],
            [],
        )


def test_cierre_consulta_por_proyecto_sqlserver_particiona_top_y_filtra(filtros):
    from sqlalchemy.dialects import mssql

    class Resultado:
        def mappings(self):
            return self
        def all(self):
            return [{"proyecto": "A", "categoria": "Indisponibilidad de BD",
                     "anterior": 12, "actual": 46, "delta": 34}]

    class Captura:
        sentencia = None
        def execute(self, sentencia):
            self.sentencia = sentencia
            return Resultado()

    db = Captura()
    filas = servicio.repo.cruces_principales_por_proyecto(
        db, filtros, date(2026, 9, 1), date(2026, 10, 1),
        date(2026, 11, 1), ["A", "B"], "tipo_incidente",
    )
    compilado = str(db.sentencia.compile(dialect=mssql.dialect()))
    assert filas[0]["delta"] == 34
    assert "row_number() OVER" in compilado
    assert "PARTITION BY" in compilado
    assert "Grupo_Resolutor" in compilado
    assert "proyecto IN" in compilado or "Proyecto" in compilado
    assert "posicion <= " in compilado


def test_cierre_muestra_documental_una_consulta_ordenada_sqlserver(filtros):
    from sqlalchemy.dialects import mssql

    class Resultado:
        def mappings(self): return self
        def all(self): return []

    class Captura:
        sentencia = None
        def execute(self, stmt):
            self.sentencia = stmt
            return Resultado()

    db = Captura()
    assert servicio.repo.muestras_documentales_proyectos(
        db, filtros, date(2026, 9, 1), date(2026, 10, 1),
        date(2026, 11, 1), ["LA POSITIVA"], limite_por_mes=120,
    ) == []
    texto = str(db.sentencia.compile(dialect=mssql.dialect()))
    assert "PARTITION BY" in texto
    assert "row_number() OVER" in texto
    assert "Causa" in texto and "Solucion" in texto
    assert "Ticket_ID" in texto
    assert "Grupo_Resolutor" in texto


def test_cierre_clasificador_documental_no_confunde_menciones_con_causa_confirmada():
    muestra = [
        {"mes": "anterior", "causa": "Sin evidencia técnica suficiente", "solucion": "Pendiente"},
        {"mes": "actual", "causa": "Bloqueo de sesiones durante ejecución", "solucion": "Revisión de índices y consultas lentas"},
        {"mes": "actual", "causa": "Tablespace con espacio insuficiente en HOST_SECRETO", "solucion": "backup y revisión"},
        {"mes": "actual", "causa": None, "solucion": ""},
    ]
    d = servicio._evidencia_documental(muestra)
    assert d["examinados_anterior"] == 1
    assert d["examinados_actual"] == 3
    assert d["causa_con_texto_anterior"] == 0
    assert d["causa_con_texto_actual"] == 2
    assert d["solucion_con_texto_actual"] == 2
    assert "capacidad_espacio" in {x["patron"] for x in d["categorias_causa"]}
    assert "bloqueos_concurrencia" in {x["patron"] for x in d["categorias_causa"]}
    assert "HOST_SECRETO" not in json.dumps(d)
    assert "no confirma causa raíz" in d["alcance"]


def test_cierre_contexto_documental_de_proyecto_privado_no_filtra_nombre_o_texto():
    evidencia = servicio._evidencia_documental([
        {"mes": "actual", "causa": "Bloqueo PRIVADO en servidor VISIBLE_SECRETO", "solucion": "Revisar timeout VISIBLE_SECRETO"}
    ])
    resultado = {
        "comparacion": {"tickets_anterior": 3, "tickets_actual": 4, "delta": 1, "periodo_anterior": "2026-09", "periodo_actual": "2026-10"},
        "proyectos": [{"evidencia_id": "P01", "nombre": "PROYECTO PRIVADO", "anterior": 3, "actual": 4, "delta": 1}],
        "tipos": [], "descripciones": [], "cruces_proyecto_tipo": [],
        "cruces_proyecto_descripcion": [], "evidencias_tecnicas": [],
        "explicaciones_por_proyecto": [{"proyecto": "PROYECTO PRIVADO", "evidencia_documental": evidencia}],
    }
    contexto = servicio._catalogo_diagnostico(resultado)
    cadena = json.dumps(contexto, ensure_ascii=False)
    assert '"dimension": "documentacion_de_tickets_por_proyecto"' in cadena
    assert '"proyecto_ref": "P01"' in cadena
    assert "PROYECTO PRIVADO" not in cadena
    assert "VISIBLE_SECRETO" not in cadena
    assert "bloqueos_concurrencia" in cadena
    hechos = servicio._hechos_locales(resultado)
    assert "E01" in hechos


def test_cierre_mitigacion_enriquece_contexto_sin_textos_confidenciales(filtros, monkeypatch):
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 10)
    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", lambda *a, **k: [
        {"descripcion": "ALERTA JVM Deadlocked Threads PRIVADO", "tickets": 10}])
    monkeypatch.setattr(servicio.repo, "desgloses_alertas", lambda *a: [])
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda *a, **k: [
        {"ticket_id": "TICKET_PRIVADO", "prioridad": "2-High", "descripcion": "JAVA deadlock",
         "detalle": "SERVIDOR_PRIVADO", "causa": "Bloqueo por concurrencia SERVIDOR_PRIVADO",
         "solucion": "Ajustar synchronized SERVIDOR_PRIVADO"}
    ])
    capturado = {}
    def responde(contexto, tarea):
        capturado.update(contexto)
        return ({"recomendaciones": [{"evidencia_id": "A01", "hipotesis": "Los hilos JVM podrían estar en contención.",
                 "accion": "Consultar thread dumps de JVM y monitores para ver bloqueos.",
                 "como_verificar": "Comparar thread dumps y el número de alertas relacionadas."}]}, "gpt-4o-mini")
    monkeypatch.setattr(proveedor, "solicitar_json", responde)
    respuesta = servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros))
    validada = MitigacionAlertasIAOut.model_validate(respuesta)
    a = validada.alertas[0]
    assert a.origen_recomendacion == "ia"
    assert a.evidencia_documental.causa_con_texto_actual == 1
    assert a.evidencia_documental.solucion_con_texto_actual == 1
    prompt = json.dumps(capturado, ensure_ascii=False)
    assert "bloqueos_concurrencia" in prompt
    for secreto in ("SERVIDOR_PRIVADO", "TICKET_PRIVADO", "ALERTA JVM Deadlocked Threads PRIVADO"):
        assert secreto not in prompt


def test_cierre_mitigacion_sql_coincide_ranking_y_filtro_explorador(filtros):
    from sqlalchemy.dialects import mssql

    class Resultado:
        def mappings(self): return self
        def all(self): return []
        def scalar_one(self): return 0

    class Captura:
        sentencia = None
        def execute(self, stmt):
            self.sentencia = stmt
            return Resultado()

    db = Captura()
    servicio.repo.alertas_mas_frecuentes(db, filtros, limite=3, buscar="JVM %")
    texto = str(db.sentencia.compile(dialect=mssql.dialect(), compile_kwargs={"literal_binds": True}))
    assert "ORDER BY" in texto and "DESC" in texto
    assert "Descripcion" in texto
    assert "JVM" in texto
    assert "Grupo_Resolutor" in texto


def test_cierre_diagnostico_real_usa_top_por_proyecto_y_documentacion(filtros, datos_mensuales, monkeypatch):
    """Prueba flujo completo con Session simulada y los repos nuevos."""
    invocaciones = []

    def cruces(_db, _filtros, _ini, _actual, _fin, proyectos, dimension):
        invocaciones.append((dimension, tuple(proyectos)))
        if dimension == "tipo_incidente":
            return [{"proyecto": "PROYECTO PRIVADO", "categoria": "CATEGORIA PRIVADA",
                     "anterior": 6, "actual": 12, "delta": 6}]
        return [{"proyecto": "PROYECTO PRIVADO", "categoria": "ALERTA PRIVADA",
                 "anterior": 1, "actual": 4, "delta": 3}]

    monkeypatch.setattr(servicio.repo, "cruces_principales_por_proyecto", cruces)
    monkeypatch.setattr(servicio.repo, "muestras_documentales_proyectos", lambda *_a: [
        {"proyecto": "PROYECTO PRIVADO", "mes": "anterior", "causa": "Sin evidencia", "solucion": "Pendiente"},
        {"proyecto": "PROYECTO PRIVADO", "mes": "actual",
         "causa": "Bloqueo de sesiones DATOS_PRIVADOS", "solucion": "Se revisó consulta DATOS_PRIVADOS"},
    ])
    monkeypatch.setattr(servicio.repo, "evolucion_mensual", lambda *_: [])
    recibida = {}
    def ia(contexto, tarea):
        recibida["prompt"] = contexto
        return ({
            "hallazgos": [{"evidencia_id": "E01", "interpretacion":
                            "Los campos Causa documentados contienen menciones de bloqueos, aún por confirmar."}],
            "hipotesis": [{"evidencia_id": "E01", "hipotesis":
                           "Las menciones podrían indicar incidencias recurrentes de concurrencia.",
                           "como_verificar": "Correlacionar sesiones bloqueadoras con logs y cronología de eventos."}],
            "acciones": [{"evidencia_id": "P01", "accion":
                         "Revisar el tipo principal y el resto de las categorías del proyecto.",
                         "entregable_verificable": "Matriz con cruces y evidencias verificadas por especialista."}],
        }, "gpt-4o-mini")
    monkeypatch.setattr(proveedor, "solicitar_json", ia)
    respuesta = servicio.diagnosticar_tendencias(object(), DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11"))
    validada = DiagnosticoTendenciasIAOut.model_validate(respuesta)
    assert validada.origen == "ia"
    assert len(invocaciones) == 2
    assert all(x[1] == ("PROYECTO PRIVADO",) for x in invocaciones)
    p = validada.explicaciones_por_proyecto[0]
    assert p.delta == 10
    assert p.factores[0].delta == 6
    assert p.otros_tipos_delta == 4
    assert p.evidencia_documental.causa_con_texto_actual == 1
    assert "bloqueos_concurrencia" in p.interpretacion
    assert validada.hipotesis[0].evidencia_id == "E01"
    cadena = json.dumps(recibida["prompt"], ensure_ascii=False)
    for secreto in ("PROYECTO PRIVADO", "CATEGORIA PRIVADA", "ALERTA PRIVADA", "DATOS_PRIVADOS"):
        assert secreto not in cadena


def test_cierre_seleccion_directa_de_descripcion_no_se_anula_por_busqueda_antigua(filtros, monkeypatch):
    capturada = {}
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 3)
    def tops(_db, f, limite, buscar):
        capturada["filtro_descripcion"] = f.descripcion
        capturada["buscar"] = buscar
        return []
    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", tops)
    resultado = servicio.mitigar_alertas(None, MitigacionAlertasIAIn(
        filtros=filtros, descripcion_objetivo="Alerta JVM", buscar="ORACLE"))
    assert capturada == {"filtro_descripcion": "Alerta JVM", "buscar": None}
    assert resultado["busqueda_aplicada"] is None


def test_fix_mitigacion_reutiliza_descripciones_exactas_del_explorador(filtros, monkeypatch):
    """Dos variantes mojibake de 91 tickets no deben sustituirse entre endpoints."""
    from app.repositories import incident_consolidated_ai_repository as ai_repo
    variante_explorador = "[LPS] EjecuciÃÂ³n"
    variante_otra = "[LPS] EjecuciÃ³n"
    llamadas = []

    def explorador(db, filtros, pagina, tamano, buscar):
        llamadas.append((pagina, tamano, buscar))
        return {"descripciones": [
            {"descripcion": variante_explorador, "total_tickets": 91},
            {"descripcion": variante_otra, "total_tickets": 91},
        ]}

    monkeypatch.setattr(ai_repo.base, "obtener_explorador_descripciones", explorador)
    respuesta = ai_repo.alertas_mas_frecuentes(None, filtros, limite=2)
    assert llamadas == [(1, 2, None)]
    assert respuesta == [
        {"descripcion": variante_explorador, "tickets": 91},
        {"descripcion": variante_otra, "tickets": 91},
    ]


def test_fix_orden_binario_explorador_consistente_con_descripciones_ambiguas(filtros):
    """Desempate binario explícito tanto con búsqueda como sin búsqueda."""
    from app.repositories import incident_consolidated_repository as repo_base
    from sqlalchemy.dialects import mssql

    class Resultado:
        def scalar_one(self): return 2
        def mappings(self): return self
        def all(self): return []

    class DB:
        consultas = None
        def __init__(self): self.consultas = []
        def execute(self, stmt):
            self.consultas.append(stmt)
            return Resultado()

    for buscar in (None, "LPS"):
        db = DB()
        repo_base.obtener_explorador_descripciones(db, filtros, pagina=1, tamano=3, buscar=buscar)
        consultas = [str(s.compile(dialect=mssql.dialect(), compile_kwargs={"literal_binds": True})) for s in db.consultas]
        assert any("Latin1_General_BIN2" in c for c in consultas)


# Fase 2C: Top 4, meses legibles y colacion binaria en origen SQL.
def test_fase2c_etiquetas_meses_castellano_sin_locale_del_servidor():
    assert servicio._nombre_mes("2026-09") == "Septiembre de 2026"
    assert servicio._nombre_mes("2026-10") == "Octubre de 2026"
    assert servicio._rango_meses_legible("2026-09", "2026-10") == "Septiembre y Octubre de 2026"
    assert servicio._rango_meses_legible("2025-12", "2026-01") == "Diciembre de 2025 y Enero de 2026"


def test_fase2c_resumen_y_hechos_no_exponen_codigo_mensual_en_narrativa():
    resultado = {
        "comparacion": {"periodo_anterior": "2026-09", "periodo_actual": "2026-10",
                        "tickets_anterior": 747, "tickets_actual": 890, "delta": 143},
        "proyectos": [{"nombre": "LA POSITIVA", "delta": 84}],
        "tipos": [{"nombre": "Indisponibilidad de BD", "delta": 52}],
        "explicaciones_por_proyecto": [{"factores": [
            {"dimension": "tipo_incidente", "nombre": "Indisponibilidad de BD", "delta": 34}],
            "otros_tipos_delta": 50}],
        "descripciones": [], "cruces_proyecto_tipo": [],
        "cruces_proyecto_descripcion": [], "evidencias_tecnicas": [],
    }
    resumen = servicio._resumen_incremento(resultado)
    assert "Entre Septiembre y Octubre de 2026" in resumen
    assert "747 a 890" in resumen
    assert "+143" in resumen
    assert "aportó +34" in resumen
    assert "2026-09" not in resumen
    assert "2026-10" not in resumen
    resultado["proyectos"] = []
    resultado["tipos"] = []
    assert "Septiembre de 2026" in servicio._hechos_locales(resultado)["T01"]


def test_fase2c_top4_acepta_limite_legacy_8_y_concilia_saldo(filtros, monkeypatch):
    from app.schemas.incident_consolidated_ai_schema import DiagnosticoTendenciasIAIn
    assert DiagnosticoTendenciasIAIn(filtros=filtros).limite_proyectos == 4
    filas_proyectos = [
        {"proyecto": "P1", "anterior": 10, "actual": 40, "delta": 30},
        {"proyecto": "P2", "anterior": 10, "actual": 30, "delta": 20},
        {"proyecto": "P3", "anterior": 10, "actual": 20, "delta": 10},
        {"proyecto": "P4", "anterior": 10, "actual": 18, "delta": 8},
        {"proyecto": "P5", "anterior": 10, "actual": 15, "delta": 5},
        {"proyecto": "P6", "anterior": 10, "actual": 8, "delta": -2},
    ]
    monkeypatch.setattr(servicio.repo, "totales_comparacion", lambda *_a: {
        "anterior": 60, "actual": 131, "fecha_ultima": date(2026, 10, 31)})
    def dims(_db, _filtros, _prev, _inicio, _fin, dimensiones, limite=None):
        return filas_proyectos if dimensiones == ("proyecto",) else []
    monkeypatch.setattr(servicio.repo, "comparar_dimensiones", dims)
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda *_a, **_kw: [])
    monkeypatch.setattr(proveedor, "solicitar_json", lambda *_a: (_ for _ in ()).throw(
        RuntimeError("OPENAI_API_KEY_NO_CARGADA")))
    resp = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-10", limite_proyectos=8))
    obj = DiagnosticoTendenciasIAOut.model_validate(resp)
    assert [p.nombre for p in obj.proyectos] == ["P1", "P2", "P3", "P4"]
    assert len(obj.explicaciones_por_proyecto) == 4
    assert obj.otros_proyectos_delta == 3
    assert obj.comparacion.delta == 71
    assert sum(p.delta for p in obj.proyectos) + obj.otros_proyectos_delta == 71
    assert obj.comparacion.periodo_anterior == "2026-09"  # contrato intacto
    assert obj.comparacion.periodo_anterior_nombre == "Septiembre de 2026"
    assert obj.comparacion.periodo_actual_nombre == "Octubre de 2026"
    assert "Septiembre y Octubre de 2026" in obj.resumen_ejecutivo


def test_fase2c_evolucion_contiene_etiquetas_sin_romper_claves(filtros, monkeypatch):
    monkeypatch.setattr(servicio.repo, "evolucion_mensual", lambda *_a: [
        {"anio": 2026, "mes": 9, "tickets": 747},
        {"anio": 2026, "mes": 10, "tickets": 890},
    ])
    datos = servicio._evolucion_ultimos_meses(
        object(), filtros, date(2026, 10, 1), date(2026, 11, 1))
    assert len(datos) == 6
    assert datos[-2]["periodo"] == "2026-09"
    assert datos[-2]["periodo_nombre"] == "Septiembre de 2026"
    assert datos[-1]["periodo"] == "2026-10"
    assert datos[-1]["periodo_nombre"] == "Octubre de 2026"
    assert datos[-1]["delta"] == 143


def test_fase2c_explorador_grupa_binario_y_busca_sin_collation_binaria(filtros):
    """La colacion debe afectar el SELECT de la clave, no solo el ORDER BY."""
    from app.repositories import incident_consolidated_repository as base_repo
    from sqlalchemy.dialects import mssql
    class R:
        def mappings(self): return self
        def all(self): return []
        def scalar_one(self): return 2
    class DB:
        def __init__(self): self.sentencias = []
        def execute(self, stmt):
            self.sentencias.append(stmt)
            return R()
    for buscar in (None, "JVM"):
        db = DB()
        base_repo.obtener_explorador_descripciones(db, filtros, buscar=buscar,
                                                   pagina=1, tamano=3)
        sql = "\n".join(str(stmt.compile(dialect=mssql.dialect())) for stmt in db.sentencias)
        assert "COLLATE Latin1_General_BIN2 AS descripcion" in sql
        assert "GROUP BY" in sql
        assert "ORDER BY" in sql
        if buscar:
            assert "LIKE" in sql
            # El buscador conserva su cotejamiento original (no se vuelve case-sensitive).
            assert "COLLATE Latin1_General_BIN2 LIKE" not in sql


def test_fase2c_seleccion_exacta_binaria_en_todas_las_muestras(filtros):
    from app.repositories import incident_consolidated_ai_repository as ai_repo
    from app.repositories import incident_consolidated_repository as base_repo
    from sqlalchemy.dialects import mssql
    filt = filtros.model_copy(update={"descripcion": "[LPS] EjecuciÃÂ³n"})
    class R:
        def scalar_one(self): return 91
        def mappings(self): return self
        def all(self): return []
    class DB:
        def __init__(self): self.sentencias = []
        def execute(self, stmt):
            self.sentencias.append(stmt)
            return R()
    db = DB()
    ai_repo.total_incidentes(db, filt)
    base_repo.obtener_tickets_para_patrones_ia(db, filt, limite=20)
    base_repo.obtener_explorador_descripciones(db, filt, tamano=3)
    sqls = [str(stmt.compile(dialect=mssql.dialect())) for stmt in db.sentencias]
    assert "Latin1_General_BIN2" in sqls[0]
    assert "Latin1_General_BIN2" in sqls[1]
    assert any("Latin1_General_BIN2" in sql for sql in sqls[2:])


def test_fase2c_verificacion_proyecto_diferencia_bloqueos_de_capacidad():
    doc = servicio._evidencia_documental([])
    bloqueo = servicio._verificacion_proyecto([
        {"dimension": "descripcion", "nombre": "ALERTA BLOQUEO BD", "delta": 7}
    ], doc)
    espacio = servicio._verificacion_proyecto([
        {"dimension": "descripcion", "nombre": "Tablespace de BD Lleno", "delta": 7}
    ], doc)
    assert bloqueo != espacio
    assert "sesiones bloqueadoras" in bloqueo
    assert "espacio" in espacio


# Cierre final: mismo universo + identidad UTF-16 + evidencia/prevencion concreta.

def test_cierre_final_explorador_desempata_por_bytes_y_no_por_collation_cultural(filtros):
    from app.repositories import incident_consolidated_repository as base_repo
    from sqlalchemy.dialects import mssql

    class Resultado:
        def mappings(self): return self
        def all(self): return []
        def scalar_one(self): return 0

    class DB:
        def __init__(self): self.sentencias = []
        def execute(self, stmt):
            self.sentencias.append(stmt)
            return Resultado()

    for buscar in (None, "Ejecuc"):
        db = DB()
        base_repo.obtener_explorador_descripciones(db, filtros, pagina=1, tamano=3, buscar=buscar)
        consultas = [str(x.compile(dialect=mssql.dialect())) for x in db.sentencias]
        sql = "\n".join(consultas)
        assert "AS NVARCHAR(1000)" in sql
        assert "COLLATE Latin1_General_BIN2 AS descripcion" in sql
        assert "AS VARBINARY(2000)" in sql
        assert "GROUP BY anon_" in sql and ".descripcion_bin" in sql
        assert ".descripcion_bin ASC" in sql
        assert "min(" in sql.lower()
        if buscar:
            assert "LIKE" in sql
            assert "COLLATE Latin1_General_BIN2 LIKE" not in sql


def test_cierre_final_explorador_identidad_binaria_reutilizada_en_mensual(filtros):
    from app.repositories import incident_consolidated_repository as base_repo
    from sqlalchemy.dialects import mssql

    variantes = ["[LPS] EjecuciÃ³n", "[LPS] EjecuciÃÂ³n"]

    class Resultado:
        def __init__(self, filas): self.filas = filas
        def mappings(self): return self
        def all(self): return self.filas

    class DB:
        def __init__(self): self.sentencias = []
        def execute(self, stmt):
            self.sentencias.append(stmt)
            if len(self.sentencias) == 1:
                return Resultado([
                    {"descripcion": variantes[0], "descripcion_bin": variantes[0].encode("utf-16-le"), "total_tickets": 91},
                    {"descripcion": variantes[1], "descripcion_bin": variantes[1].encode("utf-16-le"), "total_tickets": 91},
                ])
            return Resultado([{"descripcion": variantes[0], "anio": 2026, "mes": 10, "tickets": 91}])

    db = DB()
    salida = base_repo.obtener_explorador_descripciones(db, filtros, pagina=1, tamano=2)
    assert salida["total_descripciones"] == 2
    assert salida["descripciones"] == [
        {"descripcion": variantes[0], "total_tickets": 91},
        {"descripcion": variantes[1], "total_tickets": 91},
    ]
    assert variantes[0].encode("utf-16-le") != variantes[1].encode("utf-16-le")
    sql_mensual = str(db.sentencias[-1].compile(dialect=mssql.dialect()))
    assert ".descripcion_bin IN" in sql_mensual
    assert "GROUP BY" in sql_mensual and ".descripcion_bin" in sql_mensual
    assert "VARBINARY(2000)" in str(db.sentencias[0].compile(dialect=mssql.dialect()))


def test_cierre_final_alerta_desgloses_no_mezcla_variantes_unicode(filtros):
    from app.repositories import incident_consolidated_ai_repository as ai_repo
    from sqlalchemy.dialects import mssql

    class Resultado:
        def mappings(self): return self
        def all(self): return []
    class DB:
        def __init__(self): self.stmt = None
        def execute(self, stmt): self.stmt = stmt; return Resultado()

    db = DB()
    ai_repo.desgloses_alertas(db, filtros, ["EjecuciÃ³n", "EjecuciÃÂ³n"], "proyecto")
    sql = str(db.stmt.compile(dialect=mssql.dialect(), compile_kwargs={"literal_binds": True}))
    assert "CAST(anon_1.descripcion AS VARBINARY(2000)) IN" in sql
    assert "GROUP BY CAST(anon_1.descripcion AS VARBINARY(2000))" in sql
    assert "AS NVARCHAR(1000)" in sql
    assert "Ejecuci" in sql
    assert "FROM incident_consolidated" in sql


def test_cierre_final_muestra_y_total_filtran_misma_identidad_binaria(filtros):
    from app.repositories import incident_consolidated_ai_repository as ai_repo
    from app.repositories import incident_consolidated_repository as base_repo
    from sqlalchemy.dialects import mssql
    filtro = filtros.model_copy(update={"descripcion": "EjecuciÃÂ³n"})

    class Resultado:
        def scalar_one(self): return 91
        def mappings(self): return self
        def all(self): return []
    class DB:
        def __init__(self): self.sentencias = []
        def execute(self, stmt): self.sentencias.append(stmt); return Resultado()

    db = DB()
    ai_repo.total_incidentes(db, filtro)
    base_repo.obtener_tickets_para_patrones_ia(db, filtro, limite=10)
    for stmt in db.sentencias:
        sql = str(stmt.compile(dialect=mssql.dialect()))
        assert "VARBINARY(2000)" in sql
        assert "AS NVARCHAR(1000)" in sql


def test_cierre_final_plan_por_proyecto_distinto_segun_alerta():
    doc = servicio._evidencia_documental([])
    bloqueos = servicio._plan_proyecto([
        {"dimension": "descripcion", "nombre": "ALERTA BLOQUEO BD", "delta": 9}], doc)
    espacio = servicio._plan_proyecto([
        {"dimension": "descripcion", "nombre": "Tablespace 90 percent disco", "delta": 7}], doc)
    jvm = servicio._plan_proyecto([
        {"dimension": "descripcion", "nombre": "JVM Deadlocked Threads", "delta": 4}], doc)
    assert "sesiones bloqueadoras" in bloqueos["accion_recomendada"]
    assert "espacio" in espacio["accion_recomendada"]
    assert "thread dumps" in jvm["accion_recomendada"]
    assert "SQL_ID" not in jvm["accion_recomendada"]
    assert all(d["accion_preventiva"] and d["indicador_seguimiento"] for d in (bloqueos, espacio, jvm))


def test_cierre_final_proyectos_entregan_diagnostico_prevencion_indicador():
    items = servicio._explicaciones_proyecto(
        {"proyectos": [
            {"nombre": "LA POSITIVA", "anterior": 100, "actual": 184, "delta": 84},
            {"nombre": "SEDAPAL", "anterior": 20, "actual": 48, "delta": 28},
        ]},
        [{"proyecto": "LA POSITIVA", "categoria": "Indisponibilidad de BD",
          "anterior": 6, "actual": 40, "delta": 34},
         {"proyecto": "SEDAPAL", "categoria": "Alto Consumo de Disco",
          "anterior": 3, "actual": 38, "delta": 35}],
        [{"proyecto": "LA POSITIVA", "categoria": "ALERTA BLOQUEO BD",
          "anterior": 0, "actual": 7, "delta": 7},
         {"proyecto": "SEDAPAL", "categoria": "Tablespace 90 percent",
          "anterior": 1, "actual": 4, "delta": 3}],
    )
    assert len(items) == 2
    assert items[0]["delta"] == 84 and items[0]["factores"][0]["delta"] == 34
    assert items[1]["delta"] == 28 and items[1]["factores"][0]["delta"] == 35
    assert items[1]["otros_tipos_delta"] == -7
    assert "sesiones bloqueadoras" in items[0]["accion_recomendada"]
    assert "espacio" in items[1]["accion_recomendada"]
    assert "transacción" in items[0]["diagnostico_tecnico"].lower()
    assert items[0]["accion_preventiva"] and items[1]["indicador_seguimiento"]


def test_cierre_final_resumen_identifica_subidas_y_bajadas_mes_a_mes():
    datos = {
        "comparacion": {"periodo_anterior": "2026-09", "periodo_actual": "2026-10",
                         "tickets_anterior": 747, "tickets_actual": 890, "delta": 143},
        "proyectos": [], "tipos": [], "explicaciones_por_proyecto": [],
        "evolucion_mensual": [
            {"periodo": "2026-05", "tickets": 551, "delta": None},
            {"periodo": "2026-06", "tickets": 625, "delta": 74},
            {"periodo": "2026-07", "tickets": 786, "delta": 161},
            {"periodo": "2026-08", "tickets": 831, "delta": 45},
            {"periodo": "2026-09", "tickets": 747, "delta": -84},
            {"periodo": "2026-10", "tickets": 890, "delta": 143},
        ],
    }
    resumen = servicio._resumen_incremento(datos)
    assert "Septiembre y Octubre de 2026" in resumen
    assert "4 de 5" in resumen
    assert "Julio de 2026 (+161" in resumen
    assert "Septiembre de 2026 (-84" in resumen
    assert "2026-09" not in resumen


def test_cierre_final_schema_admite_campos_tecnicos_proyecto():
    from app.schemas.incident_consolidated_ai_schema import ExplicacionProyectoIA
    item = ExplicacionProyectoIA(
        proyecto="P", anterior=3, actual=5, delta=2,
        interpretacion="Variacion de 3 a 5", como_verificar="Revisar logs",
        diagnostico_tecnico="Posible bloqueo, sin confirmar",
        accion_recomendada="Correlacionar sesiones bloqueadoras",
        accion_preventiva="Optimizar si se confirma la causa",
        indicador_seguimiento="Alertas por semana",
    )
    assert item.diagnostico_tecnico and item.accion_preventiva


# Fase 2E: respuesta OpenAI intermitente y pertinencia de acciones JVM.

def test_fase2e_jvm_rechaza_accion_sql_aunque_hipotesis_mencione_jvm():
    perfil = servicio._perfil_alerta("Instana JVM Deadlocked Threads")
    recomendacion = {
        "hipotesis": "Los eventos podrían deberse a sincronización en JVM.",
        "accion_sugerida": "Evaluar las duraciones de las sesiones y los planes de ejecución.",
        "como_verificar": "Revisar la cronología de la JVM con el equipo técnico.",
    }
    assert not servicio._recomendacion_pertinente(perfil, recomendacion)
    recomendacion["accion_sugerida"] = "Revisar thread dumps, monitores y bloqueos de hilos JVM."
    assert servicio._recomendacion_pertinente(perfil, recomendacion)


def test_fase2e_diagnostico_reintenta_una_narrativa_invalida_y_acepta_la_segunda(
    filtros, datos_mensuales, monkeypatch
):
    solicitudes = []

    def fake(contexto, tarea):
        assert tarea == "tendencias"
        solicitudes.append(contexto)
        if len(solicitudes) == 1:
            return ({"hallazgos": [], "hipotesis": [], "acciones": []}, "gpt-4o-mini")
        return ({
            "hallazgos": [{"evidencia_id": "T01", "interpretacion":
                "La variación mensual concentra incidentes que requieren análisis técnico."}],
            "hipotesis": [],
            "acciones": [{"evidencia_id": "P01", "accion":
                "Comparar la concentración de incidentes y las alertas del proyecto.",
                "entregable_verificable": "Elaborar una matriz de eventos verificados por especialistas."}],
        }, "gpt-4o-mini")

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    r = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11"))
    assert r["origen"] == "ia"
    assert len(solicitudes) == 2
    assert "nota_revision" in solicitudes[1]


def test_fase2e_no_reintenta_interpretacion_no_sustentada(
    filtros, datos_mensuales, monkeypatch
):
    llamadas = []
    def fake(contexto, tarea):
        llamadas.append(contexto)
        return ({
            "hallazgos": [{"evidencia_id": "T01", "interpretacion":
                "El aumento refleja las preferencias de los usuarios."}],
            "hipotesis": [],
            "acciones": [{"evidencia_id": "T01", "accion":
                "Examinar los registros de eventos para verificar coincidencias.",
                "entregable_verificable": "Preparar una matriz de eventos y revisiones técnicas."}],
        }, "gpt-4o-mini")
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    r = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11"))
    assert r["origen"] == "reglas"
    assert len(llamadas) == 1


def test_fase2e_recomendacion_jvm_incorrecta_conserva_plan_seguro(filtros, monkeypatch):
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 10)
    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", lambda *_a, **_k: [
        {"descripcion": "Instana JVM Deadlocked Threads", "tickets": 10}])
    monkeypatch.setattr(servicio.repo, "desgloses_alertas", lambda *_a: [])
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda *_a, **_k: [])
    monkeypatch.setattr(proveedor, "solicitar_json", lambda *_: ({
        "recomendaciones": [{"evidencia_id": "A01", "hipotesis":
            "La sincronización JVM podría estar implicada en las alertas.",
            "accion": "Evaluar duraciones de sesiones y planes de ejecución SQL.",
            "como_verificar": "Cruzar logs de la JVM con las sesiones estudiadas."}]
    }, "gpt-4o-mini"))
    r = servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros))
    assert r["origen"] == "reglas"
    assert r["alertas"][0]["origen_recomendacion"] == "reglas"
    assert "thread dumps" in r["alertas"][0]["accion_sugerida"]
