import { Component, Input, OnChanges } from '@angular/core';
import { nombreDia, nombreMes, numero, entero } from '../ocupability.utils';
import { formatearTiempo } from '../../../../utils/formatear-tiempo';
import { OcupabilityReportData, anchoReporte, colorHora, diasReferencia, dentro, fechaCorta, sumarDias } from './ocupability-report.utils';

@Component({
  selector: 'app-ocupability-report',
  standalone: false,
  templateUrl: './ocupability-report.html',
  styleUrl: './ocupability-report.css'
})
export class OcupabilityReport implements OnChanges {
  @Input() datos!: OcupabilityReportData;
  readonly numero = numero;
  readonly entero = entero;
  readonly formatearTiempo = formatearTiempo;
  readonly fechaCorta = fechaCorta;
  ancho = 1400;
  periodo = '';
  dias: Record<string, number> = {};
  ngOnChanges(): void {
    if (!this.datos) return;
    const d = this.datos;
    this.ancho = anchoReporte(d.tabla.columnas.length);
    this.dias = Object.fromEntries(d.tabla.columnas.map(c => [c, diasReferencia(c, d)]));
    const semana = d.tabla.semana_desde;
    this.periodo = d.consulta.granularidad === 'semanal' && semana
      ? `Semanal · ${fechaCorta(semana)} – ${fechaCorta(sumarDias(semana, 6))}`
      : `Mensual · ${d.filtros.periodo ? nombreMes(d.filtros.periodo) : this.rangoGlobal}`;
  }
  get rangoGlobal(): string {
    return `${fechaCorta(this.datos.filtros.desde ?? 'Inicio')} – ${fechaCorta(this.datos.filtros.hasta ?? 'Fin')}`;
  }
  etiqueta(c: string): string {
    return this.datos.consulta.granularidad === 'semanal' ? nombreDia(c) : nombreMes(c);
  }
  fuera(c: string): boolean {
    return this.datos.consulta.granularidad === 'semanal' && !dentro(c, this.datos);
  }
  clase(horas: number, c: string): string {
    return this.fuera(c) ? 'sin-datos' : colorHora(horas, this.dias[c] ?? 0);
  }
  celda(horas: number, c: string): string {
    return this.fuera(c) || horas === 0 ? '—' : numero(horas);
  }
}
