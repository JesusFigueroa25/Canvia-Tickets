import { toPng } from 'html-to-image';
import { cantidadPaginasReporte, unirPaginasReporte, crearVistaReporte, paginarVistaReporte, VistaMatrizParalela, OpcionesVistaMatrizParalela, etiquetaPeriodo } from '../../charts/Paralelos/parallel-resolver-report/parallel-resolver-report.utils';
import { cantidadPaginasDrilldown, unirPaginasDrilldown } from '../../charts/Paralelos/parallel-resolver-ticket-explorer-dialog/parallel-resolver-ticket-explorer-dialog.utils';
import { ThemeService } from '../../../services/theme.service';
import { withCanviaChartTheme } from '../../charts/chart-theme';
import type { ChartOptions } from 'chart.js';
import { auroraSoftChart } from '../../charts/aurora-soft-chart';
import {
  AfterViewInit, ChangeDetectorRef, Component, ElementRef, HostListener,
  OnDestroy, OnInit, ViewChild, Optional, effect
} from '@angular/core';
import { FormBuilder, Validators } from '@angular/forms';
import Chart from 'chart.js/auto';
import type { Plugin } from 'chart.js';
import ChartDataLabels from 'chartjs-plugin-datalabels';
import { catchError, defer, EMPTY, from, map, mergeMap, Observable, Subscription, tap, timeout, switchMap, concatMap, range, toArray, timer, finalize, firstValueFrom, Subject, takeUntil } from 'rxjs';
import {
  TipoTicketParalelo, TicketsParallelDashboardFilters, TicketsParallelFilters,
  TicketsParallelKPI, TicketsParallelMonthlyItem, TicketsParallelResolverItem,
  TicketsParallelResolverDurationPage,
  TicketsParallelProjectItem, TicketsParallelTicketsOut, TicketsParallelTicketItem,
  TicketsParallelReportOut, TicketsParallelReportQuery,
  TicketsParallelReportPeriod, TicketsParallelDrilldownOut, TicketsParallelDrilldownQuery,
  TicketsParallelDetailContextOut
} from '../../../models/tickets-manual-updates';
import { TicketsManualUpdatesService } from '../../../services/tickets-manual-updates.service';

type Seccion = 'kpis' | 'resumen' | 'resolutores' | 'duraciones' | 'proyectos' | 'tickets' | 'detalle'
  | 'reporte' | 'drilldown';
type TipoFiltroTicket = TipoTicketParalelo | 'sin_tareas' | null;
type Estado = { cargando: boolean; error: string | null };
type Pagina = { pagina: number; tamano: number };

@Component({
  selector: 'app-tickets-parallel-analysis',
  standalone: false,
  styleUrl: './tickets-parallel-analysis.css',
  templateUrl: './tickets-parallel-analysis.html',
})
export class TicketsParallelAnalysis implements OnInit, AfterViewInit, OnDestroy {
  readonly grupoPorDefecto = 'BASE DE DATOS Y EBS';
  readonly filtrosForm;
  readonly estados: Record<Seccion, Estado> = {
    kpis: { cargando: false, error: null }, resumen: { cargando: false, error: null },
    resolutores: { cargando: false, error: null }, duraciones: { cargando: false, error: null },
    proyectos: { cargando: false, error: null },
    tickets: { cargando: false, error: null }, detalle: { cargando: false, error: null },
    reporte: { cargando: false, error: null }, drilldown: { cargando: false, error: null }
  };

  @ViewChild('resumenCanvas') resumenCanvas!: ElementRef<HTMLCanvasElement>;
  @ViewChild('resumenFs') resumenFs?: ElementRef<HTMLElement>;
  opcionesFiltros: TicketsParallelFilters = {
    fecha_min: null, fecha_max: null, grupos_resolutores: [], prioridades: [],
    motivos: [], proyectos: [], tipos_ticket: []
  };
  fechaMin: Date | null = null;
  fechaMax: Date | null = null;
  filtrosListos = false;
  cargandoFiltros = false;
  errorFiltros: string | null = null;
  busquedaProyecto = '';
  periodoSeleccionado: string | null = null;
  filtrosActuales: TicketsParallelDashboardFilters = {};
  filtrosEfectivos: TicketsParallelDashboardFilters = {};
  kpis: TicketsParallelKPI | null = null;
  resumenMensual: TicketsParallelMonthlyItem[] = [];
  datosResolutores: TicketsParallelResolverItem[] = [];
  datosDuraciones: TicketsParallelResolverDurationPage | null = null;
  @ViewChild('reportePng') reportePng?: ElementRef<HTMLElement>;
  datosReportePng: VistaMatrizParalela | null = null;
  filtrosReportePng: string[] = [];
  generadoReportePng = '';
  exportandoReporte = false;
  errorExportacion: string | null = null;
  private versionExport = 0;
  private readonly cancelarConsultaExportacion = new Subject<void>();
  private matrizReporte: TicketsParallelReportOut | null = null;
  private reporteFiltrado: VistaMatrizParalela | null = null;
  datosReporte: VistaMatrizParalela | null = null;
  opcionesReporte: OpcionesVistaMatrizParalela = {
    vista: 'semanal', semana: null, pagina: 1, tamano: 25, orden: 'segundos', direccion: 'desc', periodoOrden: null
  };
  datosDrilldown: TicketsParallelDrilldownOut | null = null;
  errorAperturaDrilldown: string | null = null;
  private versionDrilldown = 0;
  private abriendoDrilldown = false;
  consultaDrilldown: TicketsParallelDrilldownQuery | null = null;
  duracionMinSegundos: number | null = null;
  duracionMaxSegundos: number | null = null;
  datosProyectos: TicketsParallelProjectItem[] = [];
  datosTickets: TicketsParallelTicketsOut | null = null;
  detalleTicket: TicketsParallelDetailContextOut | null = null;
  ticketSeleccionado: TicketsParallelTicketItem | null = null;
  paginaTickets = 1;
  tamanoTickets = 100;
  tipoTicketLocal: TipoTicketParalelo | null = null;
  resolutorBusqueda = '';
  ticketBusqueda = '';
  buscandoTicket = false;
  graficoExpandido = false;
  errorPantallaCompleta: string | null = null;

