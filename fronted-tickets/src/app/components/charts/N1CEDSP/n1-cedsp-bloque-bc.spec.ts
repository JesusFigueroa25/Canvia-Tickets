import '../../../app-module';
import { ChangeDetectorRef, SimpleChange } from '@angular/core';
import { MatDialog, MatDialogRef } from '@angular/material/dialog';
import { Subject } from 'rxjs';
import { describe, expect, it, vi } from 'vitest';
import { N1CedspMatrizOut, N1CedspMatrizFila, N1CedspResumen, N1CedspVolumenItem, N1CedspExploradorAgrupadoOut, N1CedspEspecialista, N1CedspIntervencion, N1CedspTicketAgrupado, N1CedspDetalleTicketOut } from '../../../models/n1-cedsp';
import { N1CedspService } from '../../../services/n1-cedsp.service';
import { N1CedspProjectChart } from './n1-cedsp-project-chart/n1-cedsp-project-chart';
import { N1CedspProjectTable } from './n1-cedsp-project-table/n1-cedsp-project-table';
import { N1CedspTicketExplorer, N1CedspExploradorDialogData } from './n1-cedsp-ticket-explorer/n1-cedsp-ticket-explorer';

const periodos = ['2026-01', '2026-02'];
const resumen = (tickets: number, s: number, acciones: number): N1CedspResumen => ({ tickets_distintos: tickets, segundos_totales: s, horas_totales: s / 3600, acciones, proyectos_distintos: acciones ? 1 : 0, resolutores_distintos: acciones ? 1 : 0 });
const mes = (p: string, tickets: number, s: number, acciones: number): N1CedspVolumenItem => ({ periodo: p, anio: 2026, mes: Number(p.slice(5)), tickets, segundos_totales: s, horas_totales: s / 3600, acciones, resolutores_distintos: acciones ? 1 : 0, proyectos_distintos: acciones ? 1 : 0 });
const fila = (nombre: string, s: number): N1CedspMatrizFila => ({ clave: nombre, nombre, resolutor_id: null, torre_operativa: null, cargo: null, total: resumen(1, s, 2), tickets_acumulados_mes: 2, mensual: [mes(periodos[0], 1, s - 5, 1), mes(periodos[1], 1, 5, 1)] });
const filas = Array.from({ length: 12 }, (_, i) => fila(`100001 Proyecto ${i === 0 ? 'Álvaro' : i}`, 3600 * (i + 1) + 5));
const segundos = filas.reduce((s, f) => s + f.total.segundos_totales, 0);
const matriz: N1CedspMatrizOut = { dimension: 'proyecto', desde: '2026-01-01', hasta: '2026-02-28', periodos, resumen: resumen(1, segundos, 24), totales_mensuales: [mes(periodos[0], 1, segundos - 60, 12), mes(periodos[1], 1, 60, 12)], tickets_acumulados_mes: 2, tickets_acumulados_celdas: 24, filas, total: 12 };
const evento = (value: string): Event => ({ target: { value } } as unknown as Event);
const cambio = { datos: new SimpleChange(null, matriz, true) };
function grafico() { const c = new N1CedspProjectChart(); c.datos = matriz; c.ngOnChanges(cambio); return c; }
function tabla() { const t = new N1CedspProjectTable(); t.datos = matriz; t.ngOnChanges(cambio); return t; }
const especialistas: N1CedspEspecialista[] = [{ id: 7, nombre: 'Pedro', torre_operativa: 'BASE DE DATOS Y EBS', cargo: 'DBO' }, { id: 11, nombre: 'Nemberk', torre_operativa: 'BASE DE DATOS Y EBS', cargo: 'Practicante PRO' }];
function modal(contextoParcial: Partial<N1CedspExploradorDialogData> = {}) {
  const peticiones: Subject<N1CedspExploradorAgrupadoOut>[] = [];
  const servicio = { obtenerExploradorAgrupado: vi.fn(() => { const s = new Subject<N1CedspExploradorAgrupadoOut>(); peticiones.push(s); return s; }) };
  const detallePeticiones: Subject<N1CedspDetalleTicketOut>[] = [];
  const obtenerDetalleTicket = vi.fn(() => { const s = new Subject<N1CedspDetalleTicketOut>(); detallePeticiones.push(s); return s; });
  const servicioCompleto = { ...servicio, obtenerDetalleTicket };
  const cerrado = new Subject<void>();
  const detalleRef = { close: vi.fn(), afterClosed: () => cerrado };
  const dialog = { open: vi.fn(() => detalleRef) };
  const ref = { close: vi.fn() };
  const contexto: N1CedspExploradorDialogData = { filtros: { desde: '2026-02-01', hasta: '2026-02-13', grupo_resolutor: ['BASE DE DATOS Y EBS'], proyectos: ['100001 Proyecto 1'], todos_proyectos: false }, resolutorInicial: 11, periodoInicial: '2026-02', resolutores: especialistas, periodos: ['2026-02'], ...contextoParcial };
  const m = new N1CedspTicketExplorer(servicioCompleto as unknown as N1CedspService, ref as unknown as MatDialogRef<N1CedspTicketExplorer>, contexto, { markForCheck: vi.fn() } as unknown as ChangeDetectorRef, dialog as unknown as MatDialog);
  return { m, servicio: servicioCompleto, peticiones, contexto, ref, detallePeticiones, detalleRef, dialog, cerrado };
}
const respuesta: N1CedspExploradorAgrupadoOut = { resumen: resumen(1, 5, 1), items: [], total: 1, pagina: 1, tamano: 25, total_paginas: 1, periodos_disponibles: ['2026-02'], resolutores_disponibles: [especialistas[1]] };

