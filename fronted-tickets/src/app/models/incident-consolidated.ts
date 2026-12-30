import type { ResolutorMesItem, ResolutorRendimientoItem, ResolutorMetadatosHoras } from './resolutor-dashboard';
import type { GrupoResolutorFiltro } from '../utils/grupos-resolutores';

export interface IncidentConsolidatedFilters {
  fecha_min: string | null;
  fecha_max: string | null;
  prioridades: string[];
  motivos_estado: string[];
  motivos_resolucion: string[];
  grupos_resolutores: string[];
  proyectos: string[];
  nombres_resolutores: string[];
  tipos_incidente?: string[];
}


export interface IncidentConsolidatedDashboardFilters {
  desde?: string;
  hasta?: string;
  prioridad?: string;
  motivo_estado?: string;
  motivo_resolucion?: string;
  grupo_resolutor?: string;
  proyecto?: string;
  proyectos_excluidos?: string[];
  nombre_resolutor?: string;
  descripcion?: string;

  // Filtros dinámicos
  periodo?: string;
  tipo_incidente?: string[];
  detalle_id?: string;
  ticket_id?: string;
}



/** Contrato de consulta del dashboard y API. El tipo histórico se conserva para los PNG. */
export type IncidentConsolidatedMultiDashboardFilters = Omit<IncidentConsolidatedDashboardFilters, 'grupo_resolutor'> & {
  grupo_resolutor?: GrupoResolutorFiltro;
};

/*  TABLA PAGINADA - DETALLE DE TICKETS*/

export interface IncidentConsolidatedTicketItem {
  Ticket_ID: string;
  Fecha_Apertura: string;
  Fecha_Resolucion: string | null;
  Fecha_Cierre: string | null;
  Fecha_Ultima_Modificacion: string | null;
  Proyecto: string | null;
  ALP: string | null;
  BU: string | null;
  Grupo_Resolutor: string | null;
  Nombre_Resolutor: string | null;
  Categorizacion_Nivel_1: string | null;
  Categorizacion_Nivel_2: string | null;
  Categorizacion_Nivel_3: string | null;
  Prioridad: string | null;
  Urgencia: string | null;
  Impacto: string | null;
  Estado: string | null;
  Motivo_Estado: string | null;
  Descripcion: string | null;
  Detalle: string | null;
  Fuente_Reportada: string | null;
  Solucion: string | null;
  Causa: string | null;
  Motivo_Resolucion: string | null;
}

export interface IncidentConsolidatedTicketsOut {
  tickets: IncidentConsolidatedTicketItem[];
  total: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
}



export interface IncidentConsolidatedKPI {
  total_tickets: number;
  total_proyectos: number;
  alta_criticidad: number;
  porcentaje_alta_criticidad: number;
}

export interface IncidentConsolidatedVolumenItem {
  anio: number;
  mes: number;
  periodo: string;
  tickets: number;
}

export interface IncidentConsolidatedProyectoItem {
  proyecto: string;
  cantidad: number;
}

export interface IncidentConsolidatedTipoItem {
  tipo_incidente: string;
  cantidad: number;
}

export interface IncidentConsolidatedPrioridadItem {
  prioridad: string;
  cantidad: number;
}

export interface IncidentConsolidatedTopPeriodoItem {
  anio: number;
  mes: number;
  periodo: string;
}

export interface IncidentConsolidatedTopMesItem {
  periodo: string;
  tickets: number;
}

export interface IncidentConsolidatedTopProyectoItem {
  proyecto: string;
  total_tickets: number;
  mensual: IncidentConsolidatedTopMesItem[];
}

export interface IncidentConsolidatedTopProyectos {
  periodos: IncidentConsolidatedTopPeriodoItem[];
  proyectos: IncidentConsolidatedTopProyectoItem[];
}

export interface IncidentConsolidatedPrioridadMesDetalleItem {
  prioridad: string;
  cantidad: number;
  porcentaje: number;
}

