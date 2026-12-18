import { withCanviaChartTheme } from '../../chart-theme';
import { auroraSoftChart } from '../../aurora-soft-chart';

import { Component, Input, Output, EventEmitter, OnChanges, SimpleChanges } from '@angular/core';
import { ChartData, ChartOptions } from 'chart.js';
import ChartDataLabels from 'chartjs-plugin-datalabels';
import { formatearTiempo } from '../../../../utils/formatear-tiempo';
import { TicketsOcupabilidadGraficoOut, TicketsReportTimesGraficoSerie } from '../../../../models/tickets-report-times';

@Component({
  selector: 'app-ocupability-resolver-chart',
  standalone: false,
  templateUrl: './ocupability-resolver-chart.html',
  styleUrl: './ocupability-resolver-chart.css'
})
export class OcupabilityResolverChart implements OnChanges {

  @Input() datos: TicketsOcupabilidadGraficoOut | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Output() reintentar = new EventEmitter<void>();

  readonly chartPlugins = [auroraSoftChart(), ChartDataLabels];

  readonly colores = [
    '#FF620F',
    '#FFB184',
    '#16835B',
    '#63B891',
    '#D97706',
    '#F4C95D',
    '#12633F',
    '#A8DCC2',
    '#FF8A42',
    '#667085'
  ];

  // Filtro local: no modifica los filtros del dashboard.
  mesActivo = '';

  busquedaResolutor = '';
  limite = 15;
  cambiarLimite(evento: Event): void { this.limite = Number((evento.target as HTMLSelectElement).value); this.actualizarGrafico(); }

  buscarResolutor(evento: Event): void {
    this.busquedaResolutor =
      (evento.target as HTMLInputElement).value;

    this.actualizarGrafico();
  }

  limpiarBusquedaResolutor(): void {
    this.busquedaResolutor = '';
    this.actualizarGrafico();
  }

  private normalizarResolutor(texto: string): string {
    return texto
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .trim();
  }


  registrosVisibles: TicketsReportTimesGraficoSerie[] = [];
  periodosMostrados: string[] = [];

  alturaGrafico = 420;

  chartData: ChartData<'bar', number[], string> = {
    labels: [],
    datasets: []
  };

