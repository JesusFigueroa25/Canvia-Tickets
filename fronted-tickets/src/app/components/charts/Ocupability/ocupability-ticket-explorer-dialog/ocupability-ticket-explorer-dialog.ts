import { ChangeDetectorRef, Component, ElementRef, HostListener, Inject, OnDestroy, OnInit, TemplateRef, ViewChild } from '@angular/core';
import { MAT_DIALOG_DATA, MatDialog, MatDialogRef } from '@angular/material/dialog';
import { PageEvent } from '@angular/material/paginator';
import { duracionHHMMSS } from '../ocupability.utils';
import { Subscription } from 'rxjs';
import { TicketsOcupabilidadFiltros, TicketsOcupabilidadDrilldownConsulta, TicketsOcupabilidadDrilldownOut, TicketsOcupabilidadDrilldownTicket, TicketsOcupabilidadDrilldownAccion } from '../../../../models/tickets-report-times';
import { TicketsReportTimesService } from '../../../../services/tickets-report-times.service';

/** Contexto inmutable de la celda. El padre lo proporcionará en la Fase 5. */
export interface OcupabilityTicketExplorerDialogData {
  filtros: TicketsOcupabilidadFiltros;
  resolutor: string;
  dia: string;
  semana_desde: string;
  segundosCelda?: number;
}

@Component({
  selector: 'app-ocupability-ticket-explorer-dialog', standalone: false,
  templateUrl: './ocupability-ticket-explorer-dialog.html',
  styleUrl: './ocupability-ticket-explorer-dialog.css',
})
export class OcupabilityTicketExplorerDialog implements OnInit, OnDestroy {
  @ViewChild('visor') visor?: ElementRef<HTMLElement>;
  @ViewChild('modalIntervenciones') modalIntervenciones?: TemplateRef<unknown>;
  readonly tamanosPagina = [10, 25, 50, 100];
  readonly duracionHHMMSS = duracionHHMMSS;
  readonly contexto: OcupabilityTicketExplorerDialogData;
  datos: TicketsOcupabilidadDrilldownOut | null = null;
  cargando = false;
  error: string | null = null;
  buscarTicket = '';
  busquedaAplicada = '';
  pagina = 1;
  tamano = 25;
  pantallaCompleta = false;
  ticketSeleccionado: TicketsOcupabilidadDrilldownTicket | null = null;
  accionSeleccionada: TicketsOcupabilidadDrilldownAccion | null = null;
  private carga?: Subscription;
  private dialogoIntervenciones?: MatDialogRef<unknown>;
  private cierreDetalle?: Subscription;
  private destruido = false;
  private aperturaDetalle = false;

  constructor(private readonly servicio: TicketsReportTimesService,
    public readonly dialogRef: MatDialogRef<OcupabilityTicketExplorerDialog>,
    @Inject(MAT_DIALOG_DATA) contexto: OcupabilityTicketExplorerDialogData,
    private readonly cd: ChangeDetectorRef, private readonly matDialog: MatDialog) {
    this.contexto = { ...contexto, filtros: { ...contexto.filtros, proyectos: [...(contexto.filtros.proyectos ?? [])],
      ...(contexto.filtros.estados ? { estados: [...contexto.filtros.estados] } : {}) } };
  }

  ngOnInit(): void { this.cargar(); }
  ngOnDestroy(): void {
    this.destruido = true;
    this.carga?.unsubscribe();
    this.cerrarDetalle();
  }
  cargar(): void {
    if (this.destruido) return;
    this.carga?.unsubscribe();
    this.cerrarDetalle();
    this.datos = null; this.error = null; this.cargando = true;
    const q: TicketsOcupabilidadDrilldownConsulta = {
      resolutor: this.contexto.resolutor, dia: this.contexto.dia,
      semana_desde: this.contexto.semana_desde, pagina: this.pagina,
      tamano: this.tamano, buscar_ticket: this.busquedaAplicada
    };
    this.cd.markForCheck();
    const carga = new Subscription();
    this.carga = carga;
    carga.add(this.servicio.obtenerDrilldownOcupabilidad(this.contexto.filtros, q).subscribe({
      next: r => {
        this.cargando = false;
        // Si una importación reduce la cantidad de páginas, volver a una página válida.
        if (r.total > 0 && this.pagina > r.total_paginas && r.total_paginas >= 1) {
          this.pagina = r.total_paginas; this.cargar(); return;
        }
        this.datos = r; this.cd.markForCheck();
      },
      error: () => { this.cargando = false; this.error = 'No se pudieron consultar los tickets. Reintenta la operación.'; this.cd.markForCheck(); },
    }));
  }

  origenesTicket(t: TicketsOcupabilidadDrilldownTicket): string[] {
    const origenes = t.intervenciones.map(a => {
      if (a.Fuente === 'MANUAL_UPDATES') {
        return 'Manual';
      }

      if (!a.Fin_Accion_Registrado) {
        return 'En proceso';
      }

      return 'Automático';
    });

    return [...new Set(origenes)];
  }

