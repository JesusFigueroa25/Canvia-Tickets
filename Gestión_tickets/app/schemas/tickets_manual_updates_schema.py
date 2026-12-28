from pydantic import BaseModel, Field
from datetime import date, datetime
from typing import Literal

class TicketsManualUpdatesImportOut(BaseModel):
    tipo: str = "tickets_manual_updates"
    tabla_staging: str = "stg_tickets_manual_updates"
    tabla_destino: str = "tickets_manual_updates"
    lote_id: str
    filas_excel: int = Field(ge=0)
    filas_procesadas: int = Field(ge=0)
    filas_staging: int = Field(ge=0)
    duplicados: int = Field(ge=0)
    nuevos: int = Field(ge=0)
    modificados: int = Field(default=0, ge=0)
    sin_cambios: int = Field(ge=0)
    tickets_distintos: int = Field(ge=0)
    filas_ticket_repetido: int = Field(ge=0)
    mensaje: str

TipoTicketParalelo = Literal["Incident", "Service Request", "Task Ticket"]

class TicketsParallelFilters(BaseModel):
    desde: date | None = None
    hasta: date | None = None
    grupo_resolutor: str | None = "BASE DE DATOS Y EBS"
    prioridad: str | None = None
    motivo: str | None = None
    proyectos: list[str] = Field(default_factory=list)
    todos_proyectos: bool = False
    ticket_type: TipoTicketParalelo | None = None
    incluir_tareas: bool = True


class TicketsParallelFiltersOut(BaseModel):
    fecha_min: date | None = None
    fecha_max: date | None = None
    grupos_resolutores: list[str]
    prioridades: list[str]
    motivos: list[str]
    proyectos: list[str]
    tipos_ticket: list[TipoTicketParalelo]


class TicketsParallelKPIOut(BaseModel):
    total_tickets_paralelos: int
    total_resolutores: int
    total_proyectos: int
    acciones_originales: int = 0
    tickets_evaluados: int = 0
    tickets_paralelos: int = 0
    coincidencias: int = 0
    periodos_unicos: int = 0
    segundos_minimo: int = 0
    segundos_maximo: int = 0
    segundos_totales: int = 0
    max_simultaneos: int = 0
    resolutores_evaluados: int = 0
    resolutores_con_paralelismo: int = 0
    horas_simultaneidad: float = 0
    porcentaje_paralelismo: float = 0


class TicketsParallelMonthlyItem(BaseModel):
    periodo: str
    incidentes_evaluados: int
    incidentes_paralelos: int
    requerimientos_evaluados: int
    requerimientos_paralelos: int
    tareas_evaluadas: int = 0
    tareas_paralelas: int = 0
    total_evaluados: int = 0
    total_paralelos: int = 0
    segundos_totales: int = 0
    horas_simultaneidad: float = 0


class TicketsParallelCountItem(BaseModel):
    periodo: str
    incidentes_paralelos: int
    requerimientos_paralelos: int
    total_paralelos: int
    tareas_paralelas: int = 0


class TicketsParallelResolverItem(TicketsParallelCountItem):
    resolutor: str


class TicketsParallelProjectItem(TicketsParallelCountItem):
    proyecto: str
    alp: str | None = None


class TicketsParallelTicketItem(BaseModel):
    ticket_id: str
    ticket_type: TipoTicketParalelo
    resolutor: str
    usuario_id: int | None = None
    resolutor_padre: str | None = None
    origen_atencion: Literal["Directa", "Mediante tareas", "Mixta"] | None = None
    cantidad_tareas_paralelas: int | None = Field(default=None, ge=0)
    proyecto: str | None = None
    alp: str | None = None
    prioridad: str | None = None
    motivo: str | None = None
    descripcion: str | None = None
    fuente_metadatos: str
    otros_tickets_paralelos: int
    maximo_tickets_simultaneos: int
    coincidencias: int
    primera_coincidencia: datetime
    ultima_coincidencia: datetime
    segundos_coincidencia_total: int = Field(
        default=0, ge=0,
        description="Unión de los intervalos de coincidencia del ticket sin duplicar segundos",
    )


