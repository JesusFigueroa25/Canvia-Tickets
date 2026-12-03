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


# Contratos SIMULADOS completos de OpenAI para pruebas sin llamadas de red.
def _completar_ia(contexto: dict, tarea: str, original: dict) -> dict:
    salida = dict(original)
    if tarea == "tendencias":
        if "proyectos" not in salida:
            proyectos = []
            for evidencia in contexto.get("evidencias", []):
                codigo = evidencia.get("evidencia_id", "")
                if not codigo.startswith("P") or int(evidencia.get("delta") or 0) <= 0:
                    continue
                factores = evidencia.get("factores_por_proyecto") or []
                perfil = next((f.get("perfil_tecnico", {}) for f in factores
                               if f.get("dimension") == "descripcion"), {})
                categoria = perfil.get("categoria", "")
                if categoria in {"deadlock_jvm", "bloqueo_jvm"}:
                    accion = "Correlacionar thread dumps y monitores JVM con la cronología de los eventos."
                elif categoria == "capacidad":
                    accion = "Contrastar crecimiento de espacio y umbrales con el historial de alertas."
                elif categoria == "respaldo":
                    accion = "Correlacionar logs de respaldo y resultados de backup con las alertas."
                else:
                    accion = "Correlacionar sesiones, bloqueos y eventos de espera con los tickets identificados."
                proyectos.append({
                    "evidencia_id": codigo,
                    "diagnostico_tecnico": "Los registros muestran síntomas cuya relación requiere correlación técnica con los eventos.",
                    "accion_recomendada": accion,
                    "como_verificar": "Comparar cronología de alertas y registros conservados en una matriz auditable.",
                    "accion_preventiva": "Coordinar controles preventivos del componente confirmado tras aprobación técnica.",
                    "indicador_seguimiento": "Registrar alertas repetidas por semana y comparar su evolución después.",
                })
            salida["proyectos"] = proyectos
    elif tarea == "mitigacion":
        perfiles = {e["evidencia_id"]: (e.get("perfil_tecnico") or {}).get("categoria")
                    for e in contexto.get("evidencias", [])}
        for recomendacion in salida.get("recomendaciones", []):
            if perfiles.get(recomendacion.get("evidencia_id")) in {"deadlock_jvm", "bloqueo_jvm"}:
                recomendacion.setdefault(
                    "accion_preventiva", "Evaluar sincronización de hilos y orden de locks tras confirmar el bloqueo.")
                recomendacion.setdefault(
                    "indicador_seguimiento", "Comparar deadlocks JVM y tiempo de hilos bloqueados por semana.")
            else:
                recomendacion.setdefault(
                    "accion_preventiva", "Acordar mitigación preventiva basada en evidencias comprobadas y aprobación técnica.")
                recomendacion.setdefault(
                    "indicador_seguimiento", "Medir alertas repetidas por semana y duración de eventos observados.")
    return salida


def _mock_ia_completo(funcion):
    def respuesta(contexto, tarea):
        original, modelo = funcion(contexto, tarea)
        return _completar_ia(contexto, tarea, original), modelo
    return respuesta


def _ia_valida_mock(contexto, tarea):
    if tarea == "tendencias":
        contenido = {
            "hallazgos": [{"evidencia_id": "T01",
                           "interpretacion": "La variación mensual identifica una concentración de incidentes que requiere cotejo técnico."}],
            "hipotesis": [],
            "acciones": [{"evidencia_id": "T01",
                          "accion": "Correlacionar las aperturas de incidentes con las alertas del periodo analizado.",
                          "entregable_verificable": "Generar una matriz de eventos con evidencias revisadas por especialistas."}],
        }
    else:
        contenido = {"recomendaciones": []}
        for e in contexto.get("evidencias", []):
            categoria = e.get("perfil_tecnico", {}).get("categoria", "")
            if categoria in {"deadlock_jvm", "bloqueo_jvm"}:
                accion = "Correlacionar thread dumps y monitores de JVM con las alertas registradas."
            elif categoria == "capacidad":
                accion = "Contrastar la evolución del espacio y capacidad disponible con los eventos."
            elif categoria == "respaldo":
                accion = "Revisar los logs de backup y resultados de respaldo del periodo."
            else:
                accion = "Correlacionar sesiones y registros técnicos con la cronología de incidentes."
            contenido["recomendaciones"].append({
                "evidencia_id": e["evidencia_id"],
                "hipotesis": (
                    "Los eventos pueden indicar recurrencia de bloqueos de hilos JVM aún no confirmados."
                    if categoria in {"deadlock_jvm", "bloqueo_jvm"}
                    else "Los eventos podrían corresponder a una recurrencia del síntoma técnico mencionado."
                ),
                "accion": accion,
                "como_verificar": "Comparar los registros correspondientes con la cronología de los incidentes.",
            })
    return _completar_ia(contexto, tarea, contenido), "gpt-4o-mini"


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

    with pytest.raises(servicio.IAObligatoriaNoDisponible, match="OPENAI_API_KEY_NO_CARGADA"):
        servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2026-11", limite_proyectos=1,
        ))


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

    monkeypatch.setattr(proveedor, "solicitar_json", _mock_ia_completo(modelo_simulado))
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

    monkeypatch.setattr(proveedor, "solicitar_json", _mock_ia_completo(fake))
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
    assert capturado["text"]["format"]["type"] == "json_schema"
    assert capturado["text"]["format"]["strict"] is True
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
    assert argumentos["text"]["format"]["type"] == "json_schema"
    assert argumentos["text"]["format"]["strict"] is True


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
                     "como_verificar": "Entregar una matriz de eventos y registros confirmados.",
                     "accion_preventiva": "Aplicar controles preventivos tras investigar los eventos técnicos.",
                     "indicador_seguimiento": "Monitorear la cantidad semanal de eventos tras la mitigación."}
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
                    "proyectos": _completar_ia(contexto, "tendencias", {})["proyectos"],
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
            assert kwargs["response_format"]["type"] == "json_schema"
            assert kwargs["response_format"]["json_schema"]["strict"] is True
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


def test_fase14_narrativa_no_sustentada_falla_sin_fallback(filtros, datos_mensuales, monkeypatch):
    monkeypatch.setattr(proveedor, "solicitar_json", lambda *_: ({
        "hallazgos": [{"evidencia_id": "T01", "interpretacion":
                      "El crecimiento refleja las preferencias de los usuarios."}],
        "hipotesis": [],
        "acciones": [{"evidencia_id": "T01", "accion":
                     "Comparar las categorías de incidentes y revisar eventos técnicos.",
                     "entregable_verificable":
                     "Matriz de incidentes relacionados revisada por un especialista."}],
    }, "gpt-4o-mini"))
    with pytest.raises(servicio.IAObligatoriaNoDisponible, match="NARRATIVA_IA_NO_SUSTENTADA"):
        servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2026-11"
        ))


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
    monkeypatch.setattr(proveedor, "solicitar_json", _ia_valida_mock)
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

    monkeypatch.setattr(proveedor, "solicitar_json", _mock_ia_completo(modelo))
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
    monkeypatch.setattr(proveedor, "solicitar_json", _ia_valida_mock)
    respuesta = servicio.mitigar_alertas(None, MitigacionAlertasIAIn(
        filtros=filtros, limite=3, buscar=" JVM "))
    validada = MitigacionAlertasIAOut.model_validate(respuesta)
    assert parametros == {"limite": 3, "buscar": "JVM"}
    assert validada.busqueda_aplicada == "JVM"
    assert "thread dumps" in validada.alertas[0].accion_sugerida
    assert validada.alertas[0].origen_recomendacion == "ia"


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
    with pytest.raises(servicio.IAObligatoriaNoDisponible, match="RECOMENDACIONES_IA_INCOMPLETAS"):
        servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros))


def test_alcance_real_serie_de_seis_meses_sin_modificar_comparacion(filtros, datos_mensuales, monkeypatch):
    monkeypatch.setattr(proveedor, "solicitar_json", _ia_valida_mock)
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
    monkeypatch.setattr(proveedor, "solicitar_json", _mock_ia_completo(responde))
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
                         "Correlacionar sesiones y bloqueos con los tickets y su cronología.",
                         "entregable_verificable": "Matriz con cruces y evidencias verificadas por especialista."}],
        }, "gpt-4o-mini")
    monkeypatch.setattr(proveedor, "solicitar_json", _mock_ia_completo(ia))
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
    assert "bloqueos o concurrencia" in p.interpretacion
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
        "tipos": [{"nombre": "Indisponibilidad de BD", "evidencia_id": "K01", "anterior": 20, "actual": 72, "delta": 52}],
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
    monkeypatch.setattr(proveedor, "solicitar_json", _ia_valida_mock)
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

    monkeypatch.setattr(proveedor, "solicitar_json", _mock_ia_completo(fake))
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
    monkeypatch.setattr(proveedor, "solicitar_json", _mock_ia_completo(fake))
    with pytest.raises(servicio.IAObligatoriaNoDisponible):
        servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2026-11"))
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
    with pytest.raises(servicio.IAObligatoriaNoDisponible):
        servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros))

# Fase 2F: contexto documental más completo, manteniendo privacidad y contratos.

def test_fase2f_documentacion_distingue_detalle_causa_y_solucion():
    muestra = [
        {"mes": "anterior", "detalle": "Espacio de tablespace bajo", "causa": "Sin evidencia técnica suficiente", "solucion": "Pendiente"},
        {"mes": "actual", "detalle": "Bloqueo en consulta de base de datos", "causa": "Bloqueo de sesiones", "solucion": "Revisión de bloqueo y consultas"},
        {"mes": "actual", "detalle": "Disco lleno en tablespace", "causa": "Espacio sin capacidad", "solucion": "Se liberó espacio en disco"},
    ]
    doc = servicio._evidencia_documental(muestra)
    assert doc["examinados_actual"] == 2
    assert doc["detalle_con_texto_actual"] == 2
    assert doc["causa_con_texto_anterior"] == 0
    assert doc["solucion_con_texto_actual"] == 2
    assert {x["patron"] for x in doc["categorias_detalle"]} >= {"capacidad_espacio", "bloqueos_concurrencia"}
    assert {x["patron"] for x in doc["coincidencias_causa_solucion"]} >= {"capacidad_espacio", "bloqueos_concurrencia"}
    assert "no confirma causa raíz" in doc["alcance"]


def test_fase2f_coincidencia_documental_exige_mismo_ticket_y_campo():
    doc = servicio._evidencia_documental([
        {"mes": "actual", "detalle": "Bloqueo de sesiones", "causa": "Bloqueo de sesiones", "solucion": "Reinicio de servicios"},
        {"mes": "actual", "detalle": "Backup realizado", "causa": "Espacio en disco", "solucion": "Liberar espacio en disco"},
        {"mes": "actual", "detalle": "Timeout de sesión", "causa": "Bloqueo reportado", "solucion": "Configuración aplicada"},
    ])
    coincidentes = {item["patron"]: item["actual"] for item in doc["coincidencias_causa_solucion"]}
    assert coincidentes.get("bloqueos_concurrencia", 0) == 0
    assert coincidentes["capacidad_espacio"] == 1


def test_fase2f_contexto_documental_con_denominador_no_extrapola():
    doc = servicio._evidencia_documental([
        {"mes": "actual", "detalle": "Revisión de bloqueo de sesiones", "causa": "Bloqueo de transacciones", "solucion": "Revisión de SQL"},
        {"mes": "actual", "detalle": "Sesión reportada sin indicios", "causa": "Sin evidencia técnica suficiente", "solucion": "Pendiente"},
    ])
    frase = servicio._contexto_documental_concreto(doc, "bloqueos_bd")
    assert "1 de 2 tickets examinados" in frase
    assert "bloqueos o concurrencia" in frase
    assert "causa raíz" not in frase
    assert "1 de 2" not in servicio._contexto_documental_concreto(doc, "deadlock_jvm")


def test_fase2f_repo_documentacion_trae_detalle_sin_consultar_texto_completo(filtros):
    from app.repositories import incident_consolidated_ai_repository as repo_ia
    from sqlalchemy.dialects import mssql

    class DummyDB:
        def execute(self, consulta):
            self.sql = str(consulta.compile(dialect=mssql.dialect(), compile_kwargs={"literal_binds": True})).lower()
            return self
        def mappings(self): return self
        def all(self): return []

    db = DummyDB()
    repo_ia.muestras_documentales_proyectos(
        db, filtros, date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1),
        ["PROYECTO PRIVADO"], limite_por_mes=3,
    )
    assert "detalle" in db.sql
    assert "substring" in db.sql
    assert "causa" in db.sql and "solucion" in db.sql
    assert "row_number() over" in db.sql


def test_fase2f_catalogo_openai_separa_campos_y_no_expone_documentos():
    doc = servicio._evidencia_documental([
        {"mes": "actual", "detalle": "Bloqueo en HOST_SECRETO", "causa": "Bloqueo interno de servidor HOST_SECRETO", "solucion": "Revisar bloqueo HOST_SECRETO"},
    ])
    resultado = {
        "comparacion": {"tickets_anterior": 1, "tickets_actual": 2, "delta": 1},
        "proyectos": [{"evidencia_id": "P01", "nombre": "CLIENTE PRIVADO", "anterior": 1, "actual": 2, "delta": 1}],
        "explicaciones_por_proyecto": [{"proyecto": "CLIENTE PRIVADO", "evidencia_documental": doc}],
        "tipos": [], "descripciones": [], "cruces_proyecto_tipo": [],
        "cruces_proyecto_descripcion": [], "evidencias_tecnicas": [],
    }
    cadena = json.dumps(servicio._catalogo_diagnostico(resultado), ensure_ascii=False)
    assert "categorias_detalle" in cadena
    assert "coincidencias_documentadas" in cadena
    assert "bloqueos_concurrencia" in cadena
    assert "HOST_SECRETO" not in cadena
    assert "CLIENTE PRIVADO" not in cadena


