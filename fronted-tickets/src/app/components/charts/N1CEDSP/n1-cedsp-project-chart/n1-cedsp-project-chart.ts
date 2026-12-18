import { withCanviaChartTheme } from '../../chart-theme';
import { auroraSoftChart } from '../../aurora-soft-chart';

import {
  Component,
  Input,
  Output,
  EventEmitter,
  OnChanges,
  SimpleChanges
} from '@angular/core';

import { ChartData, ChartOptions } from 'chart.js';
import ChartDataLabels from 'chartjs-plugin-datalabels';
import { formatearTiempo } from '../../../../utils/formatear-tiempo';

import {
  N1CedspMatrizOut,
  N1CedspMatrizFila
} from '../../../../models/n1-cedsp';

@Component({
  selector: 'app-n1-cedsp-project-chart',
  standalone: false,
  templateUrl: './n1-cedsp-project-chart.html',
  styleUrl: './n1-cedsp-project-chart.css'
})
export class N1CedspProjectChart implements OnChanges {

  @Input() datos: N1CedspMatrizOut | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;

  @Output() reintentar = new EventEmitter<void>();
  readonly limite = 10;
  readonly chartPlugins = [auroraSoftChart(), ChartDataLabels];
  readonly formatearTiempo = formatearTiempo;

  readonly colores = [
    '#FF620F',
    '#FFB184',
    '#16835B',
    '#63B891',
    '#D97706',
    '#F4C95D',
    '#12633F',
    '#A8DCC2',
    '#B54708',
    '#667085'
  ];

  proyectoActivo = '';

  chartData: ChartData<'bar', number[], string> = {
    labels: [],
    datasets: []
  };

