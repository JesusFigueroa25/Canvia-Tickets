import { Component, Input, OnChanges } from '@angular/core';
import type { TicketsParallelReportPeriod } from '../../../../models/tickets-manual-updates';
import { etiquetaPeriodo, fechaCorta, horasUnicas, metricaCelda, VistaMatrizParalela } from './parallel-resolver-report.utils';

@Component({
  selector: 'app-parallel-resolver-report',
  standalone: false,
  templateUrl: './parallel-resolver-report.html',
  styleUrl: './parallel-resolver-report.css'
})
export class ParallelResolverReport implements OnChanges {
  @Input() datos!: VistaMatrizParalela;
  @Input() filtros: string[] = [];
  @Input() generado = '';

  readonly fecha = fechaCorta;
  readonly horas = horasUnicas;
  readonly metrica = metricaCelda;

  ancho = 1400;
  anchoNombre = 290;
  anchoTotal = 110;
  anchosPeriodos: number[] = [];
  filtrosVisibles: string[] = [];

  private maximoSegundos = 0;

  ngOnChanges(): void {
    this.filtrosVisibles = this.obtenerFiltrosVisibles();
    this.maximoSegundos = 0;
    this.ancho = 1400;
    this.anchoTotal = 110;
    this.anchosPeriodos = [];

    const d = this.datos;
    if (!d) return;

    this.anchoTotal = this.anchoTexto(
      this.horas(d.total_general.segundos_totales),
      110
    );

    for (const r of d.items) {
      this.anchoTotal = Math.max(
        this.anchoTotal,
        this.anchoTexto(this.horas(r.total.segundos_totales), 110)
      );
    }

    this.anchosPeriodos = d.periodos.map(p => {
      let ancho = Math.max(
        this.anchoTexto(this.periodo(p), 132),
        this.anchoTexto(
          this.horas(this.metrica(d.totales_periodos, p)?.segundos_totales),
          132
        )
      );

      for (const r of d.items) {
        const segundos = this.metrica(r.celdas, p)?.segundos_totales;

        ancho = Math.max(
          ancho,
          this.anchoTexto(this.horas(segundos), 132)
        );

        if (this.tiempoValido(segundos)) {
          this.maximoSegundos = Math.max(this.maximoSegundos, segundos);
        }
      }

      return ancho;
    });

    this.ancho = Math.max(
      1400,
      74 + this.anchoNombre + this.anchoTotal +
      this.anchosPeriodos.reduce((suma, ancho) => suma + ancho, 0)
    );
  }

  periodo(p: TicketsParallelReportPeriod): string {
    const etiqueta = etiquetaPeriodo(p);

    return p.dia_semana
      ? etiqueta.replace(/^(\S+)\s+/, '$1, ').toLocaleLowerCase('es-PE')
      : etiqueta;
  }

  get tituloPeriodo(): string {
    const d = this.datos;

    if (!d) return '';

    const vista = d.vista === 'semanal' ? 'Semanal' : 'Mensual';

    return vista + ' · ' +
      this.fecha(d.periodo_visible_desde) + ' – ' +
      this.fecha(d.periodo_visible_hasta);
  }

  get fechaGeneracion(): string {
    const valor = this.generado.trim();

    const fecha = valor.match(
      /^(\d{1,2})\/(\d{1,2})\/(\d{4}|\d{2})(?=,|\s|$)/
    );

    if (!fecha) return valor || '—';

    const [, dia, mes, anio] = fecha;

    return dia.padStart(2, '0') + '/' +
      mes.padStart(2, '0') + '/' +
      (anio.length === 2 ? '20' + anio : anio);
  }

  tiempoValido(
    segundos: number | null | undefined
  ): segundos is number {
    return typeof segundos === 'number' &&
      Number.isFinite(segundos) &&
      segundos >= 0;
  }

  claseCelda(segundos: number | null | undefined): string {
    if (!this.tiempoValido(segundos)) return 'sin-datos';

    if (segundos === 0 || this.maximoSegundos === 0) {
      return 'cero';
    }

    const nivel = Math.max(
      1,
      Math.min(
        4,
        Math.ceil(4 * Math.sqrt(segundos / this.maximoSegundos))
      )
    );

    return 'intensidad-' + nivel;
  }

  private anchoTexto(texto: string, minimo: number): number {
    return Math.max(minimo, texto.length * 10 + 24);
  }

  private obtenerFiltrosVisibles(): string[] {
    const genericos = new Set([
      'grupo: todos',
      'tipo: todos los tipos',
      'prioridad: todas',
      'motivo: todos',
      'proyectos: todos',
      'resolutor: todos'
    ]);

    return this.filtros
      .map(f => f.trim())
      .filter(f => f &&
        !/^(rango|orden):/i.test(f) &&
        !genericos.has(f.toLocaleLowerCase('es-PE'))
      );
  }
}