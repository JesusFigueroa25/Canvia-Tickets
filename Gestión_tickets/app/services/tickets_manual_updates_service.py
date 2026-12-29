import logging
from datetime import datetime, date
from uuid import uuid4
from sqlalchemy.orm import Session
from app.database.sqlserver import verificar_conexion_sqlserver
from app.etl.tickets_manual_updates_etl import (procesar_tickets_manual_updates,)
from app.repositories import (import_run_repository, tickets_manual_updates_repository as repository,)
from time import monotonic

from app.schemas.tickets_manual_updates_schema import TicketsParallelFilters
from app.repositories.tickets_parallel_report_times_sql import leer_acciones_paralelas
from app.services.tickets_parallel_temporal import construir_snapshot_temporal
from app.services.tickets_parallel_catalog import cargar_catalogo_vigentes
from app.services import tickets_parallel_api_adapter as adapter
from app.services import tickets_parallel_report as reporte
from app.services import tickets_parallel_drilldown as drilldown
from app.core.cache import dashboard_cache
from app.services.tickets_parallel_cache_v2 import (
    NAMESPACE as PARALLEL_V2_NAMESPACE, get_parallel_snapshot_v2, lectura_previa_paralelos,
)
from app.core.cache_dependencies import invalidate_sources_safely_after_commit
from app.core.cache_coherence import commit_with_cache_coherence

logger = logging.getLogger(__name__)

logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s"
        )
    )
    logger.addHandler(handler)
logger.propagate = False

def importar(
    db: Session,
    archivo,
    nombre_archivo: str | None = None
):

    fecha_inicio = datetime.now()
    lote_id = uuid4()

    # ========================================================
    # 1. VALIDAR SQL SERVER
    # ========================================================

    try:
        verificar_conexion_sqlserver(db)

    except Exception as error:
        db.rollback()

        raise ConnectionError(
            "No hay conexión con SQL Server."
        ) from error

    # ========================================================
    # 2. PROCESAR IMPORTACIÓN
    # ========================================================

    try:

        archivo.seek(0)

        (
            df,
            filas_excel,
            filas_ticket_repetido
        ) = procesar_tickets_manual_updates(
            archivo
        )

        filas_procesadas = len(df)
        tickets_distintos = int(df["Ticket_ID"].nunique())

        # Evitar importaciones simultáneas.
        repository.bloquear_importacion(db)

        # ----------------------------------------------------
        # AUDITORÍA
        # ----------------------------------------------------

        import_run = import_run_repository.crear(
            db=db,
            tipo="tickets_manual_updates",
            nombre_archivo=nombre_archivo,
            fecha_inicio=fecha_inicio,
            sqlite_status="NO_APLICA",
            sqlserver_status="PROCESSING"
        )

        # ----------------------------------------------------
        # STAGING
        # ----------------------------------------------------

        filas_staging = repository.cargar_staging(
            db=db,
            df=df,
            lote_id=lote_id
        )

        db.flush()

        registros_staging = repository.obtener_staging_lote(
            db=db,
            lote_id=lote_id
        )

        if len(registros_staging) != filas_procesadas:
            raise RuntimeError(
                "Las filas de staging no coinciden "
                "con las filas procesadas."
            )

        # ----------------------------------------------------
        # SINCRONIZAR POR EVENTO, NO POR TICKET_ID
        # ----------------------------------------------------
        clasificacion = repository.sincronizar_registros(db, registros_staging)
        nuevos = clasificacion['nuevos']
        modificados = clasificacion['modificados']
        sin_cambios = clasificacion['sin_cambios']
        duplicados = sin_cambios
        if nuevos + modificados + sin_cambios != filas_staging or filas_staging != filas_excel:
            raise RuntimeError('No coincide la conciliación de registros de trabajo.')

        # ----------------------------------------------------
        # LIMPIAR STAGING DEL LOTE
        # ----------------------------------------------------

        repository.limpiar_staging_lote(
            db=db,
            lote_id=lote_id
        )

        # ----------------------------------------------------
        # COMPLETAR AUDITORÍA
        # ----------------------------------------------------

        import_run_repository.completar(
            db=db,
            import_run=import_run,
            fecha_fin=datetime.now(),
            filas_excel=filas_excel,
            filas_aceptadas=filas_staging,
            filas_rechazadas=0,
            nuevos=nuevos,
            modificados=modificados,
            sin_cambios=sin_cambios,
            sqlite_status="NO_APLICA",
            sqlserver_status="SUCCESS"
        )

        auditoria_id = int(import_run.Eir_ID)
        hay_cambios = bool(nuevos or modificados)
        commit_with_cache_coherence(db, "tickets_manual_updates", changed=hay_cambios)
        invalidate_sources_safely_after_commit("tickets_manual_updates", changed=hay_cambios)

        logger.info(
            "Tickets manuales importados: "
            "Excel=%s Nuevos=%s Duplicados=%s",
            filas_excel,
            nuevos,
            duplicados
        )

        return {
            "tipo": "tickets_manual_updates",
            "tabla_staging": "stg_tickets_manual_updates",
            "tabla_destino": "tickets_manual_updates",
            "lote_id": str(lote_id),
            "auditoria_id": auditoria_id,
            "filas_excel": filas_excel,
            "filas_procesadas": filas_procesadas,
            "filas_staging": filas_staging,
            "filas_rechazadas": 0,
            "duplicados": duplicados,
            "nuevos": nuevos,
            "modificados": modificados,
            "sin_cambios": sin_cambios,
            "tickets_distintos": tickets_distintos,
            "filas_ticket_repetido": filas_ticket_repetido,
            "mensaje": (
                "Archivo de tickets modificados "
                "manualmente procesado correctamente."
            )
        }

    # ========================================================
    # 3. ROLLBACK Y AUDITORÍA DE ERROR
    # ========================================================

    except Exception as error:

        db.rollback()

        logger.exception(
            "Error al importar tickets manuales. Lote=%s",
            lote_id
        )

        try:

            import_run_error = import_run_repository.crear(
                db=db,
                tipo="tickets_manual_updates",
                nombre_archivo=nombre_archivo,
                fecha_inicio=fecha_inicio,
                sqlite_status="NO_APLICA",
                sqlserver_status="ERROR"
            )

            import_run_repository.marcar_error(
                db=db,
                import_run=import_run_error,
                fecha_fin=datetime.now(),
                error=error,
                sqlite_status="NO_APLICA",
                sqlserver_status="ERROR"
            )

            db.commit()

        except Exception:
            db.rollback()
            logger.exception(
                "No se pudo registrar la auditoría "
                "de importación fallida."
            )

        raise


