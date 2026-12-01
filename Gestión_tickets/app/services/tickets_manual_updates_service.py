import logging
from datetime import datetime, date, time, timedelta
from uuid import uuid4
from sqlalchemy.orm import Session
from app.database.sqlserver import verificar_conexion_sqlserver
from app.etl.tickets_manual_updates_etl import (procesar_tickets_manual_updates,)
from app.repositories import (import_run_repository, tickets_manual_updates_repository as repository,)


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

        db.commit()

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
            "filas_excel": filas_excel,
            "filas_procesadas": filas_procesadas,
            "filas_staging": filas_staging,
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


# PASO 3: SERVICIO ANALITICO (NO CAMBIA LA IMPORTACION MANUAL)
from collections import OrderedDict, defaultdict
from os import getenv
from threading import RLock
from time import monotonic

from app.schemas.tickets_manual_updates_schema import TicketsParallelFilters
from app.services.tickets_parallel_engine import ParallelSnapshot

# Una caché por proceso, opt-in si todos los usuarios autorizados comparten
# exactamente la misma visibilidad de SQL. Alternativamente un middleware
# de autorización puede fijar db.info['parallel_cache_scope'] (valor confiable).
_CACHE_TTL = 1800  # 30 minutos
_CACHE_MAX = 5
_cache = OrderedDict()
_cache_lock = RLock()

_CACHE_STATS = {
    "hits": 0,
    "misses": 0,
    "expired": 0,
    "evictions": 0,
    "invalidations": 0,
}


def invalidar_cache_paralelos() -> None:
    """Invalidar después del commit de las tablas de origen."""

    with _cache_lock:

        cantidad = len(_cache)

        _cache.clear()

        _CACHE_STATS["invalidations"] += 1

        logger.info(
            "[PARALLEL CACHE] INVALIDATED | "
            "snapshots_eliminados=%s | "
            "invalidaciones=%s",
            cantidad,
            _CACHE_STATS["invalidations"]
        )


def _rango(db: Session, filtros: TicketsParallelFilters):
    desde, hasta = filtros.desde, filtros.hasta
    if desde is None or hasta is None:
        minimo, maximo = repository.obtener_rango_paralelos(db, filtros.grupo_resolutor)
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

