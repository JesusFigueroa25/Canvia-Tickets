from typing import Annotated as ResolverAnnotated
from app.schemas.resolutor_dashboard_schema import (
    ResolverMetrica, ResolverRendimientoHorasOut, ResolverTopHorasOut,
)
from app.services.resolutor_horas_service import validar_filtros_horas
from app.core.grupos_resolutores import MAX_GRUPOS_RESOLUTORES
from typing import Annotated
from app.services.consolidated_dashboard_cache import cached_consolidated_read
from datetime import date
from fastapi import (APIRouter,Depends,File,HTTPException, Query,UploadFile,)
from sqlalchemy.orm import Session
from app.database.sqlserver import get_sqlserver_db
from app.schemas.consolidated_import_schema import (ConsolidatedImportOut, IncidentConsolidatedConclusionesOut, IncidentConsolidatedDetalleEventosOut, IncidentConsolidatedDistribucionAjustadaOut, IncidentConsolidatedExploradorDescripcionesOut, IncidentConsolidatedFiltersOut, IncidentConsolidatedIncidentesPorcentajesOut, IncidentConsolidatedKPIOut, IncidentConsolidatedPrincipalesHallazgosOut, IncidentConsolidatedPrioridadItem, IncidentConsolidatedPrioridadMensualItem, IncidentConsolidatedProyectoItem, IncidentConsolidatedRendimientoOut, IncidentConsolidatedTicketsPorResolutorOut, IncidentConsolidatedTipoItem, IncidentConsolidatedTopDescripcionProyectoOut, IncidentConsolidatedTopDetallesOut, IncidentConsolidatedTopProyectosOut, IncidentConsolidatedVolumenItem,)
from app.schemas.consolidated_import_schema import (IncidentConsolidatedDashboardFilters, IncidentConsolidatedTicketsOut)
from app.services import (incident_consolidated_service,)
from app.services.incident_analysis_ai_service import generar_analisis_ejecutivo_ia
from app.schemas.consolidated_import_schema import IncidentConsolidatedAnalisisEjecutivoIAOut
from app.schemas.consolidated_import_schema import (
    IncidentConsolidatedAtribucionOut, IncidentConsolidatedTopServidoresOut, IncidentConsolidatedAnalisisCausasOut
)

from app.schemas.incident_report_ai_schema import (
    ReporteEjecutivoIAIn,
    ReporteEjecutivoIAOut,
    SolicitudR02,
    SolicitudR03,
    SolicitudR04,
)

from app.services import incident_report_ai_service as reportes_ia

    
router = APIRouter(prefix="/incident-consolidated", tags=["Incident Consolidated"])


@router.post("/import", response_model=ConsolidatedImportOut)
def importar_incident_consolidated(archivo: UploadFile = File(...), db: Session = Depends(get_sqlserver_db)):
    try:
        return incident_consolidated_service.importar(db, archivo.file, archivo.filename)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error))


@router.get("/filters",response_model=IncidentConsolidatedFiltersOut)
def obtener_opciones_filtros(db: Session = Depends(get_sqlserver_db)):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_opciones_filtros', None,
        {},
        lambda: incident_consolidated_service.obtener_opciones_filtros(db),
    )


#--------------------------------------------------------------------
#Schema de Filtros del Dashboard
#--------------------------------------------------------------------

def _obtener_filtros_dashboard(
    desde: date | None = None,
    hasta: date | None = None,
    prioridad: str | None = None,
    motivo_estado: str | None = None,
    motivo_resolucion: str | None = None,
    grupo_resolutor: Annotated[list[str] | None, Query(max_length=MAX_GRUPOS_RESOLUTORES)] = None,
    proyecto: str | None = None,
    nombre_resolutor: str | None = None,
    descripcion: str | None = None,
    periodo: str | None = Query(default=None, pattern=r"^(19|20)\d{2}-(0[1-9]|1[0-2])$"),
    tipo_incidente: list[str] | None = Query(default=None),
    detalle_id: str | None = Query(default=None, max_length=20),
    proyectos_excluidos: list[str] | None = Query(default=None),
    ticket_id: str | None = Query(default=None, max_length=20)
) -> IncidentConsolidatedDashboardFilters:

    return IncidentConsolidatedDashboardFilters(
        desde=desde,
        hasta=hasta,
        prioridad=prioridad,
        motivo_estado=motivo_estado,
        motivo_resolucion=motivo_resolucion,
        grupo_resolutor=grupo_resolutor,
        proyecto=proyecto,
        nombre_resolutor=nombre_resolutor,
        descripcion=descripcion,
        periodo=periodo,
        tipo_incidente=tipo_incidente or [],
        detalle_id=detalle_id,
        proyectos_excluidos=proyectos_excluidos or [],
        ticket_id=ticket_id
    )



