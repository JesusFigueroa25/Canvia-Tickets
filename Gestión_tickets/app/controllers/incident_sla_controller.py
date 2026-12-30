from typing import Annotated as ResolverAnnotated
from app.schemas.resolutor_dashboard_schema import (
    ResolverMetrica, ResolverRendimientoHorasOut, ResolverTopHorasOut,
)
from app.services.resolutor_horas_service import validar_filtros_horas
from app.services.consolidated_dashboard_cache import cached_consolidated_read

from fastapi import (APIRouter,Depends,File,HTTPException,UploadFile,)
from sqlalchemy.orm import Session
from app.database.sqlserver import get_sqlserver_db
from app.schemas.sla_import_schema import (IncidentSLAFiltersOut, IncidentSLAInsightsOut, IncidentSLAParetoItem, IncidentSLAProyectoItem, IncidentSLAResolutorItem, IncidentSLATendenciaOut, IncidentSLATrendItem, IncidentSLAVolumenItem, SLAImportOut, IncidentSLAKPIOut)
from app.schemas.resolutor_dashboard_schema import (
    ResolverRendimientoOut, ResolverTicketsPorResolutorOut,
)
from app.services import (incident_sla_service,)
from app.schemas.sla_import_schema  import (IncidentSLADashboardFilters,IncidentSLATicketsOut)
from datetime import date
from typing import Optional
from fastapi import Query

router = APIRouter( prefix="/incident-sla",  tags=["Incident SLA"])

@router.post("/import", response_model=SLAImportOut)
def importar_incident_sla(archivo: UploadFile = File(...), db: Session = Depends(get_sqlserver_db)):
    try:
        return incident_sla_service.importar(db,archivo.file,archivo.filename)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))
    
@router.get("/filters", response_model=IncidentSLAFiltersOut)
def obtener_opciones_filtros(db: Session = Depends(get_sqlserver_db)):
    return cached_consolidated_read(
        db, 'incident_sla', 'filters', None, {},
        lambda: incident_sla_service.obtener_opciones_filtros(db),
    )


#--------------------------------------------------------------------
#Schema de Filtros del Dashboard
#--------------------------------------------------------------------
def _obtener_filtros_dashboard(
    desde: Optional[date] = None,
    hasta: Optional[date] = None,
    grupo_resolutor: Optional[str] = None,
    prioridad: Optional[str] = None,
    proyecto: Optional[str] = None,
    tipo_incidente: Optional[list[str]] = Query(default=None),
    periodo: Optional[str] = Query(
        default=None,
        pattern=r"^(19|20)\d{2}-(0[1-9]|1[0-2])$"
    ),
    proyectos_excluidos: Optional[list[str]] = Query(default=None),
    nombre_resolutor: str | None = Query(default=None, max_length=150),
    ticket_id: Optional[str] = Query(default=None, max_length=20)
) -> IncidentSLADashboardFilters:

    return IncidentSLADashboardFilters(
        desde=desde,
        hasta=hasta,
        grupo_resolutor=grupo_resolutor,
        prioridad=prioridad,
        proyecto=proyecto,
        tipo_incidente=tipo_incidente or [],
        periodo=periodo,
        proyectos_excluidos=proyectos_excluidos or [],
        nombre_resolutor=nombre_resolutor,
        ticket_id=ticket_id
    )


#KPIs
@router.get("/kpis",response_model=IncidentSLAKPIOut)
def obtener_kpis(
    filtros: IncidentSLADashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_sla', 'kpis', filtros, {},
        lambda: incident_sla_service.obtener_kpis(db=db, filtros=filtros),
    )


#Insights
@router.get("/insights",response_model=IncidentSLAInsightsOut)
def obtener_insights(
    filtros: IncidentSLADashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_sla', 'insights', filtros, {},
        lambda: incident_sla_service.obtener_insights(db=db, filtros=filtros),
    )


#--------------------------------------------------------------------
#Gráficos Principales
#--------------------------------------------------------------------

#SLA Solución: Tendencia
@router.get("/sla-solucion-tendencia",response_model=list[IncidentSLATrendItem])
def obtener_sla_solucion_tendencia(
    filtros: IncidentSLADashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_sla', 'sla-solucion-tendencia', filtros, {},
        lambda: incident_sla_service.obtener_sla_solucion_tendencia(db=db, filtros=filtros),
    )


