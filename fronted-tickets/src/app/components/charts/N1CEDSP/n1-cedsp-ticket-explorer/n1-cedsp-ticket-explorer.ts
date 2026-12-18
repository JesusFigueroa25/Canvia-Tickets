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
import { Subject, takeUntil, timeout } from 'rxjs';
import {
  N1CedspDashboardFilters,
  N1CedspIntervencion,
  N1CedspEspecialista,
  N1CedspExploradorAgrupadoOut,
  N1CedspTicketAgrupado,
  N1CedspDetalleTicketOut,
} from '../../../../models/n1-cedsp';
import { N1CedspService } from '../../../../services/n1-cedsp.service';
import { formatearTiempo } from '../../../../utils/formatear-tiempo';

/** Contexto inmutable del dashboard al abrir el diálogo. */
export interface N1CedspExploradorDialogData {
  filtros: N1CedspDashboardFilters;
  resolutorInicial: number;
  periodoInicial?: string;
  resolutores: N1CedspEspecialista[];
  periodos: string[];
}

@Component({
  selector: 'app-n1-cedsp-ticket-explorer',
  standalone: false,
  templateUrl: './n1-cedsp-ticket-explorer.html',
  styleUrl: './n1-cedsp-ticket-explorer.css',
})
export class N1CedspTicketExplorer implements OnInit, OnDestroy {
  @ViewChild('visorPantallaCompleta') visor?: ElementRef<HTMLElement>;
  @ViewChild('detalleIntervencionesTemplate', { static: true }) detalleTemplate!: TemplateRef<unknown>;

  readonly tamanosPagina = [10, 25, 50, 100];
  readonly columnas = [
    'Ticket ID', 'Tipo', 'Proyecto', 'Resolutor',
    'Primer inicio', 'Último fin', 'Intervenciones', 'Segundos', 'Tiempo', 'Prioridad', 'Estado', 'Detalle'
  ];

  readonly filtrosBase: N1CedspDashboardFilters;
  periodoLocal = '';
  resolutorLocal = '';
  tipoTicketLocal = '';
  tiposTicketDisponibles: string[] = [];
  buscarTicket = '';
  busquedaAplicada = '';
  pagina = 1;
  tamano = 25;
  datos: N1CedspExploradorAgrupadoOut | null = null;
  periodosDisponibles: string[] = [];
  resolutoresDisponibles: N1CedspEspecialista[] = [];
  cargando = false;
  error: string | null = null;
  pantallaCompleta = false;
  accionSeleccionada: N1CedspIntervencion | null = null;
  ticketSeleccionado: N1CedspTicketAgrupado | null = null;
  detalleDatos: N1CedspDetalleTicketOut | null = null;
  detalleCargando = false;
  detalleError: string | null = null;
  detallePagina = 1;
  detalleTamano = 25;
  private detalleRef: MatDialogRef<unknown> | null = null;
  private abriendoDetalle = false;
  private destruido = false;
  private revision = 0;
  private readonly cancelarDetalle$ = new Subject<void>();

  private readonly destruir$ = new Subject<void>();
  private readonly cancelarCarga$ = new Subject<void>();

  constructor(
    private readonly servicio: N1CedspService,
    public readonly dialogRef: MatDialogRef<N1CedspTicketExplorer>,
    @Inject(MAT_DIALOG_DATA)
    public readonly contexto: N1CedspExploradorDialogData,
    private readonly changeDetector: ChangeDetectorRef,
    private readonly dialog: MatDialog,
  ) {
    this.filtrosBase = {
      ...contexto.filtros,
      proyectos: [...(contexto.filtros.proyectos ?? [])],
      grupo_resolutor: contexto.filtros.grupo_resolutor ? [...contexto.filtros.grupo_resolutor] : undefined,
    };

    this.periodoLocal = contexto.periodoInicial ?? '';
    this.resolutorLocal = String(contexto.resolutorInicial);
    this.resolutoresDisponibles = [...contexto.resolutores];
    // Los meses del padre son el calendario general, no la actividad del resolutor.
    // Esperar el catálogo de actividad devuelto por el explorador.
  }

