import {
  ChangeDetectorRef,
  Component,
  ElementRef,
  HostListener,
  Inject,
  OnDestroy,
  OnInit,
  TemplateRef,
  ViewChild
} from '@angular/core';
import { MAT_DIALOG_DATA, MatDialog, MatDialogRef } from '@angular/material/dialog';
import { PageEvent } from '@angular/material/paginator';
import { Subject, takeUntil } from 'rxjs';
import {
  TicketsReportTimesDashboardFilters,
  TicketsReportTimesExploradorAccion,
  TicketsReportTimesExploradorTicket,
  TicketsReportTimesExploradorDialogData,
  TicketsReportTimesExploradorOut,
} from '../../../../models/tickets-report-times';
import { TicketsReportTimesService } from '../../../../services/tickets-report-times.service';
import { formatearTiempo } from '../../../../utils/formatear-tiempo';

@Component({
  selector: 'app-report-times-ticket-explorer-dialog',
  standalone: false,
  templateUrl: './report-times-ticket-explorer-dialog.html',
  styleUrl: './report-times-ticket-explorer-dialog.css',
})
export class ReportTimesTicketExplorerDialog implements OnInit, OnDestroy {
  @ViewChild('visorPantallaCompleta') visor?: ElementRef<HTMLElement>;
  @ViewChild('modalIntervenciones') modalIntervenciones?: TemplateRef<unknown>;

  readonly tamanosPagina = [10, 25, 50, 100];
  readonly columnas = [
    'Ticket ID', 'Tipo', 'Proyecto', 'Resolutor',
    'Primera', 'Última', 'Segundos', 'Tiempo', 'Acciones', 'Prioridad', 'Estado', 'Detalle'
  ];

  readonly filtrosBase: TicketsReportTimesDashboardFilters;
  periodoLocal = '';
  resolutorLocal = '';
  buscarTicket = '';
  busquedaAplicada = '';
  pagina = 1;
  tamano = 25;
  datos: TicketsReportTimesExploradorOut | null = null;
  periodosDisponibles: string[] = [];
  resolutoresDisponibles: string[] = [];
  cargando = false;
  error: string | null = null;
  pantallaCompleta = false;
  accionSeleccionada: TicketsReportTimesExploradorAccion | null = null;
  ticketSeleccionado: TicketsReportTimesExploradorTicket | null = null;
  private dialogoIntervenciones?: MatDialogRef<unknown>;

  /** Datos generales de la intervención más reciente dentro de los filtros activos.
   *  El backend ordena las acciones por Action_Start_Date descendente.
   *  No se consulta de nuevo la API ni se altera la suma de horas del ticket.
   */
  get informacionTicket(): TicketsReportTimesExploradorAccion | null {
    return this.ticketSeleccionado?.intervenciones?.[0] ?? null;
  }

  private readonly destruir$ = new Subject<void>();
  private readonly cancelarCarga$ = new Subject<void>();

  constructor(
    private readonly servicio: TicketsReportTimesService,
    public readonly dialogRef: MatDialogRef<ReportTimesTicketExplorerDialog>,
    @Inject(MAT_DIALOG_DATA)
    public readonly contexto: TicketsReportTimesExploradorDialogData,
    private readonly changeDetector: ChangeDetectorRef,
    private readonly matDialog: MatDialog,
  ) {
    this.filtrosBase = {
      ...contexto.filtros,
      proyectos: [...(contexto.filtros.proyectos ?? [])],
      periodo: undefined,
    };

    this.periodoLocal = contexto.filtros.periodo ?? '';
    this.resolutorLocal = contexto.resolutorInicial;
  }

  ngOnInit(): void { this.cargar(); }

  ngOnDestroy(): void {
    this.dialogoIntervenciones?.close();
    this.cancelarCarga$.next();
    this.cancelarCarga$.complete();
    this.destruir$.next();
    this.destruir$.complete();
  }

