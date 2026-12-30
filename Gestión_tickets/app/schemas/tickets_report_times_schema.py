from typing import Annotated, Literal
from pydantic import BaseModel, Field
from datetime import date


class TicketsReportTimesImportOut(BaseModel):
    tipo: Literal["tickets_report_times"] = "tickets_report_times"
    tabla_staging: Literal["stg_tickets_report_times"] = "stg_tickets_report_times"
    tabla_destino: Literal["tickets_report_times"] = "tickets_report_times"
    lote_id: str
    filas_excel: int = Field(ge=0)
    filas_procesadas: int = Field(ge=0)
    filas_staging: int = Field(ge=0)
    filas_rechazadas: int = Field(default=0, ge=0)
    nuevos: int = Field(ge=0, description="Acciones nuevas")
    modificados: int = Field(ge=0, description="Acciones modificadas")
    sin_cambios: int = Field(ge=0, description="Acciones sin cambios")
    tickets_distintos: int = Field(ge=0)
    total_acciones: int = Field(ge=0, description="Acciones acumuladas en tabla oficial")
    mensaje: str



class TicketsReportTimesDashboardFilters(BaseModel):
    desde: date | None = None
    hasta: date | None = None
    grupo_resolutor: str | None = "BASE DE DATOS Y EBS"
    periodo: str | None = Field(default=None, pattern=r"^(19|20)\d{2}-(0[1-9]|1[0-2])$")
    # None o []: ocho proyectos predeterminados en tablas y gráficos.
    # Con todos_proyectos=True: sin filtro por proyecto.
    proyectos: list[str] = Field(default_factory=list)
    todos_proyectos: bool = False


class TicketsReportTimesFiltersOut(BaseModel):
    fecha_min: date | None = None
    fecha_max: date | None = None
    grupos_resolutores: list[str]
    proyectos: list[str]
    proyectos_predeterminados: list[str]


class TicketsReportTimesKPIOut(BaseModel):
    total_tickets: int
    total_proyectos: int

    horas_totales: float
    segundos_totales: float
    total_resolutores: int

    promedio_horas: float
    promedio_segundos: float
    promedio_tickets: float

    # Compatibilidad temporal
    alta_criticidad: int
    porcentaje_alta_criticidad: float


class TicketsReportTimesVolumenItem(BaseModel):
    anio: int
    mes: int
    periodo: str
    tickets: int
    acciones: int
    horas_totales: float
    segundos_totales: float


class TicketsReportTimesResumen(BaseModel):
    tickets_distintos: int
    acciones: int
    horas_totales: float
    segundos_totales: float
    proyectos_distintos: int
    resolutores_distintos: int


class TicketsReportTimesResolverItem(BaseModel):
    anio: int
    mes: int
    periodo: str
    resolutor: str
    tickets: int
    acciones: int
    horas_totales: float
    segundos_totales: float


class TicketsReportTimesProjectItem(BaseModel):
    anio: int
    mes: int
    periodo: str
    proyecto: str
    tickets: int
    acciones: int
    resolutores_distintos: int
    horas_totales: float
    segundos_totales: float


class TicketsReportTimesResolverTablaOut(BaseModel):
    resumen: TicketsReportTimesResumen
    items: list[TicketsReportTimesResolverItem]
    total: int
    pagina: int
    tamano: int
    total_paginas: int


class TicketsReportTimesProjectTablaOut(BaseModel):
    resumen: TicketsReportTimesResumen
    items: list[TicketsReportTimesProjectItem]
    total: int
    pagina: int
    tamano: int
    total_paginas: int


class TicketsReportTimesResolverMatrizOut(BaseModel):
    resumen: TicketsReportTimesResumen
    items: list[TicketsReportTimesResolverItem]
    total: int


class TicketsReportTimesProjectMatrizOut(BaseModel):
    resumen: TicketsReportTimesResumen
    items: list[TicketsReportTimesProjectItem]
    total: int


class TicketsReportTimesGraficoPunto(BaseModel):
    periodo: str
    horas: float
    segundos: float


class TicketsReportTimesGraficoSerie(BaseModel):
    nombre: str
    horas_totales: float
    segundos_totales: float
    mensual: list[TicketsReportTimesGraficoPunto]


class TicketsReportTimesGraficoOut(BaseModel):
    periodos: list[str]
    series: list[TicketsReportTimesGraficoSerie]
    limite: int


# Explorador individual de las acciones de informes mensuales.
from datetime import datetime


class TicketsReportTimesExploradorAccion(BaseModel):
    Report_Time_ID: int
    Ticket_ID: str
    Ticket_type: str | None = None
    Fecha_Creacion: datetime
    Proyecto: str | None = None
    Grupo_Resolutor: str | None = None
    Nombre_Resolutor: str | None = None
    Categorizacion_Nivel_3: str | None = None
    Prioridad: str | None = None
    Descripcion: str | None = None
    Estado: str | None = None
    Motivo: str | None = None
    Action_Start_Date: datetime
    Action_End_Date: datetime | None = None
    Segundos: float
    Minutos: float | None = None
    Horas: float


