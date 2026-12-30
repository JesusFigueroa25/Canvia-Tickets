
import { AfterViewChecked, Component, ElementRef, EventEmitter, Input, OnChanges, OnDestroy, Output, SimpleChanges, ViewChild } from '@angular/core';
import { PageEvent } from '@angular/material/paginator';

export type TipoDashboardTickets =
  | 'incident-consolidated'
  | 'incident-sla'
  | 'requirement-consolidated'
  | 'requirement-sla'
  | 'change-consolidated'
  | 'task-consolidated';

export interface TablaTicketsPaginados {
  tickets: object[];
  total: number;
  pagina: number;
  tamano: number;
  total_paginas: number;
}

interface ColumnaTicket {
  clave: string;
  titulo: string;
  fecha?: boolean;
  larga?: boolean;
}

// COLUMNAS DE INCIDENTES CONSOLIDADOS
const COLUMNAS_CONSOLIDADOS: ColumnaTicket[] = [
  { clave: 'Ticket_ID', titulo: 'Ticket ID' },
  { clave: 'Fecha_Apertura', titulo: 'Fecha Apertura', fecha: true },
  { clave: 'Fecha_Resolucion', titulo: 'Fecha Resolución', fecha: true },
  { clave: 'Fecha_Cierre', titulo: 'Fecha Cierre', fecha: true },
  { clave: 'Fecha_Ultima_Modificacion', titulo: 'Última Modificación', fecha: true },
  { clave: 'Proyecto', titulo: 'Proyecto' },
  { clave: 'ALP', titulo: 'ALP' },
  { clave: 'BU', titulo: 'BU' },
  { clave: 'Grupo_Resolutor', titulo: 'Grupo Resolutor' },
  { clave: 'Nombre_Resolutor', titulo: 'Nombre Resolutor' },
  { clave: 'Categorizacion_Nivel_1', titulo: 'Categorización Nivel 1' },
  { clave: 'Categorizacion_Nivel_2', titulo: 'Categorización Nivel 2' },
  { clave: 'Categorizacion_Nivel_3', titulo: 'Categorización Nivel 3' },
  { clave: 'Prioridad', titulo: 'Prioridad' },
  { clave: 'Urgencia', titulo: 'Urgencia' },
  { clave: 'Impacto', titulo: 'Impacto' },
  { clave: 'Estado', titulo: 'Estado' },
  { clave: 'Motivo_Estado', titulo: 'Motivo Estado' },
  { clave: 'Descripcion', titulo: 'Descripción', larga: true },
  { clave: 'Detalle', titulo: 'Detalle', larga: true },
  { clave: 'Fuente_Reportada', titulo: 'Fuente Reportada' },
  { clave: 'Solucion', titulo: 'Solución', larga: true },
  { clave: 'Causa', titulo: 'Causa', larga: true },
  { clave: 'Motivo_Resolucion', titulo: 'Motivo Resolución' }
];


// REQUERIMIENTOS CONSOLIDADOS NO TIENE CAUSA
const COLUMNAS_REQUERIMIENTOS_CONSOLIDADOS =
  COLUMNAS_CONSOLIDADOS.filter(
    columna => columna.clave !== 'Causa'
  );

const COLUMNAS_TAREAS_CONSOLIDADAS: ColumnaTicket[] = [
  { clave: 'Ticket_ID', titulo: 'Ticket ID' },
  { clave: 'Ticket_Padre', titulo: 'Ticket Padre' },
  { clave: 'Fecha_Apertura', titulo: 'Fecha Apertura', fecha: true },
  { clave: 'Fecha_Resolucion', titulo: 'Fecha Resolución', fecha: true },
  { clave: 'Fecha_Cierre', titulo: 'Fecha Cierre', fecha: true },
  { clave: 'Fecha_Ultima_Modificacion', titulo: 'Última Modificación', fecha: true },
  { clave: 'Proyecto', titulo: 'Proyecto' },
  { clave: 'ALP', titulo: 'ALP' },
  { clave: 'BU', titulo: 'BU' },
  { clave: 'Grupo_Resolutor', titulo: 'Grupo Resolutor' },
  { clave: 'Nombre_Resolutor', titulo: 'Nombre Resolutor' },
  { clave: 'Categorizacion_Nivel_1', titulo: 'Categorización Nivel 1' },
  { clave: 'Categorizacion_Nivel_2', titulo: 'Categorización Nivel 2' },
  { clave: 'Categorizacion_Nivel_3', titulo: 'Categorización Nivel 3' },
  { clave: 'Prioridad', titulo: 'Prioridad' },
  { clave: 'Urgencia', titulo: 'Urgencia' },
  { clave: 'Impacto', titulo: 'Impacto' },
  { clave: 'Estado', titulo: 'Estado' },
  { clave: 'Motivo_Estado', titulo: 'Motivo Estado' },
  { clave: 'Descripcion', titulo: 'Descripción', larga: true },
  { clave: 'Detalle', titulo: 'Detalle', larga: true },
  { clave: 'Fuente_Reportada', titulo: 'Fuente Reportada' }
];

