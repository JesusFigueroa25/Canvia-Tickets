import '../../../app-module';
import { SimpleChange } from '@angular/core';
import { describe, expect, it } from 'vitest';
import { N1CedspMatrizOut, N1CedspMatrizFila, N1CedspResumen, N1CedspVolumenItem } from '../../../models/n1-cedsp';
import { N1CedspMonthlySummaryChart } from './n1-cedsp-monthly-summary-chart/n1-cedsp-monthly-summary-chart';
import { N1CedspResolverChart } from './n1-cedsp-resolver-chart/n1-cedsp-resolver-chart';
import { N1CedspResolverTable } from './n1-cedsp-resolver-table/n1-cedsp-resolver-table';

const periodos = ['2026-01', '2026-02', '2026-03'];
const resumen = (tickets: number, segundos: number, acciones: number): N1CedspResumen => ({ tickets_distintos: tickets, segundos_totales: segundos, horas_totales: segundos / 3600, acciones, proyectos_distintos: acciones ? 1 : 0, resolutores_distintos: acciones ? 1 : 0 });
const mes = (p: string, tickets: number, segundos: number, acciones: number): N1CedspVolumenItem => ({ periodo: p, anio: 2026, mes: Number(p.slice(5)), tickets, segundos_totales: segundos, horas_totales: segundos / 3600, acciones, resolutores_distintos: acciones ? 1 : 0, proyectos_distintos: acciones ? 1 : 0 });
const fila = (id: number, nombre: string, segundos: number): N1CedspMatrizFila => ({ clave: String(id), nombre, resolutor_id: id, torre_operativa: 'APLICACIONES SAP', cargo: null, total: resumen(1, segundos + 5, 2), tickets_acumulados_mes: 2, mensual: [mes(periodos[0], 1, segundos, 1), mes(periodos[1], 0, 0, 0), mes(periodos[2], 1, 5, 1)] });
const datos: N1CedspMatrizOut = { dimension: 'resolutor', desde: '2026-01-01', hasta: '2026-03-31', periodos, resumen: resumen(1, 5410, 4), totales_mensuales: [mes(periodos[0], 1, 5400, 2), mes(periodos[1], 0, 0, 0), mes(periodos[2], 1, 10, 2)], tickets_acumulados_mes: 2, tickets_acumulados_celdas: 4, filas: [fila(1, 'Álvaro', 3600), fila(2, 'Carlos', 1800)], total: 2 };
const change = { datos: new SimpleChange(null, datos, true) };
function tabla(): N1CedspResolverTable { const t = new N1CedspResolverTable(); t.datos = datos; t.ngOnChanges(change); return t; }
function grafico(): N1CedspResolverChart { const c = new N1CedspResolverChart(); c.datos = datos; c.ngOnChanges(change); return c; }
const evento = (value: string): Event => ({ target: { value } } as unknown as Event);

describe('N1 CEDSP bloque A', () => {
  it('resumen de barras agrupadas conserva meses en cero y utiliza segundos', () => {
    const c = new N1CedspMonthlySummaryChart(); c.datos = datos.totales_mensuales; c.ngOnChanges();
    expect(c.chartData.datasets.map(d => d.type)).toEqual(['bar', 'bar']);
    expect(c.chartData.datasets[0].data).toEqual([1, 0, 1]);
    expect(c.chartData.datasets[1].data).toEqual([1.5, 0, 10 / 3600]);
    expect(c.ticketsMes).toBe(2); expect(c.segundos).toBe(5410);
  });
  it('mes global emite selección y restablecimiento, sin modificar los datos del gráfico', () => {
    const c = new N1CedspMonthlySummaryChart(); c.datos = datos.totales_mensuales; c.ngOnChanges();
    const emitidos: string[] = []; c.mesSeleccionado.subscribe(v => emitidos.push(v));
    c.seleccionarMes(periodos[2]); c.mesActivo = periodos[2]; c.ngOnChanges();
    expect(c.chartData.labels?.length).toBe(3);
    expect(c.chartData.datasets[0].backgroundColor).toEqual(['#FFB184', '#FFB184', '#FF620F']);
    expect(c.chartData.datasets[1].backgroundColor).toEqual(['#A8DCC2', '#A8DCC2', '#16835B']);
    c.seleccionarMes('2026-09'); c.seleccionarMes(periodos[2]); c.seleccionarMes('');
    expect(emitidos).toEqual([periodos[2], '']);
  });
  it('resumen sin actividad no inventa valores', () => { const c = new N1CedspMonthlySummaryChart(); c.datos = [mes(periodos[0], 0, 0, 0)]; c.ngOnChanges(); expect(c.sinDatos).toBe(true); });
  it('ranking apilado ordenado y conserva segundos pequeños', () => { const c = grafico(); expect(c.registrosVisibles.map(f => f.resolutor_id)).toEqual([1, 2]); expect(c.chartData.datasets[2].data).toEqual([5 / 3600, 5 / 3600]); });
  it('ranking filtra mes y búsqueda local sin cambiar matriz', () => { const c = grafico(); c.seleccionarMes(evento(periodos[2])); c.buscarResolutor(evento('alvaro')); expect(c.chartData.datasets.length).toBe(1); expect(c.registrosVisibles.length).toBe(1); expect(c.chartData.datasets[0].data).toEqual([5 / 3600]); expect(datos.filas.length).toBe(2); });
  it('tabla conserva calendario completo y tiempos aditivos', () => { const t = tabla(); expect(t.periodos).toEqual(periodos); expect(t.totalVisibleSegundos).toBe(5410); expect(t.totalMesSegundos(periodos[1])).toBe(0); });
  it('tickets usa DISTINCT de filas, meses y global, no suma celdas', () => { const t = tabla(); t.cambiarMetrica(evento('tickets')); expect(t.obtenerTotal(datos.filas[0])).toBe(1); expect(t.totalMes(periodos[0])).toBe(1); expect(t.totalVisible).toBe(1); expect(t.etiquetaTotal).toBe('TOTAL ÚNICO'); });
  it('búsqueda parcial etiqueta el subtotal sin afirmar DISTINCT global', () => { const t = tabla(); t.cambiarMetrica(evento('tickets')); t.buscar(evento('alvaro')); expect(t.filasVisibles.length).toBe(1); expect(t.etiquetaTotal).toBe('SUMA POR RESOLUTOR'); expect(t.totalVisible).toBe(1); t.limpiarBusqueda(); expect(t.etiquetaTotal).toBe('TOTAL ÚNICO'); });
  it('detalle emite identificador de catálogo y periodo', () => { const t = tabla(); let valor: unknown; t.detalleResolutor.subscribe(v => valor = v); t.abrirDetalleResolutor(datos.filas[0], periodos[2]); expect(valor).toEqual({ resolutor_id: 1, periodo: periodos[2] }); });
});
