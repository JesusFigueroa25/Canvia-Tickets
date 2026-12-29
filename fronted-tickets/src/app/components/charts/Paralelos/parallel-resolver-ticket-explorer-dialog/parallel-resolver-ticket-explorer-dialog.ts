import { Component, Input, Output, EventEmitter, ElementRef, ViewChild, AfterViewInit, OnDestroy, OnChanges, SimpleChanges } from '@angular/core';
import { TicketsParallelDrilldownOut, TicketsParallelDrilldownQuery, TicketsParallelDrilldownTicket } from '../../../../models/tickets-manual-updates';
import { duracionParalela, fechaParalela, tipoParalelo } from '../parallel-ticket-view.utils';
import { fechaCorta, horasUnicas } from '../parallel-resolver-report/parallel-resolver-report.utils';
import { claveTicket, ColumnaDrilldown, columnasDrilldown, filtrarOrdenarTickets } from './parallel-resolver-ticket-explorer-dialog.utils';
import { TicketsParallelDashboardFilters, TicketsParallelDetailOut, TicketsParallelOriginalAction } from '../../../../models/tickets-manual-updates';
import { TicketsManualUpdatesService } from '../../../../services/tickets-manual-updates.service';
import { Observable, Subscription, from, forkJoin, of, mergeMap, switchMap, map, toArray, expand, EMPTY, reduce } from 'rxjs';
import { ChangeDetectorRef } from '@angular/core';

@Component({
  selector: 'app-parallel-resolver-ticket-explorer-dialog',
  standalone: false,
  templateUrl: './parallel-resolver-ticket-explorer-dialog.html',
  styleUrl: './parallel-resolver-ticket-explorer-dialog.css'
})
export class ParallelResolverTicketExplorerDialog implements AfterViewInit, OnDestroy, OnChanges {
  @Input() datos: TicketsParallelDrilldownOut | null = null;
  @Input() consulta!: TicketsParallelDrilldownQuery;
  @Input() nombreResolutor = '';
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Input() darkMode = false;
  @Output() cerrar = new EventEmitter<void>();
  @Output() reintentar = new EventEmitter<void>();
  @ViewChild('dialogo') dialogo?: ElementRef<HTMLDialogElement>;
  @ViewChild('buscarTicket') buscarTicket?: ElementRef<HTMLInputElement>;
  @ViewChild('dialogoDetalle') dialogoDetalle?: ElementRef<HTMLDialogElement>;
  @Input() filtrosGlobales!: TicketsParallelDashboardFilters;

  readonly fecha = fechaParalela;
  readonly duracion = duracionParalela;
  readonly fechaCorta = fechaCorta;
  readonly horas = horasUnicas;
  readonly tipo = tipoParalelo;
  readonly columnas = columnasDrilldown;
  readonly tamanos = [5, 10, 25, 50, 100];
  ticketSeleccionado: TicketsParallelDrilldownTicket | null = null;
  accionesOriginales: TicketsParallelOriginalAction[] = [];
  accionesEnCoincidencia = new Set<number>();
  segundosTotalTicket: number | null = null;
  segundosAccionesEnCoincidencia: number | null = null;
  cargandoAcciones = false;
  errorAcciones: string | null = null;

  private accionesSub?: Subscription;
  private focoDetalle: HTMLElement | null = null;
  busqueda = '';
  expandido = false;
  columnaOrden: ColumnaDrilldown = 'segundos_coincidencia_total';
  ascendente = false;
  pagina = 1;
  tamano = 25;
  filas: TicketsParallelDrilldownTicket[] = [];
  private filtrados: TicketsParallelDrilldownTicket[] = [];
  private finalizado = false;
  private foco: HTMLElement | null = null;

  mostrarLineaTiempo = false;
  lineaTiempoExpandida = false;
  cargandoLineaTiempo = false;
  errorLineaTiempo: string | null = null;
  datosLineaTiempo: TicketsParallelDetailOut[] | null = null;
  private lineaTiempoSub?: Subscription;

