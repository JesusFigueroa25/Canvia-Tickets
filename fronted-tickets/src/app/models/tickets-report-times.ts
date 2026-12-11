export interface TicketsReportTimesDashboardFilters {
  desde?: string;
  hasta?: string;
  grupo_resolutor?: string | null;
  periodo?: string;
  proyectos?: string[];
  todos_proyectos?: boolean;
}

export interface TicketsReportTimesFilters {
  fecha_min: string | null;
  fecha_max: string | null;
  grupos_resolutores: string[];
  proyectos: string[];
  proyectos_predeterminados: string[];
}

export interface TicketsReportTimesKPI {
  total_tickets: number;
  total_proyectos: number;
  horas_totales: number;
  segundos_totales: number;
  total_resolutores: number;
  promedio_horas: number;
  promedio_segundos: number;
  promedio_tickets: number;
  alta_criticidad: number;
  porcentaje_alta_criticidad: number;
}

export interface TicketsReportTimesVolumenItem {
  anio: number;
  mes: number;
  periodo: string;
  tickets: number;
  acciones: number;
  horas_totales: number;
  segundos_totales: number;
}

export interface TicketsReportTimesResumen {
  tickets_distintos: number;
  acciones: number;
  horas_totales: number;
  segundos_totales: number;
  proyectos_distintos: number;
  resolutores_distintos: number;
}

export interface TicketsReportTimesResolverItem {
  anio: number;
  mes: number;
  periodo: string;
  resolutor: string;
  tickets: number;
  acciones: number;
  horas_totales: number;
  segundos_totales: number;
}

export interface TicketsReportTimesProjectItem {
  anio: number;
  mes: number;
  periodo: string;
  proyecto: string;
  tickets: number;
  acciones: number;
  resolutores_distintos: number;
  horas_totales: number;
  segundos_totales: number;

}

export interface TicketsReportTimesTabla<T> {
  resumen: TicketsReportTimesResumen;
  items: T[];
  total: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
}

export type TicketsReportTimesResolverTabla =
  TicketsReportTimesTabla<TicketsReportTimesResolverItem>;

export type TicketsReportTimesProjectTabla =
  TicketsReportTimesTabla<TicketsReportTimesProjectItem>;

/** Matrices completas, agregadas por entidad y mes; sin paginación. */
export interface TicketsReportTimesMatriz<T> {
  resumen: TicketsReportTimesResumen;
  items: T[];
  total: number;
}

export type TicketsReportTimesResolverMatriz =
  TicketsReportTimesMatriz<TicketsReportTimesResolverItem>;

export type TicketsReportTimesProjectMatriz =
  TicketsReportTimesMatriz<TicketsReportTimesProjectItem>;

export interface TicketsReportTimesGraficoPunto {
  periodo: string;
  horas: number;
  segundos: number;
}

export interface TicketsReportTimesGraficoSerie {
  nombre: string;
  horas_totales: number;
  segundos_totales: number;
  mensual: TicketsReportTimesGraficoPunto[];
}

export interface TicketsReportTimesGrafico {
  periodos: string[];
  series: TicketsReportTimesGraficoSerie[];
  limite: number;
}

export interface TicketsReportTimesImportResult {
  tipo: 'tickets_report_times';
  tabla_staging: 'stg_tickets_report_times';
  tabla_destino: 'tickets_report_times';
  lote_id: string;
  filas_excel: number;
  filas_procesadas: number;
  filas_staging: number;
  filas_rechazadas: number;
  nuevos: number;
  modificados: number;
  sin_cambios: number;
  tickets_distintos: number;
  total_acciones: number;
  mensaje: string;
}

/** Complete, independent snapshot. Table items are never a visible page only. */
export interface TicketsReportTimesReportData {
  version: number;
  preparadoEn: string;
  filtros: TicketsReportTimesDashboardFilters;
  kpis: TicketsReportTimesKPI;
  volumenMensual: TicketsReportTimesVolumenItem[];
  graficoResolutores: TicketsReportTimesGrafico;
  graficoProyectos: TicketsReportTimesGrafico;
  detalleResolutores: {
    resumen: TicketsReportTimesResumen;
    items: TicketsReportTimesResolverItem[];
    totalRegistros: number;
  };
  detalleProyectos: {
    resumen: TicketsReportTimesResumen;
    items: TicketsReportTimesProjectItem[];
    totalRegistros: number;
  };
}


/** Cada registro representa una intervención única, no un ticket agregado. */
export interface TicketsReportTimesExploradorAccion {
  Report_Time_ID: number;
  Ticket_ID: string;
  Ticket_type: string | null;
  Fecha_Creacion: string;
  Proyecto: string | null;
  Grupo_Resolutor: string | null;
  Nombre_Resolutor: string | null;
  Categorizacion_Nivel_3: string | null;
  Prioridad: string | null;
  Descripcion: string | null;
  Estado: string | null;
  Motivo: string | null;
  Action_Start_Date: string;
  Action_End_Date: string | null;
  Segundos: number;
  Minutos: number | null;
  Horas: number;
}

export interface TicketsReportTimesExploradorOut {
  resumen: TicketsReportTimesResumen;
  items: TicketsReportTimesExploradorAccion[];
  periodos_disponibles: string[];
  resolutores_disponibles: string[];
  total: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
}

export interface TicketsReportTimesExploradorDialogData {
  filtros: TicketsReportTimesDashboardFilters;
  resolutorInicial: string;
}


// Dashboard independiente de ocupabilidad — contrato Fase 2.1.
export type OcupabilidadGranularidad = 'semanal' | 'mensual';
export type OcupabilidadDimension = 'resolutor' | 'proyecto';
export interface TicketsOcupabilidadFiltros {
  desde?: string;
  hasta?: string;
  grupo_resolutor?: 'BASE DE DATOS Y EBS';
  periodo?: string;
  proyectos?: string[];
  todos_proyectos?: boolean;
}
export interface TicketsOcupabilidadSemana {
  desde: string;
  hasta: string;
  periodos: string[];
}
export interface TicketsOcupabilidadFiltrosOut {
  fecha_min: string | null;
  fecha_max: string | null;
  grupos_resolutores: string[];
  proyectos: string[];
  periodos: string[];
  semanas: TicketsOcupabilidadSemana[];
}
export interface TicketsOcupabilidadKPIOut {
  total_tickets: number;
  horas_totales: number;
  segundos_totales: number;
  promedio_horas: number;
  promedio_segundos: number;
  promedio_tickets: number;
  total_resolutores: number;
  meses_con_datos: number;
}
export interface TicketsOcupabilidadConsultaTabla {
  granularidad: OcupabilidadGranularidad;
  semana_desde?: string;
  pagina: number;
  tamano: number;
  buscar: string;
}
export interface TicketsOcupabilidadFila {
  nombre: string;
  valores: Record<string, number>;
  segundos: Record<string, number>;
  horas_totales: number;
  segundos_totales: number;
}
export interface TicketsOcupabilidadTablaOut {
  granularidad: OcupabilidadGranularidad;
  semana_desde: string | null;
  columnas: string[];
  items: TicketsOcupabilidadFila[];
  totales_columnas: Record<string, number>;
  segundos_columnas: Record<string, number>;
  horas_total_filtrado: number;
  segundos_total_filtrado: number;
  total_entidades: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
}
export interface TicketsOcupabilidadGraficoOut {
  periodos: string[];
  series: TicketsReportTimesGraficoSerie[];
  limite: number | null;
  total_entidades: number;
  segundos_total_filtrado: number;
  horas_total_filtrado: number;
}