export interface IncidentConsolidatedPrioridadMensualItem {
  anio: number;
  mes: number;
  periodo: string;
  total_tickets: number;
  prioridades: IncidentConsolidatedPrioridadMesDetalleItem[];
}


// 1. RENDIMIENTO POR RESOLUTOR
export interface IncidentConsolidatedRendimientoPeriodoItem {
  anio: number;
  mes: number;
  periodo: string;
}
export interface IncidentConsolidatedRendimientoMesItem extends ResolutorMesItem {
  periodo: string;
  tickets: number;
}
export interface IncidentConsolidatedRendimientoResolutorItem extends ResolutorRendimientoItem {
  nombre_resolutor: string;
  total_tickets: number;
  mensual: IncidentConsolidatedRendimientoMesItem[];
}
export interface IncidentConsolidatedRendimientoOut extends ResolutorMetadatosHoras {
  periodos: IncidentConsolidatedRendimientoPeriodoItem[];
  resolutores: IncidentConsolidatedRendimientoResolutorItem[];
  totales_mensuales: IncidentConsolidatedRendimientoMesItem[];
  total_general: number;
  total_resolutores: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
}


// 2. EXPLORADOR POR DESCRIPCIONES X MES
export interface IncidentConsolidatedExploradorPeriodoItem {
  anio: number;
  mes: number;
  periodo: string;
}
export interface IncidentConsolidatedExploradorMesItem {
  periodo: string;
  tickets: number;
}
export interface IncidentConsolidatedExploradorDescripcionItem {
  descripcion: string;
  total_tickets: number;
  mensual: IncidentConsolidatedExploradorMesItem[];
}
export interface IncidentConsolidatedExploradorDescripcionesOut {
  periodos: IncidentConsolidatedExploradorPeriodoItem[];
  descripciones: IncidentConsolidatedExploradorDescripcionItem[];
  totales_mensuales: IncidentConsolidatedExploradorMesItem[];
  total_general: number;
  total_descripciones: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
}


// 3. TABLA DETALLE DE EVENTOS TÉCNICOS
export interface IncidentConsolidatedDetalleEventoItem {
  detalle_id: string;
  detalle: string;
  total: number;
}
export interface IncidentConsolidatedDetalleEventosOut {
  detalles: IncidentConsolidatedDetalleEventoItem[];
  total_general: number;
  total_detalles: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
}


// 4. NRO DE INCIDENTES X PORCENTAJES
export interface IncidentConsolidatedIncidentesPorcentajeItem {
  descripcion: string;
  cantidad: number;
  porcentaje: number;
}

export interface IncidentConsolidatedIncidentesPorcentajesOut {
  total_general: number;
  limite: number;
  descripciones: IncidentConsolidatedIncidentesPorcentajeItem[];
}

// 5. TOP 10 TICKETS POR DESCRIPCIÓN Y PROYECTO
export interface IncidentConsolidatedTopDescripcionProyectoItem {
  descripcion: string;
  proyecto: string;
  tickets: number;
}
export interface IncidentConsolidatedTopDescripcionProyectoOut {
  total_general: number;
  combinaciones: IncidentConsolidatedTopDescripcionProyectoItem[];
}


// 6. TOP 10 TICKETS POR DETALLE
export interface IncidentConsolidatedTopDetalleItem {
  detalle: string;
  tickets: number;
}
export interface IncidentConsolidatedTopDetallesOut {
  total_general: number;
  detalles: IncidentConsolidatedTopDetalleItem[];
}

// 7. NUMERO DE TICKETS POR RESOLUTOR

export interface IncidentConsolidatedTicketsPorResolutorOut extends ResolutorMetadatosHoras {
  totales_mensuales?: IncidentConsolidatedRendimientoMesItem[];
  total_resolutores?: number;
  total_general: number;
  limite: number;
  periodos: IncidentConsolidatedRendimientoPeriodoItem[];
  resolutores: IncidentConsolidatedRendimientoResolutorItem[];
}




