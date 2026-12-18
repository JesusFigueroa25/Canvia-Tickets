import { ThemeService } from '../../../services/theme.service';
import { ChangeDetectorRef, Component, ElementRef, OnDestroy, OnInit, Optional } from '@angular/core';
import { FormControl, FormGroup, Validators } from '@angular/forms';
import { MatDialog, MatDialogRef } from '@angular/material/dialog';
import { N1CedspTicketExplorer, N1CedspExploradorDialogData } from '../../charts/N1CEDSP/n1-cedsp-ticket-explorer/n1-cedsp-ticket-explorer';
import { HttpErrorResponse } from '@angular/common/http';
import { Observable, Subscription, timeout } from 'rxjs';
import { formatearTiempo } from '../../../utils/formatear-tiempo';
import {
  N1_CEDSP_TORRES, N1CedspTorreOperativa, N1CedspDashboardFilters,
  N1CedspFiltersOut, N1CedspKPIOut, N1CedspVolumenItem, N1CedspMatrizOut,
  N1CedspDetalleResolutor,
} from '../../../models/n1-cedsp';
import { N1CedspService } from '../../../services/n1-cedsp.service';

export interface N1CedspEstado<T> {
  datos: T | null;
  cargando: boolean;
  error: string | null;
}
function estado<T>(): N1CedspEstado<T> {
  return { datos: null, cargando: false, error: null };
}
const TODOS = '__N1_CEDSP_TODOS_PROYECTOS__';
const TIMEOUT_MS = 120_000;

