import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import { RequirementOcupabilidadMensualOut } from '../../../../../models/requirement-consolidated';

type Metrica = 'tickets' | 'horas';
interface FilaMatriz {
  nombre: string;
  mensual: Map<string, number>;
  total: number;
}

@Component({
  selector: 'app-requirement-type-monthly-table',
  standalone: false,
  templateUrl: './requirement-type-monthly-table.html',
  styleUrl: './requirement-type-monthly-table.css'
})
export class RequirementTypeMonthlyTable implements OnChanges {
  @Input() darkMode = false;
  @Input() datos: RequirementOcupabilidadMensualOut | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Output() reintentar = new EventEmitter<void>();

  metrica: Metrica = 'tickets';
  busqueda = '';
  periodos: string[] = [];
  filasVisibles: FilaMatriz[] = [];
  totalesMensuales = new Map<string, number>();
  totalVisible = 0;
  columnaOrden = 'total';
  ordenDescendente = true;
  private readonly formatoTickets = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 0 });
  private readonly formatoHoras = new Intl.NumberFormat('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  ngOnChanges(changes: SimpleChanges): void {
    if (Object.keys(changes).length === 1 && changes['darkMode']) return;
    if (changes['datos']) {
      this.periodos = [...(this.datos?.periodos ?? [])];
      if (this.columnaOrden !== 'nombre' && this.columnaOrden !== 'total' && !this.periodos.includes(this.columnaOrden)) {
        this.columnaOrden = 'total';
        this.ordenDescendente = true;
      }
      this.actualizarMatriz();
    }
  }

  private normalizar(texto: string): string {
    return texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  }

  buscar(evento: Event): void {
    this.busqueda = (evento.target as HTMLInputElement).value;
    this.actualizarMatriz();
  }

  limpiarBusqueda(): void {
    this.busqueda = '';
    this.actualizarMatriz();
  }

  cambiarMetrica(evento: Event): void {
    const valor = (evento.target as HTMLSelectElement).value;
    if (valor !== 'tickets' && valor !== 'horas') return;
    this.metrica = valor;
    this.columnaOrden = 'total';
    this.ordenDescendente = true;
    this.actualizarMatriz();
  }

  ordenar(columna: string): void {
    if (this.columnaOrden === columna) {
      this.ordenDescendente = !this.ordenDescendente;
    } else {
      this.columnaOrden = columna;
      this.ordenDescendente = columna !== 'nombre';
    }
    this.actualizarMatriz();
  }

  indicadorOrden(columna: string): string {
    return this.columnaOrden !== columna ? '↕' : this.ordenDescendente ? '↓' : '↑';
  }

  ariaOrden(columna: string): 'none' | 'ascending' | 'descending' {
    return this.columnaOrden !== columna ? 'none' : this.ordenDescendente ? 'descending' : 'ascending';
  }

  private actualizarMatriz(): void {
    const termino = this.normalizar(this.busqueda);
    const metrica = this.metrica;
    const filas = (this.datos?.tipos ?? [])
      .filter(tipo => this.normalizar(tipo.tipo_requerimiento).includes(termino))
      .map(tipo => ({
        nombre: tipo.tipo_requerimiento,
        mensual: new Map(tipo.mensual.map(mes => [mes.periodo, mes[metrica]])),
        total: metrica === 'tickets' ? tipo.total_tickets : tipo.total_horas
      }));

    filas.sort((a, b) => {
      const nombre = a.nombre.localeCompare(b.nombre, 'es', { sensitivity: 'base' });
      const comparacion = this.columnaOrden === 'nombre' ? nombre :
        this.columnaOrden === 'total' ? a.total - b.total :
        this.obtenerValor(a, this.columnaOrden) - this.obtenerValor(b, this.columnaOrden);
      return (this.ordenDescendente ? -comparacion : comparacion) || nombre;
    });
    this.filasVisibles = filas;
    this.totalesMensuales = new Map(this.periodos.map(periodo => [periodo,
      filas.reduce((total, fila) => total + this.obtenerValor(fila, periodo), 0)]));
    this.totalVisible = filas.reduce((total, fila) => total + fila.total, 0);
  }

  obtenerValor(fila: FilaMatriz, periodo: string): number {
    return fila.mensual.get(periodo) ?? 0;
  }

  intensidad(fila: FilaMatriz, periodo: string): number {
    return fila.total > 0 ? Math.min(1, Math.max(0, this.obtenerValor(fila, periodo) / fila.total)) : 0;
  }

  formatearValor(valor: number): string {
    return this.metrica === 'horas' ? this.formatoHoras.format(valor) : this.formatoTickets.format(valor);
  }

  formatearPeriodo(periodo: string): string {
    const [anio, mes] = periodo.split('-').map(Number);
    const nombres = ['ENE','FEB','MAR','ABR','MAY','JUN','JUL','AGO','SEP','OCT','NOV','DIC'];
    return anio && mes >= 1 && mes <= 12 ? `${nombres[mes - 1]} ${anio}` : periodo;
  }

  identificarFila(_indice: number, fila: FilaMatriz): string { return fila.nombre; }
  identificarPeriodo(_indice: number, periodo: string): string { return periodo; }
}

