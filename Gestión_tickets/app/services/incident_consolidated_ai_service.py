"""Tendencias y mitigación IA obligatoria con evidencia contable SQL.

Reglas clave:
- Todas las cifras proceden de SQL Server (sin SQL generado por IA).
- No se envían proyectos, descripciones, servidores, Ticket_ID ni texto libre al LLM.
- Las menciones en muestras no son causas demostradas ni estimaciones globales.
- Ante fallos de OpenAI se devuelve error explícito, nunca narrativas por reglas.
- Ninguna escritura a SQL Server.
"""
from __future__ import annotations

import logging
import re
import uuid
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.repositories import incident_consolidated_ai_repository as repo
from app.repositories import incident_consolidated_repository as repo_actual
from app.schemas.consolidated_import_schema import IncidentConsolidatedDashboardFilters
from app.schemas.incident_consolidated_ai_schema import (
    DiagnosticoTendenciasIAIn, MitigacionAlertasIAIn,
)
from app.services.incident_analysis_ai_cross_service import _procesar_menciones
from app.services import incident_consolidated_ai_provider as proveedor

logger = logging.getLogger(__name__)


class IAObligatoriaNoDisponible(RuntimeError):
    """La IA no produjo una respuesta completa y verificable; no hay fallback narrativo."""

    def __init__(self, codigo: str):
        self.codigo = codigo if re.fullmatch(r"[A-Z0-9_]{3,70}", codigo) else "IA_RESPUESTA_NO_VALIDA"
        super().__init__(self.codigo)


def _fallo_ia(exc: Exception) -> IAObligatoriaNoDisponible:
    codigo = proveedor.codigo_error(exc)
    if isinstance(exc, ValueError) and str(exc) in {
        "RECOMENDACIONES_IA_INCOMPLETAS", "RECOMENDACION_IA_IMPERTINENTE",
        "PROYECTOS_IA_INCOMPLETOS", "PROYECTO_IA_IMPERTINENTE",
    }:
        codigo = str(exc)
    return IAObligatoriaNoDisponible(codigo)


# Etiquetas exclusivamente de presentacion; los periodos SQL conservan YYYY-MM.
_MESES_ES = (
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
)


def _nombre_mes(periodo: str | date) -> str:
    """Nombre del mes en castellano, independiente del locale del servidor."""
    fecha = date.fromisoformat(f"{periodo}-01") if isinstance(periodo, str) else periodo
    return f"{_MESES_ES[fecha.month - 1]} de {fecha.year}"


def _rango_meses_legible(anterior: str, actual: str) -> str:
    """Ej.: Septiembre y Octubre de 2026; maneja tambien cambio de anio."""
    inicio = date.fromisoformat(f"{anterior}-01")
    fin = date.fromisoformat(f"{actual}-01")
    if inicio.year == fin.year:
        return f"{_MESES_ES[inicio.month - 1]} y {_MESES_ES[fin.month - 1]} de {fin.year}"
    return f"{_nombre_mes(inicio)} y {_nombre_mes(fin)}"


def _mes_siguiente(mes: date) -> date:
    if mes.month == 12:
        return date(mes.year + 1, 1, 1)
    return date(mes.year, mes.month + 1, 1)


def _mes_anterior(mes: date) -> date:
    if mes.month == 1:
        return date(mes.year - 1, 12, 1)
    return date(mes.year, mes.month - 1, 1)


def _porcentaje(numerador: int, denominador: int) -> float | None:
    return round(100.0 * numerador / denominador, 2) if denominador else None


def _validar_filtros(filtros: IncidentConsolidatedDashboardFilters) -> None:
    if filtros.desde and filtros.hasta and filtros.desde > filtros.hasta:
        raise ValueError("La fecha 'desde' no puede ser posterior a 'hasta'.")


def _fecha_objetivo(db: Session, solicitud: DiagnosticoTendenciasIAIn) -> date:
    filtros = solicitud.filtros
    periodo = solicitud.periodo_objetivo or filtros.periodo
    if periodo:
        objetivo = date.fromisoformat(f"{periodo}-01")
    else:
        fecha = repo.ultima_fecha_registrada(db, filtros)
        if fecha is None:
            fecha = filtros.hasta or date.today()
        objetivo = fecha.replace(day=1)
        # Los meses en curso no se contrastan con meses enteros anteriores.
        if _mes_siguiente(objetivo) > date.today():
            objetivo = _mes_anterior(objetivo)
        # El rango declarado podría terminar antes de cerrar el mes con datos.
        if filtros.hasta and filtros.hasta < _mes_siguiente(objetivo) - timedelta(days=1):
            objetivo = _mes_anterior(objetivo)
    if _mes_siguiente(objetivo) > date.today():
        raise ValueError("El periodo objetivo debe ser un mes calendario completo.")
    if filtros.hasta and filtros.hasta < _mes_siguiente(objetivo) - timedelta(days=1):
        raise ValueError("El periodo objetivo no está completo dentro de 'hasta'.")
    if solicitud.alcance == "proyecto" and not (filtros.proyecto or "").strip():
        raise ValueError("Para alcance 'proyecto' debes seleccionar un proyecto.")
    return objetivo


def _contribuciones(
    filas: list[dict], prefijo: str, limite: int, *, sentido: int = 1
) -> tuple[list[dict], int]:
    """Prioriza los aumentos o disminuciones sin alterar sus deltas reales."""
    positivos = sum(max(0, int(f.get("delta") or 0)) for f in filas)
    ordenadas = sorted(
        filas,
        key=lambda x: (-sentido * int(x["delta"]), -int(x["actual"]),
                       str(x.get("nombre", ""))),
    )
    top = []
    for fila in ordenadas[:limite]:
        anterior, actual = int(fila["anterior"]), int(fila["actual"])
        delta = actual - anterior
        top.append({
            "evidencia_id": f"{prefijo}{len(top)+1:02d}",
            "nombre": str(fila["nombre"]),
            "anterior": anterior,
            "actual": actual,
            "delta": delta,
            "variacion_porcentual": _porcentaje(delta, anterior),
            "porcentaje_incrementos_positivos": _porcentaje(max(0, delta), positivos),
        })
    residual = sum(int(f["delta"]) for f in ordenadas[limite:])
    return top, residual


def _cruces(filas: list[dict], campo: str, prefijo: str) -> list[dict]:
    resultado = []
    for fila in filas:
        if int(fila["delta"]) <= 0:
            continue
        resultado.append({
            "evidencia_id": f"{prefijo}{len(resultado)+1:02d}",
            "proyecto": str(fila["proyecto"]),
            "categoria": str(fila[campo]),
            "anterior": int(fila["anterior"]),
            "actual": int(fila["actual"]),
            "delta": int(fila["delta"]),
        })
    return resultado


def _filtros_mes(
    filtros: IncidentConsolidatedDashboardFilters, inicio: date, fin_exclusivo: date,
    proyecto: str | None = None, descripcion: str | None = None,
) -> IncidentConsolidatedDashboardFilters:
    cambios: dict[str, Any] = {
        "desde": inicio,
        "hasta": fin_exclusivo - timedelta(days=1),
        "periodo": None,
    }
    if proyecto is not None:
        cambios["proyecto"] = proyecto
    if descripcion is not None:
        cambios["descripcion"] = descripcion
    return filtros.model_copy(update=cambios)


def _evidencia_mensual(
    db: Session,
    filtros: IncidentConsolidatedDashboardFilters,
    inicio_anterior: date,
    inicio_actual: date,
    fin_actual: date,
    total_anterior: int,
    total_actual: int,
    *,
    ambito: str,
    codigo: str,
    proyecto: str | None = None,
    max_muestra: int = 650,
) -> dict:
    poblaciones = []
    for inicio, fin, total in (
        (inicio_anterior, inicio_actual, total_anterior),
        (inicio_actual, fin_actual, total_actual),
    ):
        mes_filtros = _filtros_mes(filtros, inicio, fin, proyecto=proyecto)
        filas = repo_actual.obtener_tickets_para_patrones_ia(
            db, mes_filtros, limite=max_muestra
        ) if total else []
        poblaciones.append(_procesar_menciones(filas, total))

    anterior, actual = poblaciones
    antes_sintomas = {x["patron"]: x for x in anterior["sintomas"]}
    hoy_sintomas = {x["patron"]: x for x in actual["sintomas"]}
    etiquetas = sorted(
        set(antes_sintomas) | set(hoy_sintomas),
        key=lambda e: (-hoy_sintomas.get(e, {}).get("tickets", 0), e),
    )
    patrones = []
    for etiqueta in etiquetas[:8]:
        prev = antes_sintomas.get(etiqueta, {})
        now = hoy_sintomas.get(etiqueta, {})
        patrones.append({
            "patron": etiqueta,
            "anterior": int(prev.get("tickets", 0)),
            "actual": int(now.get("tickets", 0)),
            "altas_anterior": int(prev.get("altas", 0)),
            "altas_actual": int(now.get("altas", 0)),
        })
    return {
        "evidencia_id": codigo,
        "ambito": ambito,
        "proyecto": proyecto,
        "examinados_anterior": anterior["examinados"],
        "examinados_actual": actual["examinados"],
        "universo_anterior": total_anterior,
        "universo_actual": total_actual,
        "cobertura_completa_anterior": anterior["cobertura_completa"],
        "cobertura_completa_actual": actual["cobertura_completa"],
        "patrones": patrones,
        "advertencia": (
            "Son menciones detectadas localmente, no diagnósticos; cuando no se examina "
            "el universo completo la muestra es reciente, no aleatoria y no extrapolable."
        ),
    }


def _catalogo_diagnostico(resultado: dict) -> list[dict]:
    """Contexto cerrado y ANÓNIMO para OpenAI; no incluye nombres originales."""
    comp = resultado["comparacion"]
    catalogo = [{
        "evidencia_id": "T01", "dimension": "volumen_global",
        "anterior": comp["tickets_anterior"], "actual": comp["tickets_actual"],
        "delta": comp["delta"], "criterio": "comparacion_meses_calendario_completos",
    }]
    explicaciones = {e["proyecto"]: e for e in resultado.get("explicaciones_por_proyecto", [])}
    for campo, dimension in (
        ("proyectos", "proyecto_anonimo"),
        ("tipos", "tipo_anonimo"),
        ("descripciones", "descripcion_anonima"),
    ):
        for item in resultado[campo][:4]:
            evidencia = {
                "evidencia_id": item["evidencia_id"], "dimension": dimension,
                "anterior": item["anterior"], "actual": item["actual"],
                "delta": item["delta"],
                **({"perfil_tecnico": _perfil_alerta(item["nombre"])} if campo == "descripciones" else {}),
            }
            if campo in {"tipos", "descripciones"}:
                # El modelo no recibe el nombre libre de la categoria, pero SI
                # una clasificacion tecnica local y cerrada de su significado.
                # Antes, los Kxx no incluian este perfil: la IA no podia saber
                # que el incremento mayor correspondia a consumo de disco.
                evidencia["perfil_tecnico"] = _perfil_alerta(item["nombre"])
            if campo == "proyectos" and item["nombre"] in explicaciones:
                p = explicaciones[item["nombre"]]
                evidencia["otros_tipos_delta"] = p.get("otros_tipos_delta", 0)
                evidencia["factores_por_proyecto"] = [{
                    "dimension": f["dimension"], "anterior": f["anterior"],
                    "actual": f["actual"], "delta": f["delta"],
                    # IMPORTANTE: perfilar tipos Y descripciones; no solo alertas.
                    # Siempre se envia una etiqueta cerrada, nunca el nombre real.
                    "perfil_tecnico": _perfil_alerta(f["nombre"]),
                } for f in p.get("factores", [])[:6]]
                tipos_proyecto = [f for f in p.get("factores", [])
                                  if f["dimension"] == "tipo_incidente" and f["delta"] > 0]
                if tipos_proyecto:
                    principal_tipo = max(tipos_proyecto, key=lambda f: int(f["delta"]))
                    evidencia["foco_tipo_dominante"] = {
                        "perfil_tecnico": _perfil_alerta(principal_tipo["nombre"]),
                        "delta": int(principal_tipo["delta"]),
                        "dimension": "tipo_incidente",
                    }
                # Catálogo cerrado de perfiles observados: orienta al modelo y
                # permite validar acciones contra más de una alerta del proyecto.
                evidencia["perfiles_pertinentes"] = _perfiles_reales_proyecto(p)
            catalogo.append(evidencia)
    referencias_p = {x["nombre"]: x["evidencia_id"] for x in resultado["proyectos"]}
    referencias_k = {x["nombre"]: x["evidencia_id"] for x in resultado["tipos"]}
    referencias_d = {x["nombre"]: x["evidencia_id"] for x in resultado["descripciones"]}
    for campo, dimension in (
        ("cruces_proyecto_tipo", "cruce_proyecto_tipo_anonimo"),
        ("cruces_proyecto_descripcion", "cruce_proyecto_descripcion_anonimo"),
    ):
        for item in resultado[campo][:3]:
            catalogo.append({
                "evidencia_id": item["evidencia_id"], "dimension": dimension,
                "anterior": item["anterior"], "actual": item["actual"],
                "delta": item["delta"], "mismo_ticket": True,
                "proyecto_ref": referencias_p.get(item["proyecto"]),
                "categoria_ref": (referencias_k if campo == "cruces_proyecto_tipo" else referencias_d).get(item["categoria"]),
                **({"perfil_tecnico": _perfil_alerta(item["categoria"])} if campo == "cruces_proyecto_descripcion" else {}),
            })
    indice_documental = 0
    for explicacion in resultado.get("explicaciones_por_proyecto", [])[:4]:
        referencia = referencias_p.get(explicacion["proyecto"])
        if not referencia:
            continue
        documento = explicacion.get("evidencia_documental") or {}
        if not (documento.get("causa_con_texto_actual", 0) or
                documento.get("causa_con_texto_anterior", 0) or
                documento.get("solucion_con_texto_actual", 0)):
            continue
        indice_documental += 1
        catalogo.append({
            "evidencia_id": f"E{indice_documental:02d}",
            "dimension": "documentacion_de_tickets_por_proyecto",
            "proyecto_ref": referencia,
            "examinados_anterior": documento.get("examinados_anterior", 0),
            "examinados_actual": documento.get("examinados_actual", 0),
            "causa_con_texto_anterior": documento.get("causa_con_texto_anterior", 0),
            "causa_con_texto_actual": documento.get("causa_con_texto_actual", 0),
            "detalle_con_texto_actual": documento.get("detalle_con_texto_actual", 0),
            "solucion_con_texto_actual": documento.get("solucion_con_texto_actual", 0),
            "categorias_causa": documento.get("categorias_causa", [])[:4],
            "categorias_detalle": documento.get("categorias_detalle", [])[:4],
            "categorias_solucion": documento.get("categorias_solucion", [])[:4],
            "coincidencias_documentadas": documento.get("coincidencias_causa_solucion", [])[:3],
            "cobertura": "muestra_reciente_no_aleatoria",
        })
    for evidencia in resultado["evidencias_tecnicas"]:
        catalogo.append({
            "evidencia_id": evidencia["evidencia_id"],
            "dimension": "menciones_tecnicas_locales",
            "ambito": evidencia["ambito"],
            "examinados_anterior": evidencia["examinados_anterior"],
            "examinados_actual": evidencia["examinados_actual"],
            "universo_anterior": evidencia["universo_anterior"],
            "universo_actual": evidencia["universo_actual"],
            "cobertura_completa_anterior": evidencia["cobertura_completa_anterior"],
            "cobertura_completa_actual": evidencia["cobertura_completa_actual"],
            # Los nombres de estos patrones son catálogo fijo, no textos de tickets.
            "patrones": [{"patron": p["patron"], "anterior": p["anterior"],
                          "actual": p["actual"]} for p in evidencia["patrones"][:5]],
        })
    return catalogo


