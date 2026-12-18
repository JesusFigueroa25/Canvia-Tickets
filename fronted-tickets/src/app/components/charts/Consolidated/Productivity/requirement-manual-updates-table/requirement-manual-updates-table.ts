import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import { PageEvent } from '@angular/material/paginator';
import { RequirementActualizacionesManualesTabla, RequirementActualizacionesManualesItem } from '../../../../../models/requirement-consolidated';

@Component({
  selector: 'app-requirement-manual-updates-table',
  standalone: false,
  templateUrl: './requirement-manual-updates-table.html',
  styleUrl: './requirement-manual-updates-table.css'
})
export class RequirementManualUpdatesTable implements OnChanges {
  @Input() darkMode = false;

  @Input() datos: RequirementActualizacionesManualesTabla | null = null;
  @Input() resolutorSeleccionado: string | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;

  @Output() paginaChange =
    new EventEmitter<{ pagina: number; tamano: number }>();

  @Output() resolutorChange =
    new EventEmitter<string | null>();

  readonly columnas = [
    'resolutor',
    'tickets',
    'proyectos',
    'porcentaje'
  ];

  readonly opcionesPagina = [10, 25, 50, 100];

  textoBusqueda = '';

  ngOnChanges(changes: SimpleChanges): void {
    if (Object.keys(changes).length === 1 && changes['darkMode']) return;
    if (changes['resolutorSeleccionado']) {
      this.textoBusqueda = this.resolutorSeleccionado ?? '';
    }
  }

  // BÚSQUEDA LOCAL
  get filasVisibles(): RequirementActualizacionesManualesItem[] {
    const registros = this.datos?.items ?? [];
    const termino = this.normalizar(this.textoBusqueda);

    if (!termino) {
      return registros;
    }

    return registros.filter(item =>
      this.normalizar(item.resolutor ?? '').includes(termino)
    );
  }

  private normalizar(valor: string): string {
    return valor
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLocaleLowerCase('es-PE')
      .trim();
  }

  actualizarBusqueda(evento: Event): void {
    const elemento = evento.target as HTMLInputElement | null;
    this.textoBusqueda = elemento?.value ?? '';
  }

  limpiarBusqueda(): void {
    this.textoBusqueda = '';
  }

  // PAGINACIÓN
  cambiarPagina(evento: PageEvent): void {
    this.paginaChange.emit({
      pagina: evento.pageIndex + 1,
      tamano: evento.pageSize
    });
  }
}
