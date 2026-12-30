import { AfterViewInit, Component, ElementRef, EventEmitter, Input, OnChanges, OnDestroy, Output, SimpleChanges, ViewChild } from '@angular/core';
import { PageEvent } from '@angular/material/paginator';
import { duracionHHMMSS } from '../ocupability.utils';
import {
  TicketsOcupabilidadConsultaExplorador, TicketsOcupabilidadTicketsOut,
  TicketsOcupabilidadTicketItem, TicketsOcupabilidadIntervencionesOut,
  TicketsOcupabilidadIntervencion, TicketsOcupabilidadTicketMetadatos
} from '../../../../models/tickets-report-times';

interface Columna<T> { clave: keyof T; titulo: string; fecha?: boolean; decimales?: number; larga?: boolean; }
type ColumnaTicket = Columna<TicketsOcupabilidadTicketItem> | Columna<{ Categorizacion: string }>;
const METADATOS = [
  { clave: 'Ticket_ID', titulo: 'Ticket ID' },
  { clave: 'Ticket_type', titulo: 'Tipo de ticket' },
  { clave: 'Fecha_Creacion', titulo: 'Fecha de creación', fecha: true },
  { clave: 'Proyecto', titulo: 'Proyecto' },
  { clave: 'Prioridad', titulo: 'Prioridad' },
  { clave: 'Estado', titulo: 'Estado' },
  { clave: 'Descripcion', titulo: 'Descripción', larga: true },
  { clave: 'Motivo', titulo: 'Motivo', larga: true },
  { clave: 'Autor_created', titulo: 'Autor de creación' },
  { clave: 'Grupo_Resolutor', titulo: 'Grupo resolutor' }
] as const;

@Component({
  selector: 'app-ocupability-ticket-explorer', standalone: false,
  templateUrl: './ocupability-ticket-explorer.html', styleUrl: './ocupability-ticket-explorer.css'
})
export class OcupabilityTicketExplorer implements OnChanges, AfterViewInit, OnDestroy {
  @Input() darkMode = false;
  @Input() datos: TicketsOcupabilidadTicketsOut | null = null;
  @Input() consulta: TicketsOcupabilidadConsultaExplorador = { pagina: 1, tamano: 25, buscar_ticket: '' };
  @Input() tiposTicket: string[] = [];
  @Input() motivosTicket: string[] = [];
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
  buscarResolutor = '';
  tipoTicket = '';
  motivosSeleccionados: string[] = [];
  private temporizadorBusqueda?: ReturnType<typeof setTimeout>;
  readonly duracionHHMMSS = duracionHHMMSS;
  errorBusqueda = '';
  detalleExpandido = false;
  readonly tamanosPagina = [10, 25, 50, 100];
  readonly columnas: ColumnaTicket[] = [
    { clave: 'Ticket_ID', titulo: 'Ticket ID' },
    { clave: 'Ticket_type', titulo: 'Tipo de ticket' },
    { clave: 'Fecha_Creacion', titulo: 'Fecha de creación', fecha: true },
    { clave: 'Proyecto', titulo: 'Proyecto' },
    { clave: 'Nombre_Resolutor', titulo: 'Resolutor' },
    { clave: 'Prioridad', titulo: 'Prioridad' },
    { clave: 'Estado', titulo: 'Estado' },
    { clave: 'Descripcion', titulo: 'Descripción', larga: true },
    { clave: 'Horas_Totales', titulo: 'Tiempo total (h)', decimales: 2 }
  ];
  readonly columnasDetalle: Columna<TicketsOcupabilidadIntervencion>[] = [
    { clave: 'Report_Time_ID', titulo: 'ID intervención' },
    { clave: 'Nombre_Resolutor', titulo: 'Resolutor' },
    { clave: 'Action_Start_Date', titulo: 'Inicio de acción', fecha: true },
    { clave: 'Action_End_Date', titulo: 'Fin de acción', fecha: true },
    { clave: 'Segundos_Calculo', titulo: 'Tiempo' },
    { clave: 'Motivo', titulo: 'Motivo', larga: true }
  ];
  readonly columnasMostradas = [...this.columnas.map(c => c.clave), 'acciones'];

