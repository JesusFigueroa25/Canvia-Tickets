/** Contrato del backend /n1-cedsp. Fechas civiles ISO: YYYY-MM-DD. */
export const N1_CEDSP_TORRES = ['APLICACIONES SAP', 'BASE DE DATOS Y EBS'] as const;
export type N1CedspTorreOperativa = typeof N1_CEDSP_TORRES[number];
export type N1CedspDimension = 'resolutor' | 'proyecto';
export type N1CedspMetrica = 'horas_totales' | 'tickets';

export interface N1CedspDashboardFilters {
  desde?: string;
  hasta?: string;
  grupo_resolutor?: readonly N1CedspTorreOperativa[];
  proyectos?: readonly string[];
  todos_proyectos?: boolean;
}

export interface N1CedspEspecialista {
  id: number;
  nombre: string;
  torre_operativa: N1CedspTorreOperativa;
  cargo: string;
}

export interface N1CedspFiltersOut {
  torre_n1: string;
  grupos_resolutores: N1CedspTorreOperativa[];
  grupos_predeterminados: N1CedspTorreOperativa[];
  resolutores: N1CedspEspecialista[];
  proyectos: string[];
  fecha_min: string | null;
  fecha_max: string | null;
  desde_predeterminado: string | null;
  hasta_predeterminado: string | null;
  desde: string | null;
  hasta: string | null;
}

export interface N1CedspResumen {
  tickets_distintos: number;
  acciones: number;
  segundos_totales: number;
  horas_totales: number;
  proyectos_distintos: number;
  resolutores_distintos: number;
}

export interface N1CedspKPIOut {
  total_tickets: number;
  segundos_totales: number;
  horas_totales: number;
  total_resolutores: number;
  promedio_horas: number;
  promedio_segundos: number;
  promedio_tickets: number;
  total_intervenciones: number;
  total_proyectos: number;
  meses_con_actividad: number;
  tickets_acumulados_mes: number;
  desde: string | null;
  hasta: string | null;
}

export interface N1CedspVolumenItem {
  anio: number;
  mes: number;
  periodo: string;
  tickets: number;
  acciones: number;
  segundos_totales: number;
  horas_totales: number;
  resolutores_distintos: number;
  proyectos_distintos: number;
}

export interface N1CedspMatrizFila {
  clave: string;
  nombre: string;
  resolutor_id: number | null;
  torre_operativa: N1CedspTorreOperativa | null;
  cargo: string | null;
  /** DISTINCT sobre el rango completo de esta fila, no suma mensual. */
  total: N1CedspResumen;
  tickets_acumulados_mes: number;
  mensual: N1CedspVolumenItem[];
}

export interface N1CedspMatrizOut {
  dimension: N1CedspDimension;
  desde: string | null;
  hasta: string | null;
  periodos: string[];
  /** DISTINCT global independiente de las filas y los meses. */
  resumen: N1CedspResumen;
  totales_mensuales: N1CedspVolumenItem[];
  tickets_acumulados_mes: number;
  tickets_acumulados_celdas: number;
  filas: N1CedspMatrizFila[];
  total: number;
}

export interface N1CedspIntervencion {
  Report_Time_ID: number;
  Ticket_ID: string;
  Ticket_type: string | null;
  Fecha_Creacion: string;
  Proyecto: string | null;
  proyecto_agrupado: string;
  Grupo_Resolutor: string | null;
  grupo_resolutor_original: string | null;
  Nombre_Resolutor: string | null;
  resolutor_id: number;
  resolutor: string;
  torre_operativa: N1CedspTorreOperativa;
  Autor_created: string | null;
  Categorizacion_Nivel_1: string | null;
  Categorizacion_Nivel_2: string | null;
  Categorizacion_Nivel_3: string | null;
  Prioridad: string | null;
  Descripcion: string | null;
  Estado: string | null;
  Motivo: string | null;
  Action_Start_Date: string;
  Action_End_Date: string | null;
  Segundos: number;
  Minutos: number;
  Horas: number;
  Segundos_Originales: number | null;
  Minutos_Originales: number | null;
  Horas_Originales: number;
}

export interface N1CedspExploradorConsulta {
  resolutor_id?: number;
  periodo?: string;
  buscar_ticket?: string;
  pagina?: number;
  tamano?: number;
}

export interface N1CedspExploradorOut {
  resumen: N1CedspResumen;
  items: N1CedspIntervencion[];
  total: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
  periodos_disponibles: string[];
  resolutores_disponibles: N1CedspEspecialista[];
}

/** Evento que podrán emitir los hijos de la matriz y el gráfico. */
export interface N1CedspDetalleResolutor {
  resolutor_id: number;
  periodo?: string;
}



export interface N1CedspTicketAgrupado {
  Ticket_ID: string;
  Ticket_type: string | null;
  proyecto_agrupado: string;
  resolutor: string;
  acciones: number;
  primer_inicio: string;
  ultimo_fin: string | null;
  segundos_totales: number;
  horas_totales: number;
  Prioridad: string | null;
  Estado: string | null;
}

export interface N1CedspExploradorAgrupadoConsulta extends N1CedspExploradorConsulta {
  tipo_ticket?: string;
}

export interface N1CedspExploradorAgrupadoOut extends Omit<N1CedspExploradorOut, 'items'> {
  items: N1CedspTicketAgrupado[];
  tipos_ticket_disponibles?: string[];
}

export interface N1CedspDetalleTicketOut {
  ticket_id: string;
  resumen: N1CedspResumen;
  items: N1CedspIntervencion[];
  total: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
}

export interface N1CedspDetalleTicketConsulta extends Omit<N1CedspExploradorConsulta, 'buscar_ticket'> {
  ticket_id: string;
  tipo_ticket?: string;
}
