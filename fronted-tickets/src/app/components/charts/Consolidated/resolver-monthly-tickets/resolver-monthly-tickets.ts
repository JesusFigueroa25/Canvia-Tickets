import { valorMensual, valorTotal, duracionExacta } from '../../../../utils/resolutor-metrica';
import { withCanviaChartTheme } from '../../chart-theme';
import { auroraSoftChart } from '../../aurora-soft-chart';

import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import { ChartData, ChartOptions, Plugin } from 'chart.js';
import ChartDataLabels from 'chartjs-plugin-datalabels';
import { ResolutorTicketsPorResolutorOut, ResolutorMetrica } from '../../../../models/resolutor-dashboard';

interface GrupoResolutor {
  nombre: string;
  inicio: number;
  fin: number;
}

interface DetalleBarra {
  nombre: string;
  periodo: string;
  valor: number;
  segundos?: number;
  totalSegundos?: number;
  total: number;
}

@Component({
  selector: 'app-resolver-monthly-tickets',
  standalone: false,
  templateUrl: './resolver-monthly-tickets.html',
  styleUrl: './resolver-monthly-tickets.css'
})
export class ResolverMonthlyTickets implements OnChanges {

  /** Modelo común de los seis dashboards. Conserva compatibilidad estructural con el original. */
  @Input() metrica: ResolutorMetrica = 'tickets';
  @Output() metricaChange = new EventEmitter<ResolutorMetrica>();

  cambiarMetrica(metrica: string): void {
    if (!this.cargando && (metrica === 'tickets' || metrica === 'horas') && metrica !== this.metrica) {
      this.metricaChange.emit(metrica);
    }
  }