  cargar(): void {
    this.cancelarCarga$.next();

    this.cargando = true;
    this.error = null;
    this.accionSeleccionada = null;
    this.dialogoIntervenciones?.close();
    this.ticketSeleccionado = null;
    this.changeDetector.markForCheck();

    const filtros: TicketsReportTimesDashboardFilters = {
      ...this.filtrosBase,
      periodo: this.periodoLocal || undefined,
    };

    this.servicio.obtenerExploradorInformes(
      filtros,
      this.resolutorLocal || null,
      this.pagina,
      this.tamano,
      this.busquedaAplicada
    ).pipe(
      takeUntil(this.cancelarCarga$),
      takeUntil(this.destruir$),
    ).subscribe({
      next: resultado => {
        this.periodosDisponibles = resultado.periodos_disponibles;
        this.resolutoresDisponibles = resultado.resolutores_disponibles;

        // Al cambiar de resolutor, el mes que estaba seleccionado puede no
        // existir para el nuevo especialista. Recuperar sus tickets completos
        // sin mostrar un estado vacío engañoso.
        if (this.periodoLocal && !this.periodosDisponibles.includes(this.periodoLocal)) {
          this.periodoLocal = '';
          this.pagina = 1;
          this.cargar();
          return;
        }

        this.datos = resultado;
        this.cargando = false;
        this.error = null;

        // Notifica a Angular que debe actualizar el modal.
        this.changeDetector.markForCheck();
      },

      error: error => {
        console.error(
          'Error consultando explorador de informes mensuales',
          error
        );

        this.error =
          'No se pudieron consultar las intervenciones. Reintenta la operación.';

        this.cargando = false;

        // Actualizar la vista también cuando ocurre un error.
        this.changeDetector.markForCheck();
      },
    });
  }

  cambiarPeriodo(evento: Event): void {
    this.periodoLocal = (evento.target as HTMLSelectElement).value;
    this.pagina = 1;
    this.cargar();
  }

  cambiarResolutor(evento: Event): void {
    this.resolutorLocal = (evento.target as HTMLSelectElement).value;
    this.pagina = 1;
    this.cargar();
  }

  actualizarBusqueda(evento: Event): void {
    this.buscarTicket = (evento.target as HTMLInputElement).value;
  }

  aplicarBusqueda(): void {
    this.busquedaAplicada = this.buscarTicket.trim();
    this.pagina = 1;
    this.cargar();
  }

  limpiarBusqueda(): void {
    this.buscarTicket = '';
    this.busquedaAplicada = '';
    this.pagina = 1;
    this.cargar();
  }

  cambiarPagina(evento: PageEvent): void {
    this.pagina = evento.pageIndex + 1;
    this.tamano = evento.pageSize;
    this.cargar();
  }

  /** Presentación del paginador: mismos límites y tamaños del mat-paginator anterior. */
  get totalPaginas(): number {
    return Math.ceil((this.datos?.total ?? 0) / this.tamano);
  }

  get primeraFilaVisible(): number {
    return this.datos?.items.length ? (this.pagina - 1) * this.tamano + 1 : 0;
  }

  get ultimaFilaVisible(): number {
    return this.datos?.items.length ? this.primeraFilaVisible + this.datos.items.length - 1 : 0;
  }

  cambiarTamano(evento: Event): void {
    const tamano = Number((evento.target as HTMLSelectElement).value);
    if (this.cargando || !this.datos || tamano === this.tamano || !this.tamanosPagina.includes(tamano)) return;

    // Conservar la primera fila de la página anterior, igual que MatPaginator.
    const pageIndex = Math.floor(((this.pagina - 1) * this.tamano) / tamano);
    this.cambiarPagina({ pageIndex, pageSize: tamano, length: this.datos.total });
  }

  irPagina(pageIndex: number): void {
    if (this.cargando || !this.datos || !Number.isInteger(pageIndex) ||
        pageIndex < 0 || pageIndex >= this.totalPaginas || pageIndex === this.pagina - 1) return;

    this.cambiarPagina({ pageIndex, pageSize: this.tamano, length: this.datos.total });
  }

  /** Solo se omite una columna si todas las acciones tienen el mismo valor no vacío. */
  resolutorComun: string | null = null;
  proyectoComun: string | null = null;

  private valorComun(valores: (string | null | undefined)[]): string | null {
    const primero = valores[0]?.trim();
    return primero && valores.every(valor => valor?.trim() === primero) ? primero : null;
  }