  private chart: Chart<'bar', number[], string> | null = null;
  private chartOptionsLight: ChartOptions<'bar'> = {};

  get darkMode(): boolean { return this.themeService?.theme() === 'dark'; }
  private filtrosSub?: Subscription;
  private dashboardSub?: Subscription;
  private ticketsSub?: Subscription;
  private duracionesSub?: Subscription;
  private detalleSub?: Subscription;
  private reporteSub?: Subscription;
  private drilldownSub?: Subscription;
  private version = 0;
  private destruido = false;
  private readonly colores = [
    '#DC2626', // Incidentes
    '#2563EB', // Requerimientos
    '#16835B'  // Tareas
  ];

  private readonly etiquetas = [
    'Incidentes en paralelo',
    'Requerimientos en paralelo',
    'Tareas en paralelo'
  ];
  constructor(private fb: FormBuilder, private service: TicketsManualUpdatesService,
    private cdr: ChangeDetectorRef,
    @Optional() private readonly themeService?: ThemeService) {
    if (this.themeService) {
      effect(() => {
        const dark = this.darkMode;
        if (this.chart) {
          this.chart.options = withCanviaChartTheme(this.chartOptionsLight, dark);
          this.chart.update('none');
        }
      });
    }

    this.filtrosForm = this.fb.group({
      desde: this.fb.control<Date | null>(null, Validators.required),
      hasta: this.fb.control<Date | null>(null, Validators.required),
      grupo_resolutor: this.fb.control<string | null>(this.grupoPorDefecto),
      prioridad: this.fb.control<string | null>(null),
      motivo: this.fb.control<string | null>(null),
      proyectos: this.fb.nonNullable.control<string[]>([]),
      ticket_type: this.fb.control<TipoFiltroTicket>(null)
    });
  }

  ngOnInit(): void { this.cargarOpcionesFiltros(true); }
  ngAfterViewInit(): void { this.inicializarGrafico(); }
  ngOnDestroy(): void {
    this.destruido = true;
    ++this.version;
    this.filtrosSub?.unsubscribe();
    this.cancelarConsultas();
    this.chart?.destroy();
    this.chart = null;
  }

  private fecha(valor: string | null): Date | null {
    if (!valor) return null;
    const [y, m, d] = valor.split('-').map(Number);
    const result = new Date(y, m - 1, d);
    return Number.isNaN(result.getTime()) ? null : result;
  }
  private iso(valor: Date | null): string | undefined {
    if (!(valor instanceof Date) || Number.isNaN(valor.getTime())) return undefined;
    return `${valor.getFullYear()}-${String(valor.getMonth() + 1).padStart(2, '0')}-${String(valor.getDate()).padStart(2, '0')}`;
  }
  get rangoInvalido(): boolean {
    const { desde, hasta } = this.filtrosForm.getRawValue();
    return !!(desde && hasta && (desde > hasta ||
      (this.fechaMin && desde < this.fechaMin) || (this.fechaMax && hasta > this.fechaMax)));
  }
  get cargandoDashboard(): boolean {
    return (['kpis', 'resumen', 'resolutores', 'duraciones', 'proyectos', 'tickets', 'reporte'] as const)
      .some(s => this.estados[s].cargando);
  }
  get hayResumen(): boolean {
    return this.resumenMensual.some(r =>
      r.incidentes_paralelos > 0 ||
      r.requerimientos_paralelos > 0 ||
      r.tareas_paralelas > 0
    );
  }
  get cantidadResolutores(): number { return new Set(this.datosResolutores.map(r => r.resolutor)).size; }
  get cantidadProyectos(): number { return new Set(this.datosProyectos.map(r => r.proyecto)).size; }
  get etiquetaRangoAplicado(): string {
    return this.filtrosEfectivos.desde && this.filtrosEfectivos.hasta
      ? `${this.filtrosEfectivos.desde} al ${this.filtrosEfectivos.hasta}` : '—';
  }

  nombreTipoFiltro(tipo: TipoFiltroTicket): string {
    switch (tipo) {
      case 'Incident': return 'Incidentes';
      case 'Service Request': return 'Requerimientos';
      case 'Task Ticket': return 'Tareas';
      case 'sin_tareas': return 'Incidentes y requerimientos (sin tareas)';
      default: return 'Todos los tipos';
    }
  }
  get etiquetaTipoAplicado(): string {
    return this.nombreTipoFiltro(this.filtrosEfectivos.incluir_tareas === false
      && !this.filtrosEfectivos.ticket_type ? 'sin_tareas' : this.filtrosEfectivos.ticket_type ?? null);
  }