def _perfil_alerta(descripcion: str) -> dict[str, str]:
    """Clasificación conservadora local: nunca se envía la descripción a OpenAI.

    La clasificación se infiere del título y NO constituye diagnóstico.
    """
    texto = unicodedata.normalize("NFKD", descripcion).encode("ascii", "ignore").decode().lower()
    tecnologia = "no_confirmada"
    if re.search(r"\b(?:jvm|java|thread|threads)\b", texto):
        tecnologia = "jvm"
    elif re.search(r"\b(?:oracle|ora[- ]?\d{4,5}|plsql|rman)\b", texto):
        tecnologia = "oracle"
    elif re.search(r"\b(?:sql server|mssql|sqlserver|spid)\b", texto):
        tecnologia = "sql_server"
    categoria = "sin_clasificar"
    if tecnologia == "jvm" and re.search(r"deadlock|bloqueo|bloquead|blocked", texto):
        categoria = "deadlock_jvm"
    elif re.search(r"sesion|session", texto) and re.search(r"tiempo|ejecuc|lenta|long|duracion", texto):
        categoria = "sesiones_largas"
    elif re.search(r"deadlock|bloqueo|bloquead|blocking", texto):
        categoria = "bloqueos_bd" if tecnologia != "jvm" else "bloqueo_jvm"
    elif re.search(r"espacio|tablespace|disco|storage|capacity|capacidad", texto):
        categoria = "capacidad"
    elif re.search(r"lentitud|lenta|slow|alto consumo (?:de )?(?:cpu|memoria)|high cpu|memory usage|cpu utilization", texto):
        categoria = "rendimiento"
    elif re.search(r"backup|respaldo|rman|copia de seguridad", texto):
        categoria = "respaldo"
    elif re.search(r"job|scheduler|tarea programada|batch", texto):
        categoria = "jobs"
    elif re.search(r"conexion|connect|listener|timeout", texto):
        categoria = "conectividad"
    elif re.search(r"caida|indisponib|unavailable|sin servicio", texto):
        categoria = "disponibilidad"
    return {"categoria": categoria, "tecnologia": tecnologia,
            "fuente": "indicio_de_titulo_sin_causa_confirmada"}


def _plan_por_perfil(perfil: dict[str, str], patrones: list[dict], examinados: int) -> tuple[str, str, str, str, str]:
    """Plan NO destructivo: hipótesis, revisión, evidencia, prevención, indicador."""
    categoria = perfil["categoria"]
    if categoria == "deadlock_jvm":
        return (
            "El título menciona un posible interbloqueo de hilos JVM; el origen aún debe confirmarse con trazas de aplicación.",
            "Obtener thread dumps y trazas de JVM cercanas a cada alerta; identificar hilos, monitores y objetos de sincronización implicados.",
            "Correlacionar bloqueos entre hilos, stack traces, despliegues y hora de ocurrencia con el equipo de aplicación.",
            "Si se confirma la causa, coordinar con desarrollo la corrección del orden de adquisición de locks o sincronización, probar en entorno controlado y aprobar el despliegue.",
            "Comparar alertas de deadlock JVM por semana y número de bloqueos confirmados antes y después de la corrección.",
        )
    if categoria == "bloqueo_jvm":
        return (
            "El título sugiere hilos bloqueados en la JVM, sin demostrar un deadlock confirmado.",
            "Revisar thread dumps y estados BLOCKED/WAITING, monitores y trazas de aplicación en el momento de la alerta.",
            "Contrastar la cronología de hilos bloqueados con las alertas y documentar el componente responsable.",
            "Si se confirma contención, acordar con desarrollo cambios de sincronización o manejo de recursos, con pruebas y aprobación.",
            "Alertas de hilos bloqueados por semana y tiempo de espera observado en monitoreo.",
        )
    if categoria == "sesiones_largas":
        motor = perfil["tecnologia"]
        enfoque = "SQL_ID y eventos de espera" if motor == "oracle" else "consultas y eventos de espera"
        return (
            "El título reporta sesiones de larga ejecución; pueden existir consultas lentas, esperas o bloqueos, aún sin confirmar.",
            f"Identificar sesiones afectadas, {enfoque}, duración, planes de ejecución y bloqueos durante cada alerta.",
            "Correlacionar capturas de sesiones, tiempos de respuesta y métricas CPU/IO con el periodo de cada ticket.",
            "Si el análisis confirma un patrón, evaluar optimización de consultas, planes o concurrencia y ajustar umbrales solo con aprobación técnica.",
            "Alertas por sesiones largas por semana, duración y percentiles de tiempo de ejecución antes y después.",
        )
    if categoria == "rendimiento":
        return (
            "El título apunta a rendimiento o consumo de recursos; todavía no establece qué proceso origina la anomalía.",
            "Correlacionar CPU, memoria, latencia y consultas activas con la hora de la alerta; revisar cambios de carga y planes de ejecución.",
            "Matriz temporal de recursos y consultas vinculadas con evidencias de monitoreo.",
            "Si se confirma saturación repetida, evaluar ajuste de consultas, capacidad o concurrencia con aprobación técnica.",
            "Alertas de rendimiento por semana y percentiles de consumo y latencia antes y después.",
        )
    if categoria == "bloqueos_bd":
        return (
            "El título menciona posibles bloqueos de base de datos; no identifica por sí solo la transacción bloqueadora.",
            "Identificar sesiones bloqueadoras y bloqueadas, cadenas de espera, sentencias y duración de las transacciones en los horarios indicados.",
            "Conservar grafo o registro de bloqueos y correlacionarlo con las alertas y el SQL afectado.",
            "Si se determina la causa, revisar duración de transacciones, índices, concurrencia y aislamiento con cambio aprobado.",
            "Número de alertas de bloqueo y duración acumulada de bloqueos por semana.",
        )
    if categoria == "capacidad":
        return (
            "El título menciona capacidad o espacio; debe comprobarse si se alcanzaron umbrales reales.",
            "Contrastar espacio disponible, consumo, crecimiento y alertas históricas de la instancia o volumen afectado.",
            "Registrar capacidad, umbrales e historial de crecimiento contra fechas de tickets.",
            "Si se confirma crecimiento sostenido, acordar capacidad preventiva o ajustes de umbrales según política y aprobación.",
            "Frecuencia de alertas de espacio y margen de capacidad respecto a umbrales por semana.",
        )
    if categoria == "respaldo":
        return (
            "La recurrencia de alertas de respaldo requiere comprobar resultados de ejecuciones y sus dependencias.",
            "Revisar logs de backups, duración, códigos de salida, destino y pruebas de restauración documentadas.",
            "Registrar ejecuciones fallidas y exitosas correlacionadas con la hora de cada alerta.",
            "Si se confirma una falla recurrente, corregir programación o dependencias tras aprobación y validar recuperación.",
            "Porcentaje de respaldos exitosos y alertas repetidas por semana.",
        )
    if categoria == "jobs":
        return (
            "El título hace referencia a jobs o tareas programadas, sin demostrar por sí solo errores de ejecución.",
            "Revisar histórico, duración, logs, ventanas y dependencias de los jobs asociados.",
            "Documentar cada ejecución y correlacionarla con los tickets para identificar fallos repetidos.",
            "Si existe patrón confirmado, corregir dependencias, reintentos o ventanas de ejecución con aprobación.",
            "Jobs con error y alertas recurrentes por semana antes y después de las medidas.",
        )
    if categoria == "conectividad":
        return (
            "El título sugiere dificultades de conexión, pero el punto de falla todavía no está confirmado.",
            "Revisar logs de conexiones, listeners, red, timeouts y disponibilidad del servicio en cada evento.",
            "Contrastar tiempos de timeout y registros del servicio con la cronología de alertas.",
            "Si se confirma una causa, coordinar ajustes de conectividad o gestión de conexiones mediante cambio aprobado.",
            "Alertas de conexión por semana y tasa observada de timeouts del servicio.",
        )
    if categoria == "disponibilidad":
        return (
            "El título hace referencia a indisponibilidad; no identifica todavía el componente que la originó.",
            "Contrastar logs de instancia, monitoreo de disponibilidad y eventos de infraestructura en el intervalo afectado.",
            "Construir línea de tiempo de indisponibilidades verificadas y componentes afectados.",
            "Tras confirmar causa, proponer prevención específica de servicios, configuración o infraestructura con aprobación.",
            "Alertas de indisponibilidad y minutos de afectación verificados por semana.",
        )
    hip, accion, verificar = _accion_por_sintoma(patrones, examinados)
    return (hip, accion, verificar,
            "Establecer acciones preventivas solo después de verificar eventos recurrentes y sus causas técnicas.",
            "Comparar el número de alertas de la descripción por semana y documentar incidencias repetidas.")


def _recomendacion_pertinente(perfil: dict[str, str], recomendacion: dict[str, str]) -> bool:
    """Valida la ACCION contra la tecnología de la alerta, no solo la hipótesis.

    Evita atribuir pertinencia a una recomendación JVM cuyo diagnóstico menciona
    la JVM pero cuya acción real consiste en investigar planes de SQL Server.
    """
    categoria = perfil["categoria"]
    hipotesis = str(recomendacion.get("hipotesis") or "")
    accion = str(recomendacion.get("accion_sugerida") or "")
    verificar = str(recomendacion.get("como_verificar") or "")
    texto = " ".join((hipotesis, accion, verificar))

    if categoria in {"deadlock_jvm", "bloqueo_jvm"}:
        # La ACCION debe mencionar explícitamente los recursos de la JVM.
        pista_jvm = r"\b(?:thread(?:s)?|hilo(?:s)?|jvm|java|monitor(?:es)?|sincronizaci[oó]n|stack\s*traces?|thread\s*dumps?)\b"
        if not re.search(pista_jvm, accion, re.I):
            return False
        # Rechaza explícitamente actividades de SQL como respuesta principal.
        if re.search(r"\b(?:planes? de ejecuci[oó]n|sql_id|consultas? sql|sesiones? (?:sql|de bd|de base de datos)|sesiones? bloqueadoras?)\b", accion, re.I):
            return False
        return True

    if categoria == "sesiones_largas":
        return bool(re.search(
            r"\b(?:sesi[oó]n|sesiones|sql_id|consultas?|latencia|bloqueos?|"
            r"tiempos? de (?:respuesta|ejecuci[oó]n)|planes? de ejecuci[oó]n|eventos? de espera)\b",
            accion, re.I,
        ))
    if categoria == "bloqueos_bd":
        return bool(re.search(
            r"\b(?:bloqueos?|bloquead[oa]s?|sesiones?|transacciones?|locks?|deadlocks?|concurrencia)\b",
            accion, re.I,
        ))
    # Una recomendación sobre capacidad, backups o conectividad que solo diga
    # «analizar los incidentes» no es una respuesta técnica pertinente.
    pistas_por_perfil = {
        "capacidad": r"\b(?:espacio|tablespace|disco|filesystem|volumen|capacidad|storage|crecimiento|umbral)\b",
        "rendimiento": r"\b(?:cpu|memoria|rendimiento|consulta|latencia|i/o|io|tiempo de respuesta|plan de ejecuci[oó]n)\b",
        "respaldo": r"\b(?:backup|respaldo|restauraci[oó]n|restore|rman|recuperaci[oó]n|copia de seguridad)\b",
        "jobs": r"\b(?:job|jobs|scheduler|tareas? programadas?|batch|ejecuci[oó]n programada)\b",
        "conectividad": r"\b(?:conexi[oó]n|conectividad|listener|timeout|red|puerto|network)\b",
        "disponibilidad": r"\b(?:servicios?|disponibilidad|instancia|indisponibilidad|ca[ií]das?|uptime|estado operativo)\b",
    }
    pista = pistas_por_perfil.get(categoria)
    if pista:
        return bool(re.search(pista, accion, re.I))
    # Un perfil no clasificado solo permite análisis conservadores.
    return bool(texto.strip())


# Mitigación: el síntoma principal de una alerta y su tecnología deben guiar
# TODOS los campos, no solo la acción. Los patrones se aplican exclusivamente
# sobre la salida del modelo, nunca a textos sensibles de los tickets.
def _texto_para_pertinencia(valor: object) -> str:
    return "".join(
        caracter for caracter in unicodedata.normalize("NFKD", str(valor or "").lower())
        if not unicodedata.combining(caracter)
    )


_JVM_BLOQUEOS = re.compile(
    r"\b(?:deadlocks?|locks?|bloqueos?|bloquead[oa]s?|hilos?|threads?|"
    r"thread dumps?|stack traces?|monitores?|sincronizaci[oó]n|contenci[oó]n|"
    r"esperas?|concurrencia|acquisici[oó]n de locks?)\b", re.I,
)
_JVM_EVIDENCIA_ACCION = re.compile(
    r"\b(?:thread dumps?|stack traces?|hilos?|threads?|monitores?|"
    r"locks?|deadlocks?|sincronizaci[oó]n|bloqueos?|bloquead[oa]s?)\b", re.I,
)
_JVM_INDICADOR = re.compile(
    r"\b(?:deadlocks?|locks?|bloqueos?|bloquead[oa]s?|hilos?|threads?|"
    r"monitores?|sincronizacion|contencion)\b", re.I,
)
_DESVIO_JVM_SQL = re.compile(
    r"\b(?:sql(?: server|_id)?|mssql|oracle|bases? de datos|"
    r"sesiones? (?:sql|de (?:la )?(?:bd|base de datos))|"
    r"sesiones? bloqueadoras?|planes? de ejecucion|"
    r"transacciones? (?:sql|de (?:la )?(?:bd|base de datos)|en (?:la )?(?:bd|base de datos))|"
    r"logs? de transacciones? concurrentes|jobs? de (?:la )?bd)\b", re.I,
)
_DESVIO_JVM_GC = re.compile(
    r"\b(?:garbage collection|garbage collector|gc|gc pauses?|"
    r"recoleccion de basura|colector de basura|"
    r"configuracion (?:de )?(?:la )?recoleccion|"
    r"heap|memoria (?:de |en )?(?:la )?jvm|gestion de memoria|"
    r"memory management|memory leak|fugas? de memoria)\b", re.I,
)
_AJUSTE_JVM_IMPRECISO = re.compile(
    r"\b(?:ajustar|modificar|optimizar|cambiar|tunear|tuning|ajustes?)\b"
    r".{0,60}\b(?:configuracion (?:de )?(?:la )?jvm|parametros? (?:de )?(?:la )?jvm)\b", re.I,
)


_CAMBIO_OPERATIVO_SIN_CONDICION = re.compile(
    r"\b(?:optimizar|modificar|reprogramar|cambiar|ajustar|reestructurar|"
    r"mover|reconfigurar|eliminar|deshabilitar|aumentar|reducir)\b",
    re.I,
)
_VERIFICACION_PREVIA = re.compile(
    r"\b(?:si se confirma|si se verifica|tras confirmar|tras verificar|"
    r"tras validar|tras comprobar|despues de validar|"
    r"una vez (?:confirmad[oa]s?|verificad[oa]s?|validad[oa]s?|comprobad[oa]s?)|"
    r"previa (?:verificacion|validacion|aprobacion)|"
    r"despues de confirmar|en caso de confirmarse|cuando se confirme|"
    r"si se (?:demuestra|identifica|documenta)|"
    r"con evidencia confirmada|si el analisis confirma|"
    r"si se comprueba|sujeto a validacion)\b",
    re.I,
)
_FACTORES_SECUNDARIOS = {
    "jobs": re.compile(r"\b(?:jobs?|scheduler|tareas? programadas?|batch)\b", re.I),
    "respaldo": re.compile(r"\b(?:backups?|respaldos?|rman|copias? de seguridad)\b", re.I),
}
_NEXO_CAUSAL = re.compile(
    r"\b(?:causad|provocad|relacionad|vinculad|interfir|contribu|"
    r"afectando|debido|originad|generando)\w*\b", re.I,
)
_CAUSALIDAD_CONFIRMADA_SIN_EVIDENCIA = re.compile(
    r"\b(?:se debe(?:n)? a|son (?:directamente )?(?:causad|provocad|originad)\w*|"
    r"estan (?:directamente )?(?:causad|provocad|originad)\w*|"
    r"fueron (?:directamente )?(?:causad|provocad|originad)\w*|"
    r"(?:provocan|causan|originan) (?:los |las )?(?:incidentes|bloqueos|fallas))\b",
    re.I,
)


def _apoyo_factor_secundario(evidencia: dict, factor: str) -> bool:
    """Umbral conservador de menciones, NO prueba de causa raíz.

    Reúne los catálogos cerrados locales; no lee ni transmite texto libre.
    Las menciones pueden solaparse y NO se suman entre campos distintos.
    """
    regex = _FACTORES_SECUNDARIOS[factor]
    examinados = int(evidencia.get("examinados") or 0)
    maximo = 0
    for campo in ("sintomas", "causas_documentadas_catalogo",
                  "detalles_documentados_catalogo", "soluciones_documentadas_catalogo"):
        for item in evidencia.get(campo) or []:
            if not isinstance(item, dict) or not regex.search(str(item.get("patron") or "").replace("_", " ")):
                continue
            maximo = max(maximo, int(item.get("tickets") or item.get("actual") or 0))
    # Para muestras pequeñas: por lo menos 3; para muestras grandes: 10%.
    return maximo >= 3 and (examinados == 0 or maximo / examinados >= 0.10)


