import '../../../app-module';
import { ChangeDetectorRef, ElementRef } from '@angular/core';
import { MatDialog } from '@angular/material/dialog';
import { N1CedspTicketExplorer } from '../../charts/N1CEDSP/n1-cedsp-ticket-explorer/n1-cedsp-ticket-explorer';
import { HttpErrorResponse } from '@angular/common/http';
import { of, Subject } from 'rxjs';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { N1CedspService } from '../../../services/n1-cedsp.service';
import { N1CedspFiltersOut, N1CedspKPIOut, N1CedspVolumenItem, N1CedspMatrizOut, N1CedspExploradorOut } from '../../../models/n1-cedsp';
import { N1Cedsp, fechaISO, fechaLocal } from './n1-cedsp';

const opciones: N1CedspFiltersOut = {
  torre_n1: 'N1 Cross Enterprise Data & SAP Platforms',
  grupos_resolutores: ['APLICACIONES SAP', 'BASE DE DATOS Y EBS'],
  grupos_predeterminados: ['APLICACIONES SAP', 'BASE DE DATOS Y EBS'],
  resolutores: [], proyectos: ['100001 Proyecto A', '100002 Proyecto B'],
  fecha_min: '2026-01-02', fecha_max: '2026-12-13', desde_predeterminado: '2026-01-01', hasta_predeterminado: '2026-12-13', desde: '2026-01-01', hasta: '2026-12-13',
};
const kpi: N1CedspKPIOut = { total_tickets: 1, segundos_totales: 5, horas_totales: 5 / 3600, total_resolutores: 1, promedio_horas: 5 / 3600, promedio_segundos: 5, promedio_tickets: 1, total_intervenciones: 1, total_proyectos: 1, meses_con_actividad: 1, tickets_acumulados_mes: 1, desde: '2026-01-01', hasta: '2026-12-13' };