def test_fase2f_referencia_proyecto_generica_tiene_plan_especifico():
    resultado = {
        "comparacion": {"periodo_anterior": "2026-09", "periodo_actual": "2026-10",
                       "tickets_anterior": 30, "tickets_actual": 40, "delta": 10},
        "proyectos": [{"evidencia_id": "P01", "nombre": "PROYECTO LOCAL", "anterior": 20, "actual": 30, "delta": 10}],
        "tipos": [], "descripciones": [], "cruces_proyecto_tipo": [],
        "cruces_proyecto_descripcion": [], "evidencias_tecnicas": [],
        "explicaciones_por_proyecto": [{"proyecto": "PROYECTO LOCAL", "factores": [],
            "diagnostico_tecnico": "El título apunta a bloqueos de sesiones y requiere correlación con eventos de base de datos.",
            "accion_recomendada": "Capturar sesiones bloqueadoras y duración de las transacciones durante la alerta.",
            "como_verificar": "Matriz de sesiones y cronología verificada con especialista.",
            "otros_tipos_delta": 10}],
    }
    narrativa = {
        "hallazgos": [{"evidencia_id": "P01", "interpretacion":
            "El incremento requiere analizar mejor las categorías para entender las causas."}],
        "hipotesis": [],
        "acciones": [{"evidencia_id": "P01", "accion":
            "Realizar un análisis de los tipos y categorías de incidentes.",
            "entregable_verificable": "Elaborar un informe técnico sobre las categorías afectadas."}],
    }
    # La validación ya NO reemplaza una acción IA vaga por un plan local.
    with pytest.raises(ValueError, match="PROYECTOS_IA_INCOMPLETOS"):
        servicio._incorporar_ia_diagnostico(resultado, narrativa)


def test_fase2f_muletilla_eliminada_sin_borrar_requerimiento_validacion():
    narrativa = {"recomendaciones": [{"evidencia_id": "A01",
        "hipotesis": "La concurrencia entre sesiones podría contribuir a los tiempos elevados, aunque no se ha validado una causa técnica concreta.",
        "accion": "Revisar las sesiones activas y las esperas registradas durante el evento.",
        "como_verificar": "Correlacionar tiempos de consulta y esperas con registros temporales.",
        "accion_preventiva": "Ajustar controles de concurrencia tras la verificación técnica.",
        "indicador_seguimiento": "Revisar alertas semanales y duración de incidentes relacionados."}]}
    recomendacion = servicio._validar_recomendaciones(narrativa, {"A01"})["A01"]
    assert "aunque no se ha validado" not in recomendacion["hipotesis"]
    assert "La concurrencia entre sesiones" in recomendacion["hipotesis"]


def test_fase2f_mitigacion_contexto_tecnico_en_hipotesis_y_sin_textos_libres(filtros, monkeypatch):
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 2)
    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", lambda *_a, **_k: [
        {"descripcion": "Alerta sesiones alto tiempo ejecución", "tickets": 2}])
    monkeypatch.setattr(servicio.repo, "desgloses_alertas", lambda *_a: [])
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda *_a, **_k: [
        {"ticket_id": "T-PRIVADO", "prioridad": "2-High", "descripcion": "Alerta sesiones alto tiempo ejecución",
         "detalle": "Bloqueo de sesiones en HOST_SECRETO", "causa": "Bloqueo de sesiones HOST_SECRETO",
         "solucion": "Investigación de consulta HOST_SECRETO"},
        {"ticket_id": "T-PRIVADO2", "prioridad": "3-Medium", "descripcion": "Alerta sesiones alto tiempo ejecución",
         "detalle": "Timeout de sesión", "causa": "Sin evidencia técnica suficiente", "solucion": "Pendiente"},
    ])
    observado = {}
    def proveedor_fake(contexto, tarea):
        observado["contexto"] = contexto
        return ({"recomendaciones": [{"evidencia_id": "A01",
            "hipotesis": "La concurrencia y las esperas podrían extender la duración de las sesiones.",
            "accion": "Identificar sesiones con mayor duración y sus eventos de espera.",
            "como_verificar": "Correlacionar métricas de sesiones con las horas de los tickets."}]}, "gpt-4o-mini")
    monkeypatch.setattr(proveedor, "solicitar_json", _mock_ia_completo(proveedor_fake))
    r = servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros))
    a = r["alertas"][0]
    assert r["origen"] == "ia"
    assert a["evidencia_documental"]["detalle_con_texto_actual"] == 2
    assert "1 de 2 tickets" in a["hipotesis"]
    contexto = json.dumps(observado["contexto"], ensure_ascii=False)
    assert "HOST_SECRETO" not in contexto
    assert "T-PRIVADO" not in contexto
    assert "detalles_documentados_catalogo" in contexto


def test_fase2f_schema_evidencia_documental_no_rompe_campos_previos():
    from app.schemas.incident_consolidated_ai_schema import EvidenciaDocumentalIA
    antiguo = EvidenciaDocumentalIA.model_validate({"examinados_actual": 10, "causa_con_texto_actual": 3})
    assert antiguo.detalle_con_texto_actual == 0
    assert antiguo.categorias_detalle == []
    assert antiguo.coincidencias_causa_solucion == []


def test_fase2f_pertinencia_accion_requiere_tecnologia_del_perfil():
    casos = (
        ({"categoria": "capacidad"}, "Examinar los incidentes del periodo", False),
        ({"categoria": "capacidad"}, "Contrastar el crecimiento y umbral de espacio del tablespace", True),
        ({"categoria": "respaldo"}, "Revisar incidencias de la infraestructura", False),
        ({"categoria": "respaldo"}, "Revisar los logs de backup y los resultados de restauración", True),
        ({"categoria": "conectividad"}, "Examinar los datos disponibles", False),
        ({"categoria": "conectividad"}, "Revisar timeout de conexión y estado del listener", True),
    )
    for perfil, accion, esperado in casos:
        assert servicio._recomendacion_pertinente(perfil, {
            "hipotesis": "Mención genérica aún sin corroborar",
            "accion_sugerida": accion,
            "como_verificar": "Preparar evidencia temporal auditada",
        }) is esperado


def test_fase2f_no_clasifica_jvm_generico_como_sincronizacion_confirmada():
    doc = servicio._evidencia_documental([
        {"mes": "actual", "detalle": "Alerta genérica JVM por revisar", "causa": "Error en módulo JVM", "solucion": "Revisión del proceso JVM"},
    ])
    assert "sincronizacion_jvm" not in {f["patron"] for f in doc["categorias_causa"]}
    assert doc["coincidencias_causa_solucion"] == []


def test_fase2f_fallback_entrega_acciones_por_proyecto_en_lugar_de_una_generica():
    resultado = {
        "comparacion": {"periodo_anterior": "2026-09", "periodo_actual": "2026-10",
                       "tickets_anterior": 10, "tickets_actual": 20, "delta": 10},
        "proyectos": [
            {"evidencia_id": "P01", "nombre": "PROY A", "anterior": 4, "actual": 12, "delta": 8},
            {"evidencia_id": "P02", "nombre": "PROY B", "anterior": 3, "actual": 5, "delta": 2},
        ],
        "tipos": [], "descripciones": [], "cruces_proyecto_tipo": [],
        "cruces_proyecto_descripcion": [], "evidencias_tecnicas": [],
        "explicaciones_por_proyecto": [
            {"proyecto": "PROY A", "factores": [], "otros_tipos_delta": 8,
             "diagnostico_tecnico": "El síntoma es un bloqueo de sesiones; se requiere contraste temporal.",
             "accion_recomendada": "Capturar las sesiones bloqueadoras y los tiempos de espera.",
             "como_verificar": "Matriz de bloqueos y cronología de logs."},
            {"proyecto": "PROY B", "factores": [], "otros_tipos_delta": 2,
             "diagnostico_tecnico": "Se documentan alertas de capacidad y espacio.",
             "accion_recomendada": "Revisar consumo de tablespace y métricas de espacio.",
             "como_verificar": "Informe de capacidad por volumen y fecha."},
        ],
    }
    servicio._fallback_diagnostico(resultado)
    assert [a["evidencia_id"] for a in resultado["acciones"]] == ["P01", "P02"]
    assert "sesiones bloqueadoras" in resultado["acciones"][0]["accion"]
    assert "tablespace" in resultado["acciones"][1]["accion"]
    assert len(resultado["hallazgos"]) == 3

# Fase 2G — La interpretación IA es obligatoria: nunca devolver respuestas por reglas.

def test_ia_obligatoria_mitigacion_sin_proveedor_no_devuelve_reglas(filtros, monkeypatch):
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 9)
    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", lambda *_a, **_k: [
        {"descripcion": "JVM Deadlocked Threads", "tickets": 9}])
    monkeypatch.setattr(servicio.repo, "desgloses_alertas", lambda *_: [])
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda *_a, **_kw: [])
    monkeypatch.setattr(proveedor, "solicitar_json", lambda *_: (_ for _ in ()).throw(
        RuntimeError("OPENAI_API_KEY_NO_CARGADA")))
    with pytest.raises(servicio.IAObligatoriaNoDisponible, match="OPENAI_API_KEY_NO_CARGADA"):
        servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros))


def test_ia_obligatoria_tendencias_incompletas_reintenta_y_rechaza(filtros, datos_mensuales, monkeypatch):
    llamadas = []
    def fake(contexto, tarea):
        llamadas.append(contexto)
        return ({"hallazgos": [{"evidencia_id": "T01",
                  "interpretacion": "Se observa concentración en los incidentes registrados."}],
                 "acciones": [{"evidencia_id": "T01",
                  "accion": "Correlacionar sesiones y registros de alerta por fecha.",
                  "entregable_verificable": "Matriz correlacionada con la hora del incidente."}],
                 "hipotesis": [], "proyectos": []}, "gpt-4o-mini")
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    with pytest.raises(servicio.IAObligatoriaNoDisponible, match="PROYECTOS_IA_INCOMPLETOS"):
        servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2026-11"))
    assert len(llamadas) == 6  # inicial + tres P01 y dos intentos de campo puntual
    assert all(c.get("modo_generacion") == "solo_campo_proyecto" for c in llamadas[4:])
    assert all(c.get("campo_pendiente") == "diagnostico_tecnico" for c in llamadas[4:])
    assert all(c.get("ids_proyectos_requeridos") == ["P01"] for c in llamadas[1:])


def test_ia_obligatoria_proyecto_explicacion_y_prevencion_son_del_modelo(filtros, datos_mensuales, monkeypatch):
    def fake(contexto, tarea):
        salida, modelo = _ia_valida_mock(contexto, tarea)
        assert salida["proyectos"]
        salida["proyectos"][0].update({
            "diagnostico_tecnico": "Hipótesis IA sobre recurrencia de sesiones pendientes de contrastar.",
            "accion_recomendada": "Correlacionar sesiones bloqueadas con registros de espera observados.",
            "como_verificar": "Contrastar los registros de sesiones con la cronología de alertas.",
            "accion_preventiva": "Evaluar prevención de contención con pruebas controladas y autorización.",
            "indicador_seguimiento": "Registrar duración semanal de esperas y recurrencia de alertas.",
        })
        return salida, modelo
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    respuesta = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11"))
    assert respuesta["origen"] == "ia"
    p = respuesta["explicaciones_por_proyecto"][0]
    assert p["diagnostico_tecnico"].startswith("Hipótesis IA")
    assert p["accion_preventiva"].startswith("Evaluar prevención")
    assert "Hipótesis IA" in p["interpretacion"]
    assert respuesta["hallazgos"][0]["interpretacion"]
    assert respuesta["acciones"][0]["accion"]


def test_ia_obligatoria_mitigacion_recomendacion_faltante_no_llega_a_frontend(filtros, monkeypatch):
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 20)
    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", lambda *_a, **_kw: [
        {"descripcion": "Sesiones alto tiempo ejecución", "tickets": 15},
        {"descripcion": "JVM Deadlocked Threads", "tickets": 5},
    ])
    monkeypatch.setattr(servicio.repo, "desgloses_alertas", lambda *_: [])
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda *_a, **_kw: [])
    llamadas = []
    def fake(contexto, tarea):
        llamadas.append(contexto)
        contenido, modelo = _ia_valida_mock(contexto, tarea)
        # Simula un proveedor que persiste en omitir A02 aun cuando el servicio
        # lo solicite por separado, por lo que nunca se debe publicar el Top parcial.
        contenido["recomendaciones"] = [
            rec for rec in contenido["recomendaciones"] if rec["evidencia_id"] != "A02"
        ]
        return contenido, modelo
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    with pytest.raises(servicio.IAObligatoriaNoDisponible, match="RECOMENDACIONES_IA_INCOMPLETAS"):
        servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros))
    assert len(llamadas) == 3