# PASO 3: SERVICIO ANALITICO
# Invalidación explícita V2; las importaciones usan las dependencias centrales.
def invalidar_cache_paralelos() -> None:
    dashboard_cache.invalidate({PARALLEL_V2_NAMESPACE})


def _rango(db: Session, filtros: TicketsParallelFilters):
    desde, hasta = filtros.desde, filtros.hasta
    if desde is None or hasta is None:
        with lectura_previa_paralelos(db) as lectura:
            minimo, maximo = repository.obtener_rango_paralelos(lectura, filtros.grupo_resolutor)
        if minimo is None or maximo is None:
            return desde or hasta, hasta or desde
        # Si solo se suministra un extremo fuera de la cobertura, devolver
        # un periodo válido sin datos en vez de invertir el rango.
        if desde is None:
            desde = min(minimo, hasta) if hasta is not None else minimo
        if hasta is None:
            hasta = max(maximo, desde)
    if desde > hasta or hasta == date.max:
        raise ValueError("Rango de fechas inválido.")
    return desde, hasta

def _snapshot(db: Session, filtros: TicketsParallelFilters, rango=None, catalogo=None):
    desde, hasta = rango if rango is not None else _rango(db, filtros)
    if desde is None or hasta is None:
        return None
    catalogo = catalogo if catalogo is not None else cargar_catalogo_vigentes()

    def construir():
        inicio = monotonic()
        snapshot = construir_snapshot_temporal(
            leer_acciones_paralelas(db, desde, hasta, filtros.grupo_resolutor),
            desde, hasta, catalogo,
        )
        logger.info("[PARALLEL V2] BUILD snapshot=%.4fs | atenciones=%s | cruces=%s",
                    monotonic() - inicio, len(snapshot.atenciones), len(snapshot.cruces))
        return snapshot

    return get_parallel_snapshot_v2(db, desde, hasta, filtros.grupo_resolutor,
                                    catalogo, construir)


def _vista(db, filtros, catalogo=None):
    if filtros.ticket_type == "Task Ticket" and not filtros.incluir_tareas:
        raise ValueError("El tipo Tarea es incompatible con incluir_tareas=false.")
    snapshot = _snapshot(db, filtros, catalogo=catalogo)
    return adapter.vista_filtrada(snapshot, filtros) if snapshot is not None else None


