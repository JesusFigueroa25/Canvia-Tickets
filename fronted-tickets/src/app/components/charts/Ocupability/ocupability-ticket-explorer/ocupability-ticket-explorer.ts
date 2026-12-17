import { AfterViewInit, Component, ElementRef, EventEmitter, Input, OnChanges, Output, SimpleChanges, ViewChild } from '@angular/core';
import { PageEvent } from '@angular/material/paginator';
import {
  TicketsOcupabilidadConsultaExplorador, TicketsOcupabilidadTicketsOut,
  TicketsOcupabilidadTicketItem, TicketsOcupabilidadIntervencionesOut,
  TicketsOcupabilidadIntervencion
} from '../../../../models/tickets-report-times';

interface Columna<T> { clave: keyof T; titulo: string; fecha?: boolean; decimales?: number; larga?: boolean; }
const METADATOS = [
  { clave: 'Ticket_ID', titulo: 'Ticket ID' },
  { clave: 'Ticket_type', titulo: 'Tipo de ticket' },
  { clave: 'Fecha_Creacion', titulo: 'Fecha de creación', fecha: true },
  { clave: 'Proyecto', titulo: 'Proyecto' },
  { clave: 'Prioridad', titulo: 'Prioridad' },
  { clave: 'Estado', titulo: 'Estado' },
  { clave: 'Descripcion', titulo: 'Descripción', larga: true },
  { clave: 'Motivo', titulo: 'Motivo', larga: true },
  { clave: 'Categorizacion_Nivel_1', titulo: 'Categorización nivel 1' },
  { clave: 'Categorizacion_Nivel_2', titulo: 'Categorización nivel 2' },
  { clave: 'Categorizacion_Nivel_3', titulo: 'Categorización nivel 3' },
  { clave: 'Autor_created', titulo: 'Autor de creación' },
  { clave: 'Grupo_Resolutor', titulo: 'Grupo resolutor' }
] as const;

@Component({
  selector: 'app-ocupability-ticket-explorer', standalone: false,
  templateUrl: './ocupability-ticket-explorer.html', styleUrl: './ocupability-ticket-explorer.css'
})
export class OcupabilityTicketExplorer implements OnChanges, AfterViewInit {
  @Input() datos: TicketsOcupabilidadTicketsOut | null = null;
  @Input() consulta: TicketsOcupabilidadConsultaExplorador = { pagina: 1, tamano: 25, buscar_ticket: '' };
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Input() ticketSeleccionado: string | null = null;
  @Input() detalle: TicketsOcupabilidadIntervencionesOut | null = null;
  @Input() cargandoDetalle = false;
  @Input() errorDetalle: string | null = null;
  @Input() pantallaCompletaActiva = false;
  @Output() cambio = new EventEmitter<TicketsOcupabilidadConsultaExplorador>();
  @Output() reintentar = new EventEmitter<void>();
  @Output() verDetalle = new EventEmitter<string>();
  @Output() cerrarDetalle = new EventEmitter<void>();
  @Output() reintentarDetalle = new EventEmitter<void>();
  @Output() pantallaCompletaSolicitada = new EventEmitter<void>();
  @ViewChild('modal', { static: true }) private modal?: ElementRef<HTMLDialogElement>;

  buscar = '';
  errorBusqueda = '';
  detalleExpandido = false;
  readonly tamanosPagina = [10, 25, 50, 100];
  readonly columnas: Columna<TicketsOcupabilidadTicketItem>[] = [
    ...METADATOS.slice(0, 7),

    { clave: 'Total_Intervenciones', titulo: 'Intervenciones', decimales: 0 },
    { clave: 'Total_Resolutores', titulo: 'Resolutores', decimales: 0 },

    // Columnas ocultas temporalmente
    // { clave: 'Horas_Totales', titulo: 'Horas acumuladas', decimales: 2 },
    // { clave: 'Minutos_Totales', titulo: 'Minutos acumulados', decimales: 2 },
    // { clave: 'Segundos_Totales', titulo: 'Segundos acumulados', decimales: 2 },

    ...METADATOS.slice(7),

    { clave: 'Primera_Accion', titulo: 'Primera acción', fecha: true },
    { clave: 'Ultimo_Inicio', titulo: 'Último inicio', fecha: true }
  ];

