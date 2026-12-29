import { Component, Input, Output, EventEmitter, ViewChild, ElementRef, AfterViewInit, OnChanges, SimpleChanges, OnDestroy, ChangeDetectorRef } from '@angular/core';
import { TicketsParallelTicketItem, TicketsParallelDetailContextOut, TicketsParallelEvidenceItem, TicketsParallelDetailItem, TicketsParallelDashboardFilters } from '../../../../models/tickets-manual-updates';
import { TicketsManualUpdatesService } from '../../../../services/tickets-manual-updates.service';
import { Subscription, catchError, map, throwError } from 'rxjs';
import { prepararDetalleRelacionado, filtrosSinSeleccion, type DetalleRelacionado } from './parallel-related-detail.utils';
import { fechaParalela, tipoParalelo, duracionParalela } from '../parallel-ticket-view.utils';

@Component({
  selector: 'app-parallel-ticket-detail-dialog',
  standalone: false,
  styleUrl: './parallel-ticket-detail-dialog.css',
  templateUrl: './parallel-ticket-detail-dialog.html',
})
export class ParallelTicketDetailDialog implements AfterViewInit, OnChanges, OnDestroy {
  @Input() darkMode = false;
  @Input() filtrosGlobales!: TicketsParallelDashboardFilters;
  @Input() ticket!: TicketsParallelTicketItem;
  @Input() datos: TicketsParallelDetailContextOut | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Output() cerrar = new EventEmitter<void>();
  @Output() reintentar = new EventEmitter<TicketsParallelTicketItem>();
  @ViewChild('dialogo') dialogo?: ElementRef<HTMLDialogElement>;
  @ViewChild('dialogoRelacionado') dialogoRelacionado?: ElementRef<HTMLDialogElement>;
  cruceSeleccionado: TicketsParallelDetailItem | null = null;
  detalleRelacionado: DetalleRelacionado | null = null;
  cargandoRelacionado = false;
  errorRelacionado: string | null = null;
  private relacionadoSub?: Subscription;
  private focoRelacionado: HTMLElement | null = null;

  constructor(private ticketsService: TicketsManualUpdatesService, private cdr: ChangeDetectorRef) {}

  readonly formatearFecha = fechaParalela;
  readonly nombreTipo = tipoParalelo;
  readonly formatearDuracion = duracionParalela;
  readonly identificarEvidencia = (_: number, e: TicketsParallelEvidenceItem) => JSON.stringify([e.rol, e.report_time_id]);
  expandidos = new Set<number>();
  mostrarLineaTiempo = false;
  private finalizado = false;
  private focoAnterior: HTMLElement | null = null;

  get ticketVisible(): TicketsParallelTicketItem { return this.datos?.ticket ?? this.ticket; }
  ngOnChanges(changes: SimpleChanges): void {
    if (changes['datos'] || changes['ticket'] || changes['filtrosGlobales']) {
      this.cerrarRelacionado();
      this.expandidos.clear();
      this.mostrarLineaTiempo = false;
    }
  }
  ngAfterViewInit(): void {
    const elemento = this.dialogo?.nativeElement;
    if (!elemento || elemento.open) return;
    this.focoAnterior = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    elemento.showModal();
  }
  alternarLineaTiempo(): void {
    if (!this.cargando && !this.error && this.datos?.coincidencias.length) {
      this.mostrarLineaTiempo = !this.mostrarLineaTiempo;
    }
  }
  alternarEvidencia(indice: number): void {
    if (this.expandidos.has(indice)) this.expandidos.delete(indice);
    else this.expandidos.add(indice);
  }
  solicitarReintento(): void { if (!this.cargando && this.error && !this.finalizado) this.reintentar.emit(this.ticket); }
  solicitarCierre(evento?: Event): void {
    evento?.preventDefault();
    if (this.finalizado) return;
    this.finalizado = true;
    this.cerrarRelacionado();
    this.dialogo?.nativeElement.close();
    this.cerrar.emit();
  }
  ngOnDestroy(): void {
    this.finalizado = true;
    this.cerrarRelacionado();
    if (this.dialogo?.nativeElement.open) this.dialogo.nativeElement.close();
    if (this.focoAnterior?.isConnected) this.focoAnterior.focus({ preventScroll: true });
  }

  abrirRelacionado(cruce: TicketsParallelDetailItem): void {
    const dialogo = this.dialogoRelacionado?.nativeElement;
    if (this.finalizado || this.cargando || this.error || !dialogo || dialogo.open ||
        !this.datos?.coincidencias.includes(cruce)) return;
    this.focoRelacionado = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    this.cruceSeleccionado = cruce;
    dialogo.showModal();
    this.cargarRelacionado();
  }

  cargarRelacionado(): void {
    const cruce = this.cruceSeleccionado;
    const base = this.datos?.ticket;
    const filtros = this.filtrosGlobales;
    this.relacionadoSub?.unsubscribe();
    this.detalleRelacionado = null;
    this.errorRelacionado = null;
    this.cargandoRelacionado = false;
    if (this.finalizado || !cruce || !base) return;
    const desde = filtros?.desde, hasta = filtros?.hasta;
    if (!desde || !hasta || desde > hasta || cruce.resolutor !== base.resolutor) {
      this.errorRelacionado = 'No se dispone del contexto de la consulta.';
      this.cdr.markForCheck();
      return;
    }
    this.cargandoRelacionado = true;
    const periodo = { periodo_desde: desde, periodo_hasta: hasta };
    const originales = { ...filtros, proyectos: filtros.proyectos?.slice() };
    const alternativos = filtrosSinSeleccion(originales);
    const pedir = (f: TicketsParallelDashboardFilters, ampliado: boolean) =>
      this.ticketsService.obtenerDetalleTicketParalelo(
        cruce.ticket_relacionado, cruce.tipo_relacionado, cruce.resolutor, f, periodo
      ).pipe(map(d => prepararDetalleRelacionado(d, base, cruce, periodo, ampliado)));

    this.relacionadoSub = pedir(originales, false).pipe(
      catchError(err => err?.status === 404 && alternativos
        ? pedir(alternativos, true)
        : throwError(() => err))
    ).subscribe({
      next: detalle => {
        if (this.finalizado || this.cruceSeleccionado !== cruce) return;
        this.detalleRelacionado = detalle;
        this.cargandoRelacionado = false;
        this.cdr.markForCheck();
      },
      error: () => {
        if (this.finalizado || this.cruceSeleccionado !== cruce) return;
        this.cargandoRelacionado = false;
        this.errorRelacionado = 'No fue posible recuperar las acciones originales del ticket relacionado o verificar el cruce. Reintenta.';
        this.cdr.markForCheck();
      }
    });
  }

  cerrarRelacionado(evento?: Event): void {
    evento?.preventDefault();
    this.relacionadoSub?.unsubscribe();
    this.relacionadoSub = undefined;
    this.cruceSeleccionado = null;
    this.detalleRelacionado = null;
    this.errorRelacionado = null;
    this.cargandoRelacionado = false;
    if (this.dialogoRelacionado?.nativeElement.open) this.dialogoRelacionado.nativeElement.close();
    if (this.focoRelacionado?.isConnected) this.focoRelacionado.focus({ preventScroll: true });
    this.focoRelacionado = null;
  }

  relacionadoCerrado(): void {
    if (!this.dialogoRelacionado?.nativeElement.open) this.cerrarRelacionado();
  }

  pantallaCompleta = false;

  alternarPantallaCompleta(): void {
    this.pantallaCompleta = !this.pantallaCompleta;
  }
}

