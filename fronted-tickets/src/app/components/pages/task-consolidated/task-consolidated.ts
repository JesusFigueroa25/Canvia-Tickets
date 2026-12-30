import type { ResolutorIdentidadHora, ResolutorMetrica } from '../../../models/resolutor-dashboard';
import { identidadDesdeHoras, nombreAsignado, filtrosMetrica, seleccionVisible, opcionesMetrica, avisoIdentidad } from '../../../utils/resolutor-metrica';
import { ThemeService } from '../../../services/theme.service';
import { filtroGruposResolutores, normalizarGruposResolutores, etiquetaGruposResolutores } from '../../../utils/grupos-resolutores';
import { ChangeDetectorRef, Component, HostListener, OnDestroy, OnInit, Optional } from '@angular/core';
import { ResolutorRendimientoOut, ResolutorTicketsPorResolutorOut } from '../../../models/resolutor-dashboard';
import { AbstractControl, FormBuilder, FormGroup, ValidationErrors, ValidatorFn, Validators } from '@angular/forms';
import { Observable, Subject, takeUntil } from 'rxjs';
import { TaskConsolidatedDashboardFilters, TaskConsolidatedFilters, TaskConsolidatedKPI, TaskConsolidatedPrioridadItem, TaskConsolidatedPrioridadMensualItem, TaskConsolidatedProyectoItem, TaskConsolidatedTicketsOut, TaskConsolidatedTipoItem, TaskConsolidatedTopProyectos, TaskConsolidatedVolumenItem } from '../../../models/task-consolidated';
import { TaskConsolidatedService } from '../../../services/task-consolidated.service';

type RecursoDashboard =
  | 'kpis'
  | 'proyectos'
  | 'volumen'
  | 'tipos'
  | 'prioridades'
  | 'topProyectos'
  | 'prioridadMensual';

@Component({
  selector: 'app-task-consolidated',
  standalone: false,
  templateUrl: './task-consolidated.html',
  styleUrl: './task-consolidated.css'
})
export class TaskConsolidated implements OnInit, OnDestroy {

  //feat/mejoras-analisis-incidentes-gpt
  private readonly grupoResolutorPorDefecto = 'BASE DE DATOS Y EBS';

  get gruposResolutoresSeleccionados(): string[] {
    return normalizarGruposResolutores(this.filtrosForm?.get('grupo_resolutor')?.value);
  }

  get resumenGruposResolutores(): string {
    return etiquetaGruposResolutores(this.gruposResolutoresSeleccionados);
  }

  limpiarSeleccionGruposResolutores(event: MouseEvent): void {
    event.stopPropagation();
    const control = this.filtrosForm.get('grupo_resolutor');
    control?.setValue([]);
    control?.markAsDirty();
    control?.markAsTouched();
  }


  // PRD 06: rendimiento y tickets mensuales por resolutor.
  rendimientoResolutores: ResolutorRendimientoOut | null = null;
  ticketsPorResolutor: ResolutorTicketsPorResolutorOut | null = null;
  cargandoRendimientoResolutores = false;
  cargandoTicketsPorResolutor = false;
  errorRendimientoResolutores: string | null = null;
  errorTicketsPorResolutor: string | null = null;
  paginaResolutores = 1;
  tamanoResolutores = 5;
  limiteTicketsPorResolutor = 5;
  resolutorSeleccionado: string | null = null;
  metricaResolutores: ResolutorMetrica = 'tickets';
  // Metadato de la única selección global, no un segundo filtro independiente.
  private identidadResolutorHoras: ResolutorIdentidadHora | null = null;

  get resolutorVisible(): string | null {
    return seleccionVisible(this.metricaResolutores, this.resolutorSeleccionado,
      this.identidadResolutorHoras, this.rendimientoResolutores);
  }

  get opcionesResolutoresMetrica(): string[] {
    return opcionesMetrica(this.metricaResolutores, this.opcionesFiltros.nombres_resolutores,
      this.rendimientoResolutores, this.resolutorVisible);
  }