  ngOnChanges(c: SimpleChanges): void {
    if (this.cargando || this.error || !this.datos) {
      this.lineaTiempoExpandida = false;
    }

    if (
      c['consulta'] ||
      c['datos'] ||
      c['filtrosGlobales']
    ) {
      this.limpiarLineaTiempo();
    }

    if (c['consulta']) {
      const anterior = c['consulta'].previousValue as TicketsParallelDrilldownQuery | undefined;
      if (!anterior || anterior.usuario_id !== this.consulta.usuario_id ||
        anterior.periodo_desde !== this.consulta.periodo_desde || anterior.periodo_hasta !== this.consulta.periodo_hasta) {
        this.busqueda = '';
        this.columnaOrden = 'segundos_coincidencia_total';
        this.ascendente = false;
        this.tamano = 25;
        this.pagina = 1;
      }
    }
    if (c['datos'] || c['consulta'] || c['filtrosGlobales']) {
      this.cerrarDetalle();
    }

    if (c['datos'] || c['consulta']) {
      this.actualizarFilas();
    }
  }


  constructor(
    private ticketsService: TicketsManualUpdatesService,
    private cdr: ChangeDetectorRef
  ) { }


  ngAfterViewInit(): void {
    this.foco = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (this.dialogo && !this.dialogo.nativeElement.open) this.dialogo.nativeElement.showModal();
  }

  ngOnDestroy(): void {
    this.finalizado = true;
    this.limpiarLineaTiempo();
    this.cerrarDetalle();
    if (this.dialogo?.nativeElement.open) this.dialogo.nativeElement.close();
    if (this.foco?.isConnected) this.foco.focus({ preventScroll: true });
  }

  cancelarModal(e: Event): void {
    if (this.lineaTiempoExpandida) {
      e.preventDefault();
      this.lineaTiempoExpandida = false;
      return;
    }
    this.cerrarModal(e);
  }

  cerrarModal(e?: Event): void {
    e?.preventDefault();
    if (this.finalizado) return;
    this.finalizado = true;
    this.limpiarLineaTiempo();
    this.cerrarDetalle();
    this.dialogo?.nativeElement.close();
    this.cerrar.emit();
  }

  abrirDetalle(ticket: TicketsParallelDrilldownTicket): void {
    const dialogo = this.dialogoDetalle?.nativeElement;

    if (
      this.finalizado ||
      this.cargando ||
      this.error ||
      !dialogo ||
      dialogo.open ||
      ticket.usuario_id !== this.consulta.usuario_id ||
      !this.datos?.items.includes(ticket)
    ) return;

    this.focoDetalle = document.activeElement instanceof HTMLElement
      ? document.activeElement
      : null;

    this.ticketSeleccionado = ticket;

    dialogo.showModal();

    this.cargarAccionesOriginales();
  }

