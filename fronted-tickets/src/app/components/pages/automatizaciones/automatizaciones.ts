import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { EMPTY, Subject, catchError, exhaustMap, finalize, merge, timer, timeout } from 'rxjs';
import { RemoteBrowserService } from '../../../services/remote-browser.service';
import type { EstadoNavegador } from '../../../models/remote-browser';
import { puedeAbrirVisor, visorOcupado } from './remote-browser.utils';
import { AutomatizacionesService } from '../../../services/automatizaciones.service';
import type { AccionSesion, EstadoWorker, CoherenciaCache, ConfiguracionAutomatizacion, EjecucionAutomatizacion, GuardarConfiguracion } from '../../../models/automatizaciones';
import { comandoActivo, estadoConexion, estadoSql, diasRango, esActivo, etiquetaEstado, fechaApi, fechaCalendario, isoCalendario, fechaHoraLima, leerResultado, rangoInicial, requiereAtencion } from './automatizaciones.utils';

type EstadoWorkerActual = EstadoWorker & { arranque_disponible?: boolean };

type Pestana = 'automatizaciones' | 'historial' | 'configuracion';
type Filtro = 'todos' | 'activos' | 'completados' | 'atencion';

@Component({
  selector: 'app-automatizaciones',
  standalone: false,
  templateUrl: './automatizaciones.html',
  styleUrl: './automatizaciones.css',
})
export class Automatizaciones implements OnInit {
  private readonly service = inject(AutomatizacionesService);
  private readonly remoteService = inject(RemoteBrowserService);
  private readonly refrescarRemote = new Subject<void>();
  readonly remoto = signal<EstadoNavegador | null>(null);
  readonly errorRemoto = signal('');
  readonly visor = signal<'login' | 'recuperar' | null>(null);
  private autoVisorHasta = 0;
  readonly puedeVerNavegador = computed(() => puedeAbrirVisor(this.remoto()) && !this.visor());
  readonly visorBloquea = computed(() => this.visor() !== null || visorOcupado(this.remoto()));
  private readonly destroyRef = inject(DestroyRef);
  private readonly refrescar = new Subject<void>();
  private readonly refrescarEstado = new Subject<void>();
  private readonly inicial = rangoInicial();
  readonly pestana = signal<Pestana>('automatizaciones');
  readonly filtro = signal<Filtro>('todos');
  readonly config = signal<ConfiguracionAutomatizacion | null>(null);
  readonly borrador = signal<GuardarConfiguracion | null>(null);
  readonly historial = signal<EjecucionAutomatizacion[]>([]);
  readonly configCargando = signal(false);
  readonly configError = signal('');
  readonly historialCargando = signal(false);
  readonly historialError = signal('');
  readonly ultimaConsulta = signal<string | null>(null);
  readonly guardando = signal(false);
  readonly enviando = signal(false);
  readonly confirmarImportacion = signal(false);
  readonly confirmarProgramacion = signal(false);
  readonly mensajeEjecucion = signal('');
  readonly errorEjecucion = signal('');
  readonly mensajeConfig = signal('');
  readonly desde = signal(this.inicial.desde);
  readonly hasta = signal(this.inicial.hasta);
  readonly fechaDesde = computed(() => fechaCalendario(this.desde()));
  readonly fechaHasta = computed(() => fechaCalendario(this.hasta()));
  readonly pendienteConfirmacion = signal<number | null>(null);
  readonly seleccion = signal<number | null>(null);
  readonly diagnostico = signal<CoherenciaCache | null>(null);
  readonly diagnosticoCargando = signal(false);
  readonly diagnosticoError = signal('');
  readonly fechaDiagnostico = signal<string | null>(null);
  readonly estadoWorker = signal<EstadoWorkerActual | null>(null);
  readonly estadoError = signal('');
  readonly estadoCargando = signal(false);
  readonly enviandoSesion = signal(false);
  readonly pendienteSesion = signal<string | null>(null);
  private pendienteSesionDesde = 0;
  readonly confirmarCierre = signal(false);
  readonly errorSesion = signal('');
  readonly conexion = computed(() => estadoConexion(this.estadoWorker()));
  readonly sesionOcupada = computed(() => Boolean(this.estadoWorker()?.actividad) || comandoActivo(this.estadoWorker()) || this.enviandoSesion() || this.pendienteSesion() !== null || this.visorBloquea());
  readonly accesoDisponible = computed(() => this.estadoWorker()?.worker === 'ACTIVO' && ['ACCESO_VERIFICADO','VERIFICACION_VENCIDA'].includes(this.estadoWorker()?.sesion ?? ''));
  readonly sqlEstados = computed(() => new Map(this.historial().map(r => [r.id, estadoSql(r)])));
  readonly sqlEstado = (run: EjecucionAutomatizacion): string => this.sqlEstados().get(run.id) ?? estadoSql(run);
  readonly formatoEstado = etiquetaEstado;
  readonly formatoFecha = fechaHoraLima;
  readonly estadoActivo = esActivo;
  readonly necesitaAtencion = requiereAtencion;