  ngOnInit(): void { this.cargar(); }

  ngOnDestroy(): void {
    this.destruido = true;
    this.cerrarDetalle();
    this.cancelarDetalle$.complete();
    if (this.visor?.nativeElement && document.fullscreenElement === this.visor.nativeElement) {
      void document.exitFullscreen().catch(() => { });
    }
    this.cancelarCarga$.next();
    this.cancelarCarga$.complete();
    this.destruir$.next();
    this.destruir$.complete();
  }

  cargar(): void {
    this.revision++;
    this.cerrarDetalle();
    this.cancelarCarga$.next();

    this.datos = null;
    this.cargando = true;
    this.error = null;
    this.accionSeleccionada = null;
    this.changeDetector.markForCheck();

    this.servicio.obtenerExploradorAgrupado(this.filtrosBase, {
      resolutor_id: this.resolutorLocal ? Number(this.resolutorLocal) : undefined,
      periodo: this.periodoLocal || undefined,
      buscar_ticket: this.busquedaAplicada,
      ...(this.tipoTicketLocal ? { tipo_ticket: this.tipoTicketLocal } : {}),
      pagina: this.pagina,
      tamano: this.tamano,
    }).pipe(
      timeout(120_000),
      takeUntil(this.cancelarCarga$),
      takeUntil(this.destruir$),
    ).subscribe({
      next: resultado => {
        // El catálogo de meses refleja la actividad del resolutor y los filtros globales,
        // independientemente del mes, tipo y búsqueda local aplicados.
        this.periodosDisponibles = [...resultado.periodos_disponibles];
        // Conservar el catálogo de resolutores del padre para permitir cambiar de especialista.
        if (!this.resolutoresDisponibles.length) this.resolutoresDisponibles = resultado.resolutores_disponibles;

        if (this.periodoLocal && !this.periodosDisponibles.includes(this.periodoLocal)) {
          // El mes anterior no tiene actividad para el nuevo resolutor.
          // Reconsultar sin mes local, sin publicar resultados del filtro anterior.
          this.periodoLocal = '';
          this.pagina = 1;
          this.cargar();
          return;
        }

        this.datos = resultado;
        this.tiposTicketDisponibles = resultado.tipos_ticket_disponibles ?? [];

        this.cargando = false;
        this.error = null;

        // Notifica a Angular que debe actualizar el modal.
        this.changeDetector.markForCheck();
      },

      error: error => {
        console.error(
          'Error consultando explorador N1 CEDSP',
          error
        );

        this.error =
          'No se pudieron consultar los tickets. Reintenta la operación.';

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
    this.periodosDisponibles = [];
    this.pagina = 1;
    this.cargar();
  }

  cambiarTipoTicket(evento: Event): void {
    this.tipoTicketLocal = (evento.target as HTMLSelectElement).value;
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

  async abrirDetalle(ticket: N1CedspTicketAgrupado): Promise<void> {
    if (this.destruido || this.detalleRef || this.abriendoDetalle) return;
    this.abriendoDetalle = true;
    const revision = this.revision;
    try {
      // El overlay de Material queda fuera del elemento fullscreen nativo.
      if (document.fullscreenElement) await document.exitFullscreen();
      if (this.destruido || revision !== this.revision) return;
      this.ticketSeleccionado = ticket;
      this.detallePagina = 1;
      this.detalleTamano = 25;
      this.detalleDatos = null;
      this.detalleError = null;
      const ref = this.dialog.open(this.detalleTemplate, {
        panelClass: 'canvia-material-dark',
        width: '94vw', maxWidth: '1400px', maxHeight: '90dvh',
        autoFocus: 'dialog', restoreFocus: true,
        ariaLabelledBy: 'n1-ticket-detail-title',
      });
      this.detalleRef = ref;
      ref.afterClosed().pipe(takeUntil(this.destruir$)).subscribe(() => {
        if (this.detalleRef === ref) {
          this.detalleRef = null;
          this.limpiarDetalle();
        }
      });
      this.cargarDetalle();
    } catch (error) {
      this.limpiarDetalle();
      console.error('No se pudo abrir el detalle N1 CEDSP', error);
    } finally {
      this.abriendoDetalle = false;
      this.changeDetector.markForCheck();
    }
  }

  cargarDetalle(): void {
    if (!this.ticketSeleccionado || !this.detalleRef || this.destruido) return;
    this.cancelarDetalle$.next();
    this.detalleDatos = null;
    this.accionSeleccionada = null;
    this.detalleCargando = true;
    this.detalleError = null;
    this.servicio.obtenerDetalleTicket(this.filtrosBase, {
      ticket_id: this.ticketSeleccionado.Ticket_ID,
      ...(this.tipoTicketLocal ? { tipo_ticket: this.tipoTicketLocal } : {}),
      resolutor_id: this.resolutorLocal ? Number(this.resolutorLocal) : undefined,
      periodo: this.periodoLocal || undefined,
      pagina: this.detallePagina,
      tamano: this.detalleTamano,
    }).pipe(timeout(120_000), takeUntil(this.cancelarDetalle$), takeUntil(this.destruir$)).subscribe({
      next: datos => {
        this.detalleDatos = datos;
        this.detalleCargando = false;
        this.changeDetector.markForCheck();
      },
      error: error => {
        console.error('Error consultando detalle N1 CEDSP', error);
        this.detalleError = 'No se pudieron consultar las intervenciones. Reintenta la operación.';
        this.detalleCargando = false;
        this.changeDetector.markForCheck();
      },
    });
    this.changeDetector.markForCheck();
  }

  cambiarPaginaDetalle(evento: PageEvent): void {
    this.detallePagina = evento.pageIndex + 1;
    this.detalleTamano = evento.pageSize;
    this.cargarDetalle();
  }

  private limpiarDetalle(): void {
    this.cancelarDetalle$.next();
    this.ticketSeleccionado = null;
    this.detalleDatos = null;
    this.accionSeleccionada = null;
    this.detalleCargando = false;
    this.detalleError = null;
    this.changeDetector.markForCheck();
  }

  cerrarDetalle(): void {
    const ref = this.detalleRef;
    this.detalleRef = null;
    ref?.close();
    this.limpiarDetalle();
  }

  trackTicket(_indice: number, ticket: N1CedspTicketAgrupado): string {
    return ticket.Ticket_ID;
  }

  alternarDetalle(accion: N1CedspIntervencion): void {
    this.accionSeleccionada = this.accionSeleccionada?.Report_Time_ID === accion.Report_Time_ID
      ? null : accion;
  }

  async alternarPantallaCompleta(): Promise<void> {
    try {
      if (this.visor && document.fullscreenElement === this.visor.nativeElement) {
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
    this.pantallaCompleta = !!this.visor && document.fullscreenElement === this.visor.nativeElement;
    this.changeDetector.markForCheck();
  }

  async cerrar(): Promise<void> {
    this.revision++;
    this.cerrarDetalle();
    if (this.visor && document.fullscreenElement === this.visor.nativeElement) {
      try { await document.exitFullscreen(); }
      catch (error) { console.error('Error saliendo de pantalla completa', error); }
    }
    this.dialogRef.close();
  }

  /** Mismo criterio de visualización de la tabla mensual por resolutor. */
  formatearTiempo(segundos: number, horas: number): string {
    return formatearTiempo(segundos, horas);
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

  trackAccion(_indice: number, accion: N1CedspIntervencion): number {
    return accion.Report_Time_ID;
  }
}