def _motivo_calidad_mitigacion(
    perfil: dict[str, str], recomendacion: dict[str, str], evidencia: dict | None,
) -> tuple[str, str] | None:
    """Evita convertir indicios minoritarios en cambios de producción.

    No reemplaza el juicio del especialista: solo bloquea desviaciones de alta
    confianza. La revisión de logs sin ajustes productivos sigue permitida.
    """
    categoria = perfil.get("categoria")
    hip = _texto_para_pertinencia(recomendacion.get("hipotesis"))
    if _CAUSALIDAD_CONFIRMADA_SIN_EVIDENCIA.search(hip):
        return ("hipotesis", "causa_raiz_afirmada_sin_verificacion")
    if categoria not in {"sesiones_largas", "bloqueos_bd"}:
        return None
    accion = _texto_para_pertinencia(recomendacion.get("accion_sugerida"))
    prevencion = _texto_para_pertinencia(recomendacion.get("accion_preventiva"))
    evidencia = evidencia or {}
    for factor, patron in _FACTORES_SECUNDARIOS.items():
        if not patron.search(" ".join((hip, accion, prevencion))):
            continue
        if factor == "jobs" and categoria == "bloqueos_bd":
            # Un job es posible, pero no se asume por una mención periférica.
            pass
        if _apoyo_factor_secundario(evidencia, factor):
            # Incluso con menciones suficientes, el nexo debe investigarse.
            if patron.search(prevencion) and _CAMBIO_OPERATIVO_SIN_CONDICION.search(prevencion) \
               and not _VERIFICACION_PREVIA.search(prevencion):
                return ("accion_preventiva", "factor_secundario_sin_confirmar")
            continue
        if patron.search(hip) and _NEXO_CAUSAL.search(hip):
            return ("hipotesis", f"{factor}_sin_evidencia_suficiente")
        if patron.search(prevencion) and _CAMBIO_OPERATIVO_SIN_CONDICION.search(prevencion):
            return ("accion_preventiva", f"{factor}_sin_evidencia_suficiente")
        if patron.search(accion):
            # Revisión complementaria no destructiva es legítima; la única acción
            # no debe desplazarse a un factor sin evidencia significativa.
            principal = re.compile(
                r"\b(?:consultas?|sql_id|planes? de ejecucion|eventos? de espera|"
                r"bloqueos?|sesiones? (?:activas?|bloqueadoras?)|"
                r"transacciones? bloqueadoras?)\b", re.I,
            )
            if not principal.search(accion):
                return ("accion_sugerida", f"{factor}_desplaza_sintoma_principal")
    if _CAMBIO_OPERATIVO_SIN_CONDICION.search(prevencion) and not _VERIFICACION_PREVIA.search(prevencion):
        return ("accion_preventiva", "cambio_sin_validacion_tecnica")
    return None


def _motivo_pertinencia_mitigacion(
    perfil: dict[str, str], recomendacion: dict[str, str], evidencia: dict | None = None,
) -> tuple[str, str] | None:
    """Indica el campo impertinente, con códigos seguros para logs.

    No afirma que GC o SQL nunca puedan estar asociados a la aplicación: exige
    evidencia específica antes de convertirlos en el foco de un deadlock JVM.
    La descripción del título es solo un indicio de categoría.
    """
    accion = str(recomendacion.get("accion_sugerida") or "")
    if _RECOMENDACION_GENERICA.search(accion):
        return ("accion_sugerida", "accion_generica")
    if not _recomendacion_pertinente(perfil, recomendacion):
        return ("accion_sugerida", "perfil_no_coincide")

    categoria = perfil.get("categoria")
    if categoria in {"deadlock_jvm", "bloqueo_jvm"}:
        # Prohibir desvíos no sustentados, incluso en prevención o indicadores.
        for campo in ("hipotesis", "accion_sugerida", "como_verificar", "accion_preventiva", "indicador_seguimiento"):
            texto = _texto_para_pertinencia(recomendacion.get(campo))
            if _DESVIO_JVM_GC.search(texto):
                return (campo, "desvio_gc_memoria")
            if _DESVIO_JVM_SQL.search(texto):
                return (campo, "desvio_sql_bd")
            if campo in {"accion_sugerida", "accion_preventiva"} and _AJUSTE_JVM_IMPRECISO.search(texto):
                return (campo, "ajuste_jvm_sin_evidencia")

        if not _JVM_BLOQUEOS.search(_texto_para_pertinencia(recomendacion.get("hipotesis"))) and not re.search(
            r"\bjvm\b", _texto_para_pertinencia(recomendacion.get("hipotesis"))
        ):
            return ("hipotesis", "hipotesis_ajena_a_jvm")
        if not _JVM_EVIDENCIA_ACCION.search(_texto_para_pertinencia(accion)):
            return ("accion_sugerida", "sin_revision_hilos_locks")
        if not _JVM_BLOQUEOS.search(_texto_para_pertinencia(recomendacion.get("accion_preventiva"))):
            return ("accion_preventiva", "prevencion_ajena_al_bloqueo")
        if not _JVM_INDICADOR.search(_texto_para_pertinencia(recomendacion.get("indicador_seguimiento"))):
            return ("indicador_seguimiento", "indicador_ajeno_al_bloqueo")

    elif categoria in {"sesiones_largas", "bloqueos_bd", "capacidad", "respaldo", "jobs", "conectividad"}:
        # Evita recomendar GC/JVM sin que la alerta sea de esa tecnología.
        if perfil.get("tecnologia") != "jvm":
            for campo in ("accion_sugerida", "accion_preventiva"):
                texto = _texto_para_pertinencia(recomendacion.get(campo))
                if _DESVIO_JVM_GC.search(texto):
                    return (campo, "desvio_gc_memoria")
                if re.search(r"\b(?:jvm|java|thread dumps?|threads?|hilos? (?:de )?jvm)\b", texto):
                    return (campo, "desvio_jvm")
    return _motivo_calidad_mitigacion(perfil, recomendacion, evidencia)


# Catálogo local cerrado: nunca se exponen ni envían textos libres de Causa/Solucion.
_PATRONES_DOCUMENTALES = (
    ("bloqueos_concurrencia", r"\b(?:deadlock|bloqueos?|bloquead[oa]s?|lock contention|en(?:-| )?espera)\b"),
    ("capacidad_espacio", r"\b(?:tablespace|espacio|disco|storage|capacity|disk full|filesystem)\b"),
    ("consultas_rendimiento", r"\b(?:lentitud|slow|latencia|performance|plan de ejecuci[oó]n|sql_id|query lenta|alto consumo)\b"),
    ("jobs_programados", r"\b(?:jobs?|scheduler|tareas? programadas?|batch)\b"),
    ("conectividad", r"\b(?:conexi[oó]n|connection|listener|timeout|red|network)\b"),
    ("respaldo", r"\b(?:backup|respaldo|rman|restauraci[oó]n|restore)\b"),
    ("disponibilidad", r"\b(?:indisponib|ca[ií]da|sin servicio|unavailable|instance down)"),
    ("sincronizacion_jvm", r"\b(?:deadlocks?|thread[s]?\s+blocked|hilos?\s+bloqueados?|synchronized|sincronizaci[oó]n|monitor\s+lock|lock\s+contention)\b"),
)
_TEXTO_NO_DOCUMENTADO = re.compile(
    r"^(?:sin (?:evidencia|informaci[oó]n|datos|causa|soluci[oó]n)|"
    r"no (?:aplica|identificad[oa]|especificad[oa])|n/?a|ningun[oa]?|"
    r"pendiente|por (?:revisar|confirmar)|desconocid[oa]|-+|\.+)$", re.I)


def _documentacion_util(valor: object) -> str:
    """Solo texto documentado y plausible. No se considera evidencia validada."""
    if not isinstance(valor, str):
        return ""
    texto = " ".join(valor.strip().split())[:600]
    if len(texto) < 8 or _TEXTO_NO_DOCUMENTADO.match(texto) or re.match(
        r"^(?:sin evidencia|sin informaci[oó]n|no aplica|no se identific[oó]|"
        r"por confirmar|pendiente de revisi[oó]n)\b", texto, re.I
    ) or re.search(r"\bsin evidencia t[eé]cnica suficiente\b", texto, re.I):
        return ""
    return texto


def _evidencia_documental(filas: list[dict]) -> dict:
    """Extrae evidencia estructurada por campo y por ticket, sin exponer texto libre.

    Detalle describe el evento, Causa documenta su interpretación y Solución
    registra actuaciones. Son fuentes distintas, no validaciones independientes.
    Las coincidencias solo se cuentan cuando están en el MISMO registro.
    Los conteos son relativos a la muestra examinada; nunca se extrapolan.
    """
    campos = ("detalle", "causa", "solucion")
    conteos = {campo: defaultdict(lambda: defaultdict(int)) for campo in campos}
    coincidencias = defaultdict(lambda: defaultdict(int))
    totales = {"anterior": 0, "actual": 0}
    con_texto = {campo: {"anterior": 0, "actual": 0} for campo in campos}
    for fila in filas:
        periodo = fila.get("mes")
        if periodo not in totales:
            continue
        totales[periodo] += 1
        etiquetas_por_campo: dict[str, set[str]] = {}
        for campo in campos:
            texto = _documentacion_util(fila.get(campo))
            if not texto:
                etiquetas_por_campo[campo] = set()
                continue
            con_texto[campo][periodo] += 1
            etiquetas = {
                categoria for categoria, patron in _PATRONES_DOCUMENTALES
                if re.search(patron, texto, re.I)
            }
            etiquetas_por_campo[campo] = etiquetas
            for categoria in etiquetas:
                conteos[campo][categoria][periodo] += 1
        for categoria in etiquetas_por_campo["causa"] & etiquetas_por_campo["solucion"]:
            coincidencias[categoria][periodo] += 1

    def ordenar_categorias(valores: dict) -> list[dict]:
        return sorted(({
            "patron": categoria,
            "anterior": cuentas.get("anterior", 0),
            "actual": cuentas.get("actual", 0),
            "altas_anterior": 0,
            "altas_actual": 0,
        } for categoria, cuentas in valores.items()),
            key=lambda fila: (-fila["actual"], fila["patron"]))[:6]

    respuesta = {
        "examinados_anterior": totales["anterior"],
        "examinados_actual": totales["actual"],
        "alcance": "Muestra reciente de registros, con conteos por campo y coincidencias dentro del ticket; no confirma causa raíz y requiere corroboración operativa.",
    }
    for campo in campos:
        respuesta[f"{campo}_con_texto_anterior"] = con_texto[campo]["anterior"]
        respuesta[f"{campo}_con_texto_actual"] = con_texto[campo]["actual"]
        respuesta[f"categorias_{campo}"] = ordenar_categorias(conteos[campo])
    respuesta["coincidencias_causa_solucion"] = ordenar_categorias(coincidencias)
    return respuesta


_ETIQUETAS_DOCUMENTALES = {
    "bloqueos_concurrencia": "bloqueos o concurrencia",
    "capacidad_espacio": "capacidad o espacio",
    "consultas_rendimiento": "consultas y rendimiento",
    "jobs_programados": "tareas programadas",
    "conectividad": "conectividad",
    "respaldo": "respaldos",
    "disponibilidad": "disponibilidad",
    "sincronizacion_jvm": "sincronización JVM",
}

# Las categorías documentales se relacionan con perfiles cerrados. La mera
# coocurrencia de palabras no permite decidir una causa, pero sí dónde investigar.
_CATEGORIAS_RELEVANTES = {
    "sesiones_largas": {"bloqueos_concurrencia", "consultas_rendimiento"},
    "bloqueos_bd": {"bloqueos_concurrencia"},
    "capacidad": {"capacidad_espacio"},
    "rendimiento": {"consultas_rendimiento", "capacidad_espacio"},
    "respaldo": {"respaldo"},
    "jobs": {"jobs_programados"},
    "conectividad": {"conectividad"},
    "disponibilidad": {"disponibilidad"},
    "deadlock_jvm": {"sincronizacion_jvm"},
    "bloqueo_jvm": {"sincronizacion_jvm"},
}


def _contexto_documental_concreto(documental: dict, categoria: str) -> str:
    """Frase auditable y pertinente, sin asignar causalidad a una palabra clave.

    Si un ticket tiene 2 campos con la misma mención, no se suman para inferir
    número de tickets. Solo se expone el número por campo y su denominador.
    """
    total = int(documental.get("examinados_actual") or 0)
    if total <= 0:
        return ""
    relevantes = _CATEGORIAS_RELEVANTES.get(categoria, set())
    observados = []
    for campo, nombre in (("causa", "Causa"), ("detalle", "Detalle"), ("solucion", "Solución")):
        for patron in documental.get(f"categorias_{campo}") or []:
            clave = patron.get("patron")
            cantidad = int(patron.get("actual") or 0)
            if cantidad > 0 and (not relevantes or clave in relevantes):
                observados.append((cantidad, nombre, clave))
    if not observados:
        return ""
    cantidad, nombre, clave = max(observados, key=lambda p: (p[0], p[1] == "Causa"))
    etiqueta = _ETIQUETAS_DOCUMENTALES.get(clave, "un patrón técnico")
    return (
        f"En {cantidad} de {total} tickets examinados se encontraron referencias "
        f"a {etiqueta} en el campo {nombre}. Es un indicio documental para "
        "priorizar la revisión de los eventos correspondientes."
    )


def _plan_proyecto(factores: list[dict], documental: dict) -> dict[str, str]:
    """Diagnóstico y prevención pertinentes al síntoma con MAYOR aumento.

    Los títulos indican solamente síntomas. La sección Causa es documentación
    de una muestra reciente; ninguna de las dos fuentes confirma raíz técnica.
    """
    primer_alerta = next((f for f in factores if f["dimension"] == "descripcion"), None)
    primer_tipo = next((f for f in factores if f["dimension"] == "tipo_incidente"), None)
    principal = primer_alerta or primer_tipo
    perfil = _perfil_alerta(principal["nombre"]) if principal else {
        "categoria": "sin_clasificar", "tecnologia": "no_confirmada",
    }
    hipotesis, accion, comprobacion, prevencion, indicador = _plan_por_perfil(perfil, [], 0)
    if perfil["categoria"] == "sin_clasificar":
        hipotesis = (
            "Los registros identifican un aumento de categorías o descripciones, "
            "pero no permiten inferir un componente técnico causante."
        )
        accion = (
            "Contrastar los tickets de las descripciones que aumentaron con "
            "Detalle, Causa, Solucion, bitácoras y cronología del servicio."
        )
        comprobacion = (
            "Matriz de tickets correlacionados por evento, con validación "
            "del equipo técnico responsable."
        )
        indicador = "Conteo semanal de incidentes de los tipos y alertas afectados."

    contexto = _contexto_documental_concreto(documental, perfil["categoria"])
    if contexto:
        hipotesis = f"{hipotesis} {contexto}"
        accion += " Contrastar estos registros documentales con los eventos de monitoreo del mismo período."

    return {
        "diagnostico_tecnico": hipotesis,
        "accion_recomendada": accion,
        "como_verificar": f"{comprobacion} Entregable: matriz de tickets por periodo y evidencia validada.",
        "accion_preventiva": prevencion,
        "indicador_seguimiento": indicador,
    }


def _verificacion_proyecto(factores: list[dict], documental: dict) -> str:
    """Contratos existentes: texto explícito de comprobación por proyecto."""
    plan = _plan_proyecto(factores, documental)
    return (
        f"{plan['accion_recomendada']} {plan['como_verificar']} "
        f"Seguimiento: {plan['indicador_seguimiento']}"
    )


