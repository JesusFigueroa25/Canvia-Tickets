import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import { RequirementOcupabilidadClientesOut, RequirementOcupabilidadFiltroPam, RequirementOcupabilidadClienteItem } from '../../../../../models/requirement-consolidated';

@Component({
  selector: 'app-requirement-client-hours-table', standalone: false,
  styleUrl: './requirement-client-hours-table.css', templateUrl: './requirement-client-hours-table.html',
})
export class RequirementClientHoursTable implements OnChanges {
  @Input() darkMode = false;
  @Input() datos: RequirementOcupabilidadClientesOut | null = null;
  @Input() proyectoSeleccionado: string | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Input() mostrarFiltroPam = true;
  @Input() filtroPam: RequirementOcupabilidadFiltroPam = 'todos';
  @Output() filtroPamChange = new EventEmitter<RequirementOcupabilidadFiltroPam>();
  @Output() reintentar = new EventEmitter<void>();
  private horasProyecto = new Map<string, Map<string, number>>();
  private horasTotales = new Map<string, number>();

  ngOnChanges(changes?: SimpleChanges): void {
    if (changes && Object.keys(changes).length === 1 && changes['darkMode']) return;
    this.horasProyecto = new Map((this.datos?.items ?? []).map(item => [item.proyecto, new Map(item.tipos.map(tipo => [tipo.tipo_requerimiento, tipo.promedio_horas_mes]))]));
    this.horasTotales = new Map((this.datos?.total_considerado ?? []).map(tipo => [tipo.tipo_requerimiento, tipo.promedio_horas_mes]));
  }

  cambiarPam(valor: string): void {
    if (valor === 'todos' || valor === 'con_pam' || valor === 'sin_pam') this.filtroPamChange.emit(valor);
  }
  horas(item: RequirementOcupabilidadClienteItem, tipo: string): number {
    return this.horasProyecto.get(item.proyecto)?.get(tipo) ?? 0;
  }
  totalTipo(tipo: string): number { return this.horasTotales.get(tipo) ?? 0; }
  get modoIndividual(): boolean {
    return Boolean(this.proyectoSeleccionado?.trim());
  }
  get coberturaElegibles(): number {
    const d = this.datos;
    return d && d.total_horas_elegibles > 0 ? d.resumen.total_horas * 100 / d.total_horas_elegibles : 0;
  }
}