class TicketsReportTimesExploradorTicket(BaseModel):
    Ticket_ID: str
    Ticket_type: str | None = None
    Proyecto: str | None = None
    Nombre_Resolutor: str | None = None
    Prioridad: str | None = None
    Estado: str | None = None
    primera_intervencion: datetime
    ultima_intervencion: datetime | None = None
    inicio_ultimo_registro: datetime
    acciones_total: int = Field(ge=0)
    segundos_totales: float
    horas_totales: float
    intervenciones: list[TicketsReportTimesExploradorAccion]


class TicketsReportTimesExploradorOut(BaseModel):
    resumen: TicketsReportTimesResumen
    items: list[TicketsReportTimesExploradorTicket]
    periodos_disponibles: list[str]
    resolutores_disponibles: list[str]
    total: int
    pagina: int
    tamano: int
    total_paginas: int


# ============================================================================
# Dashboard independiente de ocupabilidad (PRD 10)
# ============================================================================
from pydantic import model_validator, field_validator


class TicketsOcupabilidadFiltros(BaseModel):
    estados: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("estados")
    @classmethod
    def normalizar_estados(cls, valores):
        if any(len(v) > 50 for v in valores):
            raise ValueError("Un Estado supera 50 caracteres")
        # SQL CI_AS: no quitar tildes ni convertir caracteres en comodines.
        return sorted({v.strip().lower() for v in valores if v.strip()})

    prioridad: str | None = Field(default=None, max_length=30)
    desde: date | None = None
    hasta: date | None = None
    grupo_resolutor: Literal["BASE DE DATOS Y EBS"] = "BASE DE DATOS Y EBS"
    periodo: str | None = Field(default=None, pattern=r"^(19|20)\d{2}-(0[1-9]|1[0-2])$")
    proyectos: list[str] = Field(default_factory=list, max_length=200)
    # Una selección vacía significa todos los proyectos; no usar los
    # proyectos predeterminados del dashboard de informes mensuales.
    todos_proyectos: bool = False

    @model_validator(mode="after")
    def validar_filtros(self):
        for fecha in (self.desde, self.hasta):
            if fecha is not None and not date(1900, 1, 1) <= fecha <= date(2099, 12, 31):
                raise ValueError("Las fechas deben estar entre 1900 y 2099")
        if self.desde and self.hasta and self.desde > self.hasta:
            raise ValueError("La fecha Desde no puede superar Hasta")
        if any(len(p) > 200 for p in self.proyectos):
            raise ValueError("Un proyecto supera 200 caracteres")
        self.proyectos = list(dict.fromkeys(p.strip() for p in self.proyectos if p.strip()))
        self.prioridad = (self.prioridad or "").strip() or None
        return self


class TicketsOcupabilidadSemana(BaseModel):
    desde: date
    hasta: date
    periodos: list[str]


# Motivo pertenece al explorador original, no a TicketsOcupabilidadFiltros.
# El modelo SQL define Motivo como Unicode(250).
MotivoTicket = Annotated[str, Field(max_length=250)]


class TicketsOcupabilidadFiltrosOut(BaseModel):
    fecha_min: date | None = None
    fecha_max: date | None = None
    grupos_resolutores: list[str]
    proyectos: list[str]
    periodos: list[str]
    semanas: list[TicketsOcupabilidadSemana]
    prioridades: list[str] = Field(default_factory=list)
    estados: list[str] = Field(default_factory=list)
    tipos_ticket: list[str] = Field(default_factory=list)
    motivos_ticket: list[str] = Field(default_factory=list)


class TicketsOcupabilidadKPIOut(BaseModel):
    total_tickets: int
    horas_totales: float
    segundos_totales: float
    promedio_horas: float
    promedio_segundos: float
    promedio_tickets: float
    total_resolutores: int
    meses_con_datos: int


class TicketsOcupabilidadFila(BaseModel):
    nombre: str
    valores: dict[str, float]
    segundos: dict[str, float]
    horas_totales: float
    segundos_totales: float


class TicketsOcupabilidadTablaOut(BaseModel):
    granularidad: Literal["semanal", "mensual"]
    semana_desde: date | None = None
    columnas: list[str]
    items: list[TicketsOcupabilidadFila]
    totales_columnas: dict[str, float]
    segundos_columnas: dict[str, float]
    horas_total_filtrado: float
    segundos_total_filtrado: float
    total_entidades: int
    pagina: int
    tamano: int
    total_paginas: int


class TicketsOcupabilidadGraficoOut(BaseModel):
    periodos: list[str]
    series: list[TicketsReportTimesGraficoSerie]
    limite: int | None = None
    total_entidades: int
    segundos_total_filtrado: float
    horas_total_filtrado: float



