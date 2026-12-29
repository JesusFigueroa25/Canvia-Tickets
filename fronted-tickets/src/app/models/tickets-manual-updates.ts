import { ImportResultado } from './import-result';
export type TicketsManualUpdatesImportOut = ImportResultado & {
    tipo: 'tickets_manual_updates';
    tabla_staging: 'stg_tickets_manual_updates';
    tabla_destino: 'tickets_manual_updates';
    lote_id: string;
    filas_excel: number;
    filas_procesadas: number;
    filas_staging: number;
    duplicados: number;
    nuevos: number;
    modificados: number;
    sin_cambios: number;
    tickets_distintos: number;
    filas_ticket_repetido: number;
    mensaje: string;
};

export type TipoTicketParalelo = 'Incident' | 'Service Request' | 'Task Ticket';

/** Fechas YYYY-MM-DD, referidas al intervalo efectivo de atención. */
export interface TicketsParallelDashboardFilters {
    desde?: string | null;
    hasta?: string | null;
    /** undefined: grupo por defecto; null o '': todos los grupos. */
    grupo_resolutor?: string | null;
    prioridad?: string | null;
    motivo?: string | null;
    proyectos?: string[];
    todos_proyectos?: boolean;
    ticket_type?: TipoTicketParalelo | null;
    /** Por defecto true. false excluye las tareas de ambos lados del cálculo. */
    incluir_tareas?: boolean;
}

export interface TicketsParallelFilters {
    fecha_min: string | null;
    fecha_max: string | null;
    grupos_resolutores: string[];
    prioridades: string[];
    motivos: string[];
    proyectos: string[];
    tipos_ticket: TipoTicketParalelo[];
}

/** Métricas de atenciones (Ticket_ID + identidad del resolutor) en el rango. */
export interface TicketsParallelTemporalMetrics {
    acciones_originales: number;
    tickets_evaluados: number;
    tickets_paralelos: number;
    coincidencias: number;
    periodos_unicos: number;
    segundos_minimo: number;
    segundos_maximo: number;
    segundos_totales: number;
    horas_simultaneidad: number;
    max_simultaneos: number;
    resolutores_evaluados: number;
    resolutores_con_paralelismo: number;
    porcentaje_paralelismo: number;
}

export interface TicketsParallelKPI extends TicketsParallelTemporalMetrics {
    total_tickets_paralelos: number;
    total_resolutores: number;
    total_proyectos: number;
}

export interface TicketsParallelMonthlyItem {
    periodo: string;
    incidentes_evaluados: number;
    incidentes_paralelos: number;
    requerimientos_evaluados: number;
    requerimientos_paralelos: number;
    tareas_evaluadas: number;
    tareas_paralelas: number;
    total_evaluados: number;
    total_paralelos: number;
    segundos_totales: number;
    horas_simultaneidad: number;
}

export interface TicketsParallelCountItem {
    periodo: string;
    incidentes_paralelos: number;
    requerimientos_paralelos: number;
    tareas_paralelas: number;
    total_paralelos: number;
}

export interface TicketsParallelResolverItem extends TicketsParallelCountItem {
    resolutor: string;
}

export interface TicketsParallelProjectItem extends TicketsParallelCountItem {
    proyecto: string;
    alp: string | null;
}

export interface TicketsParallelTicketItem {
    ticket_id: string;
    ticket_type: TipoTicketParalelo;
    /** Identidad canónica activa del especialista que registró la atención en Report Times. */
    resolutor: string;
    usuario_id?: number | null;
    /** @deprecated Alias de compatibilidad V1; V2 no valida propietario ni padre. */
    resolutor_padre?: string | null;
    /** @deprecated Alias para componentes heredados, no representa vínculo padre-tarea. */
    origen_atencion?: 'Directa' | 'Mediante tareas' | 'Mixta' | null;
    /** @deprecated En V2 cada tarea es un ticket independiente. */
    cantidad_tareas_paralelas?: number | null;
    proyecto: string | null;
    alp: string | null;
    prioridad: string | null;
    motivo: string | null;
    descripcion: string | null;
    fuente_metadatos: string;
    otros_tickets_paralelos: number;
    maximo_tickets_simultaneos: number;
    coincidencias: number;
    primera_coincidencia: string;
    ultima_coincidencia: string;
    /** Suma de intervalos únicos del ticket; no es la diferencia entre fechas extremas. */
    segundos_coincidencia_total?: number;
}