def _explicaciones_proyecto(
    resultado: dict, filas_pt: list[dict], filas_pd: list[dict],
    evidencia_por_proyecto: dict[str, dict] | None = None,
) -> list[dict]:
    """Cada número sale del MISMO cruce por proyecto y nunca del total del proyecto.

    Los tipos y descripciones son dimensiones distintas: sus deltas no deben sumarse.
    La categoría del titular proviene directamente del primer factor de tipo.
    """
    evidencia_por_proyecto = evidencia_por_proyecto or {}
    resultado_final = []
    for p in resultado["proyectos"][:4]:
        if p["delta"] <= 0:
            continue
        factores = []
        for filas, dimension in ((filas_pt, "tipo_incidente"), (filas_pd, "descripcion")):
            relevantes = sorted(
                (r for r in filas if r.get("proyecto") == p["nombre"] and int(r["delta"]) > 0),
                key=lambda r: (-int(r["delta"]), -int(r["actual"]), str(r.get("categoria", ""))),
            )[:3]
            for r in relevantes:
                anterior_f = int(r["anterior"])
                actual_f = int(r["actual"])
                delta_f = actual_f - anterior_f
                # No confiar en un 'delta' precomputado ni en el total del proyecto.
                if delta_f != int(r["delta"]):
                    raise RuntimeError("INCONSISTENCIA_DELTA_CRUCE_PROYECTO")
                factores.append({
                    "dimension": dimension, "nombre": str(r["categoria"]),
                    "anterior": anterior_f, "actual": actual_f, "delta": delta_f,
                })
        tipos = [f for f in factores if f["dimension"] == "tipo_incidente"]
        descripciones = [f for f in factores if f["dimension"] == "descripcion"]
        doc = evidencia_por_proyecto.get(p["nombre"]) or _evidencia_documental([])
        if tipos:
            tipo = tipos[0]
            interpretacion = (
                f"El proyecto pasó de {p['anterior']} a {p['actual']} incidentes "
                f"(variación neta {p['delta']:+d}). El tipo '{tipo['nombre']}' cambió "
                f"de {tipo['anterior']} a {tipo['actual']} ({tipo['delta']:+d}), "
                "lo que constituye una contribución cuantitativa, no una causa raíz confirmada."
            )
        else:
            interpretacion = (
                f"El proyecto pasó de {p['anterior']} a {p['actual']} incidentes "
                f"(variación neta {p['delta']:+d}). No se identificaron aumentos "
                "positivos entre los cruces recuperados para este proyecto."
            )
        if tipos:
            suma_tipos_destacados = sum(f["delta"] for f in tipos)
            saldo_restante = int(p["delta"]) - suma_tipos_destacados
            etiqueta = ("El tipo destacado suma" if len(tipos) == 1
                        else f"Los {len(tipos)} tipos destacados suman")
            interpretacion += (
                f" {etiqueta} una variación de "
                f"{suma_tipos_destacados:+d}; los demás tipos no mostrados "
                f"tienen un saldo neto de {saldo_restante:+d}."
            )
        if descripciones:
            a = descripciones[0]
            interpretacion += (f" La descripción '{a['nombre']}' registró {a['delta']:+d} "
                               "tickets; requiere contraste con evidencias técnicas.")
        # El hallazgo ya contiene el cambio real por tipo y por alerta; se añade
        # únicamente documentación pertinente al síntoma, con denominador.
        perfil_foco = _perfil_alerta(descripciones[0]["nombre"])["categoria"] if descripciones else "sin_clasificar"
        contexto_doc = _contexto_documental_concreto(doc, perfil_foco)
        if contexto_doc:
            interpretacion += f" {contexto_doc}"
        plan = _plan_proyecto(factores, doc)
        resultado_final.append({
            "proyecto": p["nombre"], "anterior": p["anterior"],
            "actual": p["actual"], "delta": p["delta"],
            "factores": factores,
            "otros_tipos_delta": int(p["delta"]) - sum(f["delta"] for f in tipos),
            "otras_descripciones_delta": int(p["delta"]) - sum(f["delta"] for f in descripciones),
            "evidencia_documental": doc,
            "interpretacion": interpretacion,
            "como_verificar": _verificacion_proyecto(factores, doc),
            "diagnostico_tecnico": plan["diagnostico_tecnico"],
            "accion_recomendada": plan["accion_recomendada"],
            "accion_preventiva": plan["accion_preventiva"],
            "indicador_seguimiento": plan["indicador_seguimiento"],
        })
    return resultado_final


def _auditar_conciliacion_sql(resultado: dict) -> None:
    """Invariantes contables antes de solicitar narrativa a OpenAI.

    Nunca suma tipos con descripciones, porque son dimensiones distintas.
    Una suma inconsistente debe detener la entrega antes de mostrar una
    historia de IA que contradiga sus cifras de SQL Server.
    """
    comparacion = resultado["comparacion"]
    delta = comparacion.get("delta")
    if delta is None:
        return
    if int(comparacion["tickets_actual"]) - int(comparacion["tickets_anterior"]) != int(delta):
        raise RuntimeError("IA_CALIDAD_DELTA_GLOBAL_NO_CONCILIA")
    saldo_proyectos = (sum(int(p["delta"]) for p in resultado["proyectos"])
                       + int(resultado["otros_proyectos_delta"]))
    if saldo_proyectos != int(delta):
        raise RuntimeError("CONCILIACION_MENSUAL_INCORRECTA")
    for p in resultado.get("explicaciones_por_proyecto", []):
        if int(p["actual"]) - int(p["anterior"]) != int(p["delta"]):
            raise RuntimeError("IA_CALIDAD_DELTA_PROYECTO_NO_CONCILIA")
        for dimension, residual in (("tipo_incidente", "otros_tipos_delta"),
                                    ("descripcion", "otras_descripciones_delta")):
            factores = [f for f in p["factores"] if f["dimension"] == dimension]
            if any(int(f["actual"]) - int(f["anterior"]) != int(f["delta"])
                   for f in factores):
                raise RuntimeError("IA_CALIDAD_DELTA_FACTOR_NO_CONCILIA")
            if sum(int(f["delta"]) for f in factores) + int(p[residual]) != int(p["delta"]):
                raise RuntimeError("IA_CALIDAD_SALDO_FACTORES_NO_CONCILIA")


def _resumen_evolucion_mensual(resultado: dict) -> str:
    """Indica qué meses SUBIERON sin inferir automáticamente causas técnicas."""
    meses = resultado.get("evolucion_mensual") or []
    if len(meses) < 2:
        return ""
    transiciones = [m for m in meses[1:] if m.get("delta") is not None]
    if not transiciones:
        return ""
    subidas = [m for m in transiciones if m["delta"] > 0]
    bajadas = [m for m in transiciones if m["delta"] < 0]
    frases = [
        f"En la evolución de los últimos {len(meses)} meses con calendario completo, "
        f"hubo incrementos en {len(subidas)} de {len(transiciones)} comparaciones "
        "mensuales, según las aperturas registradas."
    ]
    if subidas:
        mayor = max(subidas, key=lambda m: m["delta"])
        frases.append(
            f"El aumento mensual más alto ocurrió en {_nombre_mes(mayor['periodo'])} "
            f"({mayor['delta']:+d} incidentes)."
        )
    if bajadas:
        mayor_baja = min(bajadas, key=lambda m: m["delta"])
        frases.append(
            f"También se registró una reducción en {_nombre_mes(mayor_baja['periodo'])} "
            f"({mayor_baja['delta']:+d} incidentes)."
        )
    return " ".join(frases)


def _resumen_incremento(resultado: dict) -> str:
    comp = resultado["comparacion"]
    if comp["delta"] is None:
        return "No se pudo confirmar la cobertura del mes; revise la importación antes de interpretar variaciones."
    delta = comp["delta"]
    prefijo = (f"Entre {_rango_meses_legible(comp['periodo_anterior'], comp['periodo_actual'])}, "
               f"los incidentes pasaron de {comp['tickets_anterior']} a {comp['tickets_actual']} "
               f"(variación {delta:+d}).")
    partes = [prefijo]
    evolucion = _resumen_evolucion_mensual(resultado)
    if evolucion:
        partes.append(evolucion)
    if resultado["proyectos"]:
        p = resultado["proyectos"][0]
        partes.append(f"El proyecto '{p['nombre']}' aportó una diferencia de {p['delta']:+d} tickets.")
    if resultado["tipos"]:
        t = resultado["tipos"][0]
        partes.append(f"El tipo '{t['nombre']}' tuvo una diferencia de {t['delta']:+d} tickets.")
    if resultado.get("explicaciones_por_proyecto"):
        principal = resultado["explicaciones_por_proyecto"][0]
        tipos = [f for f in principal["factores"] if f["dimension"] == "tipo_incidente"]
        if tipos:
            foco = tipos[0]
            suma_destacada = sum(int(f["delta"]) for f in tipos)
            resto = int(principal.get("delta", suma_destacada + int(principal.get("otros_tipos_delta", 0)))) - suma_destacada
            etiqueta = ("El tipo destacado aportó" if len(tipos) == 1
                        else f"Los {len(tipos)} tipos destacados aportaron")
            partes.append(
                f"Dentro de ese proyecto, el tipo '{foco['nombre']}' aportó "
                f"{foco['delta']:+d} tickets. {etiqueta} "
                f"en conjunto {suma_destacada:+d}; los demás tipos "
                f"no mostrados tuvieron un saldo neto de {resto:+d}."
            )
    partes.append("Las diferencias muestran factores de concentración, no prueban la causa raíz; "
                  "para confirmarla se requieren evidencias del campo Causa, logs y eventos correlacionados.")
    return " ".join(partes)


def _evolucion_ultimos_meses(db: Session, filtros: IncidentConsolidatedDashboardFilters,
                             mes_actual: date, fin: date) -> list[dict]:
    """Últimos seis meses calendarios, incluidos meses sin registros."""
    desde = mes_actual
    for _ in range(5):
        desde = _mes_anterior(desde)
    filas = repo.evolucion_mensual(db, filtros, desde, fin)
    datos = {f"{int(r['anio']):04d}-{int(r['mes']):02d}": int(r['tickets']) for r in filas}
    respuesta = []
    mes = desde
    anterior = None
    for _ in range(6):
        periodo = mes.strftime("%Y-%m")
        tickets = datos.get(periodo, 0)
        cambio = tickets - anterior if anterior is not None else None
        respuesta.append({"periodo": periodo, "periodo_nombre": _nombre_mes(periodo),
                           "tickets": tickets, "delta": cambio,
                          "variacion_porcentual": _porcentaje(cambio, anterior) if cambio is not None else None})
        anterior = tickets
        mes = _mes_siguiente(mes)
    return respuesta


def _hechos_locales(resultado: dict) -> dict[str, str]:
    c = resultado["comparacion"]
    hechos = {
        "T01": (f"Los incidentes pasaron de {c['tickets_anterior']} en {_nombre_mes(c['periodo_anterior'])} "
                f"a {c['tickets_actual']} en {_nombre_mes(c['periodo_actual'])} (delta {c['delta']:+d}).")
    }
    proyectos_detalle = {
        p["proyecto"]: p for p in resultado.get("explicaciones_por_proyecto", [])
        if isinstance(p, dict) and p.get("proyecto")
    }
    for campo, prefijo in (("proyectos", "proyecto"), ("tipos", "tipo"),
                           ("descripciones", "descripción")):
        for e in resultado[campo]:
            hecho = (f"El {prefijo} '{e['nombre']}' pasó de {e['anterior']} a "
                     f"{e['actual']} incidentes (delta {e['delta']:+d}).")
            if campo == "proyectos" and e["nombre"] in proyectos_detalle:
                detalle = proyectos_detalle[e["nombre"]]
                tipos = [f for f in detalle.get("factores", []) if f.get("dimension") == "tipo_incidente"]
                if tipos:
                    principal = tipos[0]
                    subtotal_tipos = sum(int(f["delta"]) for f in tipos)
                    residual = int(e["delta"]) - subtotal_tipos
                    etiqueta = ("El tipo destacado sumó" if len(tipos) == 1
                                else f"Los {len(tipos)} tipos destacados sumaron")
                    hecho += (f" Dentro de ese proyecto, el tipo '{principal['nombre']}' "
                              f"registró {principal['delta']:+d} incidentes. "
                              f"{etiqueta} {subtotal_tipos:+d}; "
                              f"los tipos no mostrados tuvieron saldo neto {residual:+d}.")
            hechos[e["evidencia_id"]] = hecho
    for campo in ("cruces_proyecto_tipo", "cruces_proyecto_descripcion"):
        for e in resultado[campo]:
            hechos[e["evidencia_id"]] = (
                f"En el proyecto '{e['proyecto']}', el grupo '{e['categoria']}' "
                f"pasó de {e['anterior']} a {e['actual']} incidentes (delta {e['delta']:+d}); "
                "cruce comprobado en los mismos tickets."
            )
    indice_documental = 0
    for p in resultado.get("explicaciones_por_proyecto", [])[:4]:
        doc = p.get("evidencia_documental") or {}
        if not (doc.get("causa_con_texto_actual", 0) or
                doc.get("causa_con_texto_anterior", 0) or
                doc.get("solucion_con_texto_actual", 0)):
            continue
        indice_documental += 1
        hechos[f"E{indice_documental:02d}"] = (
            f"En el proyecto '{p['proyecto']}' se examinaron "
            f"{doc['examinados_anterior']} registros anteriores y "
            f"{doc['examinados_actual']} actuales. "
            f"Hay {doc['causa_con_texto_actual']} campos Causa con texto en la muestra actual. "
            "La documentación no prueba por sí sola la causa raíz."
        )
    for e in resultado["evidencias_tecnicas"]:
        hechos[e["evidencia_id"]] = (
            f"Se analizaron {e['examinados_anterior']} de {e['universo_anterior']} tickets "
            f"del mes anterior y {e['examinados_actual']} de {e['universo_actual']} "
            "del mes actual. Son menciones, no causas confirmadas."
        )
    return hechos


def _fallback_diagnostico(resultado: dict) -> None:
    """Hallazgos/acciones utilizables aunque el proveedor IA esté indisponible."""
    comp = resultado["comparacion"]
    hechos = _hechos_locales(resultado)
    resultado["hallazgos"] = [{
        "evidencia_id": "T01", "hecho_verificado": hechos["T01"],
        "interpretacion": (
            "La variación mensual permite priorizar los proyectos y tipos que "
            "concentran los aumentos, sin sumar dimensiones que se superponen."
        ),
    }]
    resultado["hipotesis"] = []
    resultado["acciones"] = []

    for p in resultado.get("explicaciones_por_proyecto", [])[:3]:
        contribucion = next((item for item in resultado["proyectos"]
                             if item["nombre"] == p["proyecto"]), None)
        if not contribucion:
            continue
        codigo = contribucion["evidencia_id"]
        resultado["hallazgos"].append({
            "evidencia_id": codigo,
            "hecho_verificado": hechos[codigo],
            "interpretacion": p["diagnostico_tecnico"],
        })
        resultado["acciones"].append({
            "evidencia_id": codigo,
            "accion": p["accion_recomendada"],
            "entregable_verificable": p["como_verificar"],
            "requiere_aprobacion": True,
        })

    # La evidencia de menciones por sí sola nunca demuestra causa compartida.
    for evidencia in resultado.get("evidencias_tecnicas", []):
        patrones = evidencia.get("patrones") or []
        if not patrones:
            continue
        principal = max(patrones, key=lambda fila: int(fila.get("actual", 0)))
        resultado["hipotesis"].append({
            "evidencia_id": evidencia["evidencia_id"],
            "hipotesis": (
                f"Las referencias a '{principal['patron']}' en el mes analizado "
                "podrían corresponder a eventos operativos recurrentes de los tickets examinados."
            ),
            "como_verificar": (
                "Identificar el mismo conjunto de tickets en Detalle, Causa y Solución; "
                "contrastar sus horarios con logs, métricas y cronología de alertas."
            ),
            "requiere_validacion": True,
        })
        break
    if not resultado["acciones"]:
        resultado["acciones"] = [{
            "evidencia_id": "T01",
            "accion": "Priorizar las diferencias positivas por proyecto, tipo y descripción y reunir los eventos de mayor recurrencia.",
            "entregable_verificable": "Matriz de tickets de ambos meses y cronología técnica revisada con el especialista.",
            "requiere_aprobacion": True,
        }]


# La incertidumbre se conserva en requiere_validacion; esta frase de relleno
# no aporta un paso técnico concreto en pantalla.
_MULETILLA_CAUSA = re.compile(
    r"[;,]?\s*(?:aunque|si bien)\s+no se ha validado una causa t[eé]cnica concreta\.?",
    re.I,
)
_RECOMENDACION_GENERICA = re.compile(
    r"^(?:realizar|hacer|llevar a cabo|efectuar|revisar|analizar|desagregar|"
    r"investigar)\s+(?:un |una |los |las |el )?(?:an[aá]lisis|incidentes?|"
    r"tipos?|datos?|casos?|informaci[oó]n|tendencias?|categor[ií]as?)\b",
    re.I,
)


def _quitar_muletilla(texto: str) -> str:
    limpio = _MULETILLA_CAUSA.sub("", texto).strip(" ;,")
    return limpio or texto


def _plan_segun_evidencia(resultado: dict, codigo: str) -> dict | None:
    """Relaciona Pxx con su proyecto; no usa IDs inferidos por el modelo."""
    proyecto = next((p["nombre"] for p in resultado["proyectos"]
                     if p["evidencia_id"] == codigo), None)
    if proyecto is None:
        return None
    return next((p for p in resultado.get("explicaciones_por_proyecto", [])
                 if p["proyecto"] == proyecto), None)