def test_ia_obligatoria_mitigacion_recupera_segunda_respuesta_completa(filtros, monkeypatch):
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 8)
    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", lambda *_a, **_kw: [
        {"descripcion": "JVM Deadlocked Threads", "tickets": 8}])
    monkeypatch.setattr(servicio.repo, "desgloses_alertas", lambda *_: [])
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda *_a, **_kw: [])
    solicitudes = []
    def fake(contexto, tarea):
        solicitudes.append(contexto)
        contenido, modelo = _ia_valida_mock(contexto, tarea)
        if len(solicitudes) == 1:
            contenido["recomendaciones"][0].pop("accion_preventiva")
        return contenido, modelo
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    resp = servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros))
    assert len(solicitudes) == 2
    assert resp["origen"] == "ia"
    assert all(a["origen_recomendacion"] == "ia" for a in resp["alertas"])
    assert resp["alertas"][0]["accion_preventiva"]
    assert resp["alertas"][0]["indicador_seguimiento"]


def test_ia_obligatoria_proveedor_pide_las_cinco_piezas_y_acepta_top4():
    assert '"proyectos"' in proveedor._FORMATO_TENDENCIAS
    assert '"accion_recomendada"' in proveedor._FORMATO_TENDENCIAS
    assert '"accion_preventiva"' in proveedor._FORMATO_TENDENCIAS
    assert '"indicador_seguimiento"' in proveedor._FORMATO_TENDENCIAS
    assert '"accion_preventiva"' in proveedor._FORMATO_MITIGACION
    assert '"indicador_seguimiento"' in proveedor._FORMATO_MITIGACION
    ids = ["P01", "P02", "P03", "P04"]
    datos = {"evidencias": [{"evidencia_id": i, "delta": 1} for i in ids]}
    reducido = proveedor._contexto_tendencias_compacto(datos, minimo=True)
    assert [x["evidencia_id"] for x in reducido["evidencias"]] == ids


def test_ia_obligatoria_controlador_declara_error_503_sin_filtrar_datos():
    import ast
    from pathlib import Path
    ruta = Path(__file__).parent.parent / "app" / "controllers" / "incident_consolidated_controller.py"
    contenido = ruta.read_text(encoding="utf-8")
    ast.parse(contenido)
    assert contenido.count("except incident_consolidated_ai_service.IAObligatoriaNoDisponible") == 2
    assert contenido.count("status_code=503") == 2
    assert "IA_OBLIGATORIA_NO_DISPONIBLE" in contenido

# Fase 2H — Respuesta estructurada OpenAI y recuperación de fallos 503.

def test_fase2h_esquemas_estrictos_requieren_todos_los_campos():
    for tarea in ('tendencias', 'mitigacion'):
        formato = proveedor._formato_estricto(tarea)
        assert formato['type'] == 'json_schema'
        assert formato['strict'] is True
        esquema = formato['schema']
        assert esquema['additionalProperties'] is False
        assert set(esquema['required']) == set(esquema['properties'])
        for prop in esquema['properties'].values():
            assert prop['type'] == 'array'
            item = prop['items']
            assert item['type'] == 'object'
            assert item['additionalProperties'] is False
            assert set(item['required']) == set(item['properties'])
    campos_proyecto = proveedor._ESQUEMA_TENDENCIAS['properties']['proyectos']['items']['required']
    assert {'diagnostico_tecnico','accion_recomendada','como_verificar','accion_preventiva','indicador_seguimiento'} <= set(campos_proyecto)


def test_fase2h_proveedor_recupera_json_invalido_sin_reglas(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace
    entradas = []

    class FakeResponses:
        def create(self, **kwargs):
            entradas.append(kwargs)
            if len(entradas) == 1:
                return SimpleNamespace(status='completed', output_text='{"hallazgos":')
            return SimpleNamespace(status='completed', output_text=json.dumps({
                'hallazgos': [], 'hipotesis': [], 'acciones': [], 'proyectos': [],
            }))

    class FakeOpenAI:
        def __init__(self, **kwargs): self.responses = FakeResponses()

    monkeypatch.setenv('OPENAI_API_KEY', 'sk-ficticia')
    monkeypatch.setenv('OPENAI_MODEL_INCIDENTES', 'gpt-4o-mini')
    monkeypatch.setitem(sys.modules, 'openai', types.SimpleNamespace(OpenAI=FakeOpenAI))
    datos, modelo = proveedor.solicitar_json({
        'evidencias': [
            {'evidencia_id': 'T01', 'delta': 1},
            {'evidencia_id': 'P01', 'delta': 1},
        ],
        'ids_proyectos_requeridos': ['P01'],
        'nota_revision': 'Asegura todos los campos.',
    }, 'tendencias')
    assert len(entradas) == 2
    assert modelo == 'gpt-4o-mini'
    assert datos['hallazgos'] == []
    assert entradas[1]['text']['format']['strict'] is True
    compacto = json.loads(entradas[1]['input'])
    assert compacto['ids_proyectos_requeridos'] == ['P01']
    assert compacto['nota_revision'] == 'Asegura todos los campos.'


def test_fase2h_proveedor_recupera_respuesta_incompleta(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace
    veces = []

    class FakeResponses:
        def create(self, **kwargs):
            veces.append(kwargs)
            if len(veces) == 1:
                return SimpleNamespace(status='incomplete', output_text='')
            return SimpleNamespace(status='completed', output_text=json.dumps({
                'hallazgos': [], 'hipotesis': [], 'acciones': [], 'proyectos': [],
            }))

    class FakeOpenAI:
        def __init__(self, **kwargs): self.responses = FakeResponses()

    monkeypatch.setenv('OPENAI_API_KEY', 'sk-ficticia')
    monkeypatch.setitem(sys.modules, 'openai', types.SimpleNamespace(OpenAI=FakeOpenAI))
    datos, _ = proveedor.solicitar_json({'evidencias': [{'evidencia_id': 'T01'}]}, 'tendencias')
    assert datos['proyectos'] == []
    assert len(veces) == 2


def test_fase2h_no_reintenta_refusal(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace
    contador = []

    class FakeResponses:
        def create(self, **kwargs):
            contador.append(kwargs)
            return SimpleNamespace(status='completed', output_text='', output=[
                SimpleNamespace(content=[SimpleNamespace(type='refusal')]),
            ])

    class FakeOpenAI:
        def __init__(self, **kwargs): self.responses = FakeResponses()

    monkeypatch.setenv('OPENAI_API_KEY', 'sk-ficticia')
    monkeypatch.setitem(sys.modules, 'openai', types.SimpleNamespace(OpenAI=FakeOpenAI))
    with pytest.raises(RuntimeError, match='OPENAI_RECHAZO_CONTENIDO'):
        proveedor.solicitar_json({'evidencias': [{'evidencia_id': 'T01'}]}, 'tendencias')
    assert len(contador) == 1


def test_fase2h_error_de_json_tiene_codigo_seguro():
    with pytest.raises(RuntimeError, match='OPENAI_JSON_INVALIDO') as error:
        proveedor._leer_json_respuesta('{"incompleto":')
    assert proveedor.codigo_error(error.value) == 'OPENAI_JSON_INVALIDO'
    assert 'incompleto' not in str(error.value)


def test_fase2h_construye_contexto_tendencias_con_ids_obligatorios(filtros, datos_mensuales, monkeypatch):
    capturado = {}
    def fake(contexto, tarea):
        capturado.update(contexto)
        return _ia_valida_mock(contexto, tarea)
    monkeypatch.setattr(proveedor, 'solicitar_json', fake)
    servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo='2026-11'))
    assert capturado['ids_proyectos_requeridos'] == ['P01']
    assert not any('PROYECTO PRIVADO' in str(valor) for valor in capturado.values())


# Fase 2I: recomendaciones contextuales por múltiples factores reales.

def _proyecto_para_ia(*factores):
    return {"proyecto": "PROYECTO LOCAL NO EXPUESTO", "factores": list(factores)}


def _texto_proyecto_ia(accion):
    return {
        "evidencia_id": "P01",
        "diagnostico_tecnico": "Existen síntomas reportados que deben relacionarse con los eventos técnicos.",
        "accion_recomendada": accion,
        "como_verificar": "Conservar métricas y registros asociados a las alertas del período.",
        "accion_preventiva": "Coordinar una corrección preventiva condicionada a pruebas y aprobación.",
        "indicador_seguimiento": "Medir alertas semanales y comparar la evolución después de la mejora.",
    }


def test_fase2i_reconoce_todas_las_alertas_del_proyecto_y_no_solo_primera():
    p = _proyecto_para_ia(
        {"dimension": "descripcion", "nombre": "Alerta Sesiones Alto Tiempo Ejecucion", "delta": 12},
        {"dimension": "descripcion", "nombre": "Alerta Espacio Tablespace Capacidad", "delta": 7},
    )
    perfiles = servicio._perfiles_reales_proyecto(p)
    assert {x["categoria"] for x in perfiles} == {"sesiones_largas", "capacidad"}
    # Antes se rechazaba porque solo se comprobaba contra sesiones largas.
    nuevos = servicio._validar_campos_proyecto_ia(
        p, _texto_proyecto_ia(
            "Contrastar crecimiento de espacio, capacidad y umbrales con el historial de las alertas."
        ),
    )
    assert "espacio" in nuevos["accion_recomendada"]


def test_fase2i_sigue_rechazando_sql_si_solo_hay_evidencia_jvm():
    p = _proyecto_para_ia(
        {"dimension": "descripcion", "nombre": "Instana JVM Deadlocked Threads", "delta": 9},
    )
    with pytest.raises(ValueError, match="PROYECTO_IA_IMPERTINENTE"):
        servicio._validar_campos_proyecto_ia(
            p, _texto_proyecto_ia(
                "Inspeccionar sesiones bloqueadoras SQL y planes de ejecución en la base de datos."
            ),
        )
    valido = servicio._validar_campos_proyecto_ia(
        p, _texto_proyecto_ia("Revisar thread dumps, monitores JVM y trazas de sincronización."),
    )
    assert "JVM" in valido["accion_recomendada"]


def test_fase2i_titulos_sin_perfil_no_exigen_tecnologia_inventada():
    p = _proyecto_para_ia(
        {"dimension": "descripcion", "nombre": "CATEGORIA NO CLASIFICADA", "delta": 6},
    )
    assert servicio._perfiles_reales_proyecto(p) == []
    servicio._validar_campos_proyecto_ia(
        p, _texto_proyecto_ia(
            "Correlacionar horarios de tickets, bitácoras y registros de eventos documentados."
        ),
    )
    with pytest.raises(ValueError, match="PROYECTO_IA_IMPERTINENTE"):
        servicio._validar_campos_proyecto_ia(p, _texto_proyecto_ia("Realizar un análisis de los casos."))


def test_fase2i_conserva_p01_valido_mientras_openai_corrige_p02():
    p1 = _proyecto_para_ia(
        {"dimension": "descripcion", "nombre": "Alerta sesiones alto tiempo ejecucion", "delta": 8},
    )
    p2 = _proyecto_para_ia(
        {"dimension": "descripcion", "nombre": "Alerta espacio tablespace capacidad", "delta": 6},
    )
    p2["proyecto"] = "PROYECTO SEGUNDO"
    resultado = {
        "proyectos": [
            {"evidencia_id": "P01", "nombre": p1["proyecto"]},
            {"evidencia_id": "P02", "nombre": p2["proyecto"]},
        ],
        "explicaciones_por_proyecto": [p1, p2],
    }
    respuesta_uno = {"proyectos": [
        _texto_proyecto_ia("Correlacionar sesiones largas y consultas con las alertas detectadas."),
        {**_texto_proyecto_ia("Analizar sesiones SQL y planes de ejecución de consultas."),
         "evidencia_id": "P02"},
    ]}
    cache = {}
    parcial = servicio._recolectar_proyectos_ia_validos(resultado, respuesta_uno, cache)
    assert list(cache) == ["P01"]
    assert len(parcial["proyectos"]) == 1
    respuesta_dos = {"proyectos": [
        _texto_proyecto_ia("Analizar disponibilidad de espacio y capacidad del servicio."),
        {**_texto_proyecto_ia("Contrastar umbrales de espacio y crecimiento del tablespace."),
         "evidencia_id": "P02"},
    ]}
    compuesto = servicio._recolectar_proyectos_ia_validos(resultado, respuesta_dos, cache)
    assert set(cache) == {"P01", "P02"}
    proyectos_validados = servicio._proyectos_ia_validos(resultado, compuesto)
    assert len(proyectos_validados) == 2
    assert "sesiones" in proyectos_validados[0][1]["accion_recomendada"]
    assert "tablespace" in proyectos_validados[1][1]["accion_recomendada"]


def test_fase2i_no_conserva_contenido_ia_no_sustentado():
    p = _proyecto_para_ia(
        {"dimension": "descripcion", "nombre": "Alerta espacio tablespace", "delta": 6},
    )
    resultado = {
        "proyectos": [{"evidencia_id": "P01", "nombre": p["proyecto"]}],
        "explicaciones_por_proyecto": [p],
    }
    texto_invalido = _texto_proyecto_ia("Correlacionar umbrales de espacio con alertas registradas.")
    texto_invalido["diagnostico_tecnico"] = "Las preferencias de los usuarios provocaron los incidentes."
    cache = {}
    with pytest.raises(ValueError, match="NARRATIVA_IA_NO_SUSTENTADA"):
        servicio._recolectar_proyectos_ia_validos(resultado, {"proyectos": [texto_invalido]}, cache)
    assert cache == {}


def test_fase2i_contexto_tendencias_incluye_perfiles_pertinentes(filtros, datos_mensuales, monkeypatch):
    capturado = {}
    def fake(contexto, tarea):
        capturado.update(contexto)
        return _ia_valida_mock(contexto, tarea)
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11"
    ))
    proyectos = [x for x in capturado["evidencias"] if x["evidencia_id"].startswith("P")]
    assert proyectos and all(
        "perfiles_pertinentes" in p for p in proyectos if int(p["delta"]) > 0
    )
    assert "PROYECTO PRIVADO" not in str(capturado)