  ngOnChanges(changes: SimpleChanges): void {
    // Los cambios de página/globales no deben borrar texto que está esperando el debounce.
    const anterior = changes['consulta']?.previousValue as TicketsOcupabilidadConsultaExplorador | undefined;
    if (changes['consulta'] && (!anterior || this.temporizadorBusqueda === undefined)) {
      this.buscar = this.consulta.buscar_ticket;
      this.buscarResolutor = this.consulta.buscar_resolutor ?? '';
      this.tipoTicket = this.consulta.tipo_ticket ?? '';
      this.motivosSeleccionados = [...(this.consulta.motivos ?? [])];
      this.errorBusqueda = '';
    }
    if (changes['ticketSeleccionado']) {
      this.detalleExpandido = false;
      this.sincronizarModal();
    }
  }
  ngAfterViewInit(): void { this.sincronizarModal(); }
  ngOnDestroy(): void { this.cancelarBusquedaPendiente(); }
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
  fechaCreacionTicket(fila: TicketsOcupabilidadTicketItem): string {
    return this.valor(fila, { clave: 'Fecha_Creacion', titulo: 'Fecha de creación', fecha: true });
  }
  categorizacion(fila: TicketsOcupabilidadTicketMetadatos): string {
    return [fila.Categorizacion_Nivel_1, fila.Categorizacion_Nivel_2, fila.Categorizacion_Nivel_3]
      .map(nivel => nivel?.trim() || 'Sin especificar').join('/');
  }
  /** Presentación local del tiempo; conserva hasta los 8 decimales de Segundos_Calculo. */
  formatearDuracion(segundos: number | null | undefined): string {
    if (segundos == null || !Number.isFinite(segundos) || segundos < 0) return '—';
    const [entero, decimal = ''] = segundos.toFixed(8).split('.');
    const total = Number(entero);
    const fraccion = decimal.replace(/0+$/, '');
    const sufijo = fraccion ? `.${fraccion}` : '';
    if (total < 60) return `${total}${sufijo} ${segundos === 1 ? 'segundo' : 'segundos'}`;
    const horas = Math.floor(total / 3600);
    const minutos = Math.floor((total % 3600) / 60);
    const resto = String(total % 60).padStart(2, '0') + sufijo;
    if (horas === 0) return `${minutos}:${resto} minutos`;
    return `${horas}:${String(minutos).padStart(2, '0')}:${resto} horas`;
  }
  valorTicket(fila: TicketsOcupabilidadTicketItem, c: ColumnaTicket): string {
    if (c.clave === 'Categorizacion') return this.categorizacion(fila);
    if (c.clave === 'Nombre_Resolutor') {
      if (fila.Total_Resolutores > 1) return `Varios resolutores (${fila.Total_Resolutores})`;
      return fila.Nombre_Resolutor?.trim() || 'Sin especificar';
    }
    return this.valor(fila, c);
  }
  valorIntervencion(fila: TicketsOcupabilidadIntervencion, c: Columna<TicketsOcupabilidadIntervencion>): string {
    return c.clave === 'Segundos_Calculo' ? this.formatearDuracion(fila.Segundos_Calculo) : this.valor(fila, c);
  }
  // La página recibida es autoritativa; nunca volver a filtrar por el representante.
  get filas(): TicketsOcupabilidadTicketItem[] { return this.datos?.items ?? []; }
  get busquedaPendiente(): boolean {
    return this.buscar.trim() !== this.consulta.buscar_ticket ||
      this.buscarResolutor.trim() !== (this.consulta.buscar_resolutor ?? '') ||
      this.tipoTicket !== (this.consulta.tipo_ticket ?? '') ||
      JSON.stringify(this.motivosSeleccionados) !== JSON.stringify(this.consulta.motivos ?? []);
  }
  private cancelarBusquedaPendiente(): void {
    if (this.temporizadorBusqueda !== undefined) clearTimeout(this.temporizadorBusqueda);
    this.temporizadorBusqueda = undefined;
  }
  private programarBusqueda(): void {
    this.cancelarBusquedaPendiente();
    this.errorBusqueda = '';
    if (!this.busquedaPendiente) return;
    if (this.ticketSeleccionado) this.cerrarDetalle.emit();
    this.temporizadorBusqueda = setTimeout(() => this.buscarAplicar(), 300);
  }
  cambiarBusquedaTicket(valor: string): void {
    this.buscar = valor;
    this.programarBusqueda();
  }
  cambiarBusquedaResolutor(valor: string): void {
    this.buscarResolutor = valor;
    this.programarBusqueda();
  }
  filtrarTipoTicket(valor: string): void {
    this.tipoTicket = valor;
    this.buscarAplicar();
  }
  alternarMotivo(motivo: string, seleccionado: boolean): void {
    if (!this.motivosTicket.includes(motivo)) return;
    if (seleccionado && !this.motivosSeleccionados.includes(motivo) && this.motivosSeleccionados.length >= 100) return;
    this.motivosSeleccionados = seleccionado
      ? [...new Set([...this.motivosSeleccionados, motivo])].sort()
      : this.motivosSeleccionados.filter(m => m !== motivo);
    this.buscarAplicar();
  }
  limpiarMotivos(): void {
    this.motivosSeleccionados = [];
    this.buscarAplicar();
  }
  cerrarMenuMotivos(evento: Event, menu: HTMLDetailsElement): void {
    evento.preventDefault();
    menu.open = false;
    menu.querySelector('summary')?.focus();
  }
  cerrarMenuMotivosAlSalir(evento: FocusEvent, menu: HTMLDetailsElement): void {
    if (!menu.contains(evento.relatedTarget as Node | null)) menu.open = false;
  }
  cambiarTamano(e: Event): void {
    const d = this.datos;
    if (!d) return;
    this.cambiarPagina({ pageIndex: 0, pageSize: Number((e.target as HTMLSelectElement).value), length: d.total });
  }
  get totalPaginas(): number {
    const d = this.datos;
    return d && d.tamano > 0 ? Math.ceil(d.total / d.tamano) : 0;
  }
  irPagina(pageIndex: number): void {
    const d = this.datos;
    if (!d || pageIndex < 0 || pageIndex >= this.totalPaginas) return;
    this.cambiarPagina({ pageIndex, pageSize: d.tamano, length: d.total });
  }
  buscarAplicar(): void {
    this.cancelarBusquedaPendiente();
    const buscar_ticket = this.buscar.trim();
    const buscar_resolutor = this.buscarResolutor.trim();
    const tipo_ticket = this.tipoTicket;
    if (buscar_ticket.length > 20 || buscar_resolutor.length > 301 || tipo_ticket.length > 50) {
      this.errorBusqueda = 'La búsqueda supera la longitud permitida.'; return;
    }
    this.errorBusqueda = '';
    if (!this.busquedaPendiente) return;
    if (this.ticketSeleccionado) this.cerrarDetalle.emit();
    const consulta = { ...this.consulta, pagina: 1, buscar_ticket, buscar_resolutor, tipo_ticket };
    if (this.motivosSeleccionados.length) consulta.motivos = [...this.motivosSeleccionados];
    else delete consulta.motivos;
    this.cambio.emit(consulta);
  }
  limpiarBusqueda(): void {
    this.buscar = ''; this.buscarResolutor = ''; this.tipoTicket = ''; this.motivosSeleccionados = [];
    this.buscarAplicar();
  }
  cambiarPagina(e: PageEvent): void {
    if (this.cargando || this.busquedaPendiente || !this.tamanosPagina.includes(e.pageSize) ||
        !Number.isInteger(e.pageIndex) || e.pageIndex < 0) return;
    this.cambio.emit({ ...this.consulta, pagina: e.pageSize !== this.consulta.tamano ? 1 : e.pageIndex + 1, tamano: e.pageSize });
  }
  abrirDetalle(ticket: TicketsOcupabilidadTicketItem): void {
    if (!this.cargando && !this.busquedaPendiente && !this.error) this.verDetalle.emit(ticket.Ticket_ID);
  }
  alternarDetalleExpandido(): void {
    if (this.ticketSeleccionado) this.detalleExpandido = !this.detalleExpandido;
  }
  cancelarModal(e: Event): void { e.preventDefault(); this.cerrarDetalle.emit(); }
  trackIntervencion(_i: number, fila: TicketsOcupabilidadIntervencion): number { return fila.Report_Time_ID; }
}