describe('N1 CEDSP — proyectos', () => {
  it('top 10 ordenado y calendario completo a partir de segundos', () => { const c = grafico(); expect(c.seriesVisibles.length).toBe(10); expect(c.seriesVisibles[0].nombre).toBe(filas[11].nombre); expect(c.chartData.datasets[0].data).toEqual([12, 5 / 3600]); expect(c.rankingCompleto.length).toBe(12); expect(c.chartData.labels?.length).toBe(2); });
  it('permite elegir un proyecto fuera del top 10 y reinicia si desaparece', () => { const c = grafico(); c.seleccionarProyecto(evento(filas[0].nombre)); expect(c.seriesVisibles.length).toBe(1); expect(c.chartData.datasets[0].data).toEqual([1, 5 / 3600]); c.datos = { ...matriz, filas: [filas[1]] }; c.ngOnChanges(cambio); expect(c.proyectoActivo).toBe(''); });
  it('tabla conserva todos los proyectos, meses y segundos', () => { const t = tabla(); expect(t.filasVisibles.length).toBe(12); expect(t.periodos).toEqual(periodos); expect(t.totalVisibleSegundos).toBe(segundos); expect(t.totalMesSegundos(periodos[1])).toBe(60); });
  it('tickets independientes: total global, mensual y por fila', () => { const t = tabla(); t.cambiarMetrica(evento('tickets')); expect(t.totalVisible).toBe(1); expect(t.totalMes(periodos[0])).toBe(1); expect(t.obtenerTotal(filas[0])).toBe(1); expect(t.etiquetaTotal).toBe('TOTAL ÚNICO'); });
  it('búsqueda por ALP y acentos, subtotal sin deduplicación inventada', () => { const t = tabla(); t.buscar(evento('100001')); expect(t.filasVisibles.length).toBe(12); t.cambiarMetrica(evento('tickets')); t.buscar(evento('alvaro')); expect(t.filasVisibles.length).toBe(1); expect(t.etiquetaTotal).toBe('SUMA POR PROYECTO'); expect(t.totalVisible).toBe(1); });
});
describe('N1 CEDSP — explorador modal', () => {
  it('consulta inicial con resolutor y mes; conserva contexto global', () => { const { m, servicio, contexto } = modal(); m.ngOnInit(); expect(servicio.obtenerExploradorAgrupado).toHaveBeenLastCalledWith(contexto.filtros, { resolutor_id: 11, periodo: '2026-02', buscar_ticket: '', pagina: 1, tamano: 25 }); m.ngOnDestroy(); });
  it('opciones de navegación no quedan restringidas por respuesta del resolutor', () => { const { m, peticiones, servicio } = modal(); m.ngOnInit(); peticiones[0].next(respuesta); expect(m.resolutoresDisponibles.length).toBe(2); m.cambiarResolutor(evento('7')); expect(servicio.obtenerExploradorAgrupado).toHaveBeenLastCalledWith(m.filtrosBase, { resolutor_id: 7, periodo: '2026-02', buscar_ticket: '', pagina: 1, tamano: 25 }); m.ngOnDestroy(); });
  it('paginación servidor, búsqueda y cancelación de consultas anteriores', () => { const { m, peticiones, servicio } = modal(); m.ngOnInit(); m.cambiarPagina({ pageIndex: 1, pageSize: 50, length: 100 }); expect(peticiones[0].observed).toBe(false); expect(m.pagina).toBe(2); m.actualizarBusqueda(evento(' 100-123 ')); m.aplicarBusqueda(); expect(servicio.obtenerExploradorAgrupado).toHaveBeenLastCalledWith(m.filtrosBase, { resolutor_id: 11, periodo: '2026-02', buscar_ticket: '100-123', pagina: 1, tamano: 50 }); m.ngOnDestroy(); expect(peticiones[2].observed).toBe(false); });
  it('detalle y formato civil; duración pequeña no desaparece', () => { const { m } = modal(); const a = { Report_Time_ID: 5 } as N1CedspIntervencion; m.alternarDetalle(a); expect(m.accionSeleccionada).toBe(a); m.alternarDetalle(a); expect(m.accionSeleccionada).toBe(null); expect(m.formatearFecha('2026-02-13T15:20:00')).toBe('13/02/2026 15:20:00'); expect(m.formatearTiempo(5, 0)).not.toBe('0.00 min'); m.ngOnDestroy(); });
});