class TicketsParallelTicketsOut(BaseModel):
    items: list[TicketsParallelTicketItem]
    total: int
    pagina: int
    tamano: int


class TicketsParallelEvidenceItem(BaseModel):
    rol: Literal["Seleccionado", "Relacionado"]
    ticket_padre: str
    ticket_origen: str
    tipo_origen: str
    report_time_id: int
    resolutor_original: str
    grupo_resolutor: str | None = None
    inicio_original: datetime
    fin_original: datetime
    estado_origen: str | None = None
    motivo_origen: str | None = None
    descripcion_origen: str | None = None


class TicketsParallelDetailItem(BaseModel):
    ticket_relacionado: str
    tipo_relacionado: TipoTicketParalelo
    resolutor_padre_relacionado: str | None = None
    proyecto_relacionado: str | None = None
    alp_relacionado: str | None = None
    prioridad_relacionada: str | None = None
    motivo_relacionado: str | None = None
    descripcion_relacionada: str | None = None
    fuente_metadatos: str
    resolutor: str
    inicio_paralelo: datetime
    fin_paralelo: datetime
    segundos_paralelo: int
    minutos_paralelo: float
    evidencia: list[TicketsParallelEvidenceItem]


class TicketsParallelDetailOut(BaseModel):
    ticket: TicketsParallelTicketItem
    coincidencias: list[TicketsParallelDetailItem]


class TicketsParallelResolverPage(BaseModel):
    items: list[TicketsParallelResolverItem]
    total: int = Field(ge=0, description="Número de resolutores distintos")
    pagina: int = Field(ge=1)
    tamano: int = Field(ge=1)


class TicketsParallelProjectPage(BaseModel):
    items: list[TicketsParallelProjectItem]
    total: int = Field(ge=0, description="Número de proyectos distintos")
    pagina: int = Field(ge=1)
    tamano: int = Field(ge=1)




class TicketsParallelResolverDurationItem(BaseModel):
    resolutor: str
    usuario_id: int | None = None
    tickets_distintos: int = Field(ge=0)
    coincidencias: int = Field(ge=0, description='Parejas no dirigidas e intervalos de cruce distintos')
    periodos_unicos: int = Field(ge=0)
    segundos_minimo: int = Field(ge=0)
    segundos_maximo: int = Field(ge=0)
    segundos_totales: int = Field(ge=0)
    primera_coincidencia: datetime
    ultima_coincidencia: datetime


class TicketsParallelResolverDurationPage(BaseModel):
    items: list[TicketsParallelResolverDurationItem]
    total: int = Field(ge=0)
    pagina: int = Field(ge=1)
    tamano: int = Field(ge=1)




# Fase 2.3: contratos nuevos. Los DTO existentes conservan sus campos.
VistaReporteParalelo = Literal["semanal", "mensual"]
OrdenReporteParalelo = Literal["tickets", "segundos", "resolutor"]
DireccionReporteParalelo = Literal["asc", "desc"]
OrdenDrilldownParalelo = Literal["tiempo", "ticket", "coincidencias"]


class TicketsParallelReportMetrics(BaseModel):
    acciones_originales: int = Field(ge=0)
    tickets_evaluados: int = Field(ge=0)
    tickets_paralelos: int = Field(ge=0)
    incidentes_paralelos: int = Field(ge=0)
    requerimientos_paralelos: int = Field(ge=0)
    tareas_paralelas: int = Field(ge=0)
    coincidencias: int = Field(ge=0)
    periodos_unicos: int = Field(ge=0)
    segundos_minimo: int = Field(ge=0)
    segundos_maximo: int = Field(ge=0)
    segundos_totales: int = Field(ge=0)
    horas_simultaneidad: float = Field(ge=0)
    max_simultaneos: int = Field(ge=0)
    resolutores_evaluados: int = Field(ge=0)
    resolutores_con_paralelismo: int = Field(ge=0)
    porcentaje_paralelismo: float = Field(ge=0, le=100)