/* ANALISIS DE INCIDENTES - ATRIBUCION ORIGINAL*/
export interface IncidentConsolidatedAtribucionItem {
  atribucion: string;
  tickets: number;
  porcentaje: number;
}

export interface IncidentConsolidatedAtribucionOut {
  total_tickets: number;
  total_atribuidos: number;
  sin_atribucion: number;
  distribucion: IncidentConsolidatedAtribucionItem[];
}


/* ANALISIS DE INCIDENTES - TOP DE SERVIDORES*/
export interface IncidentConsolidatedServidorItem {
  servidor: string;
  incidentes: number;
  porcentaje: number;
  tickets_ejemplo: string[];
}

export interface IncidentConsolidatedTopServidoresOut {
  total_incidentes: number;
  incidentes_con_servidor: number;
  incidentes_sin_servidor: number;
  total_servidores_identificados: number;
  total_asociaciones: number;
  limite: number;
  servidores: IncidentConsolidatedServidorItem[];
}


/* ANALISIS DE INCIDENTES - ANALISIS DE CAUSAS*/
export interface IncidentConsolidatedCausaEvidenciaItem {
  ticket_id: string;
  campo: string;
  texto: string;
}

export interface IncidentConsolidatedCausaAnalisisItem {
  categoria: string;
  incidentes: number;
  porcentaje: number;
  es_causa_identificada: boolean;
  accion_recomendada: string;
  evidencias: IncidentConsolidatedCausaEvidenciaItem[];
}

export interface IncidentConsolidatedAnalisisCausasOut {
  total_incidentes: number;
  con_factor_tecnico: number;
  sin_causa_determinada: number;
  casos_multifactor: number;
  metodologia: string;
  causas: IncidentConsolidatedCausaAnalisisItem[];
  tickets_para_revision: string[];
}


/* ANALISIS DE INCIDENTES - DISTRIBUCION AJUSTADA*/
export interface IncidentConsolidatedComparacionAtribucionItem {
  atribucion: string;
  tickets_originales: number;
  tickets_ajustados: number;
  variacion_tickets: number;
  porcentaje_original: number;
  porcentaje_ajustado: number;
}

export interface IncidentConsolidatedDistribucionAjustadaOut {
  total_tickets: number;

  total_atribuidos_original: number;
  total_atribuidos_ajustado: number;

  sin_atribucion_original: number;
  sin_atribucion_ajustado: number;

  reglas_aprobadas: number;
  ajustes_aplicados: number;
  ajustes_habilitados: boolean;

  estado_ajuste: string;
  metodologia: string;

  distribucion_original: IncidentConsolidatedAtribucionItem[];
  distribucion_ajustada: IncidentConsolidatedAtribucionItem[];

  comparacion: IncidentConsolidatedComparacionAtribucionItem[];
}


/* ANALISIS DE INCIDENTES - PRINCIPALES HALLAZGOS*/
export interface IncidentConsolidatedHallazgoItem {
  codigo: string;
  tipo: string;
  titulo: string;
  descripcion: string;
  valor: number;
  porcentaje: number | null;
  denominador: number | null;
  requiere_validacion: boolean;
}

export interface IncidentConsolidatedPrincipalesHallazgosOut {
  total_incidentes: number;
  total_hallazgos: number;
  estado_ajuste: string;
  metodologia: string;
  hallazgos: IncidentConsolidatedHallazgoItem[];
}


/* ANALISIS DE INCIDENTES - CONCLUSIONES*/
export interface IncidentConsolidatedConclusionItem {
  codigo: string;
  tipo: string;
  titulo: string;
  conclusion: string;
  recomendacion: string;
  hallazgos_referencia: string[];
  requiere_validacion: boolean;
}

export interface IncidentConsolidatedConclusionesOut {
  total_incidentes: number;
  total_conclusiones: number;
  estado_ajuste: string;
  metodologia: string;
  conclusiones: IncidentConsolidatedConclusionItem[];
}