#KPIs

@router.get("/kpis",response_model=IncidentConsolidatedKPIOut)
def obtener_kpis(
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_kpis', filtros,
        {},
        lambda: incident_consolidated_service.obtener_kpis(db, filtros),
    )


#--------------------------------------------------------------------
#Gráficos Principales
#--------------------------------------------------------------------

#Nro Incidentes por Mes
@router.get("/volumen-mensual",response_model=list[IncidentConsolidatedVolumenItem])
def obtener_volumen_mensual(
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_volumen_mensual', filtros,
        {},
        lambda: incident_consolidated_service.obtener_volumen_mensual(db, filtros),
    )


#Distribución por Tipo de Incidente
@router.get("/tipos",response_model=list[IncidentConsolidatedTipoItem])
def obtener_tipos(
    limite: int = Query(10, ge=1, le=100),
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_tipos', filtros,
        {'limite': limite},
        lambda: incident_consolidated_service.obtener_tipos(db, filtros, limite=limite),
    )


#--------------------------------------------------------------------
#Resolutor
#--------------------------------------------------------------------

#Rendimiento por Resolutor
@router.get("/rendimiento-resolutores",response_model=ResolverRendimientoHorasOut | IncidentConsolidatedRendimientoOut)
def obtener_rendimiento_resolutores(
    pagina: int = Query(1,ge=1),
    tamano: int = Query(20,ge=1,le=100),
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
    metrica: ResolverAnnotated[ResolverMetrica, Query(description="tickets: resolutor asignado y apertura/creación; horas: autor Report Times, fecha inicio de acción, segundos registrados y doble grupo.")] = "tickets",
):
    if metrica == "horas":
        validar_filtros_horas(filtros)
        return incident_consolidated_service.obtener_rendimiento_resolutores(db, filtros, pagina=pagina, tamano=tamano, cache_dashboard=True, metrica="horas")
    return incident_consolidated_service.obtener_rendimiento_resolutores(db, filtros, pagina=pagina, tamano=tamano, cache_dashboard=True)


#Número de Tickets por Resolutor
@router.get("/tickets-por-resolutor",response_model=ResolverTopHorasOut | IncidentConsolidatedTicketsPorResolutorOut)
def obtener_tickets_por_resolutor(
    tamano: int = Query(5, ge=1, le=20),
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
    metrica: ResolverAnnotated[ResolverMetrica, Query(description="tickets: resolutor asignado y apertura/creación; horas: autor Report Times, fecha inicio de acción, segundos registrados y doble grupo.")] = "tickets",
):
    if metrica == "horas":
        validar_filtros_horas(filtros)
        return incident_consolidated_service.obtener_tickets_por_resolutor(db, filtros, limite=tamano, cache_dashboard=True, metrica="horas")
    return incident_consolidated_service.obtener_tickets_por_resolutor(db, filtros, limite=tamano, cache_dashboard=True)


#--------------------------------------------------------------------
#Empresa
#--------------------------------------------------------------------

#Explorador por Proyectos
@router.get("/proyectos",response_model=list[IncidentConsolidatedProyectoItem])
def obtener_proyectos(
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_proyectos', filtros,
        {},
        lambda: incident_consolidated_service.obtener_proyectos(db, filtros),
    )


#Top 10: Tickets por Proyecto y Mes
@router.get("/top-proyectos",response_model=IncidentConsolidatedTopProyectosOut)
def obtener_top_proyectos(
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_top_proyectos', filtros,
        {},
        lambda: incident_consolidated_service.obtener_top_proyectos(db, filtros),
    )


#N.º de Incidencias por Prioridad
@router.get("/prioridad-mensual",response_model=list[IncidentConsolidatedPrioridadMensualItem])
def obtener_prioridad_mensual(
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_prioridad_mensual', filtros,
        {},
        lambda: incident_consolidated_service.obtener_prioridad_mensual(db, filtros),
    )