const ticket: N1CedspTicketAgrupado = { Ticket_ID: '100-376215', Ticket_type: 'Service Request', proyecto_agrupado: 'P1', resolutor: 'Nemberk', acciones: 3, primer_inicio: '2026-02-13T09:05:40', ultimo_fin: '2026-02-13T19:43:56', segundos_totales: 7034, horas_totales: 7034 / 3600, Prioridad: '3-Medium', Estado: 'Resolved' };
describe('N1 CEDSP — segundo modal de intervenciones', () => {
  it('consulta exacta con filtros y pagina el detalle sin recargar el listado', async () => {
    const { m, servicio, detallePeticiones, dialog, detalleRef } = modal();
    m.ngOnInit();
    await m.abrirDetalle(ticket);
    expect(dialog.open).toHaveBeenLastCalledWith(m.detalleTemplate, { width: '94vw', maxWidth: '1400px', maxHeight: '90dvh', autoFocus: 'dialog', restoreFocus: true, ariaLabelledBy: 'n1-ticket-detail-title' });
    expect(servicio.obtenerDetalleTicket).toHaveBeenLastCalledWith(m.filtrosBase, { ticket_id: ticket.Ticket_ID, resolutor_id: 11, periodo: '2026-02', pagina: 1, tamano: 25 });
    detallePeticiones[0].next({ ticket_id: ticket.Ticket_ID, resumen: resumen(1, 7034, 3), items: [], total: 3, pagina: 1, tamano: 25, total_paginas: 1 });
    expect(m.detalleDatos?.resumen.segundos_totales).toBe(7034);
    m.cambiarPaginaDetalle({ pageIndex: 1, pageSize: 10, length: 30 });
    expect(detallePeticiones[0].observed).toBe(false);
    expect(servicio.obtenerDetalleTicket).toHaveBeenLastCalledWith(m.filtrosBase, { ticket_id: ticket.Ticket_ID, resolutor_id: 11, periodo: '2026-02', pagina: 2, tamano: 10 });
    m.cerrarDetalle(); expect(detallePeticiones[1].observed).toBe(false); expect(m.ticketSeleccionado).toBe(null);
    expect(detalleRef.close).toHaveBeenCalledTimes(1); expect(servicio.obtenerExploradorAgrupado).toHaveBeenCalledTimes(1); m.ngOnDestroy();
  });
  it('cierra el segundo modal y cancela la consulta al cambiar el filtro', async () => {
    const { m, detallePeticiones, detalleRef } = modal(); await m.abrirDetalle(ticket);
    m.cambiarResolutor(evento('7')); expect(detallePeticiones[0].observed).toBe(false); expect(detalleRef.close).toHaveBeenCalledTimes(1); expect(m.ticketSeleccionado).toBe(null); m.ngOnDestroy();
  });
});


describe('N1 CEDSP — filtro local tipo de ticket', () => {
  it('reinicia la página, conserva otros filtros y restaura todos los tipos', () => {
    const { m, servicio, peticiones } = modal(); m.ngOnInit();
    peticiones[0].next({ ...respuesta, tipos_ticket_disponibles: ['Service Request', 'Task Ticket'] });
    expect(m.tiposTicketDisponibles).toEqual(['Service Request', 'Task Ticket']);
    m.cambiarPagina({ pageIndex: 2, pageSize: 25, length: 102 });
    m.cambiarTipoTicket(evento('Task Ticket'));
    expect(m.pagina).toBe(1);
    expect(servicio.obtenerExploradorAgrupado).toHaveBeenLastCalledWith(m.filtrosBase, { resolutor_id: 11, periodo: '2026-02', buscar_ticket: '', pagina: 1, tamano: 25, tipo_ticket: 'Task Ticket' });
    m.cambiarTipoTicket(evento(''));
    expect(servicio.obtenerExploradorAgrupado).toHaveBeenLastCalledWith(m.filtrosBase, { resolutor_id: 11, periodo: '2026-02', buscar_ticket: '', pagina: 1, tamano: 25 });
    m.ngOnDestroy();
  });
  it('mantiene el tipo en el segundo modal', async () => {
    const { m, servicio } = modal(); m.cambiarTipoTicket(evento('Service Request'));
    await m.abrirDetalle(ticket);
    expect(servicio.obtenerDetalleTicket).toHaveBeenLastCalledWith(m.filtrosBase, { ticket_id: ticket.Ticket_ID, resolutor_id: 11, periodo: '2026-02', pagina: 1, tamano: 25, tipo_ticket: 'Service Request' });
    m.ngOnDestroy();
  });
});