class TicketsParallelReportPeriod(BaseModel):
    periodo: str
    desde: date | None = None
    hasta: date | None = None
    en_rango: bool
    dia_semana: int | None = Field(default=None, ge=1, le=7)


class TicketsParallelReportWeek(TicketsParallelReportPeriod):
    lunes: date
    metricas: TicketsParallelReportMetrics


class TicketsParallelReportCell(BaseModel):
    periodo: str
    metricas: TicketsParallelReportMetrics


class TicketsParallelReportRow(BaseModel):
    usuario_id: int = Field(gt=0)
    resolutor: str
    celdas: list[TicketsParallelReportCell]
    total: TicketsParallelReportMetrics


class TicketsParallelReportOut(BaseModel):
    vista: VistaReporteParalelo
    desde: date | None
    hasta: date | None
    semana: date | None
    semanas: list[TicketsParallelReportWeek]
    periodo_visible_desde: date | None
    periodo_visible_hasta: date | None
    periodos: list[TicketsParallelReportPeriod]
    items: list[TicketsParallelReportRow]
    totales_periodos: list[TicketsParallelReportCell]
    total_general: TicketsParallelReportMetrics
    total_rango: TicketsParallelReportMetrics
    total: int = Field(ge=0, description="Resolutores con paralelismo en la vista visible")
    pagina: int = Field(ge=1)
    tamano: int = Field(ge=1, le=100)


class TicketsParallelDrilldownTicket(BaseModel):
    ticket_id: str
    ticket_type: TipoTicketParalelo
    usuario_id: int = Field(gt=0)
    resolutor: str
    proyecto: str | None = None
    alp: str | None = None
    prioridad: str | None = None
    estado: str | None = None
    motivo: str | None = None
    descripcion: str | None = None
    fuente_metadatos: str
    otros_tickets_paralelos: int = Field(ge=0)
    maximo_tickets_simultaneos: int = Field(ge=0)
    coincidencias: int = Field(ge=0)
    primera_coincidencia: datetime
    ultima_coincidencia: datetime
    segundos_coincidencia_total: int = Field(ge=0)
    acciones_originales: int = Field(ge=0)


class TicketsParallelDrilldownOut(BaseModel):
    usuario_id: int = Field(gt=0)
    resolutor: str
    desde: date
    hasta: date
    periodo_desde: date
    periodo_hasta: date
    metricas: TicketsParallelReportMetrics
    items: list[TicketsParallelDrilldownTicket]
    total: int = Field(ge=0, description="Tickets que coinciden con el buscador, antes de paginar")
    pagina: int = Field(ge=1)
    tamano: int = Field(ge=1, le=100)


class TicketsParallelOriginalAction(BaseModel):
    report_time_id: int = Field(gt=0)
    ticket_id: str
    ticket_type: TipoTicketParalelo
    usuario_id: int = Field(gt=0)
    resolutor_original: str
    grupo_resolutor: str | None = None
    inicio_original: datetime
    fin_original: datetime
    inicio_periodo: datetime
    fin_periodo: datetime
    segundos_originales: int = Field(ge=0)
    segundos_en_periodo: int = Field(ge=0)
    segundos_coincidencia: int = Field(ge=0)
    estado: str | None = None
    motivo: str | None = None
    proyecto: str | None = None
    prioridad: str | None = None
    descripcion: str | None = None


class TicketsParallelDetailContextOut(TicketsParallelDetailOut):
    """Ampliación optativa; sin periodo se conserva el JSON de Fase 2.2."""
    periodo_desde: date | None = None
    periodo_hasta: date | None = None
    acciones_originales: list[TicketsParallelOriginalAction] | None = None