def obtener_opciones_filtros(db: Session, filtros: TicketsParallelFilters):
    with lectura_previa_paralelos(db) as lectura:
        fecha_min, fecha_max = repository.obtener_rango_paralelos(lectura, filtros.grupo_resolutor)
        grupos = repository.obtener_grupos_paralelos(lectura)
    rango = (fecha_min, fecha_max) if filtros.desde is None and filtros.hasta is None else None
    snapshot = _snapshot(db, filtros, rango=rango)
    return {"fecha_min": fecha_min, "fecha_max": fecha_max,
            "grupos_resolutores": grupos, **adapter.opciones(snapshot)}


def obtener_kpis(db: Session, filtros: TicketsParallelFilters):
    return adapter.kpis(_vista(db, filtros))


def obtener_resumen_ejecutivo_mensual(db: Session, filtros: TicketsParallelFilters):
    return adapter.mensual(_vista(db, filtros))


def _paginar_grupos(filas, campo, pagina=None, tamano=None):
    """Mantiene todos los meses de cada entidad; sin parámetros conserva el array."""
    if pagina is None and tamano is None:
        return filas
    pagina = 1 if pagina is None else pagina
    tamano = 10 if tamano is None else tamano
    if pagina < 1 or not 1 <= tamano <= 100:
        raise ValueError("Paginación inválida.")
    grupos = list(dict.fromkeys(fila[campo] for fila in filas))
    inicio = (pagina - 1) * tamano
    seleccion = set(grupos[inicio:inicio + tamano])
    return {"items": [fila for fila in filas if fila[campo] in seleccion],
            "total": len(grupos), "pagina": pagina, "tamano": tamano}


def obtener_paralelos_resolutores(db: Session, filtros: TicketsParallelFilters,
                                 pagina: int | None = None, tamano: int | None = None):
    return _paginar_grupos(adapter.agrupados(_vista(db, filtros)), "resolutor", pagina, tamano)


def obtener_paralelos_proyectos(db: Session, filtros: TicketsParallelFilters,
                               pagina: int | None = None, tamano: int | None = None):
    return _paginar_grupos(adapter.agrupados(_vista(db, filtros), por_proyecto=True),
                           "proyecto", pagina, tamano)


def _cargar_evidencias(db, filtros, referencias, catalogo):
    evidencias = repository.obtener_evidencias_por_ids(
        db=db, report_time_ids=list(referencias), grupo=filtros.grupo_resolutor
    )
    for ident, a in referencias.items():
        e = evidencias.get(ident)
        actor = catalogo.identificar(e.get("Resolutor_Original")) if e else None
        if (not e or actor is None or actor.usuario_id != a.clave[0]
                or e["Ticket_Origen"] != a.clave[1]
                or (e["Tipo_Origen"] or "").strip().casefold() != a.tipo.casefold()
                or e["Inicio_Original"] != a.inicio_original
                or e["Fin_Original"] != a.fin_original
                or e["Grupo_Resolutor"] != a.grupo
                or e["Proyecto_Origen"] != a.proyecto
                or e["Prioridad_Origen"] != a.prioridad
                or e["Estado_Origen"] != a.estado
                or e["Motivo_Origen"] != a.motivo):
            logger.warning("[PARALLEL V2] STALE_EVIDENCE")
            invalidar_cache_paralelos()
            raise ValueError("Las evidencias cambiaron desde la construcción del snapshot. Reintente.")
    return evidencias


def obtener_paralelos_tickets(db: Session, filtros: TicketsParallelFilters,
                              pagina: int, tamano: int, tipo_ticket_local=None,
                              resolutor_busqueda: str | None = None,
                              ticket_busqueda: str | None = None):
    if pagina < 1 or not 1 <= tamano <= 100:
        raise ValueError("Paginación inválida.")
    catalogo = cargar_catalogo_vigentes()
    vista = _vista(db, filtros, catalogo)
    filas = adapter.claves_explorador(vista, catalogo, tipo_ticket_local, resolutor_busqueda, ticket_busqueda)
    inicio = (pagina - 1) * tamano
    seleccion = filas[inicio:inicio + tamano]
    referencias = {vista.snapshot.atenciones[k].metadatos.report_time_id:
                   vista.snapshot.atenciones[k].metadatos for k, _ in seleccion}
    evidencias = _cargar_evidencias(db, filtros, referencias, catalogo) if referencias else {}
    items = [{**fila, "descripcion": evidencias[vista.snapshot.atenciones[k].metadatos.report_time_id]["Descripcion_Origen"]}
             for k, fila in seleccion]
    return {"items": items, "total": len(filas), "pagina": pagina, "tamano": tamano}