  /** Abre el segundo modal sin crear otro componente Angular. */
  async mostrarIntervenciones(ticket: TicketsReportTimesExploradorTicket): Promise<void> {
    // El overlay de MatDialog se encuentra fuera del elemento en pantalla completa.
    // Salimos primero del fullscreen nativo para asegurar que el modal se vea.
    if (document.fullscreenElement === this.visor?.nativeElement) {
      try {
        await document.exitFullscreen();
      } catch (error) {
        console.error('No se pudo salir de pantalla completa', error);
        return;
      }
    }

    if (!this.modalIntervenciones) return;

    this.dialogoIntervenciones?.close();
    this.ticketSeleccionado = ticket;
    this.accionSeleccionada = null;
    this.resolutorComun = this.valorComun(ticket.intervenciones.map(accion => accion.Nombre_Resolutor));
    this.proyectoComun = this.valorComun(ticket.intervenciones.map(accion => accion.Proyecto));

    const referencia = this.matDialog.open(this.modalIntervenciones, {
        panelClass: 'canvia-material-dark',
      width: '1100px',
      maxWidth: '96vw',
      maxHeight: '90dvh',
      autoFocus: false,
      restoreFocus: true,
      hasBackdrop: true,
      ariaLabel: `Intervenciones del ticket ${ticket.Ticket_ID}`,
    });

    this.dialogoIntervenciones = referencia;
    referencia.afterClosed()
      .pipe(takeUntil(this.destruir$))
      .subscribe(() => {
        if (this.dialogoIntervenciones === referencia) {
          this.dialogoIntervenciones = undefined;
          this.ticketSeleccionado = null;
          this.accionSeleccionada = null;
          this.changeDetector.markForCheck();
        }
      });
  }

  cerrarIntervenciones(): void {
    this.dialogoIntervenciones?.close();
  }

  alternarDetalle(accion: TicketsReportTimesExploradorAccion, evento?: Event): void {
    const mostrar = this.accionSeleccionada?.Report_Time_ID !== accion.Report_Time_ID;
    this.accionSeleccionada = mostrar ? accion : null;

    // Después del render, desplazar únicamente el modal hasta el detalle.
    // No altera la selección, los filtros ni la consulta de intervenciones.
    if (mostrar && evento?.currentTarget instanceof HTMLElement) {
      const modal = evento.currentTarget.closest('.interventions-modal');
      requestAnimationFrame(() => {
        modal?.querySelector<HTMLElement>('.action-detail')?.scrollIntoView({
          behavior: 'smooth',
          block: 'start',
        });
      });
    }
  }

  async alternarPantallaCompleta(): Promise<void> {
    try {
      if (document.fullscreenElement === this.visor?.nativeElement) {
        await document.exitFullscreen();
      } else {
        await this.visor?.nativeElement.requestFullscreen();
      }
    } catch (error) {
      console.error('Error activando pantalla completa del explorador', error);
    }
  }

  @HostListener('document:fullscreenchange')
  sincronizarPantallaCompleta(): void {
    this.pantallaCompleta = document.fullscreenElement === this.visor?.nativeElement;
  }

  async cerrar(): Promise<void> {
    if (document.fullscreenElement === this.visor?.nativeElement) {
      try { await document.exitFullscreen(); }
      catch (error) { console.error('Error saliendo de pantalla completa', error); }
    }
    this.dialogRef.close();
  }

  /** Mismo criterio de visualización de la tabla mensual por resolutor. */
  formatearTiempo(segundos: number, horas: number): string {
    return formatearTiempo(segundos, horas);
  }

  /** Duración absoluta hh:mm:ss a partir de los segundos de la API. No cambia las horas almacenadas. */
  formatearDuracion(segundos: number | null | undefined): string {
    if (segundos == null || !Number.isFinite(segundos) || segundos < 0) return '—';
    const total = Math.round(segundos);
    const horas = Math.floor(total / 3600);
    const minutos = Math.floor((total % 3600) / 60);
    const restantes = total % 60;
    return `${String(horas).padStart(2, '0')}:${String(minutos).padStart(2, '0')}:${String(restantes).padStart(2, '0')}`;
  }

  formatearFecha(valor: string | null | undefined): string {
    if (!valor) return 'No disponible';
    const fecha = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})/.exec(valor);
    if (!fecha) return valor;
    return `${fecha[3]}/${fecha[2]}/${fecha[1]} ${fecha[4]}:${fecha[5]}:${fecha[6]}`;
  }

  etiquetaPeriodo(periodo: string): string {
    const [anio, mes] = periodo.split('-').map(Number);
    if (!anio || !mes || mes < 1 || mes > 12) return periodo;
    return new Intl.DateTimeFormat('es-PE', { month: 'long', year: 'numeric' })
      .format(new Date(anio, mes - 1, 1));
  }

  trackTicket(_indice: number, ticket: TicketsReportTimesExploradorTicket): string {
    return ticket.Ticket_ID;
  }

  trackAccion(_indice: number, accion: TicketsReportTimesExploradorAccion): number {
    return accion.Report_Time_ID;
  }
}


