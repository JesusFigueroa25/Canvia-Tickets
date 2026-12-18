import { withCanviaChartTheme } from '../../chart-theme';
import { auroraSoftChart } from '../../aurora-soft-chart';

import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import { ChartData, ChartOptions } from 'chart.js';
import ChartDataLabels from 'chartjs-plugin-datalabels';
import { IncidentSLAParetoItem } from '../../../../models/incident-sla';
import { RequirementSLAParetoItem } from '../../../../models/requirement-sla';

@Component({
  selector: 'app-sla-pareto',
  standalone: false,
  templateUrl: './sla-pareto.html',
  styleUrl: './sla-pareto.css'
})
export class SLAPareto implements OnChanges {

  //Inputs
  @Input() datos: (IncidentSLAParetoItem | RequirementSLAParetoItem)[] = [];
  @Input() entidad: 'incidentes' | 'requerimientos' = 'incidentes';
  @Input() titulo = 'Pareto de Tipos de Incidente';
  @Input() descripcion = 'Tipos con mayor volumen y porcentaje acumulado de tickets.';
  @Input() seleccionMultiple = false;
  @Input() tiposSeleccionados: string[] = [];
  @Output() tiposChange = new EventEmitter<string[]>();

  //Variables
  categoriasSeleccionables: (string | null)[] = [];
  readonly chartPlugins = [auroraSoftChart(), ChartDataLabels];
  categoriasCompletas: string[] = [];
  participaciones: number[] = [];

  private readonly colores = [
    '#FF620F',
    '#FFB184',
    '#16835B',
    '#63B891',
    '#D97706',
    '#F4C95D',
    '#12633F',
    '#A8DCC2'
  ];

  //Char
  chartData: ChartData<'bar' | 'line', number[], string> = { labels: [], datasets: [] };
  private chartOptionsLight: ChartOptions<'bar' | 'line'> = this.crearOpciones(false);

  private darkTheme = false;
  chartOptions: ChartOptions<'bar' | 'line'> = this.chartOptionsLight;

  @Input()
  set darkMode(value: boolean) {
    this.darkTheme = value;
    this.actualizarTema();
  }

  get darkMode(): boolean { return this.darkTheme; }

  private actualizarTema(): void {
    this.chartOptions = withCanviaChartTheme(this.chartOptionsLight, this.darkTheme);
  }


  ngOnChanges(changes: SimpleChanges): void {
    if (Object.keys(changes).length === 1 && changes['darkMode']) return;
    if (changes['datos'] || changes['entidad'] || changes['seleccionMultiple'] || changes['tiposSeleccionados']) {
      this.actualizarGrafico();
    }
  }

