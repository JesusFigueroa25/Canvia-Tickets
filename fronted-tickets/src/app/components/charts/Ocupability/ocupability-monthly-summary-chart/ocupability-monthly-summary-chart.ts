import { withCanviaChartTheme } from '../../chart-theme';
import { Component, Input, Output, EventEmitter, OnChanges, SimpleChanges } from '@angular/core';
import { ChartData, ChartOptions } from 'chart.js';
import ChartDataLabels from 'chartjs-plugin-datalabels';
import { nombreMes, entero } from '../ocupability.utils';
import { auroraSoftChart } from '../../aurora-soft-chart';
import { TicketsReportTimesVolumenItem } from '../../../../models/tickets-report-times';
import { formatearTiempo } from '../../../../utils/formatear-tiempo';
@Component({ selector: 'app-ocupability-monthly-summary-chart', standalone: false, templateUrl: './ocupability-monthly-summary-chart.html', styleUrl: './ocupability-monthly-summary-chart.css' })
export class OcupabilityMonthlySummaryChart implements OnChanges {
  @Input() datos: TicketsReportTimesVolumenItem[] | null = null;
  @Input() cargando = false; @Input() error: string | null = null; @Input() mesActivo = '';
  @Output() mesSeleccionado = new EventEmitter<string>(); @Output() reintentar = new EventEmitter<void>();
  readonly nombreMes = nombreMes; readonly chartPlugins = [auroraSoftChart(), ChartDataLabels];
  chartData: ChartData<'bar', number[], string> = { labels: [], datasets: [] };
  private chartOptionsLight: ChartOptions<'bar'> = {
    responsive: true, maintainAspectRatio: false,
    onClick: (_event, elements) => { const hit = elements[0]; if (!hit) return; const item = this.datos?.[hit.index]; if (item) this.mesSeleccionado.emit(item.periodo); },
    interaction: { mode: 'nearest', intersect: true },
    animation: { duration: 250 },
    layout: { padding: { top: 30, right: 12, bottom: 6, left: 8 } },
    scales: {
      x: { grid: { display: false }, border: { display: false }, ticks: { color: '#667085', autoSkip: false, maxRotation: 0, font: { size: 11 } } },
      y: { beginAtZero: true, grace: '15%', title: { display: true, text: 'Tickets', color: '#667085' }, ticks: { precision: 0, color: '#667085', callback: v => entero(Number(v)) }, grid: { color: '#DCE8E2' }, border: { dash: [2, 5], display: false } },
      yHoras: { position: 'right', beginAtZero: true, grace: '15%', title: { display: true, text: 'Horas', color: '#667085' }, grid: { drawOnChartArea: false }, border: { display: false }, ticks: { color: '#667085', callback: v => `${entero(Number(v))} h` } }
    },
    plugins: { legend: { position: 'bottom', onClick: () => { }, labels: { usePointStyle: true, pointStyle: 'circle', color: '#475467', padding: 15, font: { size: 11 } } }, datalabels: { anchor: 'end', align: 'end', color: () => this.darkMode ? '#F1F5F9' : '#344054', offset: 4, clamp: true, clip: false, font: { size: 10 }, display: c => Number(c.dataset.data[c.dataIndex]) > 0, formatter: (v, c) => c.datasetIndex === 0 ? entero(Number(v)) : formatearTiempo(this.datos?.[c.dataIndex]?.segundos_totales ?? 0, Number(v)) }, tooltip: { backgroundColor: '#12372D', titleColor: '#D1FAE5', bodyColor: '#FFFFFF', borderColor: '#326856', borderWidth: 1, cornerRadius: 12, padding: 12, callbacks: { label: c => { const d = this.datos?.[c.dataIndex]; return c.datasetIndex === 0 ? `Tickets: ${entero(Number(c.raw))}` : `Tiempo: ${formatearTiempo(d?.segundos_totales ?? 0, d?.horas_totales ?? 0)}`; } } } }
  };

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

  ngOnChanges(changes?: SimpleChanges): void {
    if (changes && Object.keys(changes).length === 1 && changes['darkMode']) return;
    const d = this.datos ?? [];
    this.chartData = {
      labels: d.map(i => nombreMes(i.periodo)), datasets: [
        { label: 'Tickets', data: d.map(i => i.tickets), backgroundColor: d.map(i => !this.mesActivo || this.mesActivo === i.periodo ? '#FF620F' : '#FFB184'), yAxisID: 'y', borderRadius: 10, borderSkipped: false, maxBarThickness: 44, categoryPercentage: .78, barPercentage: .82 },
        { label: 'Horas', data: d.map(i => i.segundos_totales / 3600), backgroundColor: d.map(i => !this.mesActivo || this.mesActivo === i.periodo ? '#16835B' : '#A8DCC2'), yAxisID: 'yHoras', borderRadius: 10, borderSkipped: false, maxBarThickness: 44, categoryPercentage: .78, barPercentage: .82 }]
    };
  }
}