  cargarAccionesOriginales(): void {
    const ticket = this.ticketSeleccionado;

    if (this.finalizado || !ticket || !this.consulta) return;

    this.limpiarAccionesOriginales();

    if (!this.filtrosGlobales || !this.datos?.desde || !this.datos?.hasta) {
      this.errorAcciones = 'No se dispone de los filtros de la consulta.';
      this.cdr.markForCheck();
      return;
    }

    this.cargandoAcciones = true;

    const filtros: TicketsParallelDashboardFilters = {
      ...this.filtrosGlobales,
      proyectos: this.filtrosGlobales.proyectos
        ? [...this.filtrosGlobales.proyectos]
        : undefined
    };

    const periodo = {
      periodo_desde: this.consulta.periodo_desde,
      periodo_hasta: this.consulta.periodo_hasta
    };

    const usuarioId = this.consulta.usuario_id;
    const periodoGlobal = {
      periodo_desde: this.datos.desde,
      periodo_hasta: this.datos.hasta
    };
    // El detalle con periodo devuelve también las acciones sin coincidencia.
    // Mantener los mismos filtros y la identidad canónica en ambas consultas.
    const recuperar = (ventana: typeof periodo) => this.ticketsService
      .obtenerDetalleTicketParalelo(
        ticket.ticket_id, ticket.ticket_type, ticket.resolutor, filtros, ventana
      ).pipe(map(detalle => {
        if (detalle.ticket.ticket_id !== ticket.ticket_id ||
          detalle.ticket.ticket_type !== ticket.ticket_type ||
          (detalle.ticket.usuario_id != null
            ? detalle.ticket.usuario_id !== usuarioId
            : detalle.ticket.resolutor !== ticket.resolutor) ||
          detalle.periodo_desde !== ventana.periodo_desde ||
          detalle.periodo_hasta !== ventana.periodo_hasta) {
          throw new Error('Respuesta de detalle fuera del contexto solicitado.');
        }
        const acciones = detalle.acciones_originales;
        if (!Array.isArray(acciones) || !acciones.length ||
          acciones.some(a => a.ticket_id !== ticket.ticket_id ||
            a.usuario_id !== usuarioId ||
            !Number.isSafeInteger(a.report_time_id) ||
            !Number.isFinite(a.segundos_originales) || a.segundos_originales <= 0 ||
            !Number.isFinite(a.segundos_en_periodo) || a.segundos_en_periodo <= 0 ||
            a.segundos_en_periodo > a.segundos_originales ||
            !Number.isFinite(a.segundos_coincidencia) || a.segundos_coincidencia < 0 ||
            a.segundos_coincidencia > a.segundos_en_periodo)) {
          throw new Error('Acciones originales incompletas o fuera del contexto.');
        }
        return this.prepararAccionesOriginales(acciones);
      }));
    const mismaVentana = periodo.periodo_desde === periodoGlobal.periodo_desde &&
      periodo.periodo_hasta === periodoGlobal.periodo_hasta;
    // Una sola llamada HTTP cuando la celda ya cubre todo el rango.
    const acciones$ = mismaVentana
      ? recuperar(periodo).pipe(map(acciones => ({ globales: acciones, celda: acciones })))
      : forkJoin({ globales: recuperar(periodoGlobal), celda: recuperar(periodo) });

    this.accionesSub = acciones$.pipe(map(({ globales, celda }) => {
      const porId = new Map(globales.map(a => [a.report_time_id, a]));
      if (celda.some(a => {
        const global = porId.get(a.report_time_id);
        return !global || global.inicio_original !== a.inicio_original ||
          global.fin_original !== a.fin_original ||
          global.segundos_originales !== a.segundos_originales;
      })) {
        throw new Error('Las acciones cambiaron entre la consulta global y la celda.');
      }
      const coincidentes = celda.filter(a => a.segundos_coincidencia > 0);
      if (!coincidentes.length && ticket.segundos_coincidencia_total > 0) {
        throw new Error('No se recuperó la evidencia de las acciones coincidentes.');
      }
      return {
        globales,
        ids: new Set(coincidentes.map(a => a.report_time_id)),
        // Acumulación de acciones, no unión de intervalos de paralelismo.
        total: globales.reduce((n, a) => n + a.segundos_en_periodo, 0),
        tiempoAcciones: coincidentes.reduce((n, a) => n + a.segundos_originales, 0)
      };
    })).subscribe({
      next: resultado => {
        if (this.finalizado || this.ticketSeleccionado !== ticket) return;
        this.accionesOriginales = resultado.globales;
        this.accionesEnCoincidencia = resultado.ids;
        this.segundosTotalTicket = resultado.total;
        this.segundosAccionesEnCoincidencia = resultado.tiempoAcciones;
        this.cargandoAcciones = false;
        this.errorAcciones = null;
        this.cdr.markForCheck();
      },
      error: () => {
        if (
          this.finalizado ||
          this.ticketSeleccionado !== ticket
        ) return;

        this.accionesOriginales = [];
        this.cargandoAcciones = false;

        this.errorAcciones =
          'No fue posible recuperar las acciones originales del ticket.';

        this.cdr.markForCheck();
      }
    });
  }

  private prepararAccionesOriginales(
    acciones: TicketsParallelOriginalAction[]
  ): TicketsParallelOriginalAction[] {
    const registradas = new Map<number, TicketsParallelOriginalAction>();
    const resultado: TicketsParallelOriginalAction[] = [];

    for (const accion of acciones) {
      const id = accion.report_time_id;

      if (!Number.isInteger(id)) {
        resultado.push(accion);
        continue;
      }

      const existente = registradas.get(id);

      if (existente) {
        if (
          existente.inicio_original !== accion.inicio_original ||
          existente.fin_original !== accion.fin_original ||
          existente.segundos_originales !== accion.segundos_originales ||
          existente.segundos_en_periodo !== accion.segundos_en_periodo ||
          existente.segundos_coincidencia !== accion.segundos_coincidencia
        ) {
          throw new Error(
            'Una misma acción contiene intervalos originales inconsistentes.'
          );
        }

        continue;
      }

      registradas.set(id, accion);
      resultado.push(accion);
    }

    return resultado.sort((a, b) => {
      const inicioA = (a.inicio_original ?? '').replace('T', ' ');
      const inicioB = (b.inicio_original ?? '').replace('T', ' ');

      const finA = (a.fin_original ?? '').replace('T', ' ');
      const finB = (b.fin_original ?? '').replace('T', ' ');

      return inicioA.localeCompare(inicioB) ||
        finA.localeCompare(finB) ||
        (a.report_time_id ?? 0) - (b.report_time_id ?? 0);
    });
  }


