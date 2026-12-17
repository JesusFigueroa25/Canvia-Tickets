import { describe, expect, it } from 'vitest';
import type { TicketsOcupabilidadConsultaTabla, TicketsOcupabilidadTablaOut } from '../../../../models/tickets-report-times';
import { colorHora, diasReferencia, fechaLima, sumarDias, anchoReporte, validarTablaReporte, esPracticanteReporte, prepararTablaReporte } from './ocupability-report.utils';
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


describe('Jornadas y exclusiones del PNG', () => {
  it.each([0, 4.99, 5, 6, 7.5, 7.51])('umbrales practicante: %s', h => {
    const esperado = h === 0 ? 'sin-datos' : h < 5 ? 'bajo' : h > 7.5 ? 'alto' : 'normal';
    expect(colorHora(h, 1, 'Pedro Tello Rosales')).toBe(esperado);
    expect(colorHora(h, 1, 'Pedro David Rey Valdiviezo')).toBe(esperado);
  });
  it('normaliza nombres completos, sin coincidencias parciales', () => {
    expect(esPracticanteReporte('  PEDRO  TÉLLO ROSALES ')).toBe(true);
    expect(esPracticanteReporte('Pedro Tello')).toBe(false);
    expect(colorHora(6, 1, 'Otro Pedro')).toBe('bajo');
  });
  it('escala los umbrales por días de referencia', () => {
    expect(colorHora(104.99, 21, 'Pedro Tello Rosales')).toBe('bajo');
    expect(colorHora(105, 21, 'Pedro Tello Rosales')).toBe('normal');
    expect(colorHora(157.5, 21, 'Pedro Tello Rosales')).toBe('normal');
    expect(colorHora(157.51, 21, 'Pedro Tello Rosales')).toBe('alto');
  });
  const c = tabla.columnas[0];
  const fila = (nombre: string, s: number) => ({ nombre, segundos: { [c]: s }, valores: { [c]: Math.round(s / 36) / 100 }, segundos_totales: s, horas_totales: Math.round(s / 36) / 100 });
  const conLedy = { ...tabla, items: [fila('Pedro Tello Rosales', 20), fila('Pedro David Rey Valdiviezo', 20), fila(' LÉDY  FONSECA BUSTAMANTE ', 36)], total_entidades: 3, segundos_columnas: { [c]: 76 }, totales_columnas: { [c]: 0.02 }, segundos_total_filtrado: 76, horas_total_filtrado: 0.02 };
  it('excluye Ledy y suma segundos, sin mutar la respuesta', () => {
    const antes = JSON.stringify(conLedy);
    const r = prepararTablaReporte(conLedy);
    expect(r.total_entidades).toBe(2);
    expect(r.segundos_columnas[c]).toBe(40);
    expect(r.segundos_total_filtrado).toBe(40);
    expect(r.totales_columnas[c]).toBe(0.01);
    expect(r.horas_total_filtrado).toBe(0.01);
    expect(r.items.map(f => f.nombre)).toEqual(['Pedro Tello Rosales', 'Pedro David Rey Valdiviezo']);
    expect(JSON.stringify(conLedy)).toBe(antes);
  });
  it('solo Ledy: reporte vacío y totales cero', () => {
    const r = prepararTablaReporte({ ...conLedy, items: [conLedy.items[2]], total_entidades: 1 });
    expect(r.items).toEqual([]);
    expect(r.horas_total_filtrado).toBe(0);
    expect(r.total_entidades).toBe(0);
    expect(r.total_paginas).toBe(0);
  });
  it('sin Ledy: conserva los agregados originales', () => expect(prepararTablaReporte(tabla)).toBe(tabla));
});