  get avisoResolutorIdentidad(): string {
    return avisoIdentidad(this.identidadResolutorHoras,
      this.metricaResolutores === 'horas' ? this.rendimientoResolutores : null);
  }

  cambiarMetricaResolutores(metrica: ResolutorMetrica): void {
    if (!['tickets', 'horas'].includes(metrica) || metrica === this.metricaResolutores) return;
    this.metricaResolutores = metrica;
    this.paginaResolutores = 1;
    // No relanzar otros indicadores ni mostrar los datos de la métrica anterior.
    this.rendimientoResolutores = null;
    this.ticketsPorResolutor = null;
    this.cargarRendimientoResolutores();
    this.cargarTicketsPorResolutor();
    this.changeDetector.markForCheck();
  }
  private readonly cancelarRendimientoResolutores$ = new Subject<void>();
  private readonly cancelarTicketsPorResolutor$ = new Subject<void>();

  filtrosForm!: FormGroup;
  filtrosActuales: TaskConsolidatedDashboardFilters = {};

  opcionesFiltros: TaskConsolidatedFilters = {
    fecha_min: null,
    fecha_max: null,
    prioridades: [],
    motivos_estado: [],
    grupos_resolutores: [],
    proyectos: [],
    tipos_tarea: [],
    nombres_resolutores: [],
  };

  fechaMinima: Date | null = null;
  fechaMaxima: Date | null = null;
  filtrosListos = false;
  cargandoFiltros = false;
  errorFiltros: string | null = null;

  busquedaProyecto = '';
  proyectoSeleccionado: string | null = null;
  proyectosExcluidos: string[] = [];
  periodoSeleccionado: string | null = null;
  tiposTareaSeleccionados: string[] = [];
  ticketIdSeleccionado: string | null = null;

  kpis: TaskConsolidatedKPI | null = null;
  volumenMensual: TaskConsolidatedVolumenItem[] = [];
  proyectos: TaskConsolidatedProyectoItem[] = [];
  opcionesProyectos: string[] = [];
  tipos: TaskConsolidatedTipoItem[] = [];
  tiposGrafico: { categoria: string; cantidad: number }[] = [];
  prioridades: TaskConsolidatedPrioridadItem[] = [];
  prioridadesGrafico: { categoria: string; cantidad: number }[] = [];
  topProyectos: TaskConsolidatedTopProyectos = { periodos: [], proyectos: [] };
  prioridadMensual: TaskConsolidatedPrioridadMensualItem[] = [];

  ticketsDetalle: TaskConsolidatedTicketsOut | null = null;
  cargandoTickets = false;
  errorTickets: string | null = null;
  paginaTickets = 1;
  tamanoTickets = 10;

  graficoExpandido: string | null = null;

  readonly cargas: Record<RecursoDashboard, boolean> = {
    kpis: false,
    proyectos: false,
    volumen: false,
    tipos: false,
    prioridades: false,
    topProyectos: false,
    prioridadMensual: false
  };

  readonly errores: Record<RecursoDashboard, string | null> = {
    kpis: null,
    proyectos: null,
    volumen: null,
    tipos: null,
    prioridades: null,
    topProyectos: null,
    prioridadMensual: null
  };

  private solicitudDashboard = 0;
  private solicitudTickets = 0;
  private readonly cancelarDashboard$ = new Subject<void>();
  private readonly cancelarTickets$ = new Subject<void>();
  private readonly destruir$ = new Subject<void>();

  private readonly validarRangoFechas: ValidatorFn = (
    control: AbstractControl
  ): ValidationErrors | null => {
    const desde = control.get('desde')?.value;
    const hasta = control.get('hasta')?.value;

    if (!(desde instanceof Date) || !(hasta instanceof Date)) {
      return null;
    }

    if (Number.isNaN(desde.getTime()) || Number.isNaN(hasta.getTime())) {
      return null;
    }

    return desde.getTime() <= hasta.getTime()
      ? null
      : { rangoFechasInvalido: true };
  };