  private formato(valor: number): string {
    return this.metrica === 'horas'
      ? valor.toLocaleString('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
      : valor.toLocaleString('es-PE');
  }

  private etiquetaValor(valor: number, segundos?: number): string {
    if (this.metrica === 'tickets') return this.formato(valor) + ' tickets';
    const duracion = duracionExacta(segundos);
    return this.formato(valor) + ' HH' + (duracion ? ' (' + duracion + ')' : '');
  }

  @Input() datos: ResolutorTicketsPorResolutorOut | null = null;
  /** Título y subtítulo configurables por página, con valores originales por defecto. */
  @Input() titulo = 'Número de Tickets por Resolutor';
  @Input() descripcion =
    'Comparación mensual de los resolutores con mayor volumen de incidentes, según su fecha de apertura.';
  @Input() cargando = false;
  @Input() limite = 5;

  // Controlado desde el padre
  @Input() mostrarMesesEnEjeX = false;

  @Output() limiteChange = new EventEmitter<number>();

  readonly chartType: 'bar' = 'bar';
  readonly opcionesLimite = [5, 10, 15, 20];

  //09/11/2026
  private readonly coloresMeses: string[] = [
    '#FF620F',
    '#FFB184',
    '#16835B',
    '#63B891',
    '#D97706',
    '#F4C95D',
    '#12633F',
    '#A8DCC2'
  ];
  //Fin

  anchoGrafico = 600;

  gruposResolutores: GrupoResolutor[] = [];

  private detalleBarras: (DetalleBarra | null)[] = [];

  chartData: ChartData<'bar'> = {
    labels: [],
    datasets: []
  };

  // PLUGIN: NOMBRE CENTRADO POR RESOLUTOR

  private readonly etiquetasResolutoresPlugin: Plugin<'bar'> = {
    id: 'etiquetasResolutores',

    afterDraw: (chart) => {

      if (
        !this.mostrarMesesEnEjeX ||
        this.gruposResolutores.length === 0
      ) {
        return;
      }

      const escalaX = chart.scales['x'];

      if (!escalaX) {
        return;
      }

      const ctx = chart.ctx;

      ctx.save();

      ctx.fillStyle = this.darkMode ? '#CBD5E1' : '#475467';
      ctx.font = '11px Arial';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';

      this.gruposResolutores.forEach(grupo => {

        const xInicio = escalaX.getPixelForValue(
          grupo.inicio
        );

        const xFin = escalaX.getPixelForValue(
          grupo.fin
        );

        const centro = (xInicio + xFin) / 2;

        const lineas = this.dividirEtiqueta(
          grupo.nombre,
          24,
          2
        );

        lineas.forEach((linea, i) => {
          ctx.fillText(
            linea,
            centro,
            escalaX.bottom + 13 + (i * 14)
          );
        });

      });

      ctx.restore();
    }
  };

  readonly chartPlugins = [auroraSoftChart(),
    ChartDataLabels,
  this.etiquetasResolutoresPlugin
  ];

  // CONFIGURACIÓN CHART.JS
  private chartOptionsLight: ChartOptions<'bar'> = {

    indexAxis: 'x',
    responsive: true,
    maintainAspectRatio: false,

    layout: {
      padding: {
        top: 25,
        right: 16,
        bottom: 12,
        left: 8
      }
    },

    interaction: {
      mode: 'index',
      intersect: false
    },

    scales: {

      x: {
        stacked: false,

        border: {
          display: false
        },

        grid: {
          display: false
        },

        ticks: {
          color: '#475467',
          autoSkip: false,
          maxRotation: 0,
          minRotation: 0,
          padding: 12,

          font: {
            size: 10,
            lineHeight: 1.35
          },

          callback: (_value, index) => {

            const etiqueta = this.chartData.labels?.[index];

            if (Array.isArray(etiqueta)) {
              return etiqueta;
            }

            return etiqueta ? String(etiqueta) : '';
          }
        }
      },

      y: {
        stacked: false,
        beginAtZero: true,
        grace: '15%',

        border: {
          dash: [2, 5],
          display: false
        },

        grid: {
          color: '#DCE8E2'
        },

        ticks: {
          color: '#667085',
          precision: 0,
          maxTicksLimit: 7,

          font: {
            size: 11
          }
        },

        title: {
          display: true,
          text: 'Número de tickets',
          color: '#667085',

          font: {
            size: 11,
            weight: 'normal'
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
        mode: 'index',
        intersect: false,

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

            // SIN FILTROS
            if (!this.mostrarMesesEnEjeX) {

              const nombre =
                this.datos?.resolutores[indice]
                  ?.nombre_resolutor ?? '';

              return this.dividirTextoTooltip(
                nombre,
                55
              );
            }

            // CON FILTROS
            const barra = this.detalleBarras[indice];

            if (!barra) {
              return '';
            }

            return this.dividirTextoTooltip(
              barra.nombre,
              55
            );
          },


          label: (context) => {
            const valor = Number(context.parsed.y ?? 0);
            if (this.mostrarMesesEnEjeX) {
              const barra = this.detalleBarras[context.dataIndex];
              return barra ? `${barra.periodo}: ${this.etiquetaValor(valor, barra.segundos)}` : '';
            }
            const periodo = context.dataset.label ?? '';
            const mes = this.datos?.resolutores[context.dataIndex]?.mensual.find(item => item.periodo === periodo);
            return `${periodo}: ${this.etiquetaValor(valor, mes?.segundos)}`;
          },

          footer: (items) => {
            const indice = items[0]?.dataIndex;
            if (indice === undefined) return '';
            const barra = this.detalleBarras[indice];
            const fila = this.datos?.resolutores[indice];
            const total = this.mostrarMesesEnEjeX ? barra?.total ?? 0 : valorTotal(fila, this.metrica);
            const segundos = this.mostrarMesesEnEjeX ? barra?.totalSegundos : fila?.total_segundos;
            return 'Total del resolutor: ' + (this.metrica === 'horas'
              ? this.etiquetaValor(total, segundos) : this.formato(total));
          }
        }
      },

      datalabels: {
        anchor: 'end',
        align: 'end',
        offset: 3,
        clamp: true,
        color: () => this.darkMode ? '#F1F5F9' : '#344054',

        font: {
          size: 10,
          weight: 'bold'
        },

        display: (context) => {

          const valor = context.dataset.data[
            context.dataIndex
          ];

          return (
            typeof valor === 'number' &&
            valor > 0
          );
        },

        formatter: (valor: number | null) => {
          return typeof valor === 'number'
            ? this.formato(valor)
            : '';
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


  // DETECTAR CAMBIOS
  ngOnChanges(changes: SimpleChanges): void {

    if (
      changes['datos'] || changes['metrica'] ||
      changes['mostrarMesesEnEjeX']
    ) {
      this.actualizarGrafico();
    }
  }


  private actualizarGrafico(): void {

    // Actualizar también opciones si el resultado es vacío.
    this.actualizarEspacioInferior();
    const periodos = this.datos?.periodos ?? [];
    const resolutores = this.datos?.resolutores ?? [];

    this.gruposResolutores = [];
    this.detalleBarras = [];

    if (!resolutores.length || !periodos.length) {

      this.anchoGrafico = 600;

      this.chartData = {
        labels: [],
        datasets: []
      };

      return;
    }

    const unSoloMes = periodos.length === 1;

    // ==========================================
    // MODO AGRUPADO POR RESOLUTOR
    // ==========================================

    if (!this.mostrarMesesEnEjeX) {

      const anchoPorResolutor = unSoloMes
        ? 160
        : Math.max(220, periodos.length * 30 + 50);

      this.anchoGrafico = Math.max(
        900,
        resolutores.length * anchoPorResolutor
      );

      this.chartData = {

        labels: resolutores.map(item =>
          this.dividirEtiqueta(
            item.nombre_resolutor || 'Sin especificar',
            22,
            3
          )
        ),

        datasets: periodos.map((periodo, indice) => {

          const color = this.colorPeriodo(indice);

          return {
            label: periodo.periodo,

            data: resolutores.map(resolutor => {

              const mes = resolutor.mensual.find(
                item => item.periodo === periodo.periodo
              );

              return valorMensual(mes, this.metrica);
            }),

            backgroundColor: color,
            borderColor: color,
            hoverBackgroundColor: color,

            borderWidth: 1,
            borderRadius: 8,
            maxBarThickness: unSoloMes ? 70 : 24,
            barPercentage: unSoloMes ? 0.90 : 0.88,
            categoryPercentage: unSoloMes ? 0.72 : 0.78
          };
        })
      };

      return;
    }

    // ==========================================
    // MODO DETALLADO: MESES POR RESOLUTOR
    // ==========================================

    const etiquetas: string[] = [];
    const valores: (number | null)[] = [];
    const colores: string[] = [];

    resolutores.forEach((resolutor, indiceResolutor) => {

      const inicio = etiquetas.length;

      periodos.forEach((periodo, indiceMes) => {

        const registro = resolutor.mensual.find(
          item => item.periodo === periodo.periodo
        );

        const valor = valorMensual(registro, this.metrica);

        etiquetas.push(
          periodo.periodo.replace('-', '/')
        );

        valores.push(valor);

        // IMPORTANTE: asignar color a cada barra.
        colores.push(
          unSoloMes
            ? this.colorPeriodo(indiceResolutor)
            : this.colorPeriodo(indiceMes)
        );

        this.detalleBarras.push({
          nombre: resolutor.nombre_resolutor || 'Sin especificar',
          periodo: periodo.periodo,
          valor,
          segundos: registro?.segundos,
          totalSegundos: resolutor.total_segundos,
          total: valorTotal(resolutor, this.metrica)
        });

      });

      const fin = etiquetas.length - 1;

      this.gruposResolutores.push({
        nombre: resolutor.nombre_resolutor || 'Sin especificar',
        inicio,
        fin
      });

      // Separación visual entre resolutores.
      if (indiceResolutor < resolutores.length - 1) {

        etiquetas.push('');
        valores.push(null);
        colores.push('rgba(0,0,0,0)');

        this.detalleBarras.push(null);
      }

    });

    // Calcular el ancho una sola vez, fuera del forEach.
    const anchoPorMes = unSoloMes ? 160 : 40;

    this.anchoGrafico = Math.max(
      620,
      etiquetas.length * anchoPorMes
    );

    this.chartData = {

      labels: etiquetas,

      datasets: [
        {
          label: this.metrica === 'horas' ? 'Horas (HH)' : 'Tickets',

          data: valores,

          backgroundColor: colores,
          borderColor: colores,
          hoverBackgroundColor: colores,

          borderWidth: 1,
          borderRadius: 8,
          borderSkipped: false,

          maxBarThickness: unSoloMes ? 70 : 28,
          barPercentage: unSoloMes ? 0.90 : 0.95,
          categoryPercentage: unSoloMes ? 0.72 : 0.90
        }
      ]
    };

  }

  // ESPACIO PARA NOMBRES DE RESOLUTORES
  private actualizarEspacioInferior(): void {

    this.chartOptionsLight = {
      ...this.chartOptionsLight,
      scales: {
        ...this.chartOptionsLight.scales,
        y: {
          stacked: false,
          beginAtZero: true,
          grace: '15%',
          border: { dash: [2, 5], display: false },
          grid: { color: '#DCE8E2' },
          ticks: {
            color: '#667085',
            precision: this.metrica === 'horas' ? 2 : 0,
            maxTicksLimit: 7,
            font: { size: 11 },
            ...(this.metrica === 'horas' ? { callback: (value: string | number) => this.formato(Number(value)) } : {})
          },
          title: {
            display: true,
            text: this.metrica === 'horas' ? 'Horas (HH)' : 'Número de tickets',
            color: '#667085',
            font: { size: 11, weight: 'normal' }
          }
        }
      },

      layout: {
        padding: {
          top: 25,
          right: 16,
          left: 8,
          bottom: this.mostrarMesesEnEjeX ? 65 : 12
        }
      }
    };
    this.actualizarTema();
  }

  // DIVIDIR NOMBRE PARA EJE X
  private dividirEtiqueta(
    texto: string,
    maximo = 22,
    maxLineas = 3
  ): string[] {

    const palabras = texto
      .replace(/,/g, ', ')
      .replace(/\s+/g, ' ')
      .trim()
      .split(' ')
      .filter(Boolean);

    const lineas: string[] = [];

    let actual = '';

    for (const palabra of palabras) {

      const siguiente = actual
        ? `${actual} ${palabra}`
        : palabra;

      if (siguiente.length <= maximo) {
        actual = siguiente;
        continue;
      }

      if (actual) {
        lineas.push(actual);
      }

      actual = palabra;

      if (lineas.length >= maxLineas - 1) {
        break;
      }
    }

    if (actual && lineas.length < maxLineas) {
      lineas.push(actual);
    }

    return lineas.length
      ? lineas
      : ['Sin especificar'];
  }

  // TOOLTIP: NOMBRE COMPLETO
  private dividirTextoTooltip(
    texto: string,
    maximo: number
  ): string[] {

    const palabras = texto.trim().split(/\s+/);

    const lineas: string[] = [];
    let actual = '';

    for (const palabra of palabras) {

      const siguiente = actual
        ? `${actual} ${palabra}`
        : palabra;

      if (siguiente.length > maximo && actual) {
        lineas.push(actual);
        actual = palabra;
      } else {
        actual = siguiente;
      }
    }

    if (actual) {
      lineas.push(actual);
    }

    return lineas;
  }

  // SELECTOR TOP
  cambiarLimite(valor: number): void {

    if (this.cargando || this.limite === valor) {
      return;
    }

    this.limiteChange.emit(valor);
  }

  colorPeriodo(indice: number): string {

    return this.coloresMeses[
      indice % this.coloresMeses.length
    ];
  }
}