/** Fecha civil local; no usar toISOString() para enviar fechas del datepicker. */
export function fechaISO(d: Date | null): string | undefined {
  if (!(d instanceof Date) || !Number.isFinite(d.getTime()) || d.getFullYear() < 1 || d.getFullYear() > 9999) return undefined;
  return `${String(d.getFullYear()).padStart(4, '0')}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
export function fechaLocal(iso: string | null): Date | null {
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return null;
  const [a, m, d] = iso.split('-').map(Number);
  const fecha = new Date(0);
  fecha.setFullYear(a, m - 1, d);
  fecha.setHours(0, 0, 0, 0);
  return fechaISO(fecha) === iso ? fecha : null;
}

@Component({
  selector: 'app-n1-cedsp',
  standalone: false,
  templateUrl: './n1-cedsp.html',
  styleUrl: './n1-cedsp.css',
})
export class N1Cedsp implements OnInit, OnDestroy {
  readonly torreOficial = 'N1 Cross Enterprise Data & SAP Platforms';
  readonly opcionTodosProyectos = TODOS;
  readonly formatearTiempo = formatearTiempo;
  readonly filtrosForm = new FormGroup({
    desde: new FormControl<Date | null>(null, Validators.required),
    hasta: new FormControl<Date | null>(null, Validators.required),
    grupo_resolutor: new FormControl<N1CedspTorreOperativa[]>([...N1_CEDSP_TORRES], { nonNullable: true, validators: Validators.required }),
    proyectos: new FormControl<string[]>([TODOS], { nonNullable: true, validators: Validators.required }),
  });

  opcionesFiltros: N1CedspFiltersOut | null = null;
  filtrosAplicados: N1CedspDashboardFilters | null = null;
  periodoSeleccionado: string | null = null;
  cargandoFiltros = false;
  errorFiltros: string | null = null;
  busquedaProyecto = '';
  private seleccionAnterior = [TODOS];
  private cargaFiltros = new Subscription();
  private cargaDashboard = new Subscription();
  private exploradorRef: MatDialogRef<N1CedspTicketExplorer> | null = null;
  private revisionDashboard = 0;
  private destruido = false;

  kpis = estado<N1CedspKPIOut>();
  volumen = estado<N1CedspVolumenItem[]>();
  matrizResolutores = estado<N1CedspMatrizOut>();
  matrizProyectos = estado<N1CedspMatrizOut>();

  constructor(private readonly servicio: N1CedspService,
              private readonly cdr: ChangeDetectorRef,
              private readonly host: ElementRef<HTMLElement>,
              private readonly dialog: MatDialog,
              @Optional() private readonly themeService?: ThemeService) {}

  get darkMode(): boolean { return this.themeService?.theme() === 'dark'; }

  ngOnInit(): void { this.inicializar(); }
  ngOnDestroy(): void {
    this.destruido = true;
    this.cargaFiltros.unsubscribe();
    this.cargaDashboard.unsubscribe();
    this.cerrarExplorador();
  }

  /** Cargar el catálogo histórico global una vez, sin heredar defaults de otros módulos. */
  inicializar(): void {
    this.cargaFiltros.unsubscribe();
    this.cargaFiltros = new Subscription();
    this.cancelarDashboard();
    this.opcionesFiltros = null;
    this.filtrosAplicados = null;
    this.periodoSeleccionado = null;
    this.errorFiltros = null;
    this.cargandoFiltros = true;
    this.filtrosForm.disable({ emitEvent: false });
    this.cargaFiltros.add(this.servicio.obtenerFiltros().pipe(timeout(TIMEOUT_MS)).subscribe({
      next: opciones => {
        this.opcionesFiltros = opciones;
        this.cargandoFiltros = false;
        this.filtrosForm.enable({ emitEvent: false });
        this.restablecerFormulario();
        // Sin fechas disponibles, el usuario puede elegir un rango y consultar.
        if (this.errorFormulario === null) this.aplicarFiltros();
        this.cdr.markForCheck();
      },
      error: e => {
        this.errorFiltros = this.mensajeError(e);
        this.cargandoFiltros = false;
        this.cdr.markForCheck();
      },
    }));
  }

  private restablecerFormulario(): void {
    const o = this.opcionesFiltros;
    this.seleccionAnterior = [TODOS];
    this.busquedaProyecto = '';
    this.filtrosForm.reset({
      desde: fechaLocal(o?.desde_predeterminado ?? null),
      hasta: fechaLocal(o?.hasta_predeterminado ?? null),
      grupo_resolutor: [...(o?.grupos_predeterminados ?? N1_CEDSP_TORRES)],
      proyectos: [TODOS],
    }, { emitEvent: false });
  }

  get errorFormulario(): string | null {
    const v = this.filtrosForm.getRawValue();
    const desde = fechaISO(v.desde), hasta = fechaISO(v.hasta);
    if (!desde || !hasta) return 'Selecciona fechas válidas para el período.';
    if (desde > hasta) return 'Desde no puede ser posterior a Hasta.';
    const meses = (v.hasta!.getFullYear() - v.desde!.getFullYear()) * 12 + v.hasta!.getMonth() - v.desde!.getMonth() + 1;
    if (meses > 120) return 'El período no puede superar 120 meses.';
    if (hasta === '9999-12-31') return 'La fecha Hasta no permite calcular el día siguiente.';
    if (!v.grupo_resolutor.length) return 'Selecciona al menos una torre operativa.';
    if (!v.proyectos.length) return 'Selecciona al menos un proyecto o Todos los proyectos.';
    if (v.proyectos.includes(TODOS) && v.proyectos.length > 1) return 'No combines Todos con proyectos específicos.';
    if (v.proyectos.length > 200) return 'Puedes seleccionar hasta 200 proyectos.';
    if (this.filtrosForm.invalid) return 'Revisa los filtros seleccionados.';
    return null;
  }

  get todosProyectos(): boolean { return this.filtrosForm.controls.proyectos.value.includes(TODOS); }
  get proyectosDisponibles(): string[] { return this.opcionesFiltros?.proyectos ?? []; }
  cambiarProyectos(valores: string[]): void {
    let seleccion = [...valores];
    if (seleccion.includes(TODOS) && seleccion.length > 1) {
      seleccion = this.seleccionAnterior.includes(TODOS)
        ? seleccion.filter(p => p !== TODOS) : [TODOS];
    }
    this.seleccionAnterior = seleccion;
    this.filtrosForm.controls.proyectos.setValue(seleccion, { emitEvent: false });
  }
  buscarProyecto(evento: Event): void { this.busquedaProyecto = (evento.target as HTMLInputElement).value; }
  limpiarBusquedaProyecto(evento?: Event): void { evento?.stopPropagation(); this.busquedaProyecto = ''; }
  private normalizar(s: string): string { return s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es-PE').trim(); }
  coincideProyecto(p: string): boolean { return this.normalizar(p).includes(this.normalizar(this.busquedaProyecto)); }
  get hayProyectosCoincidentes(): boolean { return this.proyectosDisponibles.some(p => this.coincideProyecto(p)); }

  private leerFiltros(): N1CedspDashboardFilters {
    const v = this.filtrosForm.getRawValue();
    return {
      desde: fechaISO(v.desde), hasta: fechaISO(v.hasta),
      grupo_resolutor: N1_CEDSP_TORRES.filter(t => v.grupo_resolutor.includes(t)),
      proyectos: this.todosProyectos ? [] : [...new Set(v.proyectos)].sort(),
      todos_proyectos: this.todosProyectos,
    };
  }
  get filtrosModificados(): boolean {
    return this.filtrosAplicados !== null && JSON.stringify(this.leerFiltros()) !== JSON.stringify(this.filtrosAplicados);
  }
  aplicarFiltros(): void {
    if (this.destruido || !this.opcionesFiltros || this.cargandoFiltros || this.errorFormulario) return;
    this.periodoSeleccionado = null;
    this.filtrosAplicados = this.leerFiltros();
    this.cargarDashboard(this.filtrosAplicados);
  }
  limpiarFiltros(): void {
    if (!this.opcionesFiltros || this.cargandoFiltros) return;
    this.restablecerFormulario();
    this.aplicarFiltros();
  }

  /** El mes es un filtro global adicional, sin alterar el rango base del formulario. */
  get filtrosEfectivos(): N1CedspDashboardFilters | null {
    const base = this.filtrosAplicados;
    const periodo = this.periodoSeleccionado;
    if (!base || !periodo) return base;
    const inicio = `${periodo}-01`;
    const fecha = fechaLocal(inicio);
    if (!fecha) return base;
    const fin = new Date(fecha.getTime());
    fin.setMonth(fin.getMonth() + 1, 0);
    const ultimo = fechaISO(fin)!;
    return {
      ...base,
      desde: base.desde && base.desde > inicio ? base.desde : inicio,
      hasta: base.hasta && base.hasta < ultimo ? base.hasta : ultimo,
    };
  }

  cambiarPeriodo(periodo: string | null): void {
    if (!this.filtrosAplicados || this.destruido || this.volumen.cargando || this.volumen.error) return;
    const seleccionado = periodo || null;
    if (seleccionado === this.periodoSeleccionado) return;
    if (seleccionado && (!/^\d{4}-(0[1-9]|1[0-2])$/.test(seleccionado) ||
        !this.volumen.datos?.some(item => item.periodo === seleccionado))) return;
    this.periodoSeleccionado = seleccionado;
    this.cargarDashboard(this.filtrosEfectivos!, true);
  }

  private cancelarDashboard(): void {
    this.cargaDashboard.unsubscribe();
    this.cargaDashboard = new Subscription();
    this.revisionDashboard++;
    this.cerrarExplorador();
    this.kpis = estado(); this.volumen = estado();
    this.matrizResolutores = estado(); this.matrizProyectos = estado();
  }
  private cargarDashboard(filtros: N1CedspDashboardFilters, conservarVolumen = false): void {
    const volumenBase = this.volumen;
    this.cancelarDashboard();
    if (conservarVolumen) this.volumen = volumenBase;
    // Cada panel publica su resultado sin esperar a la matriz más lenta.
    this.cargarPanel(this.kpis, this.servicio.obtenerKpis(filtros), this.cargaDashboard);
    if (!conservarVolumen) this.cargarPanel(this.volumen, this.servicio.obtenerVolumenMensual(filtros), this.cargaDashboard);
    this.cargarPanel(this.matrizResolutores, this.servicio.obtenerTiemposResolutoresMatriz(filtros), this.cargaDashboard);
    this.cargarPanel(this.matrizProyectos, this.servicio.obtenerTiemposProyectosMatriz(filtros), this.cargaDashboard);
  }
  private cargarPanel<T>(panel: N1CedspEstado<T>, fuente: Observable<T>, grupo: Subscription): void {
    panel.datos = null; panel.error = null; panel.cargando = true;
    grupo.add(fuente.pipe(timeout(TIMEOUT_MS)).subscribe({
      next: datos => { panel.datos = datos; panel.cargando = false; this.cdr.markForCheck(); },
      error: e => { panel.error = this.mensajeError(e); panel.cargando = false; this.cdr.markForCheck(); },
      complete: () => { panel.cargando = false; this.cdr.markForCheck(); },
    }));
    this.cdr.markForCheck();
  }
  reintentarPanel(panel: 'kpis' | 'volumen' | 'resolutores' | 'proyectos'): void {
    const f = this.filtrosEfectivos;
    if (!f || this.destruido) return;
    switch (panel) {
      case 'kpis': if (!this.kpis.cargando) this.cargarPanel(this.kpis, this.servicio.obtenerKpis(f), this.cargaDashboard); break;
      case 'volumen': if (!this.volumen.cargando) this.cargarPanel(this.volumen, this.servicio.obtenerVolumenMensual(this.filtrosAplicados!), this.cargaDashboard); break;
      case 'resolutores': if (!this.matrizResolutores.cargando) this.cargarPanel(this.matrizResolutores, this.servicio.obtenerTiemposResolutoresMatriz(f), this.cargaDashboard); break;
      case 'proyectos': if (!this.matrizProyectos.cargando) this.cargarPanel(this.matrizProyectos, this.servicio.obtenerTiemposProyectosMatriz(f), this.cargaDashboard); break;
    }
  }

  private cerrarExplorador(): void {
    const ref = this.exploradorRef;
    this.exploradorRef = null;
    ref?.close();
  }

  /** El botón Tickets abre un modal; ninguna consulta del explorador se dispara desde el padre. */
  async abrirDetalleResolutor(evento: N1CedspDetalleResolutor): Promise<void> {
    const filtros = this.filtrosEfectivos;
    if (!filtros || this.destruido || this.exploradorRef) return;
    const revision = this.revisionDashboard;
    const doc = this.host.nativeElement.ownerDocument;
    if (doc?.fullscreenElement) {
      try { await doc.exitFullscreen(); }
      catch { return; } // El overlay no es visible sobre el fullscreen nativo.
    }
    if (this.destruido || revision !== this.revisionDashboard || this.exploradorRef) return;
    const grupos = filtros.grupo_resolutor ?? N1_CEDSP_TORRES;
    const contexto: N1CedspExploradorDialogData = {
      filtros: { ...filtros, grupo_resolutor: [...grupos], proyectos: [...(filtros.proyectos ?? [])] },
      resolutorInicial: evento.resolutor_id,
      periodoInicial: this.periodoSeleccionado ?? evento.periodo,
      resolutores: (this.opcionesFiltros?.resolutores ?? []).filter(r => grupos.includes(r.torre_operativa)),
      periodos: this.periodoSeleccionado ? [this.periodoSeleccionado] : [...(this.matrizResolutores.datos?.periodos ?? this.volumen.datos?.map(m => m.periodo) ?? [])],
    };
    const ref = this.dialog.open(N1CedspTicketExplorer, {
      width: '96vw', maxWidth: '1600px', maxHeight: '96dvh',
      panelClass: 'canvia-material-dark',
      autoFocus: false, restoreFocus: true, ariaLabelledBy: 'n1-explorer-title',
      data: contexto,
    });
    this.exploradorRef = ref;
    ref.afterClosed().subscribe(() => { if (this.exploradorRef === ref) this.exploradorRef = null; });
  }
  async alternarPantalla(elemento: HTMLElement): Promise<void> {
    const doc = elemento.ownerDocument;
    try {
      if (doc.fullscreenElement === elemento) await doc.exitFullscreen();
      else if (elemento.requestFullscreen) await elemento.requestFullscreen();
    } catch { /* El navegador puede denegar pantalla completa; mantener el panel operativo. */ }
  }
  get cargandoDashboard(): boolean { return [this.kpis, this.volumen, this.matrizResolutores, this.matrizProyectos].some(p => p.cargando); }
  get sinDatos(): boolean { return !!this.kpis.datos && this.kpis.datos.total_intervenciones === 0; }
  formatearDecimal(n: number): string { return n.toLocaleString('es-PE', { maximumFractionDigits: 2 }); }
  irASeccion(id: string): void { this.host.nativeElement.querySelector(`#${id}`)?.scrollIntoView({ block: 'start' }); }
  private mensajeError(e: unknown): string {
    if (e instanceof HttpErrorResponse) {
      if (e.status === 0) return 'No se pudo conectar al backend.';
      if (e.status === 401 || e.status === 403) return 'No tienes acceso a esta consulta. Revisa tu sesión.';
      if (e.status === 422 && typeof e.error?.detail === 'string') return e.error.detail;
      return `No se pudo cargar la información (HTTP ${e.status}).`;
    }
    return 'No se pudo completar la consulta. Intenta nuevamente.';
  }
}