const COLUMNAS_CAMBIOS_CONSOLIDADOS: ColumnaTicket[] = [
  { clave: 'Ticket_ID', titulo: 'Ticket ID' },
  { clave: 'Fecha_Creacion', titulo: 'Fecha de creación', fecha: true },
  { clave: 'Fecha_Inicio_Propuesta', titulo: 'Inicio propuesto', fecha: true },
  { clave: 'Fecha_Fin_Propuesta', titulo: 'Fin propuesto', fecha: true },
  { clave: 'Fecha_Inicio_Planificada', titulo: 'Inicio planificado', fecha: true },
  { clave: 'Fecha_Fin_Planificada', titulo: 'Fin planificado', fecha: true },
  { clave: 'Fecha_Inicio_Real', titulo: 'Inicio real', fecha: true },
  { clave: 'Fecha_Fin_Real', titulo: 'Fin real', fecha: true },
  { clave: 'Fecha_Ultimo_Worklog', titulo: 'Último worklog', fecha: true },
  { clave: 'Proyecto', titulo: 'Proyecto' },
  { clave: 'ALP', titulo: 'ALP' },
  { clave: 'BU', titulo: 'BU' },
  { clave: 'Grupo_Resolutor', titulo: 'Grupo resolutor' },
  { clave: 'Nombre_Resolutor', titulo: 'Nombre resolutor' },
  { clave: 'Categorizacion_Nivel_1', titulo: 'Categorización Nivel 1' },
  { clave: 'Categorizacion_Nivel_2', titulo: 'Categorización Nivel 2' },
  { clave: 'Categorizacion_Nivel_3', titulo: 'Categorización Nivel 3' },
  { clave: 'Prioridad', titulo: 'Prioridad' },
  { clave: 'Urgencia', titulo: 'Urgencia' },
  { clave: 'Impacto', titulo: 'Impacto' },
  { clave: 'Phase', titulo: 'Fase' },
  { clave: 'Estado', titulo: 'Estado' },
  { clave: 'Motivo', titulo: 'Motivo' },
  { clave: 'Tipo_Cambio', titulo: 'Tipo de cambio' },
  { clave: 'Descripcion', titulo: 'Descripción', larga: true },
  { clave: 'Detalle', titulo: 'Detalle', larga: true },
  { clave: 'Fuente', titulo: 'Fuente' },
  { clave: 'Valor_Riesgo', titulo: 'Valor de riesgo' },
  { clave: 'Autor_Creacion', titulo: 'Autor de creación' },
  { clave: 'Codigo_Cierre_Cambio', titulo: 'Código de cierre' },
  { clave: 'Motivo_Cancelacion_Cambio', titulo: 'Motivo de cancelación', larga: true }
];

// COLUMNAS DE INCIDENTES SLA Y REQUERIMIENTOS SLA
const COLUMNAS_SLA: ColumnaTicket[] = [
  { clave: 'Ticket_ID', titulo: 'Ticket ID' },
  { clave: 'Proyecto', titulo: 'Proyecto' },
  { clave: 'Descripcion', titulo: 'Descripción', larga: true },
  { clave: 'Detalle', titulo: 'Detalle', larga: true },
  { clave: 'Fecha_Creacion', titulo: 'Fecha Creación', fecha: true },
  { clave: 'Fecha_Resolucion', titulo: 'Fecha Resolución', fecha: true },
  { clave: 'Estado', titulo: 'Estado' },
  { clave: 'Codigo_Motivo', titulo: 'Código Motivo' },
  { clave: 'Prioridad', titulo: 'Prioridad' },
  { clave: 'Usuario_Resolutor', titulo: 'Usuario Resolutor' },
  { clave: 'Grupo_Resolutor', titulo: 'Grupo Resolutor' },
  { clave: 'Categorizacion_Clase', titulo: 'Categorización Clase' },
  { clave: 'Categorizacion_Categoria', titulo: 'Categorización Categoría' },
  { clave: 'Categorizacion_Tipo', titulo: 'Categorización Tipo' },
  { clave: 'SLA_Respuesta_Condicion', titulo: 'SLA Respuesta' },
  { clave: 'OLA_Respuesta_Condicion', titulo: 'OLA Respuesta' },
  { clave: 'SLA_Solucion_Condicion', titulo: 'SLA Solución' },
  { clave: 'OLA_Solucion_Condicion', titulo: 'OLA Solución' },
  { clave: 'Condicion_dia', titulo: 'Condición Día' }
];


