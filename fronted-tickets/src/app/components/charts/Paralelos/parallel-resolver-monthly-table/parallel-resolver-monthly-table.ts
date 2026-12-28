import { Component, Input, Output, EventEmitter, ElementRef, ViewChild, HostListener } from '@angular/core';
import { TicketsParallelReportPeriod, TicketsParallelReportRow, VistaReporteParalelo } from '../../../../models/tickets-manual-updates';
import { etiquetaPeriodo, fechaCorta, horasUnicas, metricaCelda, VistaMatrizParalela, OpcionesVistaMatrizParalela } from '../parallel-resolver-report/parallel-resolver-report.utils';

@Component({
  selector: 'app-parallel-resolver-monthly-table',
  standalone: false,
  templateUrl: './parallel-resolver-monthly-table.html',
  styleUrl: './parallel-resolver-monthly-table.css'
})
export class ParallelResolverMonthlyTable {
  @Input() datos: VistaMatrizParalela | null = null;
  @Input() opciones: OpcionesVistaMatrizParalela = {};
  @Input() darkMode = false;
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Output() opcionesChange = new EventEmitter<OpcionesVistaMatrizParalela>();
  @Output() celda = new EventEmitter<{ usuarioId: number; periodo: TicketsParallelReportPeriod }>();
  @Output() total = new EventEmitter<number>();
  @Output() reintentar = new EventEmitter<void>();
  @ViewChild('contenedor') contenedor?: ElementRef<HTMLElement>;

  readonly etiquetaPeriodo = etiquetaPeriodo;
  readonly fechaCorta = fechaCorta;
  readonly horas = horasUnicas;
  readonly metrica = metricaCelda;
  readonly tamanos = [5, 10, 25, 50, 100];
  expandido = false;
  errorPantalla = '';

  get semanaSeleccionada(): string | null { return this.datos?.semana ?? this.opciones.semana ?? null; }
  get busqueda(): string { return this.opciones.resolutor_busqueda ?? ''; }
  get pagina(): number { return this.datos?.pagina ?? this.opciones.pagina ?? 1; }
  get tamano(): number { return this.datos?.tamano ?? this.opciones.tamano ?? 25; }
  get paginas(): number { return Math.max(1, Math.ceil((this.datos?.total ?? 0) / this.tamano)); }
  get inicio(): number { return this.datos?.total ? (this.pagina - 1) * this.tamano + 1 : 0; }
  get fin(): number { return this.inicio ? this.inicio + (this.datos?.items.length ?? 0) - 1 : 0; }

  cambiarVista(vista: VistaReporteParalelo): void {
    if (!this.cargando && vista !== this.opciones.vista) this.opcionesChange.emit({ vista, semana: null });
  }

  cambiarSemana(semana: string): void {
    if (!this.cargando && semana !== this.semanaSeleccionada && this.datos?.semanas.some(s => s.lunes === semana)) {
      this.opcionesChange.emit({ semana });
    }
  }

  buscar(valor: string): void {
    if (!this.cargando && valor !== this.busqueda) this.opcionesChange.emit({ resolutor_busqueda: valor });
  }

  limpiar(): void { this.buscar(''); }

  get columnaOrden(): string {
    return this.opciones.periodoOrden || (this.opciones.orden === 'resolutor' ? 'nombre' : 'total');
  }

  get ascendente(): boolean { return this.opciones.direccion === 'asc'; }

  iconoOrden(columna: string): string {
    return this.columnaOrden !== columna ? '↕' : this.ascendente ? '↑' : '↓';
  }

  estadoOrden(columna: string): 'none' | 'ascending' | 'descending' {
    return this.columnaOrden !== columna ? 'none' : this.ascendente ? 'ascending' : 'descending';
  }

  ordenar(columna: string): void {
    if (this.cargando || !this.datos || this.error) return;
    const esPeriodo = columna !== 'nombre' && columna !== 'total';
    if (esPeriodo && !this.datos.periodos.some(p => p.en_rango && p.periodo === columna)) return;

    const ascendente = this.columnaOrden === columna ? !this.ascendente : columna === 'nombre';
    this.opcionesChange.emit({
      orden: columna === 'nombre' ? 'resolutor' : 'segundos',
      periodoOrden: esPeriodo ? columna : null,
      direccion: ascendente ? 'asc' : 'desc',
      pagina: 1
    });
  }

  intensidad(fila: TicketsParallelReportRow, periodo: TicketsParallelReportPeriod): number {
    if (!periodo.en_rango || fila.total.segundos_totales <= 0) return 0;
    const segundos = metricaCelda(fila.celdas, periodo)?.segundos_totales ?? 0;
    return Math.min(1, Math.max(0, segundos / fila.total.segundos_totales));
  }

  etiqueta(periodo: TicketsParallelReportPeriod): string {
    const texto = etiquetaPeriodo(periodo);
    return periodo.dia_semana ? texto.toLocaleLowerCase('es-PE').replace(' ', ', ') : texto;
  }

  cambiarPagina(pagina: number): void {
    if (!this.cargando && pagina >= 1 && pagina <= this.paginas) this.opcionesChange.emit({ pagina });
  }

  cambiarTamano(tamano: string): void {
    if (!this.cargando && this.tamanos.includes(Number(tamano))) this.opcionesChange.emit({ tamano: Number(tamano) });
  }

  @HostListener('document:fullscreenchange')
  sincronizarPantalla(): void {
    this.expandido = document.fullscreenElement === this.contenedor?.nativeElement;
  }

  async pantallaCompleta(): Promise<void> {
    try {
      this.errorPantalla = '';
      if (this.expandido) await document.exitFullscreen();
      else await this.contenedor?.nativeElement.requestFullscreen();
    } catch {
      this.errorPantalla = 'No se pudo activar la pantalla completa.';
    }
  }
}

