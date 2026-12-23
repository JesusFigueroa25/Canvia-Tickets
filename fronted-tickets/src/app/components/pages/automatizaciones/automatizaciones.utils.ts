import type { EstadoWorker, EjecucionAutomatizacion, AuditoriaSql, ResultadoEjecucion, ResultadoReporte } from '../../../models/automatizaciones';

const ESTADOS_ACTIVOS = new Set(['PENDIENTE', 'DESCARGANDO', 'VALIDANDO', 'IMPORTANDO', 'AUTENTICACION_REQUERIDA']);
export const esActivo = (estado: string): boolean => ESTADOS_ACTIVOS.has(estado);
export const requiereAtencion = (estado: string): boolean => estado !== 'COMPLETADO' && (!esActivo(estado) || estado === 'AUTENTICACION_REQUERIDA');

export function fechaLima(fecha = new Date()): string {
  const partes = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Lima', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(fecha);
  return ['year', 'month', 'day'].map(tipo => partes.find(p => p.type === tipo)!.value).join('-');
}
export function rangoInicial(fecha = new Date()): { desde: string; hasta: string } {
  const hasta = fechaLima(fecha);
  const inicio = hasta.slice(0, 8) + '01';
  // El servidor exige inicio < fin; el primer día se ofrece el último día completo.
  const desde = inicio === hasta ? new Date(Date.parse(hasta + 'T00:00:00Z') - 86400000).toISOString().slice(0,10) : inicio;
  return { desde, hasta };
}
function diaUtc(fecha: string): number {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(fecha)) return NaN;
  const t = Date.parse(fecha + 'T00:00:00Z');
  return Number.isFinite(t) && new Date(t).toISOString().slice(0,10) === fecha ? t : NaN;
}
// Fechas de calendario, no instantes UTC: evita desplazar el dia al cambiar de zona horaria.
export function fechaCalendario(iso: string): Date | null {
  if (!Number.isFinite(diaUtc(iso))) return null;
  const [a, m, d] = iso.split('-').map(Number);
  const fecha = new Date(0);
  fecha.setFullYear(a, m - 1, d);
  fecha.setHours(0, 0, 0, 0);
  return isoCalendario(fecha) === iso ? fecha : null;
}
export function isoCalendario(fecha: Date | null): string {
  if (!(fecha instanceof Date) || !Number.isFinite(fecha.getTime())) return '';
  const iso = [String(fecha.getFullYear()).padStart(4, '0'), String(fecha.getMonth() + 1).padStart(2, '0'), String(fecha.getDate()).padStart(2, '0')].join('-');
  return Number.isFinite(diaUtc(iso)) ? iso : '';
}
export function diasRango(desde: string, hasta: string): number | null {
  const dias = (diaUtc(hasta) - diaUtc(desde)) / 86400000;
  return Number.isInteger(dias) && dias > 0 ? dias : null;
}
export function fechaApi(fecha: string): string {
  if (!Number.isFinite(diaUtc(fecha))) throw new Error('Fecha inválida');
  return fecha.split('-').reverse().join('-');
}
export function etiquetaEstado(estado: string): string {
  const nombres: Record<string,string> = { PENDIENTE: 'Pendiente', DESCARGANDO: 'Descargando', VALIDANDO: 'Validando', IMPORTANDO: 'Importando', COMPLETADO: 'Completado', ERROR: 'Error', AUTENTICACION_REQUERIDA: 'Autenticación requerida', REVISION_REQUERIDA: 'Revisión requerida', IMPORTACION_BLOQUEADA: 'Importación bloqueada', PARCIAL: 'Parcial', IMPORTADO: 'Importado', DESCARGADO: 'Descargado' };
  return nombres[estado] ?? estado.replaceAll('_', ' ').toLowerCase();
}
export function fechaHoraLima(fecha: string): string {
  const d = new Date(fecha);
  return Number.isFinite(d.getTime()) ? new Intl.DateTimeFormat('es-PE', { timeZone: 'America/Lima', dateStyle: 'short', timeStyle: 'medium', hourCycle: 'h23' }).format(d) : '—';
}
function objeto(v: unknown): Record<string, unknown> | null {
  return v !== null && typeof v === 'object' && !Array.isArray(v) ? v as Record<string, unknown> : null;
}
const numero = (v: unknown): number | undefined => typeof v === 'number' && Number.isFinite(v) ? v : undefined;
function auditoria(v: unknown): AuditoriaSql | undefined {
  const a = objeto(v);
  if (!a || !['CONFIRMADO_SQL','NO_VERIFICADO','NO_COINCIDE'].includes(String(a['estado']))) return undefined;
  const id = numero(a['id']);
  const valido = id !== undefined && Number.isSafeInteger(id) && id > 0;
  const estado = a['estado'] === 'CONFIRMADO_SQL' && !valido ? 'NO_VERIFICADO' : a['estado'] as AuditoriaSql['estado'];
  return { estado, id: valido ? id : undefined, verificado_en: typeof a['verificado_en'] === 'string' ? a['verificado_en'] : undefined };
}
function reportes(v: unknown): ResultadoReporte[] {
  if (!Array.isArray(v)) return [];
  return v.flatMap(item => {
    const x = objeto(item);
    if (!x || typeof x['tipo'] !== 'string' || typeof x['estado'] !== 'string') return [];
    return [{ tipo: x['tipo'], estado: x['estado'], codigo: numero(x['codigo']), filas_excel: numero(x['filas_excel']), filas_procesadas: numero(x['filas_procesadas']), filas_staging: numero(x['filas_staging']), nuevos: numero(x['nuevos']), modificados: numero(x['modificados']), sin_cambios: numero(x['sin_cambios']), filas_rechazadas: numero(x['filas_rechazadas']), tickets_distintos: numero(x['tickets_distintos']), auditoria: auditoria(x['auditoria']) }];
  });
}
export function leerResultado(raw: string | null): ResultadoEjecucion {
  const base: ResultadoEjecucion = { validacion: {}, importacion: [], reportes: [], noReconocido: false };
  if (!raw) return base;
  try {
    const root = objeto(JSON.parse(raw));
    if (!root) return { ...base, noReconocido: true };
    const val = objeto(root['validacion']) ?? root;
    const result = { ...base, validacion: { proceso: numero(val['proceso']), manual: numero(val['manual']) }, importacion: reportes(root['importacion']), reportes: reportes(root['reportes']), descarga: typeof root['descarga'] === 'string' ? root['descarga'] : undefined, error: typeof root['error'] === 'string' ? root['error'] : undefined };
    return { ...result, noReconocido: result.validacion.proceso === undefined && result.validacion.manual === undefined && !result.importacion.length && !result.reportes.length && !result.descarga && !result.error };
  } catch { return { ...base, noReconocido: true }; }
}


