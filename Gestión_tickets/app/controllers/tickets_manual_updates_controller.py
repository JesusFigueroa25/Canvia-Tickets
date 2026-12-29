import logging
from pathlib import Path
from fastapi import (APIRouter, Depends,File, HTTPException, UploadFile,)
from sqlalchemy.orm import Session
from app.database.sqlserver import get_sqlserver_db
from app.etl.validator import ETLValidationError
from app.services import tickets_manual_updates_service
from time import perf_counter
from datetime import date
from fastapi import Query
from sqlalchemy.exc import DBAPIError
from app.schemas.tickets_manual_updates_schema import (
    TipoTicketParalelo, TicketsParallelFilters, TicketsParallelFiltersOut,
    TicketsParallelKPIOut, TicketsParallelMonthlyItem, TicketsParallelResolverItem,
    TicketsParallelTicketsOut, TicketsParallelDetailOut, TicketsParallelProjectItem,
    TicketsParallelResolverPage, TicketsParallelProjectPage, TicketsManualUpdatesImportOut,
    TicketsParallelResolverDurationPage,
    TicketsParallelReportOut, TicketsParallelDrilldownOut, TicketsParallelDetailContextOut,
    VistaReporteParalelo, OrdenReporteParalelo, DireccionReporteParalelo, OrdenDrilldownParalelo,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/tickets-manual-updates",
    tags=["Tickets Manual Updates"]
)


@router.post(
    "/import",
    response_model=TicketsManualUpdatesImportOut
)
def importar_tickets_manual_updates(
    archivo: UploadFile = File(...),
    db: Session = Depends(get_sqlserver_db)
):

    nombre_archivo = Path(
        archivo.filename or ""
    ).name

    if not nombre_archivo:
        raise HTTPException(
            status_code=400,
            detail="Debe seleccionar un archivo Excel."
        )

    extension = Path(nombre_archivo).suffix.lower()

    if extension not in (".xlsx", ".xls"):
        raise HTTPException(
            status_code=400,
            detail="Solo se permiten archivos Excel."
        )

    try:
        # Comprobar el tamaño real del archivo.
        archivo.file.seek(0, 2)
        tamano = archivo.file.tell()
        archivo.file.seek(0)

        if tamano > 50 * 1024 * 1024:
            raise HTTPException(
                status_code=413,
                detail="El archivo supera los 50 MB."
            )

        return tickets_manual_updates_service.importar(
            db=db,
            archivo=archivo.file,
            nombre_archivo=nombre_archivo
        )

    except HTTPException:
        raise

    except (ETLValidationError, ValueError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    except ConnectionError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error)
        ) from error

    except Exception as error:
        logger.exception(
            "Error al importar tickets manuales."
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Error interno durante la importación. "
                "Revise los logs del backend."
            )
        ) from error

    finally:
        archivo.file.close()

def _filtros_paralelos(
    desde: date | None = None,
    hasta: date | None = None,
    grupo_resolutor: str | None = Query(default="BASE DE DATOS Y EBS", max_length=150),
    prioridad: str | None = Query(default=None, max_length=30),
    motivo: str | None = Query(default=None, max_length=250),
    proyectos: list[str] | None = Query(default=None),
    todos_proyectos: bool = False,
    ticket_type: TipoTicketParalelo | None = None,
    incluir_tareas: bool = True,
) -> TicketsParallelFilters:
    if ticket_type == "Task Ticket" and not incluir_tareas:
        raise HTTPException(status_code=422, detail="El tipo Tarea es incompatible con incluir_tareas=false.")
    if desde and hasta and desde > hasta:
        raise HTTPException(status_code=422, detail="La fecha Desde no puede superar Hasta.")
    if hasta == date.max or desde == date.max:
        raise HTTPException(status_code=422, detail="Fecha fuera del rango admitido.")
    if proyectos and (len(proyectos) > 200 or any(not p.strip() or len(p) > 200 for p in proyectos)):
        raise HTTPException(status_code=422, detail="Máximo 200 proyectos no vacíos de hasta 200 caracteres.")
    grupo = (grupo_resolutor or "").strip()
    if grupo.casefold() in {"", "todos", "all"}:
        grupo = None
    def opcion(value):
        value = (value or "").strip()
        return None if value.casefold() in {"", "todos", "todas", "all"} else value
    return TicketsParallelFilters(desde=desde, hasta=hasta, grupo_resolutor=grupo,
                                  prioridad=opcion(prioridad), motivo=opcion(motivo),
                                  proyectos=list(dict.fromkeys(p.strip() for p in (proyectos or []))),
                                  todos_proyectos=todos_proyectos, ticket_type=ticket_type, incluir_tareas=incluir_tareas)


