
import { AfterViewInit, Component, EventEmitter, Input, OnChanges, Output, SimpleChanges, ViewChild } from '@angular/core';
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
  @Input() darkMode = false;

  @Input() datos: RequirementConsolidatedTipoItem[] = [];
  @Input() tiposSeleccionados: string[] = [];
  @Input() cargando = false;
  @Input() error: string | null = null;

  @Output() tiposChange = new EventEmitter<string[]>();

  // Pantalla completa
  @Input() pantallaCompletaActiva = false;
  @Output() pantallaCompletaSolicitada = new EventEmitter<void>();

  busqueda = '';
  tiposPendientes: string[] = [];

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
    if (Object.keys(changes).length === 1 && changes['darkMode']) return;
    if (changes['datos']) {
      this.dataSource.data = [...this.datos];
    }

    // Sincronizar cuando el padre cambia el filtro aplicado.
    // No sobrescribir selecciones pendientes al actualizar datos.
    if (changes['tiposSeleccionados']) {
      this.tiposPendientes = [...this.tiposSeleccionados];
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

  // Consultar selección pendiente, no aplicada.
  estaSeleccionado(tipo: string): boolean {
    return this.tiposPendientes.includes(tipo);
  }

  // Seleccionar o deseleccionar localmente.
  alternarTipo(tipo: string): void {
    if (this.cargando || this.error) {
      return;
    }

    this.tiposPendientes = this.estaSeleccionado(tipo)
      ? this.tiposPendientes.filter(item => item !== tipo)
      : [...this.tiposPendientes, tipo];
  }

  // Limpiar únicamente la selección pendiente.
  // Limpiar selección y restablecer el dashboard.
  limpiarSeleccion(): void {
    if (this.cargando || this.error) {
      return;
    }

    this.tiposPendientes = [];

    // Limpiar también el buscador y regresar a la primera página.
    this.limpiarBusqueda();

    // Restablecer automáticamente el filtro aplicado.
    if (this.tiposSeleccionados.length > 0) {
      this.tiposChange.emit([]);
    }
  }

  // Detectar diferencias entre lo pendiente y lo aplicado.
  get hayCambiosPendientes(): boolean {
    const aplicados = new Set(this.tiposSeleccionados);
    const pendientes = new Set(this.tiposPendientes);

    return (
      aplicados.size !== pendientes.size ||
      [...pendientes].some(tipo => !aplicados.has(tipo))
    );
  }

  // Único punto desde el cual se aplica el filtro.
  confirmarFiltro(): void {
    if (
      this.cargando ||
      this.error ||
      !this.hayCambiosPendientes
    ) {
      return;
    }

    this.tiposChange.emit([...this.tiposPendientes]);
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