  constructor(
    private readonly formBuilder: FormBuilder,
    private readonly taskConsolidatedService: TaskConsolidatedService,
    private readonly changeDetector: ChangeDetectorRef,
    @Optional() private readonly themeService?: ThemeService
  ) { }

  get darkMode(): boolean { return this.themeService?.theme() === 'dark'; }

  get proyectosFiltrados(): string[] {
    const busqueda = this.busquedaProyecto.trim().toLocaleLowerCase();
    return busqueda
      ? this.opcionesFiltros.proyectos.filter(
        proyecto => proyecto.toLocaleLowerCase().includes(busqueda)
      )
      : this.opcionesFiltros.proyectos;
  }

  get cargandoKpis(): boolean { return this.cargas.kpis; }
  get cargandoProyectos(): boolean { return this.cargas.proyectos; }
  get cargandoVolumenMensual(): boolean { return this.cargas.volumen; }
  get cargandoTipos(): boolean { return this.cargas.tipos; }
  get cargandoPrioridades(): boolean { return this.cargas.prioridades; }
  get cargandoTopProyectos(): boolean { return this.cargas.topProyectos; }
  get cargandoPrioridadMensual(): boolean { return this.cargas.prioridadMensual; }

  get cargandoDashboard(): boolean {
    return Object.values(this.cargas).some(Boolean) || this.cargandoTickets
      || this.cargandoRendimientoResolutores || this.cargandoTicketsPorResolutor;
  }

  get mensajesErrores(): string[] {
    return [
      ...Object.values(this.errores).filter((error): error is string => !!error),
      ...(this.errorTickets ? [this.errorTickets] : [])
    ];
  }

  ngOnInit(): void {

    this.filtrosForm = this.formBuilder.group(
      {
        desde: [null, Validators.required],
        hasta: [null, Validators.required],
        prioridad: [null],
        motivo_estado: [null],
        // feat/mejoras-analisis-incidentes-gpt
        grupo_resolutor: this.formBuilder.control([this.grupoResolutorPorDefecto], Validators.maxLength(200)),
        proyecto: [null]
      },
      { validators: this.validarRangoFechas }
    );

    this.cargarOpcionesFiltros();

  }

  ngOnDestroy(): void {
    this.cancelarDashboard$.next();
    this.cancelarDashboard$.complete();
    this.cancelarTickets$.next();
    this.cancelarTickets$.complete();
    this.destruir$.next();
    this.destruir$.complete();

    this.cancelarRendimientoResolutores$.next();
    this.cancelarRendimientoResolutores$.complete();
    this.cancelarTicketsPorResolutor$.next();
    this.cancelarTicketsPorResolutor$.complete();
  }

  cargarOpcionesFiltros(): void {
    this.cargandoFiltros = true;
    this.filtrosListos = false;
    this.errorFiltros = null;

    this.taskConsolidatedService.obtenerFiltros()
      .pipe(takeUntil(this.destruir$))
      .subscribe({
        next: opciones => {
          this.opcionesFiltros = opciones;
          this.fechaMinima = this.convertirFecha(opciones.fecha_min);
          this.fechaMaxima = this.convertirFecha(opciones.fecha_max);
          this.cargandoFiltros = false;
          this.filtrosListos = !!this.fechaMinima && !!this.fechaMaxima;
          this.restablecerFormulario();

          if (this.filtrosListos) {
            this.aplicarFiltros();
          } else {
            this.kpis = {
              total_tickets: 0,
              total_proyectos: 0,
              alta_criticidad: 0,
              porcentaje_alta_criticidad: 0
            };
          }

          this.changeDetector.markForCheck();
        },
        error: error => {
          console.error('Error al obtener filtros de Tareas:', error);
          this.cargandoFiltros = false;
          this.errorFiltros = 'No se pudieron cargar los filtros de Tareas Consolidadas.';
          this.changeDetector.markForCheck();
        }
      });
  }