def test_fase2i_integracion_reintento_conserva_proyectos_ia_validos(
    filtros, datos_mensuales, monkeypatch
):
    """Reproduce HTTP 503 causado por distinta recomendación Pxx en cada intento."""
    def comparar(_db, _filtros, _prev, _actual, _fin, dimensiones, limite=None):
        datos = {
            ("proyecto",): [
                {"proyecto": "PRIVADO A", "anterior": 4, "actual": 9, "delta": 5},
                {"proyecto": "PRIVADO B", "anterior": 8, "actual": 11, "delta": 3},
            ],
            ("tipo_incidente",): [
                {"tipo_incidente": "Otra clasificacion", "anterior": 12, "actual": 20, "delta": 8},
            ],
            ("descripcion",): [
                {"descripcion": "Alerta Sesiones Alto Tiempo Ejecucion", "anterior": 1, "actual": 6, "delta": 5},
                {"descripcion": "Alerta Espacio Tablespace Capacidad", "anterior": 2, "actual": 5, "delta": 3},
            ],
            ("proyecto", "tipo_incidente"): [
                {"proyecto": "PRIVADO A", "tipo_incidente": "Otra clasificacion",
                 "anterior": 4, "actual": 9, "delta": 5},
                {"proyecto": "PRIVADO B", "tipo_incidente": "Otra clasificacion",
                 "anterior": 8, "actual": 11, "delta": 3},
            ],
            ("proyecto", "descripcion"): [
                {"proyecto": "PRIVADO A", "descripcion": "Alerta Sesiones Alto Tiempo Ejecucion",
                 "anterior": 1, "actual": 6, "delta": 5},
                {"proyecto": "PRIVADO B", "descripcion": "Alerta Espacio Tablespace Capacidad",
                 "anterior": 2, "actual": 5, "delta": 3},
            ],
        }
        return datos[dimensiones][:limite] if limite else datos[dimensiones]

    monkeypatch.setattr(servicio.repo, "comparar_dimensiones", comparar)
    llamadas = []

    def fake(contexto, tarea):
        assert tarea == "tendencias"
        llamadas.append(contexto)
        p01 = _texto_proyecto_ia(
            "Correlacionar sesiones y consultas lentas con los eventos de espera."
        )
        p02 = {
            **_texto_proyecto_ia(
                "Contrastar el crecimiento de espacio del tablespace con los umbrales históricos."
            ),
            "evidencia_id": "P02",
        }
        if len(llamadas) == 1:
            # P01 acertó pero P02 trae acción SQL ajena a su capacidad.
            p02["accion_recomendada"] = (
                "Identificar las sesiones bloqueadoras SQL y consultas con mayores esperas."
            )
        else:
            # Ahora P02 acierta, P01 se equivoca. Ambos deben proceder de IA.
            p01["accion_recomendada"] = (
                "Revisar espacios libres en tablespaces y crecimiento de volúmenes."
            )
        return ({
            "proyectos": [p01, p02],
            "hallazgos": [{"evidencia_id": "T01", "interpretacion":
                "La concentración registrada requiere correlación con eventos técnicos comprobables."}],
            "hipotesis": [],
            "acciones": [{"evidencia_id": "T01", "accion":
                "Correlacionar las aperturas con las alertas y las bitácoras del intervalo.",
                "entregable_verificable":
                "Matriz de incidentes correlacionados por evento y horario de aparición."}],
        }, "gpt-4o-mini")

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    respuesta = servicio.diagnosticar_tendencias(
        None, DiagnosticoTendenciasIAIn(filtros=filtros, periodo_objetivo="2026-11")
    )
    assert respuesta["origen"] == "ia"
    assert len(llamadas) == 2
    assert llamadas[1]["ids_proyectos_requeridos"] == ["P02"]
    assert llamadas[1]["modo_generacion"] == "solo_proyecto"
    assert len(respuesta["explicaciones_por_proyecto"]) == 2
    assert "sesiones" in respuesta["explicaciones_por_proyecto"][0]["accion_recomendada"]
    assert "tablespace" in respuesta["explicaciones_por_proyecto"][1]["accion_recomendada"]
    assert "PRIVADO A" not in str(llamadas)
    assert "PRIVADO B" not in str(llamadas)



def test_fase2i_accion_en_hallazgos_pxx_acepta_segundo_factor_real():
    factores = [
        {"dimension": "descripcion", "nombre": "Alerta Sesiones Alto Tiempo Ejecucion", "delta": 12},
        {"dimension": "descripcion", "nombre": "Alerta Espacio Tablespace Capacidad", "delta": 7},
    ]
    proyecto = {
        "proyecto": "PROYECTO PRIVADO", "factores": factores,
        "interpretacion": "El proyecto registra incidentes que deben correlacionarse con eventos.",
    }
    resultado = {
        "comparacion": {
            "tickets_anterior": 10, "tickets_actual": 13, "delta": 3,
            "periodo_anterior": "2026-09", "periodo_actual": "2026-10",
        },
        "proyectos": [{"nombre": proyecto["proyecto"], "evidencia_id": "P01",
                       "anterior": 2, "actual": 5, "delta": 3}],
        "tipos": [], "descripciones": [],
        "cruces_proyecto_tipo": [], "cruces_proyecto_descripcion": [],
        "evidencias_tecnicas": [], "explicaciones_por_proyecto": [proyecto],
    }
    narrativa = {
        "proyectos": [_texto_proyecto_ia(
            "Comparar crecimiento de espacio y umbrales con registros de capacidad del período."
        )],
        "hallazgos": [{"evidencia_id": "T01", "interpretacion":
            "El crecimiento mensual exige cotejar eventos y registros de sistemas afectados."}],
        "hipotesis": [],
        "acciones": [{"evidencia_id": "P01", "accion":
            "Contrastar capacidad y espacio del tablespace con el historial de incidentes.",
            "entregable_verificable":
            "Conservar métricas de crecimiento y registros de las alertas relacionadas."}],
    }
    servicio._incorporar_ia_diagnostico(resultado, narrativa)
    assert resultado["acciones"][0]["evidencia_id"] == "P01"
    assert "capacidad" in resultado["explicaciones_por_proyecto"][0]["accion_recomendada"]


# Fase 2J: los 503 reales eran una mezcla de Pxx omitidos y narrativa global inválida.

def _datos_top4_ia(monkeypatch):
    """Datos contables sintéticos: cuatro proyectos positivos; sin SQL ni OpenAI real."""
    def comparar(_db, _filtros, _anterior, _actual, _fin, dimensiones, limite=None):
        if dimensiones == ("proyecto",):
            filas = [
                {"proyecto": f"PROYECTO_CONFIDENCIAL_{i}", "anterior": 3,
                 "actual": 5, "delta": 2} for i in range(1, 5)
            ]
        elif dimensiones == ("tipo_incidente",):
            filas = [{"tipo_incidente": "Indisponibilidad de BD", "anterior": 12,
                      "actual": 20, "delta": 8}]
        elif dimensiones == ("descripcion",):
            filas = [{"descripcion": "Alerta sesiones alto tiempo ejecucion",
                      "anterior": 4, "actual": 12, "delta": 8}]
        elif dimensiones == ("proyecto", "tipo_incidente"):
            filas = [
                {"proyecto": f"PROYECTO_CONFIDENCIAL_{i}",
                 "tipo_incidente": "Indisponibilidad de BD", "anterior": 3,
                 "actual": 5, "delta": 2} for i in range(1, 5)
            ]
        elif dimensiones == ("proyecto", "descripcion"):
            filas = [
                {"proyecto": f"PROYECTO_CONFIDENCIAL_{i}",
                 "descripcion": "Alerta sesiones alto tiempo ejecucion", "anterior": 1,
                 "actual": 3, "delta": 2} for i in range(1, 5)
            ]
        else:
            raise AssertionError(dimensiones)
        return filas[:limite] if limite else filas

    monkeypatch.setattr(servicio.repo, "comparar_dimensiones", comparar)


def _narrativa_para_top4(ids_proyectos):
    return {
        "proyectos": [
            {**_texto_proyecto_ia(
                "Correlacionar sesiones largas y consultas con las alertas y esperas registradas."
            ), "evidencia_id": p} for p in ids_proyectos
        ],
        "hallazgos": [{"evidencia_id": "T01", "interpretacion":
            "La variación mensual observada requiere contrastar incidentes y cronologías técnicas."}],
        "hipotesis": [],
        "acciones": [{"evidencia_id": "T01",
            "accion": "Correlacionar aperturas de incidentes con las alertas y bitácoras de servicios.",
            "entregable_verificable": "Elaborar una matriz de incidentes por evento y hora verificada."}],
    }


def test_fase2j_recupera_p04_omitido_sin_regenerar_proyectos_validos(
    filtros, datos_mensuales, monkeypatch, caplog,
):
    _datos_top4_ia(monkeypatch)
    llamadas = []

    def fake(contexto, tarea):
        assert tarea == "tendencias"
        llamadas.append(contexto)
        if len(llamadas) == 1:
            return _narrativa_para_top4(["P01", "P02", "P03"]), "gpt-4o-mini"
        assert contexto["modo_generacion"] == "solo_proyecto"
        assert contexto["ids_proyectos_requeridos"] == ["P04"]
        assert {e["evidencia_id"] for e in contexto["evidencias"]} <= {"T01", "P04", "E04"}
        return _narrativa_para_top4(["P04"]), "gpt-4o-mini"

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    with caplog.at_level("WARNING"):
        resultado = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2026-11"))
    assert resultado["origen"] == "ia"
    assert len(resultado["explicaciones_por_proyecto"]) == 4
    assert DiagnosticoTendenciasIAOut.model_validate(resultado).origen == "ia"
    assert len(resultado["acciones"]) == 1
    assert len(llamadas) == 2
    assert "proyecto_recuperado: referencia=P04" in caplog.text
    assert "PROYECTO_CONFIDENCIAL" not in caplog.text
    assert "PROYECTO_CONFIDENCIAL" not in str(llamadas)


def test_fase2j_proyectos_completos_con_narrativa_invalida_recupera_solo_global(
    filtros, datos_mensuales, monkeypatch, caplog,
):
    _datos_top4_ia(monkeypatch)
    llamadas = []

    def fake(contexto, tarea):
        llamadas.append(contexto)
        if len(llamadas) == 1:
            salida = _narrativa_para_top4(["P01", "P02", "P03", "P04"])
            salida["hallazgos"][0]["interpretacion"] = "El aumento de 143 casos requiere revisión."
            return salida, "gpt-4o-mini"
        assert contexto["modo_generacion"] == "solo_narrativa_global"
        assert contexto["ids_proyectos_requeridos"] == []
        assert all(not e["evidencia_id"].startswith("P") for e in contexto["evidencias"])
        return _narrativa_para_top4([]), "gpt-4o-mini"

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    with caplog.at_level("WARNING"):
        resultado = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2026-11"))
    assert resultado["origen"] == "ia"
    assert len(resultado["explicaciones_por_proyecto"]) == 4
    assert len(llamadas) == 2
    assert "seccion=hallazgos" in caplog.text
    assert "campo=interpretacion" in caplog.text
    assert "motivo=contiene_cifras" in caplog.text
    assert "global_recuperada" in caplog.text
    assert "El aumento de 143" not in caplog.text


def test_fase2j_recupera_p02_y_accion_global_en_llamadas_independientes(
    filtros, datos_mensuales, monkeypatch,
):
    _datos_top4_ia(monkeypatch)
    modos = []

    def fake(contexto, tarea):
        modos.append(contexto.get("modo_generacion", "completo"))
        if modos[-1] == "completo":
            salida = _narrativa_para_top4(["P01", "P03", "P04"])
            salida["acciones"][0]["accion"] = "Realizar un análisis de los datos disponibles."
            return salida, "gpt-4o-mini"
        if modos[-1] == "solo_proyecto":
            assert contexto["ids_proyectos_requeridos"] == ["P02"]
            return _narrativa_para_top4(["P02"]), "gpt-4o-mini"
        assert modos[-1] == "solo_narrativa_global"
        return _narrativa_para_top4([]), "gpt-4o-mini"

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    r = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11"))
    assert modos == ["completo", "solo_proyecto", "solo_narrativa_global"]
    assert r["origen"] == "ia"
    assert all(p["accion_recomendada"].startswith("Correlacionar sesiones")
               for p in r["explicaciones_por_proyecto"])
    assert "bitácoras" in r["acciones"][0]["accion"]


