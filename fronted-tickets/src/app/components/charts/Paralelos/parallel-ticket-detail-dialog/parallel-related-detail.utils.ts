import type {
  TicketsParallelContextPeriod, TicketsParallelDashboardFilters, TicketsParallelDetailContextOut,
  TicketsParallelDetailItem, TicketsParallelOriginalAction, TicketsParallelTicketItem
} from '../../../../models/tickets-manual-updates';

export interface DetalleRelacionado {
  ticket: TicketsParallelTicketItem;
  acciones: TicketsParallelOriginalAction[];
  idsCruce: Set<number>;
  segundosTotal: number;
  segundosAcciones: number;
  segundosSimultaneos: number;
  estado: string | null;
  ampliado: boolean;
}

/** Solo la selección por metadatos puede excluir un extremo válido del cruce.
 *  No se amplían fechas, grupo, tipos admitidos ni identidad del especialista. */
export function filtrosSinSeleccion(f: TicketsParallelDashboardFilters): TicketsParallelDashboardFilters | null {
  if (!f.prioridad?.trim() && !f.motivo?.trim() && (f.todos_proyectos || !f.proyectos?.length)) return null;
  return { ...f, prioridad: null, motivo: null, proyectos: [], todos_proyectos: true };
}

const fecha = (s: string) => s.replace(' ', 'T');
const segundos = (n: number) => Number.isFinite(n) && n >= 0;

export function prepararDetalleRelacionado(
  d: TicketsParallelDetailContextOut, base: TicketsParallelTicketItem,
  cruce: TicketsParallelDetailItem, periodo: TicketsParallelContextPeriod, ampliado: boolean
): DetalleRelacionado {
  const t = d.ticket;
  if (t.ticket_id !== cruce.ticket_relacionado || t.ticket_type !== cruce.tipo_relacionado ||
    t.resolutor !== cruce.resolutor || t.resolutor !== base.resolutor ||
    (base.usuario_id != null && t.usuario_id !== base.usuario_id) ||
    d.periodo_desde !== periodo.periodo_desde || d.periodo_hasta !== periodo.periodo_hasta ||
    !segundos(t.segundos_coincidencia_total ?? NaN)) {
    throw new Error('Detalle fuera del contexto solicitado.');
  }
  // El cruce inverso debe existir en el detalle solicitado. No se calcula otro intervalo en Angular.
  const inverso = d.coincidencias.find(c => c.ticket_relacionado === base.ticket_id &&
    c.tipo_relacionado === base.ticket_type && c.resolutor === base.resolutor &&
    fecha(c.inicio_paralelo) === fecha(cruce.inicio_paralelo) &&
    fecha(c.fin_paralelo) === fecha(cruce.fin_paralelo) &&
    c.segundos_paralelo === cruce.segundos_paralelo);
  if (!inverso) throw new Error('El cruce seleccionado ya no coincide con el resultado del servidor.');
  const evidencias = (cruce.evidencia ?? []).filter(e => e.rol === 'Relacionado' && e.ticket_origen === t.ticket_id);
  const idsCruce = new Set(evidencias.map(e => e.report_time_id));
  const idsInversos = new Set((inverso.evidencia ?? []).filter(e =>
    e.rol === 'Seleccionado' && e.ticket_origen === t.ticket_id).map(e => e.report_time_id));
  if (!idsCruce.size || idsCruce.size !== idsInversos.size || [...idsCruce].some(id => !idsInversos.has(id))) {
    throw new Error('Evidencia del cruce incompleta o modificada.');
  }
  if (!Array.isArray(d.acciones_originales) || !d.acciones_originales.length || !Number.isSafeInteger(t.usuario_id)) {
    throw new Error('No se recuperaron las acciones originales.');
  }
  const mapa = new Map<number, TicketsParallelOriginalAction>();
  for (const a of d.acciones_originales) {
    if (a.ticket_id !== t.ticket_id || a.usuario_id !== t.usuario_id ||
      !Number.isSafeInteger(a.report_time_id) ||
      !segundos(a.segundos_originales) || a.segundos_originales <= 0 ||
      !segundos(a.segundos_en_periodo) || a.segundos_en_periodo <= 0 ||
      !segundos(a.segundos_coincidencia) || a.segundos_en_periodo > a.segundos_originales ||
      a.segundos_coincidencia > a.segundos_en_periodo) throw new Error('Acción inválida o fuera de contexto.');
    const existente = mapa.get(a.report_time_id);
    if (existente && (existente.inicio_original !== a.inicio_original ||
      existente.fin_original !== a.fin_original || existente.segundos_originales !== a.segundos_originales ||
      existente.segundos_en_periodo !== a.segundos_en_periodo ||
      existente.segundos_coincidencia !== a.segundos_coincidencia)) throw new Error('Acción inconsistente.');
    if (!existente) mapa.set(a.report_time_id, a);
  }
  if (evidencias.some(e => {
    const a = mapa.get(e.report_time_id);
    return !a || fecha(a.inicio_original) !== fecha(e.inicio_original) ||
      fecha(a.fin_original) !== fecha(e.fin_original) || a.segundos_coincidencia <= 0;
  })) throw new Error('Las acciones originales no corresponden a la evidencia.');
  const acciones = [...mapa.values()].sort((a, b) =>
    fecha(a.inicio_original).localeCompare(fecha(b.inicio_original)) ||
    fecha(a.fin_original).localeCompare(fecha(b.fin_original)) || a.report_time_id - b.report_time_id);
  const ultima = acciones.reduce((a, b) =>
    (fecha(a.fin_original).localeCompare(fecha(b.fin_original)) ||
      fecha(a.inicio_original).localeCompare(fecha(b.inicio_original)) ||
      a.report_time_id - b.report_time_id) > 0 ? a : b);
  return {
    ticket: t, acciones, idsCruce, ampliado, estado: ultima.estado,
    segundosTotal: acciones.reduce((n, a) => n + a.segundos_en_periodo, 0),
    segundosAcciones: acciones
      .filter(a => idsCruce.has(a.report_time_id))
      .reduce((n, a) => n + a.segundos_originales, 0),
    segundosSimultaneos: cruce.segundos_paralelo
  };
}