  aplicarFiltros(): void {
    if (!this.filtrosListos || this.cargandoFiltros || this.filtrosForm.invalid) {
      this.filtrosForm.markAllAsTouched();
      this.changeDetector.markForCheck();
      return;
    }

    const valores = this.filtrosForm.getRawValue();
    const proyecto = (valores.proyecto as string | null)?.trim() || null;
    this.proyectoSeleccionado = proyecto;
    this.periodoSeleccionado = null;
    this.tiposTareaSeleccionados = [];
    this.ticketIdSeleccionado = null;

    this.proyectosExcluidos = this.proyectosExcluidos.filter(
      nombre => nombre.toLocaleLowerCase() !== proyecto?.toLocaleLowerCase()
    );

    this.filtrosActuales = {
      desde: this.formatearFecha(valores.desde),
      hasta: this.formatearFecha(valores.hasta),
      prioridad: valores.prioridad || undefined,
      motivo_estado: valores.motivo_estado || undefined,
      grupo_resolutor: filtroGruposResolutores(valores.grupo_resolutor),
      proyecto: proyecto ?? undefined,
      proyectos_excluidos: this.proyectosExcluidos.length
        ? [...this.proyectosExcluidos]
        : undefined
    };

    this.identidadResolutorHoras = null;
    this.resolutorSeleccionado = null;
    this.cargarDashboard();
  }

  limpiarFiltros(): void {
    if (this.cargandoFiltros) {
      return;
    }

    this.proyectosExcluidos = [];
    this.proyectoSeleccionado = null;
    this.periodoSeleccionado = null;
    this.tiposTareaSeleccionados = [];
    this.ticketIdSeleccionado = null;
    this.busquedaProyecto = '';
    this.restablecerFormulario();

    if (this.filtrosListos) {
      this.identidadResolutorHoras = null;
      this.resolutorSeleccionado = null;
    this.aplicarFiltros();
    }
  }

  private restablecerFormulario(): void {

    this.filtrosForm.reset(
      {
        desde: this.fechaMinima,
        hasta: this.fechaMaxima,
        prioridad: null,
        motivo_estado: null,

        // feat/mejoras-analisis-incidentes-gpt
        grupo_resolutor: [this.grupoResolutorPorDefecto],

        proyecto: null
      },
      { emitEvent: false }
    );

    this.filtrosForm.markAsPristine();
    this.filtrosForm.markAsUntouched();

    this.filtrosForm.updateValueAndValidity({
      emitEvent: false
    });

    this.busquedaProyecto = '';

  }

  cargarDashboard(): void {
    this.cancelarDashboard$.next();
    const solicitud = ++this.solicitudDashboard;
    this.paginaTickets = 1;
    this.paginaResolutores = 1;
    this.cargarKpis(solicitud);
    this.cargarProyectos(solicitud);
    this.cargarVolumenMensual(solicitud);
    this.cargarTipos(solicitud);
    this.cargarPrioridades(solicitud);
    this.cargarTopProyectos(solicitud);
    this.cargarPrioridadMensual(solicitud);
    this.cargarTickets(solicitud);
    this.cargarRendimientoResolutores();
    this.cargarTicketsPorResolutor();
    this.changeDetector.markForCheck();
  }

  private consultar<T>(
    recurso: RecursoDashboard,
    solicitud: number,
    peticion: Observable<T>,
    recibir: (datos: T) => void,
    mensajeError: string
  ): void {
    this.cargas[recurso] = true;
    this.errores[recurso] = null;

    peticion.pipe(
      takeUntil(this.cancelarDashboard$),
      takeUntil(this.destruir$)
    ).subscribe({
      next: datos => {
        if (solicitud !== this.solicitudDashboard) {
          return;
        }
        recibir(datos);
        this.cargas[recurso] = false;
        this.changeDetector.markForCheck();
      },
      error: error => {
        if (solicitud !== this.solicitudDashboard) {
          return;
        }
        console.error(mensajeError, error);
        this.errores[recurso] = mensajeError;
        this.cargas[recurso] = false;
        this.changeDetector.markForCheck();
      }
    });
  }