  readonly dias = computed(() => diasRango(this.desde(), this.hasta()));
  readonly activa = computed(() => this.historial().find(r => esActivo(r.state)) ?? null);
  readonly ultima = computed(() => this.historial()[0] ?? null);
  readonly confirmadas = computed(() => Array.from(this.sqlEstados().values()).filter(estado => estado === 'Confirmado en SQL').length);
  readonly completadas = computed(() => this.historial().filter(r => r.state === 'COMPLETADO').length);
  readonly requiereRevision = (r: EjecucionAutomatizacion): boolean => requiereAtencion(r.state) || ['Revisar auditoría','Auditoría no verificada'].includes(this.sqlEstado(r));
  readonly atencion = computed(() => this.historial().filter(r => this.requiereRevision(r)).length);
  readonly seleccionada = computed(() => this.historial().find(r => r.id === this.seleccion()) ?? this.activa() ?? this.ultima());
  readonly resultado = computed(() => leerResultado(this.seleccionada()?.result ?? null));
  readonly filtradas = computed(() => {
    const f = this.filtro();
    return this.historial().filter(r => f === 'todos' || (f === 'activos' && esActivo(r.state)) || (f === 'completados' && r.state === 'COMPLETADO') || (f === 'atencion' && this.requiereRevision(r)));
  });
  readonly puedeEjecutar = computed(() => this.ultimaConsulta() !== null && !this.historialError() && !this.activa() && this.pendienteConfirmacion() === null && !this.enviando() && this.dias() !== null && this.accesoDisponible() && !this.sesionOcupada() && (!!this.estadoWorker()?.importacion_habilitada && this.confirmarImportacion()));
  readonly puedeGuardar = computed(() => {
    const cfg = this.config(), draft = this.borrador();
    return !!cfg && !!draft && !this.guardando() && !this.configCargando() && /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(draft.hour) && (Boolean(cfg.enabled) !== draft.enabled || cfg.hour !== draft.hour || cfg.mode !== draft.mode) && (!draft.enabled || draft.mode !== 'importar' || this.confirmarProgramacion());
  });