  private chartOptionsLight: ChartOptions<'bar'> = {
    responsive: true,
    maintainAspectRatio: false,
    indexAxis: 'y',

    interaction: {
      mode: 'nearest',
      intersect: true
    },

    layout: {
      padding: {
        top: 8,
        right: 55,
        bottom: 4,
        left: 6
      }
    },

    plugins: {
      legend: {
        display: true,
        position: 'bottom',
        onClick: () => { },
        labels: {
          color: '#475467',
          usePointStyle: true,
          pointStyle: 'rectRounded',
          boxWidth: 11,
          padding: 15,
          font: { size: 11 }
        }
      },


      datalabels: {
        display: context => {
          const valor = Number(
            context.dataset.data[context.dataIndex] ?? 0
          );

          if (valor <= 0) {
            return false;
          }

          // Mostrar el total solamente en el último
          // segmento visible de cada barra horizontal.
          const haySegmentosPosteriores =
            context.chart.data.datasets.some((dataset, indice) =>
              indice > context.datasetIndex &&
              context.chart.isDatasetVisible(indice) &&
              Number(dataset.data[context.dataIndex] ?? 0) > 0
            );

          return !haySegmentosPosteriores;
        },

        color: () => this.darkMode ? '#F1F5F9' : '#344054',
        anchor: 'end',
        align: 'end',
        offset: 6,
        clamp: true,
        clip: false,

        font: {
          size: 11,
          weight: 'bold'
        },

        formatter: (_valor: number, context) => {
          const indiceResolutor = context.dataIndex;

          const totalHoras =
            context.chart.data.datasets.reduce(
              (total, dataset, indice) => {
                if (!context.chart.isDatasetVisible(indice)) {
                  return total;
                }

                const horas = Number(
                  dataset.data[indiceResolutor] ?? 0
                );

                return total + horas;
              },
              0
            );

          const registro = this.registrosVisibles[indiceResolutor];
          if (!registro) return '';

          const totalSegundos = this.periodosMostrados.reduce(
            (total, periodo, indice) =>
              total + (context.chart.isDatasetVisible(indice)
                ? this.segundosEnPeriodo(registro, periodo)
                : 0),
            0
          );

          return totalHoras > 0 || totalSegundos > 0
            ? formatearTiempo(totalSegundos, totalHoras)
            : '';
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

        callbacks: {
          title: items => {
            const indice = items[0]?.dataIndex ?? -1;

            return this.registrosVisibles[indice]?.nombre ?? '';
          },

          label: context => {
            const periodo = this.periodosMostrados[
              context.datasetIndex
            ];

            const horas = Number(context.parsed.x ?? 0);

            const registro = this.registrosVisibles[context.dataIndex];
            return `${this.nombreMes(periodo)}: ${formatearTiempo(
              registro ? this.segundosEnPeriodo(registro, periodo) : 0, horas
            )}`;
          },

          afterBody: items => {
            const indice = items[0]?.dataIndex ?? -1;
            const registro = this.registrosVisibles[indice];

            if (!registro || this.mesActivo) {
              return [];
            }

            return [
              `Total del resolutor: ${formatearTiempo(registro.segundos_totales, registro.horas_totales)}`
            ];
          }
        }
      }
    },

    scales: {
      x: {
      border: { dash: [2, 5] },
        stacked: true,
        beginAtZero: true,
        grace: '15%',

        grid: {
          color: '#DCE8E2'
        },

        ticks: {
          color: '#667085',
          callback: valor => `${valor} h`
        },

        title: {
          display: true,
          text: 'Horas registradas',
          color: '#667085',
          font: { size: 11 }
        }
      },

      y: {
        stacked: true,

        grid: {
          display: false
        },

        ticks: {
          autoSkip: false,
          color: '#475467',
          font: { size: 11 }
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


  ngOnChanges(changes: SimpleChanges): void {
    if (Object.keys(changes).length === 1 && changes['darkMode']) return;
    if (changes['datos']) {
      if (
        this.mesActivo &&
        this.datos && !this.datos.periodos.includes(this.mesActivo)
      ) {
        this.mesActivo = '';
      }
    }

    this.actualizarGrafico();
  }

  get sinDatos(): boolean {
    return (
      !this.datos ||
      this.datos.periodos.length === 0 ||
      this.registrosVisibles.length === 0
    );
  }

  get totalHorasMostradas(): number {
    return this.registrosVisibles.reduce(
      (total, registro) => {
        return total + (
          this.mesActivo
            ? this.horasEnPeriodo(registro, this.mesActivo)
            : registro.segundos_totales / 3600
        );
      },
      0
    );
  }

  get totalMeses(): number {
    return this.datos?.periodos.length ?? 0;
  }

  seleccionarMes(evento: Event): void {
    const select = evento.target as HTMLSelectElement;

    this.mesActivo = select.value;
    this.actualizarGrafico();
  }

  private horasEnPeriodo(
    registro: TicketsReportTimesGraficoSerie,
    periodo: string
  ): number {

    return this.segundosEnPeriodo(registro, periodo) / 3600;
  }

  private segundosEnPeriodo(
    registro: TicketsReportTimesGraficoSerie,
    periodo: string
  ): number {
    return registro.mensual.find(
      item => item.periodo === periodo
    )?.segundos ?? 0;
  }

  private actualizarGrafico(): void {
    const series = this.datos?.series ?? [];

    const periodos = this.mesActivo
      ? [this.mesActivo]
      : [...(this.datos?.periodos ?? [])];

    this.periodosMostrados = periodos;

    const termino = this.normalizarResolutor(
      this.busquedaResolutor
    );

    this.registrosVisibles = [...series]
      .filter(registro => {
        const cumpleMes =
          !this.mesActivo ||
          this.horasEnPeriodo(registro, this.mesActivo) > 0;

        const cumpleBusqueda =
          this.normalizarResolutor(registro.nombre)
            .includes(termino);

        return cumpleMes && cumpleBusqueda;
      })
      .sort((a, b) => {

        const horasA = this.mesActivo
          ? this.horasEnPeriodo(a, this.mesActivo)
          : a.segundos_totales / 3600;

        const horasB = this.mesActivo
          ? this.horasEnPeriodo(b, this.mesActivo)
          : b.segundos_totales / 3600;

        return horasB - horasA ||
          a.nombre.localeCompare(b.nombre, 'es');
      }).slice(0, this.limite || undefined);

    this.alturaGrafico = Math.max(
      320,
      this.registrosVisibles.length * 40 + 115
    );

    this.chartData = {
      labels: this.registrosVisibles.map(
        registro => this.acortarNombre(registro.nombre)
      ),

      datasets: periodos.map(periodo => ({
        label: this.nombreMes(periodo),

        data: this.registrosVisibles.map(
          registro => this.horasEnPeriodo(registro, periodo)
        ),

        backgroundColor: this.colores[
          Math.max(0, (this.datos?.periodos ?? []).indexOf(periodo)) % this.colores.length
        ],

        borderRadius: 8,
        borderSkipped: false,
        maxBarThickness: 28,

        barPercentage: 0.78,
        categoryPercentage: 0.82,

        stack: 'horas'
      }))
    };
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

  private acortarNombre(nombre: string): string {
    const limite = 44;

    return nombre.length > limite
      ? `${nombre.slice(0, limite - 1)}…`
      : nombre;
  }
}