def test_fase2j_rechaza_accion_jvm_incompatible_y_loguea_solo_metadatos(caplog):
    proyecto = {"proyecto": "PROYECTO_SECRETO", "factores": [
        {"dimension": "descripcion", "nombre": "JVM Deadlocked Threads", "delta": 8},
    ]}
    invalida = _texto_proyecto_ia("Identificar sesiones bloqueadoras SQL y planes de ejecución.")
    invalida["evidencia_id"] = "P03"
    with caplog.at_level("WARNING"):
        with pytest.raises(servicio.ValidacionNarrativaIAError, match="PROYECTO_IA_IMPERTINENTE") as error:
            servicio._validar_campos_proyecto_ia(proyecto, invalida)
        servicio._registrar_fallo_narrativa(error.value, etapa="proyecto_individual", intento=1)
    assert "seccion=proyectos" in caplog.text
    assert "referencia=P03" in caplog.text
    assert "perfil_no_coincide" in caplog.text
    assert "PROYECTO_SECRETO" not in caplog.text
    assert "sesiones bloqueadoras SQL" not in caplog.text


def test_fase2j_contexto_compacto_conserva_modo_en_recuperacion():
    salida = proveedor._contexto_tendencias_compacto({
        "modo_generacion": "solo_proyecto",
        "ids_proyectos_requeridos": ["P04"],
        "evidencias": [
            {"evidencia_id": "T01", "anterior": 7, "actual": 10, "delta": 3},
            {"evidencia_id": "P04", "delta": 3, "perfiles_pertinentes": [
                {"categoria": "capacidad", "tecnologia": "no_confirmada"}]},
        ],
    }, minimo=True)
    assert salida["modo_generacion"] == "solo_proyecto"
    assert salida["ids_proyectos_requeridos"] == ["P04"]
    assert any(e["evidencia_id"] == "P04" for e in salida["evidencias"])

# Fase 2K: 503 intermitente por cifras verificadas de T01 y acciones K/D genéricas.

def test_fase2k_t01_admite_solo_cifras_sql_verificadas():
    datos = {
        "comparacion": {
            "tickets_anterior": 747, "tickets_actual": 890, "delta": 143,
            "variacion_porcentual": 19.14,
            "periodo_anterior": "2026-09", "periodo_actual": "2026-10",
        },
        "proyectos": [], "tipos": [], "descripciones": [],
        "cruces_proyecto_tipo": [], "cruces_proyecto_descripcion": [],
        "evidencias_tecnicas": [], "explicaciones_por_proyecto": [],
    }
    base = {
        "hallazgos": [{"evidencia_id": "T01", "interpretacion":
            "Los incidentes registrados pasaron de 747 a 890, un aumento de 143 que requiere correlación técnica."}],
        "hipotesis": [],
        "acciones": [{"evidencia_id": "T01", "accion":
            "Correlacionar las aperturas mensuales con bitácoras y alertas observadas.",
            "entregable_verificable": "Entregar la cronología de eventos verificados por el especialista."}],
    }
    hallazgos, _, acciones = servicio._validar_partes_ia(datos, base)
    assert "747 a 890" in hallazgos[0]["interpretacion"]
    assert acciones[0]["evidencia_id"] == "T01"
    base["hallazgos"][0]["interpretacion"] = "Se registraron 999 incidentes adicionales, sin corroboración documental."
    with pytest.raises(servicio.ValidacionNarrativaIAError) as exc:
        servicio._validar_partes_ia(datos, base)
    assert exc.value.motivo == "contiene_cifras_no_verificadas"


def test_fase2k_descarta_accion_generica_si_otra_accion_ia_valida(
    filtros, datos_mensuales, monkeypatch, caplog,
):
    _datos_top4_ia(monkeypatch)
    llamadas = []
    def fake(contexto, tarea):
        llamadas.append(contexto)
        respuesta = _narrativa_para_top4(["P01", "P02", "P03", "P04"])
        respuesta["hallazgos"][0]["interpretacion"] = (
            "Los incidentes pasaron de 12 a 20 y aumentaron en 8; requiere correlación temporal."
        )
        respuesta["acciones"].insert(0, {
            "evidencia_id": "K01", "accion": "Realizar un análisis de los datos del periodo.",
            "entregable_verificable": "Elaborar un reporte técnico con las evidencias del periodo.",
        })
        return respuesta, "gpt-4o-mini"
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    with caplog.at_level("WARNING"):
        r = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2026-11",
        ))
    assert r["origen"] == "ia"
    assert len(llamadas) == 1  # no hay motivo para pedir todo otra vez
    assert r["hallazgos"][0]["evidencia_id"] == "T01"
    assert len(r["acciones"]) == 1 and r["acciones"][0]["evidencia_id"] == "T01"
    assert "seccion=acciones" in caplog.text
    assert "accion_generica" in caplog.text


def test_fase2k_si_global_falla_reutiliza_exclusivamente_ia_validada_de_proyectos(
    filtros, datos_mensuales, monkeypatch, caplog,
):
    """Reproduce tres respuestas globales inválidas con los cuatro proyectos recuperados."""
    _datos_top4_ia(monkeypatch)
    llamadas = []
    def fake(contexto, tarea):
        llamadas.append(contexto)
        salida = _narrativa_para_top4(["P01", "P02", "P03", "P04"] if len(llamadas) == 1 else [])
        salida["hallazgos"][0]["interpretacion"] = (
            "El mes anterior registró 999 incidentes que deben investigarse."
        )
        salida["acciones"] = [{
            "evidencia_id": "D01", "accion": "Realizar un análisis de los casos.",
            "entregable_verificable": "Elaborar un informe técnico de incidencias.",
        }]
        return salida, "gpt-4o-mini"
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    with caplog.at_level("WARNING"):
        r = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2026-11",
        ))
    validado = DiagnosticoTendenciasIAOut.model_validate(r)
    assert validado.origen == "ia"
    assert len(llamadas) == 3  # inicial y dos globales, sin bucle indefinido
    assert all(c.get("modo_generacion") == "solo_narrativa_global" for c in llamadas[1:])
    assert {a.evidencia_id for a in validado.acciones} == {"P01", "P02", "P03", "P04"}
    assert {h.evidencia_id for h in validado.hallazgos} == {"P01", "P02", "P03", "P04"}
    assert "global_recuperada_desde_proyectos_ia" in caplog.text
    assert "999" not in str(r)
    assert "PROYECTO_CONFIDENCIAL" not in str(llamadas)
    assert "PROYECTO_CONFIDENCIAL" not in caplog.text
    assert all("sesiones" in a.accion.lower() for a in validado.acciones)


def test_fase2k_no_inventa_acciones_si_openai_no_valida_proyectos(
    filtros, datos_mensuales, monkeypatch,
):
    """Se mantiene el 503 cuando no existe ninguna narrativa IA válida para recuperar."""
    _datos_top4_ia(monkeypatch)
    llamadas = []
    def fake(contexto, tarea):
        llamadas.append(contexto)
        return {"proyectos": [], "hallazgos": [], "hipotesis": [], "acciones": []}, "gpt-4o-mini"
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    with pytest.raises(servicio.IAObligatoriaNoDisponible, match="PROYECTOS_IA_INCOMPLETOS"):
        servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2026-11",
        ))
    assert len(llamadas) == 6  # dos intentos adicionales solo para el campo faltante
    assert all(c.get("modo_generacion") == "solo_campo_proyecto" for c in llamadas[4:])



# Fase 2L: pertinencia técnica por síntoma y recuperación individual de alertas.

def _recomendacion_jvm_aprobada(evidencia_id: str) -> dict:
    return {
        "evidencia_id": evidencia_id,
        "hipotesis": "Las alertas pueden señalar contención de hilos de JVM sin causa confirmada.",
        "accion": "Correlacionar thread dumps y estados BLOCKED de hilos JVM con cada alerta.",
        "como_verificar": "Conservar thread dumps y contrastar monitores y cronología de eventos.",
        "accion_preventiva": "Si se confirma, corregir sincronización y orden de locks con pruebas y aprobación.",
        "indicador_seguimiento": "Contar deadlocks JVM y duración de hilos bloqueados por semana.",
    }


def _mapear_recomendacion_para_validacion(item: dict) -> dict:
    return {
        "hipotesis": item["hipotesis"],
        "accion_sugerida": item["accion"],
        "como_verificar": item["como_verificar"],
        "accion_preventiva": item["accion_preventiva"],
        "indicador_seguimiento": item["indicador_seguimiento"],
    }


def test_fase2l_detecta_desvio_gc_en_accion_prevencion_hipotesis_e_indicador():
    perfil = servicio._perfil_alerta("[Instana] JVM Deadlocked Threads")
    assert perfil["categoria"] == "deadlock_jvm"
    base = _recomendacion_jvm_aprobada("A01")
    assert servicio._motivo_pertinencia_mitigacion(perfil, _mapear_recomendacion_para_validacion(base)) is None
    casos = (
        ("accion", "Inspeccionar Garbage Collection y tiempos de GC en la JVM.", "desvio_gc_memoria"),
        ("accion_preventiva", "Optimizar la configuración de recolección de basura para mejorar el rendimiento de la JVM.", "desvio_gc_memoria"),
        ("hipotesis", "La gestión de memoria en JVM provoca esos deadlocks.", "desvio_gc_memoria"),
        ("indicador_seguimiento", "Medir tiempos de recolección de basura por semana.", "desvio_gc_memoria"),
    )
    for campo, texto, motivo in casos:
        item = {**base, campo: texto}
        campo_esperado = "accion_sugerida" if campo == "accion" else campo
        assert servicio._motivo_pertinencia_mitigacion(
            perfil, _mapear_recomendacion_para_validacion(item)) == (campo_esperado, motivo)


def test_fase2l_rechaza_sql_como_accion_principal_para_deadlock_jvm():
    perfil = servicio._perfil_alerta("[Instana] JVM Deadlocked Threads")
    base = _recomendacion_jvm_aprobada("A03")
    base["accion"] = (
        "Analizar los logs de transacciones concurrentes y los eventos de espera "
        "en la base de datos asociados a las sesiones de la JVM."
    )
    assert servicio._motivo_pertinencia_mitigacion(
        perfil, _mapear_recomendacion_para_validacion(base)) is not None


def test_fase2l_exige_prevencion_y_metrica_sobre_bloqueos_de_hilos():
    perfil = servicio._perfil_alerta("JVM Deadlocked Threads")
    base = _recomendacion_jvm_aprobada("A01")
    base["accion_preventiva"] = "Programar revisiones generales y mantener actualizado el servicio."
    assert servicio._motivo_pertinencia_mitigacion(
        perfil, _mapear_recomendacion_para_validacion(base)) == (
        "accion_preventiva", "prevencion_ajena_al_bloqueo"
    )
    base = _recomendacion_jvm_aprobada("A01")
    base["indicador_seguimiento"] = "Cantidad de tickets por trimestre."
    assert servicio._motivo_pertinencia_mitigacion(
        perfil, _mapear_recomendacion_para_validacion(base)) == (
        "indicador_seguimiento", "indicador_ajeno_al_bloqueo"
    )


def test_fase2l_no_modifica_recomendaciones_dba_pertinentes():
    casos = (
        ("Alerta Sesiones Alto Tiempo Ejecucion", "Analizar sesiones, consultas y eventos de espera por hora."),
        ("Alerta tablespace con espacio insuficiente", "Contrastar espacio libre y crecimiento de tablespaces."),
        ("Backup RMAN con errores", "Revisar logs de backup y resultados de restauración."),
    )
    for descripcion, accion in casos:
        perfil = servicio._perfil_alerta(descripcion)
        recomendacion = {
            "hipotesis": "La recurrencia indica eventos pendientes de confirmar.",
            "accion_sugerida": accion,
            "como_verificar": "Contrastar registros contra la cronología de los tickets.",
            "accion_preventiva": "Evaluar mitigación con evidencia y aprobación humana.",
            "indicador_seguimiento": "Comparar alertas recurrentes por semana.",
        }
        assert servicio._motivo_pertinencia_mitigacion(perfil, recomendacion) is None


def _preparar_top_jvm_fase2l(monkeypatch):
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 35)
    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", lambda *_args, **_kw: [
        {"descripcion": "CLIENTE_PRIVADO JVM Deadlocked Threads LOTE A", "tickets": 14},
        {"descripcion": "CLIENTE_PRIVADO JVM Deadlocked Threads LOTE B", "tickets": 11},
        {"descripcion": "CLIENTE_PRIVADO JVM Deadlocked Threads LOTE C", "tickets": 10},
    ])
    monkeypatch.setattr(servicio.repo, "desgloses_alertas", lambda *_args: [])
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda *_args, **_kw: [])