  // CONFIGURACIÓN DEL GRÁFICO
  private crearOpciones(esRequerimientos: boolean): ChartOptions<'bar' | 'line'> {
    return {
      responsive: true,
      maintainAspectRatio: false,
      interaction: {
        mode: 'index',
        intersect: false
      },

      // CLIC SOBRE UNA BARRA
      onClick: (evento, _elementos, grafico) => {

        // No permitir selección en Requerimientos SLA
        if (!this.seleccionMultiple) {
          return;
        }

        const eventoNativo = evento.native;
        if (!eventoNativo) {
          return;
        }

        //Detecta qué elementos están bajo el cursor
        const elementos = grafico.getElementsAtEventForMode(
          eventoNativo,
          'nearest',
          { intersect: true },
          false
        );

        //Filtra la lista para buscar ÚNICAMENTE si se tocó una barra
        const barra = elementos.find(
          elemento => grafico.data.datasets[elemento.datasetIndex]?.type === 'bar'
        );

        if (!barra) {
          return;
        }

        // Obtener el tipo real - Alto Consumo de CPU
        const tipo = this.categoriasSeleccionables[barra.index];

        // Ignorar "Otros" y categorías sin tipo
        if (!tipo) {
          return;
        }

        // Alternar selección
        const seleccion = new Set(this.tiposSeleccionados);

        if (seleccion.has(tipo)) {
          seleccion.delete(tipo);
        } else {
          seleccion.add(tipo);
        }

        // Comunicar al componente padre
        this.tiposChange.emit([...seleccion]);
      },

      // CAMBIAR CURSOR SOBRE BARRAS SELECCIONABLES
      onHover: (evento, _elementos, grafico) => {

        if (!this.seleccionMultiple) {
          grafico.canvas.style.cursor = 'default';
          return;
        }

        // Obtener el evento nativo
        const eventoNativo = evento.native;

        if (!eventoNativo) {
          grafico.canvas.style.cursor = 'default';
          return;
        }

        // Detectar la barra sobre la que está el cursor
        const elementos = grafico.getElementsAtEventForMode(
          eventoNativo,
          'nearest',
          { intersect: true },
          false
        );

        const barra = elementos.find(
          elemento => grafico.data.datasets[elemento.datasetIndex]?.type === 'bar'
        );

        const tipo = barra ? this.categoriasSeleccionables[barra.index] : null;
        grafico.canvas.style.cursor = tipo ? 'pointer' : 'default';
      },


      plugins: {

        // Cantidades encima de las barras
        datalabels: {

          display: (context) => {
            const valor = Number(
              context.dataset.data[context.dataIndex]
            );
            return context.dataset.type === 'bar' && valor > 0;
          },

          anchor: 'end',
          align: 'end',
          offset: 4,
          color: () => this.darkMode ? '#F1F5F9' : '#544834',

          font: {
            size: 12,
            weight: 'bold'
          },

          formatter: (value: number) => {
            return value.toLocaleString('es-PE');
          }
        },

        // Leyenda solo para incidentes
        legend: {
          display: !esRequerimientos,
          position: 'top',
          align: 'end'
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
            // TÍTULO DEL TOOLTIP
            title: (items) => {
              const indice = items[0]?.dataIndex ?? -1;
              return this.categoriasCompletas[indice] ?? '';
            },

            // INFORMACIÓN DEL TOOLTIP
            label: (context) => {

              const valor = context.parsed.y ?? 0;
              if (context.dataset.label === '% acumulado') {
                return `Acumulado: ${valor.toFixed(2)}%`;
              }

              const cantidad = valor.toLocaleString('es-PE');
              if (esRequerimientos) {
                const participacion = this.participaciones[context.dataIndex] ?? 0;
                return [
                  `Cantidad: ${cantidad}`,
                  `Participación: ${participacion.toFixed(1)}%`
                ];
              }
              return `Tickets: ${cantidad}`;
            },

            // ESTADO DE SELECCIÓN DE LA BARRA
            afterLabel: (context) => {

              // Solo habilitado en Incidentes SLA
              if (!this.seleccionMultiple || context.dataset.type !== 'bar') {
                return '';
              }
              const tipo = this.categoriasSeleccionables[context.dataIndex];

              // Otros no es seleccionable
              if (!tipo) {
                return 'No disponible para filtrar';
              }

              // Mostrar estado del filtro
              return this.tiposSeleccionados.includes(tipo)
                ? 'Seleccionado - clic para quitar'
                : 'Clic para seleccionar';
            }
          }
        }
      },

      // EJES
      scales: {
        x: {
          grid: {
            display: false
          },

          ticks: {
            maxRotation: 35,
            minRotation: 0
          }
        },

        // Eje izquierdo: cantidad
        y: {
          type: 'linear',
          beginAtZero: true,
          grace: '12%',
          position: 'left',

          title: {
            display: true,
            text: esRequerimientos ? 'Cantidad' : 'Tickets'
          },

          ticks: {
            precision: 0
          }
        },

        // Eje derecho: solo incidentes
        y1: {
      border: { dash: [2, 5] },
          type: 'linear',
          display: !esRequerimientos,
          beginAtZero: true,
          min: 0,
          max: 100,
          position: 'right',

          title: {
            display: true,
            text: 'Acumulado'
          },

          ticks: {
            stepSize: 20,
            callback: (value) => {
              return value + '%';
            }
          },

          grid: {
      color: '#DCE8E2',
            drawOnChartArea: false
          }
        }
      }
    };
  }

  // ACTUALIZAR GRÁFICO
  private actualizarGrafico(): void {
    const esRequerimientos = this.entidad === 'requerimientos';
    this.chartOptionsLight = this.crearOpciones(esRequerimientos);
      this.actualizarTema();

    if (!this.datos.length) {
      this.categoriasCompletas = [];
      this.participaciones = [];
      this.categoriasSeleccionables = [];
      this.chartData = {
        labels: [],
        datasets: []
      };
      return;
    }

    let categorias: { nombre: string; tickets: number; porcentaje: number; acumulado: number; }[] = [];

    // REQUERIMIENTOS SLA
    if (esRequerimientos) {
      const requerimientos = this.datos
        .filter((item): item is RequirementSLAParetoItem => 'tipo_requerimiento' in item)
        .sort((a, b) => a.ranking - b.ranking);

      // Respetar la información del backend
      categorias = requerimientos.map(item => ({
        nombre: item.tipo_requerimiento || 'Sin tipo',
        tickets: item.cantidad,
        porcentaje: item.porcentaje,
        acumulado: item.porcentaje_acumulado
      }));

      this.categoriasSeleccionables = requerimientos.map(
        item => item.tipo_requerimiento?.trim() || null
      );

    }
    // INCIDENTES SLA
    else {
      const incidentes = this.datos.filter((item): item is IncidentSLAParetoItem => 'tipo_incidente' in item);

      // Top 10 individual
      const top = incidentes.slice(0, 10);

      // Tipos restantes agrupados
      const restantes = incidentes.slice(10);
      const totalTickets = incidentes.reduce((total, item) => total + item.tickets, 0);
      const ticketsOtros = restantes.reduce((total, item) => total + item.tickets, 0);

      // TIPOS INDIVIDUALES
      const registros = top.map(item => ({
        nombre: item.tipo_incidente || 'Sin tipo',
        tickets: item.tickets,
        tipoSeleccionable: item.tipo_incidente?.trim() || null
      }));

      // AGRUPACIÓN "OTROS"
      if (ticketsOtros > 0) {

        registros.push({
          nombre: 'Otros',
          tickets: ticketsOtros,
          tipoSeleccionable: null
        });

      }

      // GUARDAR LOS TIPOS QUE SÍ SE PUEDEN SELECCIONAR
      this.categoriasSeleccionables = registros.map(
        item => {

          if (
            !item.tipoSeleccionable ||
            item.tipoSeleccionable === 'Otros'
          ) {
            return null;
          }

          return item.tipoSeleccionable;
        }
      );

      // CALCULAR PORCENTAJES Y ACUMULADO
      let acumuladoTickets = 0;

      categorias = registros.map(item => {

        acumuladoTickets += item.tickets;

        return {

          nombre: item.nombre,

          tickets: item.tickets,

          porcentaje: totalTickets > 0
            ? (item.tickets / totalTickets) * 100
            : 0,

          acumulado: totalTickets > 0
            ? Number(
              (
                acumuladoTickets / totalTickets * 100
              ).toFixed(2)
            )
            : 0

        };

      });

    }

    // DATOS PARA EL TOOLTIP
    this.categoriasCompletas = categorias.map(
      item => item.nombre
    );
    this.participaciones = categorias.map(
      item => item.porcentaje
    );


    // COLORES DINÁMICOS DE LAS BARRAS
    const coloresBarras = categorias.map((_, indice) => {

      const colorOriginal = this.colores[indice % this.colores.length];

      // Requerimientos SLA: aplicar paleta Canvia
      if (!this.seleccionMultiple) {
        return colorOriginal;
      }

      const tipo = this.categoriasSeleccionables[indice];

      // Otros y categorías no seleccionables
      if (!tipo) {
        return '#D0D5DD';
      }

      // Sin selección: mostrar paleta completa
      if (this.tiposSeleccionados.length === 0) {
        return colorOriginal;
      }

      // Mantener color original de las categorías seleccionadas
      if (this.tiposSeleccionados.includes(tipo)) {
        return colorOriginal;
      }

      // Atenuar las categorías no seleccionadas
      return '#FFE4D4';

    });

    // COLORES DE LOS BORDES
    const bordesBarras = categorias.map((_, indice) => {

      const colorOriginal = this.colores[indice % this.colores.length];

      if (!this.seleccionMultiple) {
        return colorOriginal;
      }

      const tipo = this.categoriasSeleccionables[indice];

      // Otros
      if (!tipo) {
        return '#98A2B3';
      }

      // Sin selección
      if (this.tiposSeleccionados.length === 0) {
        return colorOriginal;
      }

      // Categorías seleccionadas
      if (this.tiposSeleccionados.includes(tipo)) {
        return colorOriginal;
      }

      // Categorías no seleccionadas
      return '#FFE4D4';

    });


    // DATASET DE BARRAS

    const datasets: ChartData<
      'bar' | 'line',
      number[],
      string
    >['datasets'] = [
        {
          type: 'bar',
          label: esRequerimientos ? 'Cantidad' : 'Tickets',
          data: categorias.map(item => item.tickets),
          backgroundColor: coloresBarras,
          borderColor: bordesBarras,
          borderWidth: 1,
          borderRadius: 8,
          maxBarThickness: 45,
          yAxisID: 'y',
          order: 2
        }
      ];


    // LÍNEA VERDE: SOLO INCIDENTES
    if (!esRequerimientos) {
      datasets.push({
        type: 'line',
        label: '% acumulado',
        data: categorias.map(item => item.acumulado),
        borderColor: '#16835b',
        backgroundColor: '#16835b',
        pointBackgroundColor: '#16835b',
        pointRadius: 3,
        pointHoverRadius: 5,
        borderWidth: 2,
        borderDash: [3, 3],
        tension: 0.25,
        yAxisID: 'y1',
        order: 1
      });
    }

    // ASIGNAR DATOS AL GRÁFICO
    this.chartData = {
      labels: categorias.map(
        item => this.acortarTexto(item.nombre)
      ),
      datasets: datasets
    };
  }


  // ACORTAR ETIQUETAS
  private acortarTexto(texto: string): string {
    const limite = 20;
    if (texto.length <= limite) {
      return texto;
    }
    return texto.substring(0, limite) + '...';
  }

}