def _perfiles_reales_proyecto(proyecto: dict) -> list[dict[str, str]]:
    """Perfiles deducidos de TODOS los factores positivos del proyecto.

    Una descripción es un indicio y no excluye otras categorías con crecimiento;
    validar solo la primera descripción provocaba falsos rechazos de OpenAI.
    """
    perfiles: list[dict[str, str]] = []
    vistos: set[tuple[str, str]] = set()
    for factor in sorted(
        proyecto.get("factores") or [],
        key=lambda f: -int(f.get("delta") or 0),
    ):
        if int(factor.get("delta") or 0) <= 0:
            continue
        perfil = _perfil_alerta(str(factor.get("nombre") or ""))
        if perfil["categoria"] == "sin_clasificar":
            continue
        clave = (perfil["categoria"], perfil["tecnologia"])
        if clave not in vistos:
            vistos.add(clave)
            perfiles.append(perfil)
    return perfiles


def _advertencias_foco_proyectos(resultado: dict) -> list[str]:
    """Auditoria conservadora sin conversion a fallback ni rechazo de IA valida.

    Solo alerta cuando el principal TIPO reconocible crece mucho mas que los
    secundarios y la accion propuesta no menciona su categoria tecnica.
    Las clasificaciones del titulo NO demuestran causa raiz.
    """
    ids = {p["nombre"]: p["evidencia_id"] for p in resultado.get("proyectos", [])}
    pendientes: list[str] = []
    for proyecto in resultado.get("explicaciones_por_proyecto", []):
        tipos = sorted(
            (f for f in proyecto.get("factores", [])
             if f.get("dimension") == "tipo_incidente" and int(f.get("delta") or 0) > 0),
            key=lambda f: -int(f["delta"]),
        )
        if not tipos:
            continue
        dominante = tipos[0]
        perfil = _perfil_alerta(dominante["nombre"])
        if perfil["categoria"] == "sin_clasificar":
            continue
        segundo = int(tipos[1]["delta"]) if len(tipos) > 1 else 0
        # Si varios factores tienen pesos semejantes, no imponer foco exclusivo.
        if segundo * 2 > int(dominante["delta"]):
            continue
        accion = str(proyecto.get("accion_recomendada") or "")
        if not _recomendacion_pertinente(perfil, {"accion_sugerida": accion}):
            ref = ids.get(proyecto.get("proyecto"))
            if ref:
                pendientes.append(ref)
    return pendientes


class ValidacionNarrativaIAError(ValueError):
    """Error de texto IA con metadatos seguros para soporte, nunca texto del ticket."""

    def __init__(self, codigo: str, seccion: str, referencia: str = "", campo: str = "", motivo: str = ""):
        super().__init__(codigo)
        self.seccion = seccion
        self.referencia = referencia if re.fullmatch(r"(?:T|P|K|D|X|Y|S|E)\d{2}", referencia or "") else "sin_ref"
        self.campo = campo
        self.motivo = motivo


def _numeros_verificados_t01(resultado: dict) -> set[str]:
    """Solo cifras de SQL disponibles para explicar T01, no números generados libremente.

    Conservar el número en una frase IA es admisible si está en los datos reales;
    tener cifras no es un error por sí mismo. No se habilita para otros textos.
    """
    comp = resultado.get("comparacion") or {}
    valores = set()
    for campo in ("tickets_anterior", "tickets_actual", "delta", "variacion_porcentual"):
        valor = comp.get(campo)
        if isinstance(valor, (int, float)) and not isinstance(valor, bool):
            valores.add(str(valor).replace(".", ","))
            valores.add(str(valor))
            if valor < 0:
                valores.add(str(abs(valor)))
    for campo in ("periodo_anterior", "periodo_actual"):
        periodo = str(comp.get(campo) or "")
        if re.fullmatch(r"\d{4}-\d{2}", periodo):
            valores.update(periodo.split("-"))
            valores.add(str(int(periodo[-2:])))
    meses = resultado.get("evolucion_mensual") or []
    for fila in meses:
        for campo in ("tickets", "delta", "variacion_porcentual"):
            valor = fila.get(campo)
            if isinstance(valor, (int, float)) and not isinstance(valor, bool):
                valores.add(str(valor))
                valores.add(str(valor).replace(".", ","))
                if valor < 0:
                    valores.add(str(abs(valor)))
    if len(meses) >= 2:
        valores.update((str(len(meses)), str(len(meses) - 1)))
        valores.add(str(sum(int(f.get("delta") or 0) > 0 for f in meses[1:])))
    return valores


def _validar_texto_con_contexto(
    valor: Any, seccion: str, referencia: str, campo: str,
    *, cifras_verificadas: set[str] | None = None,
) -> str:
    """Rechaza inventos, pero admite en T01 cifras que ya constan en SQL."""
    try:
        if cifras_verificadas is not None and isinstance(valor, str) and re.search(r"\d", valor):
            numeros = re.findall(r"(?<![\w])\d+(?:[.,]\d+)?(?![\w])", valor)
            if numeros and all(n in cifras_verificadas for n in numeros):
                texto = valor.strip()
                if not 15 <= len(texto) <= 500:
                    raise ValueError("NARRATIVA_IA_INVALIDA")
                return _quitar_muletilla(proveedor.validar_precision_tecnica(texto))
        return _quitar_muletilla(proveedor.validar_texto(valor))
    except ValueError as exc:
        motivo = "texto_no_valido"
        if not isinstance(valor, str):
            motivo = "tipo_no_texto"
        elif len(valor.strip()) < 15:
            motivo = "texto_demasiado_corto"
        elif len(valor.strip()) > 500:
            motivo = "texto_demasiado_largo"
        elif re.search(r"\d", valor):
            motivo = "contiene_cifras_no_verificadas"
        elif str(exc) == "NARRATIVA_IA_NO_SUSTENTADA":
            motivo = "afirmacion_no_sustentada"
        raise ValidacionNarrativaIAError(str(exc), seccion, referencia, campo, motivo) from exc


def _registrar_fallo_narrativa(error: ValueError, *, etapa: str, intento: int) -> None:
    """Log de metadatos, sin nombres, texto generado, prompt ni datos SQL privados."""
    logger.warning(
        "IA tendencias validacion: etapa=%s intento=%d seccion=%s referencia=%s campo=%s motivo=%s codigo=%s",
        etapa, intento, getattr(error, "seccion", "estructura"),
        getattr(error, "referencia", "sin_ref"), getattr(error, "campo", "ninguno"),
        getattr(error, "motivo", "incompleto_o_impertinente"), str(error),
    )


_CAMPOS_PROYECTO_IA = (
    "diagnostico_tecnico", "accion_recomendada", "como_verificar",
    "accion_preventiva", "indicador_seguimiento",
)


def _validar_campo_proyecto_ia(proyecto: dict, referencia: str, campo: str, valor: Any) -> str:
    """Cada campo conserva su origen OpenAI y se valida antes de acumularse."""
    texto = _validar_texto_con_contexto(valor, "proyectos", referencia, campo)
    if campo == "diagnostico_tecnico" and _CAUSALIDAD_CONFIRMADA_SIN_EVIDENCIA.search(
        _texto_para_pertinencia(texto)
    ):
        raise ValidacionNarrativaIAError(
            "PROYECTO_IA_IMPERTINENTE", "proyectos", referencia,
            campo, "causa_raiz_afirmada_sin_verificacion",
        )
    if campo == "accion_recomendada":
        if _RECOMENDACION_GENERICA.search(texto):
            raise ValidacionNarrativaIAError(
                "PROYECTO_IA_IMPERTINENTE", "proyectos", referencia, campo, "accion_generica",
            )
        perfiles = _perfiles_reales_proyecto(proyecto)
        if perfiles and not any(
            _recomendacion_pertinente(perfil, {"accion_sugerida": texto})
            for perfil in perfiles
        ):
            raise ValidacionNarrativaIAError(
                "PROYECTO_IA_IMPERTINENTE", "proyectos", referencia,
                campo, "perfil_no_coincide",
            )
    return texto


def _validar_campos_proyecto_ia(proyecto: dict, item: dict) -> dict[str, str]:
    """Exige cinco campos válidos de IA, sin completar ninguno mediante reglas."""
    referencia = str(item.get("evidencia_id") or "")
    return {
        campo: _validar_campo_proyecto_ia(proyecto, referencia, campo, item.get(campo))
        for campo in _CAMPOS_PROYECTO_IA
    }


def _recolectar_proyectos_ia_validos(
    resultado: dict, narracion: dict, acumulados: dict[str, dict],
    fragmentos: dict[str, dict[str, str]] | None = None,
) -> dict:
    """Conserva textos de OpenAI ya válidos aunque otro campo de Pxx sea rechazado.

    Un Pxx solo se considera terminado con sus CINCO textos válidos. La opción
    fragmentos mantiene compatibilidad con los consumidores de esta función.
    """
    referencias = {p["nombre"]: p["evidencia_id"] for p in resultado["proyectos"]}
    proyectos = {
        referencias[p["proyecto"]]: p
        for p in resultado["explicaciones_por_proyecto"]
        if p["proyecto"] in referencias
    }
    vistos_en_respuesta: set[str] = set()
    for item in narracion.get("proyectos") or []:
        if not isinstance(item, dict):
            continue
        codigo = item.get("evidencia_id")
        if not isinstance(codigo, str) or codigo not in proyectos:
            continue
        if codigo in vistos_en_respuesta or codigo in acumulados:
            continue
        vistos_en_respuesta.add(codigo)
        proyecto = proyectos[codigo]
        if fragmentos is None:
            try:
                _validar_campos_proyecto_ia(proyecto, item)
            except ValueError as exc:
                if str(exc) not in {"NARRATIVA_IA_INVALIDA", "PROYECTO_IA_IMPERTINENTE"}:
                    raise
                _registrar_fallo_narrativa(exc, etapa="recoleccion_proyecto", intento=0)
                continue
            acumulados[codigo] = item
            continue

        # Cada campo se valida por separado. Una acción genérica no descarta
        # diagnóstico, comprobación, prevención e indicador ya pertinentes.
        piezas = fragmentos.setdefault(codigo, {})
        for campo in _CAMPOS_PROYECTO_IA:
            if campo in piezas:
                continue
            try:
                piezas[campo] = _validar_campo_proyecto_ia(
                    proyecto, codigo, campo, item.get(campo),
                )
            except ValueError as exc:
                if str(exc) not in {"NARRATIVA_IA_INVALIDA", "PROYECTO_IA_IMPERTINENTE"}:
                    raise
                _registrar_fallo_narrativa(exc, etapa="recoleccion_campo_proyecto", intento=0)
        if len(piezas) == len(_CAMPOS_PROYECTO_IA):
            candidato = {"evidencia_id": codigo, **piezas}
            # Validación integral antes de publicar o marcar completo.
            _validar_campos_proyecto_ia(proyecto, candidato)
            acumulados[codigo] = candidato
    return {
        **narracion,
        "proyectos": [acumulados[codigo] for codigo in proyectos if codigo in acumulados],
    }


def _foco_por_tipo_pendiente(resultado: dict, respuestas: dict[str, dict]) -> list[str]:
    """Audita las acciones de IA ANTES de aplicarlas, sin usar nombres en OpenAI."""
    referencias = {p["nombre"]: p["evidencia_id"] for p in resultado.get("proyectos", [])}
    copias = []
    for proyecto in resultado.get("explicaciones_por_proyecto", []):
        codigo = referencias.get(proyecto.get("proyecto"))
        respuesta = respuestas.get(codigo)
        if not respuesta:
            continue
        tipos = [f for f in proyecto.get("factores", [])
                 if f.get("dimension") == "tipo_incidente" and int(f.get("delta") or 0) > 0]
        # Un crecimiento pequeño no impone artificialmente un foco exclusivo.
        if not tipos or max(int(f["delta"]) for f in tipos) < 5:
            continue
        copias.append({**proyecto, "accion_recomendada": respuesta["accion_recomendada"]})
    return _advertencias_foco_proyectos({
        "proyectos": resultado.get("proyectos", []),
        "explicaciones_por_proyecto": copias,
    })


def _refinar_foco_proyectos_ia(
    resultado: dict, contexto: dict, respuestas: dict[str, dict], traza: str,
) -> None:
    """Recupera SOLO acciones desenfocadas conservando las otras cuatro piezas IA.

    Una revisión opcional no genera 503: si OpenAI no corrige el foco tras
    intentos acotados, la respuesta previamente validada mantiene advertencia.
    Nunca se crea una acción local ni se acepta un texto sin validar.
    """
    pendientes = _foco_por_tipo_pendiente(resultado, respuestas)
    referencias = {p["nombre"]: p["evidencia_id"] for p in resultado.get("proyectos", [])}
    proyectos = {
        referencias[p["proyecto"]]: p
        for p in resultado.get("explicaciones_por_proyecto", [])
        if p.get("proyecto") in referencias
    }
    for codigo in pendientes:
        proyecto = proyectos.get(codigo)
        if proyecto is None or codigo not in respuestas:
            continue
        tipos = sorted(
            (f for f in proyecto.get("factores", [])
             if f.get("dimension") == "tipo_incidente" and int(f.get("delta") or 0) > 0),
            key=lambda f: -int(f["delta"]),
        )
        if not tipos:
            continue
        dominante = tipos[0]
        categoria = _perfil_alerta(str(dominante.get("nombre") or ""))["categoria"]
        if categoria == "sin_clasificar":
            continue

        consulta = _contexto_para_proyecto(contexto, codigo)
        # Se envían únicamente categorías cerradas y deltas, nunca el título ni
        # el nombre real del proyecto. El schema del proveedor requiere cinco
        # campos, pero aquí SOLO se considera la nueva acción.
        foco = {
            "disponibilidad": "estado de instancia/servicio, periodos de indisponibilidad, logs y eventos de caída",
            "capacidad": "espacio de disco/filesystem/tablespace, crecimiento, capacidad y umbrales",
            "sesiones_largas": "duración de sesiones, consultas, planes y eventos de espera",
            "bloqueos_bd": "sesiones bloqueadoras, transacciones, locks y esperas",
            "deadlock_jvm": "thread dumps, hilos BLOCKED/WAITING, locks y monitores JVM",
            "respaldo": "logs y resultados de backups/restauración",
            "conectividad": "timeouts, conexiones, listeners y registros de red",
            "rendimiento": "CPU, latencia, rendimiento, consultas y métricas de carga",
            "jobs": "registros, horarios, duración y dependencias de jobs",
        }.get(categoria, "registros y métricas del síntoma predominante")

        # No invocar indefinidamente al modelo ni desperdiciar los demás campos.
        # Tres oportunidades independientes para una sola acción desenfocada.
        for intento in range(1, 4):
            consulta["nota_revision"] = (
                "REVISIÓN DIRIGIDA DE CALIDAD. Mantén evidencia_id del único Pxx requerido. "
                "Debes corregir exclusivamente accion_recomendada: la propuesta anterior "
                "investigaba un factor secundario y omitía el TIPO dominante. "
                f"La categoría técnica predominante es {categoria}; su delta verificado "
                f"es {int(dominante['delta']):+d}. La nueva accion_recomendada debe "
                f"investigar explícitamente {foco}, con correlación temporal y "
                "evidencia verificable. No asegures una causa raíz ni propongas "
                "cambios productivos sin aprobación. Los cinco campos son requeridos "
                "por el esquema JSON, pero solo se revisará la acción. "
                "Incluye también hallazgo y acción global T01 para el esquema."
            )
            try:
                parcial, _modelo = proveedor.solicitar_json(consulta, "tendencias")
                item = next(
                    (x for x in (parcial.get("proyectos") or [])
                     if isinstance(x, dict) and x.get("evidencia_id") == codigo),
                    None,
                ) if isinstance(parcial, dict) else None
                if item is None:
                    logger.warning(
                        "IA tendencias foco_revision: traza=%s referencia=%s intento=%d estado=sin_respuesta",
                        traza, codigo, intento,
                    )
                    continue
                accion = _validar_campo_proyecto_ia(
                    proyecto, codigo, "accion_recomendada", item.get("accion_recomendada"),
                )
                candidato = {**respuestas[codigo], "accion_recomendada": accion}
                if codigo in _foco_por_tipo_pendiente(
                    resultado, {**respuestas, codigo: candidato},
                ):
                    logger.warning(
                        "IA tendencias foco_revision: traza=%s referencia=%s intento=%d estado=secundario",
                        traza, codigo, intento,
                    )
                    continue
                # Se conservan literalmente los demás cuatro campos validados
                # de OpenAI. Ningún texto se genera mediante reglas locales.
                respuestas[codigo] = candidato
                logger.info(
                    "IA tendencias foco_corregido: traza=%s referencia=%s intento=%d campo=accion_recomendada",
                    traza, codigo, intento,
                )
                break
            except Exception as exc:
                logger.warning(
                    "IA tendencias foco_revision: traza=%s referencia=%s intento=%d "
                    "estado=no_recuperado codigo=%s",
                    traza, codigo, intento, _fallo_ia(exc).codigo,
                )
        else:
            logger.warning(
                "IA tendencias foco_pendiente: traza=%s referencia=%s intentos=3",
                traza, codigo,
            )