  private limpiarAccionesOriginales(): void {
    this.accionesSub?.unsubscribe();
    this.accionesSub = undefined;

    this.accionesOriginales = [];
    this.accionesEnCoincidencia = new Set<number>();
    this.segundosTotalTicket = null;
    this.segundosAccionesEnCoincidencia = null;
    this.cargandoAcciones = false;
    this.errorAcciones = null;
  }

  cerrarDetalle(evento?: Event): void {
    evento?.preventDefault();

    this.limpiarAccionesOriginales();

    const dialogo = this.dialogoDetalle?.nativeElement;

    if (dialogo?.open) {
      dialogo.close();
    }

    this.ticketSeleccionado = null;

    const foco = this.focoDetalle;
    this.focoDetalle = null;

    if (!this.finalizado && foco?.isConnected) {
      foco.focus({ preventScroll: true });
    }
  }

  detalleCerrado(): void {
    if (!this.dialogoDetalle?.nativeElement.open) this.cerrarDetalle();
  }

  cambiarBusqueda(valor: string): void {
    this.busqueda = valor;
    this.pagina = 1;
    this.actualizarFilas();
  }

  limpiarBusqueda(): void {
    this.cambiarBusqueda('');
    this.buscarTicket?.nativeElement.focus();
  }

  ordenar(columna: ColumnaDrilldown): void {
    if (this.cargando || this.error || !this.datos) return;
    this.ascendente = this.columnaOrden === columna ? !this.ascendente :
      !this.columnas.find(c => c.clave === columna)?.numerica;
    this.columnaOrden = columna;
    this.pagina = 1;
    this.actualizarFilas();
  }

  estadoOrden(columna: ColumnaDrilldown): 'none' | 'ascending' | 'descending' {
    return this.columnaOrden !== columna ? 'none' : this.ascendente ? 'ascending' : 'descending';
  }

  iconoOrden(columna: ColumnaDrilldown): string {
    return this.columnaOrden !== columna ? '↕' : this.ascendente ? '↑' : '↓';
  }

  get total(): number { return this.filtrados.length; }
  get paginas(): number { return Math.max(1, Math.ceil(this.total / this.tamano)); }
  get inicio(): number { return this.total ? (this.pagina - 1) * this.tamano + 1 : 0; }
  get fin(): number { return Math.min(this.pagina * this.tamano, this.total); }

  cambiarPagina(pagina: number): void {
    if (!Number.isInteger(pagina) || pagina < 1 || pagina > this.paginas) return;
    this.pagina = pagina;
    this.paginar();
  }

  cambiarTamano(valor: string): void {
    const tamano = Number(valor);
    if (!this.tamanos.includes(tamano)) return;
    this.tamano = tamano;
    this.pagina = 1;
    this.paginar();
  }

  identificarTicket(_indice: number, ticket: TicketsParallelDrilldownTicket): string {
    return claveTicket(ticket);
  }

  private actualizarFilas(): void {
    this.filtrados = filtrarOrdenarTickets(this.datos?.items ?? [], this.busqueda, this.columnaOrden, this.ascendente);
    this.pagina = Math.max(1, Math.min(this.pagina, this.paginas));
    this.paginar();
  }

  private paginar(): void {
    const inicio = (this.pagina - 1) * this.tamano;
    this.filas = this.filtrados.slice(inicio, inicio + this.tamano);
  }