@Component({
  selector: 'app-ticket-explorer-table',
  standalone: false,
  templateUrl: './ticket-explorer-table.html',
  styleUrl: './ticket-explorer-table.css'
})
export class TicketExplorerTable implements OnChanges, AfterViewChecked, OnDestroy {

  @Input() darkMode = false;

  @Input() tipoDashboard: TipoDashboardTickets = 'incident-consolidated';
  @Input() datos: TablaTicketsPaginados | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Input() ticketIdSeleccionado: string | null = null;
  @Output() paginaChange = new EventEmitter<{ pagina: number; tamano: number }>();
  @Output() ticketIdChange = new EventEmitter<string | null>();

  // PANTALLA COMPLETA
  @Input() habilitarPantallaCompleta = false;
  @Input() pantallaCompletaActiva = false;
  @Output() pantallaCompletaSolicitada = new EventEmitter<void>();


  // ESTADO LOCAL
  busquedaTicketId = '';
  mensajeBusqueda: string | null = null;
  columnas: ColumnaTicket[] = COLUMNAS_CONSOLIDADOS;
  columnasMostradas: string[] = [];
  ticketDetalle: object | null = null;
  detalleExpandido = false;
  @ViewChild('modalConsolidado', { static: true })
  private modalConsolidado?: ElementRef<HTMLDialogElement>;
  readonly tamanosPagina = [10, 25, 50, 100];

  get esConsolidado(): boolean {
    return this.tipoDashboard !== 'incident-sla' && this.tipoDashboard !== 'requirement-sla';
  }

  get columnasTabla(): ColumnaTicket[] {
    if (!this.esConsolidado) {
      return ['Ticket_ID', 'Fecha_Creacion', 'Proyecto', 'Usuario_Resolutor', 'Prioridad', 'Estado', 'Descripcion']
        .map(clave => this.columnas.find(c => c.clave === clave))
        .filter((c): c is ColumnaTicket => !!c)
        .map(c => ({
          ...c,
          titulo: c.clave === 'Fecha_Creacion' ? 'Fecha de creación'
            : c.clave === 'Usuario_Resolutor' ? 'Resolutor' : c.titulo
        }));
    }

    const claveFecha = this.tipoDashboard === 'change-consolidated'
      ? 'Fecha_Creacion'
      : 'Fecha_Apertura';

    return ['Ticket_ID', claveFecha, 'Proyecto', 'Nombre_Resolutor', 'Prioridad', 'Estado', 'Descripcion']
      .map(clave => this.columnas.find(c => c.clave === clave))
      .filter((c): c is ColumnaTicket => !!c)
      .map(c => ({
        ...c,
        titulo: c.clave === 'Nombre_Resolutor'
          ? 'Resolutor'
          : c.clave === 'Fecha_Apertura'
            ? 'Fecha de apertura'
            : c.titulo
      }));
  }

  get totalPaginas(): number { return Math.max(1, Math.ceil((this.datos?.total ?? 0) / (this.datos?.tamano || 10))); }
  get desdePagina(): number { return this.tickets.length ? this.indicePagina * (this.datos?.tamano ?? 10) + 1 : 0; }
  get hastaPagina(): number { return this.tickets.length ? this.desdePagina + this.tickets.length - 1 : 0; }

  irPagina(indice: number): void {
    if (!this.datos || indice < 0 || indice >= this.totalPaginas || indice === this.indicePagina) return;
    this.cambiarPagina({ pageIndex: indice, pageSize: this.datos.tamano, length: this.datos.total });
  }

  cambiarTamano(event: Event): void {
    if (!this.datos) return;
    const tamano = Number((event.target as HTMLSelectElement).value);
    if (!this.tamanosPagina.includes(tamano) || tamano === this.datos.tamano) return;
    // Misma semántica que MatPaginator: conservar el primer registro visible.
    this.cambiarPagina({ pageIndex: Math.floor(this.indicePagina * this.datos.tamano / tamano), pageSize: tamano, length: this.datos.total });
  }

