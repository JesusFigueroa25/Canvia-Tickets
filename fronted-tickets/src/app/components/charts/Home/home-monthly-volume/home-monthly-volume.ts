import { auroraSoftChart } from '../../aurora-soft-chart';

import { Component, computed, inject, Input, OnChanges, SimpleChanges } from '@angular/core';
import { ChartData, ChartOptions } from 'chart.js';
import { HomeVolumenMensualItem } from '../../../../models/home';

import { ThemeService } from '../../../../services/theme.service';

@Component({
  selector: 'app-home-monthly-volume',
  standalone: false,
  templateUrl: './home-monthly-volume.html',
  styleUrl: './home-monthly-volume.css'
})
export class HomeMonthlyVolume implements OnChanges {
  private readonly themeService = inject(ThemeService);

  readonly auroraChartPlugins = [auroraSoftChart()];


  @Input() datos: HomeVolumenMensualItem[] = [];
  chartData: ChartData<'bar', (number | null)[], string> = { labels: [], datasets: [] };

  readonly chartOptions = computed<ChartOptions<'bar'>>(() =>
    this.crearOpciones(this.themeService.theme() === 'dark')
  );

  private crearOpciones(oscuro: boolean): ChartOptions<'bar'> {
    const textColor = oscuro ? '#94A3B8' : '#667085';
    const legendColor = oscuro ? '#CBD5E1' : '#475467';
    const gridColor = oscuro ? '#354152' : '#DCE8E2';
    const borderColor: string = oscuro ? '#354152' : 'rgba(0, 0, 0, 0.1)';
    const titleColor: string = oscuro ? '#94A3B8' : '#666666';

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
                valor.toLocaleString('es-PE') +
                ' tickets'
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
          beginAtZero: true,
          title: {
            display: true,
            text: 'Tickets',
            color: titleColor
          },
          ticks: {
            color: textColor,
            precision: 0,
            callback: (value) => {
              const numero = Number(value);

              if (numero >= 1000) {
                return (numero / 1000).toFixed(numero >= 10000 ? 0 : 1) + 'k';
              }

              return numero;
            }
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
      (a, b) => a.anio - b.anio || a.mes - b.mes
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
          backgroundColor: '#FFB184',
          borderColor: '#FF620F',
          borderWidth: 1,
          borderRadius: 8,
          borderSkipped: false,
          barPercentage: 0.8,
          categoryPercentage: 0.75,
          maxBarThickness: 34
        },
        {
          label: 'Requerimientos',
          data: registros.map(
            item => item.requerimientos
          ),
          backgroundColor: '#63B891',
          borderColor: '#16835B',
          borderWidth: 1,
          borderRadius: 8,
          borderSkipped: false,
          barPercentage: 0.8,
          categoryPercentage: 0.75,
          maxBarThickness: 34
        },
        {
          label: 'Tareas',
          data: registros.map(
            item => item.tareas
          ),
          backgroundColor: '#F4C95D',
          borderColor: '#D97706',
          borderWidth: 1,
          borderRadius: 8,
          borderSkipped: false,
          barPercentage: 0.8,
          categoryPercentage: 0.75,
          maxBarThickness: 34
        }
      ]
    };




  }
}
