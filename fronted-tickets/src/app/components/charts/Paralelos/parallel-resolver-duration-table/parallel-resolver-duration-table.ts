import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import {
  TicketsParallelResolverDurationItem,
  TicketsParallelResolverDurationPage
} from '../../../../models/tickets-manual-updates';

type ColumnaOrden = 'resolutor' | 'tickets_distintos' | 'coincidencias' |
  'periodos_unicos' | 'segundos_minimo' | 'segundos_maximo' | 'segundos_totales';
type RangoDuracion = { minimoSegundos: number | null; maximoSegundos: number | null };

@Component({
  selector: 'app-parallel-resolver-duration-table',
  standalone: false,
  templateUrl: './parallel-resolver-duration-table.html',
  styleUrl: './parallel-resolver-duration-table.css'
})
export class ParallelResolverDurationTable implements OnChanges {
  @Input() darkMode = false;
  @Input() datos: TicketsParallelResolverDurationPage | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Input() minimoSegundos: number | null = null;
  @Input() maximoSegundos: number | null = null;

  @Output() rangoChange = new EventEmitter<RangoDuracion>();
  @Output() reintentar = new EventEmitter<void>();

  readonly rangos = [
    { id: 'todos', texto: 'Todos los periodos', min: null, max: null },
    { id: 'menos1', texto: 'Menos de 1 minuto', min: 0, max: 59 },
    { id: '1a5', texto: '1 a 5 minutos', min: 60, max: 300 },
    { id: '5a15', texto: 'Más de 5 a 15 minutos', min: 301, max: 900 },
    { id: '15a60', texto: 'Más de 15 a 60 minutos', min: 901, max: 3600 },
    { id: '1a60', texto: '1 minuto a 1 hora', min: 60, max: 3600 },
    { id: 'mas60', texto: 'Más de 1 hora', min: 3601, max: null }
  ] as const;

