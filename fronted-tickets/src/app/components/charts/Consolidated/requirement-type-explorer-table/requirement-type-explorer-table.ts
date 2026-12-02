
import {
  AfterViewInit,
  Component,
  EventEmitter,
  Input,
  OnChanges,
  Output,
  SimpleChanges,
  ViewChild
} from '@angular/core';

import { MatPaginator } from '@angular/material/paginator';
import { MatSort } from '@angular/material/sort';
import { MatTableDataSource } from '@angular/material/table';

import { RequirementConsolidatedTipoItem } from '../../../../models/requirement-consolidated';

@Component({
  selector: 'app-requirement-type-explorer-table',
  standalone: false,
  templateUrl: './requirement-type-explorer-table.html',
  styleUrl: './requirement-type-explorer-table.css'
})
export class RequirementTypeExplorerTable
  implements OnChanges, AfterViewInit {

  @Input() datos: RequirementConsolidatedTipoItem[] = [];
  @Input() tiposSeleccionados: string[] = [];
  @Input() cargando = false;
  @Input() error: string | null = null;

  @Output() tiposChange = new EventEmitter<string[]>();

  // Pantalla completa
  @Input() pantallaCompletaActiva = false;
  @Output() pantallaCompletaSolicitada = new EventEmitter<void>();

  busqueda = '';

  displayedColumns: string[] = [
    'seleccion',
    'tipo_requerimiento',
    'cantidad'
  ];

  dataSource = new MatTableDataSource<RequirementConsolidatedTipoItem>([]);

  @ViewChild(MatPaginator) paginator!: MatPaginator;
  @ViewChild(MatSort) sort!: MatSort;

  constructor() {
    this.dataSource.filterPredicate = (data, filter) => {
      return this.normalizar(data.tipo_requerimiento)
        .includes(this.normalizar(filter));
    };
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['datos']) {
      this.dataSource.data = [...this.datos];
    }
  }

  ngAfterViewInit(): void {
    this.dataSource.paginator = this.paginator;
    this.dataSource.sort = this.sort;
  }

  private normalizar(valor: string): string {
    return valor
      .trim()
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '');
  }

  aplicarBusqueda(event: Event): void {
    this.busqueda = (event.target as HTMLInputElement).value;
    this.dataSource.filter = this.busqueda.trim();

    this.paginator?.firstPage();
  }

  limpiarBusqueda(): void {
    this.busqueda = '';
    this.dataSource.filter = '';

    this.paginator?.firstPage();
  }

  estaSeleccionado(tipo: string): boolean {
    return this.tiposSeleccionados.includes(tipo);
  }

  alternarTipo(tipo: string): void {
    if (this.cargando || this.error) {
      return;
    }

    const seleccion = this.estaSeleccionado(tipo)
      ? this.tiposSeleccionados.filter(item => item !== tipo)
      : [...this.tiposSeleccionados, tipo];

    this.tiposChange.emit(seleccion);
  }

  limpiarSeleccion(): void {
    this.tiposChange.emit([]);
  }

  get totalTipos(): number {
    return this.dataSource.data.length;
  }

  get totalTiposVisibles(): number {
    return this.dataSource.filteredData.length;
  }

  get totalTicketsVisibles(): number {
    return this.dataSource.filteredData.reduce(
      (total, item) => total + item.cantidad,
      0
    );
  }
}