  valorDetalle(ticket: object, clave: string): string {
    const c = this.columnas.find(x => x.clave === clave);
    const v = this.obtenerValor(ticket, clave);
    return c && v != null && String(v).trim() !== '' ? this.formatearValor(ticket, c) : '';
  }

  // SLA tiene su propio campo de resolutor; Consolidados conserva el original.
  get claveResolutorDetalle(): string {
    return this.esConsolidado ? 'Nombre_Resolutor' : 'Usuario_Resolutor';
  }

  gruposDetalle(ticket: object): { titulo: string; icono: string; campos: ColumnaTicket[] }[] {
    if (!this.esConsolidado) {
      return [
        ...this.gruposDetalleSla(ticket, 'izquierda'),
        ...this.gruposDetalleSla(ticket, 'derecha')
      ];
    }

    const omitidos = ['Ticket_ID', 'Nombre_Resolutor', 'Proyecto', 'Prioridad', 'Estado', 'Descripcion'];
    const campos = this.columnas.filter(c => !omitidos.includes(c.clave) && !!this.valorDetalle(ticket, c.clave));
    const grupos = [
      { titulo: 'Información general', icono: 'info_outline', filtro: (c: ColumnaTicket) => !c.fecha && !c.clave.startsWith('Categorizacion_') && !['Detalle', 'Causa', 'Solucion', 'Motivo_Resolucion'].includes(c.clave) },
      { titulo: 'Fechas relevantes', icono: 'calendar_today', filtro: (c: ColumnaTicket) => !!c.fecha },
      { titulo: 'Categorización', icono: 'category', filtro: (c: ColumnaTicket) => c.clave.startsWith('Categorizacion_') },
      { titulo: 'Detalle técnico', icono: 'description', filtro: (c: ColumnaTicket) => ['Detalle', 'Causa'].includes(c.clave) },
      { titulo: 'Solución', icono: 'check_circle_outline', filtro: (c: ColumnaTicket) => ['Solucion', 'Motivo_Resolucion'].includes(c.clave) }
    ];
    return grupos.map(g => ({ titulo: g.titulo, icono: g.icono, campos: campos.filter(g.filtro) })).filter(g => g.campos.length > 0);
  }



  // Agrupación visual exclusiva de SLA. No se modifican datos ni condiciones.
  private gruposDetalleSla(ticket: object, lado: 'izquierda' | 'derecha'): ReturnType<TicketExplorerTable['gruposDetalle']> {
    const crearGrupo = (titulo: string, icono: string, claves: string[], conservarVacios = false) => ({
      titulo, icono,
      campos: claves.map(clave => this.columnas.find(c => c.clave === clave))
        .filter((c): c is ColumnaTicket => !!c && (conservarVacios || !!this.valorDetalle(ticket, c.clave)))
    });

    if (lado === 'izquierda') {
      return [
        crearGrupo('Información general', 'info_outline', ['Grupo_Resolutor', 'Codigo_Motivo', 'Condicion_dia']),
        crearGrupo('Fechas relevantes', 'calendar_today', ['Fecha_Creacion', 'Fecha_Resolucion']),
        crearGrupo('Categorización', 'category', ['Categorizacion_Clase', 'Categorizacion_Categoria', 'Categorizacion_Tipo'])
      ].filter(g => g.campos.length > 0);
    }

    const descripcion = this.valorDetalle(ticket, 'Descripcion');
    const detalle = this.valorDetalle(ticket, 'Detalle');
    // Solo omitir la repetición textual. No se eliminan detalles distintos.
    const normalizarTexto = (texto: string) => texto.replace(/\r\n?/g, '\n').trim();
    const detalleDuplicado = !!descripcion && normalizarTexto(descripcion) === normalizarTexto(detalle);

    return [
      crearGrupo('Descripción', 'description', ['Descripcion']),
      crearGrupo('Detalle técnico', 'notes', detalleDuplicado ? [] : ['Detalle']),
      // Mostrar siempre las cuatro condiciones originales, incluso si no hay dato.
      crearGrupo('Cumplimiento SLA / OLA', 'verified_user', [
        'SLA_Respuesta_Condicion', 'OLA_Respuesta_Condicion',
        'SLA_Solucion_Condicion', 'OLA_Solucion_Condicion'
      ], true)
    ].filter(g => g.campos.length > 0);
  }