  private chartOptionsLight: ChartOptions<'bar'> = {
    responsive: true,
    maintainAspectRatio: false,

    interaction: {
      mode: 'index',
      intersect: false
    },

    animation: {
      duration: 250
    },

    layout: {
      padding: {
        top: 38,
        right: 15,
        bottom: 6,
        left: 8
      }
    },

    plugins: {
      legend: {
        display: true,
        position: 'bottom',
        align: 'start',

        labels: {
          color: '#475467',
          usePointStyle: true,
          pointStyle: 'rectRounded',
          boxWidth: 11,
          boxHeight: 11,
          padding: 15,

          font: {
            size: 11
          }
        }
      },


      datalabels: {
        display: contexto => {
          const valor = Number(
            contexto.dataset.data[contexto.dataIndex] ?? 0
          );
          return valor > 0 ? (this.totalMeses > 12 ? 'auto' : true) : false;
        },

        color: () => this.darkTheme ? '#F1F5F9' : '#344054',
        anchor: 'end',
        align: 'end',
        offset: 4,
        clamp: true,
        clip: false,

        font: {
          size: 11,
          weight: 'bold'
        },

        formatter: (valor: number, contexto) => {
          const horas = Number(valor) || 0;
          if (horas <= 0) return '';

          const serie = this.seriesVisibles[contexto.datasetIndex];
          const periodo = this.datos?.periodos[contexto.dataIndex];
          if (!serie || !periodo) return '';

          return formatearTiempo(this.segundosEnPeriodo(serie, periodo), horas);
        }
      },


      tooltip: {
      animations: { opacity: { duration: 0 }, numbers: { duration: 0 } },
      footerColor: '#D1FAE5',
      borderColor: '#326856',
      borderWidth: 1,
      titleSpacing: 4,
      bodySpacing: 5,
      caretSize: 6,
      boxPadding: 5,
        enabled: true,
        backgroundColor: '#12372D',
        titleColor: '#D1FAE5',
        bodyColor: '#FFFFFF',
        padding: 12,
        cornerRadius: 12,
        displayColors: true,

        callbacks: {
          title: items => {
            const indice = items[0]?.dataIndex ?? -1;
            const periodo = this.datos?.periodos[indice] ?? '';

            return this.nombreMes(periodo);
          },

          label: context => {
            const proyecto = this.seriesVisibles[
              context.datasetIndex
            ];

            const horas = Number(context.parsed.y ?? 0);

            return [
              `Proyecto: ${this.nombreVisibleProyecto(proyecto?.nombre ?? '')}`,
              `Tiempo: ${formatearTiempo(
                proyecto && this.datos?.periodos[context.dataIndex]
                  ? this.segundosEnPeriodo(proyecto, this.datos.periodos[context.dataIndex])
                  : 0, horas
              )}`
            ];
          },

          afterLabel: context => {
            const proyecto = this.seriesVisibles[
              context.datasetIndex
            ];

            if (!proyecto || this.proyectoActivo) {
              return '';
            }

            return `Total del proyecto: ${formatearTiempo(proyecto.total.segundos_totales, proyecto.total.segundos_totales / 3600)}`;
          }
        }
      }
    },

    scales: {
      x: {
        stacked: false,

        grid: {
          display: false
        },

        border: {
          display: false
        },

        ticks: {
          color: '#667085',
          maxRotation: 0,
          autoSkip: false,

          font: {
            size: 11
          }
        }
      },

      y: {
        stacked: false,
        beginAtZero: true,
        grace: '20%',

        grid: {
          color: '#DCE8E2'
        },

        border: {
      dash: [2, 5],
          display: false
        },

        ticks: {
          color: '#667085',

          callback: valor =>
            `${Number(valor).toLocaleString('es-PE')} h`,

          font: {
            size: 11
          }
        },

        title: {
          display: true,
          text: 'Horas registradas',
          color: '#667085',

          font: {
            size: 11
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

  private actualizarTema(): void {
    this.chartOptions = withCanviaChartTheme(this.chartOptionsLight, this.darkTheme);
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['datos']) {
      this.rankingCompleto = [...(this.datos?.filas ?? [])].sort((a,b) => b.total.segundos_totales - a.total.segundos_totales || a.nombre.localeCompare(b.nombre, 'es'));
      const existeProyecto = this.rankingCompleto.some(
        serie => serie.nombre === this.proyectoActivo
      );

      if (this.proyectoActivo && !existeProyecto) {
        this.proyectoActivo = '';
      }
    }

    this.actualizarGrafico();
  }

  rankingCompleto: N1CedspMatrizFila[] = [];

  get seriesVisibles(): N1CedspMatrizFila[] {
    const series = this.rankingCompleto;

    if (!this.proyectoActivo) {
      return series.slice(0, this.limite);
    }

    return series.filter(
      serie => serie.nombre === this.proyectoActivo
    );
  }

  get sinDatos(): boolean {
    return (
      !this.datos ||
      this.datos.periodos.length === 0 ||
      this.seriesVisibles.length === 0 || this.totalSegundosVisibles === 0
    );
  }

  get anchoMinimoGrafico(): number {
    const cantidadMeses = this.datos?.periodos.length ?? 0;
    const cantidadProyectos = this.seriesVisibles.length;

    const anchoPorMes = Math.max(
      180,
      cantidadProyectos * 80 + 70
    );

    return Math.max(
      780,
      Math.min(12000, cantidadMeses * anchoPorMes)
    );
  }

  get totalHorasVisibles(): number {
    return this.seriesVisibles.reduce(
      (total, serie) => total + serie.total.segundos_totales / 3600,
      0
    );
  }

  get totalSegundosVisibles(): number {
    return this.seriesVisibles.reduce(
      (total, serie) => total + serie.total.segundos_totales,
      0
    );
  }

  private segundosEnPeriodo(serie: N1CedspMatrizFila, periodo: string): number {
    return serie.mensual.find(item => item.periodo === periodo)?.segundos_totales ?? 0;
  }

  get totalProyectosVisibles(): number {
    return this.seriesVisibles.length;
  }

  get totalMeses(): number {
    return this.datos?.periodos.length ?? 0;
  }

  get textoPeriodo(): string {
    const periodos = this.datos?.periodos ?? [];

    if (!periodos.length) {
      return 'Sin período';
    }

    const primero = this.nombreMes(periodos[0]);

    const ultimo = this.nombreMes(
      periodos[periodos.length - 1]
    );

    return primero === ultimo
      ? primero
      : `${primero} - ${ultimo}`;
  }

  seleccionarProyecto(evento: Event): void {
    const select = evento.target as HTMLSelectElement;

    this.proyectoActivo = this.rankingCompleto.some(f => f.nombre === select.value) ? select.value : '';
    this.actualizarGrafico();
  }

  private actualizarGrafico(): void {
    const periodos = this.datos?.periodos ?? [];
    // Evitar un canvas físico excesivo en rangos amplios y pantallas de alta densidad.
    const dpr = typeof window === 'undefined' ? 1 : window.devicePixelRatio || 1;
    this.chartOptionsLight = { ...this.chartOptionsLight, devicePixelRatio: Math.min(dpr, 12000 / this.anchoMinimoGrafico) };
    this.actualizarTema();

    const datasets = this.seriesVisibles.map(serie => {
      const indiceOriginal =
        this.rankingCompleto.findIndex(
          item => item.nombre === serie.nombre
        ) ?? 0;

      const indiceColor = Math.max(0, indiceOriginal);

      const color = this.colores[
        indiceColor % this.colores.length
      ];

      const horasPorPeriodo = new Map(
        serie.mensual.map(
          punto => [punto.periodo, punto.segundos_totales / 3600] as const
        )
      );

      return {
        label: this.nombreCortoProyecto(serie.nombre),

        data: periodos.map(
          periodo => horasPorPeriodo.get(periodo) ?? 0
        ),

        backgroundColor: color,
        borderColor: color,
        borderWidth: 0,
        borderRadius: 8,
        borderSkipped: false,

        maxBarThickness: 38,
        categoryPercentage: 0.8,
        barPercentage: 0.85
      };
    });

    this.chartData = {
      labels: periodos.map(
        periodo => this.formatearPeriodo(periodo)
      ),
      datasets
    };
  }

  nombreVisibleProyecto(proyecto: string): string {
    return proyecto.trim();
  }

  nombreCortoProyecto(proyecto: string): string {
    const nombre = this.nombreVisibleProyecto(proyecto);
    const limite = 34;

    return nombre.length > limite
      ? `${nombre.slice(0, limite - 1)}…`
      : nombre;
  }

  formatearPeriodo(periodo: string): string {
    const [anio, mes] = periodo.split('-').map(Number);

    if (!anio || !mes || mes < 1 || mes > 12) {
      return periodo;
    }

    const meses = [
      'ENE', 'FEB', 'MAR', 'ABR',
      'MAY', 'JUN', 'JUL', 'AGO',
      'SEP', 'OCT', 'NOV', 'DIC'
    ];

    return `${meses[mes - 1]} ${anio}`;
  }

  nombreMes(periodo: string): string {
    const [anio, mes] = periodo.split('-').map(Number);

    if (!anio || !mes || mes < 1 || mes > 12) {
      return periodo;
    }

    const nombre = new Intl.DateTimeFormat('es-PE', {
      month: 'long',
      year: 'numeric'
    }).format(new Date(anio, mes - 1, 1));

    return nombre.charAt(0).toUpperCase() + nombre.slice(1);
  }

  formatearHoras(valor: number): string {
    return valor.toLocaleString('es-PE', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    });
  }

  formatearNumero(valor: number): string {
    return valor.toLocaleString('es-PE');
  }
}