  actualizarBusqueda(e: Event): void { this.buscarTicket = (e.target as HTMLInputElement).value; }
  aplicarBusqueda(): void {
    if (this.cargando || this.buscarTicket.trim().length > 20) return;
    this.busquedaAplicada = this.buscarTicket.trim(); this.pagina = 1; this.cargar();
  }
  limpiarBusqueda(): void { if (!this.cargando) { this.buscarTicket = ''; this.aplicarBusqueda(); } }
  cambiarTamano(e: Event): void {
    const d = this.datos;
    if (!d) return;
    this.cambiarPagina({ pageIndex: 0, pageSize: Number((e.target as HTMLSelectElement).value), length: d.total });
  }
  irPagina(pageIndex: number): void {
    const d = this.datos;
    if (!d || pageIndex < 0 || pageIndex >= d.total_paginas) return;
    this.cambiarPagina({ pageIndex, pageSize: d.tamano, length: d.total });
  }
  cambiarPagina(e: PageEvent): void {
    if (this.cargando || !this.tamanosPagina.includes(e.pageSize) || !Number.isInteger(e.pageIndex) || e.pageIndex < 0) return;
    this.pagina = e.pageSize !== this.tamano ? 1 : e.pageIndex + 1;
    this.tamano = e.pageSize; this.cargar();
  }
  get diferenciaCelda(): boolean {
    const esperado = this.contexto.segundosCelda;
    return !!this.datos && esperado != null && Number.isFinite(esperado) && Math.abs(this.datos.segundos_celda - esperado) > 0.000001;
  }
  get informacionTicket(): TicketsOcupabilidadDrilldownAccion | null { return this.ticketSeleccionado?.intervenciones[0] ?? null; }
  private cerrarDetalle(): void {
    this.cierreDetalle?.unsubscribe(); this.cierreDetalle = undefined;
    const ref = this.dialogoIntervenciones; this.dialogoIntervenciones = undefined;
    this.ticketSeleccionado = null; this.accionSeleccionada = null;
    ref?.close();
  }
  async mostrarIntervenciones(ticket: TicketsOcupabilidadDrilldownTicket): Promise<void> {
    if (this.cargando || this.destruido || this.aperturaDetalle || !this.datos?.items.includes(ticket) || !this.modalIntervenciones) return;
    this.aperturaDetalle = true;
    try {
      if (this.visor && document.fullscreenElement === this.visor.nativeElement) await document.exitFullscreen();
      if (this.destruido || this.cargando || !this.datos?.items.includes(ticket)) return;
      this.cerrarDetalle(); this.ticketSeleccionado = ticket;
      const ref = this.matDialog.open(this.modalIntervenciones, {
        panelClass: 'canvia-material-dark',
        width: '1100px', maxWidth: '96vw', maxHeight: '94dvh', autoFocus: 'first-tabbable', restoreFocus: true,
        ariaLabel: `Intervenciones del ticket ${ticket.Ticket_ID}`
      });
      this.dialogoIntervenciones = ref;
      this.cierreDetalle = ref.afterClosed().subscribe(() => {
        if (this.dialogoIntervenciones === ref) {
          this.dialogoIntervenciones = undefined; this.ticketSeleccionado = null; this.accionSeleccionada = null;
          this.cd.markForCheck();
        }
      });
    } catch (error) { console.error('No se pudo abrir el detalle de Ocupabilidad', error); }
    finally { this.aperturaDetalle = false; this.cd.markForCheck(); }
  }
  cerrarIntervenciones(): void { this.dialogoIntervenciones?.close(); }
  alternarAccion(a: TicketsOcupabilidadDrilldownAccion): void {
    this.accionSeleccionada = this.accionSeleccionada === a ? null : a;
  }
  async alternarPantallaCompleta(): Promise<void> {
    try {
      if (!this.visor) return;
      if (document.fullscreenElement === this.visor.nativeElement) await document.exitFullscreen();
      else await this.visor.nativeElement.requestFullscreen();
    } catch (error) { console.error('No se pudo cambiar pantalla completa', error); }
  }
  @HostListener('document:fullscreenchange') sincronizarPantallaCompleta(): void {
    this.pantallaCompleta = !!this.visor && document.fullscreenElement === this.visor.nativeElement;
    this.cd.markForCheck();
  }
  cerrar(): void { this.dialogRef.close(); }
  horas(v: number): string { return Number.isFinite(v) ? `${v.toFixed(2)} h` : '—'; }
  horasDesdeSegundos(v: number): string {
    return Number.isFinite(v) && v >= 0 ? this.horas(Math.round(v / 36 + 1e-10) / 100) : '—';
  }
  numero(v: number | null | undefined): string {
    return v == null || !Number.isFinite(v) ? '—' : v.toLocaleString('en-US', { maximumFractionDigits: 8 });
  }
  duracion(s: number | null | undefined): string {
    if (s == null || !Number.isFinite(s) || s < 0) return '—';
    const [entero, decimal = ''] = s.toFixed(8).split('.');
    const n = Number(entero), f = decimal.replace(/0+$/, ''), sufijo = f ? '.' + f : '';
    if (n < 60) return `${n}${sufijo} ${s === 1 ? 'segundo' : 'segundos'}`;
    const h = Math.floor(n / 3600), m = Math.floor(n % 3600 / 60), resto = String(n % 60).padStart(2, '0') + sufijo;
    return h === 0 ? `${m}:${resto} minutos` : `${h}:${String(m).padStart(2, '0')}:${resto} horas`;
  }
  fecha(v: string | null | undefined): string {
    if (!v) return '—';
    const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}:\d{2}:\d{2}))?/.exec(v);
    return m ? `${m[3]}/${m[2]}/${m[1]}${m[4] ? ' ' + m[4] : ''}` : v;
  }
  origen(a: TicketsOcupabilidadDrilldownAccion): string {
    return ({ AUTOMATICA: 'Automática', MANUAL_REGULARIZADA: 'Manual regularizada', MANUAL_AUTONOMA: 'Manual autónoma' })[a.Tipo_Evento];
  }
  trackTicket(_i: number, t: TicketsOcupabilidadDrilldownTicket): string { return t.Ticket_ID; }
  trackAccion(_i: number, a: TicketsOcupabilidadDrilldownAccion): string { return `${a.Fuente}:${a.Evento_ID}`; }
}