  cargarOpcionesFiltros(inicial = false): void {
    this.filtrosSub?.unsubscribe();
    this.cargandoFiltros = true;
    this.filtrosListos = false;
    this.errorFiltros = null;
    const grupo = this.filtrosForm.controls.grupo_resolutor.value;
    this.filtrosSub = this.service.obtenerFiltros(grupo).pipe(timeout(120000)).subscribe({
      next: datos => {
        if (this.destruido) return;
        this.opcionesFiltros = datos;
        this.fechaMin = this.fecha(datos.fecha_min);
        this.fechaMax = this.fecha(datos.fecha_max);
        const actual = this.filtrosForm.getRawValue();
        let desde = inicial ? this.fechaMin : actual.desde;
        let hasta = inicial ? this.fechaMax : actual.hasta;
        if (!desde || (this.fechaMin && desde < this.fechaMin)) desde = this.fechaMin;
        if (!hasta || (this.fechaMax && hasta > this.fechaMax)) hasta = this.fechaMax;
        if (!this.fechaMin || !this.fechaMax || (desde && hasta && desde > hasta)) {
          desde = this.fechaMin; hasta = this.fechaMax;
        }
        this.filtrosForm.patchValue({
          desde, hasta,
          proyectos: actual.proyectos.filter(p => datos.proyectos.includes(p)),
          prioridad: actual.prioridad && datos.prioridades.includes(actual.prioridad) ? actual.prioridad : null,
          motivo: actual.motivo && datos.motivos.includes(actual.motivo) ? actual.motivo : null,
          ticket_type: actual.ticket_type === 'sin_tareas' ? 'sin_tareas' :
            actual.ticket_type && datos.tipos_ticket.includes(actual.ticket_type) ? actual.ticket_type : null
        });
        this.cargandoFiltros = false;
        this.filtrosListos = !!(this.fechaMin && this.fechaMax);
        if (!this.filtrosListos) this.errorFiltros = 'No hay intervalos disponibles para el grupo seleccionado.';
        if (inicial && this.filtrosListos) this.aplicarFiltros();
        this.cdr.markForCheck();
      },
      error: () => {
        this.cargandoFiltros = false;
        this.errorFiltros = 'No se pudieron cargar las opciones de filtros. Reintenta.';
        this.cdr.markForCheck();
      }
    });
  }

  cambiarGrupoResolutor(): void {
    this.filtrosForm.patchValue({ proyectos: [], prioridad: null, motivo: null, ticket_type: null });
    this.busquedaProyecto = '';
    this.cargarOpcionesFiltros();
  }
  limpiarSeleccionProyectos(evento?: Event): void {
    evento?.stopPropagation();
    this.filtrosForm.controls.proyectos.setValue([]);
    this.busquedaProyecto = '';
  }
  buscarProyecto(evento: Event): void { this.busquedaProyecto = (evento.target as HTMLInputElement).value; }
  coincideBusquedaProyecto(proyecto: string): boolean {
    const normalizar = (v: string) => v.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase().trim();
    return normalizar(proyecto).includes(normalizar(this.busquedaProyecto));
  }
  get hayProyectosCoincidentes(): boolean { return this.opcionesFiltros.proyectos.some(p => this.coincideBusquedaProyecto(p)); }
  aplicarFiltros(): void {
    if (!this.filtrosListos || this.cargandoFiltros || this.filtrosForm.invalid || this.rangoInvalido) {
      this.filtrosForm.markAllAsTouched();
      return;
    }
    const f = this.filtrosForm.getRawValue();
    const proyectos = [...new Set(f.proyectos)];
    if (proyectos.length > 200) { this.errorFiltros = 'Selecciona un máximo de 200 proyectos o deja la selección vacía para consultar todos.'; return; }
    this.errorFiltros = null;
    this.filtrosActuales = {
      desde: this.iso(f.desde), hasta: this.iso(f.hasta), grupo_resolutor: f.grupo_resolutor,
      prioridad: f.prioridad, motivo: f.motivo, proyectos, todos_proyectos: proyectos.length === 0,
      ticket_type: f.ticket_type === 'sin_tareas' ? null : f.ticket_type,
      incluir_tareas: f.ticket_type !== 'sin_tareas'
    };
    this.periodoSeleccionado = null;
    this.tipoTicketLocal = null;
    this.cargarDashboard(true);
  }
  limpiarFiltros(): void {
    ++this.version;
    this.cancelarConsultas();
    this.resetDatos(true);
    this.filtrosActuales = {};
    this.filtrosEfectivos = {};
    this.periodoSeleccionado = null;
    this.tipoTicketLocal = null;
    this.duracionMinSegundos = null;
    this.duracionMaxSegundos = null;
    this.busquedaProyecto = '';
    this.filtrosForm.reset({
      desde: null, hasta: null, grupo_resolutor: this.grupoPorDefecto,
      prioridad: null, motivo: null, proyectos: [], ticket_type: null
    });
    this.cargarOpcionesFiltros(true);
  }

