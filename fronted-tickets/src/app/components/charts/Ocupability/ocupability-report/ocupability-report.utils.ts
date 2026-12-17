import type {
  TicketsOcupabilidadFiltros, TicketsOcupabilidadKPIOut,
  TicketsOcupabilidadConsultaTabla, TicketsOcupabilidadTablaOut
} from '../../../../models/tickets-report-times';

export interface OcupabilityReportData {
  filtros: TicketsOcupabilidadFiltros;
  consulta: TicketsOcupabilidadConsultaTabla;
  kpis: TicketsOcupabilidadKPIOut;
  tabla: TicketsOcupabilidadTablaOut;
  generadoEn: string;
  fechaMin: string | null;
  fechaMax: string | null;
}
export type ColorHora = 'sin-datos' | 'bajo' | 'normal' | 'alto';
const DIA = 86400000;
export function fechaCorta(iso: string): string {
  return /^\d{4}-\d{2}-\d{2}$/.test(iso) ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : iso;
}
export function fechaLima(fecha: Date): string {
  const p = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Lima', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(fecha);
  const valor = (t: string) => p.find(x => x.type === t)?.value ?? '';
  return `${valor('year')}-${valor('month')}-${valor('day')}`;
}
export function sumarDias(iso: string, dias: number): string {
  return new Date(Date.parse(`${iso}T00:00:00Z`) + dias * DIA).toISOString().slice(0, 10);
}
export function dentro(iso: string, d: OcupabilityReportData): boolean {
  const f = d.filtros;
  return (!f.desde || iso >= f.desde) && (!f.hasta || iso <= f.hasta) &&
    (!f.periodo || iso.startsWith(f.periodo));
}
export function diasReferencia(periodo: string, d: OcupabilityReportData): number {
  if (d.consulta.granularidad === 'semanal') return dentro(periodo, d) ? 1 : 0;
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(periodo)) return 0;
  if (d.filtros.periodo && d.filtros.periodo !== periodo) return 0;
  const [a, m] = periodo.split('-').map(Number);
  const fin = new Date(Date.UTC(a, m, 0)).toISOString().slice(0, 10);
  const inicio = [periodo + '-01', d.filtros.desde, d.fechaMin].filter((v): v is string => !!v).sort().at(-1)!;
  const hasta = [fin, d.filtros.hasta, d.fechaMax].filter((v): v is string => !!v).sort()[0];
  let dias = 0;
  for (let t = Date.parse(inicio + 'T00:00:00Z'); t <= Date.parse(hasta + 'T00:00:00Z'); t += DIA) {
    const dia = new Date(t).getUTCDay();
    if (dia >= 1 && dia <= 5) dias++;
  }
  return dias;
}
// Políticas exclusivas del reporte PNG; no modifican la matriz ni el backend.
export const UMBRALES_REPORTE = {
  regular: { minimo: 7.5, maximo: 9 },
  practicante: { minimo: 5, maximo: 7.5 }
} as const;

function nombreClave(nombre: string): string {
  return nombre.normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .trim().replace(/\s+/g, ' ').toLowerCase();
}

const PRACTICANTES = new Set([
  'pedro david rey valdiviezo',
  'pedro tello rosales'
]);
const EXCLUIDOS_PNG = new Set(['ledy fonseca bustamante']);

export function esPracticanteReporte(nombre: string): boolean {
  return PRACTICANTES.has(nombreClave(nombre));
}

/** Clasificación de horas registradas; no representa asistencia ni productividad medida. */
export function colorHora(horas: number, dias = 1, nombre = ''): ColorHora {
  if (!Number.isFinite(horas) || horas <= 0 || !Number.isFinite(dias) || dias <= 0) return 'sin-datos';
  const umbral = UMBRALES_REPORTE[esPracticanteReporte(nombre) ? 'practicante' : 'regular'];
  if (horas < umbral.minimo * dias) return 'bajo';
  if (horas > umbral.maximo * dias) return 'alto';
  return 'normal';
}

function horasDesdeSegundos(segundos: number): number {
  // Centésimas de hora, redondeo positivo half-up, como el backend.
  const centesimas = segundos / 36;
  return Math.round(centesimas + Number.EPSILON * Math.max(1, centesimas)) / 100;
}

/** Recibe la matriz completa ya validada por el padre; nunca muta los datos de la API. */
export function prepararTablaReporte(t: TicketsOcupabilidadTablaOut): TicketsOcupabilidadTablaOut {
  const items = t.items.filter(f => !EXCLUIDOS_PNG.has(nombreClave(f.nombre)));
  // Si no hay exclusiones, conservar exactamente los agregados del backend.
  if (items.length === t.items.length) return t;

  const segundos_columnas: Record<string, number> = Object.fromEntries(
    t.columnas.map(c => [c, items.reduce((s, f) => s + (f.segundos[c] ?? 0), 0)])
  );
  const totales_columnas = Object.fromEntries(t.columnas.map(c => [c, horasDesdeSegundos(segundos_columnas[c])]));
  const segundos_total_filtrado = items.reduce((s, f) => s + f.segundos_totales, 0);
  return {
    ...t, items, segundos_columnas, totales_columnas,
    segundos_total_filtrado,
    horas_total_filtrado: horasDesdeSegundos(segundos_total_filtrado),
    total_entidades: items.length,
    total_paginas: items.length ? 1 : 0
  };
}
export function anchoReporte(columnas: number): number {
  return Math.max(1400, 420 + columnas * 94);
}
export function validarTablaReporte(t: TicketsOcupabilidadTablaOut, q: TicketsOcupabilidadConsultaTabla): void {
  if (t.granularidad !== q.granularidad || (q.granularidad === 'semanal' && t.semana_desde !== q.semana_desde)) {
    throw new Error('La respuesta no corresponde al período seleccionado.');
  }
  if (t.pagina !== 1 || t.total_paginas > 1 || t.items.length !== t.total_entidades) {
    throw new Error('La consulta no contiene todos los resolutores. No se descargará un reporte parcial.');
  }
  if (!t.items.length) throw new Error('No hay resolutores para los filtros seleccionados.');
  const columnasValidas = q.granularidad === 'semanal' ? /^\d{4}-\d{2}-\d{2}$/ : /^\d{4}-(0[1-9]|1[0-2])$/;
  if (!t.columnas.length || new Set(t.columnas).size !== t.columnas.length || t.columnas.some(c => !columnasValidas.test(c))) {
    throw new Error('Los períodos de la matriz no son válidos.');
  }
  if (q.granularidad === 'semanal' && t.columnas.length !== 7) throw new Error('La semana no contiene siete columnas.');
}
