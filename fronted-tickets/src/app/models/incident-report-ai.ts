import type {
  IncidentConsolidatedDashboardFilters,
  IncidentConsolidatedVolumenItem,
  IncidentConsolidatedKPI,
  IncidentConsolidatedProyectoItem,
  IncidentConsolidatedTopProyectos,
  IncidentConsolidatedIncidentesPorcentajesOut,
} from './incident-consolidated';

// Contrato HTTP de los reportes ejecutivos R01–R04 (FastAPI).
// Los agregados se envían tal como llegan de sus endpoints GET.
export type IncidentReportIACode = 'R01' | 'R02' | 'R03' | 'R04';

export interface IncidentReportIAAvailability {
  readonly fecha_min: string | null;
  readonly fecha_max: string | null;
}

export type IncidentReportR01IAFilters = Omit<IncidentConsolidatedDashboardFilters, 'periodo'>;

type GlobalReportFilters = Pick<IncidentConsolidatedDashboardFilters,
  'prioridad' | 'motivo_estado' | 'motivo_resolucion' | 'grupo_resolutor' | 'proyectos_excluidos'>
  & Required<Pick<IncidentConsolidatedDashboardFilters, 'desde' | 'hasta'>>;

export type IncidentReportR02IAFilters = GlobalReportFilters;
export type IncidentReportR03IAFilters = GlobalReportFilters & { proyecto: string };
export type IncidentReportR04IAFilters = GlobalReportFilters & { proyecto?: string };

export interface IncidentReportR01IASources {
  readonly volumen: readonly IncidentConsolidatedVolumenItem[];
  readonly disponibilidad: IncidentReportIAAvailability;
}

export interface IncidentReportR02IASources extends IncidentReportR01IASources {
  readonly kpis: IncidentConsolidatedKPI;
  readonly proyectos: readonly IncidentConsolidatedProyectoItem[];
  readonly top: IncidentConsolidatedTopProyectos;
}

export interface IncidentReportR03IASources {
  readonly kpis: IncidentConsolidatedKPI;
  readonly top: IncidentConsolidatedTopProyectos;
  readonly disponibilidad: IncidentReportIAAvailability;
}

export interface IncidentReportR04IASources {
  readonly porcentajes: IncidentConsolidatedIncidentesPorcentajesOut;
}

interface IncidentReportIARequest<R extends IncidentReportIACode, F, D> {
  readonly reporte: R;
  readonly filtros: Readonly<F>;
  readonly datos: D;
}

export type IncidentReportR01IAIn = IncidentReportIARequest<'R01', IncidentReportR01IAFilters, IncidentReportR01IASources>;
export type IncidentReportR02IAIn = IncidentReportIARequest<'R02', IncidentReportR02IAFilters, IncidentReportR02IASources>;
export type IncidentReportR03IAIn = IncidentReportIARequest<'R03', IncidentReportR03IAFilters, IncidentReportR03IASources>;
export type IncidentReportR04IAIn = IncidentReportIARequest<'R04', IncidentReportR04IAFilters, IncidentReportR04IASources>;
export type IncidentReportIAIn = IncidentReportR01IAIn | IncidentReportR02IAIn | IncidentReportR03IAIn | IncidentReportR04IAIn;

// La API nunca devuelve origen=reglas. El fallback pertenece al frontend.
export interface IncidentReportIAOut<R extends IncidentReportIACode = IncidentReportIACode> {
  readonly origen: 'ia';
  readonly modelo: string;
  readonly reporte: R;
  readonly hallazgos: readonly string[];
  readonly conclusion: string;
  readonly recomendaciones: readonly string[];
  readonly advertencia: string | null;
}

export type IncidentReportIAFallbackCode =
  | 'REPORTE_IA_NO_DISPONIBLE'
  | 'REPORTE_IA_TIMEOUT'
  | 'REPORTE_IA_ERROR_CONEXION'
  | 'REPORTE_IA_ERROR_GATEWAY'
  | 'REPORTE_IA_RESPUESTA_INVALIDA';

export type IncidentReportIAFailure =
  | { readonly accion: 'reglas'; readonly codigo: IncidentReportIAFallbackCode }
  | { readonly accion: 'actualizar'; readonly codigo: 'REPORTE_DATOS_DESACTUALIZADOS' }
  | { readonly accion: 'bloquear'; readonly codigo: 'REPORTE_SOLICITUD_INVALIDA' | 'REPORTE_ACCESO_DENEGADO' | 'REPORTE_ERROR_NO_CLASIFICADO' };

// Metadatos locales del PNG, no forman parte del cuerpo POST.
// Ausencia de narrativa en modelos históricos = reglas TypeScript.
export type IncidentReportNarrativeMetadata =
  | { readonly origen: 'ia'; readonly modelo: string; readonly advertencia: string | null }
  | { readonly origen: 'reglas'; readonly modelo: null; readonly advertencia: string | null;
      readonly motivoFallback?: IncidentReportIAFallbackCode };
