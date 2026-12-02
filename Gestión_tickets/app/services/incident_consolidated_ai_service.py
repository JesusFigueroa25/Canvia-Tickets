"""Fase 1: tendencias y mitigación con hechos SQL + menciones técnicas locales.

Reglas clave:
- Todas las cifras proceden de SQL Server (sin SQL generado por IA).
- No se envían proyectos, descripciones, servidores, Ticket_ID ni texto libre al LLM.
- Las menciones en muestras no son causas demostradas ni estimaciones globales.
- Fallback de reglas cuando falla OpenAI; ninguna escritura a SQL Server.
"""
from __future__ import annotations

import logging
import re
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
            if campo == "proyectos" and item["nombre"] in explicaciones:
                p = explicaciones[item["nombre"]]
                evidencia["otros_tipos_delta"] = p.get("otros_tipos_delta", 0)
                evidencia["factores_por_proyecto"] = [{
                    "dimension": f["dimension"], "anterior": f["anterior"],
                    "actual": f["actual"], "delta": f["delta"],
                    **({"perfil_tecnico": _perfil_alerta(f["nombre"])}
                       if f["dimension"] == "descripcion" else {}),
                } for f in p.get("factores", [])[:6]]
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
            "categorias_causa": documento.get("categorias_causa", [])[:4],
            "categorias_solucion": documento.get("categorias_solucion", [])[:4],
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
    # Otros perfiles conservan su plan local cuando la inferencia no es fiable.
    return bool(texto.strip())