def _recuperar_campos_proyecto_ia(
    resultado: dict, contexto: dict, referencia: str,
    acumulados: dict[str, dict], fragmentos: dict[str, dict[str, str]],
    traza: str,
) -> str | None:
    """Rescata piezas Pxx pendientes mediante OpenAI con esquema de un solo campo.

    Solo se llama tras agotar las respuestas completas. Ninguna palabra la crea
    Python: se exige evidencia_id exacta, campo solicitado y pertinencia del texto.
    El código de error persiste si ningún intento genera IA válida.
    """
    proyecto = _plan_segun_evidencia(resultado, referencia)
    if proyecto is None:
        return None
    partes = fragmentos.setdefault(referencia, {})
    ultimo_modelo: str | None = None
    for campo in _CAMPOS_PROYECTO_IA:
        if campo in partes:
            continue
        consulta = _contexto_para_proyecto(contexto, referencia)
        consulta["modo_generacion"] = "solo_campo_proyecto"
        consulta["campo_pendiente"] = campo
        consulta["nota_revision"] = (
            "GENERA EXCLUSIVAMENTE el campo_pendiente indicado para el único "
            "evidencia_id solicitado. Devuelve evidencia_id, campo y texto. "
            "No regreses una lista ni otros campos. Usa exclusivamente los "
            "factores, perfiles y evidencias anónimas presentes. "
            "No inventes causas, cifras ni tecnologías. "
            "Si es una acción, investiga el tipo predominante y propone evidencia "
            "temporal comprobable; las medidas productivas requieren autorización."
        )
        for intento in range(1, 3):
            try:
                respuesta, modelo = proveedor.solicitar_json(consulta, "proyecto_campo")
                ultimo_modelo = modelo
                if (
                    not isinstance(respuesta, dict)
                    or set(respuesta) != {"evidencia_id", "campo", "texto"}
                    or respuesta.get("evidencia_id") != referencia
                    or respuesta.get("campo") != campo
                ):
                    logger.warning(
                        "IA tendencias campo_no_recuperado: traza=%s referencia=%s "
                        "campo=%s intento=%d motivo=estructura_o_referencia",
                        traza, referencia, campo, intento,
                    )
                    continue
                texto = _validar_campo_proyecto_ia(
                    proyecto, referencia, campo, respuesta.get("texto"),
                )
            except ValueError as exc:
                if str(exc) not in {"NARRATIVA_IA_INVALIDA", "PROYECTO_IA_IMPERTINENTE"}:
                    raise
                _registrar_fallo_narrativa(exc, etapa="recuperacion_campo", intento=intento)
                continue
            # Errores del proveedor no se ocultan: autenticación, cuota, red o
            # políticas de contenido deben conservar su código de error real.
            partes[campo] = texto
            logger.info(
                "IA tendencias campo_recuperado: traza=%s referencia=%s campo=%s intento=%d",
                traza, referencia, campo, intento,
            )
            break
        if campo not in partes:
            logger.error(
                "IA tendencias campo_pendiente: traza=%s referencia=%s campo=%s intentos=2",
                traza, referencia, campo,
            )
            break  # No generar más campos si uno sigue sin respuesta válida.
    if len(partes) == len(_CAMPOS_PROYECTO_IA):
        candidato = {"evidencia_id": referencia, **partes}
        _validar_campos_proyecto_ia(proyecto, candidato)
        acumulados[referencia] = candidato
    return ultimo_modelo


def _proyectos_ia_validos(resultado: dict, narracion: dict) -> list[tuple[dict, dict]]:
    """Exige contexto técnico IA para cada proyecto positivo de la comparación.

    Se unen las respuestas por evidencia_id Pxx, no por nombres o títulos libres.
    """
    proyectos = resultado.get("explicaciones_por_proyecto", [])
    if not proyectos:
        return []
    datos = narracion.get("proyectos")
    if not isinstance(datos, list):
        raise ValueError("PROYECTOS_IA_INCOMPLETOS")
    por_codigo = {}
    for item in datos:
        if not isinstance(item, dict):
            raise ValueError("NARRATIVA_IA_INVALIDA")
        codigo = item.get("evidencia_id")
        if not isinstance(codigo, str) or codigo in por_codigo:
            raise ValueError("REFERENCIA_IA_INVALIDA")
        por_codigo[codigo] = item
    referencias = {p["nombre"]: p["evidencia_id"] for p in resultado["proyectos"]}
    esperados = {referencias[p["proyecto"]] for p in proyectos}
    if set(por_codigo) != esperados:
        raise ValueError("PROYECTOS_IA_INCOMPLETOS")
    cambios = []
    for proyecto in proyectos:
        codigo = referencias[proyecto["proyecto"]]
        item = por_codigo[codigo]
        cambios.append((proyecto, _validar_campos_proyecto_ia(proyecto, item)))
    return cambios


def _validar_partes_ia(resultado: dict, narracion: dict, *, exigir_minimos: bool = True) -> tuple[list[dict], list[dict], list[dict]]:
    """Valida narrativa global por separado de Pxx, para recuperar solo lo inválido."""
    if not isinstance(narracion, dict):
        raise ValidacionNarrativaIAError("NARRATIVA_IA_INVALIDA", "global", motivo="json_no_objeto")
    hechos = _hechos_locales(resultado)
    for seccion in ("hallazgos", "hipotesis", "acciones"):
        if not isinstance(narracion.get(seccion), list):
            raise ValidacionNarrativaIAError(
                "NARRATIVA_IA_INVALIDA", seccion, motivo="lista_ausente_o_invalida",
            )
    hallazgos, hipotesis, acciones = [], [], []
    for item in narracion["hallazgos"][:4]:
        if not isinstance(item, dict) or item.get("evidencia_id") not in hechos:
            raise ValidacionNarrativaIAError("REFERENCIA_IA_INVALIDA", "hallazgos", motivo="referencia_desconocida")
        ref = item["evidencia_id"]
        texto = _validar_texto_con_contexto(
            item.get("interpretacion"), "hallazgos", ref, "interpretacion",
            cifras_verificadas=_numeros_verificados_t01(resultado) if ref == "T01" else None,
        )
        plan = _plan_segun_evidencia(resultado, ref)
        si_generica = bool(re.search(
            r"(?:revisar|analizar|profundizar|entender)\s+(?:los |las |la |el )?"
            r"(?:tipos|categor[ií]as|datos|causas|concentraciones|tendencias)",
            texto, re.I,
        ))
        if plan and si_generica:
            raise ValidacionNarrativaIAError(
                "NARRATIVA_IA_INVALIDA", "hallazgos", ref, "interpretacion", "interpretacion_generica",
            )
        hallazgos.append({"evidencia_id": ref, "hecho_verificado": hechos[ref],
                          "interpretacion": texto})
    for item in narracion["hipotesis"][:3]:
        if not isinstance(item, dict) or not str(item.get("evidencia_id", "")).startswith(("S", "E")) \
                or item.get("evidencia_id") not in hechos:
            raise ValidacionNarrativaIAError("REFERENCIA_IA_INVALIDA", "hipotesis", motivo="referencia_desconocida")
        ref = item["evidencia_id"]
        hipotesis.append({
            "evidencia_id": ref,
            "hipotesis": _validar_texto_con_contexto(item.get("hipotesis"), "hipotesis", ref, "hipotesis"),
            "como_verificar": _validar_texto_con_contexto(item.get("como_verificar"), "hipotesis", ref, "como_verificar"),
            "requiere_validacion": True,
        })
    for item in narracion["acciones"][:4]:
        if not isinstance(item, dict) or item.get("evidencia_id") not in hechos:
            raise ValidacionNarrativaIAError("REFERENCIA_IA_INVALIDA", "acciones", motivo="referencia_desconocida")
        ref = item["evidencia_id"]
        accion = _validar_texto_con_contexto(item.get("accion"), "acciones", ref, "accion")
        entregable = _validar_texto_con_contexto(item.get("entregable_verificable"), "acciones", ref, "entregable_verificable")
        if _RECOMENDACION_GENERICA.search(accion):
            raise ValidacionNarrativaIAError(
                "NARRATIVA_IA_INVALIDA", "acciones", ref, "accion", "accion_generica",
            )
        plan = _plan_segun_evidencia(resultado, ref)
        if plan:
            perfiles = _perfiles_reales_proyecto(plan)
            pertinente = not perfiles or any(
                _recomendacion_pertinente(perfil, {
                    "accion_sugerida": accion, "como_verificar": entregable,
                }) for perfil in perfiles
            )
            if _RECOMENDACION_GENERICA.search(accion) or not pertinente:
                raise ValidacionNarrativaIAError(
                    "NARRATIVA_IA_INVALIDA", "acciones", ref, "accion",
                    "accion_generica" if _RECOMENDACION_GENERICA.search(accion) else "perfil_no_coincide",
                )
        acciones.append({"evidencia_id": ref, "accion": accion,
                         "entregable_verificable": entregable, "requiere_aprobacion": True})
    if exigir_minimos and (not hallazgos or not acciones):
        raise ValidacionNarrativaIAError(
            "NARRATIVA_IA_INVALIDA", "global", motivo="faltan_hallazgos_o_acciones",
        )
    if len({x["evidencia_id"] for x in hallazgos}) != len(hallazgos):
        raise ValidacionNarrativaIAError(
            "NARRATIVA_IA_INVALIDA", "hallazgos", motivo="referencias_duplicadas",
        )
    return hallazgos, hipotesis, acciones


def _fusionar_partes_ia(acumuladas: dict, nuevas: dict) -> dict:
    """Conserva una sola interpretación por referencia, priorizando la primera válida."""
    for seccion in ("hallazgos", "hipotesis", "acciones"):
        anteriores = acumuladas.setdefault(seccion, [])
        vistos = {x["evidencia_id"] for x in anteriores}
        for item in nuevas.get(seccion, []):
            if item["evidencia_id"] not in vistos and len(anteriores) < (3 if seccion == "hipotesis" else 4):
                anteriores.append(item)
                vistos.add(item["evidencia_id"])
    return acumuladas


def _rescatar_partes_ia(resultado: dict, respuesta: dict, *, etapa: str, intento: int) -> dict:
    """Acepta únicamente elementos IA validados; no descarta el lote por uno genérico.

    Un texto con números inventados se rechaza. Las violaciones de precisión
    semántica de alta confianza detienen la petición y nunca se mezclan con textos.
    """
    if not isinstance(respuesta, dict):
        raise ValidacionNarrativaIAError("NARRATIVA_IA_INVALIDA", "global", motivo="json_no_objeto")
    encontrados = {"hallazgos": [], "hipotesis": [], "acciones": []}
    for seccion in encontrados:
        elementos = respuesta.get(seccion)
        if not isinstance(elementos, list):
            _registrar_fallo_narrativa(
                ValidacionNarrativaIAError("NARRATIVA_IA_INVALIDA", seccion, motivo="lista_invalida"),
                etapa=etapa, intento=intento,
            )
            continue
        for elemento in elementos[:5]:
            propuesta = {"hallazgos": [], "hipotesis": [], "acciones": []}
            propuesta[seccion] = [elemento]
            try:
                _validar_partes_ia(resultado, propuesta, exigir_minimos=False)
            except ValueError as exc:
                _registrar_fallo_narrativa(exc, etapa=etapa, intento=intento)
                if str(exc) == "NARRATIVA_IA_NO_SUSTENTADA":
                    raise
                continue
            if elemento["evidencia_id"] not in {x["evidencia_id"] for x in encontrados[seccion]}:
                encontrados[seccion].append(elemento)
    return encontrados


def _completar_desde_proyectos_ia(resultado: dict, partes: dict, proyectos_ia: dict[str, dict]) -> dict:
    """Reutiliza SOLO textos ya generados y validados por OpenAI para Pxx.

    No genera narración por reglas: el hecho verificado proviene de SQL y los
    textos de cada Pxx fueron validados mediante _validar_campos_proyecto_ia.
    """
    adicionales = {"hallazgos": [], "hipotesis": [], "acciones": []}
    for ref in [p["evidencia_id"] for p in resultado.get("proyectos", [])]:
        if ref not in proyectos_ia:
            continue
        texto_ia = proyectos_ia[ref]
        adicionales["hallazgos"].append({
            "evidencia_id": ref, "interpretacion": texto_ia["diagnostico_tecnico"],
        })
        adicionales["acciones"].append({
            "evidencia_id": ref, "accion": texto_ia["accion_recomendada"],
            "entregable_verificable": texto_ia["como_verificar"],
        })
    validadas = _rescatar_partes_ia(resultado, adicionales, etapa="proyectos_ia", intento=0)
    _fusionar_partes_ia(partes, validadas)
    return partes


def _incorporar_ia_diagnostico(resultado: dict, narracion: dict) -> None:
    """Aplica todo atómicamente después de validar TODAS las secciones IA."""
    if not isinstance(narracion, dict):
        raise ValueError("NARRATIVA_IA_INVALIDA")
    proyectos_validados = _proyectos_ia_validos(resultado, narracion)
    hallazgos, hipotesis, acciones = _validar_partes_ia(resultado, narracion)
    for proyecto, campos in proyectos_validados:
        proyecto.update(campos)
        proyecto["interpretacion"] = (
            proyecto["interpretacion"] + " Interpretación técnica: " + campos["diagnostico_tecnico"]
        )
    resultado["hallazgos"], resultado["hipotesis"], resultado["acciones"] = hallazgos, hipotesis, acciones


def _contexto_para_proyecto(contexto: dict, referencia: str) -> dict:
    """Solo T01 y Pxx seleccionado más documentación E del mismo proyecto."""
    evidencias = [e for e in contexto["evidencias"] if e.get("evidencia_id") in {"T01", referencia}]
    evidencias.extend(
        e for e in contexto["evidencias"]
        if str(e.get("evidencia_id") or "").startswith("E") and e.get("proyecto_ref") == referencia
    )
    return {
        "tarea": "diagnostico_tendencias",
        "modo_generacion": "solo_proyecto",
        "variacion_global": contexto["variacion_global"],
        "ids_proyectos_requeridos": [referencia],
        "evidencias": evidencias,
        "nota_revision": (
            "Genera el análisis técnico SOLO del proyecto solicitado. Debe haber EXACTAMENTE "
            "un proyecto con su evidencia_id; rellena los cinco campos técnicos concretos "
            "según perfiles_pertinentes. No inventes causa, cifras ni tecnología. "
            "Incluye un hallazgo T01 y una acción T01 válidos para el esquema."
        ),
    }


def _contexto_para_narrativa_global(contexto: dict) -> dict:
    """Pide hallazgos/acciones al modelo sin exigir regenerar proyectos ya válidos."""
    evidencias = [
        e for e in contexto["evidencias"]
        if str(e.get("evidencia_id") or "").startswith(("T", "K", "D", "S"))
    ]
    return {
        "tarea": "diagnostico_tendencias",
        "modo_generacion": "solo_narrativa_global",
        "variacion_global": contexto["variacion_global"],
        "ids_proyectos_requeridos": [],
        "evidencias": evidencias,
        "nota_revision": (
            "Genera hallazgos y acciones técnicos solo con evidencia_id del catálogo T/K/D/S. "
            "La lista proyectos debe ser vacía porque ya se validaron por separado. "
            "Si no existen síntomas técnicos precisos, propone contraste temporal de "
            "alertas, apertura, registros y métricas; no afirmes una causa. "
            "Evita narrativas con cifras o frases genéricas como 'realizar un análisis'."
        ),
    }