export function estadoConexion(s: EstadoWorker | null): string {
  if (!s) return 'Sin información';
  if (s.worker !== 'ACTIVO') return s.worker === 'NO_INICIADO' ? 'Worker no iniciado' : 'Worker no disponible';
  const labels: Record<string, string> = {
    INICIANDO: 'Iniciando',
    AUTENTICANDO: 'Esperando Microsoft / MFA',
    AUTENTICACION_REQUERIDA: 'Autenticación requerida',
    ACCESO_VERIFICADO: 'Acceso verificado',
    ACCESO_OBSERVADO: 'Verificando acceso',
    VERIFICACION_VENCIDA: 'Verificación vencida',
    CONFLICTO_LICENCIA: 'Conflicto de licencia',
    SESION_CERRADA: 'Sesión cerrada',
    CERRANDO_SESION: 'Cerrando sesión',
    ACCESO_DENEGADO: 'Acceso denegado',
    NO_VERIFICADA: 'Acceso no confirmado',
  };
  return labels[s.sesion] ?? 'Estado no reconocido';
}

export function comandoActivo(s: EstadoWorker | null): boolean {
  return !!s?.comando && ['PENDIENTE', 'EN_CURSO'].includes(s.comando.estado);
}

export function estadoSql(run: EjecucionAutomatizacion): string {
  if (run.mode === 'validar') return 'Sin importación';
  const items = leerResultado(run.result).importacion;
  const imported = items.filter(r => r.estado === 'IMPORTADO');
  const full = run.state === 'COMPLETADO' && imported.length === 2 &&
    imported.some(r => r.tipo === 'proceso') && imported.some(r => r.tipo === 'manual');
  if (items.some(r => r.auditoria?.estado === 'NO_COINCIDE')) return 'Revisar auditoría';
  if (full && imported.every(r => r.auditoria?.estado === 'CONFIRMADO_SQL') && new Set(imported.map(r => r.auditoria?.id)).size === 2) return 'Confirmado en SQL';
  if (full) return imported.some(r => r.auditoria) ? 'Auditoría no verificada' : 'Reportado por ETL';
  if (imported.length) return 'Importación parcial';
  if (items.some(r => r.estado === 'ERROR_ESTADO_INCIERTO') || run.state === 'REVISION_REQUERIDA') return 'Revisión requerida';
  return esActivo(run.state) ? 'Pendiente' : 'No confirmada';
}