/* ANÁLISIS DE INCIDENTES - INTELIGENCIA ARTIFICIAL */
export type IncidentConsolidatedOrigenAnalisisIA =
  | 'ia'
  | 'reglas'
  | 'sin_datos';

export interface IncidentConsolidatedAnalisisEjecutivoIAOut {
  origen: IncidentConsolidatedOrigenAnalisisIA;
  modelo: string | null;
  advertencia: string | null;

  hallazgos: IncidentConsolidatedPrincipalesHallazgosOut;
  conclusiones: IncidentConsolidatedConclusionesOut;
}



// FASE 2 — Contratos tipados de las dos operaciones IA (FastAPI, fase 1.4).
export type IncidentConsolidatedIAOrigen = 'ia' | 'reglas' | 'sin_datos';

export interface IncidentConsolidatedDiagnosticoIAIn {
  filtros: IncidentConsolidatedMultiDashboardFilters;
  periodo_objetivo: string | null;
  alcance: 'global' | 'proyecto';
  limite_proyectos: number;
  limite_descripciones: number;
}

export interface IncidentConsolidatedMitigacionIAIn {
  filtros: IncidentConsolidatedMultiDashboardFilters;
  descripcion_objetivo: string | null;
  limite: number;
  buscar?: string | null;
}

export interface IncidentConsolidatedComparacionIA {
  periodo_anterior: string;
  periodo_actual: string;
  periodo_anterior_nombre?: string | null;
  periodo_actual_nombre?: string | null;
  tickets_anterior: number;
  tickets_actual: number;
  delta: number | null;
  variacion_porcentual: number | null;
  comparacion_valida: boolean;
  fecha_ultima_apertura: string | null;
  comparacion_fuera_rango_original: boolean;
  alcance_temporal: string;
}

export interface IncidentConsolidatedContribucionIA {
  evidencia_id: string;
  nombre: string;
  anterior: number;
  actual: number;
  delta: number;
  variacion_porcentual: number | null;
  porcentaje_incrementos_positivos: number | null;
}

export interface IncidentConsolidatedCruceIA {
  evidencia_id: string;
  proyecto: string;
  categoria: string;
  anterior: number;
  actual: number;
  delta: number;
}

export interface IncidentConsolidatedPatronTecnicoIA {
  patron: string;
  anterior: number;
  actual: number;
  altas_anterior: number;
  altas_actual: number;
}

export interface IncidentConsolidatedEvidenciaTecnicaIA {
  evidencia_id: string;
  ambito: string;
  proyecto: string | null;
  examinados_anterior: number;
  examinados_actual: number;
  universo_anterior: number;
  universo_actual: number;
  cobertura_completa_anterior: boolean;
  cobertura_completa_actual: boolean;
  patrones: IncidentConsolidatedPatronTecnicoIA[];
  advertencia: string;
}

export interface IncidentConsolidatedHallazgoIA {
  evidencia_id: string;
  hecho_verificado: string;
  interpretacion: string;
}

export interface IncidentConsolidatedHipotesisIA {
  evidencia_id: string;
  hipotesis: string;
  como_verificar: string;
  requiere_validacion: boolean;
}

export interface IncidentConsolidatedAccionIA {
  evidencia_id: string;
  accion: string;
  entregable_verificable: string;
  requiere_aprobacion: boolean;
}

export interface IncidentConsolidatedEvolucionMensualIA {
  periodo: string;
  periodo_nombre?: string | null;
  tickets: number;
  delta: number | null;
  variacion_porcentual: number | null;
}
export interface IncidentConsolidatedFactorProyectoIA {
  dimension: 'tipo_incidente' | 'descripcion';
  nombre: string;
  anterior: number;
  actual: number;
  delta: number;
}
/** Conteos documentales sobre una muestra reciente; no equivalen a causa raíz. */
export interface IncidentConsolidatedEvidenciaDocumentalIA {
  examinados_anterior: number;
  examinados_actual: number;
  detalle_con_texto_anterior: number;
  detalle_con_texto_actual: number;
  causa_con_texto_anterior: number;
  causa_con_texto_actual: number;
  solucion_con_texto_anterior: number;
  solucion_con_texto_actual: number;
  alcance?: string;
  categorias_detalle?: { patron: string; anterior: number; actual: number }[];
  categorias_causa?: { patron: string; anterior: number; actual: number }[];
  categorias_solucion?: { patron: string; anterior: number; actual: number }[];
  coincidencias_causa_solucion?: { patron: string; anterior: number; actual: number }[];
}