def obtener_detalle_paralelos(db: Session, filtros: TicketsParallelFilters,
                              ticket_id: str, tipo_ticket: str, resolutor: str,
                              periodo_desde: date | None = None,
                              periodo_hasta: date | None = None):
    contexto = periodo_desde is not None or periodo_hasta is not None
    if contexto:
        _validar_periodo_reporte(filtros, periodo_desde, periodo_hasta)
    catalogo = cargar_catalogo_vigentes()
    identidad = catalogo.identificar(resolutor)
    if identidad is None:
        return None
    vista = _vista(db, filtros, catalogo)
    clave = (identidad.usuario_id, ticket_id)
    if contexto:
        vista = drilldown.vista_celda(vista, identidad.usuario_id, periodo_desde, periodo_hasta)
    if vista is None or clave not in vista.paralelos or vista.snapshot.atenciones[clave].tipo != tipo_ticket:
        return None
    if contexto:
        referencias = drilldown.referencias_intervenciones(vista, clave)
        evidencias = _cargar_evidencias(db, filtros, referencias, catalogo)
        return drilldown.detalle_intervenciones(vista, clave, evidencias)
    referencias = adapter.referencias_detalle(vista, clave)
    evidencias = _cargar_evidencias(db, filtros, referencias, catalogo)
    return adapter.detalle(vista, clave, evidencias)


def obtener_duracion_paralelos_resolutores(db: Session, filtros: TicketsParallelFilters,
                                          pagina: int = 1, tamano: int = 25,
                                          minimo_segundos: int | None = None,
                                          maximo_segundos: int | None = None):
    if pagina < 1 or not 1 <= tamano <= 100:
        raise ValueError("Paginación inválida.")
    filas = adapter.duraciones(_vista(db, filtros), minimo_segundos, maximo_segundos)
    inicio = (pagina - 1) * tamano
    return {"items": filas[inicio:inicio + tamano], "total": len(filas),
            "pagina": pagina, "tamano": tamano}



# Fase 2.3: reporte y exploración. Cada consulta usa el mismo motor
# y filtros que los endpoints existentes, sin recalcular por celda.
def _validar_periodo_reporte(filtros, periodo_desde, periodo_hasta):
    if filtros.desde is None or filtros.hasta is None:
        raise ValueError("Se requieren desde y hasta del reporte original.")
    if periodo_desde is None or periodo_hasta is None:
        raise ValueError("Se requieren ambos extremos del periodo.")
    if not filtros.desde <= periodo_desde <= periodo_hasta <= filtros.hasta:
        raise ValueError("Periodo fuera del rango global.")


def obtener_reporte_paralelos_resolutores(db: Session, filtros: TicketsParallelFilters,
                                          vista: str = "mensual", semana: date | None = None,
                                          resolutor_busqueda: str | None = None,
                                          pagina: int = 1, tamano: int = 25,
                                          orden: str = "tickets", direccion: str = "desc",
                                          incluir_resolutores_sin_paralelismo: bool = False):
    catalogo = cargar_catalogo_vigentes()
    v = _vista(db, filtros, catalogo)
    return reporte.construir_reporte(v, catalogo, vista, semana, resolutor_busqueda,
                                     pagina, tamano, orden, direccion,
                                     incluir_resolutores_sin_paralelismo=incluir_resolutores_sin_paralelismo)


def obtener_drilldown_paralelos_resolutores(db: Session, filtros: TicketsParallelFilters,
                                            usuario_id: int, periodo_desde: date, periodo_hasta: date,
                                            pagina: int = 1, tamano: int = 25,
                                            ticket_busqueda: str | None = None, orden: str = "tiempo"):
    _validar_periodo_reporte(filtros, periodo_desde, periodo_hasta)
    catalogo = cargar_catalogo_vigentes()
    identidad = next((i for i in catalogo.identidades_activas.values()
                      if i.usuario_id == usuario_id), None)
    if identidad is None:
        return None
    v = drilldown.vista_celda(_vista(db, filtros, catalogo), usuario_id, periodo_desde, periodo_hasta)
    filas, total = drilldown.pagina_tickets(v, catalogo, pagina, tamano, ticket_busqueda, orden)
    referencias = drilldown.referencias_pagina(v, filas)
    evidencias = _cargar_evidencias(db, filtros, referencias, catalogo) if referencias else {}
    return dict(usuario_id=usuario_id, resolutor=identidad.nombre_catalogo,
                desde=filtros.desde, hasta=filtros.hasta,
                periodo_desde=periodo_desde, periodo_hasta=periodo_hasta,
                metricas=reporte.metricas(v), items=drilldown.completar_pagina(v, filas, evidencias),
                total=total, pagina=pagina, tamano=tamano)


