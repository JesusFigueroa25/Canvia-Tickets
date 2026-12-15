"""Contratos JSON de N1 CEDSP. Los tiempos se expresan en segundos y horas."""
from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from app.core.n1_cedsp_catalog import TORRES, TorreOperativa


class N1CedspFiltros(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    desde: date | None = None
    hasta: date | None = None
    grupo_resolutor: tuple[TorreOperativa, ...] = TORRES
    proyectos: tuple[str, ...] = ()
    todos_proyectos: bool = False

    @field_validator('grupo_resolutor')
    @classmethod
    def normalizar_torres(cls, value):
        if not value:
            raise ValueError('Seleccione al menos una torre operativa')
        return tuple(t for t in TORRES if t in value)

    @field_validator('proyectos')
    @classmethod
    def normalizar_proyectos(cls, value):
        if len(value) > 200:
            raise ValueError('No se permiten más de 200 proyectos')
        if any(not p.strip() or len(p) > 200 for p in value):
            raise ValueError('Proyecto vacío o superior a 200 caracteres')
        return tuple(dict.fromkeys(p.strip() for p in value))

    @model_validator(mode='after')
    def validar_rango(self):
        if self.desde and self.hasta and self.desde > self.hasta:
            raise ValueError('La fecha Desde no puede superar Hasta')
        if self.hasta == date.max:
            raise ValueError('Hasta debe permitir calcular el día siguiente')
        if self.todos_proyectos and self.proyectos:
            raise ValueError('No combine todos_proyectos=true con proyectos explícitos')
        return self


class N1CedspEspecialista(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nombre: str
    torre_operativa: TorreOperativa
    cargo: str


class N1CedspFiltersOut(BaseModel):
    torre_n1: str
    grupos_resolutores: list[TorreOperativa]
    grupos_predeterminados: list[TorreOperativa]
    resolutores: list[N1CedspEspecialista]
    proyectos: list[str]
    fecha_min: date | None = None
    fecha_max: date | None = None
    desde_predeterminado: date | None = None
    hasta_predeterminado: date | None = None
    desde: date | None = None
    hasta: date | None = None


class N1CedspResumen(BaseModel):
    tickets_distintos: int = 0
    acciones: int = 0
    segundos_totales: float = 0
    horas_totales: float = 0
    proyectos_distintos: int = 0
    resolutores_distintos: int = 0


class N1CedspKPIOut(BaseModel):
    total_tickets: int
    segundos_totales: float
    horas_totales: float
    total_resolutores: int
    promedio_horas: float
    promedio_segundos: float
    promedio_tickets: float
    total_intervenciones: int
    total_proyectos: int
    meses_con_actividad: int
    tickets_acumulados_mes: int
    desde: date | None
    hasta: date | None


class N1CedspVolumenItem(BaseModel):
    anio: int
    mes: int
    periodo: str
    tickets: int = 0
    acciones: int = 0
    segundos_totales: float = 0
    horas_totales: float = 0
    resolutores_distintos: int = 0
    proyectos_distintos: int = 0


class N1CedspMatrizFila(BaseModel):
    clave: str
    nombre: str
    resolutor_id: int | None = None
    torre_operativa: TorreOperativa | None = None
    cargo: str | None = None
    total: N1CedspResumen
    tickets_acumulados_mes: int
    mensual: list[N1CedspVolumenItem]


class N1CedspMatrizOut(BaseModel):
    dimension: Literal['resolutor', 'proyecto']
    desde: date | None
    hasta: date | None
    periodos: list[str]
    resumen: N1CedspResumen
    totales_mensuales: list[N1CedspVolumenItem]
    tickets_acumulados_mes: int
    tickets_acumulados_celdas: int
    filas: list[N1CedspMatrizFila]
    total: int


class N1CedspIntervencion(BaseModel):
    Report_Time_ID: int
    Ticket_ID: str
    Ticket_type: str | None = None
    Fecha_Creacion: datetime
    Proyecto: str | None = None
    proyecto_agrupado: str
    Grupo_Resolutor: str | None = None
    grupo_resolutor_original: str | None = None
    Nombre_Resolutor: str | None = None
    resolutor_id: int
    resolutor: str
    torre_operativa: TorreOperativa
    Autor_created: str | None = None
    Categorizacion_Nivel_1: str | None = None
    Categorizacion_Nivel_2: str | None = None
    Categorizacion_Nivel_3: str | None = None
    Prioridad: str | None = None
    Descripcion: str | None = None
    Estado: str | None = None
    Motivo: str | None = None
    Action_Start_Date: datetime
    Action_End_Date: datetime | None = None
    Segundos: float
    Minutos: float
    Horas: float
    Segundos_Originales: float | None = None
    Minutos_Originales: float | None = None
    Horas_Originales: float


class N1CedspExploradorOut(BaseModel):
    resumen: N1CedspResumen
    items: list[N1CedspIntervencion]
    total: int
    pagina: int
    tamano: int
    total_paginas: int
    periodos_disponibles: list[str]
    resolutores_disponibles: list[N1CedspEspecialista]



class N1CedspTicketAgrupado(BaseModel):
    Ticket_ID: str
    Ticket_type: str | None = None
    proyecto_agrupado: str
    resolutor: str
    acciones: int
    primer_inicio: datetime
    ultimo_fin: datetime | None = None
    segundos_totales: float
    horas_totales: float
    Prioridad: str | None = None
    Estado: str | None = None


class N1CedspExploradorAgrupadoOut(BaseModel):
    resumen: N1CedspResumen
    items: list[N1CedspTicketAgrupado]
    total: int
    pagina: int
    tamano: int
    total_paginas: int
    periodos_disponibles: list[str]
    resolutores_disponibles: list[N1CedspEspecialista]


    tipos_ticket_disponibles: list[str] = Field(default_factory=list)


class N1CedspDetalleTicketOut(BaseModel):
    ticket_id: str
    resumen: N1CedspResumen
    items: list[N1CedspIntervencion]
    total: int
    pagina: int
    tamano: int
    total_paginas: int