def test_fase2l_recupera_solo_a02_y_a03_sin_perder_a01(filtros, monkeypatch, caplog):
    _preparar_top_jvm_fase2l(monkeypatch)
    llamadas = []

    def fake(contexto, tarea):
        assert tarea == "mitigacion"
        ids = [x["evidencia_id"] for x in contexto["evidencias"]]
        llamadas.append(ids)
        assert "CLIENTE_PRIVADO" not in json.dumps(contexto, ensure_ascii=False)
        salida = [_recomendacion_jvm_aprobada(codigo) for codigo in ids]
        if len(llamadas) == 1:
            salida[1]["accion_preventiva"] = "Optimizar Garbage Collection y ajustar el recolector de basura."
            salida[2]["accion"] = (
                "Inspeccionar los logs de transacciones concurrentes en la base de datos "
                "asociadas a las sesiones JVM."
            )
        return {"recomendaciones": salida}, "gpt-4o-mini"

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    with caplog.at_level("WARNING"):
        respuesta = servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros, buscar="JVM"))
    assert llamadas == [["A01", "A02", "A03"], ["A02", "A03"]]
    assert respuesta["origen"] == "ia"
    assert [a["evidencia_id"] for a in respuesta["alertas"]] == ["A01", "A02", "A03"]
    assert all(a["origen_recomendacion"] == "ia" for a in respuesta["alertas"])
    assert all("thread dumps" in a["accion_sugerida"] for a in respuesta["alertas"])
    assert "referencia=A02" in caplog.text and "desvio_gc_memoria" in caplog.text
    assert "referencia=A03" in caplog.text
    assert "CLIENTE_PRIVADO" not in caplog.text
    assert "Optimizar Garbage Collection" not in caplog.text
    assert "base de datos asociadas" not in caplog.text


def test_fase2l_ia_obligatoria_persistencia_gc_devuelve_503_sin_fallback(filtros, monkeypatch):
    _preparar_top_jvm_fase2l(monkeypatch)
    llamadas = []

    def fake(contexto, tarea):
        ids = [e["evidencia_id"] for e in contexto["evidencias"]]
        llamadas.append(ids)
        salida = [_recomendacion_jvm_aprobada(codigo) for codigo in ids]
        for item in salida:
            if item["evidencia_id"] == "A02":
                item["accion_preventiva"] = "Optimizar el Garbage Collection de la JVM."
        return {"recomendaciones": salida}, "gpt-4o-mini"

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    with pytest.raises(servicio.IAObligatoriaNoDisponible, match="RECOMENDACIONES_IA_INCOMPLETAS"):
        servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros))
    assert llamadas == [["A01", "A02", "A03"], ["A02"], ["A02"]]


def test_fase2l_prompt_exige_pertinencia_en_cinco_campos():
    prompt = proveedor._FORMATO_MITIGACION
    assert "Garbage Collection" in prompt
    assert "deadlock_jvm" in prompt
    assert "sincronización" in prompt
    assert "indicador" in prompt


def test_fase2l_rechaza_sql_en_hipotesis_verificacion_o_prevencion_jvm():
    perfil = servicio._perfil_alerta("JVM Deadlocked Threads")
    original = _recomendacion_jvm_aprobada("A01")
    for campo, texto in (
        ("hipotesis", "Los deadlocks JVM podrían derivarse de transacciones en la base de datos."),
        ("como_verificar", "Revisar sesiones bloqueadoras SQL por cada incidente."),
        ("accion_preventiva", "Modificar los planes de ejecución SQL para evitar deadlocks JVM."),
    ):
        recomendacion = {**original, campo: texto}
        campo_resultado = servicio._motivo_pertinencia_mitigacion(
            perfil, _mapear_recomendacion_para_validacion(recomendacion))
        assert campo_resultado == (campo, "desvio_sql_bd")


def test_fase2l_rechaza_jvm_como_accion_para_sesiones_bd():
    perfil = servicio._perfil_alerta("Alerta sesiones alto tiempo ejecucion BD")
    rec = {
        "hipotesis": "Existe recurrencia de eventos por confirmar.",
        "accion_sugerida": "Investigar planes de consultas y thread dumps de la JVM.",
        "como_verificar": "Comparar eventos observados con su cronología.",
        "accion_preventiva": "Evaluar una prevención condicional con aprobación técnica.",
        "indicador_seguimiento": "Medir alertas semanales de sesiones de larga duración.",
    }
    assert servicio._motivo_pertinencia_mitigacion(perfil, rec) == (
        "accion_sugerida", "desvio_jvm"
    )


def test_fase2l_indicador_jvm_no_acepta_esperas_genericas_sin_hilos():
    perfil = servicio._perfil_alerta("JVM Deadlocked Threads")
    rec = _recomendacion_jvm_aprobada("A03")
    rec["indicador_seguimiento"] = "Número de instancias de espera prolongada en el sistema."
    assert servicio._motivo_pertinencia_mitigacion(
        perfil, _mapear_recomendacion_para_validacion(rec)) == (
        "indicador_seguimiento", "indicador_ajeno_al_bloqueo"
    )


# Auditoria de calidad de narrativa y conciliacion, diciembre 2026.
# Los ejemplos reproducen las proporciones mostradas en el dashboard real,
# pero no requieren SQL Server, proveedores externos ni nombres privados.
def _resultado_auditoria_sql():
    return {
        "comparacion": {"tickets_anterior": 747, "tickets_actual": 890,
                        "delta": 143, "periodo_anterior": "2026-09", "periodo_actual": "2026-10"},
        "proyectos": [{"nombre": "PROYECTO PRIVADO", "evidencia_id": "P01", "anterior": 360,
                       "actual": 444, "delta": 84}],
        "otros_proyectos_delta": 59,
        "tipos": [{"nombre": "Indisponibilidad de BD", "evidencia_id": "K01", "anterior": 20, "actual": 72, "delta": 52}],
        "descripciones": [], "cruces_proyecto_tipo": [], "cruces_proyecto_descripcion": [],
        "evidencias_tecnicas": [],
        "explicaciones_por_proyecto": [{
            "proyecto": "PROYECTO PRIVADO", "anterior": 360, "actual": 444, "delta": 84,
            "factores": [
                {"dimension": "tipo_incidente", "nombre": "Indisponibilidad de BD", "anterior": 136, "actual": 170, "delta": 34},
                {"dimension": "tipo_incidente", "nombre": "Lentitud de BD", "anterior": 3, "actual": 21, "delta": 18},
                {"dimension": "tipo_incidente", "nombre": "Tablespace de BD Lleno", "anterior": 1, "actual": 15, "delta": 14},
            ],
            "otros_tipos_delta": 18, "otras_descripciones_delta": 84,
            "accion_recomendada": "Contrastar las alertas de capacidad, disco y umbrales con registros de monitoreo.",
        }],
    }


def test_calidad_resumen_concilia_tres_tipos_y_residual_sin_confundir_otros():
    resultado = _resultado_auditoria_sql()
    resumen = servicio._resumen_incremento(resultado)
    assert "aportó +34 tickets" in resumen
    assert "3 tipos destacados aportaron en conjunto +66" in resumen
    assert "tipos no mostrados tuvieron un saldo neto de +18" in resumen
    assert "el resto de tipos presenta una variación neta de +18" not in resumen
    servicio._auditar_conciliacion_sql(resultado)


def test_calidad_desglose_contribucion_mayor_que_delta_no_es_causa():
    resultado = _resultado_auditoria_sql()
    p = resultado["explicaciones_por_proyecto"][0]
    p["anterior"] = 126
    p["actual"] = 154
    p["delta"] = 28
    p["factores"] = [
        {"dimension": "tipo_incidente", "nombre": "Indisponibilidad de BD", "anterior": 47, "actual": 82, "delta": 35},
        {"dimension": "tipo_incidente", "nombre": "Alto Consumo de Disco", "anterior": 1, "actual": 5, "delta": 4},
        {"dimension": "tipo_incidente", "nombre": "Alto Consumo de Memoria", "anterior": 1, "actual": 2, "delta": 1},
    ]
    p["otros_tipos_delta"] = -12
    p["otras_descripciones_delta"] = 28
    resultado["proyectos"][0].update(anterior=126, actual=154, delta=28)
    resultado["otros_proyectos_delta"] = 115
    servicio._auditar_conciliacion_sql(resultado)
    texto = servicio._resumen_incremento(resultado)
    assert "en conjunto +40" in texto
    assert "saldo neto de -12" in texto


def test_calidad_conciliacion_rechaza_datos_incompatibles_antes_de_openai():
    resultado = _resultado_auditoria_sql()
    resultado["explicaciones_por_proyecto"][0]["otros_tipos_delta"] = 19
    with pytest.raises(RuntimeError, match="IA_CALIDAD_SALDO_FACTORES_NO_CONCILIA"):
        servicio._auditar_conciliacion_sql(resultado)


def test_calidad_catalogo_anonimo_incluye_perfil_del_tipo_dominante():
    resultado = _resultado_auditoria_sql()
    resultado["explicaciones_por_proyecto"][0]["factores"] = [
        {"dimension": "tipo_incidente", "nombre": "Alto Consumo de Disco", "anterior": 5, "actual": 20, "delta": 15},
        {"dimension": "tipo_incidente", "nombre": "Bloqueo de BD", "anterior": 1, "actual": 2, "delta": 1},
    ]
    contexto = servicio._catalogo_diagnostico(resultado)
    proy = next(x for x in contexto if x["evidencia_id"] == "P01")
    assert proy["foco_tipo_dominante"]["perfil_tecnico"]["categoria"] == "capacidad"
    assert proy["factores_por_proyecto"][0]["perfil_tecnico"]["categoria"] == "capacidad"
    assert proy["factores_por_proyecto"][1]["perfil_tecnico"]["categoria"] == "bloqueos_bd"
    assert "PROYECTO PRIVADO" not in json.dumps(contexto, ensure_ascii=False)
    compacto = proveedor._contexto_tendencias_compacto({
        "variacion_global": {"delta": 143}, "evidencias": contexto,
        "ids_proyectos_requeridos": ["P01"]
    }, minimo=True)
    proy_compacto = next(x for x in compacto["evidencias"] if x["evidencia_id"] == "P01")
    assert proy_compacto["foco_tipo_dominante"]["perfil_tecnico"]["categoria"] == "capacidad"


def test_calidad_advierte_accion_secundaria_en_consumo_disco_dominante():
    resultado = _resultado_auditoria_sql()
    p = resultado["explicaciones_por_proyecto"][0]
    p["factores"] = [
        {"dimension": "tipo_incidente", "nombre": "Alto Consumo de Disco", "delta": 15},
        {"dimension": "tipo_incidente", "nombre": "Bloqueo de BD", "delta": 1},
    ]
    p["accion_recomendada"] = "Revisar las sesiones bloqueadoras y los locks SQL de base de datos."
    assert servicio._advertencias_foco_proyectos(resultado) == ["P01"]
    p["accion_recomendada"] = "Contrastar consumo de disco y filesystem con el histórico de umbrales."
    assert servicio._advertencias_foco_proyectos(resultado) == []


def test_calidad_no_descarta_accion_segundo_factor_comparable():
    resultado = _resultado_auditoria_sql()
    p = resultado["explicaciones_por_proyecto"][0]
    p["factores"] = [
        {"dimension": "tipo_incidente", "nombre": "Sesiones Alto Tiempo Ejecucion", "delta": 12},
        {"dimension": "tipo_incidente", "nombre": "Alto Consumo de Disco", "delta": 7},
    ]
    p["accion_recomendada"] = "Correlacionar consumo de disco y umbrales con eventos de monitoreo."
    assert servicio._advertencias_foco_proyectos(resultado) == []

# Corrección final: recuperar Pxx por campo, revisar foco y evitar causas secundarias asumidas.
def test_calidad_recupera_campos_ia_validos_sin_repetir_los_cinco():
    proyecto = _proyecto_para_ia(
        {"dimension": "tipo_incidente", "nombre": "Alto Consumo de Disco", "delta": 15},
    )
    resultado = {
        "proyectos": [{"nombre": proyecto["proyecto"], "evidencia_id": "P01"}],
        "explicaciones_por_proyecto": [proyecto],
    }
    primera = _texto_proyecto_ia("Realizar un análisis de los datos disponibles.")
    segunda = {"evidencia_id": "P01", "accion_recomendada":
               "Contrastar crecimiento de filesystem y umbrales de disco con monitoreo."}
    acumulados, fragmentos = {}, {}
    servicio._recolectar_proyectos_ia_validos(
        resultado, {"proyectos": [primera]}, acumulados, fragmentos,
    )
    assert acumulados == {}
    assert set(fragmentos["P01"]) == (
        set(servicio._CAMPOS_PROYECTO_IA) - {"accion_recomendada"}
    )
    servicio._recolectar_proyectos_ia_validos(
        resultado, {"proyectos": [segunda]}, acumulados, fragmentos,
    )
    assert "P01" in acumulados
    assert len(acumulados["P01"]) == 6
    assert acumulados["P01"]["accion_recomendada"].startswith("Contrastar crecimiento")
    assert acumulados["P01"]["diagnostico_tecnico"] == primera["diagnostico_tecnico"]


def test_calidad_no_publica_proyecto_parcial_si_falta_texto_obligatorio():
    proyecto = _proyecto_para_ia(
        {"dimension": "tipo_incidente", "nombre": "Indisponibilidad de BD", "delta": 12},
    )
    resultado = {
        "proyectos": [{"nombre": proyecto["proyecto"], "evidencia_id": "P01"}],
        "explicaciones_por_proyecto": [proyecto],
    }
    parcial = {"evidencia_id": "P01", "accion_recomendada":
               "Revisar los logs de disponibilidad del servicio e intervalos de caída."}
    acumulados, fragmentos = {}, {}
    servicio._recolectar_proyectos_ia_validos(
        resultado, {"proyectos": [parcial]}, acumulados, fragmentos,
    )
    assert acumulados == {}
    assert list(fragmentos["P01"]) == ["accion_recomendada"]