def _snapshot(
    db: Session,
    filtros: TicketsParallelFilters,
    rango=None
) -> ParallelSnapshot:

    inicio_total = monotonic()

    desde, hasta = (
        rango
        if rango is not None
        else _rango(db, filtros)
    )

    if desde is None or hasta is None:
        return ParallelSnapshot(desde, hasta, [], [], [])

    # ========================================================
    # CONSTRUCCION DEL SNAPSHOT
    # ========================================================

    def cargar():

        inicio_sql = monotonic()

        parents, consolidated, referencias = (
            repository.cargar_base_paralelos(
                db,
                desde,
                hasta,
                filtros.grupo_resolutor
            )
        )

        tiempo_sql = monotonic() - inicio_sql

        inicio_python = monotonic()

        snapshot = ParallelSnapshot(
            desde,
            hasta,
            parents,
            consolidated,
            referencias
        )

        tiempo_python = monotonic() - inicio_python

        referencias_conservadas = sum(
            len(filas)
            for filas in snapshot.originals.values()
        )

        logger.info(
            "[PARALLEL SNAPSHOT] CREATED | "
            "sql=%.4fs | python=%.4fs | "
            "padres=%s | consolidados=%s | "
            "referencias=%s | "
            "referencias_conservadas=%s | "
            "evidencias=HYBRID | explorador=%s",
            tiempo_sql,
            tiempo_python,
            len(parents),
            len(consolidated),
            len(referencias),
            referencias_conservadas,
            len(snapshot.explorer)
        )

        return snapshot

    # ========================================================
    # ALCANCE DE SEGURIDAD
    # ========================================================

    scope = db.info.get("parallel_cache_scope")

    if (
        scope is None
        and getenv("CANVIA_PARALLEL_SHARED_CACHE", "0") == "1"
    ):
        scope = "shared-authorized-db"

    if scope is None:

        logger.warning(
            "[PARALLEL CACHE] DISABLED | "
            "No existe un alcance de cache autorizado."
        )

        return cargar()

    # ========================================================
    # IDENTIDAD DEL SNAPSHOT
    # ========================================================

    key = (
        db.get_bind(),
        scope,
        desde,
        hasta,
        filtros.grupo_resolutor
    )

    # ========================================================
    # MONITOREAR BLOQUEO
    # ========================================================

    inicio_lock = monotonic()

    with _cache_lock:

        tiempo_lock = monotonic() - inicio_lock

        now = monotonic()

        # Eliminar snapshots expirados.
        for old_key, (expires, _) in list(_cache.items()):

            if expires <= now:

                _cache.pop(old_key, None)

                _CACHE_STATS["expired"] += 1

                logger.info(
                    "[PARALLEL CACHE] EXPIRED | "
                    "snapshots_restantes=%s",
                    len(_cache)
                )

        # ====================================================
        # CACHE HIT
        # ====================================================

        if key in _cache:

            expires, snapshot = _cache[key]

            _cache.move_to_end(key)

            _CACHE_STATS["hits"] += 1

            logger.info(
                "[PARALLEL CACHE] HIT | "
                "desde=%s | hasta=%s | "
                "grupo=%s | ttl_restante=%.1fs | "
                "lock=%.4fs | total=%.4fs | "
                "snapshots=%s/%s | hits=%s | misses=%s",
                desde,
                hasta,
                filtros.grupo_resolutor,
                max(0, expires - monotonic()),
                tiempo_lock,
                monotonic() - inicio_total,
                len(_cache),
                _CACHE_MAX,
                _CACHE_STATS["hits"],
                _CACHE_STATS["misses"]
            )

            return snapshot

        # ====================================================
        # CACHE MISS
        # ====================================================

        _CACHE_STATS["misses"] += 1

        logger.info(
            "[PARALLEL CACHE] MISS | "
            "desde=%s | hasta=%s | grupo=%s | "
            "lock=%.4fs | snapshots=%s/%s",
            desde,
            hasta,
            filtros.grupo_resolutor,
            tiempo_lock,
            len(_cache),
            _CACHE_MAX
        )

        snapshot = cargar()

        _cache[key] = (
            monotonic() + _CACHE_TTL,
            snapshot
        )

        # Eliminar snapshots menos utilizados recientemente.
        while len(_cache) > _CACHE_MAX:

            _cache.popitem(last=False)

            _CACHE_STATS["evictions"] += 1

            logger.info(
                "[PARALLEL CACHE] EVICTED | "
                "expulsiones=%s",
                _CACHE_STATS["evictions"]
            )

        logger.info(
            "[PARALLEL CACHE] STORED | "
            "total=%.4fs | ttl=%ss | "
            "snapshots=%s/%s | hits=%s | misses=%s",
            monotonic() - inicio_total,
            _CACHE_TTL,
            len(_cache),
            _CACHE_MAX,
            _CACHE_STATS["hits"],
            _CACHE_STATS["misses"]
        )

        return snapshot

def obtener_opciones_filtros(
    db: Session,
    filtros: TicketsParallelFilters
):

    inicio_total = monotonic()

    # 1. Rango de fechas
    inicio = monotonic()

    fecha_min, fecha_max = (
        repository.obtener_rango_paralelos(
            db,
            filtros.grupo_resolutor
        )
    )

    tiempo_rango = monotonic() - inicio

    # 2. Grupos resolutores
    inicio = monotonic()

    grupos = repository.obtener_grupos_paralelos(db)

    tiempo_grupos = monotonic() - inicio

    # 3. Preparar rango
    rango = (
        (fecha_min, fecha_max)
        if filtros.desde is None and filtros.hasta is None
        else None
    )

    # 4. Obtener snapshot
    inicio = monotonic()

    snapshot = _snapshot(
        db,
        filtros,
        rango=rango
    )

    tiempo_snapshot = monotonic() - inicio

    # 5. Obtener opciones
    inicio = monotonic()

    resultado = {
        "fecha_min": fecha_min,
        "fecha_max": fecha_max,
        "grupos_resolutores": grupos,
        **snapshot.options()
    }

    tiempo_opciones = monotonic() - inicio

    logger.info(
        "[PARALLEL FILTERS] "
        "rango=%.4fs | grupos=%.4fs | "
        "snapshot=%.4fs | opciones=%.4fs | "
        "TOTAL=%.4fs",
        tiempo_rango,
        tiempo_grupos,
        tiempo_snapshot,
        tiempo_opciones,
        monotonic() - inicio_total
    )

    return resultado