export interface IncidentConsolidatedExplicacionProyectoIA {
  proyecto: string;
  anterior: number;
  actual: number;
  delta: number;
  factores: IncidentConsolidatedFactorProyectoIA[];
  interpretacion: string;
  como_verificar: string;
  otros_tipos_delta?: number;
  otras_descripciones_delta?: number;
  diagnostico_tecnico?: string;
  accion_recomendada?: string;
  accion_preventiva?: string;
  indicador_seguimiento?: string;
  evidencia_documental?: IncidentConsolidatedEvidenciaDocumentalIA;
}

export interface IncidentConsolidatedDiagnosticoIAOut {
  origen: IncidentConsolidatedIAOrigen;
  modelo: string | null;
  advertencia: string | null;
  filtros_efectivos: IncidentConsolidatedDashboardFilters;
  comparacion: IncidentConsolidatedComparacionIA;
  proyectos: IncidentConsolidatedContribucionIA[];
  otros_proyectos_delta: number;
  conciliacion_proyectos: boolean | null;
  tipos: IncidentConsolidatedContribucionIA[];
  descripciones: IncidentConsolidatedContribucionIA[];
  cruces_proyecto_tipo: IncidentConsolidatedCruceIA[];
  cruces_proyecto_descripcion: IncidentConsolidatedCruceIA[];
  evidencias_tecnicas: IncidentConsolidatedEvidenciaTecnicaIA[];
  hallazgos: IncidentConsolidatedHallazgoIA[];
  hipotesis: IncidentConsolidatedHipotesisIA[];
  acciones: IncidentConsolidatedAccionIA[];
  metodologia: string;
  resumen_ejecutivo?: string;
  evolucion_mensual?: IncidentConsolidatedEvolucionMensualIA[];
  explicaciones_por_proyecto?: IncidentConsolidatedExplicacionProyectoIA[];
}

export interface IncidentConsolidatedDesgloseAlertaIA {
  nombre: string;
  tickets: number;
}

export interface IncidentConsolidatedAlertaMitigacionIA {
  evidencia_id: string;
  descripcion: string;
  total_tickets: number;
  porcentaje_total: number;
  principales_proyectos: IncidentConsolidatedDesgloseAlertaIA[];
  principales_tipos: IncidentConsolidatedDesgloseAlertaIA[];
  prioridades: IncidentConsolidatedDesgloseAlertaIA[];
  examinados_patrones: number;
  cobertura_completa_patrones: boolean;
  sintomas_mencionados: Record<string, unknown>[];
  soluciones_mencionadas: Record<string, unknown>[];
  hipotesis: string;
  accion_sugerida: string;
  como_verificar: string;
  origen_recomendacion: 'ia' | 'reglas';
  perfil_tecnico?: { categoria: string; tecnologia: string; fuente: string };
  evidencia_documental?: IncidentConsolidatedEvidenciaDocumentalIA;
  accion_preventiva?: string;
  indicador_seguimiento?: string;
  requiere_validacion: boolean;
}

export interface IncidentConsolidatedMitigacionIAOut {
  origen: IncidentConsolidatedIAOrigen;
  modelo: string | null;
  advertencia: string | null;
  filtros_efectivos: IncidentConsolidatedDashboardFilters;
  total_incidentes: number;
  busqueda_aplicada?: string | null;
  alertas: IncidentConsolidatedAlertaMitigacionIA[];
  metodologia: string;
}