def _consulta(func, *args):
    inicio = perf_counter()
    estado = "OK"
    try:
        return func(*args)

    except HTTPException:
        estado = "HTTP_ERROR"
        raise

    except ValueError as exc:
        estado = "VALIDATION_ERROR"
        logger.warning("Error de validación en atención paralela: %s", exc)

        raise HTTPException(
            status_code=422,
            detail="Rango o parámetros de análisis inválidos."
        ) from exc

    except (DBAPIError, ConnectionError) as exc:
        estado = "DATABASE_ERROR"
        logger.exception("Error SQL Server en atención paralela.")
        raise HTTPException(
            status_code=503,
            detail="No se pudo consultar SQL Server."
        ) from exc

    except Exception as exc:
        estado = "INTERNAL_ERROR"
        logger.exception("Error interno en atención paralela.")
        raise HTTPException(
            status_code=500,
            detail="Error interno en el análisis de atención paralela."
        ) from exc

    finally:
        logger.info(
            "[PARALLEL ENDPOINT] %s | "
            "estado=%s | tiempo=%.4fs",
            func.__name__,
            estado,
            perf_counter() - inicio
        )


@router.get("/filters", response_model=TicketsParallelFiltersOut)
def obtener_filtros_paralelos(
    filtros: TicketsParallelFilters = Depends(_filtros_paralelos),
    db: Session = Depends(get_sqlserver_db),
):
    return _consulta(tickets_manual_updates_service.obtener_opciones_filtros, db, filtros)


@router.get("/kpis", response_model=TicketsParallelKPIOut)
def obtener_kpis_paralelos(
    filtros: TicketsParallelFilters = Depends(_filtros_paralelos),
    db: Session = Depends(get_sqlserver_db),
):
    return _consulta(tickets_manual_updates_service.obtener_kpis, db, filtros)


@router.get("/resumen-ejecutivo-mensual", response_model=list[TicketsParallelMonthlyItem])
def obtener_resumen_ejecutivo_mensual(
    filtros: TicketsParallelFilters = Depends(_filtros_paralelos),
    db: Session = Depends(get_sqlserver_db),
):
    return _consulta(tickets_manual_updates_service.obtener_resumen_ejecutivo_mensual, db, filtros)


@router.get("/paralelos-resolutores", response_model=list[TicketsParallelResolverItem] | TicketsParallelResolverPage)
def obtener_paralelos_resolutores(
    pagina: int | None = Query(default=None, ge=1, description="Página de entidades; si se omite con tamano, usa 1."),
    tamano: int | None = Query(default=None, ge=1, le=100, description="Entidades por página; si se omite con pagina, usa 10."),
    filtros: TicketsParallelFilters = Depends(_filtros_paralelos),
    db: Session = Depends(get_sqlserver_db),
):
    return _consulta(tickets_manual_updates_service.obtener_paralelos_resolutores, db, filtros, pagina, tamano)


@router.get(
    "/paralelos-tickets",
    response_model=TicketsParallelTicketsOut
)
def obtener_paralelos_tickets(
    pagina: int = Query(default=1, ge=1),
    tamano: int = Query(default=25, ge=1, le=100),
    tipo_ticket_local: TipoTicketParalelo | None = None,
    resolutor_busqueda: str | None = Query(
        default=None,
        max_length=300
    ),
    ticket_busqueda: str | None = Query(default=None, max_length=20,
        description="Búsqueda parcial o completa por Ticket ID en todo el explorador."),
    filtros: TicketsParallelFilters = Depends(_filtros_paralelos),
    db: Session = Depends(get_sqlserver_db),
):
    return _consulta(
        tickets_manual_updates_service.obtener_paralelos_tickets,
        db,
        filtros,
        pagina,
        tamano,
        tipo_ticket_local,
        resolutor_busqueda,
        ticket_busqueda
    )


@router.get("/paralelos-tickets/{ticket_id}/detalle", response_model=TicketsParallelDetailContextOut,
            response_model_exclude_unset=True)
def obtener_detalle_paralelos(
    ticket_id: str,
    resolutor: str = Query(..., min_length=1, max_length=300),
    tipo_ticket: TipoTicketParalelo = Query(...),
    periodo_desde: date | None = None,
    periodo_hasta: date | None = None,
    filtros: TicketsParallelFilters = Depends(_filtros_paralelos),
    db: Session = Depends(get_sqlserver_db),
):
    if not ticket_id.strip() or len(ticket_id) > 20 or not resolutor.strip():
        raise HTTPException(status_code=422, detail="Identidad del ticket o resolutor inválida.")
    detalle = _consulta(tickets_manual_updates_service.obtener_detalle_paralelos, db, filtros,
                        ticket_id, tipo_ticket, resolutor, periodo_desde, periodo_hasta)
    if detalle is None:
        raise HTTPException(status_code=404, detail="Ticket sin coincidencias para el resolutor y filtros seleccionados.")
    return detalle