  cambiarPeriodo(periodo: string | null): void {
    if (periodo === this.periodoSeleccionado || this.estados.resumen.cargando ||
      (periodo && !this.resumenMensual.some(r => r.periodo === periodo))) return;
    this.periodoSeleccionado = periodo;
    this.actualizarGrafico();
    this.cargarDashboard(false);
  }
  private calcularFiltrosEfectivos(): TicketsParallelDashboardFilters {
    const f = { ...this.filtrosActuales, proyectos: [...(this.filtrosActuales.proyectos ?? [])] };
    if (this.periodoSeleccionado) {
      const [y, m] = this.periodoSeleccionado.split('-').map(Number);
      const inicio = `${this.periodoSeleccionado}-01`;
      const fin = this.iso(new Date(y, m, 0))!;
      f.desde = f.desde && f.desde > inicio ? f.desde : inicio;
      f.hasta = f.hasta && f.hasta < fin ? f.hasta : fin;
    }
    return f;
  }
  private cancelarConsultas(): void {
    this.invalidarExportacion();
    this.dashboardSub?.unsubscribe(); this.ticketsSub?.unsubscribe();
    this.duracionesSub?.unsubscribe(); this.detalleSub?.unsubscribe();
    this.reporteSub?.unsubscribe(); this.drilldownSub?.unsubscribe();
  }
  private resetDatos(incluirResumen: boolean): void {
    this.kpis = null; this.datosResolutores = []; this.datosDuraciones = null;
    this.datosProyectos = []; this.datosTickets = null;
    this.matrizReporte = null;
    this.reporteFiltrado = null;
    this.datosReporte = null;
    this.opcionesReporte = { ...this.opcionesReporte, pagina: 1, semana: null };
    this.cerrarDrilldown();
    this.detalleTicket = null; this.ticketSeleccionado = null; this.paginaTickets = 1;
    for (const s of Object.keys(this.estados) as Seccion[]) {
      if (s !== 'resumen' || incluirResumen) this.estados[s] = { cargando: false, error: null };
    }
    if (incluirResumen) { this.resumenMensual = []; this.actualizarGrafico(); }
  }
  private consulta<T>(seccion: Seccion, solicitar: () => Observable<T>, aceptar: (dato: T) => void,
    version: number): Observable<void> {
    return defer(solicitar).pipe(timeout(120000), tap(dato => {
      if (this.destruido || version !== this.version) return;
      aceptar(dato);
      this.estados[seccion] = { cargando: false, error: null };
      this.cdr.markForCheck();
    }), map(() => undefined), catchError((error: unknown) => {
      if (!this.destruido && version === this.version) {
        this.estados[seccion] = {
          cargando: false, error: error instanceof Error && error.name === 'TimeoutError'
            ? 'La consulta tardó demasiado. Reintenta.' : 'No se pudo cargar esta información. Reintenta.'
        };
        this.cdr.markForCheck();
      }
      return EMPTY;
    }));
  }
  cargarDashboard(incluirResumen = true): void {
    if (!this.filtrosActuales.desde || !this.filtrosActuales.hasta) return;
    ++this.version;
    this.cancelarConsultas();
    this.resetDatos(incluirResumen);
    const v = this.version;
    const f = this.calcularFiltrosEfectivos();
    this.filtrosEfectivos = f;
    const global = { ...this.filtrosActuales, proyectos: [...(this.filtrosActuales.proyectos ?? [])] };
    const trabajos: Observable<void>[] = [];
    const agregar = <T>(s: Seccion, pedir: () => Observable<T>, recibir: (d: T) => void) => {
      this.estados[s] = { cargando: true, error: null };
      trabajos.push(this.consulta(s, pedir, recibir, v));
    };
    agregar('kpis', () => this.service.obtenerKpis(f), d => this.kpis = d);
    if (incluirResumen) agregar('resumen', () => this.service.obtenerResumenEjecutivoMensual(global), d => {
      this.resumenMensual = [...d].sort((a, b) => a.periodo.localeCompare(b.periodo));
      this.actualizarGrafico();
    });
    // Una sola descarga de agregados por dimensión. Tablas y gráficos comparten estos arrays.
    agregar('resolutores', () => this.service.obtenerParalelosResolutores(f), d => this.datosResolutores = d);
    agregar('duraciones', () => this.service.obtenerDuracionParalelosResolutores(
      f, 1, 100, this.duracionMinSegundos, this.duracionMaxSegundos
    ), d => this.datosDuraciones = d);
    agregar('proyectos', () => this.service.obtenerParalelosProyectos(f), d => this.datosProyectos = d);
    agregar(
      'tickets',
      () => this.service.obtenerParalelosTickets(
        f,
        this.paginaTickets,
        this.tamanoTickets,
        this.tipoTicketLocal,
        this.resolutorBusqueda,
        this.ticketBusqueda
      ),
      d => this.datosTickets = d
    );
    const opcionesReporte = { ...this.opcionesReporte };
    agregar('reporte', () => this.obtenerMatrizReporte(f, opcionesReporte),
      d => this.aceptarReporte(d));
    // Limitar a dos consultas simultáneas; el backend reutiliza el snapshot V2.
    this.dashboardSub = from(trabajos).pipe(mergeMap(t => t, 2)).subscribe();
    this.cdr.markForCheck();
  }
  reintentarDashboard(): void { this.cargarDashboard(true); }

  /** Cambiar el rango de duración consulta solo el endpoint de tiempos, no todo el dashboard. */
  cambiarRangoDuraciones(rango: { minimoSegundos: number | null; maximoSegundos: number | null }): void {
    const minimo = rango.minimoSegundos;
    const maximo = rango.maximoSegundos;
    if (!this.filtrosEfectivos.desde || !this.filtrosEfectivos.hasta ||
      (minimo !== null && (!Number.isInteger(minimo) || minimo < 0)) ||
      (maximo !== null && (!Number.isInteger(maximo) || maximo < 0)) ||
      (minimo !== null && maximo !== null && minimo > maximo)) return;
    if (minimo === this.duracionMinSegundos && maximo === this.duracionMaxSegundos) return;
    this.duracionMinSegundos = minimo;
    this.duracionMaxSegundos = maximo;
    this.cargarDuraciones();
  }

  reintentarDuraciones(): void { this.cargarDuraciones(); }

  private cargarDuraciones(): void {
    if (!this.filtrosEfectivos.desde || !this.filtrosEfectivos.hasta) return;
    this.duracionesSub?.unsubscribe();
    this.datosDuraciones = null;
    this.estados.duraciones = { cargando: true, error: null };
    this.duracionesSub = this.consulta(
      'duraciones',
      () => this.service.obtenerDuracionParalelosResolutores(
        this.filtrosEfectivos, 1, 100, this.duracionMinSegundos, this.duracionMaxSegundos
      ),
      datos => this.datosDuraciones = datos,
      this.version
    ).subscribe();
    this.cdr.markForCheck();
  }

  private obtenerMatrizReporte(filtros: TicketsParallelDashboardFilters, opciones: TicketsParallelReportQuery): Observable<TicketsParallelReportOut> {
    const pedir = (pagina: number) => this.service.obtenerReporteParalelosResolutores(filtros, {
      vista: opciones.vista, semana: opciones.semana, orden: 'segundos', direccion: 'desc',
      pagina, tamano: 100,
      ...(opciones.incluir_resolutores_sin_paralelismo === true
        ? { incluir_resolutores_sin_paralelismo: true } : {})
    }).pipe(timeout(120000));

    return pedir(1).pipe(switchMap(primero => {
      const cantidad = cantidadPaginasReporte(primero);
      return range(2, cantidad - 1).pipe(
        concatMap(pagina => pedir(pagina)),
        toArray(),
        map(resto => unirPaginasReporte([primero, ...resto]))
      );
    }));
  }