def obtener_kpis(db: Session, filtros: TicketsParallelFilters):
    s = _snapshot(db, filtros)
    return s.kpis(s.eligible(filtros))


def obtener_resumen_ejecutivo_mensual(db: Session, filtros: TicketsParallelFilters):
    s = _snapshot(db, filtros)
    return s.monthly(s.eligible(filtros))


def _paginar_grupos(filas, campo, pagina=None, tamano=None):
    """Mantiene todos los meses de cada entidad; sin parámetros conserva el array."""
    if pagina is None and tamano is None:
        return filas
    pagina = 1 if pagina is None else pagina
    tamano = 10 if tamano is None else tamano
    if pagina < 1 or not 1 <= tamano <= 100:
        raise ValueError("Paginación inválida.")
    # El orden original del motor es por entidad y mes.
    grupos = list(dict.fromkeys(fila[campo] for fila in filas))
    inicio = (pagina - 1) * tamano
    seleccion = set(grupos[inicio:inicio + tamano])
    return {"items": [fila for fila in filas if fila[campo] in seleccion],
            "total": len(grupos), "pagina": pagina, "tamano": tamano}


def obtener_paralelos_resolutores(db: Session, filtros: TicketsParallelFilters,
                                 pagina: int | None = None, tamano: int | None = None):
    s = _snapshot(db, filtros)
    return _paginar_grupos(s.grouped(s.eligible(filtros)), "resolutor", pagina, tamano)


def obtener_paralelos_tickets(
    db: Session,
    filtros: TicketsParallelFilters,
    pagina: int,
    tamano: int,
    tipo_ticket_local=None,
    resolutor_busqueda: str | None = None
):
    s = _snapshot(db, filtros)

    return s.tickets(
        s.eligible(filtros),
        pagina,
        tamano,
        tipo_ticket_local,
        resolutor_busqueda
    )