describe('N1 CEDSP — coordinación del padre', () => {
  let pagina: N1Cedsp;
  let peticionesKpi: Subject<N1CedspKPIOut>[];
  let proyectos: Subject<N1CedspMatrizOut>;
  function crearServicio() {
    return {
      obtenerFiltros: vi.fn(() => of(opciones)),
      obtenerKpis: vi.fn(() => { const s = new Subject<N1CedspKPIOut>(); peticionesKpi.push(s); return s; }),
      obtenerVolumenMensual: vi.fn(() => of([] as N1CedspVolumenItem[])),
      obtenerTiemposResolutoresMatriz: vi.fn(() => new Subject<N1CedspMatrizOut>()),
      obtenerTiemposProyectosMatriz: vi.fn(() => proyectos),
      obtenerExplorador: vi.fn(() => new Subject<N1CedspExploradorOut>()),
    };
  }
  let servicio: ReturnType<typeof crearServicio>;
  let dialog: { open: ReturnType<typeof vi.fn> };
  let cerrar: ReturnType<typeof vi.fn>;
  beforeEach(() => {
    peticionesKpi = [];
    proyectos = new Subject<N1CedspMatrizOut>();
    servicio = crearServicio();
    cerrar = vi.fn();
    dialog = { open: vi.fn(() => ({ close: cerrar, afterClosed: () => new Subject<void>() })) };
    pagina = new N1Cedsp(servicio as unknown as N1CedspService, { markForCheck: vi.fn() } as unknown as ChangeDetectorRef, new ElementRef({ querySelector: () => null } as unknown as HTMLElement), dialog as unknown as MatDialog);
    pagina.ngOnInit();
  });
  afterEach(() => pagina.ngOnDestroy());

  it('inicializa fechas y grupos dinámicos, con cuatro agregados y sin explorador anticipado', () => {
    expect(pagina.filtrosAplicados).toEqual({ desde: '2026-01-01', hasta: '2026-12-13', grupo_resolutor: ['APLICACIONES SAP', 'BASE DE DATOS Y EBS'], proyectos: [], todos_proyectos: true });
    expect(servicio.obtenerKpis).toHaveBeenCalledTimes(1);
    expect(servicio.obtenerVolumenMensual).toHaveBeenCalledTimes(1);
    expect(servicio.obtenerTiemposResolutoresMatriz).toHaveBeenCalledTimes(1);
    expect(servicio.obtenerTiemposProyectosMatriz).toHaveBeenCalledTimes(1);
    expect(servicio.obtenerExplorador).not.toHaveBeenCalled();
  });
  it('publica KPIs aunque la matriz de proyectos todavía esté cargando', () => {
    peticionesKpi[0].next(kpi);
    expect(pagina.kpis.datos).toEqual(kpi); expect(pagina.kpis.cargando).toBe(false);
    expect(pagina.matrizProyectos.cargando).toBe(true);
  });
  it('cancela consultas anteriores al aplicar y conserva el filtro aplicado al explorar', () => {
    pagina.filtrosForm.controls.grupo_resolutor.setValue(['BASE DE DATOS Y EBS']);
    expect(pagina.filtrosModificados).toBe(true);
    expect(servicio.obtenerKpis).toHaveBeenCalledTimes(1);
    pagina.aplicarFiltros();
    expect(servicio.obtenerKpis).toHaveBeenCalledTimes(2);
    expect(peticionesKpi[0].observed).toBe(false);
    peticionesKpi[0].next(kpi); expect(pagina.kpis.datos).toBeNull();
    pagina.filtrosForm.controls.grupo_resolutor.setValue(['APLICACIONES SAP']);
    void pagina.abrirDetalleResolutor({ resolutor_id: 11, periodo: '2026-10' });
    expect(dialog.open).toHaveBeenCalledWith(N1CedspTicketExplorer, expect.objectContaining({ data: expect.objectContaining({ filtros: expect.objectContaining({ grupo_resolutor: ['BASE DE DATOS Y EBS'] }), resolutorInicial: 11, periodoInicial: '2026-10' }) }));
    expect(servicio.obtenerExplorador).not.toHaveBeenCalled();
  });
  it('controla Todos, selección individual y Limpia al valor histórico', () => {
    pagina.cambiarProyectos([pagina.opcionTodosProyectos, opciones.proyectos[0]]);
    expect(pagina.todosProyectos).toBe(false);
    pagina.aplicarFiltros();
    expect(pagina.filtrosAplicados?.proyectos).toEqual([opciones.proyectos[0]]);
    pagina.cambiarProyectos([opciones.proyectos[0], pagina.opcionTodosProyectos]);
    expect(pagina.todosProyectos).toBe(true);
    pagina.limpiarFiltros();
    expect(pagina.filtrosAplicados?.todos_proyectos).toBe(true);
    expect(pagina.filtrosAplicados?.proyectos).toEqual([]);
  });
  it('no consulta con torres/proyectos vacíos ni con fechas invertidas', () => {
    pagina.filtrosForm.controls.grupo_resolutor.setValue([]); pagina.aplicarFiltros();
    expect(pagina.errorFormulario).toContain('torre');
    pagina.filtrosForm.controls.grupo_resolutor.setValue(['APLICACIONES SAP']);
    pagina.cambiarProyectos([]); pagina.aplicarFiltros();
    expect(pagina.errorFormulario).toContain('proyecto');
    pagina.cambiarProyectos([pagina.opcionTodosProyectos]);
    pagina.filtrosForm.controls.desde.setValue(fechaLocal('2027-01-01')); pagina.aplicarFiltros();
    expect(pagina.errorFormulario).toContain('Desde');
    expect(servicio.obtenerKpis).toHaveBeenCalledTimes(1);
  });
  it('aísla errores por panel y permite reintentar solo ese panel', () => {
    peticionesKpi[0].next(kpi);
    proyectos.error(new HttpErrorResponse({ status: 500 }));
    expect(pagina.matrizProyectos.error).toContain('500');
    expect(pagina.kpis.datos).toEqual(kpi);
    pagina.reintentarPanel('proyectos');
    expect(servicio.obtenerTiemposProyectosMatriz).toHaveBeenCalledTimes(2);
    expect(servicio.obtenerKpis).toHaveBeenCalledTimes(1);
  });
  it('seleccionar mes actualiza KPIs y matrices sin perder el gráfico de rango base', () => {
    pagina.volumen.datos = [{periodo:'2026-10'}, {periodo:'2026-12'}] as N1CedspVolumenItem[];
    const volumen = pagina.volumen.datos;
    pagina.cambiarPeriodo('2026-12');
    const efectivo = expect.objectContaining({desde:'2026-12-01',hasta:'2026-12-13',todos_proyectos:true});
    expect(servicio.obtenerKpis).toHaveBeenLastCalledWith(efectivo);
    expect(servicio.obtenerTiemposResolutoresMatriz).toHaveBeenLastCalledWith(efectivo);
    expect(servicio.obtenerTiemposProyectosMatriz).toHaveBeenLastCalledWith(efectivo);
    expect(servicio.obtenerVolumenMensual).toHaveBeenCalledTimes(1);
    expect(pagina.volumen.datos).toBe(volumen);
    expect(pagina.filtrosModificados).toBe(false);
    expect(peticionesKpi[0].observed).toBe(false);
    void pagina.abrirDetalleResolutor({resolutor_id:11,periodo:'2026-10'});
    expect(dialog.open).toHaveBeenLastCalledWith(N1CedspTicketExplorer,expect.objectContaining({data:expect.objectContaining({filtros:efectivo,periodoInicial:'2026-12'})}));
    pagina.cambiarPeriodo(null);
    expect(servicio.obtenerKpis).toHaveBeenLastCalledWith(expect.objectContaining({desde:'2026-01-01',hasta:'2026-12-13'}));
    expect(cerrar).toHaveBeenCalledTimes(1);
    expect(servicio.obtenerExplorador).not.toHaveBeenCalled();
    expect(pagina.periodoSeleccionado).toBeNull();
  });
  it('respeta límites parciales del rango y reinicia el mes al aplicar filtros', () => {
    pagina.filtrosForm.controls.desde.setValue(fechaLocal('2026-10-15'));
    pagina.aplicarFiltros();
    pagina.volumen.datos = [{periodo:'2026-10'}] as N1CedspVolumenItem[];
    pagina.cambiarPeriodo('2026-10');
    expect(pagina.filtrosEfectivos).toEqual(expect.objectContaining({desde:'2026-10-15',hasta:'2026-10-31'}));
    pagina.cambiarPeriodo('2026-11');
    expect(pagina.periodoSeleccionado).toBe('2026-10');
    pagina.aplicarFiltros();
    expect(pagina.periodoSeleccionado).toBeNull();
    expect(pagina.filtrosEfectivos).toEqual(expect.objectContaining({desde:'2026-10-15',hasta:'2026-12-13'}));
  });
  it('preserva el día civil y rechaza fechas inválidas', () => {
    expect(fechaISO(fechaLocal('2026-12-13'))).toBe('2026-12-13');
    expect(fechaLocal('2026-02-30')).toBeNull();
    expect(fechaLocal('0000-01-01')).toBeNull();
  });
});

