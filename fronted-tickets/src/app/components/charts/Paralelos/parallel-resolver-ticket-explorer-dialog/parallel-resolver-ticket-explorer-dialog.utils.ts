import { TicketsParallelDrilldownOut, TicketsParallelDrilldownQuery, TicketsParallelDrilldownTicket } from '../../../../models/tickets-manual-updates';
import { tipoParalelo } from '../parallel-ticket-view.utils';

export type ColumnaDrilldown = 'ticket_id' | 'ticket_type' | 'proyecto' | 'prioridad' |
  'primera_coincidencia' | 'ultima_coincidencia' | 'segundos_coincidencia_total' |
  'otros_tickets_paralelos' | 'maximo_tickets_simultaneos' | 'coincidencias' | 'acciones_originales';

export const columnasDrilldown: readonly { clave: ColumnaDrilldown; titulo: string; numerica?: boolean }[] = [
  { clave: 'ticket_id', titulo: 'Ticket ID' },
  { clave: 'ticket_type', titulo: 'Tipo de ticket' },
  { clave: 'proyecto', titulo: 'Proyecto / ALP' },
  { clave: 'prioridad', titulo: 'Prioridad' },
  { clave: 'primera_coincidencia', titulo: 'Primera coincidencia' },
  { clave: 'ultima_coincidencia', titulo: 'Última coincidencia' },
  { clave: 'segundos_coincidencia_total', titulo: 'Tiempo simultáneo', numerica: true },
  { clave: 'otros_tickets_paralelos', titulo: 'Otros tickets', numerica: true },
  { clave: 'maximo_tickets_simultaneos', titulo: 'Máx. simultáneos', numerica: true },
  { clave: 'coincidencias', titulo: 'Coincidencias', numerica: true },
  { clave: 'acciones_originales', titulo: 'Acciones', numerica: true }
];

const collator = new Intl.Collator('es-PE', { sensitivity: 'base', numeric: true });

export function claveTicket(ticket: TicketsParallelDrilldownTicket): string {
  return JSON.stringify([ticket.usuario_id, ticket.ticket_type, ticket.ticket_id]);
}

export function filtrarOrdenarTickets(items: readonly TicketsParallelDrilldownTicket[], busqueda: string,
  columna: ColumnaDrilldown, ascendente: boolean): TicketsParallelDrilldownTicket[] {
  const texto = busqueda.trim().toLocaleLowerCase('es-PE');
  const direccion = ascendente ? 1 : -1;
  const valor = (t: TicketsParallelDrilldownTicket): string | number | null => {
    if (columna === 'ticket_type') return tipoParalelo(t.ticket_type);
    if (columna === 'proyecto') return t.proyecto || t.alp;
    if (columna === 'primera_coincidencia' || columna === 'ultima_coincidencia') {
      return t[columna]?.replace('T', ' ') || null;
    }
    return t[columna];
  };
  return items.filter(t => !texto || t.ticket_id.toLocaleLowerCase('es-PE').includes(texto)).sort((a, b) => {
    const va = valor(a), vb = valor(b);
    if (va == null && vb != null) return 1;
    if (vb == null && va != null) return -1;
    const fecha = columna === 'primera_coincidencia' || columna === 'ultima_coincidencia';
    const resultado = typeof va === 'number' && typeof vb === 'number' ? va - vb :
      fecha ? String(va ?? '').localeCompare(String(vb ?? '')) : collator.compare(String(va ?? ''), String(vb ?? ''));
    return resultado * direccion || collator.compare(a.ticket_id, b.ticket_id) ||
      collator.compare(a.ticket_type, b.ticket_type) || a.usuario_id - b.usuario_id;
  });
}

export function cantidadPaginasDrilldown(primera: TicketsParallelDrilldownOut, consulta: TicketsParallelDrilldownQuery): number {
  if (primera.pagina !== 1 || !Number.isInteger(primera.total) || primera.total < 0 ||
      !Number.isInteger(primera.tamano) || primera.tamano < 1 || primera.tamano > 100 ||
      primera.usuario_id !== consulta.usuario_id || (primera.periodo_desde ?? primera.desde) !== consulta.periodo_desde ||
      (primera.periodo_hasta ?? primera.hasta) !== consulta.periodo_hasta || !primera.metricas) {
    throw new Error('Respuesta de exploración no válida.');
  }
  return Math.max(1, Math.ceil(primera.total / primera.tamano));
}

export function unirPaginasDrilldown(primera: TicketsParallelDrilldownOut, restantes: TicketsParallelDrilldownOut[],
  consulta: TicketsParallelDrilldownQuery): TicketsParallelDrilldownOut {
  const paginas = cantidadPaginasDrilldown(primera, consulta);
  if (restantes.length + 1 !== paginas) throw new Error('Faltan páginas de la celda.');
  const items: TicketsParallelDrilldownTicket[] = [];
  const claves = new Set<string>();
  for (const [i, pagina] of [primera, ...restantes].entries()) {
    if (pagina.pagina !== i + 1 || pagina.total !== primera.total || pagina.tamano !== primera.tamano ||
        pagina.usuario_id !== primera.usuario_id || (pagina.periodo_desde ?? pagina.desde) !== consulta.periodo_desde ||
        (pagina.periodo_hasta ?? pagina.hasta) !== consulta.periodo_hasta || pagina.desde !== primera.desde || pagina.hasta !== primera.hasta ||
        !pagina.metricas || (Object.keys(primera.metricas) as (keyof typeof primera.metricas)[])
          .some(k => primera.metricas[k] !== pagina.metricas[k]) ||
        pagina.items.length !== Math.min(primera.tamano, primera.total - i * primera.tamano)) {
      throw new Error('La celda cambió durante la carga de páginas.');
    }
    for (const ticket of pagina.items) {
      const clave = claveTicket(ticket);
      if (ticket.usuario_id !== primera.usuario_id || claves.has(clave)) throw new Error('Ticket duplicado o fuera de la celda.');
      claves.add(clave);
      items.push(ticket);
    }
  }
  return { ...primera, items };
}
