/** Contratos comunes: Tickets histórico (sin metrica) y Horas (PRD 1.1). */
export type ResolutorMetrica = 'tickets' | 'horas';
export type ResolutorEstadoIdentidad = 'todos' | 'exacta' | 'unica' | 'ambigua' | 'sin_correspondencia';

export interface ResolutorIdentidadHora {
  nombre_resolutor: string;
  nombre_resolutor_asignado: string | null;
  estado_asignado: 'unica' | 'ambigua' | 'sin_correspondencia';
  candidatos_asignados: string[];
}

/** Campos exclusivos de Horas, opcionales para no cambiar los consumidores de Tickets. */
export interface ResolutorMetadatosHoras {
  metrica?: 'horas';
  total_general_segundos?: number;
  total_general_horas?: number;
  opciones_resolutores?: string[];
  identidades_resolutores?: ResolutorIdentidadHora[];
  estado_resolutor?: ResolutorEstadoIdentidad;
  resolutor_horas?: string | null;
  candidatos_resolutor?: string[];
}

export interface ResolutorPeriodoItem {
  anio: number;
  mes: number;
  periodo: string;
}

export interface ResolutorMesItem {
  periodo: string;
  tickets: number;
  segundos?: number;
  horas?: number;
}

export interface ResolutorRendimientoItem {
  nombre_resolutor: string;
  total_tickets: number;
  total_segundos?: number;
  total_horas?: number;
  identidad?: ResolutorIdentidadHora;
  mensual: ResolutorMesItem[];
}

/** Tabla paginada: GET /rendimiento-resolutores */
export interface ResolutorRendimientoOut extends ResolutorMetadatosHoras {
  periodos: ResolutorPeriodoItem[];
  resolutores: ResolutorRendimientoItem[];
  totales_mensuales: ResolutorMesItem[];
  total_general: number;
  total_resolutores: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
}

/** Gráfico Top: GET /tickets-por-resolutor */
export interface ResolutorTicketsPorResolutorOut extends ResolutorMetadatosHoras {
  totales_mensuales?: ResolutorMesItem[];
  total_resolutores?: number;
  total_general: number;
  limite: number;
  periodos: ResolutorPeriodoItem[];
  resolutores: ResolutorRendimientoItem[];
}

