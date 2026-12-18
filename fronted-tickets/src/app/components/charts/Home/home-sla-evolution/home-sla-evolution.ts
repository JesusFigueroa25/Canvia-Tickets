import { auroraSoftChart } from '../../aurora-soft-chart';

import { Component, computed, inject, Input, OnChanges, SimpleChanges } from '@angular/core';
import { ChartData, ChartOptions } from 'chart.js';
import { HomeEvolucionSLAItem } from '../../../../models/home';

import { ThemeService } from '../../../../services/theme.service';

@Component({
  selector: 'app-home-sla-evolution',
  standalone: false,
  templateUrl: './home-sla-evolution.html',
  styleUrl: './home-sla-evolution.css'
})
export class HomeSlaEvolution implements OnChanges {
  private readonly themeService = inject(ThemeService);

  readonly auroraChartPlugins = [auroraSoftChart()];

  @Input() datos: HomeEvolucionSLAItem[] = [];

  chartData: ChartData<'line', (number | null)[], string> = {
    labels: [],
    datasets: []
  };

  readonly chartOptions = computed<ChartOptions<'line'>>(() =>
    this.crearOpciones(this.themeService.theme() === 'dark')
  );

  private crearOpciones(oscuro: boolean): ChartOptions<'line'> {
    const textColor = oscuro ? '#94A3B8' : '#667085';
    const legendColor = oscuro ? '#CBD5E1' : '#475467';
    const gridColor = oscuro ? '#354152' : '#DCE8E2';
    const borderColor = oscuro ? '#354152' : 'rgba(0, 0, 0, 0.1)';
    const titleColor = oscuro ? '#94A3B8' : '#666666';

    return {
      responsive: true,
      maintainAspectRatio: false,

      interaction: {
        mode: 'index',
        intersect: false
      },

      plugins: {
        legend: {
          display: true,
          position: 'top',
          align: 'end',
          labels: {
            usePointStyle: true,
            pointStyle: 'circle',
            boxWidth: 8,
            boxHeight: 8,
            padding: 14,
            color: legendColor,
            font: {
              size: 11
            }
          }
        },

        tooltip: {
          animations: { opacity: { duration: 0 }, numbers: { duration: 0 } },
          backgroundColor: '#12372D',
          titleColor: '#D1FAE5',
          bodyColor: '#FFFFFF',
          footerColor: '#D1FAE5',
          borderColor: '#326856',
          borderWidth: 1,
          cornerRadius: 12,
          padding: 12,
          titleSpacing: 4,
          bodySpacing: 5,
          caretSize: 6,
          boxPadding: 5,
          callbacks: {
            label: (context) => {
              if (context.raw == null) {
                return `${context.dataset.label}: Sin datos`;
              }

              const valor = Number(context.raw);

              return (
                `${context.dataset.label}: ` +
                valor.toLocaleString('es-PE', {
                  minimumFractionDigits: 2,
                  maximumFractionDigits: 2
                }) +
                '%'
              );
            }
          }
        }
      },

      scales: {
        x: {
          border: { color: borderColor },
          grid: {
            display: false
          },
          ticks: {
            color: textColor,
            maxRotation: 0,
            autoSkip: true,
            font: {
              size: 11
            }
          }
        },

        y: {
          border: { dash: [2, 5], color: borderColor },
          suggestedMin: 80,
          max: 100,
          title: {
            display: true,
            text: 'Cumplimiento SLA (%)',
            color: titleColor
          },
          ticks: {
            color: textColor,
            callback: (value) => `${value}%`
          },
          grid: {
            color: gridColor
          }
        }
      }
    };
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['datos']) {
      this.actualizarGrafico();
    }
  }

  private actualizarGrafico(): void {
    if (!this.datos.length) {
      this.chartData = {
        labels: [],
        datasets: []
      };
      return;
    }

    const registros = [...this.datos].sort(
      (a, b) =>
        a.anio - b.anio ||
        a.mes - b.mes
    );

    this.chartData = {
      labels: registros.map(
        item => item.periodo
      ),
      datasets: [
        {
          label: 'Incidentes',
          data: registros.map(
            item => item.incidentes
          ),
          borderColor: '#ff620f',
          backgroundColor: '#ff620f',
          pointBackgroundColor: '#ff620f',
          pointBorderColor: '#ffffff',
          pointBorderWidth: 2,
          pointRadius: 4,
          pointHoverRadius: 6,
          borderWidth: 3,
          tension: 0.3,
          fill: false,
          spanGaps: false
        },

        {
          label: 'Requerimientos',
          data: registros.map(
            item => item.requerimientos
          ),
          borderColor: '#16835b',
          backgroundColor: '#16835b',
          pointBackgroundColor: '#16835b',
          pointBorderColor: '#ffffff',
          pointBorderWidth: 2,
          pointRadius: 4,
          pointHoverRadius: 6,
          borderWidth: 3,
          tension: 0.3,
          fill: false,
          spanGaps: false
        }
      ]
    };
  }
}