  cargarKpis(solicitud: number = this.solicitudDashboard): void {
    this.consultar(
      'kpis',
      solicitud,
      this.taskConsolidatedService.obtenerKpis({ ...this.filtrosActuales }),
      datos => { this.kpis = datos; },
      'No se pudieron actualizar los indicadores de Tareas.'
    );
  }

  cargarProyectos(solicitud: number = this.solicitudDashboard): void {
    const filtrosBase: TaskConsolidatedDashboardFilters = {
      ...this.filtrosActuales,
      proyecto: undefined,
      ticket_id: undefined
    };

    this.consultar(
      'proyectos',
      solicitud,
      this.taskConsolidatedService.obtenerProyectos(filtrosBase),
      datos => {
        this.proyectos = datos;
        this.opcionesProyectos = datos.map(item => item.proyecto);
      },
      'No se pudo actualizar el Explorador de Proyectos de Tareas.'
    );
  }

  cargarVolumenMensual(solicitud: number = this.solicitudDashboard): void {
    const filtrosBase: TaskConsolidatedDashboardFilters = {
      ...this.filtrosActuales,
      periodo: undefined
    };

    this.consultar(
      'volumen',
      solicitud,
      this.taskConsolidatedService.obtenerVolumenMensual(filtrosBase),
      datos => { this.volumenMensual = datos; },
      'No se pudo actualizar el volumen mensual de Tareas.'
    );
  }

  cargarTipos(solicitud: number = this.solicitudDashboard): void {
    const filtrosBase: TaskConsolidatedDashboardFilters = {
      ...this.filtrosActuales,
      tipo_tarea: undefined
    };

    this.consultar(
      'tipos',
      solicitud,
      this.taskConsolidatedService.obtenerTipos(filtrosBase),
      datos => {
        this.tipos = datos;
        this.tiposGrafico = datos.map(item => ({
          categoria: item.tipo_tarea,
          cantidad: item.cantidad
        }));
      },
      'No se pudo actualizar la distribución por tipo de tarea.'
    );
  }

  cargarPrioridades(solicitud: number = this.solicitudDashboard): void {
    this.consultar(
      'prioridades',
      solicitud,
      this.taskConsolidatedService.obtenerPrioridades({ ...this.filtrosActuales }),
      datos => {
        this.prioridades = datos;
        this.prioridadesGrafico = datos.map(item => ({
          categoria: item.prioridad,
          cantidad: item.cantidad
        }));
      },
      'No se pudo actualizar la distribución por prioridad de Tareas.'
    );
  }

  cargarTopProyectos(solicitud: number = this.solicitudDashboard): void {
    this.consultar(
      'topProyectos',
      solicitud,
      this.taskConsolidatedService.obtenerTopProyectos({ ...this.filtrosActuales }),
      datos => { this.topProyectos = datos; },
      'No se pudo actualizar el Top 10 de proyectos de Tareas.'
    );
  }

  cargarPrioridadMensual(solicitud: number = this.solicitudDashboard): void {
    this.consultar(
      'prioridadMensual',
      solicitud,
      this.taskConsolidatedService.obtenerPrioridadMensual({ ...this.filtrosActuales }),
      datos => { this.prioridadMensual = datos; },
      'No se pudo actualizar el gráfico mensual por prioridad de Tareas.'
    );
  }