#Volumen de Incidentes
@router.get("/volumen-incidentes",response_model=list[IncidentSLAVolumenItem])
def obtener_volumen_incidentes(
    filtros: IncidentSLADashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_sla', 'volumen-incidentes', filtros, {},
        lambda: incident_sla_service.obtener_volumen_incidentes(db=db, filtros=filtros),
    )


#--------------------------------------------------------------------
#Empresa
#--------------------------------------------------------------------

#Explorador por Proyectos
@router.get("/proyectos",response_model=list[IncidentSLAProyectoItem])
def obtener_explorador_proyectos(
    filtros: IncidentSLADashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_sla', 'proyectos', filtros, {},
        lambda: incident_sla_service.obtener_explorador_proyectos(db=db, filtros=filtros),
    )


#--------------------------------------------------------------------
#Alertas
#--------------------------------------------------------------------

#Pareto de Tipos de Incidente
@router.get("/pareto-tipos",response_model=list[IncidentSLAParetoItem])
def obtener_pareto_tipos(
    filtros: IncidentSLADashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_sla', 'pareto-tipos', filtros, {},
        lambda: incident_sla_service.obtener_pareto_tipos(db=db, filtros=filtros),
    )


#Tendencia de Incidentes    
@router.get("/tendencia-incidentes",response_model=IncidentSLATendenciaOut)
def obtener_tendencia_incidentes(
    filtros: IncidentSLADashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_sla', 'tendencia-incidentes', filtros, {},
        lambda: incident_sla_service.obtener_tendencia_incidentes(db=db, filtros=filtros),
    )


#--------------------------------------------------------------------
#Resolutores
#--------------------------------------------------------------------

#Desempeño por Resolutor
@router.get("/resolutores",response_model=list[IncidentSLAResolutorItem])
def obtener_desempeno_resolutores(
    filtros: IncidentSLADashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_sla', 'resolutores', filtros, {},
        lambda: incident_sla_service.obtener_desempeno_resolutores(db=db, filtros=filtros),
    )


# TABLA PAGINADA - DETALLE DE TICKETS INCIDENTES SLA
@router.get(
    "/tickets",
    response_model=IncidentSLATicketsOut
)
def obtener_tickets(
    pagina: int = Query(1, ge=1),
    tamano: int = Query(10, ge=1, le=100),
    filtros: IncidentSLADashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):

    return incident_sla_service.obtener_tickets(
        db,
        filtros,
        pagina=pagina,
        tamano=tamano
    )



# PRD 06 - RESOLUTORES: tabla mensual paginada y ranking.
@router.get("/rendimiento-resolutores", response_model=ResolverRendimientoHorasOut | ResolverRendimientoOut)
def obtener_rendimiento_resolutores(
    pagina: int = Query(1, ge=1),
    tamano: int = Query(20, ge=1, le=100),
    filtros: IncidentSLADashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
    metrica: ResolverAnnotated[ResolverMetrica, Query(description="tickets: resolutor asignado y apertura/creación; horas: autor Report Times, fecha inicio de acción, segundos registrados y doble grupo.")] = "tickets",
):
    if metrica == "horas":
        validar_filtros_horas(filtros)
        return incident_sla_service.obtener_rendimiento_resolutores(db, filtros, pagina=pagina, tamano=tamano, cache_dashboard=True, metrica="horas")
    return incident_sla_service.obtener_rendimiento_resolutores(db, filtros, pagina=pagina, tamano=tamano, cache_dashboard=True)


@router.get("/tickets-por-resolutor", response_model=ResolverTopHorasOut | ResolverTicketsPorResolutorOut)
def obtener_tickets_por_resolutor(
    tamano: int = Query(5, ge=1, le=20),
    filtros: IncidentSLADashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
    metrica: ResolverAnnotated[ResolverMetrica, Query(description="tickets: resolutor asignado y apertura/creación; horas: autor Report Times, fecha inicio de acción, segundos registrados y doble grupo.")] = "tickets",
):
    if metrica == "horas":
        validar_filtros_horas(filtros)
        return incident_sla_service.obtener_tickets_por_resolutor(db, filtros, limite=tamano, cache_dashboard=True, metrica="horas")
    return incident_sla_service.obtener_tickets_por_resolutor(db, filtros, limite=tamano, cache_dashboard=True)