  // El agrupamiento de Consolidados se conserva sin cambios.
  gruposDetalleAmpliado(ticket: object, lado: 'izquierda' | 'derecha'): ReturnType<TicketExplorerTable['gruposDetalle']> {
    if (!this.esConsolidado) return this.gruposDetalleSla(ticket, lado);

    const grupos = this.gruposDetalle(ticket);
    if (lado === 'izquierda') {
      return grupos.filter(g => ['Información general', 'Fechas relevantes', 'Categorización'].includes(g.titulo));
    }

    const crearGrupo = (titulo: string, icono: string, claves: string[]) => ({
      titulo, icono,
      campos: claves.map(clave => this.columnas.find(c => c.clave === clave))
        .filter((c): c is ColumnaTicket => !!c && !!this.valorDetalle(ticket, c.clave))
    });
    return [
      crearGrupo('Descripción', 'description', ['Descripcion']),
      crearGrupo('Detalle técnico', 'notes', ['Detalle']),
      crearGrupo('Causa', 'search', ['Causa']),
      crearGrupo('Solución', 'check_circle_outline', ['Solucion', 'Motivo_Resolucion'])
    ].filter(g => g.campos.length > 0);
  }

  // Esperar a que Angular haya renderizado el contenido antes de showModal().
  // El mismo elemento permanece abierto al ampliar/restaurar: no cambia el ticket.
  ngAfterViewChecked(): void {
    const dialogo = this.modalConsolidado?.nativeElement;
    if (!dialogo?.isConnected) return;
    if (this.ticketDetalle) {
      if (!dialogo.open) dialogo.showModal();
    } else if (dialogo.open) {
      dialogo.close();
    }
  }

  ngOnDestroy(): void {
    const dialogo = this.modalConsolidado?.nativeElement;
    if (dialogo?.open) dialogo.close();
  }

  alternarDetalleExpandido(): void {
    if (this.ticketDetalle) {
      this.detalleExpandido = !this.detalleExpandido;
    }
  }

  cancelarDetalleNativo(evento: Event): void {
    evento.preventDefault();
    this.cerrarDetalle();
  }

  alCerrarDetalleNativo(): void {
    // Ignorar un evento close diferido si el diálogo ya se volvió a abrir.
    if (this.ticketDetalle && !this.modalConsolidado?.nativeElement.open) {
      this.cerrarDetalle();
    }
  }

  cerrarDesdeFondoNativo(evento: MouseEvent): void {
    if (evento.target === evento.currentTarget) this.cerrarDetalle();
  }


  constructor() {
    this.configurarColumnas();
  }


  ngOnChanges(changes: SimpleChanges): void {

    if (changes['tipoDashboard']) {
      this.configurarColumnas();
      this.cerrarDetalle();
    }

    if (changes['ticketIdSeleccionado']) {
      this.busquedaTicketId = this.ticketIdSeleccionado ?? '';
      this.mensajeBusqueda = null;
    }

    if (changes['datos'] && this.ticketDetalle) {

      const ticketId = this.obtenerTicketId(this.ticketDetalle);

      const actualizado = this.datos?.tickets.find(
        ticket => this.obtenerTicketId(ticket) === ticketId
      );
      if (actualizado) this.ticketDetalle = actualizado;
      else this.cerrarDetalle();
    }
  }


  // CONFIGURAR TODAS LAS COLUMNAS SEGÚN EL MODELO
  private configurarColumnas(): void {

    switch (this.tipoDashboard) {

      case 'incident-consolidated':
        this.columnas = COLUMNAS_CONSOLIDADOS;
        break;

      case 'requirement-consolidated':
        this.columnas = COLUMNAS_REQUERIMIENTOS_CONSOLIDADOS;
        break;

      case 'incident-sla':

      case 'requirement-sla':
        this.columnas = COLUMNAS_SLA;
        break;

      case 'task-consolidated':
        this.columnas = COLUMNAS_TAREAS_CONSOLIDADAS;
        break;

      case 'change-consolidated':
        this.columnas = COLUMNAS_CAMBIOS_CONSOLIDADOS;
        break;

      default:
        this.columnas = COLUMNAS_CONSOLIDADOS;
    }

    this.columnasMostradas = [
      ...this.columnasTabla.map(columna => columna.clave),
      'acciones'
    ];
  }