  readonly tamanosPagina = [10, 25, 50, 100];
  rangoVisual = 'todos';
  busqueda = '';
  pagina = 1;
  tamano = 10;
  columnaOrden: ColumnaOrden = 'segundos_totales';
  descendente = true;
  minimoPersonalizado = '1';
  maximoPersonalizado = '60';
  errorPersonalizado: string | null = null;

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['datos']) this.pagina = 1;
    if (!changes['minimoSegundos'] && !changes['maximoSegundos']) return;
    const preset = this.rangos.find(r => r.min === this.minimoSegundos && r.max === this.maximoSegundos);
    this.rangoVisual = preset?.id ?? 'personalizado';
    if (!preset) {
      this.minimoPersonalizado = this.minimoSegundos === null ? '' : String(this.minimoSegundos / 60);
      this.maximoPersonalizado = this.maximoSegundos === null ? '' : String(this.maximoSegundos / 60);
    }
  }

  cambiarRango(evento: Event): void {
    const id = (evento.target as HTMLSelectElement).value;
    this.rangoVisual = id;
    this.errorPersonalizado = null;
    if (id === 'personalizado') return;
    const rango = this.rangos.find(r => r.id === id);
    if (!rango) return;
    this.pagina = 1;
    this.rangoChange.emit({ minimoSegundos: rango.min, maximoSegundos: rango.max });
  }

  cambiarMinimo(evento: Event): void {
    this.minimoPersonalizado = (evento.target as HTMLInputElement).value;
    this.errorPersonalizado = null;
  }
  cambiarMaximo(evento: Event): void {
    this.maximoPersonalizado = (evento.target as HTMLInputElement).value;
    this.errorPersonalizado = null;
  }
  aplicarPersonalizado(): void {
    if (this.cargando) return;
    const minTexto = this.minimoPersonalizado.trim();
    const maxTexto = this.maximoPersonalizado.trim();
    const min = minTexto === '' ? null : Number(minTexto);
    const max = maxTexto === '' ? null : Number(maxTexto);
    if ((min !== null && (!Number.isInteger(min) || min < 0 || min > 100000)) ||
        (max !== null && (!Number.isInteger(max) || max < 0 || max > 100000)) ||
        (min === null && max === null) ||
        (min !== null && max !== null && min > max)) {
      this.errorPersonalizado = 'Ingresa minutos enteros válidos: mínimo no mayor al máximo (máx. 100 000).';
      return;
    }
    this.errorPersonalizado = null;
    this.pagina = 1;
    this.rangoChange.emit({
      minimoSegundos: min === null ? null : min * 60,
      maximoSegundos: max === null ? null : max * 60
    });
  }

  buscar(evento: Event): void {
    this.busqueda = (evento.target as HTMLInputElement).value;
    this.pagina = 1;
  }
  limpiarBusqueda(): void { this.busqueda = ''; this.pagina = 1; }

  private normalizar(texto: string): string {
    return texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es-PE').trim();
  }

  get filasFiltradas(): TicketsParallelResolverDurationItem[] {
    const busqueda = this.normalizar(this.busqueda);
    const filas = (this.datos?.items ?? []).filter(f => !busqueda ||
      this.normalizar(f.resolutor).includes(busqueda));
    const factor = this.descendente ? -1 : 1;
    return [...filas].sort((a, b) => {
      const campo = this.columnaOrden;
      const valor = campo === 'resolutor'
        ? a.resolutor.localeCompare(b.resolutor, 'es', { sensitivity: 'base' })
        : a[campo] - b[campo];
      return (valor * factor) || a.resolutor.localeCompare(b.resolutor, 'es');
    });
  }
  get totalFilas(): number { return this.filasFiltradas.length; }
  get totalPaginas(): number { return Math.ceil(this.totalFilas / this.tamano); }
  get filasVisibles(): TicketsParallelResolverDurationItem[] {
    const desde = (this.pagina - 1) * this.tamano;
    return this.filasFiltradas.slice(desde, desde + this.tamano);
  }
  get primerRegistro(): number { return this.totalFilas ? (this.pagina - 1) * this.tamano + 1 : 0; }
  get ultimoRegistro(): number { return Math.min(this.totalFilas, this.pagina * this.tamano); }
  get totalResolutores(): number { return this.datos?.total ?? 0; }
  get cantidadCargada(): number { return this.datos?.items.length ?? 0; }
  get hayMasEnServidor(): boolean { return this.totalResolutores > this.cantidadCargada; }
  /** KPIs de todos los resolutores que coinciden con la búsqueda, sin paginar. */
  get totalSegundosFiltrados(): number {
    return this.filasFiltradas.reduce((total, r) => total + r.segundos_totales, 0);
  }
  get resumenRango(): string {
    if (this.minimoSegundos === null && this.maximoSegundos === null) return 'Todos los periodos';
    const minimo = this.minimoSegundos === null ? 'Sin mínimo' : this.duracion(this.minimoSegundos);
    const maximo = this.maximoSegundos === null ? 'Sin máximo' : this.duracion(this.maximoSegundos);
    return `${minimo} – ${maximo}`;
  }

  ordenar(columna: ColumnaOrden): void {
    if (columna === this.columnaOrden) this.descendente = !this.descendente;
    else { this.columnaOrden = columna; this.descendente = columna !== 'resolutor'; }
    this.pagina = 1;
  }
  indicadorOrden(columna: ColumnaOrden): string {
    return columna !== this.columnaOrden ? '↕' : this.descendente ? '↓' : '↑';
  }
  ariaOrden(columna: ColumnaOrden): 'none' | 'ascending' | 'descending' {
    return columna !== this.columnaOrden ? 'none' : this.descendente ? 'descending' : 'ascending';
  }
  cambiarPagina(pagina: number): void {
    if (!this.cargando && pagina >= 1 && pagina <= this.totalPaginas) this.pagina = pagina;
  }
  cambiarTamanoPagina(evento: Event): void {
    const tamano = Number((evento.target as HTMLSelectElement).value);
    if (!this.tamanosPagina.includes(tamano)) return;
    this.tamano = tamano; this.pagina = 1;
  }
  duracion(segundos: number): string {
    const n = Math.max(0, Math.floor(segundos));
    const horas = Math.floor(n / 3600);
    const minutos = Math.floor((n % 3600) / 60);
    const restante = n % 60;
    const bloques: string[] = [];
    if (horas) bloques.push(`${horas.toLocaleString('es-PE')} h`);
    if (minutos || horas) bloques.push(`${minutos} min`);
    bloques.push(`${restante} s`);
    return bloques.join(' ');
  }
  textoFecha(iso: string): string {
    if (!iso) return '—';
    const [fecha, hora = ''] = iso.split('T');
    const partes = fecha.split('-');
    return partes.length === 3 ? `${partes[2]}/${partes[1]}/${partes[0]} ${hora.slice(0, 5)}`.trim() : iso;
  }
  identificarFila(_i: number, fila: TicketsParallelResolverDurationItem): string {
    return fila.resolutor;
  }
}

