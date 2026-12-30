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


/** Una acción individual, disponible dentro del detalle de cada ticket consolidado. */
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

export interface TicketsReportTimesExploradorTicket {
  Ticket_ID: string;
  Ticket_type: string | null;
  Proyecto: string | null;
  Nombre_Resolutor: string | null;
  Prioridad: string | null;
  Estado: string | null;
  primera_intervencion: string;
  ultima_intervencion: string | null;
  inicio_ultimo_registro: string;
  acciones_total: number;
  segundos_totales: number;
  horas_totales: number;
  intervenciones: TicketsReportTimesExploradorAccion[];
}

export interface TicketsReportTimesExploradorOut {
  resumen: TicketsReportTimesResumen;
  items: TicketsReportTimesExploradorTicket[];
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
  prioridad?: string;
  estados?: string[];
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
  prioridades: string[];
  estados: string[];
  tipos_ticket: string[];
  motivos_ticket: string[];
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

// Explorador de Ocupabilidad: solo Report Times, sin regularizaciones.
export interface TicketsOcupabilidadConsultaExplorador {
  pagina: number;
  tamano: number;
  buscar_ticket: string;
  buscar_resolutor?: string;
  tipo_ticket?: string;
  motivos?: string[];
}

export interface TicketsOcupabilidadExploradorResumen {
  tickets_distintos: number;
  intervenciones: number;
  resolutores_distintos: number;
  segundos_totales: number;
  minutos_totales: number;
  horas_totales: number;
}

export interface TicketsOcupabilidadTicketMetadatos {
  Ticket_ID: string;
  Ticket_type: string | null;
  Fecha_Creacion: string;
  Proyecto: string | null;
  Categorizacion_Nivel_1: string | null;
  Categorizacion_Nivel_2: string | null;
  Categorizacion_Nivel_3: string | null;
  Autor_created: string | null;
  Grupo_Resolutor: string | null;
  Prioridad: string | null;
  Descripcion: string | null;
  Estado: string | null;
  Motivo: string | null;
}

/** Una fila por Ticket_ID; tiempos acumulados de las acciones filtradas. */
export interface TicketsOcupabilidadTicketItem extends TicketsOcupabilidadTicketMetadatos {
  /** Nombre canónico si hay un solo resolutor; null si hay varios. */
  Nombre_Resolutor: string | null;
  Report_Time_ID_Representante: number;
  Total_Intervenciones: number;
  Total_Resolutores: number;
  Segundos_Totales: number;
  Minutos_Totales: number;
  Horas_Totales: number;
  Primera_Accion: string;
  Ultimo_Inicio: string;
}

/** Una fila por Report_Time_ID; se conservan los tiempos originales. */
export interface TicketsOcupabilidadIntervencion extends TicketsOcupabilidadTicketMetadatos {
  Report_Time_ID: number;
  Resolutor_Apellido: string | null;
  Resolutor_Nombre: string | null;
  Nombre_Resolutor: string | null;
  Action_Start_Date: string;
  Action_End_Date: string | null;
  Segundos: number | null;
  Minutos: number | null;
  Horas: number;
  Segundos_Calculo: number;
}

export interface TicketsOcupabilidadTicketsOut {
  resumen: TicketsOcupabilidadExploradorResumen;
  items: TicketsOcupabilidadTicketItem[];
  total: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
}

export interface TicketsOcupabilidadIntervencionesOut {
  ticket_id: string;
  resumen: TicketsOcupabilidadExploradorResumen;
  items: TicketsOcupabilidadIntervencion[];
}

// Drill-down diario de ocupabilidad: eventos efectivos tras regularizaciones.
/** La semana y los filtros originales de la matriz se conservan al consultar el día. */
export interface TicketsOcupabilidadDrilldownConsulta extends Pick<TicketsOcupabilidadConsultaExplorador, 'pagina' | 'tamano' | 'buscar_ticket'> {
  resolutor: string;
  dia: string; // YYYY-MM-DD (día efectivo)
  semana_desde: string; // YYYY-MM-DD (lunes de la matriz)
}

export interface TicketsOcupabilidadDrilldownAccion {
  Fuente: 'REPORT_TIMES' | 'MANUAL_UPDATES';
  Evento_ID: number;
  Ticket_ID: string;
  Resolutor: string;
  Proyecto: string;
  Dia: string;
  Segundos: number;
  Prioridad: string;
  Ticket_type: string | null;
  Estado: string | null;
  Grupo_Resolutor: string | null;
  Descripcion: string | null;
  Descripcion_Manual: string | null;
  Report_Time_ID_Referencia: number | null;
  Actualizacion_ID: number | null;
  Inicio_Automatico_Referencia: string | null;
  Fin_Automatico_Referencia: string | null;
  Fecha_Registro_Manual: string | null;
  Minutos_Manual_Original: number | null;
  Segundos_Automaticos_Originales: number | null;
  Fecha_Registro: string;
  Fin_Accion_Registrado: string | null;
  Tipo_Evento: 'AUTOMATICA' | 'MANUAL_REGULARIZADA' | 'MANUAL_AUTONOMA';
}

export interface TicketsOcupabilidadDrilldownTicket {
  Ticket_ID: string;
  Ticket_type: string | null;
  Proyecto: string;
  Nombre_Resolutor: string;
  /** Primera y última fecha de registro, no necesariamente inicio/fin del trabajo manual. */
  primera_intervencion: string;
  ultima_intervencion: string;
  segundos_totales: number;
  horas_totales: number;
  acciones_total: number;
  Prioridad: string;
  Estado: string | null;
  intervenciones: TicketsOcupabilidadDrilldownAccion[];
}

export interface TicketsOcupabilidadDrilldownResumen {
  tickets_distintos: number;
  intervenciones: number;
  /** Duración efectiva sin redondear a horas. */
  segundos_totales: number;
  /** Horas decimales redondeadas por el backend. */
  horas_totales: number;
}

export interface TicketsOcupabilidadDrilldownOut {
  resolutor: string;
  dia: string;
  semana_desde: string;
  /** Total de la celda sin aplicar el buscador local. */
  segundos_celda: number;
  horas_celda: number;
  /** Total de la búsqueda, no únicamente de la página visible. */
  resumen: TicketsOcupabilidadDrilldownResumen;
  items: TicketsOcupabilidadDrilldownTicket[];
  total: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
}