def obtener_detalle_paralelos(
    db: Session,
    filtros: TicketsParallelFilters,
    ticket_id: str,
    tipo_ticket: str,
    resolutor: str
):

    inicio_total = monotonic()

    # 1. RECUPERAR SNAPSHOT
    inicio = monotonic()
    rango = _rango(db, filtros)
    s = _snapshot(
        db,
        filtros,
        rango=rango
    )

    tiempo_snapshot = monotonic() - inicio

    eligible = s.eligible(filtros)

    # 2. IDENTIFICAR RELACIONES SIN CARGAR EVIDENCIAS
    inicio = monotonic()

    preliminar = s.detail(
        eligible,
        ticket_id,
        tipo_ticket,
        resolutor,
        originals={}
    )

    if preliminar is None:
        return None

    resolutor_canonico = (
        preliminar["ticket"]["resolutor"]
    )

    clave_seleccionada = (
        preliminar["ticket"]["ticket_id"],
        preliminar["ticket"]["ticket_type"],
        resolutor_canonico
    )

    referencias = {}

    # 3. SELECCIONAR SOLO REFERENCIAS CON INTERSECCION
    for coincidencia in preliminar["coincidencias"]:
        inicio_paralelo = (
            coincidencia["inicio_paralelo"]
        )
        fin_paralelo = (
            coincidencia["fin_paralelo"]
        )
        clave_relacionada = (
            coincidencia["ticket_relacionado"],
            coincidencia["tipo_relacionado"],
            resolutor_canonico
        )
        for clave in (
            clave_seleccionada,
            clave_relacionada
        ):
            for referencia in s.originals.get(
                clave,
                ()
            ):
                if (
                    referencia["Inicio"] < fin_paralelo
                    and referencia["Fin"] > inicio_paralelo
                ):
                    report_time_id = (referencia["Report_Time_ID"])
                    referencias[report_time_id] = (referencia)

    tiempo_referencias = monotonic() - inicio

    # 4. RECUPERAR EVIDENCIAS POR CLAVE PRIMARIA
    inicio = monotonic()
    evidencias = (
        repository.obtener_evidencias_por_ids(
            db=db,
            report_time_ids=list(referencias),
            grupo=filtros.grupo_resolutor
        )
    )

    tiempo_evidencias = monotonic() - inicio

    # 5. COMPLETAR Y VALIDAR REFERENCIAS
    inicio = monotonic()
    originals = defaultdict(list)
    desde, hasta = rango

    limite_desde = datetime.combine(
        desde,
        time.min
    )

    limite_hasta = datetime.combine(
        hasta + timedelta(days=1),
        time.min
    )

    def evidencia_desactualizada():
        invalidar_cache_paralelos()

        logger.warning(
            "[PARALLEL DETAIL] STALE_EVIDENCE | "
            "La evidencia no coincide con el snapshot."
        )

        raise ValueError(
            "Las evidencias cambiaron desde la "
            "construcción del snapshot. Reintente."
        )

    for report_time_id, referencia in referencias.items():
        evidencia = evidencias.get(report_time_id)

        if evidencia is None:
            evidencia_desactualizada()

        inicio_original = evidencia["Inicio_Original"]

        fin_original = evidencia["Fin_Original"]

        if (inicio_original is None or fin_original is None or inicio_original >= fin_original):
            evidencia_desactualizada()

        inicio_recortado = max(
            inicio_original,
            limite_desde
        )

        fin_recortado = min(
            fin_original,
            limite_hasta
        )

        if (inicio_recortado != referencia["Inicio"] or fin_recortado != referencia["Fin"]):
            evidencia_desactualizada()


        fila_completa = {
            **evidencia,
            **referencia
        }

        clave = (
            referencia["Ticket_Padre"],
            referencia["Tipo_Padre"],
            referencia["Resolutor"]
        )

        originals[clave].append(
            fila_completa
        )

    tiempo_completar = monotonic() - inicio

    # 6. CONSTRUIR DETALLE COMPLETO
    inicio = monotonic()
    detalle = s.detail(
        eligible,
        ticket_id,
        tipo_ticket,
        resolutor,
        originals=originals
    )

    tiempo_detalle = monotonic() - inicio

    if detalle is None:
        return None

    # 7. VALIDAR EVIDENCIAS DE AMBOS TICKETS
    for coincidencia in detalle["coincidencias"]:
        roles = {
            evidencia["rol"]
            for evidencia in coincidencia["evidencia"]
        }

        if not {"Seleccionado","Relacionado"}.issubset(roles):
            evidencia_desactualizada()

    # 8. MONITOREO
    logger.info(
        "[PARALLEL DETAIL] HYBRID | "
        "snapshot=%.4fs | "
        "referencias=%.4fs | "
        "evidencias_sql=%.4fs | "
        "completar=%.4fs | "
        "detalle=%.4fs | "
        "ids_solicitados=%s | "
        "filas_recuperadas=%s | "
        "coincidencias=%s | "
        "TOTAL=%.4fs",
        tiempo_snapshot,
        tiempo_referencias,
        tiempo_evidencias,
        tiempo_completar,
        tiempo_detalle,
        len(referencias),
        len(evidencias),
        len(detalle["coincidencias"]),
        monotonic() - inicio_total
    )

    return detalle

def obtener_paralelos_proyectos(db: Session, filtros: TicketsParallelFilters,
                               pagina: int | None = None, tamano: int | None = None):
    s = _snapshot(db, filtros)
    return _paginar_grupos(s.grouped(s.eligible(filtros), by_project=True), "proyecto", pagina, tamano)