@router.get(
    "/paralelos-resolutores-duracion",
    response_model=TicketsParallelResolverDurationPage,
)
def obtener_duracion_paralelos_resolutores(
    pagina: int = Query(default=1, ge=1),
    tamano: int = Query(default=25, ge=1, le=100),
    duracion_min_segundos: int | None = Query(default=None, ge=0),
    duracion_max_segundos: int | None = Query(default=None, ge=0),
    filtros: TicketsParallelFilters = Depends(_filtros_paralelos),
    db: Session = Depends(get_sqlserver_db),
):
    """Resumen temporal de coincidencias de tickets independientes, solo vigentes."""
    if (duracion_min_segundos is not None
            and duracion_max_segundos is not None
            and duracion_min_segundos > duracion_max_segundos):
        raise HTTPException(
            status_code=422,
            detail="La duración mínima no puede superar la máxima.",
        )
    return _consulta(
        tickets_manual_updates_service.obtener_duracion_paralelos_resolutores,
        db, filtros, pagina, tamano, duracion_min_segundos, duracion_max_segundos,
    )


@router.get("/paralelos-proyectos", response_model=list[TicketsParallelProjectItem] | TicketsParallelProjectPage)
def obtener_paralelos_proyectos(
    pagina: int | None = Query(default=None, ge=1, description="Página de entidades; si se omite con tamano, usa 1."),
    tamano: int | None = Query(default=None, ge=1, le=100, description="Entidades por página; si se omite con pagina, usa 10."),
    filtros: TicketsParallelFilters = Depends(_filtros_paralelos),
    db: Session = Depends(get_sqlserver_db),
):
    return _consulta(tickets_manual_updates_service.obtener_paralelos_proyectos, db, filtros, pagina, tamano)





@router.get("/paralelos-resolutores-reporte", response_model=TicketsParallelReportOut)
def obtener_reporte_paralelos_resolutores(
    vista: VistaReporteParalelo = "mensual",
    semana: date | None = Query(default=None, description="Lunes de la semana visible; por defecto la última del rango."),
    resolutor_busqueda: str | None = Query(default=None, max_length=300),
    pagina: int = Query(default=1, ge=1),
    tamano: int = Query(default=25, ge=1, le=100),
    orden: OrdenReporteParalelo = "tickets",
    direccion: DireccionReporteParalelo = "desc",
    filtros: TicketsParallelFilters = Depends(_filtros_paralelos),
    db: Session = Depends(get_sqlserver_db),
    incluir_resolutores_sin_paralelismo: bool = Query(
        default=False, description="Completa el padrón de especialistas activos para el reporte sin modificar los totales."
    ),
):
    """Matriz semanal (lunes-domingo) o mensual, con totales antes de paginar."""
    return _consulta(tickets_manual_updates_service.obtener_reporte_paralelos_resolutores,
                     db, filtros, vista, semana, resolutor_busqueda, pagina, tamano, orden, direccion,
                     incluir_resolutores_sin_paralelismo)


@router.get("/paralelos-resolutores-drilldown", response_model=TicketsParallelDrilldownOut)
def obtener_drilldown_paralelos_resolutores(
    usuario_id: int = Query(..., gt=0),
    periodo_desde: date = Query(..., description="Inicio inclusivo de la celda o total visible."),
    periodo_hasta: date = Query(..., description="Fin inclusivo de la celda o total visible."),
    pagina: int = Query(default=1, ge=1),
    tamano: int = Query(default=25, ge=1, le=100),
    ticket_busqueda: str | None = Query(default=None, max_length=20),
    orden: OrdenDrilldownParalelo = "tiempo",
    filtros: TicketsParallelFilters = Depends(_filtros_paralelos),
    db: Session = Depends(get_sqlserver_db),
):
    """Tickets distintos del especialista y del periodo, dentro del rango global."""
    resultado = _consulta(tickets_manual_updates_service.obtener_drilldown_paralelos_resolutores,
                          db, filtros, usuario_id, periodo_desde, periodo_hasta,
                          pagina, tamano, ticket_busqueda, orden)
    if resultado is None:
        raise HTTPException(status_code=404, detail="Resolutor no vigente o inexistente.")
    return resultado