def test_calidad_no_recupera_campos_con_afirmaciones_prohibidas():
    proyecto = _proyecto_para_ia(
        {"dimension": "tipo_incidente", "nombre": "Alto Consumo de Disco", "delta": 15},
    )
    resultado = {
        "proyectos": [{"nombre": proyecto["proyecto"], "evidencia_id": "P01"}],
        "explicaciones_por_proyecto": [proyecto],
    }
    parcial = _texto_proyecto_ia("Correlacionar crecimiento de disco con umbrales históricos.")
    parcial["diagnostico_tecnico"] = "Las preferencias de los usuarios causaron la recurrencia."
    acumulados, fragmentos = {}, {}
    with pytest.raises(ValueError, match="NARRATIVA_IA_NO_SUSTENTADA"):
        servicio._recolectar_proyectos_ia_validos(
            resultado, {"proyectos": [parcial]}, acumulados, fragmentos,
        )
    assert "P01" not in acumulados


def test_calidad_refina_foco_dominante_sin_reemplazar_con_reglas(monkeypatch):
    resultado = _resultado_auditoria_sql()
    p = resultado["explicaciones_por_proyecto"][0]
    p["factores"] = [
        {"dimension": "tipo_incidente", "nombre": "Alto Consumo de Disco", "anterior": 5, "actual": 20, "delta": 15},
        {"dimension": "tipo_incidente", "nombre": "Bloqueo de BD", "anterior": 1, "actual": 2, "delta": 1},
    ]
    respuesta_ia = _texto_proyecto_ia(
        "Revisar las sesiones bloqueadoras y transacciones de base de datos."
    )
    acumulados = {"P01": respuesta_ia}
    contexto = {"variacion_global": {"anterior": 747, "actual": 890, "delta": 143},
                "evidencias": servicio._catalogo_diagnostico(resultado)}
    llamadas = []

    def fake(ctx, tarea):
        assert tarea == "tendencias"
        assert ctx["modo_generacion"] == "solo_proyecto"
        assert ctx["ids_proyectos_requeridos"] == ["P01"]
        assert "PROYECTO PRIVADO" not in str(ctx)
        llamadas.append(ctx)
        return {"proyectos": [_texto_proyecto_ia(
            "Contrastar crecimiento de disco, filesystem y umbrales del volumen afectado."
        )]}, "gpt-4o-mini"

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    servicio._refinar_foco_proyectos_ia(resultado, contexto, acumulados, "traza123")
    assert len(llamadas) == 1
    assert "filesystem" in acumulados["P01"]["accion_recomendada"]
    assert servicio._foco_por_tipo_pendiente(resultado, acumulados) == []


def test_calidad_foco_falla_sin_generar_503_si_ya_habia_ia_valida(monkeypatch):
    resultado = _resultado_auditoria_sql()
    p = resultado["explicaciones_por_proyecto"][0]
    p["factores"] = [
        {"dimension": "tipo_incidente", "nombre": "Alto Consumo de Disco", "anterior": 5, "actual": 20, "delta": 15},
        {"dimension": "tipo_incidente", "nombre": "Bloqueo de BD", "anterior": 1, "actual": 2, "delta": 1},
    ]
    inicial = _texto_proyecto_ia(
        "Revisar las sesiones bloqueadoras y transacciones de base de datos."
    )
    acumulados = {"P01": inicial.copy()}
    contexto = {"variacion_global": {"delta": 143},
                "evidencias": servicio._catalogo_diagnostico(resultado)}
    monkeypatch.setattr(proveedor, "solicitar_json", lambda *_: (_ for _ in ()).throw(
        RuntimeError("OPENAI_RESPUESTA_INCOMPLETA")))
    servicio._refinar_foco_proyectos_ia(resultado, contexto, acumulados, "traza123")
    assert acumulados["P01"] == inicial
    assert servicio._foco_por_tipo_pendiente(resultado, acumulados) == ["P01"]


def _mitigacion_bd_auditable():
    return {
        "hipotesis": "Las sesiones largas podrían estar asociadas a esperas por consultas aún pendientes de revisión.",
        "accion_sugerida": "Revisar las sesiones activas y consultas lentas con sus eventos de espera.",
        "como_verificar": "Correlacionar duración y registros de consultas con hora de apertura de alertas.",
        "accion_preventiva": "Si se confirma el patrón de consultas lentas, optimizar planes tras aprobación técnica.",
        "indicador_seguimiento": "Medir duración de sesiones largas y frecuencia semanal de consultas lentas.",
    }


def test_calidad_rechaza_jobs_como_causa_sin_menciones_suficientes():
    rec = _mitigacion_bd_auditable()
    rec["hipotesis"] = "Las sesiones largas podrían estar relacionadas con jobs programados que interfieren con consultas."
    perfil = servicio._perfil_alerta("ALERTA Sesiones Alto Tiempo Ejecucion")
    ev = {"examinados": 91, "sintomas": [{"patron": "Jobs o tareas programadas mencionados", "tickets": 2}]}
    assert servicio._motivo_pertinencia_mitigacion(perfil, rec, ev) == (
        "hipotesis", "jobs_sin_evidencia_suficiente"
    )


def test_calidad_rechaza_backup_causal_de_bloqueos_no_sustentado():
    rec = _mitigacion_bd_auditable()
    rec["accion_sugerida"] = "Revisar sesiones bloqueadoras y duración de transacciones en cada alerta."
    rec["hipotesis"] = "Los bloqueos de base de datos podrían ser causados por backups simultáneos."
    perfil = servicio._perfil_alerta("ALERTA BLOQUEO DE BD")
    assert servicio._motivo_pertinencia_mitigacion(perfil, rec, {"examinados": 37}) == (
        "hipotesis", "respaldo_sin_evidencia_suficiente"
    )


def test_calidad_rechaza_cambio_de_calendario_jobs_sin_comprobacion():
    rec = _mitigacion_bd_auditable()
    rec["accion_preventiva"] = "Reprogramar los jobs nocturnos y ajustar su calendario sin demora."
    perfil = servicio._perfil_alerta("ALERTA Sesiones Alto Tiempo Ejecucion")
    assert servicio._motivo_pertinencia_mitigacion(perfil, rec, {"examinados": 91}) == (
        "accion_preventiva", "jobs_sin_evidencia_suficiente"
    )


def test_calidad_admite_investigacion_secundaria_documentada_y_prevencion_condicionada():
    rec = _mitigacion_bd_auditable()
    rec["hipotesis"] = "Las sesiones largas podrían relacionarse con trabajos programados concurrentes no confirmados."
    rec["accion_sugerida"] = "Revisar sesiones activas y contrastar duración de consultas con jobs del mismo período."
    rec["accion_preventiva"] = "Si se confirma una interferencia, reprogramar jobs con aprobación del especialista."
    perfil = servicio._perfil_alerta("ALERTA Sesiones Alto Tiempo Ejecucion")
    ev = {"examinados": 100, "detalles_documentados_catalogo": [
        {"patron": "jobs_programados", "actual": 26}
    ]}
    assert servicio._apoyo_factor_secundario(ev, "jobs")
    assert servicio._motivo_pertinencia_mitigacion(perfil, rec, ev) is None


def test_calidad_no_acepta_optimizacion_productiva_antes_de_confirmar():
    rec = _mitigacion_bd_auditable()
    rec["accion_preventiva"] = "Optimizar todas las consultas y cambiar sus planes para mejorar el servicio."
    perfil = servicio._perfil_alerta("ALERTA Sesiones Alto Tiempo Ejecucion")
    assert servicio._motivo_pertinencia_mitigacion(perfil, rec, {"examinados": 30}) == (
        "accion_preventiva", "cambio_sin_validacion_tecnica"
    )


def test_calidad_integracion_recupera_p04_campo_invalido_tras_segunda_respuesta(
    filtros, datos_mensuales, monkeypatch,
):
    _datos_top4_ia(monkeypatch)
    llamadas = []

    def fake(contexto, tarea):
        assert tarea == "tendencias"
        llamadas.append(contexto)
        if len(llamadas) == 1:
            salida = _narrativa_para_top4(["P01", "P02", "P03", "P04"])
            salida["proyectos"][3]["accion_recomendada"] = (
                "Realizar un análisis de los datos disponibles."
            )
            return salida, "gpt-4o-mini"
        assert contexto["modo_generacion"] == "solo_proyecto"
        assert contexto["ids_proyectos_requeridos"] == ["P04"]
        assert "accion_recomendada" in contexto["nota_revision"]
        # Structured Outputs contiene los cinco campos, pero cuatro no cumplen
        # requisitos de longitud; el servicio debe reutilizar los ya aprobados.
        corregido = {**_texto_proyecto_ia(
            "Correlacionar sesiones y consultas lentas con eventos de espera."
        ), "evidencia_id": "P04"}
        for campo in servicio._CAMPOS_PROYECTO_IA:
            if campo != "accion_recomendada":
                corregido[campo] = "texto corto"
        return {"proyectos": [corregido], "hallazgos": [], "hipotesis": [],
                "acciones": []}, "gpt-4o-mini"

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    resultado = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11"
    ))
    assert resultado["origen"] == "ia"
    assert len(llamadas) == 2
    assert all(p["accion_recomendada"] for p in resultado["explicaciones_por_proyecto"])
    assert all(p["diagnostico_tecnico"] != "texto corto"
               for p in resultado["explicaciones_por_proyecto"])


def test_calidad_mitigacion_mantiene_no_fallback_con_rechazo_persistente(
    filtros, monkeypatch,
):
    monkeypatch.setattr(servicio.repo, "total_incidentes", lambda *_: 50)
    monkeypatch.setattr(servicio.repo, "alertas_mas_frecuentes", lambda *_a, **_kw: [
        {"descripcion": "ALERTA Sesiones Alto Tiempo Ejecucion", "tickets": 20}])
    monkeypatch.setattr(servicio.repo, "desgloses_alertas", lambda *_a, **_kw: [])
    monkeypatch.setattr(servicio.repo_actual, "obtener_tickets_para_patrones_ia", lambda *_a, **_kw: [])
    intentos = []

    def fake(ctx, tarea):
        intentos.append(ctx)
        return {"recomendaciones": [{
            "evidencia_id": "A01",
            "hipotesis": "Las sesiones largas podrían deberse a fallas en los jobs programados.",
            "accion": "Revisar el estado de sesiones activas y las consultas afectadas.",
            "como_verificar": "Correlacionar bitácoras de sesiones y duración de consultas con alertas.",
            "accion_preventiva": "Modificar la programación de jobs y ajustar los horarios de ejecución.",
            "indicador_seguimiento": "Medir sesiones largas por semana y la duración promedio.",
        }]}, "gpt-4o-mini"

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    with pytest.raises(servicio.IAObligatoriaNoDisponible, match="RECOMENDACIONES_IA_INCOMPLETAS"):
        servicio.mitigar_alertas(None, MitigacionAlertasIAIn(filtros=filtros))
    assert len(intentos) == 3
    assert "jobs_sin_evidencia_suficiente" in intentos[1].get("nota_revision", "")


def test_calidad_rechaza_causa_raiz_declarada_sin_comprobacion():
    p = _proyecto_para_ia(
        {"dimension": "tipo_incidente", "nombre": "Alto Consumo de Disco", "delta": 15},
    )
    propuesta = _texto_proyecto_ia(
        "Revisar crecimiento de filesystem, disco y umbrales históricos con monitoreo."
    )
    propuesta["diagnostico_tecnico"] = "Los incidentes se deben a un error de almacenamiento comprobado."
    with pytest.raises(servicio.ValidacionNarrativaIAError) as err:
        servicio._validar_campos_proyecto_ia(p, propuesta)
    assert err.value.motivo == "causa_raiz_afirmada_sin_verificacion"


def test_calidad_rechaza_causa_confirmada_inventada_en_mitigacion():
    rec = _mitigacion_bd_auditable()
    rec["hipotesis"] = "Los incidentes son causados por consultas lentas de base de datos."
    perfil = servicio._perfil_alerta("ALERTA Sesiones Alto Tiempo Ejecucion")
    assert servicio._motivo_pertinencia_mitigacion(perfil, rec, {"examinados": 50}) == (
        "hipotesis", "causa_raiz_afirmada_sin_verificacion"
    )


# Fase 2M: corrección dirigida de calidad sin invalidar interpretaciones IA válidas.

def _caso_foco_proyecto(tipo: str, delta: int, accion: str) -> tuple[dict, dict, dict]:
    resultado = _resultado_auditoria_sql()
    resultado["explicaciones_por_proyecto"][0]["factores"] = [
        {"dimension": "tipo_incidente", "nombre": tipo, "anterior": 3,
         "actual": 3 + delta, "delta": delta},
        {"dimension": "tipo_incidente", "nombre": "Bloqueo de BD", "anterior": 1,
         "actual": 2, "delta": 1},
    ]
    respuesta = _texto_proyecto_ia(accion)
    respuesta["evidencia_id"] = "P01"
    return resultado, {"P01": respuesta}, {
        "variacion_global": {"anterior": 747, "actual": 890, "delta": 143},
        "evidencias": servicio._catalogo_diagnostico(resultado),
    }


