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
import { Subject, takeUntil, timeout } from 'rxjs';
import {
  N1CedspDashboardFilters,
  N1CedspIntervencion,
  N1CedspEspecialista,
  N1CedspExploradorOut,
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

  readonly tamanosPagina = [10, 25, 50, 100];
  readonly columnas = [
    'Ticket ID', 'Tipo', 'Proyecto', 'Resolutor',
    'Inicio', 'Fin', 'Segundos', 'Tiempo', 'Prioridad', 'Estado', 'Detalle'
  ];

  readonly filtrosBase: N1CedspDashboardFilters;
  periodoLocal = '';
  resolutorLocal = '';
  buscarTicket = '';
  busquedaAplicada = '';
  pagina = 1;
  tamano = 25;
  datos: N1CedspExploradorOut | null = null;
  periodosDisponibles: string[] = [];
  resolutoresDisponibles: N1CedspEspecialista[] = [];
  cargando = false;
  error: string | null = null;
  pantallaCompleta = false;
  accionSeleccionada: N1CedspIntervencion | null = null;

  private readonly destruir$ = new Subject<void>();
  private readonly cancelarCarga$ = new Subject<void>();

  constructor(
    private readonly servicio: N1CedspService,
    public readonly dialogRef: MatDialogRef<N1CedspTicketExplorer>,
    @Inject(MAT_DIALOG_DATA)
    public readonly contexto: N1CedspExploradorDialogData,
    private readonly changeDetector: ChangeDetectorRef,
  ) {
    this.filtrosBase = {
      ...contexto.filtros,
      proyectos: [...(contexto.filtros.proyectos ?? [])],
      grupo_resolutor: contexto.filtros.grupo_resolutor ? [...contexto.filtros.grupo_resolutor] : undefined,
    };

    this.periodoLocal = contexto.periodoInicial ?? '';
    this.resolutorLocal = String(contexto.resolutorInicial);
    this.resolutoresDisponibles = [...contexto.resolutores];
    this.periodosDisponibles = [...contexto.periodos];
  }

  ngOnInit(): void { this.cargar(); }

  ngOnDestroy(): void {
    if (this.visor?.nativeElement && document.fullscreenElement === this.visor.nativeElement) {
      void document.exitFullscreen().catch(() => {});
    }
    this.cancelarCarga$.next();
    this.cancelarCarga$.complete();
    this.destruir$.next();
    this.destruir$.complete();
  }

  cargar(): void {
    this.cancelarCarga$.next();

    this.datos = null;
    this.cargando = true;
    this.error = null;
    this.accionSeleccionada = null;
    this.changeDetector.markForCheck();

    this.servicio.obtenerExplorador(this.filtrosBase, {
      resolutor_id: this.resolutorLocal ? Number(this.resolutorLocal) : undefined,
      periodo: this.periodoLocal || undefined,
      buscar_ticket: this.busquedaAplicada,
      pagina: this.pagina,
      tamano: this.tamano,
    }).pipe(
      timeout(120_000),
      takeUntil(this.cancelarCarga$),
      takeUntil(this.destruir$),
    ).subscribe({
      next: resultado => {
        this.datos = resultado;
        // El backend limita las opciones al resolutor consultado. Conservar el catálogo
        // y el calendario globales recibidos del padre para permitir cambiar de especialista.
        if (!this.resolutoresDisponibles.length) this.resolutoresDisponibles = resultado.resolutores_disponibles;
        if (!this.periodosDisponibles.length) this.periodosDisponibles = resultado.periodos_disponibles;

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