  private aceptarReporte(datos: TicketsParallelReportOut): void {
    this.matrizReporte = datos;
    this.opcionesReporte = { ...this.opcionesReporte, vista: datos.vista, semana: datos.semana, pagina: 1 };
    if (this.opcionesReporte.periodoOrden &&
      !datos.periodos.some(p => p.en_rango && p.periodo === this.opcionesReporte.periodoOrden)) {
      this.opcionesReporte = { ...this.opcionesReporte, periodoOrden: null, orden: 'segundos', direccion: 'desc' };
    }
    this.actualizarVistaReporte();
  }

  private actualizarVistaReporte(reconstruir = true): void {
    if (!this.matrizReporte) return;
    if (reconstruir || !this.reporteFiltrado) {
      this.reporteFiltrado = crearVistaReporte(this.matrizReporte, this.opcionesReporte);
    }
    this.datosReporte = paginarVistaReporte(this.reporteFiltrado,
      this.opcionesReporte.pagina ?? 1, this.opcionesReporte.tamano ?? 25);
    this.opcionesReporte = { ...this.opcionesReporte, pagina: this.datosReporte.pagina };
    this.cdr.markForCheck();
  }

  cambiarOpcionesReporte(cambios: OpcionesVistaMatrizParalela): void {
    if (!this.filtrosEfectivos.desde || !this.filtrosEfectivos.hasta || this.estados.reporte.cargando) return;
    const anterior = this.opcionesReporte;
    const siguiente = { ...anterior, ...cambios };
    if (siguiente.vista === 'mensual' || (cambios.vista && cambios.vista !== anterior.vista && cambios.semana === undefined)) {
      siguiente.semana = null;
    }
    const cambiaPeriodo = siguiente.vista !== anterior.vista || siguiente.semana !== anterior.semana;
    const cambiaFiltroLocal = siguiente.orden !== anterior.orden || siguiente.direccion !== anterior.direccion ||
      siguiente.periodoOrden !== anterior.periodoOrden ||
      siguiente.resolutor_busqueda !== anterior.resolutor_busqueda;
    if (cambiaPeriodo || cambiaFiltroLocal || siguiente.tamano !== anterior.tamano) siguiente.pagina = 1;
    if (!this.paginaValida(siguiente.pagina, siguiente.tamano)) return;
    this.opcionesReporte = siguiente;
    if (cambiaPeriodo) {
      this.cargarReporte();
    } else {
      if (cambiaFiltroLocal) {
        this.invalidarExportacion();
        this.cerrarDrilldown();
      }
      this.actualizarVistaReporte(cambiaFiltroLocal);
    }
  }

  private paginaValida(pagina = 1, tamano = 25): boolean {
    return Number.isInteger(pagina) && pagina >= 1 && Number.isInteger(tamano) && tamano >= 1 && tamano <= 100;
  }

  reintentarReporte(): void {
    if (!this.estados.reporte.cargando) this.cargarReporte();
  }

  private cargarReporte(): void {
    if (!this.filtrosEfectivos.desde || !this.filtrosEfectivos.hasta) return;
    this.invalidarExportacion();
    this.reporteSub?.unsubscribe();
    this.cerrarDrilldown();
    this.matrizReporte = null;
    this.reporteFiltrado = null;
    this.datosReporte = null;
    const f = this.filtrosEfectivos;
    const opciones = { ...this.opcionesReporte };
    this.estados.reporte = { cargando: true, error: null };
    this.reporteSub = this.consulta('reporte',
      () => this.obtenerMatrizReporte(f, opciones),
      d => this.aceptarReporte(d), this.version).subscribe();
    this.cdr.markForCheck();
  }

  get resolutorDrilldown(): string {
    return this.datosReporte?.items.find(r => r.usuario_id === this.consultaDrilldown?.usuario_id)?.resolutor ?? '';
  }

  private invalidarExportacion(): void {
    ++this.versionExport;
    this.cancelarConsultaExportacion.next();
    this.exportandoReporte = false;
    this.datosReportePng = null;
    this.errorExportacion = null;
  }

  private async limiteExport<T>(p: Promise<T>, ms = 45000): Promise<T> {
    let timer: ReturnType<typeof setTimeout> | undefined;
    try {
      return await Promise.race([p, new Promise<T>((_, reject) => {
        timer = setTimeout(() => reject(new Error('La generación del PNG excedió el tiempo permitido.')), ms);
      })]);
    } finally { if (timer !== undefined) clearTimeout(timer); }
  }

  get puedeDescargarReporte(): boolean {
    // Puede haber un padrón exportable aun cuando la tabla interactiva no
    // tenga cruces o la búsqueda solo coincida con especialistas sin cruces.
    return !!this.reporteFiltrado?.periodos.some(p => p.en_rango) && !this.estados.reporte.cargando &&
      !this.estados.reporte.error && !this.exportandoReporte;
  }