# Catálogo local cerrado: nunca se exponen ni envían textos libres de Causa/Solucion.
_PATRONES_DOCUMENTALES = (
    ("bloqueos_concurrencia", r"\b(?:deadlock|bloqueos?|bloquead[oa]s?|lock contention|en(?:-| )?espera)\b"),
    ("capacidad_espacio", r"\b(?:tablespace|espacio|disco|storage|capacity|disk full|filesystem)\b"),
    ("consultas_rendimiento", r"\b(?:lentitud|slow|latencia|performance|plan de ejecuci[oó]n|sql_id|query lenta|alto consumo)\b"),
    ("jobs_programados", r"\b(?:jobs?|scheduler|tareas? programadas?|batch)\b"),
    ("conectividad", r"\b(?:conexi[oó]n|connection|listener|timeout|red|network)\b"),
    ("respaldo", r"\b(?:backup|respaldo|rman|restauraci[oó]n|restore)\b"),
    ("disponibilidad", r"\b(?:indisponib|ca[ií]da|sin servicio|unavailable|instance down)"),
    ("sincronizacion_jvm", r"\b(?:jvm|threads?|hilos?|monitores?|synchronized)\b"),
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
    """Cuenta menciones por Ticket_ID en campos Causa y Solucion, sin extraer PII.

    Una categoría por campo puede coexistir con otra; los conteos no son excluyentes.
    """
    conteos: dict[str, dict[str, dict[str, int]]] = {
        "causa": defaultdict(lambda: defaultdict(int)),
        "solucion": defaultdict(lambda: defaultdict(int)),
    }
    totales = {"anterior": 0, "actual": 0}
    con_texto = {k: {"anterior": 0, "actual": 0} for k in ("causa", "solucion")}
    for fila in filas:
        periodo = fila.get("mes")
        if periodo not in totales:
            continue
        totales[periodo] += 1
        for campo in ("causa", "solucion"):
            texto = _documentacion_util(fila.get(campo))
            if not texto:
                continue
            con_texto[campo][periodo] += 1
            for categoria, patron in _PATRONES_DOCUMENTALES:
                if re.search(patron, texto, re.I):
                    conteos[campo][categoria][periodo] += 1
    respuesta = {
        "examinados_anterior": totales["anterior"],
        "examinados_actual": totales["actual"],
        "causa_con_texto_anterior": con_texto["causa"]["anterior"],
        "causa_con_texto_actual": con_texto["causa"]["actual"],
        "solucion_con_texto_anterior": con_texto["solucion"]["anterior"],
        "solucion_con_texto_actual": con_texto["solucion"]["actual"],
        "alcance": "Clasificación local de textos documentados en muestra reciente no aleatoria; no confirma causa raíz ni eficacia de soluciones.",
    }
    for campo, salida in (("causa", "categorias_causa"), ("solucion", "categorias_solucion")):
        respuesta[salida] = sorted(({
            "patron": cat,
            "anterior": valores.get("anterior", 0),
            "actual": valores.get("actual", 0),
            "altas_anterior": 0,
            "altas_actual": 0,
        } for cat, valores in conteos[campo].items()),
            key=lambda x: (-x["actual"], x["patron"]))[:6]
    return respuesta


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

    etiquetas = {
        "bloqueos_concurrencia": "bloqueos o concurrencia",
        "capacidad_espacio": "capacidad o espacio",
        "consultas_rendimiento": "consultas y rendimiento",
        "jobs_programados": "tareas programadas",
        "conectividad": "conectividad",
        "respaldo": "respaldos",
        "disponibilidad": "disponibilidad",
        "sincronizacion_jvm": "sincronización JVM",
    }
    causas = documental.get("categorias_causa") or []
    if causas:
        primera = causas[0]
        nombre = etiquetas.get(primera["patron"], primera["patron"])
        hipotesis += (
            f" Adicionalmente, {primera['actual']} registros examinados del mes actual "
            f"contienen menciones de {nombre} en el campo Causa; "
            "deben contrastarse con registros operativos antes de atribuirles el aumento."
        )
        accion += " Revisar la documentación Causa/Solucion de los tickets relacionados."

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
        if descripciones:
            a = descripciones[0]
            interpretacion += (f" La descripción '{a['nombre']}' registró {a['delta']:+d} "
                               "tickets; requiere contraste con evidencias técnicas.")
        catalogo_causa = doc.get("categorias_causa") or []
        if catalogo_causa:
            principal_causa = catalogo_causa[0]
            interpretacion += (
                f" En la muestra reciente de campos Causa se clasificaron "
                f"{principal_causa['actual']} menciones como '{principal_causa['patron']}'. "
                "Es documentación de tickets, no verificación de causa raíz."
            )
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
            partes.append(f"Dentro de ese proyecto, el tipo '{foco['nombre']}' aportó {foco['delta']:+d} tickets; "
                          f"el resto de tipos presenta una variación neta de {principal['otros_tipos_delta']:+d}.")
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
    for campo, prefijo in (("proyectos", "proyecto"), ("tipos", "tipo"),
                           ("descripciones", "descripción")):
        for e in resultado[campo]:
            hechos[e["evidencia_id"]] = (
                f"El {prefijo} '{e['nombre']}' pasó de {e['anterior']} a {e['actual']} "
                f"incidentes (delta {e['delta']:+d})."
            )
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
    comp = resultado["comparacion"]
    texto = ("El aumento debe desglosarse por proyectos y tipos antes de atribuir "
             "una causa; las variaciones no demuestran fallas técnicas.") if comp["delta"] > 0 else (
             "La variación observada requiere contrastar el período y la clasificación "
             "de los tickets, sin inferir cambios de calidad del servicio.")
    resultado["hallazgos"] = [{
        "evidencia_id": "T01", "hecho_verificado": _hechos_locales(resultado)["T01"],
        "interpretacion": texto,
    }]
    if resultado["proyectos"]:
        p = resultado["proyectos"][0]
        resultado["hallazgos"].append({
            "evidencia_id": p["evidencia_id"],
            "hecho_verificado": _hechos_locales(resultado)[p["evidencia_id"]],
            "interpretacion": "Esta agrupación permite localizar dónde se concentra la diferencia registrada.",
        })
    resultado["hipotesis"] = []
    if any(e["patrones"] for e in resultado["evidencias_tecnicas"]):
        e = next(e for e in resultado["evidencias_tecnicas"] if e["patrones"])
        resultado["hipotesis"].append({
            "evidencia_id": e["evidencia_id"],
            "hipotesis": "Las menciones técnicas repetidas podrían señalar un conjunto de eventos a revisar, pero no acreditan una causa común.",
            "como_verificar": "Contrastar los tickets examinados con logs y cronología de alertas; documentar coincidencias y descartar negaciones.",
            "requiere_validacion": True,
        })
    resultado["acciones"] = [{
        "evidencia_id": "T01",
        "accion": "Comparar los tickets de ambos meses por proyecto, tipo y descripción; priorizar las diferencias positivas y revisar los casos relacionados.",
        "entregable_verificable": "Matriz de variaciones y evidencias de eventos repetidos revisada por un especialista.",
        "requiere_aprobacion": True,
    }]


def _incorporar_ia_diagnostico(resultado: dict, narracion: dict) -> None:
    if not isinstance(narracion, dict):
        raise ValueError("NARRATIVA_IA_INVALIDA")
    hechos = _hechos_locales(resultado)
    hallazgos, hipotesis, acciones = [], [], []
    for item in narracion.get("hallazgos", [])[:4]:
        if not isinstance(item, dict) or item.get("evidencia_id") not in hechos:
            raise ValueError("REFERENCIA_IA_INVALIDA")
        hallazgos.append({
            "evidencia_id": item["evidencia_id"],
            "hecho_verificado": hechos[item["evidencia_id"]],
            "interpretacion": proveedor.validar_texto(item.get("interpretacion")),
        })
    for item in narracion.get("hipotesis", [])[:3]:
        if not isinstance(item, dict) or not str(item.get("evidencia_id", "")).startswith(("S", "E")) \
                or item.get("evidencia_id") not in hechos:
            raise ValueError("REFERENCIA_IA_INVALIDA")
        hipotesis.append({
            "evidencia_id": item["evidencia_id"],
            "hipotesis": proveedor.validar_texto(item.get("hipotesis")),
            "como_verificar": proveedor.validar_texto(item.get("como_verificar")),
            "requiere_validacion": True,
        })
    for item in narracion.get("acciones", [])[:4]:
        if not isinstance(item, dict) or item.get("evidencia_id") not in hechos:
            raise ValueError("REFERENCIA_IA_INVALIDA")
        acciones.append({
            "evidencia_id": item["evidencia_id"],
            "accion": proveedor.validar_texto(item.get("accion")),
            "entregable_verificable": proveedor.validar_texto(item.get("entregable_verificable")),
            "requiere_aprobacion": True,
        })
    if not hallazgos or not acciones or len({x["evidencia_id"] for x in hallazgos}) != len(hallazgos):
        raise ValueError("NARRATIVA_IA_INVALIDA")
    resultado["hallazgos"], resultado["hipotesis"], resultado["acciones"] = hallazgos, hipotesis, acciones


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
        "origen": "reglas", "proyectos": proyectos, "otros_proyectos_delta": residual,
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
    _fallback_diagnostico(resultado)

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
        "evidencias": catalogo,
    }
    try:
        narrativa, modelo = proveedor.solicitar_json(contexto, "tendencias")
        try:
            _incorporar_ia_diagnostico(resultado, narrativa)
        except ValueError as error_narrativa:
            # Una respuesta estructuralmente inválida no debe provocar que se
            # desechen los datos SQL ni se atribuyan hallazgos a la IA.
            # Un único segundo intento puede recuperar el JSON sin relajar las
            # validaciones; nunca reintentar respuestas de contenido no sustentado.
            if str(error_narrativa) not in {"NARRATIVA_IA_INVALIDA", "REFERENCIA_IA_INVALIDA"}:
                raise
            contexto_reintento = {
                **contexto,
                "nota_revision": (
                    "La respuesta anterior no cumplió el contrato. Devuelve al menos "
                    "un hallazgo y una acción, con evidencia_id existente; ninguna cifra, "
                    "fecha, nombre propio o código en textos. Mantén hallazgos "
                    "y acciones específicos y verificables."
                ),
            }
            narrativa, modelo = proveedor.solicitar_json(contexto_reintento, "tendencias")
            _incorporar_ia_diagnostico(resultado, narrativa)
        resultado["origen"], resultado["modelo"] = "ia", modelo
    except Exception as exc:
        logger.warning("Tendencias IA: respaldo determinista; diagnostico=%s; clase=%s",
                       proveedor.codigo_error(exc), type(exc).__name__)
        metadatos = proveedor.detalle_error_seguro(exc)
        detalle = f"Sin interpretación IA ({proveedor.codigo_error(exc)}); se muestran hechos SQL y reglas."
        if metadatos:
            detalle += f" Detalle de validación: {metadatos}."
        resultado["advertencia"] = f"{resultado['advertencia']} {detalle}" if resultado["advertencia"] else detalle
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
            "hipotesis": proveedor.validar_texto(item.get("hipotesis")),
            "accion_sugerida": proveedor.validar_texto(item.get("accion")),
            "como_verificar": proveedor.validar_texto(item.get("como_verificar")),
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
            {"mes": "actual", "causa": fila.get("causa"), "solucion": fila.get("solucion")}
            for fila in filas
        ])
        sintomas = local["sintomas"][:6]
        soluciones = local["soluciones"][:5]
        perfil = _perfil_alerta(descripcion)
        hipotesis, verificacion, entregable, prevencion, indicador = _plan_por_perfil(
            perfil, sintomas, local["examinados"]
        )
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
            "hipotesis": hipotesis,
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
            "soluciones_documentadas_catalogo": doc["categorias_solucion"],
            "causa_con_texto": doc["causa_con_texto_actual"],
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
    resultado["origen"] = "reglas"
    if any(not a["cobertura_completa_patrones"] for a in resultado["alertas"]):
        resultado["advertencia"] = "Algunas menciones se basan en muestras recientes no aleatorias, sin inferencia sobre el total."

    try:
        narrativa, modelo = proveedor.solicitar_json(contexto, "mitigacion")
        recomendaciones = _validar_recomendaciones(narrativa, {x["evidencia_id"] for x in resultado["alertas"]})
        coincidencias = 0
        for alerta in resultado["alertas"]:
            recomendacion = recomendaciones[alerta["evidencia_id"]]
            if _recomendacion_pertinente(alerta["perfil_tecnico"], recomendacion):
                alerta.update(recomendacion)
                alerta["origen_recomendacion"] = "ia"
                coincidencias += 1
        if coincidencias:
            resultado["origen"], resultado["modelo"] = "ia", modelo
        if coincidencias < len(resultado["alertas"]):
            advertencia = ("Algunas sugerencias no fueron pertinentes para el síntoma de la alerta; "
                           "se conservaron recomendaciones técnicas locales para esos casos.")
            resultado["advertencia"] = f"{resultado['advertencia']} {advertencia}" if resultado["advertencia"] else advertencia
    except Exception as exc:
        logger.warning("Mitigacion IA: respaldo determinista; diagnostico=%s; clase=%s",
                       proveedor.codigo_error(exc), type(exc).__name__)
        metadatos = proveedor.detalle_error_seguro(exc)
        detalle = f"Sin interpretación IA ({proveedor.codigo_error(exc)}); se muestran reglas verificables."
        if metadatos:
            detalle += f" Detalle de validación: {metadatos}."
        resultado["advertencia"] = f"{resultado['advertencia']} {detalle}" if resultado["advertencia"] else detalle
    return resultado


