import type {
  TicketsParallelReportOut, TicketsParallelReportPeriod, TicketsParallelReportRow,
  TicketsParallelReportQuery, TicketsParallelReportMetrics
} from '../../../../models/tickets-manual-updates';

const dias = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'];
const meses = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'];

export type OpcionesVistaMatrizParalela = TicketsParallelReportQuery & {
  periodoOrden?: string | null;
};

type TiempoReporte = Pick<TicketsParallelReportMetrics, 'segundos_totales'>;

export type VistaMatrizParalela = Omit<TicketsParallelReportOut, 'total_general' | 'totales_periodos'> & {
  total_general: TiempoReporte;
  totales_periodos: { periodo: string; metricas: TiempoReporte }[];
};

export function fechaCorta(value: string | null | undefined): string {
  if (!value) return '—';
  const [y, m, d] = value.split('-');
  return d ? d + '/' + m + '/' + y : value;
}

export function etiquetaPeriodo(p: TicketsParallelReportPeriod): string {
  const [y, m, d] = p.periodo.split('-');
  return p.dia_semana ? dias[p.dia_semana - 1] + ' ' + d + '/' + m : (meses[Number(m) - 1] ?? m) + ' ' + y;
}

export function horasUnicas(s: number | null | undefined): string {
  if (s == null || !Number.isFinite(s) || s < 0) return '—';
  const n = Math.floor(s);
  const h = Math.floor(n / 3600);
  const min = Math.floor(n % 3600 / 60);
  const seg = n % 60;
  return [h ? h + 'h' : '', min ? min + 'min' : '', seg ? seg + 's' : ''].filter(Boolean).join(' ') || '0s';
}

export function metricaCelda<M extends TiempoReporte>(celdas: { periodo: string; metricas: M }[], p: TicketsParallelReportPeriod): M | undefined {
  return p.en_rango ? celdas.find(c => c.periodo === p.periodo)?.metricas : undefined;
}

export function cantidadPaginasReporte(primero: TicketsParallelReportOut): number {
  if (primero.pagina !== 1 || !Number.isInteger(primero.tamano) || primero.tamano < 1 ||
      primero.tamano > 100 || !Number.isInteger(primero.total) || primero.total < 0) {
    throw new Error('Paginación del reporte inválida.');
  }
  const paginas = Math.max(1, Math.ceil(primero.total / primero.tamano));
  if (paginas > 1000) throw new Error('El reporte excede el máximo de páginas admitidas. Reduce el rango.');
  return paginas;
}

export function unirPaginasReporte(paginas: TicketsParallelReportOut[]): TicketsParallelReportOut {
  const primero = paginas[0];
  if (!primero || paginas.length !== cantidadPaginasReporte(primero)) {
    throw new Error('No se recibieron todas las páginas del reporte.');
  }
  const firma = (r: TicketsParallelReportOut) => JSON.stringify([
    r.vista, r.semana, r.semanas, r.desde, r.hasta, r.periodo_visible_desde, r.periodo_visible_hasta,
    r.periodos, r.total, r.tamano, r.total_general, r.total_rango, r.totales_periodos
  ]);
  const firmaInicial = firma(primero);
  const filas: TicketsParallelReportRow[] = [];
  const ids = new Set<number>();

  for (const [i, dato] of paginas.entries()) {
    if (dato.pagina !== i + 1 || firma(dato) !== firmaInicial ||
        dato.items.length !== Math.min(primero.tamano, primero.total - i * primero.tamano)) {
      throw new Error('El reporte cambió durante la consulta. Vuelve a intentarlo.');
    }
    for (const fila of dato.items) {
      if (ids.has(fila.usuario_id)) throw new Error('Se encontraron resolutores repetidos en el reporte.');
      ids.add(fila.usuario_id);
      filas.push(fila);
    }
  }
  return { ...primero, items: filas };
}

export async function cargarReporteCompleto(pedir: (pagina: number) => Promise<TicketsParallelReportOut>): Promise<TicketsParallelReportOut> {
  const primero = await pedir(1);
  const paginas = [primero];
  const cantidad = cantidadPaginasReporte(primero);
  for (let pagina = 2; pagina <= cantidad; pagina++) paginas.push(await pedir(pagina));
  return unirPaginasReporte(paginas);
}

function normalizar(valor: string): string {
  return valor.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es').trim();
}

export function crearVistaReporte(matriz: TicketsParallelReportOut, opciones: OpcionesVistaMatrizParalela): VistaMatrizParalela {
  const busqueda = normalizar(opciones.resolutor_busqueda ?? '');
  const filas = matriz.items.filter(r => normalizar(r.resolutor).includes(busqueda));
  const orden = opciones.orden ?? 'segundos';
  const periodoOrden = matriz.periodos.find(p => p.en_rango && p.periodo === opciones.periodoOrden);
  const direccion = opciones.direccion === 'asc' ? 1 : -1;
  const porNombre = (a: TicketsParallelReportRow, b: TicketsParallelReportRow) =>
    a.resolutor.localeCompare(b.resolutor, 'es', { sensitivity: 'base' }) || a.usuario_id - b.usuario_id;

  filas.sort((a, b) => {
    if (periodoOrden) {
      const segundosA = metricaCelda(a.celdas, periodoOrden)?.segundos_totales ?? 0;
      const segundosB = metricaCelda(b.celdas, periodoOrden)?.segundos_totales ?? 0;
      return direccion * (segundosA - segundosB) || porNombre(a, b);
    }
    if (orden === 'resolutor') return direccion * porNombre(a, b);
    const clave = orden === 'tickets' ? 'tickets_paralelos' : 'segundos_totales';
    return direccion * (a.total[clave] - b.total[clave]) || porNombre(a, b);
  });

  const todos = filas.length === matriz.items.length;
  // Los segundos únicos ya fueron calculados por el backend por resolutor.
  // No se suman cruces ni se reconstruyen intervalos; se acumulan horas-persona.
  const total_general = {
    segundos_totales: todos ? matriz.total_general.segundos_totales :
      filas.reduce((s, fila) => s + fila.total.segundos_totales, 0)
  };
  const totales_periodos = matriz.periodos.filter(p => p.en_rango).map(p => ({
    periodo: p.periodo,
    metricas: {
      segundos_totales: todos ? (metricaCelda(matriz.totales_periodos, p)?.segundos_totales ?? 0) :
        filas.reduce((s, fila) => s + (metricaCelda(fila.celdas, p)?.segundos_totales ?? 0), 0)
    }
  }));

  return { ...matriz, items: filas, total: filas.length, pagina: 1, total_general, totales_periodos };
}

export function paginarVistaReporte(reporte: VistaMatrizParalela, pagina: number, tamano: number): VistaMatrizParalela {
  const actual = Math.max(1, Math.min(pagina, Math.max(1, Math.ceil(reporte.total / tamano))));
  return { ...reporte, pagina: actual, tamano, items: reporte.items.slice((actual - 1) * tamano, actual * tamano) };
}

