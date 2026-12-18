import { Component, Input, Output, EventEmitter, OnChanges, SimpleChanges } from '@angular/core';
import { PageEvent } from '@angular/material/paginator';
import { nombreDia, nombreMes, numero } from '../ocupability.utils';
import { OcupabilidadGranularidad, TicketsOcupabilidadConsultaTabla, TicketsOcupabilidadFila, TicketsOcupabilidadFiltros, TicketsOcupabilidadSemana, TicketsOcupabilidadTablaOut } from '../../../../models/tickets-report-times';
import { formatearTiempo } from '../../../../utils/formatear-tiempo';
/** Selección de una celda efectiva; nunca representa un total ni un mes. */
export interface OcupabilityCeldaResolutor {
  resolutor: string;
  dia: string;
  semana_desde: string;
  segundosCelda: number;
}
@Component({ selector: 'app-ocupability-resolver-table', standalone: false, templateUrl: './ocupability-resolver-table.html', styleUrl: './ocupability-resolver-table.css' })
export class OcupabilityResolverTable implements OnChanges {
  @Input() darkMode = false;
  @Input() datos: TicketsOcupabilidadTablaOut | null = null; @Input() cargando = false; @Input() error: string | null = null;
  @Input() consulta: TicketsOcupabilidadConsultaTabla = {
    granularidad: 'semanal',
    pagina: 1,
    tamano: 50,
    buscar: ''
  };

  readonly tamanosPagina = [10, 25, 50, 100];
  @Input() semanas: TicketsOcupabilidadSemana[] = []; @Input() filtros: TicketsOcupabilidadFiltros = {};
  @Output() cambio = new EventEmitter<TicketsOcupabilidadConsultaTabla>(); @Output() reintentar = new EventEmitter<void>();
  @Output() celdaSeleccionada = new EventEmitter<OcupabilityCeldaResolutor>();
  readonly numero = numero; readonly formatearTiempo = formatearTiempo;
  buscar = ''; orden = 'total'; ascendente = false; filas: TicketsOcupabilidadFila[] = [];
  ngOnChanges(cambios: SimpleChanges): void {
    if (cambios['datos'] || cambios['consulta']) {
      this.aplicarFiltroLocal();
    }
  } modo(g: OcupabilidadGranularidad): void { if (g === this.consulta.granularidad) return; this.cambio.emit({ ...this.consulta, granularidad: g, pagina: 1, semana_desde: g === 'semanal' ? this.semanas[this.semanas.length - 1]?.desde : undefined }); }
  semana(s: string): void { this.cambio.emit({ ...this.consulta, semana_desde: s || undefined, pagina: 1 }); }
  paginar(e: PageEvent): void {
    this.cambio.emit({
      ...this.consulta,
      pagina: e.pageIndex + 1,
      tamano: e.pageSize
    });
  }
  cambiarTamano(evento: Event): void {
    const tamano = Number(
      (evento.target as HTMLSelectElement).value
    );

    if (!this.tamanosPagina.includes(tamano)) {
      return;
    }

    this.cambio.emit({
      ...this.consulta,
      pagina: 1,
      tamano: tamano
    });
  }

  buscarLocal(valor: string): void {
    this.buscar = valor;
    this.aplicarFiltroLocal();
  }

  private normalizarBusqueda(valor: string): string {
    return valor
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .trim();
  }

  private aplicarFiltroLocal(): void {
    const termino = this.normalizarBusqueda(this.buscar);

    const coincidencias = (this.datos?.items ?? []).filter(fila =>
      this.normalizarBusqueda(fila.nombre).includes(termino)
    );

    const signo = this.ascendente ? 1 : -1;

    this.filas = coincidencias.sort((a, b) =>
      signo * (
        this.orden === 'nombre'
          ? a.nombre.localeCompare(b.nombre, 'es-PE')
          : this.orden === 'total'
            ? a.segundos_totales - b.segundos_totales
            : (a.segundos[this.orden] ?? 0) -
            (b.segundos[this.orden] ?? 0)
      )
    );
  }

  etiqueta(p: string): string { return this.consulta.granularidad === 'semanal' ? nombreDia(p) : nombreMes(p); }
  fuera(p: string): boolean { return this.consulta.granularidad === 'semanal' && ((!!this.filtros.desde && p < this.filtros.desde) || (!!this.filtros.hasta && p > this.filtros.hasta) || (!!this.filtros.periodo && !p.startsWith(this.filtros.periodo))); }
  puedeAbrirCelda(fila: TicketsOcupabilidadFila, dia: string): boolean {
    const segundos = fila.segundos[dia];
    return !this.cargando && !this.error && this.consulta.granularidad === 'semanal' &&
      this.datos?.granularidad === 'semanal' && !!this.consulta.semana_desde &&
      this.datos.semana_desde === this.consulta.semana_desde &&
      this.datos.columnas.includes(dia) && /^\d{4}-\d{2}-\d{2}$/.test(dia) &&
      !this.fuera(dia) && Number.isFinite(segundos) && segundos > 0;
  }
  abrirCelda(fila: TicketsOcupabilidadFila, dia: string): void {
    if (!this.puedeAbrirCelda(fila, dia) || !this.datos?.items.includes(fila) || !this.datos.semana_desde) return;
    this.celdaSeleccionada.emit({
      resolutor: fila.nombre, dia,
      semana_desde: this.datos.semana_desde, segundosCelda: fila.segundos[dia]
    });
  }
  intensidad(fila: TicketsOcupabilidadFila, periodo: string): number {
    if (this.fuera(periodo) || fila.segundos_totales <= 0) return 0;
    return Math.min(1, Math.max(0, (fila.segundos[periodo] ?? 0) / fila.segundos_totales));
  }
  iconoOrden(col: string): string { return this.orden !== col ? '↕' : this.ascendente ? '↑' : '↓'; }
  fechaCorta(fecha: string): string { const [a, m, d] = fecha.split('-'); return `${d}/${m}/${a}`; }
  ordenar(col: string): void {
    this.ascendente = this.orden === col
      ? !this.ascendente
      : col === 'nombre';

    this.orden = col;
    this.aplicarFiltroLocal();
  }
}