/** pagina empieza en 1. La unidad de total depende del endpoint. */
export interface TicketsParallelPage<T> {
    items: T[];
    total: number;
    pagina: number;
    tamano: number;
}

/** Métricas de intervalos únicos de paralelismo por resolutor vigente. */
export interface TicketsParallelResolverDurationItem {
    resolutor: string;
    usuario_id?: number | null;
    /** Tickets distintos presentes en los periodos seleccionados. */
    tickets_distintos: number;
    /** Parejas no dirigidas e intervalos de cruce distintos, no relaciones duplicadas A→B y B→A. */
    coincidencias: number;
    /** Tramos temporales continuos con al menos dos tickets distintos simultáneos. */
    periodos_unicos: number;
    segundos_minimo: number;
    segundos_maximo: number;
    /** Suma de tramos temporales únicos sin duplicaciones. */
    segundos_totales: number;
    primera_coincidencia: string;
    ultima_coincidencia: string;
}

export type TicketsParallelResolverDurationPage = TicketsParallelPage<TicketsParallelResolverDurationItem>;

/** total: resolutores distintos, items: todos sus meses de la página. */
export type TicketsParallelResolverPage = TicketsParallelPage<TicketsParallelResolverItem>;
/** total: proyectos distintos por nombre completo, no ALP. */
export type TicketsParallelProjectPage = TicketsParallelPage<TicketsParallelProjectItem>;
/** total: filas ticket-resolutor, no tickets únicos. */
export type TicketsParallelTicketsOut = TicketsParallelPage<TicketsParallelTicketItem>;

export interface TicketsParallelEvidenceItem {
    rol: 'Seleccionado' | 'Relacionado';
    /** @deprecated Alias V1: en V2 es el mismo ID que ticket_origen. */
    ticket_padre: string;
    ticket_origen: string;
    tipo_origen: string;
    report_time_id: number;
    resolutor_original: string;
    grupo_resolutor: string | null;
    inicio_original: string;
    fin_original: string;
    estado_origen: string | null;
    motivo_origen: string | null;
    descripcion_origen: string | null;
}

export interface TicketsParallelDetailItem {
    ticket_relacionado: string;
    tipo_relacionado: TipoTicketParalelo;
    /** @deprecated Alias V1, no representa propiedad en V2. */
    resolutor_padre_relacionado?: string | null;
    proyecto_relacionado: string | null;
    alp_relacionado: string | null;
    prioridad_relacionada: string | null;
    motivo_relacionado: string | null;
    descripcion_relacionada: string | null;
    fuente_metadatos: string;
    resolutor: string;
    inicio_paralelo: string;
    fin_paralelo: string;
    segundos_paralelo: number;
    minutos_paralelo: number;
    evidencia: TicketsParallelEvidenceItem[];
}

export interface TicketsParallelDetailOut {
    ticket: TicketsParallelTicketItem;
    coincidencias: TicketsParallelDetailItem[];
}


// Contratos V2 del reporte y exploración. Las fechas son civiles YYYY-MM-DD,
// y los datetimes se conservan como strings para no aplicar conversiones de zona horaria.
export type VistaReporteParalelo = 'semanal' | 'mensual';
export type OrdenReporteParalelo = 'tickets' | 'segundos' | 'resolutor';
export type DireccionReporteParalelo = 'asc' | 'desc';
export type OrdenDrilldownParalelo = 'tiempo' | 'ticket' | 'coincidencias';

