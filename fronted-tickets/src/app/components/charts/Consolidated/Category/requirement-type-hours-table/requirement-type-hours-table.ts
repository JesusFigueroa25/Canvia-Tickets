import { Component, EventEmitter, Input, Output } from '@angular/core';
import { RequirementOcupabilidadHorasTipoOut } from '../../../../../models/requirement-consolidated';

@Component({
  selector: 'app-requirement-type-hours-table', standalone: false,
  styleUrl: './requirement-type-hours-table.css', templateUrl: './requirement-type-hours-table.html',
})
export class RequirementTypeHoursTable {
  @Input() darkMode = false;
  @Input() datos: RequirementOcupabilidadHorasTipoOut | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Output() reintentar = new EventEmitter<void>();
  mostrarRevision = false;
}