def diagnosticar_tendencias(db: Session, solicitud: DiagnosticoTendenciasIAIn) -> dict:
    filtros = solicitud.filtros
    _validar_filtros(filtros)
    actual = _fecha_objetivo(db, solicitud)
    anterior = _mes_anterior(actual)
    fin = _mes_siguiente(actual)
    totales = repo.totales_comparacion(db, filtros, anterior, actual, fin)
    n_anterior, n_actual = int(totales["anterior"]), int(totales["actual"])
    delta_bruto = n_actual - n_anterior
    ultima_apertura = totales.get("fecha_ultima")
    # Un mes sin registros puede significar falta de importación, no una caída.
    # Sin catálogo de lotes ETL no podemos certificar un cero operativo real.
    mes_sin_cobertura = bool(
        n_anterior > 0 and n_actual == 0
        and (ultima_apertura is None or ultima_apertura < actual)
    )
    delta = None if mes_sin_cobertura else delta_bruto

    fuera_rango = bool(
        (filtros.desde and filtros.desde > anterior) or
        (filtros.hasta and filtros.hasta < fin - timedelta(days=1)) or
        filtros.periodo
    )
    consulta_efectiva = _filtros_mes(filtros, anterior, fin)
    comparacion = {
        "periodo_anterior": anterior.strftime("%Y-%m"),
        "periodo_actual": actual.strftime("%Y-%m"),
        "periodo_anterior_nombre": _nombre_mes(anterior),
        "periodo_actual_nombre": _nombre_mes(actual),
        "tickets_anterior": n_anterior,
        "tickets_actual": n_actual,
        "delta": delta,
        "variacion_porcentual": _porcentaje(delta_bruto, n_anterior)
        if not mes_sin_cobertura else None,
        "comparacion_valida": not mes_sin_cobertura,
        "fecha_ultima_apertura": ultima_apertura,
        "comparacion_fuera_rango_original": fuera_rango,
        "alcance_temporal": (
            "Se contrastan ambos meses calendario completos. Se sustituye únicamente "
            "desde/hasta/periodo para permitir la comparación con el mes anterior; "
            "se respetan todos los demás filtros."
        ),
    }
    resultado = {
        "origen": "sin_datos", "modelo": None, "advertencia": None,
        "filtros_efectivos": consulta_efectiva,
        "comparacion": comparacion,
        "proyectos": [], "otros_proyectos_delta": 0,
        "conciliacion_proyectos": None if mes_sin_cobertura else True,
        "tipos": [], "descripciones": [],
        "cruces_proyecto_tipo": [], "cruces_proyecto_descripcion": [],
        "evidencias_tecnicas": [], "hallazgos": [], "hipotesis": [], "acciones": [],
        "resumen_ejecutivo": "", "evolucion_mensual": [], "explicaciones_por_proyecto": [],
        "metodologia": (
            "Conteos por Ticket_ID único en SQL Server; delta = actual - anterior. "
            "Las contribuciones por proyecto son contables, no causales. "
            "La evidencia técnica consiste en menciones locales de un catálogo cerrado; "
            "no demuestra causa raíz, ejecución de solución ni impacto SLA."
        ),
    }
    if mes_sin_cobertura:
        resultado["resumen_ejecutivo"] = _resumen_incremento(resultado)
        resultado["advertencia"] = (
            f"No hay aperturas registradas en {_nombre_mes(actual)} y la última apertura "
            "del rango comparado es anterior a ese mes. La cobertura de importación "
            "no está verificada: no se calcula una caída del volumen ni se invoca IA. "
            "Verifique el ETL y compare un mes con datos completos."
        )
        return resultado
    if n_anterior == 0 and n_actual == 0:
        resultado["advertencia"] = "No hay incidentes en los meses comparados para los filtros aplicados."
        return resultado

    sentido = -1 if delta_bruto < 0 else 1
    filas_p = repo.comparar_dimensiones(db, filtros, anterior, actual, fin, ("proyecto",))
    filas_t = repo.comparar_dimensiones(db, filtros, anterior, actual, fin, ("tipo_incidente",))
    filas_d = repo.comparar_dimensiones(
        db, filtros, anterior, actual, fin, ("descripcion",),
        # El SQL ordena por delta descendente; al descender el volumen se
        # necesitan todos los grupos para encontrar las mayores reducciones.
        limite=solicitud.limite_descripciones if sentido > 0 else None,
    )
    filas_pt = repo.comparar_dimensiones(db, filtros, anterior, actual, fin,
                                       ("proyecto", "tipo_incidente"), limite=50)
    filas_pd = repo.comparar_dimensiones(db, filtros, anterior, actual, fin,
                                       ("proyecto", "descripcion"), limite=50)
    # Top 4 estricto. Si Angular aun envia limite_proyectos=8, se acepta
    # la solicitud sin error 422 pero se generan solo cuatro proyectos.
    limite_proyectos_efectivo = min(solicitud.limite_proyectos, 4)
    proyectos, residual = _contribuciones([
        {**f, "nombre": f["proyecto"]} for f in filas_p
    ], "P", limite_proyectos_efectivo, sentido=sentido)
    tipos, _ = _contribuciones([
        {**f, "nombre": f["tipo_incidente"]} for f in filas_t
    ], "K", 8, sentido=sentido)
    descripciones, _ = _contribuciones([
        {**f, "nombre": f["descripcion"]} for f in filas_d
    ], "D", solicitud.limite_descripciones, sentido=sentido)
    nombres_proyectos_top = {p["nombre"] for p in proyectos}
    resultado.update({
        "origen": "sin_datos", "proyectos": proyectos, "otros_proyectos_delta": residual,
        "tipos": tipos, "descripciones": descripciones,
        "cruces_proyecto_tipo": _cruces(
            [f for f in filas_pt if f.get("proyecto") in nombres_proyectos_top],
            "tipo_incidente", "X"
        ),
        "cruces_proyecto_descripcion": _cruces(
            [f for f in filas_pd if f.get("proyecto") in nombres_proyectos_top],
            "descripcion", "Y"
        ),
    })
    resultado["conciliacion_proyectos"] = sum(int(f["delta"]) for f in filas_p) == delta
    # No usar TOP global para explicar proyectos individuales: SQL calcula TOP por proyecto.
    proyectos_positivos = [p["nombre"] for p in proyectos if p["delta"] > 0]
    if db is None:  # Pruebas unitarias: se conserva el doble simulado existente.
        desglose_tipo, desglose_descripcion = (
            [{"proyecto": f["proyecto"], "categoria": f[campo],
              "anterior": f["anterior"], "actual": f["actual"], "delta": f["delta"]}
             for f in filas if f.get("proyecto") in proyectos_positivos]
            for filas, campo in ((filas_pt, "tipo_incidente"), (filas_pd, "descripcion"))
        )
        doc_por_proyecto = {}
    else:
        desglose_tipo = repo.cruces_principales_por_proyecto(
            db, filtros, anterior, actual, fin, proyectos_positivos, "tipo_incidente"
        )
        desglose_descripcion = repo.cruces_principales_por_proyecto(
            db, filtros, anterior, actual, fin, proyectos_positivos, "descripcion"
        )
        filas_documentales = repo.muestras_documentales_proyectos(
            db, filtros, anterior, actual, fin, proyectos_positivos,
        )
        por_proyecto = defaultdict(list)
        for fila in filas_documentales:
            por_proyecto[str(fila["proyecto"])].append(fila)
        doc_por_proyecto = {p: _evidencia_documental(por_proyecto.get(p, []))
                            for p in proyectos_positivos}
    resultado["explicaciones_por_proyecto"] = _explicaciones_proyecto(
        resultado, desglose_tipo, desglose_descripcion, doc_por_proyecto,
    )
    _auditar_conciliacion_sql(resultado)
    # Primero calcular la serie para que el resumen explique varias comparaciones,
    # no solamente el último par de meses. Nunca extrapolar fechas sin importación.
    if db is not None:
        resultado["evolucion_mensual"] = _evolucion_ultimos_meses(db, filtros, actual, fin)
    resultado["resumen_ejecutivo"] = _resumen_incremento(resultado)
    if not resultado["conciliacion_proyectos"]:
        raise RuntimeError("CONCILIACION_MENSUAL_INCORRECTA")

    resultado["evidencias_tecnicas"].append(_evidencia_mensual(
        db, filtros, anterior, actual, fin, n_anterior, n_actual,
        ambito="filtros_aplicados", codigo="S01",
    ))
    # Evidencia cruzada específica en el proyecto con mayor incremento positivo.
    principal = next((p for p in proyectos if p["delta"] > 0), None)
    if principal and not filtros.proyecto:
        total_p = next((f for f in filas_p if f["proyecto"] == principal["nombre"]), None)
        if total_p:
            resultado["evidencias_tecnicas"].append(_evidencia_mensual(
                db, filtros, anterior, actual, fin,
                int(total_p["anterior"]), int(total_p["actual"]),
                ambito="proyecto_con_mayor_incremento", codigo="S02",
                proyecto=principal["nombre"], max_muestra=500,
            ))
    # La antigua generación de narrativa por reglas queda desactivada.
    # Únicamente OpenAI puede completar hallazgos, hipótesis y acciones.
    if n_anterior == 0:
        resultado["advertencia"] = (
            "El mes anterior tiene cero tickets: la variación porcentual no está definida."
        )
    elif totales.get("fecha_ultima") and totales["fecha_ultima"] < fin - timedelta(days=1):
        resultado["advertencia"] = (
            "La última apertura registrada es anterior al cierre del mes objetivo; "
            "verifique que la importación cubra todo el periodo antes de interpretar el delta."
        )
    if resultado["evidencias_tecnicas"] and any(
        not e["cobertura_completa_actual"] or not e["cobertura_completa_anterior"]
        for e in resultado["evidencias_tecnicas"]
    ):
        texto = "Las menciones se basan en muestras recientes no aleatorias; no extrapolar frecuencias."
        resultado["advertencia"] = f"{resultado['advertencia']} {texto}" if resultado["advertencia"] else texto

    catalogo = _catalogo_diagnostico(resultado)
    contexto = {
        "tarea": "diagnostico_tendencias",
        "nota": "Las dimensiones P/K/D/X/Y son anónimas; S son menciones de catálogo cerrado.",
        "variacion_global": {"delta": delta, "anterior": n_anterior, "actual": n_actual},
        "ids_proyectos_requeridos": [p["evidencia_id"] for p in proyectos if p["delta"] > 0],
        "evidencias": catalogo,
    }
    # Correlación de logs entre invocaciones HTTP concurrentes, sin datos sensibles.
    traza = uuid.uuid4().hex[:10]
    # La llamada inicial alimenta dos cachés independientes de respuestas OpenAI.
    # Si P04 falta, NO se obliga a recrear los 3 proyectos correctos ni los hallazgos.
    try:
        acumulados: dict[str, dict] = {}
        fragmentos: dict[str, dict[str, str]] = {}
        partes_globales: dict | None = None
        partes_rescatadas = {"hallazgos": [], "hipotesis": [], "acciones": []}
        ultimo_error_global: ValueError | None = None
        modelo = None
        logger.info(
            "IA tendencias inicio: traza=%s proyectos=%d evidencias=%d",
            traza, len(contexto["ids_proyectos_requeridos"]), len(catalogo),
        )
        narrativa, modelo = proveedor.solicitar_json(contexto, "tendencias")
        if not isinstance(narrativa, dict):
            raise ValueError("NARRATIVA_IA_INVALIDA")
        _recolectar_proyectos_ia_validos(resultado, narrativa, acumulados, fragmentos)
        try:
            _validar_partes_ia(resultado, narrativa)
            partes_globales = {k: narrativa.get(k, []) for k in ("hallazgos", "hipotesis", "acciones")}
        except ValueError as exc:
            _registrar_fallo_narrativa(exc, etapa="respuesta_inicial", intento=1)
            if str(exc) == "NARRATIVA_IA_NO_SUSTENTADA":
                raise
            ultimo_error_global = exc
            _fusionar_partes_ia(partes_rescatadas, _rescatar_partes_ia(
                resultado, narrativa, etapa="respuesta_inicial_items", intento=1,
            ))
            try:
                _validar_partes_ia(resultado, partes_rescatadas)
                partes_globales = partes_rescatadas
            except ValueError:
                pass

        pendientes = [p for p in contexto["ids_proyectos_requeridos"] if p not in acumulados]
        logger.info(
            "IA tendencias inicial: traza=%s proyectos_validos=%d pendientes=%s global_valida=%s",
            traza, len(acumulados), ",".join(pendientes) or "ninguno", bool(partes_globales),
        )
        for referencia in pendientes:
            contexto_proyecto = _contexto_para_proyecto(contexto, referencia)
            for intento in range(1, 4):
                logger.warning("IA tendencias recuperacion_proyecto: referencia=%s intento=%d traza=%s", referencia, intento, traza)
                # Conservar los campos válidos y solicitar los que faltan.
                faltantes = [c for c in _CAMPOS_PROYECTO_IA
                            if c not in fragmentos.get(referencia, {})]
                contexto_proyecto["nota_revision"] = (
                    "Genera exactamente Pxx solicitado con todos los campos. "
                    "Los campos pendientes a corregir son: " + ", ".join(faltantes) +
                    ". La acción debe investigar una tecnología presente en "
                    "perfiles_pertinentes, priorizando foco_tipo_dominante cuando "
                    "sea predominante. Sin explicaciones genéricas ni causas asumidas."
                )
                parcial, modelo = proveedor.solicitar_json(contexto_proyecto, "tendencias")
                if not isinstance(parcial, dict):
                    raise ValueError("NARRATIVA_IA_INVALIDA")
                _recolectar_proyectos_ia_validos(resultado, parcial, acumulados, fragmentos)
                if referencia in acumulados:
                    logger.warning("IA tendencias proyecto_recuperado: referencia=%s intento=%d traza=%s", referencia, intento, traza)
                    break
            if referencia not in acumulados:
                # El esquema de cinco textos puede fallar repetidamente por una
                # sola acción. No forzar otra narrativa completa: recuperar
                # exclusivamente el campo restante mediante OpenAI.
                modelo_campo = _recuperar_campos_proyecto_ia(
                    resultado, contexto, referencia, acumulados, fragmentos, traza,
                )
                if modelo_campo:
                    modelo = modelo_campo
            if referencia not in acumulados:
                logger.error("IA tendencias proyecto_no_recuperado: referencia=%s traza=%s", referencia, traza)
                raise ValueError("PROYECTOS_IA_INCOMPLETOS")

        if partes_globales is None:
            contexto_global = _contexto_para_narrativa_global(contexto)
            # Máximo dos reintentos de narrativa; no repetir lo que ya validó OpenAI.
            for intento in range(1, 3):
                logger.warning("IA tendencias recuperacion_global: intento=%d traza=%s", intento, traza)
                parcial, modelo = proveedor.solicitar_json(contexto_global, "tendencias")
                try:
                    _validar_partes_ia(resultado, parcial)
                    partes_globales = {
                        k: parcial.get(k, []) for k in ("hallazgos", "hipotesis", "acciones")
                    }
                    logger.warning("IA tendencias global_recuperada: intento=%d traza=%s", intento, traza)
                    break
                except ValueError as exc:
                    _registrar_fallo_narrativa(exc, etapa="recuperacion_global", intento=intento)
                    if str(exc) == "NARRATIVA_IA_NO_SUSTENTADA":
                        raise
                    ultimo_error_global = exc
                    _fusionar_partes_ia(partes_rescatadas, _rescatar_partes_ia(
                        resultado, parcial, etapa="recuperacion_global_items", intento=intento,
                    ))
                    try:
                        _validar_partes_ia(resultado, partes_rescatadas)
                        partes_globales = partes_rescatadas
                        logger.warning(
                            "IA tendencias global_recuperada_parcial: intento=%d traza=%s",
                            intento, traza,
                        )
                        break
                    except ValueError:
                        pass

            if partes_globales is None and acumulados:
                # Última recuperación: narrativas que OpenAI YA generó para Pxx,
                # nunca textos locales ni respuestas por reglas.
                _completar_desde_proyectos_ia(resultado, partes_rescatadas, acumulados)
                try:
                    _validar_partes_ia(resultado, partes_rescatadas)
                    partes_globales = partes_rescatadas
                    logger.warning(
                        "IA tendencias global_recuperada_desde_proyectos_ia: traza=%s "
                        "hallazgos=%d acciones=%d",
                        traza, len(partes_globales["hallazgos"]), len(partes_globales["acciones"]),
                    )
                except ValueError as exc:
                    _registrar_fallo_narrativa(exc, etapa="proyectos_ia", intento=0)
                    ultimo_error_global = exc

            if partes_globales is None:
                raise ultimo_error_global or ValueError("NARRATIVA_IA_INVALIDA")

        # Revisión selectiva de foco, posterior a las respuestas OBLIGATORIAS.
        # Si falla, la narrativa validada sigue disponible con advertencia.
        _refinar_foco_proyectos_ia(resultado, contexto, acumulados, traza)
        combinada = {**partes_globales, "proyectos": [
            acumulados[p] for p in contexto["ids_proyectos_requeridos"]
        ]}
        _incorporar_ia_diagnostico(resultado, combinada)
        # La discrepancia entre accion IA y tipo predominante es una alerta de
        # calidad, no un HTTP 503: otro factor positivo puede explicar el enfoque
        # y las reglas de texto nunca deben fingir que confirman causalidad.
        observaciones_foco = _advertencias_foco_proyectos(resultado)
        if observaciones_foco:
            logger.warning(
                "IA tendencias calidad: traza=%s proyectos_foco_revisar=%s",
                traza, ",".join(observaciones_foco),
            )
            nota_calidad = (
                "Algunas acciones por proyecto se centran en factores secundarios. "
                "Revise su pertinencia frente al tipo con mayor contribucion."
            )
            resultado["advertencia"] = (
                f"{resultado['advertencia']} {nota_calidad}"
                if resultado["advertencia"] else nota_calidad
            )
        resultado["origen"], resultado["modelo"] = "ia", modelo
        logger.info(
            "IA tendencias completada: traza=%s proyectos=%d hallazgos=%d hipotesis=%d acciones=%d origen=ia",
            traza, len(acumulados), len(resultado["hallazgos"]), len(resultado["hipotesis"]),
            len(resultado["acciones"]),
        )
    except Exception as exc:
        logger.warning(
            "Tendencias IA requerida: fallo; traza=%s codigo=%s clase=%s seccion=%s referencia=%s campo=%s",
            traza, _fallo_ia(exc).codigo, type(exc).__name__,
            getattr(exc, "seccion", "proveedor_o_estructura"),
            getattr(exc, "referencia", "sin_ref"), getattr(exc, "campo", "ninguno"),
        )
        raise _fallo_ia(exc) from exc
    return resultado