  cargarTickets(solicitud: number = this.solicitudDashboard): void {
    this.cancelarTickets$.next();
    const solicitudTickets = ++this.solicitudTickets;
    this.cargandoTickets = true;
    this.errorTickets = null;

    this.taskConsolidatedService.obtenerTickets(
      { ...this.filtrosActuales },
      this.paginaTickets,
      this.tamanoTickets
    ).pipe(
      takeUntil(this.cancelarDashboard$),
      takeUntil(this.cancelarTickets$),
      takeUntil(this.destruir$)
    ).subscribe({
      next: datos => {
        if (
          solicitud !== this.solicitudDashboard ||
          solicitudTickets !== this.solicitudTickets
        ) {
          return;
        }
        this.ticketsDetalle = datos;
        this.cargandoTickets = false;
        this.changeDetector.markForCheck();
      },
      error: error => {
        if (
          solicitud !== this.solicitudDashboard ||
          solicitudTickets !== this.solicitudTickets
        ) {
          return;
        }
        console.error('Error al consultar tickets de Tareas:', error);
        this.errorTickets = 'No se pudo actualizar la tabla de tickets de Tareas.';
        this.cargandoTickets = false;
        this.changeDetector.markForCheck();
      }
    });
  }

  cambiarProyecto(proyecto: string | null): void {
    const seleccion = proyecto?.trim() || null;
    if (this.proyectoSeleccionado === seleccion) {
      return;
    }

    this.proyectoSeleccionado = seleccion;
    this.proyectosExcluidos = this.proyectosExcluidos.filter(
      excluido => excluido.toLocaleLowerCase() !== seleccion?.toLocaleLowerCase()
    );
    this.filtrosForm.patchValue({ proyecto: seleccion }, { emitEvent: false });
    this.filtrosActuales = {
      ...this.filtrosActuales,
      proyecto: seleccion ?? undefined,
      proyectos_excluidos: this.proyectosExcluidos.length
        ? [...this.proyectosExcluidos]
        : undefined
    };
    this.cargarDashboard();
  }

  cambiarProyectosExcluidos(proyectos: string[]): void {
    const vistos = new Set<string>();
    const seleccion: string[] = [];

    for (const proyecto of proyectos) {
      const nombre = proyecto.trim();
      const clave = nombre.toLocaleLowerCase();
      if (nombre && !vistos.has(clave)) {
        vistos.add(clave);
        seleccion.push(nombre);
      }
    }

    const anterior = this.proyectosExcluidos.map(item => item.toLocaleLowerCase()).sort();
    const siguiente = seleccion.map(item => item.toLocaleLowerCase()).sort();
    if (anterior.join('\u0000') === siguiente.join('\u0000')) {
      return;
    }

    this.proyectosExcluidos = seleccion;
    if (
      this.proyectoSeleccionado &&
      vistos.has(this.proyectoSeleccionado.toLocaleLowerCase())
    ) {
      this.proyectoSeleccionado = null;
      this.filtrosForm.patchValue({ proyecto: null }, { emitEvent: false });
    }

    this.filtrosActuales = {
      ...this.filtrosActuales,
      proyecto: this.proyectoSeleccionado ?? undefined,
      proyectos_excluidos: seleccion.length ? [...seleccion] : undefined
    };
    this.cargarDashboard();
  }

  cambiarPeriodo(periodo: string | null): void {
    if (
      periodo !== null &&
      !/^(19|20)\d{2}-(0[1-9]|1[0-2])$/.test(periodo)
    ) {
      return;
    }
    if (this.periodoSeleccionado === periodo) {
      return;
    }

    this.periodoSeleccionado = periodo;
    this.filtrosActuales = {
      ...this.filtrosActuales,
      periodo: periodo ?? undefined
    };
    this.cargarDashboard();
  }

  cambiarTiposTarea(tipos: string[]): void {
    const vistos = new Set<string>();
    const seleccion = tipos.map(tipo => tipo.trim()).filter(tipo => {
      const clave = tipo.toLocaleLowerCase();
      if (!tipo || vistos.has(clave)) {
        return false;
      }
      vistos.add(clave);
      return true;
    });

    const anterior = [...this.tiposTareaSeleccionados].sort();
    const siguiente = [...seleccion].sort();
    if (anterior.join('\u0000') === siguiente.join('\u0000')) {
      return;
    }

    this.tiposTareaSeleccionados = seleccion;
    this.filtrosActuales = {
      ...this.filtrosActuales,
      tipo_tarea: seleccion.length ? [...seleccion] : undefined
    };
    this.cargarDashboard();
  }