#--------------------------------------------------------------------
#Alertas
#--------------------------------------------------------------------

#Explorador por Descripciones x Mes
@router.get("/explorador-descripciones",response_model=IncidentConsolidatedExploradorDescripcionesOut)
def obtener_explorador_descripciones(
    buscar: str | None = None,
    pagina: int = Query(1,ge=1),
    tamano: int = Query(10,ge=1,le=100),
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_explorador_descripciones', filtros,
        {'buscar': buscar, 'pagina': pagina, 'tamano': tamano},
        lambda: incident_consolidated_service.obtener_explorador_descripciones(db, filtros, pagina=pagina, tamano=tamano, buscar=buscar),
    )


#Tabla Detalle de Eventos Técnicos
@router.get("/detalle-eventos-tecnicos",response_model=IncidentConsolidatedDetalleEventosOut)
def obtener_detalle_eventos_tecnicos(
    buscar: str | None = None,
    pagina: int = Query(1,ge=1),
    tamano: int = Query(10,ge=1,le=100),
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_detalle_eventos_tecnicos', filtros,
        {'buscar': buscar, 'pagina': pagina, 'tamano': tamano},
        lambda: incident_consolidated_service.obtener_detalle_eventos_tecnicos(db, filtros, pagina=pagina, tamano=tamano, buscar=buscar),
    )


#N.º de Incidentes x Porcentajes
@router.get("/incidentes-porcentajes",response_model=IncidentConsolidatedIncidentesPorcentajesOut)
def obtener_incidentes_porcentajes(
    limite: int = Query(20,ge=1,le=100),
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_incidentes_porcentajes', filtros,
        {'limite': limite},
        lambda: incident_consolidated_service.obtener_incidentes_porcentajes(db, filtros, limite=limite),
    )


#--------------------------------------------------------------------
#Detalle Alertas
#--------------------------------------------------------------------

#Distribución por Prioridad
@router.get("/prioridades",response_model=list[IncidentConsolidatedPrioridadItem])
def obtener_prioridades(
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_prioridades', filtros,
        {},
        lambda: incident_consolidated_service.obtener_prioridades(db, filtros),
    )


#TOP 10 Tickets por Descripción y Proyecto
@router.get("/top-descripciones-proyectos",response_model=IncidentConsolidatedTopDescripcionProyectoOut)
def obtener_top_descripciones_proyectos(
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_top_descripciones_proyectos', filtros,
        {},
        lambda: incident_consolidated_service.obtener_top_descripciones_proyectos(db, filtros),
    )


#Top 10 Tickets por Detalle
@router.get("/top-detalles",response_model=IncidentConsolidatedTopDetallesOut)
def obtener_top_detalles(
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_top_detalles', filtros,
        {},
        lambda: incident_consolidated_service.obtener_top_detalles(db, filtros),
    )


# TABLA PAGINADA - DETALLE DE TICKETS
@router.get("/tickets",response_model=IncidentConsolidatedTicketsOut)
def obtener_tickets(
    pagina: int = Query(1, ge=1),
    tamano: int = Query(10, ge=1, le=100),
    filtros: IncidentConsolidatedDashboardFilters = Depends(_obtener_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db)
):

    return incident_consolidated_service.obtener_tickets(
        db,
        filtros,
        pagina=pagina,
        tamano=tamano
    )



# ANÁLISIS DE INCIDENTES
# DISTRIBUCIÓN POR ATRIBUCIÓN ORIGINAL
@router.get("/atribucion-incidentes", response_model=IncidentConsolidatedAtribucionOut)
def obtener_atribucion_incidentes(
    filtros: IncidentConsolidatedDashboardFilters = Depends(
        _obtener_filtros_dashboard
    ),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_atribucion_incidentes', filtros,
        {},
        lambda: incident_consolidated_service.obtener_atribucion_incidentes(db, filtros),
    )