# Explorador original: solo Report Times, sin regularizaciones.
class TicketsOcupabilidadExploradorResumen(BaseModel):
    tickets_distintos: int
    intervenciones: int
    resolutores_distintos: int
    segundos_totales: float
    minutos_totales: float
    horas_totales: float


class TicketsOcupabilidadTicketMetadatos(BaseModel):
    Ticket_ID: str
    Ticket_type: str | None = None
    Fecha_Creacion: datetime
    Proyecto: str | None = None
    Categorizacion_Nivel_1: str | None = None
    Categorizacion_Nivel_2: str | None = None
    Categorizacion_Nivel_3: str | None = None
    Autor_created: str | None = None
    Grupo_Resolutor: str | None = None
    Prioridad: str | None = None
    Descripcion: str | None = None
    Estado: str | None = None
    Motivo: str | None = None


class TicketsOcupabilidadTicketItem(TicketsOcupabilidadTicketMetadatos):
    # Solo un resolutor canónico; NULL si intervienen varios.
    Nombre_Resolutor: str | None = None
    Report_Time_ID_Representante: int
    Total_Intervenciones: int
    Total_Resolutores: int
    Segundos_Totales: float
    Minutos_Totales: float
    Horas_Totales: float
    Primera_Accion: datetime
    Ultimo_Inicio: datetime


class TicketsOcupabilidadIntervencion(TicketsOcupabilidadTicketMetadatos):
    Report_Time_ID: int
    Resolutor_Apellido: str | None = None
    Resolutor_Nombre: str | None = None
    Nombre_Resolutor: str | None = None
    Action_Start_Date: datetime
    Action_End_Date: datetime | None = None
    Segundos: float | None = None
    Minutos: float | None = None
    Horas: float
    Segundos_Calculo: float


class TicketsOcupabilidadTicketsOut(BaseModel):
    resumen: TicketsOcupabilidadExploradorResumen
    items: list[TicketsOcupabilidadTicketItem]
    total: int
    pagina: int
    tamano: int
    total_paginas: int


class TicketsOcupabilidadIntervencionesOut(BaseModel):
    ticket_id: str
    resumen: TicketsOcupabilidadExploradorResumen
    items: list[TicketsOcupabilidadIntervencion]


# Detalle efectivo de una celda diaria de la matriz de resolutores.
class TicketsOcupabilidadDrilldownAccion(BaseModel):
    Fuente: Literal['REPORT_TIMES', 'MANUAL_UPDATES']
    Evento_ID: int
    Ticket_ID: str
    Resolutor: str
    Proyecto: str
    Dia: date
    Segundos: float = Field(ge=0)
    Prioridad: str
    Ticket_type: str | None = None
    Estado: str | None = None
    Grupo_Resolutor: str | None = None
    Descripcion: str | None = None
    Descripcion_Manual: str | None = None
    Report_Time_ID_Referencia: int | None = None
    Actualizacion_ID: int | None = None
    Inicio_Automatico_Referencia: datetime | None = None
    Fin_Automatico_Referencia: datetime | None = None
    Fecha_Registro_Manual: datetime | None = None
    Minutos_Manual_Original: float | None = None
    Segundos_Automaticos_Originales: float | None = None
    Fecha_Registro: datetime
    Fin_Accion_Registrado: datetime | None = None
    Tipo_Evento: Literal['AUTOMATICA', 'MANUAL_REGULARIZADA', 'MANUAL_AUTONOMA']


class TicketsOcupabilidadDrilldownTicket(BaseModel):
    Ticket_ID: str
    Ticket_type: str | None = None
    Proyecto: str
    Nombre_Resolutor: str
    primera_intervencion: datetime
    ultima_intervencion: datetime
    segundos_totales: float = Field(ge=0)
    horas_totales: float = Field(ge=0)
    acciones_total: int = Field(ge=1)
    Prioridad: str
    Estado: str | None = None
    intervenciones: list[TicketsOcupabilidadDrilldownAccion]


class TicketsOcupabilidadDrilldownResumen(BaseModel):
    tickets_distintos: int = Field(ge=0)
    intervenciones: int = Field(ge=0)
    segundos_totales: float = Field(ge=0)
    horas_totales: float = Field(ge=0)


class TicketsOcupabilidadDrilldownOut(BaseModel):
    resolutor: str
    dia: date
    semana_desde: date
    segundos_celda: float = Field(ge=0)
    horas_celda: float = Field(ge=0)
    resumen: TicketsOcupabilidadDrilldownResumen
    items: list[TicketsOcupabilidadDrilldownTicket]
    total: int = Field(ge=0)
    pagina: int = Field(ge=1)
    tamano: int = Field(ge=1, le=100)
    total_paginas: int = Field(ge=0)
