import { withCanviaChartTheme } from '../../chart-theme';
import { Component, Input, OnChanges, SimpleChanges } from '@angular/core';
import type { ChartData, ChartOptions, Plugin } from 'chart.js';
import type { TicketsParallelDetailOut } from '../../../../models/tickets-manual-updates';
import {
  barras,
  episodios,
  limitesVista,
  tramos,
  barrasCelda,
  episodiosCelda,
  proyectosCelda,
  tramosCelda,
  type Barra,
  type Episodio,
  type EpisodioCelda,
  type Tramo
} from './parallel-ticket-timeline.utils';

interface Punto { x: [number, number]; y: string; original: Barra; }

@Component({
  selector: 'app-parallel-ticket-timeline-chart',
  standalone: false,
  templateUrl: './parallel-ticket-timeline-chart.html',
  styleUrl: './parallel-ticket-timeline-chart.css'
})
export class ParallelTicketTimelineChart implements OnChanges {
  @Input() datos!: TicketsParallelDetailOut;
  @Input() datosCelda: TicketsParallelDetailOut[] | null = null;

  get modoCelda(): boolean {
    return this.datosCelda !== null;
  }
  episodios: Episodio[] = [];
  indice = 0;
  completo = false;
  maximo = 0;
  duracion = 0;
  duracionMaxima = 0;
  cantidadTickets = 0;
  barrasOriginales: Barra[] = [];
  faltantes: string[] = [];
  incompleto = false;
  recortado = false;
  altoGrafico = 240;
  private segmentos: Tramo[] = [];
  private readonly formato = new Intl.DateTimeFormat('es-PE', { timeZone: 'America/Lima', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' });
  private readonly formatoEje = new Intl.DateTimeFormat('es-PE', { timeZone: 'America/Lima', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' });
  chartData: ChartData<'bar', Punto[], string> = { labels: [], datasets: [] };
  private chartOptionsLight: ChartOptions<'bar'> = {};

  private darkTheme = false;
  chartOptions: ChartOptions<'bar'> = this.chartOptionsLight;

  @Input()
  set darkMode(value: boolean) {
    this.darkTheme = value;
    this.actualizarTema();
  }

  get darkMode(): boolean {
    return this.darkTheme;
  }

  private actualizarTema(): void {
    this.chartOptions = withCanviaChartTheme(this.chartOptionsLight, this.darkTheme);
  }

  readonly chartPlugins: Plugin<'bar'>[] = [{
    id: 'canvia-parallel-timeline-shading',
    beforeDatasetsDraw: chart => {
      const x = chart.scales['x'], area = chart.chartArea;
      if (!x || !area) return;
      const ctx = chart.ctx;
      ctx.save(); ctx.beginPath(); ctx.rect(area.left, area.top, area.width, area.height); ctx.clip();
      for (const s of this.segmentos) {
        const a = x.getPixelForValue(s.inicio), b = x.getPixelForValue(s.fin);
        ctx.fillStyle = s.cantidad === this.maximo ? 'rgba(255,98,15,.18)' : 'rgba(22,131,91,.09)';
        ctx.fillRect(a, area.top, b - a, area.height);
        if (s.cantidad === this.maximo) {
          ctx.strokeStyle = '#FF620F'; ctx.lineWidth = 1; ctx.setLineDash([4, 4]);
          ctx.beginPath(); ctx.moveTo(a, area.top); ctx.lineTo(a, area.bottom); ctx.moveTo(b, area.top); ctx.lineTo(b, area.bottom); ctx.stroke();
          ctx.setLineDash([]);
        }
      }
      ctx.restore();
    }
  }];
  ngOnChanges(changes?: SimpleChanges): void {

    if (
      changes &&
      !changes['datos'] &&
      !changes['datosCelda']
    ) return;

    this.episodios = this.modoCelda
      ? episodiosCelda(this.datosCelda ?? [])
      : this.datos
        ? episodios(this.datos)
        : [];

    this.indice = 0;
    this.completo = false;

    this.actualizar();
  }
  fecha(v: number): string { return this.formato.format(v); }
  tiempo(ms: number): string {
    const s = Math.max(0, Math.round(ms / 1000)), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), r = s % 60;
    return [h ? `${h} h` : '', m ? `${m} min` : '', r || (!h && !m) ? `${r} s` : ''].filter(Boolean).join(' ');
  }
  cambiarEpisodio(evento: Event): void {
    const n = Number((evento.target as HTMLSelectElement).value);
    if (Number.isInteger(n) && n >= 0 && n < this.episodios.length) { this.indice = n; this.completo = false; this.actualizar(); }
  }
  cambiarVista(): void { this.completo = !this.completo; this.actualizar(); }
  private actualizar(): void {
    const ep = this.episodios[this.indice];

    if (!ep) {
      this.chartData = { labels: [], datasets: [] };
      this.segmentos = [];
      return;
    }

    const epCelda = ep as EpisodioCelda;

    this.segmentos = this.modoCelda
      ? tramosCelda(epCelda)
      : tramos(ep);

    this.maximo = this.segmentos.reduce(
      (m, s) => Math.max(m, s.cantidad), 0
    );

    this.duracion = this.segmentos.reduce(
      (n, s) => n + s.fin - s.inicio, 0
    );

    this.duracionMaxima = this.segmentos
      .filter(s => s.cantidad === this.maximo)
      .reduce((n, s) => n + s.fin - s.inicio, 0);

    this.barrasOriginales = this.modoCelda
      ? barrasCelda(epCelda)
      : barras(this.datos, ep);

    let proyectos: Map<string, string>;

    if (this.modoCelda) {

      proyectos = proyectosCelda(epCelda);

    } else {

      const base = this.datos.ticket.ticket_id;

      proyectos = new Map<string, string>([
        [
          base,
          this.datos.ticket.proyecto || 'Sin especificar'
        ]
      ]);

      for (const c of ep.cruces) {
        proyectos.set(
          c.detalle.ticket_relacionado,
          c.detalle.proyecto_relacionado
          || 'Sin especificar'
        );
      }
    }

    const ids = [...proyectos.keys()];

    this.cantidadTickets = ids.length;
    const conEvidencia = new Set(this.barrasOriginales.map(b => b.ticket));
    this.faltantes = ids.filter(id => !conEvidencia.has(id));
    this.incompleto = ep.cruces.some(c => !['Seleccionado', 'Relacionado'].every(rol => (c.detalle.evidencia ?? []).some(e => e.rol === rol && this.barrasOriginales.some(b => b.id === e.report_time_id && b.ticket === e.ticket_origen && b.inicio < c.fin && b.fin > c.inicio))));
    const limites = limitesVista(ep, this.barrasOriginales, this.completo);
    this.recortado = this.barrasOriginales.some(b => b.inicio < limites.inicio || b.fin > limites.fin);
    this.altoGrafico = Math.max(240, ids.length * 48 + 80);
    const puntos: Punto[] = this.barrasOriginales.map(b => ({ x: [b.inicio, b.fin], y: b.ticket, original: b }));
    this.chartData = {
      labels: ids, datasets: [
        { label: 'Ticket seleccionado', data: puntos.filter(p => p.original.base), backgroundColor: '#FF620F', borderRadius: 5, barThickness: 24, grouped: false, borderSkipped: false },
        {
          label: this.modoCelda
            ? 'Tickets de la celda'
            : 'Tickets relacionados', data: puntos.filter(p => !p.original.base), backgroundColor: '#16835B', borderRadius: 5, barThickness: 24, grouped: false, borderSkipped: false
        }
      ]
    };
    this.chartOptionsLight = {
      indexAxis: 'y', responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: 'nearest', intersect: true }, layout: { padding: { top: 8, right: 12 } },
      scales: {
        x: { type: 'linear', min: limites.inicio, max: limites.fin, grid: { color: '#E5E9EE' }, ticks: { maxTicksLimit: 7, callback: v => this.formatoEje.format(Number(v)) } },
        y: { type: 'category', grid: { display: false }, ticks: { autoSkip: false, color: '#344054', callback: v => { const id = ids[Number(v)]; const p = proyectos.get(id) ?? ''; return [id, p.length > 30 ? p.slice(0, 29) + '…' : p]; } } }
      },
      plugins: { legend: { display: false }, tooltip: { displayColors: false, callbacks: { title: items => { const p = items[0]?.raw as Punto | undefined; return p?.original.ticket ?? ''; }, label: item => { const b = (item.raw as Punto).original; return [b.proyecto, `Ticket: ${b.origen} (${b.tipo})`, `Report Time ID: ${b.id}`, `Inicio: ${this.fecha(b.inicio)}`, `Fin: ${this.fecha(b.fin)}`, `Duración original: ${this.tiempo(b.fin - b.inicio)}`]; } } } }
    };
    this.actualizarTema();
  }
}
