from typing import Annotated as ResolverAnnotated
from app.schemas.resolutor_dashboard_schema import (
    ResolverMetrica, ResolverRendimientoHorasOut, ResolverTopHorasOut,
)
from app.services.resolutor_horas_service import validar_filtros_horas
from app.core.grupos_resolutores import MAX_GRUPOS_RESOLUTORES
from typing import Annotated
from app.services.consolidated_dashboard_cache import cached_consolidated_read
import logging
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.database.sqlserver import get_sqlserver_db
from app.schemas.consolidated_import_schema import ConsolidatedImportOut
from app.schemas.task_consolidated_schema import (
    TaskConsolidatedDashboardFilters,
    TaskConsolidatedFiltersOut,
    TaskConsolidatedKPIOut,
    TaskConsolidatedPrioridadItem,
    TaskConsolidatedPrioridadMensualItem,
    TaskConsolidatedProyectoItem,
    TaskConsolidatedTicketsOut,
    TaskConsolidatedTipoItem,
    TaskConsolidatedTopProyectosOut,
    TaskConsolidatedVolumenItem,
)
from app.schemas.resolutor_dashboard_schema import (
    ResolverRendimientoOut, ResolverTicketsPorResolutorOut,
)
from app.services import task_consolidated_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/task-consolidated", tags=["Task Consolidated"])


@router.post("/import", response_model=ConsolidatedImportOut)
def importar_task_consolidated(
    archivo: UploadFile = File(...),
    db: Session = Depends(get_sqlserver_db),
):
    try:
        if not archivo.filename or not archivo.filename.lower().endswith(".xlsx"):
            raise HTTPException(
                status_code=400,
                detail="Se requiere un archivo Excel .xlsx de Tareas Consolidadas",
            )
        return task_consolidated_service.importar(db, archivo.file, archivo.filename)
    except HTTPException:
        raise
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except ConnectionError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except Exception as error:
        logger.exception("Error inesperado al importar Tareas Consolidadas")
        raise HTTPException(
            status_code=500,
            detail="No fue posible importar el archivo de Tareas. Consulte los registros del servidor.",
        ) from error


@router.get("/filters", response_model=TaskConsolidatedFiltersOut)
def obtener_opciones_filtros(db: Session = Depends(get_sqlserver_db)):
    return cached_consolidated_read(
        db, 'task_consolidated', 'filters', None, {},
        lambda: task_consolidated_service.obtener_opciones_filtros(db),
    )


def _obtener_filtros_dashboard(
    desde: date | None = None,
    hasta: date | None = None,
    prioridad: str | None = None,
    motivo_estado: str | None = None,
    grupo_resolutor: Annotated[list[str] | None, Query(max_length=MAX_GRUPOS_RESOLUTORES)] = None,
    proyecto: str | None = None,
    periodo: str | None = Query(
        default=None,
        pattern=r"^(19|20)\d{2}-(0[1-9]|1[0-2])$",
    ),
    tipo_tarea: list[str] | None = Query(default=None),
    proyectos_excluidos: list[str] | None = Query(default=None),
    nombre_resolutor: str | None = Query(default=None, max_length=150),
    ticket_id: str | None = Query(default=None, max_length=20),
) -> TaskConsolidatedDashboardFilters:
    if desde and hasta and desde > hasta:
        raise HTTPException(status_code=422, detail="La fecha desde no puede ser posterior a hasta")

    return TaskConsolidatedDashboardFilters(
        desde=desde,
        hasta=hasta,
        prioridad=prioridad,
        motivo_estado=motivo_estado,
        grupo_resolutor=grupo_resolutor,
        proyecto=proyecto,
        periodo=periodo,
        tipo_tarea=tipo_tarea or [],
        proyectos_excluidos=proyectos_excluidos or [],
        nombre_resolutor=nombre_resolutor,
        ticket_id=ticket_id,
    )

