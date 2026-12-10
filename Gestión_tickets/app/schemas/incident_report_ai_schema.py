
from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.consolidated_import_schema import (
    IncidentConsolidatedDashboardFilters,
    IncidentConsolidatedVolumenItem,
    IncidentConsolidatedKPIOut,
    IncidentConsolidatedProyectoItem,
    IncidentConsolidatedTopProyectosOut,
    IncidentConsolidatedIncidentesPorcentajesOut,
)

# CONTRATOS BASE
class Contrato(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DisponibilidadReporte(Contrato):
    fecha_min: date | None
    fecha_max: date | None


# FUENTES DE DATOS POR REPORTE
# R01 - Análisis de Tickets Mensuales
class FuenteR01(Contrato):
    volumen: list[IncidentConsolidatedVolumenItem] = Field(
        max_length=240
    )
    disponibilidad: DisponibilidadReporte


# R02 - Análisis de Tickets por Proyecto
class FuenteR02(FuenteR01):
    kpis: IncidentConsolidatedKPIOut
    proyectos: list[IncidentConsolidatedProyectoItem] = Field(
        max_length=10000
    )
    top: IncidentConsolidatedTopProyectosOut


# R03 - Tickets por Mes - Proyecto Seleccionado
class FuenteR03(Contrato):
    kpis: IncidentConsolidatedKPIOut
    top: IncidentConsolidatedTopProyectosOut
    disponibilidad: DisponibilidadReporte


# R04 - Análisis de Alertas Recurrentes
class FuenteR04(Contrato):
    porcentajes: IncidentConsolidatedIncidentesPorcentajesOut


# SCHEMAS DE ENTRADA
class SolicitudBase(Contrato):
    filtros: IncidentConsolidatedDashboardFilters


class SolicitudR01(SolicitudBase):
    reporte: Literal["R01"]
    datos: FuenteR01


class SolicitudR02(SolicitudBase):
    reporte: Literal["R02"]
    datos: FuenteR02


class SolicitudR03(SolicitudBase):
    reporte: Literal["R03"]
    datos: FuenteR03


class SolicitudR04(SolicitudBase):
    reporte: Literal["R04"]
    datos: FuenteR04


# SCHEMA DE ENTRADA GENERAL
ReporteEjecutivoIAIn = Annotated[
    SolicitudR01 | SolicitudR02 | SolicitudR03 | SolicitudR04,
    Field(discriminator="reporte"),
]

# SCHEMA DE SALIDA COMÚN
class ReporteEjecutivoIAOut(Contrato):
    origen: Literal["ia"] = "ia"
    modelo: str
    reporte: Literal["R01", "R02", "R03", "R04"]
    hallazgos: list[str] = Field(min_length=1, max_length=4)
    conclusion: str
    recomendaciones: list[str] = Field(
        min_length=1,
        max_length=3
    )
    advertencia: str | None = None
