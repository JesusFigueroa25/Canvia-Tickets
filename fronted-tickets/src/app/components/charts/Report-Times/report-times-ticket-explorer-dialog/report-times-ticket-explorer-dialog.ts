import {
  ChangeDetectorRef,
  Component,
  ElementRef,
  HostListener,
  Inject,
  OnDestroy,
  OnInit,
  ViewChild
} from '@angular/core';
import { MAT_DIALOG_DATA, MatDialogRef } from '@angular/material/dialog';
import { PageEvent } from '@angular/material/paginator';
import { Subject, takeUntil } from 'rxjs';
import {
  TicketsReportTimesDashboardFilters,
  TicketsReportTimesExploradorAccion,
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

  readonly tamanosPagina = [10, 25, 50, 100];
  readonly columnas = [
    'Ticket ID', 'Tipo', 'Proyecto', 'Resolutor',
    'Inicio', 'Fin', 'Segundos', 'Tiempo', 'Prioridad', 'Estado', 'Detalle'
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

  private readonly destruir$ = new Subject<void>();
  private readonly cancelarCarga$ = new Subject<void>();

  constructor(
    private readonly servicio: TicketsReportTimesService,
    public readonly dialogRef: MatDialogRef<ReportTimesTicketExplorerDialog>,
    @Inject(MAT_DIALOG_DATA)
    public readonly contexto: TicketsReportTimesExploradorDialogData,
    private readonly changeDetector: ChangeDetectorRef,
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
        this.datos = resultado;
        this.periodosDisponibles = resultado.periodos_disponibles;
        this.resolutoresDisponibles = resultado.resolutores_disponibles;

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

  alternarDetalle(accion: TicketsReportTimesExploradorAccion): void {
    this.accionSeleccionada = this.accionSeleccionada?.Report_Time_ID === accion.Report_Time_ID
      ? null : accion;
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

  trackAccion(_indice: number, accion: TicketsReportTimesExploradorAccion): number {
    return accion.Report_Time_ID;
  }
}