describe('N1 CEDSP — meses con actividad por resolutor', () => {
  const calendario = ['2026-01', '2026-02', '2026-03'];
  const filtros = { desde: '2026-01-01', hasta: '2026-03-31', grupo_resolutor: ['BASE DE DATOS Y EBS'] as const, todos_proyectos: true };

  it('no usa el calendario global como catálogo de actividad', () => {
    const { m, peticiones, servicio } = modal({ filtros, periodos: calendario });
    expect(m.periodosDisponibles).toEqual([]);
    m.ngOnInit();
    peticiones[0].next({ ...respuesta, periodos_disponibles: ['2026-02', '2026-03'] });
    expect(m.periodosDisponibles).toEqual(['2026-02', '2026-03']);
    expect(m.periodoLocal).toBe('2026-02');
    expect(servicio.obtenerExploradorAgrupado).toHaveBeenCalledTimes(1);
    m.ngOnDestroy();
  });

  it('cambia de resolutor conservando el mes si tiene actividad', () => {
    const { m, peticiones, servicio } = modal({ filtros, periodos: calendario });
    m.ngOnInit();
    peticiones[0].next(respuesta);
    m.cambiarResolutor(evento('7'));
    peticiones[1].next({ ...respuesta, periodos_disponibles: ['2026-01', '2026-02'] });
    expect(m.periodosDisponibles).toEqual(['2026-01', '2026-02']);
    expect(m.periodoLocal).toBe('2026-02');
    expect(servicio.obtenerExploradorAgrupado).toHaveBeenCalledTimes(2);
    m.ngOnDestroy();
  });

  it('restablece el mes sin actividad y reconsulta conservando el resto de filtros', () => {
    const { m, peticiones, servicio } = modal({ filtros, periodos: calendario });
    m.ngOnInit();
    peticiones[0].next(respuesta);
    m.cambiarTipoTicket(evento('Task Ticket'));
    m.actualizarBusqueda(evento('100-123')); m.aplicarBusqueda();
    m.cambiarResolutor(evento('7'));
    peticiones[3].next({ ...respuesta, periodos_disponibles: ['2026-03'] });
    expect(m.periodoLocal).toBe('');
    expect(m.pagina).toBe(1);
    expect(m.datos).toBeNull();
    expect(peticiones[3].observed).toBe(false);
    expect(servicio.obtenerExploradorAgrupado).toHaveBeenLastCalledWith(m.filtrosBase, { resolutor_id: 7, periodo: undefined, buscar_ticket: '100-123', tipo_ticket: 'Task Ticket', pagina: 1, tamano: 25 });
    peticiones[4].next({ ...respuesta, periodos_disponibles: ['2026-03'] });
    expect(m.periodosDisponibles).toEqual(['2026-03']);
    expect(m.cargando).toBe(false);
    m.ngOnDestroy();
  });

  it('respeta un catálogo vacío y recupera los meses al seleccionar todos los resolutores', () => {
    const { m, peticiones, servicio } = modal({ filtros, periodos: calendario, periodoInicial: undefined });
    m.ngOnInit();
    const vacio = { ...respuesta, resumen: resumen(0, 0, 0), total: 0, total_paginas: 0, periodos_disponibles: [] };
    peticiones[0].next(vacio);
    expect(m.periodosDisponibles).toEqual([]);
    expect(m.datos?.total).toBe(0);
    m.cambiarResolutor(evento(''));
    expect(servicio.obtenerExploradorAgrupado).toHaveBeenLastCalledWith(m.filtrosBase, { resolutor_id: undefined, periodo: undefined, buscar_ticket: '', pagina: 1, tamano: 25 });
    peticiones[1].next({ ...respuesta, periodos_disponibles: calendario });
    expect(m.periodosDisponibles).toEqual(calendario);
    m.ngOnDestroy();
  });

  it('la búsqueda sin resultados no elimina los meses con actividad', () => {
    const { m, peticiones } = modal({ filtros, periodos: calendario });
    m.ngOnInit();
    peticiones[0].next({ ...respuesta, periodos_disponibles: ['2026-02', '2026-03'] });
    m.actualizarBusqueda(evento('no-existe')); m.aplicarBusqueda();
    peticiones[1].next({ ...respuesta, resumen: resumen(0, 0, 0), total: 0, total_paginas: 0, periodos_disponibles: ['2026-02', '2026-03'] });
    expect(m.periodosDisponibles).toEqual(['2026-02', '2026-03']);
    expect(m.periodoLocal).toBe('2026-02');
    m.ngOnDestroy();
  });
});