  async descargarReporteParalelos(): Promise<void> {
    const reporteVisible = this.reporteFiltrado;
    if (!this.puedeDescargarReporte || !reporteVisible) return;
    const id = ++this.versionExport;
    const vigente = () => !this.destruido && id === this.versionExport;
    const comprobar = () => { if (!vigente()) throw new Error('Exportación cancelada.'); };
    const f = { ...this.filtrosEfectivos, proyectos: this.filtrosEfectivos.proyectos?.slice() };
    const opciones = {
      ...this.opcionesReporte,
      vista: reporteVisible.vista, semana: reporteVisible.semana
    };
    const periodoOrden = reporteVisible.periodos.find(p => p.en_rango && p.periodo === opciones.periodoOrden);
    const etiquetaOrden = periodoOrden ? etiquetaPeriodo(periodoOrden) :
      opciones.orden === 'resolutor' ? 'Resolutor' : opciones.orden === 'tickets' ? 'Tickets' : 'TOTAL';
    this.exportandoReporte = true;
    this.errorExportacion = null;
    this.cdr.markForCheck();
    try {
      const matriz = await firstValueFrom(this.obtenerMatrizReporte(f,
        {
          ...opciones,
          // true: incluir todos los especialistas activos (incluso con 0s); false: incluir solo resolutores con tiempo en paralelo.
          incluir_resolutores_sin_paralelismo: false  // incluir_resolutores_sin_paralelismo: false
        }
      ).pipe(timeout(120000), takeUntil(this.cancelarConsultaExportacion)));
      comprobar();
      const reporte = crearVistaReporte(matriz, opciones);
      if (!reporte.periodos.some(p => p.en_rango)) {
        throw new Error('No hay periodos disponibles para generar el reporte.');
      }

      this.filtrosReportePng = [
        'Rango: ' + this.etiquetaRangoAplicado, 'Grupo: ' + (f.grupo_resolutor || 'Todos'),
        'Tipo: ' + this.etiquetaTipoAplicado, 'Prioridad: ' + (f.prioridad || 'Todas'),
        'Motivo: ' + (f.motivo || 'Todos'), 'Proyectos: ' + (f.proyectos?.length ? f.proyectos.join(', ') : 'Todos'),
        'Resolutor: ' + (opciones.resolutor_busqueda?.trim() || 'Todos'),
        'Orden: ' + etiquetaOrden +
        (opciones.direccion === 'asc' ? ' ascendente' : ' descendente')
      ];
      this.generadoReportePng = new Intl.DateTimeFormat('es-PE', { dateStyle: 'short', timeStyle: 'medium', timeZone: 'America/Lima' }).format(new Date());
      this.datosReportePng = reporte;
      this.cdr.detectChanges();
      if (document.fonts) await this.limiteExport(document.fonts.ready);
      await this.limiteExport(new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
      comprobar();
      const elemento = this.reportePng?.nativeElement;
      if (!elemento) throw new Error('No se pudo preparar la matriz para la descarga.');
      const width = Math.ceil(elemento.scrollWidth), height = Math.ceil(elemento.scrollHeight);
      const cabe = (ratio: number) => width * ratio <= 16384 && height * ratio <= 16384 && width * height * ratio * ratio <= 32000000;
      const pixelRatio = cabe(2) ? 2 : 1;
      if (!width || !height || !cabe(pixelRatio)) throw new Error('El reporte excede el tamaño de una imagen PNG. Reduce el rango o los filtros.');
      const imagen = await this.limiteExport(toPng(elemento, { backgroundColor: '#F7F9FB', width, height, pixelRatio, skipFonts: true, skipAutoScale: true }));
      comprobar();
      const enlace = document.createElement('a');
      enlace.download = 'CANVIA-Tickets-Paralelos-' + reporte.vista + '-' + reporte.periodo_visible_desde + '_' + reporte.periodo_visible_hasta + '.png';
      enlace.href = imagen; enlace.click();
    } catch (err) {
      if (vigente()) this.errorExportacion = err instanceof Error ? err.message : 'No se pudo generar el PNG.';
    } finally {
      if (vigente()) { this.datosReportePng = null; this.exportandoReporte = false; this.cdr.markForCheck(); }
    }
  }

  abrirCeldaReporte(usuarioId: number, periodo: TicketsParallelReportPeriod): void {
    const actual = this.datosReporte?.periodos.find(p => p.periodo === periodo.periodo);
    if (!actual || !actual.en_rango || !actual.desde || !actual.hasta) return;
    this.abrirDrilldown(usuarioId, actual.desde, actual.hasta);
  }

  abrirTotalReporte(usuarioId: number): void {
    const reporte = this.datosReporte;
    if (reporte?.periodo_visible_desde && reporte.periodo_visible_hasta) {
      this.abrirDrilldown(usuarioId, reporte.periodo_visible_desde, reporte.periodo_visible_hasta);
    }
  }

  private async abrirDrilldown(usuarioId: number, desde: string, hasta: string): Promise<void> {
    const reporte = this.datosReporte;
    if (this.abriendoDrilldown || this.estados.reporte.cargando || !reporte?.items.some(r => r.usuario_id === usuarioId) ||
      !this.filtrosEfectivos.desde || !this.filtrosEfectivos.hasta ||
      desde < this.filtrosEfectivos.desde || hasta > this.filtrosEfectivos.hasta || desde > hasta) return;
    this.cerrarDrilldown();
    const apertura = this.versionDrilldown;
    const version = this.version;
    this.abriendoDrilldown = true;
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
    } catch {
      if (!this.destruido && apertura === this.versionDrilldown && version === this.version) {
        this.errorAperturaDrilldown = 'No se pudo salir de pantalla completa. Restaura el reporte y vuelve a seleccionar la celda.';
        this.cdr.markForCheck();
      }
      return;
    } finally {
      if (apertura === this.versionDrilldown) this.abriendoDrilldown = false;
    }
    if (this.destruido || apertura !== this.versionDrilldown || version !== this.version ||
      reporte !== this.datosReporte) return;
    this.cerrarDetalle();
    this.consultaDrilldown = {
      usuario_id: usuarioId, periodo_desde: desde, periodo_hasta: hasta,
      pagina: 1, tamano: 25, orden: 'tiempo', ticket_busqueda: ''
    };
    this.cargarDrilldown();
  }

