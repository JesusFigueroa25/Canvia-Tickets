import { withCanviaChartTheme } from '../../../chart-theme';
import { auroraSoftChart } from '../../../aurora-soft-chart';
import ChartDataLabels from 'chartjs-plugin-datalabels';
import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import { ChartData, ChartOptions } from 'chart.js';
import { RequirementOcupabilidadMensualOut } from '../../../../../models/requirement-consolidated';

@Component({
  selector: 'app-requirement-type-monthly-chart',
  standalone: false,
  styleUrl: './requirement-type-monthly-chart.css',
  templateUrl: './requirement-type-monthly-chart.html',
})
export class RequirementTypeMonthlyChart implements OnChanges {
  @Input() datos: RequirementOcupabilidadMensualOut | null = null;
  @Input() cargando = false;
  @Input() error: string | null = null;
  @Output() reintentar = new EventEmitter<void>();

  readonly chartPlugins = [auroraSoftChart(), ChartDataLabels];

  modo: 'tickets' | 'horas' = 'tickets';
  chartData: ChartData<'bar', number[], string> = { labels: [], datasets: [] };
  private chartOptionsLight: ChartOptions<'bar'> = {};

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

  anchoGrafico = 0;
  paginaTipos = 0;
  readonly tiposPorPagina = 8;
  leyenda: { periodo: string; color: string }[] = [];
  private readonly colores = ['#FF620F', '#FFB184', '#16835B', '#63B891', '#D97706', '#F4C95D', '#12633F', '#A8DCC2', '#4279AD', '#7CA6D0', '#667085', '#9A3412'];
  private readonly formato = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 });

  ngOnChanges(changes?: SimpleChanges): void {
    if (changes && Object.keys(changes).length === 1 && changes['darkMode']) return;
    this.paginaTipos = 0;
    this.reconstruirGrafico();
  }

  get totalPaginasTipos(): number {
    return Math.max(1, Math.ceil((this.datos?.tipos.length ?? 0) / this.tiposPorPagina));
  }

  cambiarPaginaTipos(delta: number): void {
    const pagina = this.paginaTipos + delta;
    if (pagina < 0 || pagina >= this.totalPaginasTipos) return;
    this.paginaTipos = pagina;
    this.reconstruirGrafico();
  }

  cambiarModo(modo: 'tickets' | 'horas'): void {
    if (this.modo === modo) return;
    this.modo = modo;
    this.reconstruirGrafico();
  }

  get tieneActividad(): boolean {
    return !!this.datos && (this.datos.resumen.total_tickets > 0 || this.datos.resumen.total_horas > 0);
  }

  get mesTop(): string {
    const mes = this.modo === 'tickets' ? this.datos?.resumen.mes_top_tickets : this.datos?.resumen.mes_top_horas;
    return mes ? `${this.etiquetaMes(mes.periodo)} · ${this.formato.format(mes[this.modo])}${this.modo === 'horas' ? ' h' : ''}` : '—';
  }

  etiquetaMes(periodo: string): string {
    const [anio, mes] = periodo.split('-');
    const nombres = ['ENE','FEB','MAR','ABR','MAY','JUN','JUL','AGO','SEP','OCT','NOV','DIC'];
    return `${nombres[Number(mes) - 1] ?? mes}-${anio.slice(-2)}`;
  }

  private reconstruirGrafico(): void {
    const periodos = this.datos?.periodos ?? [];
    const tipos = (this.datos?.tipos ?? []).slice(this.paginaTipos * this.tiposPorPagina, (this.paginaTipos + 1) * this.tiposPorPagina);
    const modo = this.modo;
    this.leyenda = periodos.map((periodo, i) => ({ periodo, color: this.colores[i] ?? `hsl(${Math.round(i * 137.508) % 360} 55% 45%)` }));
    const mapas = tipos.map(tipo => new Map(tipo.mensual.map(mes => [mes.periodo, mes[modo]])));
    // Mantener el ancho por grupo del gráfico Top 10, sin cambiar los datos.
    const unSoloMes = periodos.length === 1;
    const anchoPorTipo = unSoloMes ? 160 : Math.max(220, periodos.length * 30 + 50);
    this.anchoGrafico = Math.max(900, tipos.length * anchoPorTipo);
    this.chartData = {
      labels: tipos.map(tipo => tipo.tipo_requerimiento),
      datasets: this.leyenda.map(({ periodo, color }) => ({
        label: this.etiquetaMes(periodo),
        data: mapas.map(mapa => mapa.get(periodo) ?? 0),
        backgroundColor: unSoloMes
          ? tipos.map((_, i) => this.colores[(this.paginaTipos * this.tiposPorPagina + i) % this.colores.length])
          : color,
        borderRadius: 8,
        maxBarThickness: unSoloMes ? 70 : 24,
        categoryPercentage: unSoloMes ? .72 : .78,
        barPercentage: unSoloMes ? .90 : .88,
      })),
    };
    this.chartOptionsLight = {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      layout: { padding: { top: 25 } },
      interaction: { mode: 'index', intersect: false },
      scales: {
        x: {
          stacked: false,
          offset: true,
          grid: { display: false },
          ticks: {
            autoSkip: false,
            maxRotation: 0,
            minRotation: 0,
            font: { size: 10 },
            callback: value => {
              const label = tipos[Number(value)]?.tipo_requerimiento ?? String(value);
              const lineas: string[] = [];
              let linea = '';
              for (const palabra of label.split(' ')) {
                const siguiente = linea ? `${linea} ${palabra}` : palabra;
                if (siguiente.length > 22 && linea) {
                  lineas.push(linea);
                  linea = palabra;
                } else {
                  linea = siguiente;
                }
              }
              if (linea) lineas.push(linea);
              return lineas;
            },
          },
        },
        y: {
          stacked: false,
          beginAtZero: true,
          grace: '12%',
          border: { dash: [2, 5] },
          grid: { color: '#DCE8E2' },
          title: { display: true, text: modo === 'tickets' ? 'Tickets' : 'Horas (h)' },
          ticks: modo === 'tickets' ? { precision: 0 } : {},
        },
      },
      plugins: {
        datalabels: {
          display: contexto => Number(contexto.dataset.data[contexto.dataIndex]) > 0 ? 'auto' : false,
          anchor: 'end',
          align: 'end',
          offset: 3,
          color: () => this.darkMode ? '#F1F5F9' : '#344054',
          font: { size: 10.5, weight: 'bold' },
          formatter: (value: number) => value > 0 ? this.formato.format(value) : '',
        },
        legend: {
          display: periodos.length > 1,
          position: 'top',
          align: 'end',
          labels: { boxWidth: 12, font: { size: 11 } },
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
            title: items => tipos[items[0]?.dataIndex ?? -1]?.tipo_requerimiento ?? '',
            label: contexto => `${contexto.dataset.label}: ${this.formato.format(contexto.parsed.y ?? 0)} ${modo === 'tickets' ? 'tickets' : 'h'}`,
          },
        },
      },
    };
    this.actualizarTema();
  }
}

