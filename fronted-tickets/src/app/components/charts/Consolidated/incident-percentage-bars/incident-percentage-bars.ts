import { withCanviaChartTheme } from '../../chart-theme';
import { auroraSoftChart } from '../../aurora-soft-chart';
import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import { ChartData, ChartOptions } from 'chart.js';
import ChartDataLabels from 'chartjs-plugin-datalabels';
import { IncidentConsolidatedIncidentesPorcentajesOut } from '../../../../models/incident-consolidated';

@Component({
  selector: 'app-incident-percentage-bars',
  standalone: false,
  templateUrl: './incident-percentage-bars.html',
  styleUrl: './incident-percentage-bars.css'
})
export class IncidentPercentageBars implements OnChanges {

  @Input() datos: IncidentConsolidatedIncidentesPorcentajesOut | null = null;
  @Input() cargando = false;
  @Input() limite = 20;
  @Output() limiteChange = new EventEmitter<number>();

  readonly chartPlugins = [auroraSoftChart(), ChartDataLabels];
  readonly chartType: 'bar' = 'bar';
  readonly opcionesLimite = [10, 20, 30, 50];

  // Paleta oficial utilizada en el gráfico de resolutores de CANVIA.
  private readonly coloresBarras = [
    '#FF620F', '#16835B', '#D97706', '#12633F',
    '#FFB184', '#63B891', '#F4C95D', '#A8DCC2'
  ];

  alturaGrafico = 360;

  ngOnChanges(changes: SimpleChanges): void {
    if (Object.keys(changes).length === 1 && changes['darkMode']) return;
    if (changes['datos']) {
      this.actualizarGrafico();
    }
  }

  chartData: ChartData<'bar'> = {
    labels: [],
    datasets: []
  };

  private chartOptionsLight: ChartOptions<'bar'> = {
    indexAxis: 'y',
    responsive: true,
    maintainAspectRatio: false,
    layout: {
      padding: {
        top: 12,
        right: 56,
        bottom: 8,
        left: 4
      }
    },

    interaction: {
      mode: 'nearest',
      intersect: false
    },

    scales: {
      x: {
        beginAtZero: true,
        grace: '12%',
        border: {
      dash: [2, 5],
          display: false
        },

        grid: {
          color: '#E5E9EE'
        },

        ticks: {
          color: '#667085',
          font: { size: 11 },
          precision: 0,
          maxTicksLimit: 7
        },

        title: {
          display: true,
          text: 'Número de incidentes',
          color: '#667085',
          font: { size: 11, weight: 'normal' }
        }
      },

      y: {
        border: {
          display: false
        },

        grid: {
          display: false
        },

        ticks: {
          color: '#475467',
          font: { size: 11 },
          autoSkip: false,
          padding: 8,
          callback: (valor) => {
            const indice = Number(valor);
            const descripcion = this.datos?.descripciones[indice]?.descripcion ?? '';
            return descripcion.length > 42 ? descripcion.slice(0, 42) + '...' : descripcion;
          }
        }
      }
    },

    plugins: {

      legend: {
        display: false
      },

      tooltip: {
      animations: { opacity: { duration: 0 }, numbers: { duration: 0 } },
      footerColor: '#D1FAE5',
      cornerRadius: 12,
      titleSpacing: 4,
      bodySpacing: 5,
      caretSize: 6,
      boxPadding: 5,
        enabled: true,
        backgroundColor: '#12372D',
        titleColor: '#D1FAE5',
        bodyColor: '#FFFFFF',
        borderColor: '#326856',
        borderWidth: 1,
        padding: 12,
        displayColors: false,

        callbacks: {

          title: (items) => {
            const indice = items[0]?.dataIndex;
            if (indice === undefined) {
              return '';
            }
            const descripcion = this.datos?.descripciones[indice]?.descripcion ?? '';
            return descripcion.match(/.{1,65}/g) ?? [descripcion];
          },

          label: (context) => {
            const item = this.datos?.descripciones[context.dataIndex];
            return `Incidentes: ${(item?.cantidad ?? 0).toLocaleString('es-PE')}`;
          },

          afterLabel: (context) => {
            const item = this.datos?.descripciones[context.dataIndex];
            return `Participación: ${(item?.porcentaje ?? 0).toFixed(2)} %`;
          }
        }
      },

      datalabels: {
        
        labels: {
          
          cantidad: {
            color: () => this.darkMode ? '#F1F5F9' : '#667085',
            anchor: 'end',
            align: 'end',
            offset: 5,
            clamp: true,
            font: {
              size: 11,
              weight: 'bold'
            },
            formatter: (valor: number) => {
              return valor.toLocaleString('es-PE');
            }
          },

          porcentaje: {
            color: (contexto) => {
              const indice = contexto.dataIndex;
              return indice % this.coloresBarras.length < 4 ? '#FFFFFF' : '#344054';
            },
            anchor: 'end',
            align: 'start',
            offset: 5,
            clamp: true,
            font: {
              size: 10,
              weight: 'bold'
            },
            formatter: (_valor, contexto) => {
              const item = this.datos?.descripciones[contexto.dataIndex];
              return item ? `${item.porcentaje.toFixed(2)} %` : '';
            }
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




  private actualizarGrafico(): void {
    const items = this.datos?.descripciones ?? [];
    this.alturaGrafico = Math.max(
      360,
      items.length * 38 + 95
    );

    this.chartData = {
      labels: items.map(item => item.descripcion),
      datasets: [
        {
          label: 'N.º de incidentes',
          data: items.map(item => item.cantidad),
          backgroundColor: items.map((_, indice) => this.coloresBarras[indice % this.coloresBarras.length]),
          borderColor: items.map((_, indice) => this.coloresBarras[indice % this.coloresBarras.length]),
          hoverBackgroundColor: items.map((_, indice) => this.coloresBarras[indice % this.coloresBarras.length]),
          borderWidth: 0,
          borderRadius: 8,
          maxBarThickness: 24,
          barPercentage: 0.78,
          categoryPercentage: 0.9
        }
      ]
    };
  }

  cambiarLimite(valor: number): void {
    if (this.cargando || this.limite === valor) {
      return;
    }
    this.limiteChange.emit(valor);
  }
}

