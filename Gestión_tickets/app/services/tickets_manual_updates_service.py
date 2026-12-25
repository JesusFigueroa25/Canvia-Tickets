import logging
from datetime import datetime, date, time, timedelta
from uuid import uuid4
from sqlalchemy.orm import Session
from app.database.sqlserver import verificar_conexion_sqlserver
from app.etl.tickets_manual_updates_etl import (procesar_tickets_manual_updates,)
from app.repositories import (import_run_repository, tickets_manual_updates_repository as repository,)
from collections import defaultdict
from time import monotonic

from app.schemas.tickets_manual_updates_schema import TicketsParallelFilters
from app.services.tickets_parallel_engine import ParallelSnapshot, ownership_name_key
from app.services.tickets_parallel_cache import get_parallel_snapshot
from app.services.tickets_parallel_active import filtrar_snapshot_vigentes
from app.services.tickets_parallel_duration import duracion_por_resolutor, segundos_coincidencia_ticket
from app.core.cache import dashboard_cache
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
# La caché centralizada conserva el contrato y la invalidación del detalle.
def invalidar_cache_paralelos() -> None:
    dashboard_cache.invalidate({"tickets_manual_updates"})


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
        return filtrar_snapshot_vigentes(ParallelSnapshot(desde, hasta, [], [], []))

    # CONSTRUCCION DEL SNAPSHOT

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

    snapshot = get_parallel_snapshot(
        db, desde, hasta, filtros.grupo_resolutor, cargar
    )
    # El motor/caché conserva todos los intervalos y las reglas de cartera propia.
    # Aplicar catalogo vigente al DTO de consulta (sin mutar datos cacheados).
    vigente = filtrar_snapshot_vigentes(snapshot)
    logger.info("[PARALLEL SNAPSHOT] TOTAL | tiempo=%.4fs", monotonic() - inicio_total)
    return vigente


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

    respuesta = s.tickets(
        s.eligible(filtros),
        pagina,
        tamano,
        tipo_ticket_local,
        resolutor_busqueda
    )
    # Enriquecer solo la página ya seleccionada: sin SQL adicional ni mutar
    # el snapshot/cache. Una fila = identidad ticket + tipo + resolutor.
    return {
        **respuesta,
        "items": [
            {
                **fila,
                "segundos_coincidencia_total": segundos_coincidencia_ticket(
                    s, fila["ticket_id"], fila["ticket_type"], fila["resolutor"]
                ),
            }
            for fila in respuesta["items"]
        ],
    }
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


        # La clasificación del explorador usa estas referencias ligeras.
        # No presentar evidencia cuyo ticket o tipo cambió tras el snapshot.
        if (evidencia["Ticket_Origen"] != referencia.get("Ticket_Origen")
                or evidencia["Tipo_Origen"] != referencia.get("Tipo_Origen")):
            evidencia_desactualizada()

        # Una reasignación del registro de trabajo invalida la evidencia,
        # incluso si conserva el mismo ID, tipo y límites temporales.
        actor_snapshot = ownership_name_key(referencia["Resolutor"])
        if not actor_snapshot or ownership_name_key(evidencia.get("Resolutor_Original")) != actor_snapshot:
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

    # El modal usa la misma métrica de segundos únicos que el explorador.
    # Mantener los intervalos/evidencias originales de detalle intactos.
    return {
        **detalle,
        "ticket": {
            **detalle["ticket"],
            "segundos_coincidencia_total": segundos_coincidencia_ticket(
                s,
                detalle["ticket"]["ticket_id"],
                detalle["ticket"]["ticket_type"],
                detalle["ticket"]["resolutor"],
            ),
        },
    }

def obtener_paralelos_proyectos(db: Session, filtros: TicketsParallelFilters,
                               pagina: int | None = None, tamano: int | None = None):
    s = _snapshot(db, filtros)
    return _paginar_grupos(s.grouped(s.eligible(filtros), by_project=True), "proyecto", pagina, tamano)







def obtener_duracion_paralelos_resolutores(
    db: Session,
    filtros: TicketsParallelFilters,
    pagina: int = 1,
    tamano: int = 25,
    minimo_segundos: int | None = None,
    maximo_segundos: int | None = None,
):
    """Duraciones por resolutor vigente, sin reejecutar el motor ni SQL adicional."""
    if pagina < 1 or not 1 <= tamano <= 100:
        raise ValueError('Paginación inválida.')
    snapshot = _snapshot(db, filtros)  # Vista vigente, construida en Fase 1
    filas = duracion_por_resolutor(
        snapshot, snapshot.eligible(filtros),
        minimo_segundos=minimo_segundos,
        maximo_segundos=maximo_segundos,
    )
    inicio = (pagina - 1) * tamano
    return {
        'items': filas[inicio:inicio + tamano],
        'total': len(filas),
        'pagina': pagina,
        'tamano': tamano,
    }




