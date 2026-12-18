import { withCanviaChartTheme } from '../../chart-theme';
import { Component, Input, Output, EventEmitter, OnChanges } from '@angular/core';
import { ChartData, ChartOptions } from 'chart.js';
import ChartDataLabels from 'chartjs-plugin-datalabels';
import { auroraSoftChart } from '../../aurora-soft-chart';
import { formatearTiempo } from '../../../../utils/formatear-tiempo';
import { N1CedspVolumenItem } from '../../../../models/n1-cedsp';
import { mesN1, numeroN1 } from '../n1-cedsp-chart.utils';

@Component({selector: 'app-n1-cedsp-monthly-summary-chart', standalone: false, templateUrl: './n1-cedsp-monthly-summary-chart.html', styleUrl: './n1-cedsp-monthly-summary-chart.css'})
export class N1CedspMonthlySummaryChart implements OnChanges {
  @Input() datos: N1CedspVolumenItem[] | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Input() mesActivo = '';
  @Output() mesSeleccionado = new EventEmitter<string>();
  @Output() reintentar = new EventEmitter<void>();
  readonly chartPlugins = [auroraSoftChart<'bar'>(), ChartDataLabels];
  readonly numero = numeroN1;
  readonly tiempo = formatearTiempo;
  readonly nombreMes = mesN1;
  get sinDatos(): boolean { return !(this.datos ?? []).some(d => d.acciones > 0); }
  get segundos(): number { return (this.datos ?? []).reduce((s,d) => s + d.segundos_totales, 0); }
  get ticketsMes(): number { return (this.datos ?? []).reduce((s,d) => s + d.tickets, 0); }

  seleccionarMes(periodo: string): void {
    if (this.cargando || this.error || (periodo && !this.datos?.some(d => d.periodo === periodo))) return;
    if (periodo !== this.mesActivo) this.mesSeleccionado.emit(periodo);
  }

  chartData: ChartData<'bar', number[], string> = { labels: [], datasets: [] };
  private readonly chartOptionsLight: ChartOptions<'bar'> = {
    responsive: true, maintainAspectRatio: false,
    interaction: { mode: 'nearest', intersect: true },
    animation: { duration: 250 },
    onClick: (_event, elements) => {
      const item = this.datos?.[elements[0]?.index ?? -1];
      if (item) this.seleccionarMes(item.periodo === this.mesActivo ? '' : item.periodo);
    },
    layout: { padding: { top: 36, right: 14, bottom: 8, left: 8 } },
    scales: {
      x: { grid: { display: false }, border: { display: false }, ticks: { color: '#475467', autoSkip: false, maxRotation: 0, font: { size: 12 } } },
      y: { beginAtZero: true, grace: '20%', title: { display: true, text: 'Tickets', color: '#475467' }, ticks: { precision: 0, color: '#475467', callback: v => numeroN1(Number(v)) }, grid: { color: '#DCE8E2' }, border: { dash: [2,5], display: false } },
      yHoras: { position: 'right', beginAtZero: true, grace: '20%', title: { display: true, text: 'Horas registradas', color: '#475467' }, grid: { drawOnChartArea: false }, border: { display: false }, ticks: { color: '#475467', callback: v => `${numeroN1(Number(v))} h` } },
    },
    plugins: {
      legend: { position: 'bottom', onClick: () => {}, labels: { usePointStyle: true, pointStyle: 'circle', color: '#475467', padding: 18, font: { size: 12 } } },
      datalabels: {
        display: c => Number(c.dataset.data[c.dataIndex]) > 0,
        anchor: 'end', align: 'end', offset: 5, clamp: true, clip: false,
        color: () => this.darkTheme ? '#F1F5F9' : '#101828', font: { size: 12, weight: 'bold' },
        formatter: (v,c) => c.datasetIndex === 0 ? numeroN1(Number(v)) : formatearTiempo(this.datos?.[c.dataIndex]?.segundos_totales ?? 0),
      },
      tooltip: { backgroundColor: '#12372D', titleColor: '#D1FAE5', bodyColor: '#FFFFFF', borderColor: '#326856', borderWidth: 1, cornerRadius: 12, padding: 12,
        mode: 'index', intersect: false,
        callbacks: { label: c => c.datasetIndex === 0 ? `Tickets distintos: ${numeroN1(Number(c.raw))}` : `Tiempo: ${formatearTiempo(this.datos?.[c.dataIndex]?.segundos_totales ?? 0)}` },
      },
    },
  };

  private darkTheme = false;
  chartOptions: ChartOptions<'bar'> = this.chartOptionsLight;

  @Input()
  set darkMode(value: boolean) {
    this.darkTheme = value;
    this.actualizarTema();
  }

  private actualizarTema(): void {
    this.chartOptions = withCanviaChartTheme(this.chartOptionsLight, this.darkTheme);
  }

  ngOnChanges(): void {
    const d = this.datos ?? [];
    this.chartData = { labels: d.map(i => mesN1(i.periodo)), datasets: [
      { type: 'bar', label: 'Tickets distintos', data: d.map(i => i.tickets), backgroundColor: d.map(i => !this.mesActivo || this.mesActivo === i.periodo ? '#FF620F' : '#FFB184'), yAxisID: 'y', borderRadius: 10, borderSkipped: false, maxBarThickness: 44, categoryPercentage: .88, barPercentage: .86 },
      { type: 'bar', label: 'Horas registradas', data: d.map(i => i.segundos_totales / 3600), backgroundColor: d.map(i => !this.mesActivo || this.mesActivo === i.periodo ? '#16835B' : '#A8DCC2'), yAxisID: 'yHoras', borderRadius: 10, borderSkipped: false, maxBarThickness: 44, categoryPercentage: .88, barPercentage: .86 },
    ] };
  }
}