  // NOMBRE DEL DASHBOARD
  get nombreDashboard(): string {
    switch (this.tipoDashboard) {

      case 'incident-consolidated':
        return 'Incidentes Consolidados';

      case 'incident-sla':
        return 'Incidentes SLA';

      case 'requirement-consolidated':
        return 'Requerimientos Consolidados';

      case 'requirement-sla':
        return 'Requerimientos SLA';

      case 'task-consolidated':
        return 'Tareas Consolidadas';

      case 'change-consolidated':
        return 'Cambios Consolidados';

      default:
        return 'Explorador de Tickets';
    }
  }


  // REGISTROS DE LA PÁGINA ACTUAL
  get tickets(): object[] {
    return this.datos?.tickets ?? [];
  }


  get tieneDatos(): boolean {
    return this.tickets.length > 0;
  }


  get indicePagina(): number {
    return Math.max(0, (this.datos?.pagina ?? 1) - 1);
  }


  // LECTURA DINÁMICA DE CUALQUIER COLUMNA
  private obtenerValor(
    ticket: object,
    clave: string
  ): unknown {

    return (ticket as Record<string, unknown>)[clave];
  }


  obtenerTicketId(ticket: object): string {

    const valor = this.obtenerValor(ticket, 'Ticket_ID');

    return valor == null ? '' : String(valor);
  }


  formatearValor(
    ticket: object,
    columna: ColumnaTicket
  ): string {

    const valor = this.obtenerValor(ticket, columna.clave);

    if (valor === null || valor === undefined || valor === '') {
      return 'No disponible';
    }

    const texto = String(valor);

    if (!columna.fecha) {
      return texto;
    }

    // FORMATO DE FECHAS DEL BACKEND:
    // 2026-05-15T10:30:00 -> 15/05/2026 10:30
    const coincidencia = texto.match(
      /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/
    );

    if (coincidencia) {

      const [, anio, mes, dia, hora, minuto] = coincidencia;

      return `${dia}/${mes}/${anio} ${hora}:${minuto}`;
    }

    return texto;
  }


  // FILTRO DINÁMICO POR TICKET ID
  actualizarBusqueda(event: Event): void {

    this.busquedaTicketId =
      (event.target as HTMLInputElement).value;

    this.mensajeBusqueda = null;
  }


  aplicarBusqueda(): void {

    if (this.cargando) {
      return;
    }

    const ticketId = this.busquedaTicketId.trim();

    if (ticketId.length > 20) {
      this.mensajeBusqueda = 'El Ticket ID no puede superar 20 caracteres.';
      return;
    }

    this.mensajeBusqueda = null;
    this.cerrarDetalle();

    this.ticketIdChange.emit(ticketId || null);
  }


  limpiarBusqueda(): void {

    if (this.cargando) {
      return;
    }

    this.busquedaTicketId = '';
    this.mensajeBusqueda = null;
    this.cerrarDetalle();

    if (this.ticketIdSeleccionado) {
      this.ticketIdChange.emit(null);
    }
  }


  // FILTRO DINÁMICO DESDE UNA FILA
  seleccionarTicketDesdeFila(ticket: object): void {

    if (this.cargando || this.error) {
      return;
    }

    const ticketId = this.obtenerTicketId(ticket);

    if (!ticketId) {
      return;
    }

    const nuevoTicketId =
      this.ticketIdSeleccionado === ticketId
        ? null
        : ticketId;

    this.busquedaTicketId = nuevoTicketId ?? '';
    this.cerrarDetalle();

    this.ticketIdChange.emit(nuevoTicketId);
  }


  // PAGINACIÓN DESDE SQL SERVER
  cambiarPagina(event: PageEvent): void {

    if (this.cargando) {
      return;
    }

    this.cerrarDetalle();

    this.paginaChange.emit({
      pagina: event.pageIndex + 1,
      tamano: event.pageSize
    });
  }


  // DETALLE COMPLETO DEL TICKET
  abrirDetalle(ticket: object): void {

    if (this.cargando) {
      return;
    }

    const ticketId = this.obtenerTicketId(ticket);

    if (
      this.ticketDetalle &&
      this.obtenerTicketId(this.ticketDetalle) === ticketId
    ) {
      this.cerrarDetalle();
      return;
    }

    this.detalleExpandido = false;
    this.ticketDetalle = ticket;
  }


  cerrarDetalle(): void {
    this.ticketDetalle = null;
    this.detalleExpandido = false;
    const dialogo = this.modalConsolidado?.nativeElement;
    if (dialogo?.open) dialogo.close();
  }


  esTicketSeleccionado(ticket: object): boolean {

    return (
      !!this.ticketIdSeleccionado &&
      this.obtenerTicketId(ticket) === this.ticketIdSeleccionado
    );
  }

}