  cambiarTicketId(ticketId: string | null): void {
    const seleccion = ticketId?.trim() || null;
    if (this.ticketIdSeleccionado === seleccion) {
      return;
    }

    this.ticketIdSeleccionado = seleccion;
    this.filtrosActuales = {
      ...this.filtrosActuales,
      ticket_id: seleccion ?? undefined
    };
    this.cargarDashboard();
  }

  cambiarPaginaTickets(evento: { pagina: number; tamano: number }): void {
    if (
      this.paginaTickets === evento.pagina &&
      this.tamanoTickets === evento.tamano
    ) {
      return;
    }
    if (
      !Number.isInteger(evento.pagina) || evento.pagina < 1 ||
      !Number.isInteger(evento.tamano) || evento.tamano < 1 || evento.tamano > 100
    ) {
      return;
    }

    this.paginaTickets = evento.pagina;
    this.tamanoTickets = evento.tamano;
    this.cargarTickets();
  }

  buscarProyecto(evento: Event): void {
    this.busquedaProyecto = (evento.target as HTMLInputElement).value;
  }

  limpiarBusquedaProyecto(evento: MouseEvent): void {
    evento.stopPropagation();
    this.busquedaProyecto = '';
  }

  alAbrirComboProyecto(abierto: boolean): void {
    if (abierto) {
      this.busquedaProyecto = '';
    }
  }

  detenerTeclasBusqueda(evento: KeyboardEvent): void {
    if (evento.key !== 'Escape') {
      evento.stopPropagation();
    }
  }

  async alternarPantallaCompleta(elemento: HTMLElement): Promise<void> {
    try {
      if (document.fullscreenElement === elemento) {
        await document.exitFullscreen();
      } else {
        await elemento.requestFullscreen();
      }
    } catch (error) {
      console.error('Error al cambiar pantalla completa de Tareas:', error);
    }
  }

  @HostListener('document:fullscreenchange')
  actualizarPantallaCompleta(): void {
    this.graficoExpandido =
      (document.fullscreenElement as HTMLElement | null)?.id ?? null;
    this.changeDetector.markForCheck();
  }

  private convertirFecha(valor: string | null): Date | null {
    if (!valor || !/^\d{4}-\d{2}-\d{2}$/.test(valor)) {
      return null;
    }
    const [anio, mes, dia] = valor.split('-').map(Number);
    const fecha = new Date(anio, mes - 1, dia);
    return fecha.getFullYear() === anio &&
      fecha.getMonth() === mes - 1 &&
      fecha.getDate() === dia
      ? fecha
      : null;
  }

  private formatearFecha(valor: Date | null): string | undefined {
    if (!(valor instanceof Date) || Number.isNaN(valor.getTime())) {
      return undefined;
    }
    const anio = valor.getFullYear();
    const mes = String(valor.getMonth() + 1).padStart(2, '0');
    const dia = String(valor.getDate()).padStart(2, '0');
    return `${anio}-${mes}-${dia}`;
  }

  // PRD 06: tabla paginada. La cancelación es independiente del gráfico.
  cargarRendimientoResolutores(): void {
    this.cancelarRendimientoResolutores$.next();
    this.cargandoRendimientoResolutores = true;
    this.errorRendimientoResolutores = null;

    this.taskConsolidatedService.obtenerRendimientoResolutores(
      filtrosMetrica(this.filtrosActuales, this.metricaResolutores, this.identidadResolutorHoras),
      this.paginaResolutores,
      this.tamanoResolutores, this.metricaResolutores
    ).pipe(takeUntil(this.cancelarRendimientoResolutores$))
      .subscribe({
        next: datos => {
          this.rendimientoResolutores = datos;
          this.cargandoRendimientoResolutores = false;
          this.changeDetector.markForCheck();
        },
        error: error => {
          console.error('Error cargando rendimiento por resolutor:', error);
          this.rendimientoResolutores = null;
          this.cargandoRendimientoResolutores = false;
          this.errorRendimientoResolutores =
            'No se pudo cargar el rendimiento por resolutor.';
          this.changeDetector.markForCheck();
        }
      });
  }