# ANÁLISIS DE INCIDENTES
# TOP DE SERVIDORES CON MÁS INCIDENTES
@router.get("/top-servidores", response_model=IncidentConsolidatedTopServidoresOut)
def obtener_top_servidores(
    limite: int = Query(10, ge=1, le=50),
    filtros: IncidentConsolidatedDashboardFilters = Depends(
        _obtener_filtros_dashboard
    ),
    db: Session = Depends(get_sqlserver_db)
):
    return incident_consolidated_service.obtener_top_servidores(
        db=db,
        filtros=filtros,
        limite=limite
    )



# ANÁLISIS DE INCIDENTES
# ANÁLISIS DE LAS CAUSAS DE LOS INCIDENTES
@router.get("/analisis-causas", response_model=IncidentConsolidatedAnalisisCausasOut)
def obtener_analisis_causas(
    filtros: IncidentConsolidatedDashboardFilters = Depends(
        _obtener_filtros_dashboard
    ),
    db: Session = Depends(get_sqlserver_db)
):
    return incident_consolidated_service.obtener_analisis_causas(
        db=db,
        filtros=filtros
    )


# ANALISIS DE INCIDENTES
# DISTRIBUCION AJUSTADA POR ANALISIS DE CAUSA
@router.get(
    "/distribucion-ajustada-causas",
    response_model=IncidentConsolidatedDistribucionAjustadaOut
)
def obtener_distribucion_ajustada_causas(
    filtros: IncidentConsolidatedDashboardFilters = Depends(
        _obtener_filtros_dashboard
    ),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_distribucion_ajustada_causas', filtros,
        {},
        lambda: incident_consolidated_service.obtener_distribucion_ajustada_causas(db=db, filtros=filtros),
    )


 
# ANALISIS DE INCIDENTES - PRINCIPALES HALLAZGOS
@router.get("/principales-hallazgos",response_model=IncidentConsolidatedPrincipalesHallazgosOut)
def obtener_principales_hallazgos(
    incluir_servidores: bool = Query(False),
    filtros: IncidentConsolidatedDashboardFilters = Depends(
        _obtener_filtros_dashboard
    ),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_principales_hallazgos', filtros,
        {'incluir_servidores': incluir_servidores},
        lambda: incident_consolidated_service.obtener_principales_hallazgos(db=db, filtros=filtros, incluir_servidores=incluir_servidores),
    )



# ANALISIS DE INCIDENTES - CONCLUSIONES
@router.get(
    "/conclusiones",
    response_model=IncidentConsolidatedConclusionesOut
)
def obtener_conclusiones(
    incluir_servidores: bool = Query(False),
    filtros: IncidentConsolidatedDashboardFilters = Depends(
        _obtener_filtros_dashboard
    ),
    db: Session = Depends(get_sqlserver_db)
):
    return cached_consolidated_read(
        db, 'incident_consolidated', 'obtener_conclusiones', filtros,
        {'incluir_servidores': incluir_servidores},
        lambda: incident_consolidated_service.obtener_conclusiones(db=db, filtros=filtros, incluir_servidores=incluir_servidores),
    )


# ANÁLISIS DE INCIDENTES - INFORME EJECUTIVO INTERPRETADO POR IA
# Solicitud explícita para controlar coste y frecuencia de llamadas al modelo.
@router.post(
    "/analisis-ejecutivo-ia",
    response_model=IncidentConsolidatedAnalisisEjecutivoIAOut
)
def generar_analisis_ejecutivo_incidentes_ia(
    filtros: IncidentConsolidatedDashboardFilters,
    incluir_servidores: bool = Query(False),
    db: Session = Depends(get_sqlserver_db)
):
    if filtros.desde and filtros.hasta and filtros.desde > filtros.hasta:
        raise HTTPException(
            status_code=422,
            detail="La fecha 'desde' no puede ser posterior a 'hasta'."
        )
    return generar_analisis_ejecutivo_ia(
        db=db,
        filtros=filtros,
        incluir_servidores=incluir_servidores
    )

# FASE 1 - IA CONTEXTUAL DE INCIDENTES CONSOLIDADOS
# No altera los endpoints existentes ni ejecuta acciones sobre SQL Server.
from app.schemas.incident_consolidated_ai_schema import (
    DiagnosticoTendenciasIAIn,
    DiagnosticoTendenciasIAOut,
    MitigacionAlertasIAIn,
    MitigacionAlertasIAOut,
)
from app.services import incident_consolidated_ai_service
from fastapi.responses import JSONResponse