  private obtenerTicketsCelda$(
    filtros: TicketsParallelDashboardFilters,
    consulta: TicketsParallelDrilldownQuery
  ): Observable<TicketsParallelDrilldownTicket[]> {

    const opciones: TicketsParallelDrilldownQuery = {
      ...consulta,
      pagina: 1,
      tamano: 100,
      ticket_busqueda: '',
      orden: 'tiempo'
    };

    return this.ticketsService
      .obtenerDrilldownParalelosResolutores(
        filtros,
        opciones
      )
      .pipe(

        expand(respuesta => {

          const recuperados =
            respuesta.pagina * respuesta.tamano;

          if (recuperados >= respuesta.total) {
            return EMPTY;
          }

          if (
            !respuesta.items.length ||
            respuesta.tamano <= 0
          ) {
            throw new Error(
              'La paginación de la celda está incompleta.'
            );
          }

          return this.ticketsService
            .obtenerDrilldownParalelosResolutores(
              filtros,
              {
                ...opciones,
                pagina: respuesta.pagina + 1
              }
            );
        }),

        reduce(
          (acumulados, respuesta) => [
            ...acumulados,
            ...respuesta.items
          ],
          [] as TicketsParallelDrilldownTicket[]
        ),

        map(tickets => {

          const unicos = new Map<
            string,
            TicketsParallelDrilldownTicket
          >();

          for (const ticket of tickets) {
            unicos.set(claveTicket(ticket), ticket);
          }

          return [...unicos.values()];
        })
      );
  }
  alternarLineaTiempo(): void {

    if (this.mostrarLineaTiempo) {
      this.lineaTiempoExpandida = false;
      this.mostrarLineaTiempo = false;
      return;
    }

    if (
      this.finalizado ||
      this.cargando ||
      this.error ||
      !this.datos ||
      !this.filtrosGlobales
    ) return;

    this.mostrarLineaTiempo = true;

    if (this.datosLineaTiempo !== null) return;

    this.cargarLineaTiempo();
  }

  cargarLineaTiempo(): void {

    if (
      this.finalizado ||
      !this.datos ||
      !this.filtrosGlobales
    ) return;

    this.lineaTiempoSub?.unsubscribe();

    this.lineaTiempoExpandida = false;
    this.cargandoLineaTiempo = true;
    this.errorLineaTiempo = null;
    this.datosLineaTiempo = null;

    const consulta = { ...this.consulta };

    const filtros = {
      ...this.filtrosGlobales,
      proyectos: this.filtrosGlobales.proyectos
        ? [...this.filtrosGlobales.proyectos]
        : undefined
    };

    const periodo = {
      periodo_desde: consulta.periodo_desde,
      periodo_hasta: consulta.periodo_hasta
    };

    const totalEsperado = this.datos.total;

    this.lineaTiempoSub = this.obtenerTicketsCelda$(
      filtros,
      consulta
    ).pipe(

      switchMap(tickets => {

        if (
          tickets.length !== totalEsperado ||
          tickets.some(
            t => t.usuario_id !== consulta.usuario_id
          )
        ) {
          throw new Error(
            'Los tickets recuperados no coinciden con la celda.'
          );
        }

        if (!tickets.length) {
          return of([] as TicketsParallelDetailOut[]);
        }

        return from(tickets).pipe(

          mergeMap(
            ticket => this.ticketsService
              .obtenerDetalleTicketParalelo(
                ticket.ticket_id,
                ticket.ticket_type,
                ticket.resolutor,
                filtros,
                periodo
              )
              .pipe(
                map(detalle => {

                  if (
                    detalle.ticket.ticket_id !== ticket.ticket_id ||
                    detalle.ticket.ticket_type !== ticket.ticket_type ||
                    (
                      detalle.ticket.usuario_id != null &&
                      detalle.ticket.usuario_id !== consulta.usuario_id
                    )
                  ) {
                    throw new Error(
                      'El detalle no corresponde al ticket solicitado.'
                    );
                  }

                  return detalle;
                })
              ),

            4
          ),

          toArray()
        );
      })

    ).subscribe({

      next: detalles => {

        if (this.finalizado) return;

        this.datosLineaTiempo = detalles;
        this.cargandoLineaTiempo = false;
        this.errorLineaTiempo = null;

        this.cdr.markForCheck();
      },

      error: () => {

        if (this.finalizado) return;

        this.datosLineaTiempo = null;
        this.cargandoLineaTiempo = false;

        this.errorLineaTiempo =
          'No fue posible recuperar la evidencia completa de la celda.';

        this.cdr.markForCheck();
      }

    });
  }

  private limpiarLineaTiempo(): void {

    this.lineaTiempoSub?.unsubscribe();
    this.lineaTiempoSub = undefined;

    this.lineaTiempoExpandida = false;
    this.mostrarLineaTiempo = false;
    this.cargandoLineaTiempo = false;
    this.errorLineaTiempo = null;
    this.datosLineaTiempo = null;
  }



}