  reintentarDrilldown(): void {
    if (!this.estados.drilldown.cargando) this.cargarDrilldown();
  }

  private obtenerDrilldownCompleto(filtros: TicketsParallelDashboardFilters,
    contexto: TicketsParallelDrilldownQuery): Observable<TicketsParallelDrilldownOut> {
    const pedir = (pagina: number, tamano: number) => this.service.obtenerDrilldownParalelosResolutores(
      filtros, { ...contexto, pagina, tamano, orden: 'tiempo', ticket_busqueda: '' });
    return pedir(1, 100).pipe(switchMap(primera => {
      const paginas = cantidadPaginasDrilldown(primera, contexto);
      return range(2, paginas - 1).pipe(
        concatMap(pagina => pedir(pagina, primera.tamano)),
        toArray(),
        map(restantes => unirPaginasDrilldown(primera, restantes, contexto))
      );
    }));
  }

  private cargarDrilldown(): void {
    if (!this.consultaDrilldown) return;
    this.drilldownSub?.unsubscribe();
    this.datosDrilldown = null;
    const opciones = { ...this.consultaDrilldown };
    const f = this.filtrosEfectivos;
    this.estados.drilldown = { cargando: true, error: null };
    this.drilldownSub = this.consulta('drilldown',
      () => this.obtenerDrilldownCompleto(f, opciones),
      d => this.datosDrilldown = d, this.version).subscribe();
    this.cdr.markForCheck();
  }

  cerrarDrilldown(): void {
    ++this.versionDrilldown;
    this.abriendoDrilldown = false;
    this.errorAperturaDrilldown = null;
    this.drilldownSub?.unsubscribe();
    this.consultaDrilldown = null;
    this.datosDrilldown = null;
    this.estados.drilldown = { cargando: false, error: null };
  }

  // Contratos para el explorador y el diálogo heredados.
  cambiarPaginaTickets(evento: Pagina): void {
    if (this.estados.tickets.cargando || !this.filtrosEfectivos.desde || !Number.isInteger(evento.pagina) ||
      !Number.isInteger(evento.tamano) || evento.pagina < 1 || evento.tamano < 1 || evento.tamano > 100) return;
    this.paginaTickets = evento.pagina; this.tamanoTickets = evento.tamano;
    this.cargarTickets();
  }
  cambiarTipoTicketLocal(tipo: TipoTicketParalelo | null): void {
    if (this.estados.tickets.cargando || tipo === this.tipoTicketLocal || !this.filtrosEfectivos.desde) return;
    this.tipoTicketLocal = tipo; this.paginaTickets = 1; this.cargarTickets();
  }
  cambiarResolutorBusqueda(valor: string): void {
    if (this.destruido || !this.filtrosEfectivos.desde || !this.filtrosEfectivos.hasta ||
      (this.estados.tickets.cargando && !this.buscandoTicket)) return;

    const busqueda = valor.slice(0, 300);
    const anterior = this.resolutorBusqueda.trim().toLowerCase();
    this.resolutorBusqueda = busqueda;
    if (busqueda.trim().toLowerCase() === anterior) return;

    this.paginaTickets = 1;
    this.cargarTickets(300);
  }

  limpiarFiltrosExplorador(): void {
    if (this.destruido || !this.filtrosEfectivos.desde || !this.filtrosEfectivos.hasta ||
      (this.estados.tickets.cargando && !this.buscandoTicket)) return;

    this.resolutorBusqueda = '';
    this.ticketBusqueda = '';
    this.tipoTicketLocal = null;
    this.paginaTickets = 1;
    this.cargarTickets();
  }


  cambiarTicketBusqueda(valor: string): void {
    if (this.destruido || !this.filtrosEfectivos.desde || !this.filtrosEfectivos.hasta ||
      (this.estados.tickets.cargando && !this.buscandoTicket)) return;

    // Conservar lo escrito; solo comparar el criterio normalizado para evitar duplicados.
    const busqueda = valor.slice(0, 20);
    const anterior = this.ticketBusqueda.trim().toLowerCase();
    this.ticketBusqueda = busqueda;
    if (busqueda.trim().toLowerCase() === anterior) return;

    this.paginaTickets = 1;
    this.cargarTickets(300);
  }

  private cargarTickets(esperaMs = 0): void {

    // Cancela tanto el debounce pendiente como la petición HTTP anterior.
    this.ticketsSub?.unsubscribe();
    this.buscandoTicket = esperaMs > 0;

    this.cerrarDetalle();

    this.datosTickets = null;

    this.estados.tickets = {
      cargando: true,
      error: null
    };

    const peticion = this.consulta(
      'tickets',
      () => this.service.obtenerParalelosTickets(
        this.filtrosEfectivos,
        this.paginaTickets,
        this.tamanoTickets,
        this.tipoTicketLocal,
        this.resolutorBusqueda,
        this.ticketBusqueda
      ),
      d => this.datosTickets = d,
      this.version
    );
    const solicitud = esperaMs > 0
      ? timer(esperaMs).pipe(switchMap(() => peticion))
      : peticion;
    this.ticketsSub = solicitud.pipe(finalize(() => {
      this.buscandoTicket = false;
      if (!this.destruido) this.cdr.markForCheck();
    })).subscribe();
    this.cdr.markForCheck();
  }
  abrirDetalle(ticket: TicketsParallelTicketItem): void {
    this.cerrarDrilldown();
    this.detalleSub?.unsubscribe();
    this.ticketSeleccionado = ticket; this.detalleTicket = null;
    this.estados.detalle = { cargando: true, error: null };
    this.detalleSub = this.consulta('detalle', () => this.service.obtenerDetalleTicketParalelo(
      ticket.ticket_id, ticket.ticket_type, ticket.resolutor, this.filtrosEfectivos,
      this.filtrosEfectivos.desde && this.filtrosEfectivos.hasta ? { periodo_desde: this.filtrosEfectivos.desde, periodo_hasta: this.filtrosEfectivos.hasta } : undefined),
      d => this.detalleTicket = d, this.version).subscribe();
  }
  cerrarDetalle(): void {
    this.detalleSub?.unsubscribe(); this.ticketSeleccionado = null; this.detalleTicket = null;
    this.estados.detalle = { cargando: false, error: null };
  }

