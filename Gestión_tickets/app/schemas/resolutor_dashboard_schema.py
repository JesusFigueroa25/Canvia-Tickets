"""Contratos reutilizables para la sección de Resolutores de CANVIA.

Compatible con la estructura de los endpoints de Incidentes Consolidados.
"""
from pydantic import BaseModel, Field


class ResolverPeriodoItem(BaseModel):
    anio: int
    mes: int
    periodo: str


class ResolverMesItem(BaseModel):
    periodo: str
    tickets: int


class ResolverRendimientoItem(BaseModel):
    nombre_resolutor: str
    total_tickets: int
    mensual: list[ResolverMesItem] = Field(default_factory=list)


class ResolverRendimientoOut(BaseModel):
    periodos: list[ResolverPeriodoItem] = Field(default_factory=list)
    resolutores: list[ResolverRendimientoItem] = Field(default_factory=list)
    totales_mensuales: list[ResolverMesItem] = Field(default_factory=list)
    total_general: int = 0
    total_resolutores: int = 0
    pagina: int = 1
    tamano: int = 20
    total_paginas: int = 0


class ResolverTicketsPorResolutorOut(BaseModel):
    total_general: int = 0
    limite: int = 5
    periodos: list[ResolverPeriodoItem] = Field(default_factory=list)
    resolutores: list[ResolverRendimientoItem] = Field(default_factory=list)



# Contrato Horas separado: conserva exactamente los DTO históricos de Tickets.
from typing import Literal

ResolverMetrica = Literal["tickets", "horas"]
ResolverEstadoIdentidad = Literal["todos", "exacta", "unica", "ambigua", "sin_correspondencia"]


class ResolverIdentidadHora(BaseModel):
    nombre_resolutor: str
    nombre_resolutor_asignado: str | None = None
    estado_asignado: Literal["unica", "ambigua", "sin_correspondencia"]
    candidatos_asignados: list[str] = Field(default_factory=list)


class ResolverMesHorasItem(ResolverMesItem):
    segundos: float
    horas: float


class ResolverRendimientoHorasItem(BaseModel):
    nombre_resolutor: str
    total_tickets: int = 0
    total_segundos: float
    total_horas: float
    mensual: list[ResolverMesHorasItem]
    identidad: ResolverIdentidadHora


class ResolverHorasBaseOut(BaseModel):
    metrica: Literal["horas"]
    periodos: list[ResolverPeriodoItem]
    resolutores: list[ResolverRendimientoHorasItem]
    totales_mensuales: list[ResolverMesHorasItem]
    total_general: int = 0
    total_general_segundos: float
    total_general_horas: float
    total_resolutores: int
    opciones_resolutores: list[str]
    identidades_resolutores: list[ResolverIdentidadHora]
    estado_resolutor: ResolverEstadoIdentidad
    resolutor_horas: str | None = None
    candidatos_resolutor: list[str]


class ResolverRendimientoHorasOut(ResolverHorasBaseOut):
    pagina: int
    tamano: int
    total_paginas: int


class ResolverTopHorasOut(ResolverHorasBaseOut):
    limite: int
