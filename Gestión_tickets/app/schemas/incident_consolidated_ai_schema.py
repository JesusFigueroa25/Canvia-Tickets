"""Contratos nuevos, aislados de los schemas actuales del dashboard."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.consolidated_import_schema import IncidentConsolidatedDashboardFilters


class DiagnosticoTendenciasIAIn(BaseModel):
    filtros: IncidentConsolidatedDashboardFilters
    periodo_objetivo: str | None = Field(default=None, pattern=r"^(19|20)\d{2}-(0[1-9]|1[0-2])$")
    alcance: Literal["global", "proyecto"] = "global"
    # Se aceptan valores antiguos (hasta 15) para no romper Angular;
    # el servicio aplica un maximo efectivo de cuatro.
    limite_proyectos: int = Field(4, ge=1, le=15)
    limite_descripciones: int = Field(8, ge=1, le=15)


class MitigacionAlertasIAIn(BaseModel):
    filtros: IncidentConsolidatedDashboardFilters
    descripcion_objetivo: str | None = Field(default=None, min_length=1, max_length=1000)
    limite: int = Field(10, ge=1, le=10)
    buscar: str | None = Field(default=None, max_length=200)


class ComparacionMensualIA(BaseModel):
    periodo_anterior: str
    periodo_actual: str
    # Etiquetas legibles sin alterar claves YYYY-MM usadas por Angular.
    periodo_anterior_nombre: str | None = None
    periodo_actual_nombre: str | None = None
    tickets_anterior: int
    tickets_actual: int
    # None cuando no hay cobertura comprobable del mes objetivo.
    delta: int | None
    variacion_porcentual: float | None = None
    comparacion_valida: bool = True
    fecha_ultima_apertura: date | None = None
    comparacion_fuera_rango_original: bool
    alcance_temporal: str


class ContribucionIA(BaseModel):
    evidencia_id: str
    nombre: str
    anterior: int
    actual: int
    delta: int
    variacion_porcentual: float | None = None
    porcentaje_incrementos_positivos: float | None = None


class CruceIA(BaseModel):
    evidencia_id: str
    proyecto: str
    categoria: str
    anterior: int
    actual: int
    delta: int


class PatronTecnicoIA(BaseModel):
    patron: str
    anterior: int
    actual: int
    altas_anterior: int = 0
    altas_actual: int = 0


class EvidenciaTecnicaIA(BaseModel):
    evidencia_id: str
    ambito: str
    proyecto: str | None = None
    examinados_anterior: int
    examinados_actual: int
    universo_anterior: int
    universo_actual: int
    cobertura_completa_anterior: bool
    cobertura_completa_actual: bool
    patrones: list[PatronTecnicoIA]
    advertencia: str


class HallazgoIA(BaseModel):
    evidencia_id: str
    hecho_verificado: str
    interpretacion: str


class HipotesisIA(BaseModel):
    evidencia_id: str
    hipotesis: str
    como_verificar: str
    requiere_validacion: bool = True


class AccionIA(BaseModel):
    evidencia_id: str
    accion: str
    entregable_verificable: str
    requiere_aprobacion: bool = True


class EvolucionMensualIA(BaseModel):
    periodo: str
    tickets: int
    periodo_nombre: str | None = None
    delta: int | None = None
    variacion_porcentual: float | None = None


class FactorProyectoIA(BaseModel):
    dimension: Literal["tipo_incidente", "descripcion"]
    nombre: str
    anterior: int
    actual: int
    delta: int


class EvidenciaDocumentalIA(BaseModel):
    """Menciones de campos Causa/Solucion clasificadas localmente, NO causas confirmadas."""
    examinados_anterior: int = 0
    examinados_actual: int = 0
    causa_con_texto_anterior: int = 0
    causa_con_texto_actual: int = 0
    solucion_con_texto_anterior: int = 0
    solucion_con_texto_actual: int = 0
    detalle_con_texto_anterior: int = 0
    detalle_con_texto_actual: int = 0
    categorias_detalle: list[PatronTecnicoIA] = Field(default_factory=list)
    categorias_causa: list[PatronTecnicoIA] = Field(default_factory=list)
    categorias_solucion: list[PatronTecnicoIA] = Field(default_factory=list)
    # Coincidencias de la misma categoría en Causa y Solución del MISMO ticket.
    # No demuestran causalidad ni efectividad de la medida documentada.
    coincidencias_causa_solucion: list[PatronTecnicoIA] = Field(default_factory=list)
    alcance: str = "Muestra reciente no aleatoria; revisar documentos originales y logs."


class ExplicacionProyectoIA(BaseModel):
    proyecto: str
    anterior: int
    actual: int
    delta: int
    factores: list[FactorProyectoIA] = Field(default_factory=list)
    interpretacion: str
    como_verificar: str
    diagnostico_tecnico: str = ""
    accion_recomendada: str = ""
    accion_preventiva: str = ""
    indicador_seguimiento: str = ""
    evidencia_documental: EvidenciaDocumentalIA = Field(default_factory=EvidenciaDocumentalIA)
    otros_tipos_delta: int = 0
    otras_descripciones_delta: int = 0


class DiagnosticoTendenciasIAOut(BaseModel):
    origen: Literal["ia", "reglas", "sin_datos"]
    modelo: str | None = None
    advertencia: str | None = None
    filtros_efectivos: IncidentConsolidatedDashboardFilters
    comparacion: ComparacionMensualIA
    proyectos: list[ContribucionIA]
    otros_proyectos_delta: int
    # None cuando no se calculan contribuciones por falta de cobertura.
    conciliacion_proyectos: bool | None
    tipos: list[ContribucionIA]
    descripciones: list[ContribucionIA]
    cruces_proyecto_tipo: list[CruceIA]
    cruces_proyecto_descripcion: list[CruceIA]
    evidencias_tecnicas: list[EvidenciaTecnicaIA]
    hallazgos: list[HallazgoIA]
    hipotesis: list[HipotesisIA]
    acciones: list[AccionIA]
    metodologia: str
    resumen_ejecutivo: str = ""
    evolucion_mensual: list[EvolucionMensualIA] = Field(default_factory=list)
    explicaciones_por_proyecto: list[ExplicacionProyectoIA] = Field(default_factory=list)


class DesgloseAlertaIA(BaseModel):
    nombre: str
    tickets: int


class AlertaMitigacionIA(BaseModel):
    evidencia_id: str
    descripcion: str
    total_tickets: int
    porcentaje_total: float
    principales_proyectos: list[DesgloseAlertaIA]
    principales_tipos: list[DesgloseAlertaIA]
    prioridades: list[DesgloseAlertaIA]
    examinados_patrones: int
    cobertura_completa_patrones: bool
    sintomas_mencionados: list[dict]
    soluciones_mencionadas: list[dict]
    hipotesis: str
    accion_sugerida: str
    como_verificar: str
    origen_recomendacion: Literal["ia", "reglas"]
    perfil_tecnico: dict[str, str] = Field(default_factory=dict)
    evidencia_documental: EvidenciaDocumentalIA = Field(default_factory=EvidenciaDocumentalIA)
    accion_preventiva: str = ""
    indicador_seguimiento: str = ""
    requiere_validacion: bool = True


class MitigacionAlertasIAOut(BaseModel):
    origen: Literal["ia", "reglas", "sin_datos"]
    modelo: str | None = None
    advertencia: str | None = None
    filtros_efectivos: IncidentConsolidatedDashboardFilters
    total_incidentes: int
    busqueda_aplicada: str | None = None
    alertas: list[AlertaMitigacionIA]
    metodologia: str