class _UTF8JSONResponse(JSONResponse):
    """PowerShell 5.1 interpreta correctamente los acentos sin heurísticas."""
    media_type = "application/json; charset=utf-8"


@router.post(
    "/ia/diagnostico-tendencias",
    response_model=DiagnosticoTendenciasIAOut,
    response_class=_UTF8JSONResponse,
)
def diagnostico_tendencias_ia(
    solicitud: DiagnosticoTendenciasIAIn,
    db: Session = Depends(get_sqlserver_db),
):
    """Comparación de dos meses completos, por proyecto, tipo y descripción."""
    try:
        return incident_consolidated_ai_service.diagnosticar_tendencias(db, solicitud)
    except incident_consolidated_ai_service.IAObligatoriaNoDisponible as exc:
        # No presentar hipótesis ni planes por reglas como si fueran del modelo.
        raise HTTPException(
            status_code=503,
            detail={"codigo": "IA_OBLIGATORIA_NO_DISPONIBLE", "motivo": exc.codigo},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "/ia/mitigacion-alertas",
    response_model=MitigacionAlertasIAOut,
    response_class=_UTF8JSONResponse,
)
def mitigacion_alertas_ia(
    solicitud: MitigacionAlertasIAIn,
    db: Session = Depends(get_sqlserver_db),
):
    """Acciones de revisión para descripciones recurrentes; sin remediar automáticamente."""
    try:
        return incident_consolidated_ai_service.mitigar_alertas(db, solicitud)
    except incident_consolidated_ai_service.IAObligatoriaNoDisponible as exc:
        # No presentar hipótesis ni planes por reglas como si fueran del modelo.
        raise HTTPException(
            status_code=503,
            detail={"codigo": "IA_OBLIGATORIA_NO_DISPONIBLE", "motivo": exc.codigo},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

# IA - REPORTES DESCARGABLES DE INCIDENTES CONSOLIDADOS

@router.post('/ia/reportes-ejecutivos/r01', response_model=ReporteEjecutivoIAOut, response_class=_UTF8JSONResponse)
def generar_reporte_ejecutivo_ia(solicitud: ReporteEjecutivoIAIn, db: Session = Depends(get_sqlserver_db)):
    try:
        return reportes_ia.generar_reporte_ejecutivo_ia(db, solicitud)
    except reportes_ia.ReporteInvalido as exc:
        raise HTTPException(status_code=422, detail={'codigo': str(exc)}) from None
    except reportes_ia.ReporteDesactualizado as exc:
        raise HTTPException(status_code=409, detail={'codigo': str(exc)}) from None
    except reportes_ia.ReporteIANoDisponible as exc:
        raise HTTPException(status_code=503, detail={'codigo': 'REPORTE_IA_NO_DISPONIBLE',
                                                   'motivo': str(exc)}) from None


# R02 - Análisis de Tickets por Proyecto
@router.post(
    "/ia/reportes-ejecutivos/r02",
    response_model=ReporteEjecutivoIAOut,
    response_class=_UTF8JSONResponse,
)
def generar_reporte_proyectos_ia(
    solicitud: SolicitudR02,
    db: Session = Depends(get_sqlserver_db),
):
    return generar_reporte_ejecutivo_ia(
        solicitud=solicitud,
        db=db,
    )


# R03 - Tickets por Mes - Proyecto Seleccionado
@router.post(
    "/ia/reportes-ejecutivos/r03",
    response_model=ReporteEjecutivoIAOut,
    response_class=_UTF8JSONResponse,
)
def generar_reporte_proyecto_mensual_ia(
    solicitud: SolicitudR03,
    db: Session = Depends(get_sqlserver_db),
):
    return generar_reporte_ejecutivo_ia(
        solicitud=solicitud,
        db=db,
    )


# R04 - Análisis de las Alertas Recurrentes
@router.post(
    "/ia/reportes-ejecutivos/r04",
    response_model=ReporteEjecutivoIAOut,
    response_class=_UTF8JSONResponse,
)
def generar_reporte_alertas_recurrentes_ia(
    solicitud: SolicitudR04,
    db: Session = Depends(get_sqlserver_db),
):
    return generar_reporte_ejecutivo_ia(
        solicitud=solicitud,
        db=db,
    )


