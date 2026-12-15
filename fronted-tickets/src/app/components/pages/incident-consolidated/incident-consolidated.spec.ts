import { ChangeDetectorRef, ElementRef } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { FormBuilder } from '@angular/forms';
import { Subject, of, throwError } from 'rxjs';
import { HttpErrorResponse } from '@angular/common/http';
import { vi } from 'vitest';
import { toPng } from 'html-to-image';
import { AppModule } from '../../../app-module';
import { IncidentConsolidatedService } from '../../../services/incident-consolidated.service';
import { IncidentConsolidated } from './incident-consolidated';

vi.mock('html-to-image', () => ({ toPng: vi.fn() }));

describe('R01: filtros, solicitudes y exportación PNG', () => {
  const respuestaIA = { origen: 'ia' as const, modelo: 'modelo-prueba', reporte: 'R01' as const,
    hallazgos: ['Hallazgo IA'], conclusion: 'Conclusión IA', recomendaciones: ['Acción IA'], advertencia: null };
  const ia = vi.fn();
  let pagina: IncidentConsolidated;
  let peticiones: { filtros: Record<string, unknown>; respuesta: Subject<unknown> }[];
  let click: ReturnType<typeof vi.spyOn>;
  let documento: HTMLElement;
  const filas = [10, 20, 15].map((tickets, i) => ({ anio: 2024, mes: i + 1, periodo: '', tickets }));
  beforeEach(() => {
    TestBed.configureTestingModule({ imports: [AppModule] });
    peticiones = [];
    ia.mockReset().mockReturnValue(of(respuestaIA));
    const servicio = {
      generarReporteMensualIA: ia,
      obtenerVolumenMensual: vi.fn((filtros: Record<string, unknown>) => {
        const respuesta = new Subject<unknown>();
        peticiones.push({ filtros, respuesta });
        return respuesta;
      }),
    };
    pagina = new IncidentConsolidated(new FormBuilder(), servicio as unknown as IncidentConsolidatedService,
      { markForCheck: vi.fn() } as unknown as ChangeDetectorRef, new ElementRef(document.createElement('div')));
    pagina.crearFormularioFiltros();
    pagina.filtrosActuales = { desde: '2024-01-01', hasta: '2024-03-31', periodo: '2024-02',
      grupo_resolutor: 'Grupo ficticio', proyectos_excluidos: ['Excluido'], tipo_incidente: ['Tipo ficticio'] };
    pagina.opcionesFiltros.fecha_min = '2024-01-01';
    pagina.opcionesFiltros.fecha_max = '2024-03-31';
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.spyOn(console, 'log').mockImplementation(() => {});
    vi.mocked(toPng).mockReset().mockResolvedValue('data:image/png;base64,' + 'a'.repeat(150));
    click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    documento = document.createElement('section');
    documento.className = 'report-document';
    Object.defineProperties(documento, {
      scrollWidth: { value: 1400, configurable: true }, scrollHeight: { value: 2500, configurable: true },
    });
    const stage = document.createElement('div'); stage.appendChild(documento);
    pagina.reporteMensualImagen = new ElementRef(stage);
    pagina.cargarVolumenMensual();
  });
  afterEach(() => {
    pagina.ngOnDestroy();
    peticiones.forEach(p => p.respuesta.complete());
    vi.useRealTimers();
    vi.restoreAllMocks();
  });
  async function descargar(): Promise<void> {
    pagina.descargarReporteMensual();
    if (pagina.estadoReporteMensual === 'preparando' && pagina.exportandoReporteMensual) {
      pagina.confirmarRenderMensual(pagina.datosReporteMensual!.version);
    }
    for (let i = 0; i < 5; i++) await Promise.resolve();
  }
  function preparar(): void {
    peticiones.at(-1)!.respuesta.next(structuredClone(filas));
    pagina.confirmarRenderMensual(pagina.datosReporteMensual!.version);
  }
  it('conserva los filtros exactos de la solicitud sin periodo ni cambios posteriores del formulario o arrays', () => {
    expect(peticiones[0].filtros).not.toHaveProperty('periodo');
    pagina.filtrosForm.patchValue({ grupo_resolutor: 'Pendiente de aplicar' });
    pagina.filtrosActuales.tipo_incidente!.push('Cambio posterior');
    pagina.filtrosActuales.proyectos_excluidos!.push('Otra exclusión');
    pagina.opcionesFiltros.fecha_max = '2024-01-10';
    preparar();
    expect(pagina.datosReporteMensual!.filtros).toEqual(peticiones[0].filtros);
    expect(pagina.datosReporteMensual!.filtros.tipo_incidente).toEqual(['Tipo ficticio']);
    expect(pagina.datosReporteMensual!.disponibilidad.fecha_max).toBe('2024-03-31');
    expect(pagina.datosReporteMensual!.total).toBe(45);
  });
  it('espera fuente y render válidos y no depende de otras consultas del dashboard', async () => {
    expect(pagina.reporteMensualListo).toBe(false);
    await descargar();
    expect(toPng).not.toHaveBeenCalled();
    peticiones[0].respuesta.next(filas);
    expect(pagina.estadoReporteMensual).toBe('preparando');
    pagina.confirmarRenderMensual(-1);
    expect(pagina.reporteMensualListo).toBe(false);
    pagina.cargandoProyectos = true;
    pagina.errorKpis = 'Fallo de una consulta ajena';
    pagina.confirmarRenderMensual(pagina.datosReporteMensual!.version);
    expect(pagina.reporteMensualListo).toBe(true);
  });
  it('descarta respuestas y confirmaciones obsoletas, incluso al reintentar la misma solicitud de dashboard', () => {
    preparar();
    const anterior = pagina.datosReporteMensual!.version;
    pagina.cargarVolumenMensual();
    expect(pagina.datosReporteMensual).toBeNull();
    peticiones[0].respuesta.next(filas);
    pagina.confirmarRenderMensual(anterior);
    expect(pagina.reporteMensualListo).toBe(false);
    preparar();
    expect(pagina.datosReporteMensual!.version).not.toBe(anterior);
    expect(pagina.reporteMensualListo).toBe(true);
  });
  it('invalida inmediatamente al excluir proyectos antes del debounce y bloquea respuestas previas', () => {
    vi.useFakeTimers();
    preparar();
    const cargar = vi.spyOn(pagina, 'cargarDashboard').mockImplementation(() => {});
    pagina.cambiarProyectosExcluidos(['Excluido nuevo']);
    expect(pagina.datosReporteMensual).toBeNull();
    expect(pagina.reporteMensualListo).toBe(false);
    expect(cargar).not.toHaveBeenCalled();
    peticiones[0].respuesta.next(filas);
    expect(pagina.datosReporteMensual).toBeNull();
    vi.advanceTimersByTime(300);
    expect(cargar).toHaveBeenCalledOnce();
  });
  it('seleccionar un mes conserva el rango mensual y descarta el snapshot de la recarga anterior', () => {
    preparar();
    const version = pagina.datosReporteMensual!.version;
    const otros = ['cargarOpcionesProyectos', 'cargarKpis', 'cargarProyectos', 'cargarTipos', 'cargarPrioridades',
      'cargarTopProyectos', 'cargarPrioridadMensual', 'cargarRendimientoResolutores', 'cargarExploradorDescripciones',
      'cargarDetalleEventosTecnicos', 'cargarIncidentesPorcentajes', 'cargarTopDescripcionesProyectos', 'cargarTopDetalles',
      'cargarTicketsPorResolutor', 'cargarTickets'] as const;
    otros.forEach(metodo => vi.spyOn(pagina, metodo).mockImplementation(() => {}));
    pagina.cambiarPeriodo('2024-03');
    expect(pagina.datosReporteMensual).toBeNull();
    expect(peticiones.at(-1)!.filtros).not.toHaveProperty('periodo');
    expect(peticiones.at(-1)!.filtros['desde']).toBe('2024-01-01');
    pagina.confirmarRenderMensual(version); expect(pagina.reporteMensualListo).toBe(false);
    preparar(); expect(pagina.datosReporteMensual!.total).toBe(45);
    expect(pagina.datosReporteMensual!.meses).toHaveLength(3);
  });
  it('un HTTP fallido bloquea datos previos y permite reconsultar solo el volumen', () => {
    preparar(); pagina.cargarVolumenMensual();
    peticiones[1].respuesta.error(new Error('HTTP ficticio'));
    expect(pagina.reporteMensualListo).toBe(false);
    expect(pagina.datosReporteMensual).toBeNull();
    expect(pagina.estadoReporteMensual).toBe('error');
    pagina.reintentarReporteMensual();
    expect(peticiones).toHaveLength(3);
    preparar();
    expect(pagina.errorReporteMensual).toBeNull();
    expect(pagina.reporteMensualListo).toBe(true);
  });
  it('gestiona timeout sin habilitar una descarga con datos antiguos', () => {
    vi.useFakeTimers(); pagina.cargarVolumenMensual();
    vi.advanceTimersByTime(30000);
    expect(pagina.estadoReporteMensual).toBe('error');
    expect(pagina.reporteMensualListo).toBe(false);
  });
  it.each([{ respuesta: [] }, { respuesta: filas.map(f => ({ ...f, tickets: 0 })) }])('deshabilita respuestas vacías o con total cero', ({ respuesta }) => {
    peticiones[0].respuesta.next(respuesta);
    expect(pagina.estadoReporteMensual).toBe('sin_datos');
    expect(pagina.datosReporteMensual).toBeNull();
  });
  it('rechaza respuestas inválidas y reintenta un fallo de render sin realizar HTTP adicional', () => {
    peticiones[0].respuesta.next([{ ...filas[0], tickets: -1 }]);
    expect(pagina.estadoReporteMensual).toBe('error');
    pagina.cargarVolumenMensual(); preparar();
    const version = pagina.datosReporteMensual!.version;
    pagina.fallarRenderMensual(version);
    expect(pagina.reporteMensualListo).toBe(false);
    pagina.reintentarReporteMensual();
    expect(peticiones).toHaveLength(2);
    pagina.confirmarRenderMensual(version);
    expect(pagina.reporteMensualListo).toBe(false);
    pagina.confirmarRenderMensual(pagina.datosReporteMensual!.version);
    expect(pagina.reporteMensualListo).toBe(true);
  });
  it('captura solo el documento a escala alta, nombra el PNG y limpia el enlace en descargas sucesivas', async () => {
    preparar();
    await descargar();
    expect(toPng).toHaveBeenCalledWith(documento, expect.objectContaining({ width: 1400, pixelRatio: 2, skipFonts: true, skipAutoScale: true }));
    const enlace = click.mock.instances[0] as HTMLAnchorElement;
    expect(enlace.download).toMatch(/^CANVIA-Incidentes-Mensuales-2024-01-01_2024-03-31-\d{4}-\d{2}-\d{2}\.png$/);
    expect(enlace.isConnected).toBe(false);
    await descargar();
    expect(click).toHaveBeenCalledTimes(2);
    expect(peticiones).toHaveLength(1);
  });
  it('controla doble clic y descarta la captura si cambian filtros antes de terminar', async () => {
    preparar();
    let terminar!: (imagen: string) => void;
    vi.mocked(toPng).mockImplementation(() => new Promise(resolve => { terminar = resolve; }));
    const descarga = descargar();
    await descargar();
    expect(toPng).toHaveBeenCalledOnce();
    pagina.filtrosActuales.proyecto = 'Otro proyecto'; pagina.cargarVolumenMensual();
    terminar('data:image/png;base64,' + 'a'.repeat(150)); await descarga;
    expect(click).not.toHaveBeenCalled();
    expect(pagina.errorExportacionMensual).toContain('cambiaron');
    expect(pagina.exportandoReporteMensual).toBe(false);
  });
  it('no entrega capturas tras abandonar la página', async () => {
    preparar();
    let terminar!: (imagen: string) => void;
    vi.mocked(toPng).mockImplementation(() => new Promise(resolve => { terminar = resolve; }));
    const descarga = descargar(); pagina.ngOnDestroy();
    terminar('data:image/png;base64,' + 'a'.repeat(150)); await descarga;
    expect(click).not.toHaveBeenCalled();
    expect(pagina.reporteMensualListo).toBe(false);
  });
  it('permite reintentar fallos de captura sin HTTP y rechaza imágenes inválidas', async () => {
    preparar(); vi.mocked(toPng).mockRejectedValueOnce(new Error('Captura ficticia'));
    await descargar();
    expect(pagina.errorExportacionMensual).toBeTruthy();
    expect(pagina.exportandoReporteMensual).toBe(false);
    vi.mocked(toPng).mockResolvedValueOnce('data:,');
    await descargar(); expect(click).not.toHaveBeenCalled();
    await descargar(); expect(click).toHaveBeenCalledOnce();
    expect(pagina.errorExportacionMensual).toBeNull();
  });
  it('reduce escala en documentos largos y rechaza dimensiones excesivas sin capturar', async () => {
    preparar(); Object.defineProperty(documento, 'scrollHeight', { value: 5000, configurable: true });
    await descargar();
    expect(toPng).toHaveBeenLastCalledWith(documento, expect.objectContaining({ pixelRatio: 1 }));
    Object.defineProperty(documento, 'scrollHeight', { value: 17000, configurable: true });
    await descargar(); expect(toPng).toHaveBeenCalledOnce();
    expect(pagina.errorExportacionMensual).toContain('tamaño');
    Object.defineProperty(documento, 'scrollWidth', { value: 0 });
    await descargar(); expect(toPng).toHaveBeenCalledOnce();
  });
  it('no consulta IA al cargar volumen; usa fuente GET exacta y espera nuevo render', async () => {
    preparar(); expect(ia).not.toHaveBeenCalled();
    const version = pagina.datosReporteMensual!.version;
    const respuesta = new Subject<typeof respuestaIA>(); ia.mockReturnValue(respuesta);
    pagina.descargarReporteMensual(); pagina.descargarReporteMensual();
    expect(ia).toHaveBeenCalledOnce();
    expect(ia.mock.calls[0][0]).toEqual({ reporte: 'R01', filtros: peticiones[0].filtros,
      datos: { volumen: filas, disponibilidad: { fecha_min: '2024-01-01', fecha_max: '2024-03-31' } } });
    expect(pagina.estadoReporteMensual).toBe('analizando');
    pagina.confirmarRenderMensual(version); expect(toPng).not.toHaveBeenCalled();
    respuesta.next(respuestaIA); respuesta.complete();
    expect(pagina.datosReporteMensual?.recomendacion).toBe('Acción IA');
    expect(pagina.datosReporteMensual?.narrativa?.origen).toBe('ia');
    expect(pagina.datosReporteMensual!.version).not.toBe(version);
    pagina.confirmarRenderMensual(version); expect(toPng).not.toHaveBeenCalled();
    pagina.confirmarRenderMensual(pagina.datosReporteMensual!.version);
    for (let i = 0; i < 5; i++) await Promise.resolve();
    expect(toPng).toHaveBeenCalledOnce();
  });
  it('si falla una descarga IA posterior, recupera reglas originales y no reutiliza IA anterior', async () => {
    preparar(); const local = pagina.datosReporteMensual!;
    await descargar(); expect(pagina.datosReporteMensual?.narrativa?.origen).toBe('ia');
    ia.mockImplementation(() => throwError(() => new HttpErrorResponse({ status: 503,
      error: { detail: { codigo: 'REPORTE_IA_NO_DISPONIBLE' } } })));
    await descargar();
    expect(pagina.datosReporteMensual?.hallazgos).toEqual(local.hallazgos);
    expect(pagina.datosReporteMensual?.conclusion).toBe(local.conclusion);
    expect(pagina.datosReporteMensual?.recomendacion).toBe(local.recomendacion);
    expect(pagina.datosReporteMensual?.narrativa?.origen).toBe('reglas');
  });
  it.each([409, 422, 401, 403, 500])('bloquea PNG y obliga a reconsultar volumen ante HTTP %s', status => {
    preparar(); ia.mockImplementation(() => throwError(() => new HttpErrorResponse({ status })));
    pagina.descargarReporteMensual();
    expect(pagina.estadoReporteMensual).toBe('error'); expect(pagina.datosReporteMensual).toBeNull();
    expect(toPng).not.toHaveBeenCalled(); pagina.reintentarReporteMensual(); expect(peticiones).toHaveLength(2);
  });
  it('invalida el POST IA en curso cuando cambian filtros', () => {
    preparar(); const respuesta = new Subject<typeof respuestaIA>(); ia.mockReturnValue(respuesta);
    pagina.descargarReporteMensual(); pagina.cargarVolumenMensual();
    respuesta.next(respuestaIA); respuesta.complete();
    expect(pagina.datosReporteMensual).toBeNull(); expect(pagina.exportandoReporteMensual).toBe(false);
    expect(toPng).not.toHaveBeenCalled();
  });

  it('R01 conserva los grupos reales en GET y POST y solo combina texto en el PNG', async () => {
    const grupos = ['BASE DE DATOS Y EBS', 'N1 Cross Enterprise Data & SAP Platforms'];
    pagina.filtrosActuales.grupo_resolutor = [...grupos].reverse();
    pagina.cargarVolumenMensual();
    expect(peticiones.at(-1)!.filtros['grupo_resolutor']).toEqual(grupos);
    preparar();
    expect(pagina.datosReporteMensual?.filtros.grupo_resolutor).toBe(grupos.join(' / '));
    await descargar();
    expect(ia.mock.calls[0][0].filtros.grupo_resolutor).toEqual(grupos);
    expect(click).toHaveBeenCalledOnce();
  });

});


