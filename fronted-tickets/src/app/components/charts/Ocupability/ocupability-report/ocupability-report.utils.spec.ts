import { describe, expect, it } from 'vitest';
import type { TicketsOcupabilidadConsultaTabla, TicketsOcupabilidadTablaOut } from '../../../../models/tickets-report-times';
import { colorHora, diasReferencia, fechaLima, sumarDias, anchoReporte, validarTablaReporte } from './ocupability-report.utils';
import type { OcupabilityReportData, ColorHora } from './ocupability-report.utils';

const q: TicketsOcupabilidadConsultaTabla = { granularidad: 'semanal', semana_desde: '2026-11-23', pagina: 1, tamano: 100, buscar: '' };
const tabla: TicketsOcupabilidadTablaOut = {
  granularidad: 'semanal', semana_desde: '2026-11-23', pagina: 1, tamano: 100,
  total_paginas: 1, total_entidades: 1,
  columnas: Array.from({ length: 7 }, (_, i) => sumarDias('2026-11-23', i)),
  items: [{ nombre: 'Especialista ficticio', valores: {}, segundos: {}, horas_totales: 0, segundos_totales: 0 }],
  totales_columnas: {}, segundos_columnas: {}, horas_total_filtrado: 0, segundos_total_filtrado: 0
};
const datos: OcupabilityReportData = {
  consulta: { ...q, granularidad: 'mensual', semana_desde: undefined }, tabla,
  filtros: { desde: '2026-11-01', hasta: '2026-12-31' }, fechaMin: '2026-01-01', fechaMax: '2026-12-03', generadoEn: '2026-12-07',
  kpis: { total_tickets: 0, horas_totales: 0, segundos_totales: 0, promedio_horas: 0, promedio_segundos: 0, promedio_tickets: 0, total_resolutores: 0, meses_con_datos: 0 }
};

describe('Reporte PNG de ocupabilidad', () => {
  const casos: [number, number, ColorHora][] = [[0, 1, 'sin-datos'], [7.49, 1, 'bajo'], [7.5, 1, 'normal'], [9, 1, 'normal'], [9.01, 1, 'alto'], [164.99, 22, 'bajo'], [165, 22, 'normal'], [198, 22, 'normal'], [198.01, 22, 'alto'], [3, 0, 'sin-datos']];
  it.each(casos)('%s horas / %s días: %s', (h, d, c) => expect(colorHora(h, d)).toBe(c));
  it('noviembre completo: 21 días de lunes a viernes', () => expect(diasReferencia('2026-11', datos)).toBe(21));
  it('diciembre parcial: respeta disponibilidad general', () => expect(diasReferencia('2026-12', datos)).toBe(3));
  it('mes fuera del período dinámico', () => expect(diasReferencia('2026-11', { ...datos, filtros: { ...datos.filtros, periodo: '2026-12' } })).toBe(0));
  it('día fuera del rango global', () => expect(diasReferencia('2026-10-31', { ...datos, consulta: q })).toBe(0));
  it('día semanal dentro del rango', () => expect(diasReferencia('2026-11-28', { ...datos, consulta: q })).toBe(1));
  it('fecha de Lima sin desplazamiento UTC', () => expect(fechaLima(new Date('2026-12-07T03:00:00Z'))).toBe('2026-12-06'));
  it('ancho suficiente para 12 columnas', () => expect(anchoReporte(12)).toBe(1548));
  it('acepta matriz completa', () => expect(() => validarTablaReporte(tabla, q)).not.toThrow());
  it('rechaza matriz incompleta', () => expect(() => validarTablaReporte({ ...tabla, total_entidades: 2 }, q)).toThrow());
  it('rechaza semana distinta', () => expect(() => validarTablaReporte({ ...tabla, semana_desde: '2026-11-30' }, q)).toThrow());
  it('rechaza semana con columnas faltantes', () => expect(() => validarTablaReporte({ ...tabla, columnas: tabla.columnas.slice(1) }, q)).toThrow());
});