  nombreMes(periodo: string, corto = false): string {
    const [y, m] = periodo.split('-').map(Number);
    const texto = new Intl.DateTimeFormat('es-PE', { month: corto ? 'short' : 'long', year: 'numeric' }).format(new Date(y, m - 1, 1));
    return texto.charAt(0).toUpperCase() + texto.slice(1);
  }


  private inicializarGrafico(): void {
    if (!this.resumenCanvas) return;

    this.chartOptionsLight = {
      responsive: true,
      maintainAspectRatio: false,
      interaction: {
        mode: 'index',
        intersect: false
      },
      layout: {
        padding: {
          top: 24,
          right: 8,
          left: 8
        }
      },
      plugins: {
        legend: {
          position: 'bottom',
          labels: {
            usePointStyle: true,
            padding: 16,
            color: '#667085'
          }
        },
        datalabels: {
          display: c =>
            Number(c.dataset.data[c.dataIndex] ?? 0) > 0
              ? 'auto'
              : false,
          anchor: 'end',
          align: 'end',
          offset: 2,
          clamp: true,
          clip: false,
          color: () => this.darkMode ? '#F1F5F9' : '#344054',
          font: {
            size: 10,
            weight: 'bold'
          },
          formatter: (v: number) =>
            v.toLocaleString('es-PE')
        },
        tooltip: {
          animations: { opacity: { duration: 0 }, numbers: { duration: 0 } },
          backgroundColor: '#12372D',
          titleColor: '#D1FAE5',
          bodyColor: '#FFFFFF',
          footerColor: '#D1FAE5',
          borderColor: '#326856',
          borderWidth: 1,
          cornerRadius: 12,
          padding: 12,
          titleSpacing: 4,
          bodySpacing: 5,
          caretSize: 6,
          boxPadding: 5,
          callbacks: {
            label: c =>
              `${c.dataset.label}: ${Number(
                c.parsed.y ?? 0
              ).toLocaleString('es-PE')}`
          }
        }
      },
      scales: {
        x: {
          grid: {
            display: false
          },
          ticks: {
            color: '#667085',
            maxRotation: 0,
            autoSkip: true
          }
        },
        y: {
          border: { dash: [2, 5] },
          beginAtZero: true,
          grace: '15%',
          ticks: {
            precision: 0,
            color: '#667085'
          },
          title: {
            display: true,
            text: 'Atenciones por ticket y resolutor'
          },
          grid: {
            color: '#DCE8E2'
          }
        }
      },
      onClick: (_event, elementos) => {
        const indice = elementos[0]?.index;

        const item = indice === undefined
          ? undefined
          : this.resumenMensual[indice];

        if (item) {
          this.cambiarPeriodo(
            this.periodoSeleccionado === item.periodo
              ? null
              : item.periodo
          );
        }
      }
    };

    this.chart = new Chart<'bar', number[], string>(
      this.resumenCanvas.nativeElement,
      {
        type: 'bar',
        data: {
          labels: [],
          datasets: this.etiquetas.map((label, i) => ({
            label,
            data: [],
            backgroundColor: this.colores[i],
            borderRadius: 8,
            maxBarThickness: 42,
            categoryPercentage: 0.82,
            barPercentage: 0.88,
            borderColor: this.colores[i],
            borderWidth: 0
          }))
        },
        plugins: [auroraSoftChart<'bar'>(),
        ChartDataLabels as unknown as Plugin<'bar'>
        ],
        options: withCanviaChartTheme(this.chartOptionsLight, this.darkMode)
      }
    );

    this.actualizarGrafico();
  }


  private actualizarGrafico(): void {
    if (!this.chart) return;

    const claves = [
      'incidentes_paralelos',
      'requerimientos_paralelos',
      'tareas_paralelas'
    ] as const;

    this.chart.data.labels = this.resumenMensual.map(
      r => this.nombreMes(r.periodo, true)
    );

    this.chart.data.datasets.forEach((d, i) => {

      d.data = this.resumenMensual.map(
        r => r[claves[i]] ?? 0
      );

      d.backgroundColor = this.resumenMensual.map(
        r => !this.periodoSeleccionado ||
          r.periodo === this.periodoSeleccionado
          ? this.colores[i]
          : `${this.colores[i]}45`
      );

      d.borderWidth = this.resumenMensual.map(
        r => this.periodoSeleccionado === r.periodo
          ? 1
          : 0
      );

    });

    this.chart.update();
  }
  async alternarPantallaCompleta(elemento: HTMLElement): Promise<void> {
    this.errorPantallaCompleta = null;
    try {
      if (document.fullscreenElement === elemento) await document.exitFullscreen();
      else await elemento.requestFullscreen();
    } catch { this.errorPantallaCompleta = 'No se pudo activar la pantalla completa.'; this.cdr.markForCheck(); }
  }
  @HostListener('document:fullscreenchange') actualizarPantallaCompleta(): void {
    this.graficoExpandido = !!this.resumenFs && document.fullscreenElement === this.resumenFs.nativeElement;
    this.chart?.resize(); this.cdr.markForCheck();
  }
  // NAVEGACIÓN POR SECCIONES DEL DASHBOARD
  irASeccion(id: string): void {
    const seccion = document.getElementById(id);
    if (!seccion) return;

    seccion.scrollIntoView({
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches
        ? 'auto'
        : 'smooth',
      block: 'start'
    });
  }
}