def test_fase2m_recupera_accion_disponibilidad_con_otros_campos_incompletos(monkeypatch):
    resultado, acumulados, contexto = _caso_foco_proyecto(
        "Indisponibilidad de BD", 35,
        "Analizar sesiones bloqueadoras y locks del motor de base de datos.",
    )
    anterior = acumulados["P01"].copy()
    assert servicio._foco_por_tipo_pendiente(resultado, acumulados) == ["P01"]
    llamadas = []

    def fake(ctx, tarea):
        assert tarea == "tendencias"
        llamadas.append(ctx)
        assert ctx["ids_proyectos_requeridos"] == ["P01"]
        assert "disponibilidad" in ctx["nota_revision"]
        assert "PROYECTO PRIVADO" not in str(ctx)
        # La API requiere 5 textos estructurados, pero cuatro pueden ser
        # inadecuados; la recuperación solo debe utilizar la nueva acción.
        return {"proyectos": [{
            "evidencia_id": "P01",
            "accion_recomendada": (
                "Correlacionar las ventanas de indisponibilidad de la instancia "
                "y servicio con los logs de caída y los eventos de monitoreo."
            ),
            "diagnostico_tecnico": "texto corto", "como_verificar": "texto corto",
            "accion_preventiva": "texto corto", "indicador_seguimiento": "texto corto",
        }]}, "gpt-4o-mini"

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    servicio._refinar_foco_proyectos_ia(resultado, contexto, acumulados, "test00")
    assert len(llamadas) == 1
    assert servicio._foco_por_tipo_pendiente(resultado, acumulados) == []
    assert "indisponibilidad" in acumulados["P01"]["accion_recomendada"]
    for campo in ("diagnostico_tecnico", "como_verificar", "accion_preventiva", "indicador_seguimiento"):
        assert acumulados["P01"][campo] == anterior[campo]


def test_fase2m_reintenta_capacidad_hasta_que_accion_sea_pertinente(monkeypatch):
    resultado, acumulados, contexto = _caso_foco_proyecto(
        "Alto Consumo de Disco", 15,
        "Revisar sesiones bloqueadoras y transacciones SQL.",
    )
    solicitudes = []

    def fake(ctx, tarea):
        solicitudes.append(ctx.copy())
        accion = (
            "Revisar el rendimiento de las sesiones y las consultas SQL."
            if len(solicitudes) == 1 else
            "Contrastar el crecimiento del filesystem y espacio libre con umbrales de capacidad."
        )
        return {"proyectos": [{"evidencia_id": "P01", "accion_recomendada": accion}]}, "gpt-4o-mini"

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    servicio._refinar_foco_proyectos_ia(resultado, contexto, acumulados, "test01")
    assert len(solicitudes) == 2
    assert servicio._foco_por_tipo_pendiente(resultado, acumulados) == []
    assert "filesystem" in acumulados["P01"]["accion_recomendada"]
    assert all("PROYECTO PRIVADO" not in str(c) for c in solicitudes)


def test_fase2m_sin_mejora_conserva_ia_y_alerta_visible(monkeypatch, caplog):
    resultado, acumulados, contexto = _caso_foco_proyecto(
        "Alto Consumo de Disco", 15,
        "Revisar las sesiones bloqueadoras y las transacciones SQL.",
    )
    original = acumulados["P01"].copy()
    llamadas = []

    def fake(ctx, tarea):
        llamadas.append(ctx)
        return {"proyectos": [{"evidencia_id": "P01",
                              "accion_recomendada": "Inspeccionar sesiones bloqueadoras SQL y transacciones."}]}, "gpt-4o-mini"

    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    with caplog.at_level("WARNING"):
        servicio._refinar_foco_proyectos_ia(resultado, contexto, acumulados, "test02")
    assert len(llamadas) == 3
    assert acumulados["P01"] == original
    assert servicio._foco_por_tipo_pendiente(resultado, acumulados) == ["P01"]
    assert "foco_pendiente" in caplog.text
    assert "PROYECTO PRIVADO" not in caplog.text


def test_fase2m_no_llama_openai_si_segundo_tipo_es_comparable(monkeypatch):
    resultado, acumulados, contexto = _caso_foco_proyecto(
        "Sesiones Alto Tiempo Ejecucion", 12,
        "Contrastar consumo de disco y umbrales del filesystem con el histórico.",
    )
    resultado["explicaciones_por_proyecto"][0]["factores"][1] = {
        "dimension": "tipo_incidente", "nombre": "Alto Consumo de Disco", "delta": 7,
    }
    assert servicio._foco_por_tipo_pendiente(resultado, acumulados) == []
    monkeypatch.setattr(proveedor, "solicitar_json", lambda *_: (_ for _ in ()).throw(
        AssertionError("No requería corregir foco de categoría comparable")))
    servicio._refinar_foco_proyectos_ia(resultado, contexto, acumulados, "test03")


def test_fase2m_no_acepta_monitoreo_generico_como_foco_de_disponibilidad():
    perfil = servicio._perfil_alerta("Indisponibilidad de BD")
    assert not servicio._recomendacion_pertinente(perfil, {
        "accion_sugerida": "Implementar monitoreo general y revisar los reportes periódicos.",
    })
    assert servicio._recomendacion_pertinente(perfil, {
        "accion_sugerida": "Correlacionar eventos de caída de la instancia con registros de indisponibilidad.",
    })


# Recuperación de 503 residual en el quinto intento: campos Pxx aislados.
def test_fase2n_esquema_campo_proyecto_estricto_y_contrato_existente_intacto():
    formato = proveedor._formato_estricto("proyecto_campo")
    assert formato["strict"] is True
    assert formato["name"] == "canvia_proyecto_campo"
    esquema = formato["schema"]
    assert esquema["additionalProperties"] is False
    assert set(esquema["required"]) == {"evidencia_id", "campo", "texto"}
    assert set(proveedor._ESQUEMA_TENDENCIAS["properties"]) == {
        "hallazgos", "hipotesis", "acciones", "proyectos"
    }
    assert set(proveedor._ESQUEMA_MITIGACION["properties"]) == {"recomendaciones"}


def test_fase2n_contexto_compacto_conserva_campo_sin_nombres_privados():
    contexto = {
        "tarea": "diagnostico_tendencias",
        "modo_generacion": "solo_campo_proyecto",
        "campo_pendiente": "accion_recomendada",
        "ids_proyectos_requeridos": ["P04"],
        "evidencias": [
            {"evidencia_id": "P04", "dimension": "proyecto_anonimo", "delta": 19,
             "foco_tipo_dominante": {"perfil_tecnico": {"categoria": "capacidad"}}},
        ],
    }
    compacto = proveedor._contexto_tendencias_compacto(contexto, minimo=True)
    assert compacto["modo_generacion"] == "solo_campo_proyecto"
    assert compacto["campo_pendiente"] == "accion_recomendada"
    assert compacto["ids_proyectos_requeridos"] == ["P04"]
    assert compacto["evidencias"][0]["foco_tipo_dominante"]["perfil_tecnico"]["categoria"] == "capacidad"


def test_fase2n_proveedor_solicita_campo_con_json_schema_y_sin_guardar(monkeypatch):
    import sys
    import types
    from types import SimpleNamespace
    capturado = {}
    class Respuestas:
        def create(self, **kw):
            capturado.update(kw)
            return SimpleNamespace(status="completed", output_text=json.dumps({
                "evidencia_id": "P02", "campo": "accion_recomendada",
                "texto": "Correlacionar métricas de disco y crecimiento de filesystem con las alertas.",
            }))
    class Cliente:
        def __init__(self, **kwargs): self.responses = Respuestas()
    monkeypatch.setenv("OPENAI_API_KEY", "prueba-no-real")
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=Cliente))
    entrada = {"modo_generacion": "solo_campo_proyecto", "campo_pendiente": "accion_recomendada",
               "ids_proyectos_requeridos": ["P02"], "evidencias": [{"evidencia_id": "P02", "delta": 15}]}
    r, _ = proveedor.solicitar_json(entrada, "proyecto_campo")
    assert r["campo"] == "accion_recomendada"
    assert capturado["store"] is False
    assert capturado["text"]["format"]["schema"] == proveedor._ESQUEMA_CAMPO_PROYECTO
    assert json.loads(capturado["input"])["ids_proyectos_requeridos"] == ["P02"]


def test_fase2n_rescata_una_accion_sin_regenerar_otros_cuatro_campos(monkeypatch):
    p = _proyecto_para_ia({"dimension": "tipo_incidente", "nombre": "Alto Consumo de Disco", "delta": 15})
    resultado = {"proyectos": [{"evidencia_id": "P01", "nombre": p["proyecto"]}],
                 "explicaciones_por_proyecto": [p]}
    base = _texto_proyecto_ia("Realizar un análisis de los datos.")
    cache, fragmentos = {}, {}
    servicio._recolectar_proyectos_ia_validos(resultado, {"proyectos": [base]}, cache, fragmentos)
    assert set(fragmentos["P01"]) == set(servicio._CAMPOS_PROYECTO_IA) - {"accion_recomendada"}
    llamadas = []
    def fake(contexto, tarea):
        llamadas.append((tarea, contexto))
        return {"evidencia_id": "P01", "campo": contexto["campo_pendiente"],
                "texto": "Contrastar crecimiento de filesystem, capacidad y umbrales de disco con las alertas."}, "gpt-4o-mini"
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    m = servicio._recuperar_campos_proyecto_ia(resultado, {
        "variacion_global": {"delta": 15},
        "evidencias": [{"evidencia_id": "P01", "foco_tipo_dominante": {
            "perfil_tecnico": {"categoria": "capacidad"}, "delta": 15}}],
    }, "P01", cache, fragmentos, "traza1000")
    assert m == "gpt-4o-mini"
    assert len(llamadas) == 1
    assert llamadas[0][0] == "proyecto_campo"
    assert llamadas[0][1]["campo_pendiente"] == "accion_recomendada"
    assert "P01" in cache
    assert cache["P01"]["diagnostico_tecnico"] == base["diagnostico_tecnico"]
    assert "filesystem" in cache["P01"]["accion_recomendada"]


def test_fase2n_diagnostico_recupera_p01_tras_tres_reintentos_full(
    filtros, datos_mensuales, monkeypatch,
):
    llamadas = []
    def fake(contexto, tarea):
        llamadas.append((contexto, tarea))
        if tarea == "proyecto_campo":
            assert contexto["campo_pendiente"] == "accion_recomendada"
            return {"evidencia_id": "P01", "campo": "accion_recomendada",
                    "texto": "Correlacionar sesiones, consultas y eventos de espera con los incidentes."}, "gpt-4o-mini"
        r = _narrativa_para_top4(["P01"])
        r["proyectos"][0]["accion_recomendada"] = "Realizar un análisis general de los datos."
        return r, "gpt-4o-mini"
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    r = servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
        filtros=filtros, periodo_objetivo="2026-11"))
    assert r["origen"] == "ia"
    assert len(llamadas) == 5
    assert [t for _,t in llamadas] == ["tendencias"] * 4 + ["proyecto_campo"]
    assert r["explicaciones_por_proyecto"][0]["accion_recomendada"].startswith("Correlacionar sesiones")
    assert len(r["hallazgos"]) >= 1


def test_fase2n_rechaza_referencia_ajena_y_acepta_segunda_respuesta_correcta(monkeypatch):
    p = _proyecto_para_ia({"dimension": "tipo_incidente", "nombre": "Alto Consumo de Disco", "delta": 15})
    resultado = {"proyectos": [{"evidencia_id": "P01", "nombre": p["proyecto"]}],
                 "explicaciones_por_proyecto": [p]}
    base = _texto_proyecto_ia("Realizar un análisis general de los datos.")
    cache, fragmentos = {}, {}
    servicio._recolectar_proyectos_ia_validos(resultado, {"proyectos": [base]}, cache, fragmentos)
    llamadas = []
    def fake(contexto, tarea):
        llamadas.append(contexto)
        return {"evidencia_id": "P09" if len(llamadas) == 1 else "P01",
                "campo": "accion_recomendada",
                "texto": "Contrastar la capacidad y los umbrales de espacio con las alertas técnicas."}, "gpt-4o-mini"
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    servicio._recuperar_campos_proyecto_ia(resultado, {
        "variacion_global": {}, "evidencias": [{"evidencia_id": "P01", "delta": 15}],
    }, "P01", cache, fragmentos, "traza2000")
    assert len(llamadas) == 2
    assert "P01" in cache
    assert cache["P01"]["accion_recomendada"].startswith("Contrastar la capacidad")


def test_fase2n_fallo_persistente_rechaza_ia_incompleta_sin_fabricar_respuesta(
    filtros, datos_mensuales, monkeypatch,
):
    consultas = []
    def fake(contexto, tarea):
        consultas.append((contexto, tarea))
        if tarea == "proyecto_campo":
            return {"evidencia_id": "P01", "campo": contexto["campo_pendiente"],
                    "texto": "Realizar un análisis general de los datos del proyecto."}, "gpt-4o-mini"
        r = _narrativa_para_top4(["P01"])
        r["proyectos"][0]["accion_recomendada"] = "Revisar los datos en general."
        return r, "gpt-4o-mini"
    monkeypatch.setattr(proveedor, "solicitar_json", fake)
    with pytest.raises(servicio.IAObligatoriaNoDisponible, match="PROYECTOS_IA_INCOMPLETOS"):
        servicio.diagnosticar_tendencias(None, DiagnosticoTendenciasIAIn(
            filtros=filtros, periodo_objetivo="2026-11"))
    assert len(consultas) == 6
    assert all(t == "proyecto_campo" for _,t in consultas[4:])
