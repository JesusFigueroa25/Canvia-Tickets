import { Component, Input, Output, EventEmitter, OnChanges, SimpleChanges } from '@angular/core';
import { PageEvent } from '@angular/material/paginator';
import { nombreDia, nombreMes, numero } from '../ocupability.utils';
import { OcupabilidadGranularidad, TicketsOcupabilidadConsultaTabla, TicketsOcupabilidadFila, TicketsOcupabilidadFiltros, TicketsOcupabilidadSemana, TicketsOcupabilidadTablaOut } from '../../../../models/tickets-report-times';
import { formatearTiempo } from '../../../../utils/formatear-tiempo';
@Component({ selector: 'app-ocupability-resolver-table', standalone: false, templateUrl: './ocupability-resolver-table.html', styleUrl: './ocupability-resolver-table.css' })
export class OcupabilityResolverTable implements OnChanges {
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
  readonly numero = numero; readonly formatearTiempo = formatearTiempo;
  buscar = ''; orden = 'total'; ascendente = false; filas: TicketsOcupabilidadFila[] = [];
  ngOnChanges(cambios: SimpleChanges): void { if (cambios['consulta']) this.buscar = this.consulta.buscar; if (cambios['datos']) { this.orden = 'total'; this.ascendente = false; this.filas = [...(this.datos?.items ?? [])]; } }
  modo(g: OcupabilidadGranularidad): void { if (g === this.consulta.granularidad) return; this.cambio.emit({ ...this.consulta, granularidad: g, pagina: 1, semana_desde: g === 'semanal' ? this.semanas[this.semanas.length - 1]?.desde : undefined }); }
  semana(s: string): void { this.cambio.emit({ ...this.consulta, semana_desde: s || undefined, pagina: 1 }); }
  buscarAplicar(): void { this.cambio.emit({ ...this.consulta, buscar: this.buscar.trim(), pagina: 1 }); }
  limpiar(): void { this.buscar = ''; this.buscarAplicar(); }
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

  etiqueta(p: string): string { return this.consulta.granularidad === 'semanal' ? nombreDia(p) : nombreMes(p); }
  fuera(p: string): boolean { return this.consulta.granularidad === 'semanal' && ((!!this.filtros.desde && p < this.filtros.desde) || (!!this.filtros.hasta && p > this.filtros.hasta) || (!!this.filtros.periodo && !p.startsWith(this.filtros.periodo))); }
  intensidad(fila: TicketsOcupabilidadFila, periodo: string): number {
    if (this.fuera(periodo) || fila.segundos_totales <= 0) return 0;
    return Math.min(1, Math.max(0, (fila.segundos[periodo] ?? 0) / fila.segundos_totales));
  }
  iconoOrden(col: string): string { return this.orden !== col ? '↕' : this.ascendente ? '↑' : '↓'; }
  fechaCorta(fecha: string): string { const [a, m, d] = fecha.split('-'); return `${d}/${m}/${a}`; }
  ordenar(col: string): void {
    this.ascendente = this.orden === col ? !this.ascendente : col === 'nombre'; this.orden = col; const signo = this.ascendente ? 1 : -1;
    this.filas = [...(this.datos?.items ?? [])].sort((a, b) => signo * (col === 'nombre' ? a.nombre.localeCompare(b.nombre, 'es-PE') : (col === 'total' ? a.segundos_totales - b.segundos_totales : (a.segundos[col] ?? 0) - (b.segundos[col] ?? 0))));
  }
}