export interface TicketsParallelReportMetrics extends TicketsParallelTemporalMetrics {
    incidentes_paralelos: number;
    requerimientos_paralelos: number;
    tareas_paralelas: number;
}

export interface TicketsParallelReportPeriod {
    periodo: string;
    desde: string | null;
    hasta: string | null;
    en_rango: boolean;
    /** ISO: lunes=1, domingo=7. null en vista mensual. */
    dia_semana: number | null;
}

export interface TicketsParallelReportWeek extends TicketsParallelReportPeriod {
    lunes: string;
    metricas: TicketsParallelReportMetrics;
}

export interface TicketsParallelReportCell {
    periodo: string;
    metricas: TicketsParallelReportMetrics;
}

export interface TicketsParallelReportRow {
    usuario_id: number;
    resolutor: string;
    celdas: TicketsParallelReportCell[];
    /** Total recalculado por backend; no sumar conteos de celdas. */
    total: TicketsParallelReportMetrics;
}

export interface TicketsParallelReportOut extends TicketsParallelPage<TicketsParallelReportRow> {
    vista: VistaReporteParalelo;
    desde: string | null;
    hasta: string | null;
    semana: string | null;
    semanas: TicketsParallelReportWeek[];
    periodo_visible_desde: string | null;
    periodo_visible_hasta: string | null;
    periodos: TicketsParallelReportPeriod[];
    totales_periodos: TicketsParallelReportCell[];
    /** Totales de la vista visible antes de paginar. */
    total_general: TicketsParallelReportMetrics;
    /** Totales de todo el rango filtrado. */
    total_rango: TicketsParallelReportMetrics;
}

export interface TicketsParallelReportQuery {
    vista?: VistaReporteParalelo;
    /** Lunes ISO, únicamente si vista=semanal. */
    semana?: string | null;
    resolutor_busqueda?: string;
    pagina?: number;
    tamano?: number;
    orden?: OrdenReporteParalelo;
    direccion?: DireccionReporteParalelo;
    /** Solo para exportaciones que requieren el padrón activo completo. Por defecto false. */
    incluir_resolutores_sin_paralelismo?: boolean;
}

export interface TicketsParallelContextPeriod {
    periodo_desde: string;
    periodo_hasta: string;
}

export interface TicketsParallelDrilldownQuery extends TicketsParallelContextPeriod {
    usuario_id: number;
    pagina?: number;
    tamano?: number;
    ticket_busqueda?: string;
    orden?: OrdenDrilldownParalelo;
}

export interface TicketsParallelDrilldownTicket extends TicketsParallelTicketItem {
    usuario_id: number;
    estado: string | null;
    segundos_coincidencia_total: number;
    acciones_originales: number;
}

export interface TicketsParallelDrilldownOut extends TicketsParallelPage<TicketsParallelDrilldownTicket>, TicketsParallelContextPeriod {
    usuario_id: number;
    resolutor: string;
    desde: string;
    hasta: string;
    /** Métricas completas de la celda, independientes del buscador y paginación. */
    metricas: TicketsParallelReportMetrics;
}

export interface TicketsParallelOriginalAction {
    report_time_id: number;
    ticket_id: string;
    ticket_type: TipoTicketParalelo;
    usuario_id: number;
    resolutor_original: string;
    grupo_resolutor: string | null;
    inicio_original: string;
    fin_original: string;
    inicio_periodo: string;
    fin_periodo: string;
    segundos_originales: number;
    segundos_en_periodo: number;
    segundos_coincidencia: number;
    estado: string | null;
    motivo: string | null;
    proyecto: string | null;
    prioridad: string | null;
    descripcion: string | null;
}

/** El detalle sin periodo omite estos campos; con periodo devuelve las acciones originales. */
export interface TicketsParallelDetailContextOut extends TicketsParallelDetailOut {
    periodo_desde?: string | null;
    periodo_hasta?: string | null;
    acciones_originales?: TicketsParallelOriginalAction[] | null;
}

