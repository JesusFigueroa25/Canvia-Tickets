import type {
  ResolutorIdentidadHora, ResolutorMetrica, ResolutorMetadatosHoras,
  ResolutorMesItem, ResolutorRendimientoItem
} from '../models/resolutor-dashboard';

/** Una identidad global, con su etiqueta RT exacta cuando se seleccionó desde Horas. */
export function identidadDesdeHoras(nombre: string, datos: ResolutorMetadatosHoras | null):
  ResolutorIdentidadHora {
  return datos?.identidades_resolutores?.find(i => i.nombre_resolutor === nombre) ?? {
    nombre_resolutor: nombre,
    nombre_resolutor_asignado: null,
    estado_asignado: 'sin_correspondencia',
    candidatos_asignados: []
  };
}

export function nombreAsignado(identidad: ResolutorIdentidadHora): string {
  return identidad.estado_asignado === 'unica' && identidad.nombre_resolutor_asignado
    ? identidad.nombre_resolutor_asignado : identidad.nombre_resolutor;
}

export function filtrosMetrica<T extends { nombre_resolutor?: string }>(
  filtros: T, metrica: ResolutorMetrica, identidad: ResolutorIdentidadHora | null
): T {
  return metrica === 'horas' && identidad && filtros.nombre_resolutor
    ? { ...filtros, nombre_resolutor: identidad.nombre_resolutor }
    : { ...filtros };
}

export function seleccionVisible(metrica: ResolutorMetrica, seleccionado: string | null,
  identidad: ResolutorIdentidadHora | null, datos: ResolutorMetadatosHoras | null): string | null {
  if (!seleccionado || metrica === 'tickets') return seleccionado;
  return identidad?.nombre_resolutor ?? datos?.resolutor_horas ?? seleccionado;
}

export function opcionesMetrica(metrica: ResolutorMetrica, historicas: string[],
  datos: ResolutorMetadatosHoras | null, seleccionado: string | null): string[] {
  const opciones = metrica === 'horas' ? datos?.opciones_resolutores ?? [] : historicas;
  // Incluso sin resultados, la selección debe ser visible y se debe poder quitar.
  return seleccionado && !opciones.includes(seleccionado) ? [...opciones, seleccionado] : opciones;
}

export function avisoIdentidad(identidad: ResolutorIdentidadHora | null,
  datos: ResolutorMetadatosHoras | null): string {
  if (identidad?.estado_asignado === 'ambigua') {
    return 'El autor tiene varias correspondencias de resolutor asignado. No se eligió ninguna automáticamente; los demás indicadores mantienen el filtro por su nombre original.';
  }
  if (identidad?.estado_asignado === 'sin_correspondencia') {
    return 'El autor no tiene correspondencia confirmada como resolutor asignado. Los demás indicadores mantienen el filtro por su nombre original.';
  }
  if (datos?.estado_resolutor === 'ambigua') {
    return 'El resolutor seleccionado tiene varias correspondencias en Report Times. No se atribuyen horas automáticamente.';
  }
  if (datos?.estado_resolutor === 'sin_correspondencia') {
    return 'No hay correspondencia de horas para el resolutor seleccionado con los filtros actuales.';
  }
  return '';
}

export function valorMensual(mes: ResolutorMesItem | undefined, metrica: ResolutorMetrica): number {
  return metrica === 'horas' ? mes?.horas ?? 0 : mes?.tickets ?? 0;
}

export function valorTotal(fila: ResolutorRendimientoItem | undefined, metrica: ResolutorMetrica): number {
  return metrica === 'horas' ? fila?.total_horas ?? 0 : fila?.total_tickets ?? 0;
}

/** Segundos DECIMAL(18,2): conservar centésimas (sin inferirlas de HH redondeadas). */
export function duracionExacta(segundos: number | undefined): string {
  if (segundos == null || !Number.isFinite(segundos) || segundos < 0) return '';
  const centesimas = Math.round(segundos * 100);
  const h = Math.floor(centesimas / 360000);
  const min = Math.floor(centesimas % 360000 / 6000);
  const seg = (centesimas % 6000) / 100;
  const textoSeg = seg.toLocaleString('es-PE', { maximumFractionDigits: 2 });
  return `${h ? h + ' h ' : ''}${min ? min + ' min ' : ''}${textoSeg} s`.trim();
}