  readonly columnasDetalle: Columna<TicketsOcupabilidadIntervencion>[] = [
    { clave: 'Report_Time_ID', titulo: 'ID intervención' },
    { clave: 'Nombre_Resolutor', titulo: 'Resolutor' },
    { clave: 'Action_Start_Date', titulo: 'Inicio de acción', fecha: true },
    { clave: 'Action_End_Date', titulo: 'Fin de acción', fecha: true },
    { clave: 'Segundos', titulo: 'Segundos originales', decimales: 2 },
    { clave: 'Minutos', titulo: 'Minutos originales', decimales: 2 },
    { clave: 'Horas', titulo: 'Horas originales', decimales: 4 },
    { clave: 'Segundos_Calculo', titulo: 'Segundos de cálculo', decimales: 4 },

    // Excluir columnas trasladadas a la cabecera del modal
    ...METADATOS.filter(c => ![
      'Categorizacion_Nivel_1',
      'Categorizacion_Nivel_2',
      'Categorizacion_Nivel_3',
      'Grupo_Resolutor'
    ].includes(c.clave)),

    // Columnas ocultas: se conserva Nombre_Resolutor
    // { clave: 'Resolutor_Apellido', titulo: 'Apellidos del resolutor' },
    // { clave: 'Resolutor_Nombre', titulo: 'Nombres del resolutor' }
  ];

  readonly columnasMostradas = [...this.columnas.map(c => c.clave), 'acciones'];

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['consulta']) { this.buscar = this.consulta.buscar_ticket; this.errorBusqueda = ''; }
    if (changes['ticketSeleccionado']) {
      this.detalleExpandido = false;
      this.sincronizarModal();
    }
  }
  ngAfterViewInit(): void { this.sincronizarModal(); }
  private sincronizarModal(): void {
    const dialogo = this.modal?.nativeElement;
    if (!dialogo) return;
    if (this.ticketSeleccionado && !dialogo.open) dialogo.showModal();
    else if (!this.ticketSeleccionado && dialogo.open) dialogo.close();
  }
  get ticketActual(): TicketsOcupabilidadTicketItem | null {
    return this.datos?.items.find(t => t.Ticket_ID === this.ticketSeleccionado) ?? null;
  }
  get detalleActual(): TicketsOcupabilidadIntervencionesOut | null {
    return this.ticketSeleccionado && this.detalle?.ticket_id === this.ticketSeleccionado ? this.detalle : null;
  }
  numero(v: number | null | undefined, decimales = 2): string {
    return v == null || !Number.isFinite(v) ? '—' : v.toLocaleString('en-US', { minimumFractionDigits: decimales, maximumFractionDigits: decimales });
  }
  private valor<T>(fila: T, columna: Columna<T>): string {
    const v = fila[columna.clave];
    if (v == null || v === '') return '—';
    if (typeof v === 'number' && columna.decimales !== undefined) return this.numero(v, columna.decimales);
    const s = String(v);
    if (columna.fecha) {
      const m = s.match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}:\d{2}:\d{2})/);
      if (m) return `${m[3]}/${m[2]}/${m[1]} ${m[4]}`;
    }
    return s;
  }
  valorTicket(fila: TicketsOcupabilidadTicketItem, c: Columna<TicketsOcupabilidadTicketItem>): string { return this.valor(fila, c); }
  valorIntervencion(fila: TicketsOcupabilidadIntervencion, c: Columna<TicketsOcupabilidadIntervencion>): string { return this.valor(fila, c); }
  buscarAplicar(): void {
    if (this.cargando) return;
    const buscar_ticket = this.buscar.trim();
    if (buscar_ticket.length > 20) { this.errorBusqueda = 'El Ticket ID no puede superar 20 caracteres.'; return; }
    this.errorBusqueda = '';
    this.cambio.emit({ ...this.consulta, pagina: 1, buscar_ticket });
  }
  limpiarBusqueda(): void { if (this.cargando) return; this.buscar = ''; this.buscarAplicar(); }
  cambiarPagina(e: PageEvent): void {
    if (this.cargando || !this.tamanosPagina.includes(e.pageSize) || !Number.isInteger(e.pageIndex) || e.pageIndex < 0) return;
    this.cambio.emit({ ...this.consulta, pagina: e.pageSize !== this.consulta.tamano ? 1 : e.pageIndex + 1, tamano: e.pageSize });
  }
  abrirDetalle(ticket: TicketsOcupabilidadTicketItem): void { if (!this.cargando && !this.error) this.verDetalle.emit(ticket.Ticket_ID); }
  alternarDetalleExpandido(): void {
    if (this.ticketSeleccionado) this.detalleExpandido = !this.detalleExpandido;
  }
  cancelarModal(e: Event): void { e.preventDefault(); this.cerrarDetalle.emit(); }
  trackIntervencion(_i: number, fila: TicketsOcupabilidadIntervencion): number { return fila.Report_Time_ID; }
}
