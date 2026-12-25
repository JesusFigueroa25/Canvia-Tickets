import { TicketsOcupabilidadFiltros, TicketsOcupabilidadSemana, TicketsReportTimesGraficoSerie } from '../../../models/tickets-report-times';
export const COLORES_OCUPABILIDAD = ['#FF620F', '#16835B', '#FFB184', '#63B891', '#D97706', '#F4C95D', '#12633F', '#A8DCC2', '#667085', '#FF8A42'];
export const numero = (v: number): string => new Intl.NumberFormat('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(v);
export const entero = (v: number): string => new Intl.NumberFormat('es-PE', { maximumFractionDigits: 0 }).format(v);
export const normalizar = (v: string): string => v.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
export function nombreMes(p: string): string {
  const [a, m] = p.split('-').map(Number);
  return a && m >= 1 && m <= 12 ? new Intl.DateTimeFormat('es-PE', { month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(Date.UTC(a, m - 1, 1))).toUpperCase() : p;
}
export function nombreDia(p: string): string {
  return new Intl.DateTimeFormat('es-PE', { weekday: 'short', day: '2-digit', month: '2-digit', timeZone: 'UTC' }).format(new Date(p + 'T00:00:00Z'));
}
export function semanasDisponibles(semanas: TicketsOcupabilidadSemana[], f: TicketsOcupabilidadFiltros): TicketsOcupabilidadSemana[] {
  return semanas.filter(s => (!f.desde || s.hasta >= f.desde) && (!f.hasta || s.desde <= f.hasta) && (!f.periodo || s.periodos.includes(f.periodo)));
}
export function segundosPeriodo(serie: TicketsReportTimesGraficoSerie | undefined, periodo: string): number {
  return serie?.mensual.find(m => m.periodo === periodo)?.segundos ?? 0;
}
export const horas = (s: number): number => s / 3600;

/** Solo presentación: segundos completos en HH:mm:ss; conserva el dato de origen. */
export function duracionHHMMSS(segundos: number | null | undefined): string {
  if (segundos == null || !Number.isFinite(segundos) || segundos < 0) return '—';
  const total = Math.floor(segundos);
  const h = Math.floor(total / 3600);
  const m = Math.floor(total % 3600 / 60);
  const s = total % 60;
  return [h, m, s].map(v => String(v).padStart(2, '0')).join(':');
}