  ngOnInit(): void {
    this.cargarConfig();
    merge(timer(0, 3000), this.refrescarRemote).pipe(
      exhaustMap(() => this.remoteService.estado().pipe(
        timeout(8000),
        catchError(e => {
          // No alterar el flujo local si aún no se ha desplegado el endpoint.
          if (this.remoto()?.habilitado || e?.status !== 404) this.errorRemoto.set(this.mensajeError(e));
          if (this.remoto()?.habilitado) this.remoto.update(v => v ? { ...v, puede_abrir: false } : v);
          return EMPTY;
        }),
      )),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe(value => {
      this.remoto.set(value);
      this.errorRemoto.set('');
      if (!value.habilitado) {
        this.autoVisorHasta = 0;
        this.visor.set(null);
      } else if (this.autoVisorHasta) {
        if (Date.now() > this.autoVisorHasta || this.estadoWorker()?.sesion === 'ACCESO_VERIFICADO') {
          this.autoVisorHasta = 0;
        } else if (!this.visor()) {
          this.autoVisorHasta = 0;
          this.visor.set('login');
        }
      }
    });
    merge(timer(0, 5000), this.refrescarEstado).pipe(
      exhaustMap(() => {
        this.estadoCargando.set(true);
        return this.service.estadoWorker().pipe(
          timeout(12000),
          catchError(e => {
            this.estadoWorker.set(null);
            this.estadoError.set(this.mensajeError(e));
            return EMPTY;
          }),
          finalize(() => this.estadoCargando.set(false)),
        );
      }), takeUntilDestroyed(this.destroyRef),
    ).subscribe(value => {
      this.estadoWorker.set(value);
      this.estadoError.set('');
      if (this.visor() === 'login' && value.sesion === 'ACCESO_VERIFICADO') {
        this.cerrarVisor();
      }
      const pendiente = this.pendienteSesion();
      if (pendiente !== null) {
        if (value.comando?.id === pendiente || value.worker !== 'ACTIVO') this.pendienteSesion.set(null);
        else if (Date.now() - this.pendienteSesionDesde > 20000) {
          this.pendienteSesion.set(null);
          this.errorSesion.set('No se pudo confirmar la solicitud en el estado del worker. Comprueba el estado antes de repetirla.');
        }
      }
    });
    // Una sola lectura de historial en vuelo; sin reintentos de operaciones de escritura.
    merge(timer(0, 5000), this.refrescar).pipe(
      exhaustMap(() => {
        this.historialCargando.set(true);
        return this.service.historial().pipe(
          timeout(20000),
          catchError(e => { this.historialError.set(this.mensajeError(e)); return EMPTY; }),
          finalize(() => this.historialCargando.set(false)),
        );
      }), takeUntilDestroyed(this.destroyRef),
    ).subscribe(rows => {
      this.historial.set(rows);
      this.historialError.set('');
      this.ultimaConsulta.set(new Date().toISOString());
      const id = this.pendienteConfirmacion();
      if (id !== null && rows.some(r => r.id === id)) this.pendienteConfirmacion.set(null);
    });
  }

  actualizarHistorial(): void { this.refrescar.next(); this.refrescarEstado.next(); }

  verNavegador(): void {
    if (!this.puedeVerNavegador()) return;
    this.autoVisorHasta = 0;
    const sesion = this.estadoWorker()?.sesion;
    this.visor.set(sesion === 'AUTENTICANDO' || sesion === 'AUTENTICACION_REQUERIDA' ? 'login' : 'recuperar');
  }

  cerrarVisor(): void {
    this.autoVisorHasta = 0;
    this.visor.set(null);
    this.refrescarRemote.next();
    this.refrescarEstado.next();
  }

  puedeAccionSesion(accion: AccionSesion): boolean {
    const s = this.estadoWorker();
    if (!s || this.sesionOcupada() || this.historialError() || !this.ultimaConsulta()) return false;
    if (!s.acciones_habilitadas && !(accion === 'login' && s.arranque_disponible)) return false;
    const activa = this.activa();
    if (activa && (accion === 'logout' || !['PENDIENTE','AUTENTICACION_REQUERIDA'].includes(activa.state))) return false;
    if (accion === 'login') return !['ACCESO_VERIFICADO','ACCESO_OBSERVADO','VERIFICACION_VENCIDA','CONFLICTO_LICENCIA'].includes(s.sesion);
    if (accion === 'logout') return !['SESION_CERRADA','AUTENTICACION_REQUERIDA','CONFLICTO_LICENCIA'].includes(s.sesion);
    return true;
  }
  solicitarSesion(accion: AccionSesion): void {
    if (!this.puedeAccionSesion(accion)) return;
    if (accion === 'logout' && !this.confirmarCierre()) {
      this.confirmarCierre.set(true);
      return;
    }
    this.confirmarCierre.set(false);
    this.enviandoSesion.set(true);
    this.errorSesion.set('');
    this.service.accionSesion(accion).pipe(
      timeout(30000), takeUntilDestroyed(this.destroyRef),
      finalize(() => this.enviandoSesion.set(false)),
    ).subscribe({
      next: response => {
        this.pendienteSesionDesde = Date.now();
        this.pendienteSesion.set(response.id);
        if (accion === 'login') {
          if (this.remoto()?.habilitado) {
            this.visor.set('login');
          } else if (this.remoto() === null) {
            this.autoVisorHasta = Date.now() + 90000;
          }
          this.refrescarRemote.next();
        }
        this.refrescarEstado.next();
      },
      error: e => { this.errorSesion.set(this.mensajeError(e)); this.refrescarEstado.next(); },
    });
  }
  verEjecucion(id: number): void { this.seleccion.set(id); this.pestana.set('historial'); }
  cambiarFecha(campo: 'desde' | 'hasta', value: Date | null): void { this[campo].set(isoCalendario(value)); this.confirmarImportacion.set(false); }
  restaurarRango(): void { const r = rangoInicial(); this.desde.set(r.desde); this.hasta.set(r.hasta); this.confirmarImportacion.set(false); }

  ejecutar(): void {
    if (!this.puedeEjecutar()) return;
    this.errorEjecucion.set(''); this.mensajeEjecucion.set(''); this.enviando.set(true);
    const body = { desde: fechaApi(this.desde()), hasta: fechaApi(this.hasta()), mode: 'importar' as const };
    this.service.ejecutar(body).pipe(takeUntilDestroyed(this.destroyRef), finalize(() => this.enviando.set(false))).subscribe({
      next: response => {
        this.pendienteConfirmacion.set(response.id);
        this.seleccion.set(response.id);
        this.mensajeEjecucion.set(`Ejecución #${response.id} registrada. El worker procesará la solicitud.`);
        this.confirmarImportacion.set(false);
        this.refrescar.next();
      },
      error: e => { this.errorEjecucion.set(this.mensajeError(e) + ' Consulta el historial antes de volver a solicitarla.'); this.confirmarImportacion.set(false); this.refrescar.next(); },
    });
  }

  cargarConfig(): void {
    if (this.configCargando() || this.guardando()) return;
    this.configCargando.set(true); this.configError.set(''); this.mensajeConfig.set('');
    this.service.obtenerConfig().pipe(timeout(20000), takeUntilDestroyed(this.destroyRef), finalize(() => this.configCargando.set(false))).subscribe({
      next: cfg => this.aplicarConfig(cfg),
      error: e => { this.configError.set(this.mensajeError(e)); },
    });
  }
  editarConfig(cambio: Partial<GuardarConfiguracion>): void {
    this.borrador.update(c => c ? { ...c, ...cambio } : null);
    this.confirmarProgramacion.set(false); this.mensajeConfig.set('');
  }
  guardarConfig(): void {
    const body = this.borrador();
    if (!body || !this.puedeGuardar()) return;
    this.guardando.set(true); this.configError.set(''); this.mensajeConfig.set('');
    this.service.guardarConfig(body).pipe(takeUntilDestroyed(this.destroyRef), finalize(() => this.guardando.set(false))).subscribe({
      next: cfg => { this.aplicarConfig(cfg); this.mensajeConfig.set('Configuración guardada.'); this.refrescar.next(); },
      error: e => { this.configError.set(this.mensajeError(e)); },
    });
  }
  private aplicarConfig(cfg: ConfiguracionAutomatizacion): void {
    this.config.set(cfg); this.borrador.set({ enabled: Boolean(cfg.enabled), hour: cfg.hour, mode: cfg.mode }); this.confirmarProgramacion.set(false);
  }
  consultarCache(): void {
    if (this.diagnosticoCargando()) return;
    this.diagnosticoCargando.set(true); this.diagnosticoError.set('');
    this.service.coherenciaCache().pipe(timeout(20000), takeUntilDestroyed(this.destroyRef), finalize(() => this.diagnosticoCargando.set(false))).subscribe({
      next: value => { this.diagnostico.set(value); this.fechaDiagnostico.set(new Date().toISOString()); },
      error: e => { this.diagnostico.set(null); this.diagnosticoError.set(this.mensajeError(e)); },
    });
  }
  private mensajeError(error: unknown): string {
    if (error instanceof HttpErrorResponse) {
      const detail = error.error?.detail;
      if (error.status === 0) return 'No se pudo comunicar con el backend. Comprueba la conexión.';
      if (error.status === 409) return typeof detail === 'string' ? detail : 'Ya existe una operación activa.';
      if (error.status === 422) return typeof detail === 'string' ? detail : 'Revisa los datos ingresados.';
      if (error.status === 401 || error.status === 403) return 'Acceso no autorizado.';
      if (error.status === 503) return 'Servicio no disponible temporalmente.';
      return `No se pudo completar la solicitud (HTTP ${error.status}).`;
    }
    return 'No se pudo completar la solicitud.';
  }
}