# KPIS
@router.get("/kpis", response_model=TaskConsolidatedKPIOut)
def obtener_kpis(
    filtros: TaskConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return cached_consolidated_read(
        db, 'task_consolidated', 'kpis', filtros, {},
        lambda: task_consolidated_service.obtener_kpis(db, filtros),
    )

# Volumen Mensual de Tickets Tareas 
@router.get("/volumen-mensual", response_model=list[TaskConsolidatedVolumenItem])
def obtener_volumen_mensual(
    filtros: TaskConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return cached_consolidated_read(
        db, 'task_consolidated', 'volumen-mensual', filtros, {},
        lambda: task_consolidated_service.obtener_volumen_mensual(db, filtros),
    )

# Explorador por Proyectos
@router.get("/proyectos", response_model=list[TaskConsolidatedProyectoItem])
def obtener_proyectos(
    filtros: TaskConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return cached_consolidated_read(
        db, 'task_consolidated', 'proyectos', filtros, {},
        lambda: task_consolidated_service.obtener_proyectos(db, filtros),
    )

# Distribución por Tipo de Tareas
@router.get("/tipos", response_model=list[TaskConsolidatedTipoItem])
def obtener_tipos(
    limite: int = Query(10, ge=1, le=100),
    filtros: TaskConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return cached_consolidated_read(
        db, 'task_consolidated', 'tipos', filtros, {'limite': limite},
        lambda: task_consolidated_service.obtener_tipos(db, filtros, limite=limite),
    )

# Distribución por Prioridad
@router.get("/prioridades", response_model=list[TaskConsolidatedPrioridadItem])
def obtener_prioridades(
    filtros: TaskConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return cached_consolidated_read(
        db, 'task_consolidated', 'prioridades', filtros, {},
        lambda: task_consolidated_service.obtener_prioridades(db, filtros),
    )

# Top 10: Tickets por Proyecto y Mes
@router.get("/top-proyectos", response_model=TaskConsolidatedTopProyectosOut)
def obtener_top_proyectos(
    filtros: TaskConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return cached_consolidated_read(
        db, 'task_consolidated', 'top-proyectos', filtros, {},
        lambda: task_consolidated_service.obtener_top_proyectos(db, filtros),
    )

# N.º de Tareas por Prioridad
@router.get("/prioridad-mensual", response_model=list[TaskConsolidatedPrioridadMensualItem])
def obtener_prioridad_mensual(
    filtros: TaskConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return cached_consolidated_read(
        db, 'task_consolidated', 'prioridad-mensual', filtros, {},
        lambda: task_consolidated_service.obtener_prioridad_mensual(db, filtros),
    )

# Tabla Tickets
@router.get("/tickets", response_model=TaskConsolidatedTicketsOut)
def obtener_tickets(
    pagina: int = Query(1, ge=1),
    tamano: int = Query(10, ge=1, le=100),
    filtros: TaskConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return task_consolidated_service.obtener_tickets(
        db, filtros, pagina=pagina, tamano=tamano
    )



# PRD 06 - RESOLUTORES: tabla mensual paginada y ranking.
@router.get("/rendimiento-resolutores", response_model=ResolverRendimientoHorasOut | ResolverRendimientoOut)
def obtener_rendimiento_resolutores(
    pagina: int = Query(1, ge=1),
    tamano: int = Query(20, ge=1, le=100),
    filtros: TaskConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
    metrica: ResolverAnnotated[ResolverMetrica, Query(description="tickets: resolutor asignado y apertura/creación; horas: autor Report Times, fecha inicio de acción, segundos registrados y doble grupo.")] = "tickets",
):
    if metrica == "horas":
        validar_filtros_horas(filtros)
        return task_consolidated_service.obtener_rendimiento_resolutores(db, filtros, pagina=pagina, tamano=tamano, cache_dashboard=True, metrica="horas")
    return task_consolidated_service.obtener_rendimiento_resolutores(db, filtros, pagina=pagina, tamano=tamano, cache_dashboard=True)


@router.get("/tickets-por-resolutor", response_model=ResolverTopHorasOut | ResolverTicketsPorResolutorOut)
def obtener_tickets_por_resolutor(
    tamano: int = Query(5, ge=1, le=20),
    filtros: TaskConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
    metrica: ResolverAnnotated[ResolverMetrica, Query(description="tickets: resolutor asignado y apertura/creación; horas: autor Report Times, fecha inicio de acción, segundos registrados y doble grupo.")] = "tickets",
):
    if metrica == "horas":
        validar_filtros_horas(filtros)
        return task_consolidated_service.obtener_tickets_por_resolutor(db, filtros, limite=tamano, cache_dashboard=True, metrica="horas")
    return task_consolidated_service.obtener_tickets_por_resolutor(db, filtros, limite=tamano, cache_dashboard=True)



