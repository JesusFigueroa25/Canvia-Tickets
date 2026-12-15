export const numeroN1 = (n: number): string => new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 }).format(n);
export const normalizarN1 = (s: string): string => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
export function mesN1(periodo: string): string {
  const [a, m] = periodo.split('-').map(Number);
  return a && m >= 1 && m <= 12 ? `${['ENE','FEB','MAR','ABR','MAY','JUN','JUL','AGO','SEP','OCT','NOV','DIC'][m-1]} ${a}` : periodo;
}
