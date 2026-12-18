import { withCanviaChartTheme } from '../../chart-theme';
import { auroraSoftChart } from '../../aurora-soft-chart';

import {
  Component,
  Input,
  OnChanges, SimpleChanges } from '@angular/core';

import {
  ChartData,
  ChartOptions
} from 'chart.js';

import ChartDataLabels from 'chartjs-plugin-datalabels';

import {
  IncidentConsolidatedDistribucionAjustadaOut
} from '../../../../models/incident-consolidated';


@Component({
  selector: 'app-incident-attribution-comparison',
  standalone: false,
  templateUrl: './incident-attribution-comparison.html',
  styleUrl: './incident-attribution-comparison.css'
})
export class IncidentAttributionComparison implements OnChanges {

  @Input() datos: IncidentConsolidatedDistribucionAjustadaOut | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;

  readonly chartType: 'bar' = 'bar';
  readonly chartPlugins = [auroraSoftChart(), ChartDataLabels];

  chartData: ChartData<'bar', number[], string> = {
    labels: [],
    datasets: []
  };

  private chartOptionsLight: ChartOptions<'bar'> = {
    indexAxis: 'y',
    responsive: true,
    maintainAspectRatio: false,

    animation: {
      duration: 350
    },

    layout: {
      padding: {
        right: 30
      }
    },

    plugins: {
      legend: {
        display: false
      },

      tooltip: {
      animations: { opacity: { duration: 0 }, numbers: { duration: 0 } },
      footerColor: '#D1FAE5',
      borderColor: '#326856',
      borderWidth: 1,
      cornerRadius: 12,
      titleSpacing: 4,
      bodySpacing: 5,
      caretSize: 6,
      boxPadding: 5,
        backgroundColor: '#12372D',
        titleColor: '#D1FAE5',
        bodyColor: '#FFFFFF',
        padding: 12,

        callbacks: {
          label: context => {
            const valor = Number(context.raw ?? 0);

            return (
              ` ${context.dataset.label}: ` +
              valor.toLocaleString('es-PE') +
              ' incidentes'
            );
          }
        }
      },

      datalabels: {
        color: () => this.darkMode ? '#F1F5F9' : '#344054',
        anchor: 'end',
        align: 'end',
        clamp: true,

        font: {
          size: 11,
          weight: 'bold'
        },

        display: context => {
          const valor = Number(
            context.dataset.data[context.dataIndex] ?? 0
          );

          return valor > 0;
        },

        formatter: valor =>
          Number(valor).toLocaleString('es-PE')
      }
    },

    scales: {
      x: {
      border: { dash: [2, 5] },
        beginAtZero: true,

        grid: {
          color: '#DCE8E2'
        },

        ticks: {
          color: '#667085',
          precision: 0
        }
      },

      y: {
        grid: {
          display: false
        },

        ticks: {
          color: '#344054',
          font: {
            size: 12
          }
        }
      }
    }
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
    this.prepararGrafico();
  }


  private prepararGrafico(): void {

    const comparacion = this.datos?.comparacion ?? [];

    this.chartData = {
      labels: comparacion.map(item =>
        item.atribucion === 'Atribuible a Cliente'
          ? 'Cliente'
          : item.atribucion === 'Atribuible a Canvia'
            ? 'Canvia'
            : item.atribucion
      ),

      datasets: [
        {
          label: 'Original',

          data: comparacion.map(
            item => item.tickets_originales
          ),

          backgroundColor: '#FF620F',
          borderRadius: 8,
          maxBarThickness: 28
        },
        {
          label: 'Ajustada',

          data: comparacion.map(
            item => item.tickets_ajustados
          ),

          backgroundColor: '#16835B',
          borderRadius: 8,
          maxBarThickness: 28
        }
      ]
    };
  }


  get tieneDatos(): boolean {
    return Boolean(
      this.datos &&
      this.datos.total_atribuidos_original > 0
    );
  }


  get ajustesPendientes(): boolean {
    return this.datos?.estado_ajuste ===
      'PENDIENTE_REGLAS_APROBADAS';
  }

}



