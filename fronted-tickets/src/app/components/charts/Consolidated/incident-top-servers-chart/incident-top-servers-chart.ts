import { withCanviaChartTheme } from '../../chart-theme';
import { auroraSoftChart } from '../../aurora-soft-chart';

import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import { ChartData, ChartOptions } from 'chart.js';
import ChartDataLabels from 'chartjs-plugin-datalabels';
import { IncidentConsolidatedTopServidoresOut, IncidentConsolidatedServidorItem } from '../../../../models/incident-consolidated';

@Component({
  selector: 'app-incident-top-servers-chart',
  standalone: false,
  templateUrl: './incident-top-servers-chart.html',
  styleUrl: './incident-top-servers-chart.css'
})
export class IncidentTopServersChart implements OnChanges {

  @Input() datos: IncidentConsolidatedTopServidoresOut | null = null;

  @Input() cargando = false;
  @Input() error: string | null = null;

  @Input() limite = 5;

  @Output() limiteChange = new EventEmitter<number>();

  readonly chartType: 'bar' = 'bar';
  readonly chartPlugins = [auroraSoftChart(), ChartDataLabels];

  readonly opcionesLimite = [5, 10, 20, 50];

  servidoresVisibles: IncidentConsolidatedServidorItem[] = [];

  alturaGrafico = 350;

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
        right: 55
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

          title: context => {
            const index = context[0]?.dataIndex;

            if (index === undefined) {
              return '';
            }

            return this.servidoresVisibles[index]?.servidor ?? '';
          },

          label: context => {

            const servidor = this.servidoresVisibles[
              context.dataIndex
            ];

            if (!servidor) {
              return '';
            }

            return (
              ` ${servidor.incidentes.toLocaleString('es-PE')} ` +
              `incidentes (${servidor.porcentaje.toFixed(2)}%)`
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

          const servidor = this.servidoresVisibles[
            context.dataIndex
          ];

          return Boolean(
            servidor && servidor.incidentes > 0
          );
        },

        formatter: (_valor, context) => {

          const servidor = this.servidoresVisibles[
            context.dataIndex
          ];

          return servidor
            ? servidor.incidentes.toLocaleString('es-PE')
            : '';
        }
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
            size: 11
          },

          callback: (_valor, index) => {
            const nombre = this.servidoresVisibles[
              index
            ]?.servidor ?? '';

            return nombre.length > 30
              ? nombre.substring(0, 27) + '...'
              : nombre;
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

    this.servidoresVisibles = [
      ...(this.datos?.servidores ?? [])
    ].sort((a, b) =>
      b.incidentes - a.incidentes ||
      a.servidor.localeCompare(b.servidor)
    );

    this.alturaGrafico = Math.max(
      350,
      Math.min(2300, this.servidoresVisibles.length * 45 + 90)
    );

    this.chartData = {
      labels: this.servidoresVisibles.map(
        item => item.servidor
      ),

      datasets: [{
        label: 'Incidentes',

        data: this.servidoresVisibles.map(
          item => item.incidentes
        ),

        backgroundColor: this.servidoresVisibles.map(
          (_item, index) =>
            index === 0 ? '#FF620F' : '#63B891'
        ),

        borderRadius: 8,
        maxBarThickness: 25
      }]
    };
  }


  cambiarLimite(evento: Event): void {

    const elemento = evento.target as HTMLSelectElement;

    const nuevoLimite = Number(elemento.value);

    if (
      !this.opcionesLimite.includes(nuevoLimite) ||
      nuevoLimite === this.limite
    ) {
      return;
    }

    this.limiteChange.emit(nuevoLimite);
  }


  get tieneDatos(): boolean {
    return this.servidoresVisibles.length > 0;
  }

}