  // PRD 06: gráfico Top independiente de la paginación de la tabla.
  cargarTicketsPorResolutor(): void {
    this.cancelarTicketsPorResolutor$.next();
    this.cargandoTicketsPorResolutor = true;
    this.errorTicketsPorResolutor = null;

    this.taskConsolidatedService.obtenerTicketsPorResolutor(
      filtrosMetrica(this.filtrosActuales, this.metricaResolutores, this.identidadResolutorHoras),
      this.limiteTicketsPorResolutor, this.metricaResolutores
    ).pipe(takeUntil(this.cancelarTicketsPorResolutor$))
      .subscribe({
        next: datos => {
          this.ticketsPorResolutor = datos;
          this.cargandoTicketsPorResolutor = false;
          this.changeDetector.markForCheck();
        },
        error: error => {
          console.error('Error cargando tickets por resolutor:', error);
          this.ticketsPorResolutor = null;
          this.cargandoTicketsPorResolutor = false;
          this.errorTicketsPorResolutor =
            'No se pudo cargar el gráfico por resolutor.';
          this.changeDetector.markForCheck();
        }
      });
  }

  cambiarPaginaResolutores(evento: { pagina: number; tamano: number }): void {
    if (!Number.isInteger(evento.pagina) || evento.pagina < 1 ||
        ![5, 10, 20, 50, 100].includes(evento.tamano) ||
        (this.paginaResolutores === evento.pagina && this.tamanoResolutores === evento.tamano)) {
      return;
    }
    this.paginaResolutores = evento.pagina;
    this.tamanoResolutores = evento.tamano;
    this.cargarRendimientoResolutores();
  }

  cambiarLimiteTicketsPorResolutor(limite: number): void {
    if (![5, 10, 15, 20].includes(limite) ||
        this.limiteTicketsPorResolutor === limite) {
      return;
    }
    this.limiteTicketsPorResolutor = limite;
    this.cargarTicketsPorResolutor();
  }

  cambiarResolutor(resolutor: string | null): void {
    const identidad = this.metricaResolutores === 'horas' && resolutor
      ? identidadDesdeHoras(resolutor, this.rendimientoResolutores) : null;
    const seleccion = identidad ? nombreAsignado(identidad) : resolutor?.trim() || null;
    if (this.resolutorSeleccionado === seleccion &&
      (this.metricaResolutores === 'tickets' ||
        this.identidadResolutorHoras?.nombre_resolutor === identidad?.nombre_resolutor)) return;
    this.identidadResolutorHoras = identidad;
    this.resolutorSeleccionado = seleccion;

    this.filtrosActuales = {
      ...this.filtrosActuales,
      nombre_resolutor: seleccion ?? undefined
    };
    this.cargarDashboard();
  }

  get mostrarMesesEnEjeXResolutores(): boolean {
    const f = this.filtrosActuales;
    const fechasPersonalizadas =
      (!!f.desde && f.desde !== this.opcionesFiltros.fecha_min) ||
      (!!f.hasta && f.hasta !== this.opcionesFiltros.fecha_max);
    return Boolean(
      fechasPersonalizadas ||
      f.grupo_resolutor ||
      f.prioridad ||
      f.proyecto ||
      f.periodo ||
      f.proyectos_excluidos?.length ||
      f.ticket_id ||
      f.nombre_resolutor ||
      f.motivo_estado ||
      f.tipo_tarea?.length
    );
  }


}