def _accion_por_sintoma(
    patrones: list[dict], examinados: int = 0
) -> tuple[str, str, str]:
    """Elige el patrón más frecuente, nunca uno minoritario arbitrario."""
    principal = max(patrones, key=lambda p: int(p.get("tickets", 0)), default=None)
    cantidad = int(principal.get("tickets", 0)) if principal else 0
    # Una mención aislada no justifica una hipótesis técnica para toda la alerta.
    suficiente = cantidad >= 3 and (
        examinados <= 0 or cantidad / examinados >= 0.05
    )
    etiquetas = {str(principal["patron"])} if principal and suficiente else set()
    if any("Oracle" in x for x in etiquetas):
        return (
            "Se mencionan errores Oracle; no se ha comprobado que compartan origen.",
            "Agrupar códigos de error y revisar alert log, traza y momento del evento con el especialista DBA.",
            "Matriz de códigos, trazas y correlación temporal con diagnóstico validado.",
        )
    if any("Bloqueos" in x or "deadlocks" in x for x in etiquetas):
        return (
            "Los tickets mencionan bloqueos que podrían corresponder a eventos distintos.",
            "Contrastar sesiones bloqueadoras, cadenas de bloqueo, consultas y horarios de mayor recurrencia.",
            "Informe de bloqueos verificados y propuesta de prevención revisada por DBA.",
        )
    if any("Lentitud" in x for x in etiquetas):
        return (
            "Hay menciones de lentitud o espera sin mediciones confirmadas de degradación.",
            "Comparar métricas de latencia, tiempos de consulta, planes y saturación durante los eventos.",
            "Línea de tiempo de rendimiento y candidatos de mejora validados.",
        )
    if any("Espacio" in x for x in etiquetas):
        return (
            "Las menciones de espacio requieren verificar uso real y umbrales.",
            "Contrastar capacidad, crecimiento de ficheros y alertas históricas con los tickets.",
            "Reporte de capacidad y umbrales revisado antes de solicitar cambios.",
        )
    if any("Job" in x or "programada" in x for x in etiquetas):
        return (
            "Se mencionan tareas programadas; no está demostrado que hayan fallado.",
            "Revisar historial de ejecución, ventanas, dependencias y mensajes de error de los jobs asociados.",
            "Matriz de ejecuciones y fallos comprobados con acciones de seguimiento.",
        )
    if any("Conexión" in x for x in etiquetas):
        return (
            "Las referencias de conectividad aún no permiten atribuir un componente responsable.",
            "Revisar registros de conexión, accesos, red y servicios del periodo para identificar coincidencias.",
            "Cronología de desconexiones confirmadas y responsables de cada verificación.",
        )
    return (
        "La descripción se repite, pero no se ha confirmado una causa técnica compartida.",
        "Seleccionar casos representativos y contrastar detalle, causa, solución, tiempo y servicios afectados.",
        "Matriz de recurrencias verificadas con propuesta de controles preventivos.",
    )


def _validar_recomendaciones(narrativa: dict, codigos: set[str]) -> dict[str, dict]:
    if not isinstance(narrativa, dict) or not isinstance(narrativa.get("recomendaciones"), list):
        raise ValueError("NARRATIVA_IA_INVALIDA")
    validadas = {}
    for item in narrativa["recomendaciones"]:
        if not isinstance(item, dict):
            raise ValueError("NARRATIVA_IA_INVALIDA")
        codigo = item.get("evidencia_id")
        if codigo not in codigos or codigo in validadas:
            raise ValueError("REFERENCIA_IA_INVALIDA")
        validadas[codigo] = {
            "hipotesis": _quitar_muletilla(proveedor.validar_texto(item.get("hipotesis"))),
            "accion_sugerida": _quitar_muletilla(proveedor.validar_texto(item.get("accion"))),
            "como_verificar": _quitar_muletilla(proveedor.validar_texto(item.get("como_verificar"))),
            "accion_preventiva": _quitar_muletilla(proveedor.validar_texto(item.get("accion_preventiva"))),
            "indicador_seguimiento": _quitar_muletilla(proveedor.validar_texto(item.get("indicador_seguimiento"))),
        }
    if set(validadas) != codigos:
        raise ValueError("RECOMENDACIONES_IA_INCOMPLETAS")
    return validadas


def mitigar_alertas(db: Session, solicitud: MitigacionAlertasIAIn) -> dict:
    _validar_filtros(solicitud.filtros)
    filtros = solicitud.filtros
    buscar_efectiva = (solicitud.buscar or "").strip() or None
    if solicitud.descripcion_objetivo is not None:
        descripcion = solicitud.descripcion_objetivo.strip()
        if not descripcion:
            raise ValueError("La descripción objetivo no puede estar vacía.")
        filtros = filtros.model_copy(update={"descripcion": descripcion})
        # Una selección explícita del explorador prevalece sobre su buscador temporal.
        buscar_efectiva = None
    total = repo.total_incidentes(db, filtros)
    resultado = {
        "origen": "sin_datos", "modelo": None, "advertencia": None,
        "filtros_efectivos": filtros, "total_incidentes": total,
        "busqueda_aplicada": buscar_efectiva,
        "alertas": [],
        "metodologia": (
            "Frecuencia por descripción exacta normalizada igual que el explorador actual; "
            "cruces reales de proyecto, categoría y prioridad de los mismos tickets. "
            "Los síntomas se extraen localmente de una muestra reciente de cada descripción; "
            "la semejanza de descripciones o menciones no demuestra causa común ni "
            "efectividad de las soluciones registradas. Todas las acciones requieren revisión humana."
        ),
    }
    if total == 0:
        resultado["advertencia"] = "No existen incidentes para los filtros aplicados."
        return resultado

    tops = repo.alertas_mas_frecuentes(
        db, filtros, limite=solicitud.limite,
        buscar=buscar_efectiva,
    )
    nombres = [str(x["descripcion"]) for x in tops]
    desgloses = {}
    for dimension in ("proyecto", "tipo_incidente", "prioridad"):
        temporal = defaultdict(list)
        for fila in repo.desgloses_alertas(db, filtros, nombres, dimension):
            temporal[str(fila["descripcion"])].append({
                "nombre": str(fila["categoria"]), "tickets": int(fila["tickets"]),
            })
        desgloses[dimension] = temporal

    contexto = {"tarea": "mitigacion_alertas", "total_incidentes": total, "evidencias": []}
    for index, top in enumerate(tops, 1):
        descripcion, cantidad = str(top["descripcion"]), int(top["tickets"])
        muestra_filtros = filtros.model_copy(update={"descripcion": descripcion, "periodo": filtros.periodo})
        filas = repo_actual.obtener_tickets_para_patrones_ia(db, muestra_filtros, limite=180)
        local = _procesar_menciones(filas, cantidad)
        doc = _evidencia_documental([
            {"mes": "actual", "detalle": fila.get("detalle"),
             "causa": fila.get("causa"), "solucion": fila.get("solucion")}
            for fila in filas
        ])
        sintomas = local["sintomas"][:6]
        soluciones = local["soluciones"][:5]
        perfil = _perfil_alerta(descripcion)
        hipotesis, verificacion, entregable, prevencion, indicador = _plan_por_perfil(
            perfil, sintomas, local["examinados"]
        )
        contexto_documental = _contexto_documental_concreto(doc, perfil["categoria"])
        codigo = f"A{index:02d}"
        resultado["alertas"].append({
            "evidencia_id": codigo,
            "descripcion": descripcion,
            "total_tickets": cantidad,
            "porcentaje_total": round(cantidad * 100 / total, 2),
            "principales_proyectos": desgloses["proyecto"].get(descripcion, [])[:4],
            "principales_tipos": desgloses["tipo_incidente"].get(descripcion, [])[:4],
            "prioridades": desgloses["prioridad"].get(descripcion, []),
            "examinados_patrones": local["examinados"],
            "cobertura_completa_patrones": local["cobertura_completa"],
            "sintomas_mencionados": sintomas,
            "soluciones_mencionadas": soluciones,
            "hipotesis": f"{hipotesis} {contexto_documental}".strip(),
            "accion_sugerida": verificacion,
            "como_verificar": entregable,
            "origen_recomendacion": "reglas",
            "perfil_tecnico": perfil,
            "evidencia_documental": doc,
            "accion_preventiva": prevencion,
            "indicador_seguimiento": indicador,
            "requiere_validacion": True,
        })
        # Sin descripcion/proyecto/tipo originales; solo orden, conteos y etiquetas cerradas.
        contexto["evidencias"].append({
            "evidencia_id": codigo,
            "perfil_tecnico": perfil,
            "causas_documentadas_catalogo": doc["categorias_causa"],
            "detalles_documentados_catalogo": doc["categorias_detalle"],
            "soluciones_documentadas_catalogo": doc["categorias_solucion"],
            "coincidencias_documentadas": doc["coincidencias_causa_solucion"],
            "causa_con_texto": doc["causa_con_texto_actual"],
            "detalle_con_texto": doc["detalle_con_texto_actual"],
            "solucion_con_texto": doc["solucion_con_texto_actual"],
            "tickets": cantidad,
            "porcentaje_total": round(cantidad * 100 / total, 2),
            "proyectos_anonimos": [f["tickets"] for f in desgloses["proyecto"].get(descripcion, [])[:4]],
            "prioridades_anonimas": [f["tickets"] for f in desgloses["prioridad"].get(descripcion, [])[:4]],
            "examinados": local["examinados"],
            "universo": cantidad,
            "cobertura_completa": local["cobertura_completa"],
            "sintomas": [{"patron": s["patron"], "tickets": s["tickets"]} for s in sintomas],
            "soluciones_mencionadas": [{"patron": s["patron"], "tickets": s["tickets"]} for s in soluciones],
        })
    if not tops:
        resultado["advertencia"] = "No se encontraron descripciones para mitigar."
        return resultado
    if any(not a["cobertura_completa_patrones"] for a in resultado["alertas"]):
        resultado["advertencia"] = "Algunas menciones se basan en muestras recientes no aleatorias, sin inferencia sobre el total."

    codigos = {x["evidencia_id"] for x in resultado["alertas"]}
    por_codigo_alertas = {x["evidencia_id"]: x for x in resultado["alertas"]}
    por_codigo_contexto = {e["evidencia_id"]: e for e in contexto["evidencias"]}
    aceptadas: dict[str, dict] = {}
    motivos_pendientes: dict[str, str] = {}
    modelo = None
    traza = uuid.uuid4().hex[:10]
    try:
        # Máximo tres rondas de OpenAI. Tras la primera solo se envían las
        # evidencias pendientes; las respuestas válidas permanecen intactas.
        for intento in range(1, 4):
            pendientes = [codigo for codigo in por_codigo_alertas if codigo not in aceptadas]
            if not pendientes:
                break
            contexto_intento = {
                **contexto,
                "evidencias": [por_codigo_contexto[codigo] for codigo in pendientes],
            }
            if intento > 1:
                contexto_intento["nota_revision"] = (
                    "Corrige SOLO las alertas recibidas, una por evidencia_id. "
                    "Cada hipótesis, acción, verificación, prevención e indicador "
                    "debe corresponder al perfil_tecnico y al síntoma. "
                    "En deadlock_jvm/bloqueo_jvm investiga hilos, thread dumps, "
                    "monitores, locks y sincronización. NO presentes Garbage "
                    "Collection, memoria ni parámetros de JVM como explicación "
                    "del deadlock; NO derives la investigación a sesiones SQL, "
                    "base de datos ni transacciones sin evidencia independiente. "
                    "La prevención y el indicador deben medir bloqueos de hilos, "
                    "locks, deadlocks o contención. Sin cambios automáticos. "
                    "No generes referencias o tecnologías ajenas al lote. "
                    "Las hipótesis sobre jobs o backups requieren menciones locales "
                    "relevantes y son solo pistas. Las medidas de optimización, "
                    "cambio de calendarios o configuración requieren confirmación "
                    "documental y aprobación del especialista. Motivos pendientes: " +
                    ", ".join(f"{ref}:{motivos_pendientes.get(ref, 'texto_incompleto')}"
                              for ref in pendientes)
                )
            logger.info(
                "IA mitigacion solicitud: traza=%s intento=%d pendientes=%s validas=%d",
                traza, intento, ",".join(pendientes), len(aceptadas),
            )
            narrativa, modelo = proveedor.solicitar_json(contexto_intento, "mitigacion")
            items = narrativa.get("recomendaciones") if isinstance(narrativa, dict) else None
            if not isinstance(items, list):
                logger.warning(
                    "IA mitigacion validacion: traza=%s intento=%d referencia=sin_ref campo=estructura motivo=lista_invalida",
                    traza, intento,
                )
                continue
            vistos: set[str] = set()
            for item in items:
                if not isinstance(item, dict):
                    continue
                codigo = item.get("evidencia_id")
                # Nunca registrar identificadores desconocidos que vengan del modelo.
                if not isinstance(codigo, str) or codigo not in pendientes or codigo in vistos:
                    continue
                vistos.add(codigo)
                try:
                    recomendacion = _validar_recomendaciones({"recomendaciones": [item]}, {codigo})[codigo]
                    motivo = _motivo_pertinencia_mitigacion(
                        por_codigo_alertas[codigo]["perfil_tecnico"], recomendacion,
                        por_codigo_contexto[codigo],
                    )
                    if motivo:
                        campo, razon = motivo
                        motivos_pendientes[codigo] = razon
                        logger.warning(
                            "IA mitigacion validacion: traza=%s intento=%d referencia=%s campo=%s motivo=%s",
                            traza, intento, codigo, campo, razon,
                        )
                        continue
                    aceptadas[codigo] = recomendacion
                    motivos_pendientes.pop(codigo, None)
                except ValueError as exc:
                    motivos_pendientes[codigo] = proveedor.codigo_error(exc)
                    logger.warning(
                        "IA mitigacion validacion: traza=%s intento=%d referencia=%s campo=texto motivo=%s",
                        traza, intento, codigo, proveedor.codigo_error(exc),
                    )
                    if str(exc) == "NARRATIVA_IA_NO_SUSTENTADA":
                        raise
            pendientes = [codigo for codigo in por_codigo_alertas if codigo not in aceptadas]
            logger.info(
                "IA mitigacion evaluacion: traza=%s intento=%d validas=%d pendientes=%s",
                traza, intento, len(aceptadas), ",".join(pendientes) or "ninguno",
            )

        if set(aceptadas) != codigos:
            logger.error(
                "IA mitigacion recomendaciones_incompletas: traza=%s faltantes=%s",
                traza, ",".join(codigo for codigo in por_codigo_alertas if codigo not in aceptadas),
            )
            raise ValueError("RECOMENDACIONES_IA_INCOMPLETAS")

        # No publicar respuestas parciales ni fallback: aplicar las cinco piezas
        # únicamente cuando TODO el Top ha sido validado como pertinente.
        for alerta in resultado["alertas"]:
            recomendacion = aceptadas[alerta["evidencia_id"]]
            alerta.update(recomendacion)
            contexto_documental = _contexto_documental_concreto(
                alerta["evidencia_documental"], alerta["perfil_tecnico"]["categoria"]
            )
            if contexto_documental:
                alerta["hipotesis"] += f" {contexto_documental}"
            alerta["origen_recomendacion"] = "ia"
        resultado["origen"], resultado["modelo"] = "ia", modelo
        logger.info(
            "IA mitigacion completada: traza=%s alertas=%d origen=ia",
            traza, len(aceptadas),
        )
    except Exception as exc:
        logger.warning(
            "Mitigacion IA requerida: fallo; traza=%s codigo=%s clase=%s",
            traza, _fallo_ia(exc).codigo, type(exc).__name__,
        )
        raise _fallo_ia(exc) from exc
    return resultado






