import type { ResolutorIdentidadHora, ResolutorMetrica } from '../../../models/resolutor-dashboard';
import { identidadDesdeHoras, nombreAsignado, filtrosMetrica, seleccionVisible, opcionesMetrica, avisoIdentidad } from '../../../utils/resolutor-metrica';
import { withCanviaChartTheme } from '../../charts/chart-theme';
import type { ChartOptions } from 'chart.js';
import { ThemeService } from '../../../services/theme.service';
import { filtroGruposResolutores, normalizarGruposResolutores, etiquetaGruposResolutores, filtrosVisualesReporte, filtrosConsultaReporte, claveReporteConGrupos, type SolicitudReporteConGrupos } from '../../../utils/grupos-resolutores';

import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { HttpErrorResponse } from '@angular/common/http';
import { IncidentConsolidatedFilters, IncidentConsolidatedMultiDashboardFilters, IncidentConsolidatedKPI, IncidentConsolidatedVolumenItem, IncidentConsolidatedProyectoItem, IncidentConsolidatedTipoItem, IncidentConsolidatedPrioridadItem, IncidentConsolidatedTopProyectos, IncidentConsolidatedPrioridadMensualItem, IncidentConsolidatedRendimientoOut, IncidentConsolidatedExploradorDescripcionesOut, IncidentConsolidatedDetalleEventosOut, IncidentConsolidatedIncidentesPorcentajesOut, IncidentConsolidatedTopDescripcionProyectoOut, IncidentConsolidatedTopDetallesOut, IncidentConsolidatedTicketsPorResolutorOut, IncidentConsolidatedDetalleEventoItem, IncidentConsolidatedTicketsOut } from '../../../models/incident-consolidated';
import { IncidentConsolidatedService, clasificarErrorReporteIA } from '../../../services/incident-consolidated.service';
import type { IncidentReportIAOut, IncidentReportNarrativeMetadata, IncidentReportR01IAIn, IncidentReportIAFallbackCode } from '../../../models/incident-report-ai';
import {
  IncidentConsolidatedDiagnosticoIAOut,
  IncidentConsolidatedMitigacionIAOut,
  IncidentConsolidatedExplicacionProyectoIA,
  IncidentConsolidatedMultiDashboardFilters as FiltrosSnapshotIA
} from '../../../models/incident-consolidated';
import { Component, OnInit, ChangeDetectorRef, OnDestroy, ElementRef, HostListener, ViewChild, Optional, effect } from '@angular/core';
import { Chart, BarController, BarElement, CategoryScale, LinearScale, Tooltip } from 'chart.js';
import { catchError, defaultIfEmpty, defer, EMPTY, forkJoin, map, Observable, of, Subscription, switchMap, take, throwError, timeout } from 'rxjs';
import { toPng } from 'html-to-image';
import { IncidentMonthlyReportData } from '../../../models/incident-monthly-report';
import { crearReporteMensual, fechaLima, filtrosReporteMensual } from '../../charts/Consolidated/incident-monthly-report/incident-monthly-report.utils';
import { IncidentProjectReportData } from '../../../models/incident-project-report';
import { IncidentProjectMonthlyRenderError, IncidentProjectMonthlyReportData } from '../../../models/incident-project-monthly-report';
import { IncidentRecurringAlertsRenderError, IncidentRecurringAlertsReportData } from '../../../models/incident-recurring-alerts-report';
import { claveReporteAlertas, crearReporteAlertas, filtrosReporteAlertas, filtrosReporteAlertasValidos } from '../../charts/Consolidated/incident-recurring-alerts-report/incident-recurring-alerts-report.utils';
import { claveProyectoMensual, crearReporteProyectoMensual, filtrosReporteProyectoMensual, seleccionProyectoMensualValida } from '../../charts/Consolidated/incident-project-monthly-report/incident-project-monthly-report.utils';
import { claveFiltrosProyectos, crearReporteProyectos, filtrosReporteProyectos, rangoProyectosValido } from '../../charts/Consolidated/incident-project-report/incident-project-report.utils';
import { MAT_DATE_LOCALE, MatDateFormats, provideNativeDateAdapter } from '@angular/material/core';

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip);

const FORMATOS_FECHA: MatDateFormats = {

  parse: {
    dateInput: null
  },

  display: {

    dateInput: {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric'
    },

    monthYearLabel: {
      month: 'short',
      year: 'numeric'
    },

    dateA11yLabel: {
      day: 'numeric',
      month: 'long',
      year: 'numeric'
    },

    monthYearA11yLabel: {
      month: 'long',
      year: 'numeric'
    }
  }
};

@Component({
  selector: 'app-incident-consolidated',
  standalone: false,
  templateUrl: './incident-consolidated.html',
  styleUrl: './incident-consolidated.css',
  providers: [
    {
      provide: MAT_DATE_LOCALE,
      useValue: 'es-PE'
    },
    provideNativeDateAdapter(FORMATOS_FECHA)
  ]
})


export class IncidentConsolidated implements OnInit, OnDestroy {

  // feat/mejoras-analisis-incidentes-gpt
  private readonly grupoResolutorPorDefecto = 'BASE DE DATOS Y EBS';

  get gruposResolutoresSeleccionados(): string[] {
    return normalizarGruposResolutores(this.filtrosForm?.get('grupo_resolutor')?.value);
  }

  get resumenGruposResolutores(): string {
    return etiquetaGruposResolutores(this.gruposResolutoresSeleccionados);
  }

  limpiarSeleccionGruposResolutores(event: MouseEvent): void {
    event.stopPropagation();
    const control = this.filtrosForm.get('grupo_resolutor');
    control?.setValue([]);
    control?.markAsDirty();
    control?.markAsTouched();
  }

  filtrosForm!: FormGroup;
  filtrosActuales: IncidentConsolidatedMultiDashboardFilters = {
    grupo_resolutor: this.grupoResolutorPorDefecto
  };


  opcionesFiltros: IncidentConsolidatedFilters = {
    fecha_min: null,
    fecha_max: null,
    prioridades: [],
    motivos_estado: [],
    motivos_resolucion: [],
    grupos_resolutores: [],
    proyectos: [],
    nombres_resolutores: []
  };

  cargandoFiltros = false;
  kpis: IncidentConsolidatedKPI | null = null;
  cargandoKpis = false;
  errorKpis: string | null = null;
  volumenMensual: IncidentConsolidatedVolumenItem[] = [];
  cargandoVolumenMensual = false;
  proyectos: IncidentConsolidatedProyectoItem[] = [];
  cargandoProyectos = false;
  tipos: IncidentConsolidatedTipoItem[] = [];
  tiposGrafico: { categoria: string; cantidad: number; }[] = [];
  cargandoTipos = false;
  tiposIncidenteSeleccionados: string[] = [];
  prioridades: IncidentConsolidatedPrioridadItem[] = [];
  prioridadesGrafico: { categoria: string; cantidad: number; }[] = [];
  cargandoPrioridades = false;
  topProyectos: IncidentConsolidatedTopProyectos = { periodos: [], proyectos: [] };
  cargandoTopProyectos = false;
  prioridadMensual: IncidentConsolidatedPrioridadMensualItem[] = [];
  cargandoPrioridadMensual = false;
  errorDashboard: string | null = null;
  private solicitudDashboard = 0;
  periodoSeleccionado: string | null = null;

  // FASE 2 — IA se genera solo al pulsar un botón, nunca en las cargas del dashboard.
  diagnosticoIA: IncidentConsolidatedDiagnosticoIAOut | null = null;
  mitigacionIA: IncidentConsolidatedMitigacionIAOut | null = null;
  cargandoDiagnosticoIA = false;
  cargandoMitigacionIA = false;
  errorDiagnosticoIA: string | null = null;
  errorMitigacionIA: string | null = null;
  private solicitudDiagnosticoIA = 0;
  private solicitudMitigacionIA = 0;
  private consultaDiagnosticoIA?: Subscription;
  private consultaMitigacionIA?: Subscription;

  private chartEvolucionIA: Chart<'bar', number[], string> | null = null;
  private chartOptionsLight: ChartOptions<'bar'> = {};

  // El canvas se monta después de recibir los datos; no se usan temporizadores.
  @ViewChild('canvasEvolucionIA')
  set canvasEvolucionIA(referencia: ElementRef<HTMLCanvasElement> | undefined) {
    this.destruirGraficoEvolucionIA();
    if (referencia && this.diagnosticoIA?.evolucion_mensual?.length) {
      this.dibujarGraficoEvolucionIA(referencia.nativeElement);
    }
  }

  private readonly mesesIA = [
    'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
    'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'
  ];

  nombreMesIA(periodo: string, nombre?: string | null): string {
    if (nombre?.trim()) return nombre.trim();
    const partes = /^(\d{4})-(0[1-9]|1[0-2])$/.exec(periodo);
    if (!partes) return periodo;
    return `${this.mesesIA[Number(partes[2]) - 1]} de ${partes[1]}`;
  }

  get advertenciaDiagnosticoVisible(): string | null {
    // Conservar también los avisos de cobertura; son parte de la calidad del análisis.
    return this.diagnosticoIA?.advertencia?.trim() || null;
  }

  /** La auditoría backend puede aprobar la respuesta IA y advertir un foco secundario. */
  get requiereRevisionFocoIA(): boolean {
    return (this.diagnosticoIA?.advertencia ?? '')
      .toLowerCase().includes('se centran en factores secundarios');
  }

  /** El backend adjunta el texto técnico IA al resumen contable; se presenta aparte. */
  interpretacionContableProyectoIA(proyecto: IncidentConsolidatedExplicacionProyectoIA): string {
    const interpretacion = proyecto.interpretacion ?? '';
    const diagnostico = proyecto.diagnostico_tecnico?.trim();
    if (!diagnostico) return interpretacion;
    const sufijo = ` Interpretación técnica: ${diagnostico}`;
    return interpretacion.endsWith(sufijo)
      ? interpretacion.slice(0, -sufijo.length).trim()
      : interpretacion;
  }

  /** Formateo seguro sin conversión de zona horaria para fechas YYYY-MM-DD de FastAPI. */
  fechaCortaIA(fecha: string | null | undefined): string {
    const coincidencia = /^(\d{4})-(\d{2})-(\d{2})$/.exec(fecha ?? '');
    return coincidencia ? `${coincidencia[3]}/${coincidencia[2]}/${coincidencia[1]}` : (fecha || 'No especificado');
  }

  deltaConSignoIA(valor: number | null | undefined): string {
    if (valor === null || valor === undefined || !Number.isFinite(valor)) return '—';
    return `${valor > 0 ? '+' : ''}${valor.toLocaleString('es-PE')}`;
  }

  /** Etiquetas visuales para perfiles CERRADOS del backend, sin inferir otra tecnología. */
  etiquetaPerfilIA(categoria: string | null | undefined): string {
    const etiquetas: Record<string, string> = {
      deadlock_jvm: 'Interbloqueo de hilos JVM',
      bloqueo_jvm: 'Hilos bloqueados en JVM',
      sesiones_largas: 'Sesiones de larga ejecución',
      bloqueos_bd: 'Bloqueos de base de datos',
      capacidad: 'Capacidad y espacio',
      rendimiento: 'Rendimiento',
      respaldo: 'Respaldos',
      jobs: 'Trabajos programados',
      conectividad: 'Conectividad',
      disponibilidad: 'Disponibilidad',
      sin_clasificar: 'Síntoma pendiente de clasificar'
    };
    return etiquetas[categoria ?? ''] ?? 'Síntoma técnico por verificar';
  }

  /** Mensajes accionables sin exponer la respuesta o el prompt de OpenAI. */
  private mensajeErrorIA(error: unknown, modulo: 'diagnostico' | 'mitigacion'): string {
    const respuesta = error as HttpErrorResponse;
    const estado = respuesta?.status;
    const detalle = respuesta?.error?.detail;
    const codigoBruto = typeof detalle === 'string'
      ? detalle
      : (typeof detalle?.codigo === 'string' ? detalle.codigo :
        typeof detalle?.code === 'string' ? detalle.code : '');
    const codigo = /^[A-Z0-9_]{3,70}$/.test(codigoBruto) ? codigoBruto : '';
    const etiqueta = modulo === 'diagnostico' ? 'diagnóstico' : 'mitigación';
    if (estado === 400 || estado === 422) {
      return 'Los filtros o el período no son válidos. Revisa las fechas y vuelve a intentarlo.';
    }
    if (estado === 401 || estado === 403) {
      return 'La sesión no tiene autorización para esta operación. Verifica el acceso al sistema.';
    }
    if (estado === 429) {
      return 'El servicio de IA alcanzó temporalmente su límite de solicitudes. Inténtalo más tarde.';
    }
    if (estado === 503) {
      const descripcion = codigo === 'PROYECTOS_IA_INCOMPLETOS'
        ? 'Uno o más proyectos no recibieron todos los textos técnicos validados de OpenAI.'
        : codigo === 'RECOMENDACIONES_IA_INCOMPLETAS'
          ? 'Una o más alertas no recibieron recomendaciones técnicas completas y verificables.'
          : `No fue posible obtener una respuesta de IA completa y validada para ${etiqueta}.`;
      return `${descripcion} No se mostrarán recomendaciones incompletas ni respuestas por reglas.` +
        (codigo ? ` Código de diagnóstico: ${codigo}.` : '');
    }
    if (estado === 0) {
      return 'No se pudo conectar con FastAPI. Comprueba que el backend esté disponible.';
    }
    return `No se pudo completar la solicitud de ${etiqueta}. Inténtalo nuevamente.`;
  }

  private destruirGraficoEvolucionIA(): void {
    this.chartEvolucionIA?.destroy();
    this.chartEvolucionIA = null;
  }

  private dibujarGraficoEvolucionIA(canvas: HTMLCanvasElement): void {
    const meses = this.diagnosticoIA?.evolucion_mensual ?? [];
    const contexto = canvas.getContext('2d');
    if (!meses.length || !contexto) return;

    const numeros = meses.map(mes => mes.tickets);
    const etiquetas = meses.map(mes => this.nombreMesIA(mes.periodo, mes.periodo_nombre).split(' de ')[0]);
    const cambios = meses.map(mes => mes.delta);
    const numero = (valor: number): string => valor.toLocaleString('es-PE');

    this.chartOptionsLight = {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 350 },
      layout: { padding: { top: 28, bottom: 4 } },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: '#101828',
          padding: 12,
          callbacks: {
            title: (elementos) => {
              const mes = meses[elementos[0]?.dataIndex ?? 0];
              return mes ? this.nombreMesIA(mes.periodo, mes.periodo_nombre) : '';
            },
            label: (elemento) => `Incidentes: ${numero(elemento.parsed.y ?? 0)}`,
            afterLabel: (elemento) => {
              const delta = cambios[elemento.dataIndex];
              return delta === null || delta === undefined
                ? 'Sin comparación anterior'
                : `Cambio: ${delta > 0 ? '+' : ''}${numero(delta)}`;
            }
          }
        }
      },
      scales: {
        x: {
          grid: { display: false },
          border: { display: false },
          ticks: { color: '#475467', maxRotation: 0, font: { size: 11, weight: 'bold' } }
        },
        y: {
          beginAtZero: true,
          border: { display: false, dash: [4, 4] },
          grid: { color: '#E5E9EE' },
          ticks: { color: '#667085', precision: 0, callback: valor => numero(Number(valor)) }
        }
      }
    };

    this.chartEvolucionIA = new Chart<'bar', number[], string>(contexto, {
      type: 'bar',
      data: {
        labels: etiquetas,
        datasets: [{
          label: 'Incidentes',
          data: numeros,
          backgroundColor: meses.map((_, indice) => indice === meses.length - 1 ? '#FF620F' : '#16835B'),
          hoverBackgroundColor: meses.map((_, indice) => indice === meses.length - 1 ? '#E3550B' : '#12633F'),
          borderRadius: 8,
          borderSkipped: false,
          maxBarThickness: 76,
          categoryPercentage: 0.72,
          barPercentage: 0.85
        }]
      },
      plugins: [{
        id: 'canviaEtiquetasEvolucionIA',
        afterDatasetsDraw: (grafico) => {
          const ctx = grafico.ctx;
          ctx.save();
          ctx.fillStyle = this.darkMode ? '#F1F5F9' : '#344054';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'bottom';
          ctx.font = '600 12px Arial, sans-serif';
          grafico.getDatasetMeta(0).data.forEach((barra, indice) => {
            ctx.fillText(numero(numeros[indice]), barra.x, barra.y - 8);
          });
          ctx.restore();
        }
      }],
      options: withCanviaChartTheme(this.chartOptionsLight, this.darkMode)
    });
  }


  // IA de reportes PNG: la narrativa local ya está calculada y validada.
  // No se reintenta el POST ni se ocultan inconsistencias de datos.
  private narrativaReporteIA<T>(
    solicitar: () => Observable<IncidentReportIAOut>,
    local: T,
    aplicar: (respuesta: IncidentReportIAOut) => T,
    conMetadatos: (datos: T, narrativa: IncidentReportNarrativeMetadata) => T,
  ): Observable<T> {
    const respaldo = (codigo: IncidentReportIAFallbackCode): T =>
      conMetadatos(local, {
        origen: 'reglas', modelo: null,
        advertencia: 'IA no disponible. Análisis generado mediante reglas TypeScript.', motivoFallback: codigo
      });
    return defer(solicitar).pipe(
      take(1),
      map(aplicar),
      defaultIfEmpty(respaldo('REPORTE_IA_RESPUESTA_INVALIDA')),
      catchError((error: unknown) => {
        const fallo = clasificarErrorReporteIA(error);
        if (fallo.accion === 'reglas') return of(respaldo(fallo.codigo));
        const mensaje = fallo.accion === 'actualizar'
          ? 'Los datos del reporte cambiaron. Reintenta para consultar los agregados actualizados.'
          : fallo.codigo === 'REPORTE_SOLICITUD_INVALIDA' ? 'Los filtros o la solicitud del reporte no son válidos.'
            : fallo.codigo === 'REPORTE_ACCESO_DENEGADO' ? 'No tienes autorización para generar el reporte.'
              : 'No se pudo generar el reporte IA. Revisa la conexión con el backend y reintenta.';
        return throwError(() => new Error(mensaje));
      }),
    );
  }

  private metadatosReporteIA(respuesta: IncidentReportIAOut): IncidentReportNarrativeMetadata {
    return { origen: 'ia', modelo: respuesta.modelo, advertencia: respuesta.advertencia };
  }

  @ViewChild('reporteMensualImagen') reporteMensualImagen?: ElementRef<HTMLElement>;
  datosReporteMensual: IncidentMonthlyReportData | null = null;
  estadoReporteMensual: 'inicial' | 'cargando' | 'analizando' | 'sin_datos' | 'preparando' | 'listo' | 'error' = 'inicial';
  errorReporteMensual: string | null = null;
  errorExportacionMensual: string | null = null;
  exportandoReporteMensual = false;
  private versionReporteMensual = 0;
  private reporteMensualDestruido = false;
  private fuenteReporteMensual: SolicitudReporteConGrupos<IncidentReportR01IAIn> | null = null;
  private consultaReporteMensualIA?: Subscription;
  private capturaMensualActiva = false;
  private descargarAlRenderMensual = false;

  get reporteMensualListo(): boolean {
    return !this.reporteMensualDestruido && !this.cargandoFiltros && !this.cargandoVolumenMensual &&
      this.estadoReporteMensual === 'listo' && this.datosReporteMensual !== null &&
      this.datosReporteMensual.version === this.versionReporteMensual &&
      this.datosReporteMensual.solicitud === this.solicitudDashboard;
  }

  private invalidarReporteMensual(): void {
    ++this.versionReporteMensual;
    this.consultaReporteMensualIA?.unsubscribe();
    this.fuenteReporteMensual = null;
    this.descargarAlRenderMensual = false;
    this.exportandoReporteMensual = this.capturaMensualActiva;
    this.datosReporteMensual = null;
    this.estadoReporteMensual = 'cargando';
    this.errorReporteMensual = null;
    this.errorExportacionMensual = null;
  }

  confirmarRenderMensual(version: number): void {
    if (!this.reporteMensualDestruido && version === this.versionReporteMensual &&
      this.datosReporteMensual?.version === version && this.estadoReporteMensual === 'preparando') {
      this.estadoReporteMensual = 'listo';
      const descargar = this.descargarAlRenderMensual;
      this.descargarAlRenderMensual = false;
      this.changeDetector.markForCheck();
      if (descargar) {
        if (this.reporteMensualListo) void this.capturarReporteMensual(this.datosReporteMensual);
        else { this.exportandoReporteMensual = false; this.changeDetector.markForCheck(); }
      }
    }
  }

  fallarRenderMensual(version: number): void {
    if (!this.reporteMensualDestruido && version === this.versionReporteMensual && this.datosReporteMensual?.version === version && this.estadoReporteMensual !== 'analizando') {
      this.estadoReporteMensual = 'error';
      this.errorReporteMensual = 'No se pudo renderizar el reporte mensual. Reintenta la preparación.';
      this.descargarAlRenderMensual = false;
      this.exportandoReporteMensual = this.capturaMensualActiva;
      this.changeDetector.markForCheck();
    }
  }

  reintentarReporteMensual(): void {
    if (this.reporteMensualDestruido || this.exportandoReporteMensual || this.cargandoVolumenMensual) return;
    if (this.datosReporteMensual && this.datosReporteMensual.solicitud === this.solicitudDashboard) {
      this.datosReporteMensual = { ...this.datosReporteMensual, version: ++this.versionReporteMensual };
      this.descargarAlRenderMensual = !!this.datosReporteMensual.narrativa;
      this.exportandoReporteMensual = this.descargarAlRenderMensual;
      this.estadoReporteMensual = 'preparando';
      this.errorReporteMensual = null;
      this.changeDetector.markForCheck();
    } else {
      this.cargarVolumenMensual();
    }
  }

  descargarReporteMensual(): void {
    if (!this.reporteMensualListo || this.exportandoReporteMensual || !this.datosReporteMensual || !this.fuenteReporteMensual) return;
    const anterior = this.datosReporteMensual;
    // Reintentar una captura fallida no consume IA nuevamente.
    if (this.errorExportacionMensual && anterior.narrativa) {
      void this.capturarReporteMensual(anterior);
      return;
    }
    const solicitud = structuredClone(this.fuenteReporteMensual);
    const version = this.versionReporteMensual;
    // Reconstruir siempre el respaldo a partir del GET original, nunca de una narrativa IA previa.
    let local: IncidentMonthlyReportData;
    try {
      local = crearReporteMensual(solicitud.datos.volumen.map(fila => ({ ...fila })), filtrosVisualesReporte(solicitud.filtros),
        solicitud.datos.disponibilidad, version, anterior.solicitud, new Date().toISOString());
    } catch {
      this.errorReporteMensual = 'No se pudieron validar los datos del reporte mensual. Reintenta la consulta.';
      this.datosReporteMensual = null;
      this.estadoReporteMensual = 'error';
      this.changeDetector.markForCheck();
      return;
    }
    this.exportandoReporteMensual = true;
    this.estadoReporteMensual = 'analizando';
    this.errorExportacionMensual = null;
    this.errorReporteMensual = null;
    const vigente = () => !this.reporteMensualDestruido && version === this.versionReporteMensual &&
      anterior.solicitud === this.solicitudDashboard && this.datosReporteMensual === anterior;
    this.consultaReporteMensualIA = this.narrativaReporteIA(
      () => this.incidentConsolidatedService.generarReporteMensualIA(solicitud), local,
      respuesta => ({
        ...local, hallazgos: respuesta.hallazgos, conclusion: respuesta.conclusion,
        recomendacion: respuesta.recomendaciones[0], narrativa: this.metadatosReporteIA(respuesta)
      }),
      (datos, narrativa) => ({ ...datos, narrativa }),
    ).subscribe({
      next: datos => {
        if (!vigente()) return;
        this.datosReporteMensual = { ...datos, version: ++this.versionReporteMensual };
        this.estadoReporteMensual = 'preparando';
        this.descargarAlRenderMensual = true;
        this.changeDetector.markForCheck();
      },
      error: error => {
        if (!vigente()) return;
        this.datosReporteMensual = null;
        this.fuenteReporteMensual = null;
        this.estadoReporteMensual = 'error';
        this.exportandoReporteMensual = false;
        this.errorReporteMensual = error instanceof Error ? error.message : 'No se pudo generar Reporte 1.';
        this.changeDetector.markForCheck();
      },
    });
    this.changeDetector.markForCheck();
  }

  private async capturarReporteMensual(datos: IncidentMonthlyReportData): Promise<void> {
    if (this.capturaMensualActiva || !this.reporteMensualListo || this.datosReporteMensual !== datos) return;
    this.capturaMensualActiva = true;
    this.exportandoReporteMensual = true;
    this.errorExportacionMensual = null;
    this.changeDetector.markForCheck();
    let enlace: HTMLAnchorElement | undefined;
    try {
      // El hijo ya confirmó fuentes y pintura para esta versión del documento.
      if (!this.reporteMensualListo || this.datosReporteMensual !== datos) throw new Error('obsoleto');
      const elemento = this.reporteMensualImagen?.nativeElement.querySelector<HTMLElement>('.report-document');
      if (!elemento) throw new Error('documento');
      const width = Math.ceil(elemento.scrollWidth), height = Math.ceil(elemento.scrollHeight);
      if (width !== 1400 || height <= 0) throw new Error('dimensiones');
      const pixelRatio = height > 4000 ? 1 : 2;
      if (width * pixelRatio > 16384 || height * pixelRatio > 16384 || width * height * pixelRatio ** 2 > 32000000) {
        throw new Error('limite');
      }
      const imagen = await toPng(elemento, {
        backgroundColor: '#F7F9FB', width, height, pixelRatio, skipFonts: true, skipAutoScale: true,
        style: { position: 'static', left: 'auto', top: 'auto', transform: 'none', margin: '0' },
      });
      if (this.reporteMensualDestruido) return;
      if (!this.reporteMensualListo || this.datosReporteMensual !== datos) throw new Error('obsoleto');
      if (!imagen.startsWith('data:image/png;base64,') || imagen.length < 100) throw new Error('imagen');
      enlace = document.createElement('a');
      enlace.href = imagen;
      enlace.download = `CANVIA-Incidentes-Mensuales-${datos.filtros.desde ?? 'inicio'}_${datos.filtros.hasta ?? 'fin'}-${fechaLima(new Date())}.png`;
      document.body.appendChild(enlace);
      enlace.click();
    } catch (error) {
      if (!this.reporteMensualDestruido) {
        const causa = error instanceof Error ? error.message : '';
        this.errorExportacionMensual = causa === 'obsoleto'
          ? 'Los filtros o los datos cambiaron durante la captura. Descarga el reporte actualizado.'
          : causa === 'limite'
            ? 'El reporte supera el tamaño de imagen permitido. Reduce el rango de fechas para descargarlo completo.'
            : 'No fue posible generar el PNG completo. Reintenta la descarga.';
      }
    } finally {
      enlace?.remove();
      this.capturaMensualActiva = false;
      this.exportandoReporteMensual = false;
      if (!this.reporteMensualDestruido) this.changeDetector.markForCheck();
    }
  }



  // R02 - REPORTE GENERAL POR PROYECTO
  @ViewChild('reporteProyectosImagen') reporteProyectosImagen?: ElementRef<HTMLElement>;
  datosReporteProyectos: IncidentProjectReportData | null = null;
  estadoReporteProyectos: 'inicial' | 'cargando' | 'analizando' | 'preparando' | 'listo' | 'sin_datos' | 'error' = 'inicial';
  errorReporteProyectos: string | null = null;
  exportandoReporteProyectos = false;
  private versionReporteProyectos = 0;
  private claveReporteProyectos: string | null = null;
  private consultaReporteProyectos?: Subscription;
  private capturaProyectosActiva = false;
  private reporteProyectosDestruido = false;

  get puedeGenerarReporteProyectos(): boolean {
    return !this.reporteProyectosDestruido && !this.cargandoFiltros && !this.exportandoReporteProyectos &&
      rangoProyectosValido(filtrosReporteProyectos(filtrosVisualesReporte(this.filtrosActuales)));
  }

  private invalidarReporteProyectos(): void {
    ++this.versionReporteProyectos;
    this.consultaReporteProyectos?.unsubscribe();
    this.datosReporteProyectos = null;
    this.claveReporteProyectos = null;
    this.estadoReporteProyectos = 'inicial';
    this.errorReporteProyectos = null;
    this.exportandoReporteProyectos = this.capturaProyectosActiva;
  }

  private sincronizarReporteProyectos(): void {
    if (this.claveReporteProyectos !== null && this.claveReporteProyectos !== claveReporteConGrupos(claveFiltrosProyectos(filtrosVisualesReporte(this.filtrosActuales)), this.filtrosActuales.grupo_resolutor)) {
      this.invalidarReporteProyectos();
    }
  }

  private reporteProyectosVigente(version: number): boolean {
    return !this.reporteProyectosDestruido && version === this.versionReporteProyectos &&
      this.claveReporteProyectos === claveReporteConGrupos(claveFiltrosProyectos(filtrosVisualesReporte(this.filtrosActuales)), this.filtrosActuales.grupo_resolutor);
  }

  generarReporteProyectos(): void {
    if (!this.puedeGenerarReporteProyectos) return;
    this.invalidarReporteProyectos();
    const version = this.versionReporteProyectos;
    const filtros = filtrosReporteProyectos(filtrosVisualesReporte(this.filtrosActuales));
    const filtrosConsulta = filtrosConsultaReporte(filtros, this.filtrosActuales.grupo_resolutor);
    const disponibilidad = { fecha_min: this.opcionesFiltros.fecha_min, fecha_max: this.opcionesFiltros.fecha_max };
    this.claveReporteProyectos = claveReporteConGrupos(claveFiltrosProyectos(filtros), this.filtrosActuales.grupo_resolutor);
    this.estadoReporteProyectos = 'cargando';
    this.exportandoReporteProyectos = true;
    this.consultaReporteProyectos = forkJoin({
      kpis: this.incidentConsolidatedService.obtenerKpis(filtrosConsulta).pipe(timeout(30000)),
      proyectos: this.incidentConsolidatedService.obtenerProyectos(filtrosConsulta).pipe(timeout(30000)),
      top: this.incidentConsolidatedService.obtenerTopProyectos(filtrosConsulta).pipe(timeout(30000)),
      volumen: this.incidentConsolidatedService.obtenerVolumenMensual(filtrosConsulta).pipe(timeout(30000)),
    }).pipe(
      catchError(() => throwError(() => new Error('No se pudieron completar las cuatro consultas de Reporte 2. Reintenta la preparación.'))),
      switchMap(respuestas => {
        if (!this.reporteProyectosVigente(version)) { this.sincronizarReporteProyectos(); return EMPTY; }
        // Enviar agregados GET exactos, no la representación transformada del gráfico.
        const solicitud = structuredClone({
          reporte: 'R02' as const,
          filtros: { ...filtrosConsulta, desde: filtros.desde!, hasta: filtros.hasta! },
          datos: { ...respuestas, disponibilidad }
        });
        const local = crearReporteProyectos(respuestas, filtros, disponibilidad, version, new Date().toISOString());
        if (!local.total) return of(local);
        this.estadoReporteProyectos = 'analizando';
        this.changeDetector.markForCheck();
        return this.narrativaReporteIA(
          () => this.incidentConsolidatedService.generarReporteProyectosIA(solicitud), local,
          respuesta => ({
            ...local, hallazgos: respuesta.hallazgos, conclusion: respuesta.conclusion,
            recomendaciones: respuesta.recomendaciones, narrativa: this.metadatosReporteIA(respuesta)
          }),
          (datos, narrativa) => ({ ...datos, narrativa }),
        );
      }),
    ).subscribe({
      next: datos => {
        if (!this.reporteProyectosVigente(version)) { this.sincronizarReporteProyectos(); return; }
        this.datosReporteProyectos = datos.total > 0 ? datos : null;
        this.estadoReporteProyectos = datos.total > 0 ? 'preparando' : 'sin_datos';
        if (!datos.total) this.exportandoReporteProyectos = false;
        this.changeDetector.markForCheck();
      },
      error: error => {
        if (!this.reporteProyectosVigente(version)) { this.sincronizarReporteProyectos(); return; }
        this.fallarPreparacionProyectos(error);
      },
      complete: () => {
        if (this.reporteProyectosVigente(version) && this.estadoReporteProyectos === 'cargando') {
          this.fallarPreparacionProyectos(new Error('Las consultas de Reporte 2 terminaron sin todos los agregados requeridos.'));
        }
      },
    });
    this.changeDetector.markForCheck();
  }

  private fallarPreparacionProyectos(error: unknown): void {
    this.estadoReporteProyectos = 'error';
    this.exportandoReporteProyectos = false;
    this.errorReporteProyectos = error instanceof Error && !(error instanceof TypeError)
      ? error.message : 'No se pudieron validar los datos de Reporte 2. Reintenta la preparación.';
    this.changeDetector.markForCheck();
  }

  confirmarRenderProyectos(version: number): void {
    if (!this.reporteProyectosVigente(version) || this.datosReporteProyectos?.version !== version ||
      this.estadoReporteProyectos !== 'preparando') return;
    this.estadoReporteProyectos = 'listo';
    void this.capturarReporteProyectos(this.datosReporteProyectos);
  }

  fallarRenderProyectos(version: number): void {
    if (this.reporteProyectosVigente(version) && this.datosReporteProyectos?.version === version) {
      this.fallarPreparacionProyectos(new Error('No se pudo renderizar Reporte 2. Reintenta la preparación.'));
    }
  }

  reintentarReporteProyectos(): void {
    if (!this.puedeGenerarReporteProyectos) return;
    const datos = this.datosReporteProyectos;
    if (!datos || !this.reporteProyectosVigente(datos.version)) { this.generarReporteProyectos(); return; }
    this.datosReporteProyectos = { ...datos, version: ++this.versionReporteProyectos };
    this.estadoReporteProyectos = 'preparando';
    this.errorReporteProyectos = null;
    this.exportandoReporteProyectos = true;
    this.changeDetector.markForCheck();
  }

  private async capturarReporteProyectos(datos: IncidentProjectReportData): Promise<void> {
    if (this.capturaProyectosActiva || !this.reporteProyectosVigente(datos.version)) return;
    this.capturaProyectosActiva = true;
    let enlace: HTMLAnchorElement | undefined;
    try {
      const elemento = this.reporteProyectosImagen?.nativeElement.querySelector<HTMLElement>('.report-document');
      if (!elemento) throw new Error('documento');
      const width = Math.ceil(elemento.scrollWidth), height = Math.ceil(elemento.scrollHeight);
      if (width !== 1400 || !Number.isFinite(height) || height <= 0) throw new Error('dimensiones');
      const pixelRatio = height > 4000 ? 1 : 2;
      if (width * pixelRatio > 16384 || height * pixelRatio > 16384 || width * height * pixelRatio ** 2 > 32000000) throw new Error('limite');
      const imagen = await toPng(elemento, {
        backgroundColor: '#F7F9FB', width, height, pixelRatio, skipFonts: true, skipAutoScale: true,
        style: { position: 'static', left: 'auto', top: 'auto', transform: 'none', margin: '0' },
      });
      if (this.reporteProyectosDestruido) return;
      if (!this.reporteProyectosVigente(datos.version) || this.datosReporteProyectos !== datos) throw new Error('obsoleto');
      if (!imagen.startsWith('data:image/png;base64,') || imagen.length < 100) throw new Error('imagen');
      enlace = document.createElement('a'); enlace.href = imagen;
      enlace.download = `CANVIA-Tickets-Proyecto-${datos.filtros.desde}_${datos.filtros.hasta}-${fechaLima(new Date())}.png`;
      document.body.appendChild(enlace); enlace.click();
    } catch (error) {
      if (!this.reporteProyectosDestruido) {
        const causa = error instanceof Error ? error.message : '';
        this.estadoReporteProyectos = 'error';
        this.errorReporteProyectos = causa === 'obsoleto' ? 'Los filtros cambiaron durante la captura. Genera Reporte 2 nuevamente.'
          : causa === 'limite' ? 'Reporte 2 supera el tamaño de imagen permitido. Reduce el rango de fechas para descargarlo completo.'
            : 'No fue posible generar el PNG completo de Reporte 2. Puedes reintentar la descarga.';
      }
    } finally {
      enlace?.remove(); this.capturaProyectosActiva = false; this.exportandoReporteProyectos = false;
      if (!this.reporteProyectosDestruido) this.changeDetector.markForCheck();
    }
  }

  // R03 - PROYECTO SELECCIONADO: consultas y versiones independientes de R01/R02.
  @ViewChild('reporteProyectoMensualImagen') reporteProyectoMensualImagen?: ElementRef<HTMLElement>;
  datosReporteProyectoMensual: IncidentProjectMonthlyReportData | null = null;
  estadoReporteProyectoMensual: 'inicial' | 'cargando' | 'analizando' | 'preparando' | 'listo' | 'sin_datos' | 'error' = 'inicial';
  errorReporteProyectoMensual: string | null = null;
  exportandoReporteProyectoMensual = false;
  private versionProyectoMensual = 0;
  private claveReporteProyectoMensual: string | null = null;
  private consultaProyectoMensual?: Subscription;
  private capturaProyectoMensualActiva = false;
  private proyectoMensualDestruido = false;

  get puedeGenerarReporteProyectoMensual(): boolean {
    return !this.proyectoMensualDestruido && !this.cargandoFiltros && !this.exportandoReporteProyectoMensual &&
      seleccionProyectoMensualValida(filtrosReporteProyectoMensual(filtrosVisualesReporte(this.filtrosActuales), this.proyectoSeleccionado));
  }
  private invalidarReporteProyectoMensual(): void {
    ++this.versionProyectoMensual;
    this.consultaProyectoMensual?.unsubscribe();
    this.datosReporteProyectoMensual = null; this.claveReporteProyectoMensual = null;
    this.estadoReporteProyectoMensual = 'inicial'; this.errorReporteProyectoMensual = null;
    this.exportandoReporteProyectoMensual = this.capturaProyectoMensualActiva;
  }
  private sincronizarReporteProyectoMensual(): void {
    if (this.claveReporteProyectoMensual !== null && this.claveReporteProyectoMensual !== claveReporteConGrupos(claveProyectoMensual(filtrosVisualesReporte(this.filtrosActuales), this.proyectoSeleccionado), this.filtrosActuales.grupo_resolutor)) this.invalidarReporteProyectoMensual();
  }
  private proyectoMensualVigente(version: number): boolean {
    return !this.proyectoMensualDestruido && version === this.versionProyectoMensual &&
      this.claveReporteProyectoMensual === claveReporteConGrupos(claveProyectoMensual(filtrosVisualesReporte(this.filtrosActuales), this.proyectoSeleccionado), this.filtrosActuales.grupo_resolutor);
  }
  generarReporteProyectoMensual(): void {
    if (!this.puedeGenerarReporteProyectoMensual) return;
    this.invalidarReporteProyectoMensual();
    const version = this.versionProyectoMensual;
    const filtros = filtrosReporteProyectoMensual(filtrosVisualesReporte(this.filtrosActuales), this.proyectoSeleccionado);
    const filtrosConsulta = filtrosConsultaReporte(filtros, this.filtrosActuales.grupo_resolutor);
    const disponibilidad = { fecha_min: this.opcionesFiltros.fecha_min, fecha_max: this.opcionesFiltros.fecha_max };
    this.claveReporteProyectoMensual = claveReporteConGrupos(claveProyectoMensual(filtros, filtros.proyecto), this.filtrosActuales.grupo_resolutor);
    this.estadoReporteProyectoMensual = 'cargando'; this.exportandoReporteProyectoMensual = true;
    this.consultaProyectoMensual = forkJoin({
      kpis: this.incidentConsolidatedService.obtenerKpis(filtrosConsulta).pipe(timeout(30000)),
      top: this.incidentConsolidatedService.obtenerTopProyectos(filtrosConsulta).pipe(timeout(30000)),
    }).pipe(
      catchError(() => throwError(() => new Error('No se pudieron completar las consultas de Reporte 3. Reintenta la preparación.'))),
      switchMap(respuestas => {
        if (!this.proyectoMensualVigente(version)) { this.sincronizarReporteProyectoMensual(); return EMPTY; }
        // Enviar agregados GET exactos, no la representación transformada del gráfico.
        const solicitud = structuredClone({
          reporte: 'R03' as const,
          filtros: { ...filtrosConsulta, desde: filtros.desde!, hasta: filtros.hasta! },
          datos: { ...respuestas, disponibilidad }
        });
        const local = crearReporteProyectoMensual(respuestas, filtros, disponibilidad, version, new Date().toISOString());
        if (!local.mensual.total) return of(local);
        this.estadoReporteProyectoMensual = 'analizando';
        this.changeDetector.markForCheck();
        return this.narrativaReporteIA(
          () => this.incidentConsolidatedService.generarReporteProyectoMensualIA(solicitud), local,
          respuesta => ({
            ...local, hallazgos: respuesta.hallazgos, conclusion: respuesta.conclusion,
            recomendaciones: respuesta.recomendaciones, narrativa: this.metadatosReporteIA(respuesta)
          }),
          (datos, narrativa) => ({ ...datos, narrativa }),
        );
      }),
    ).subscribe({
      next: datos => {
        if (!this.proyectoMensualVigente(version)) { this.sincronizarReporteProyectoMensual(); return; }
        this.datosReporteProyectoMensual = datos.mensual.total > 0 ? datos : null;
        this.estadoReporteProyectoMensual = datos.mensual.total > 0 ? 'preparando' : 'sin_datos';
        if (!datos.mensual.total) this.exportandoReporteProyectoMensual = false;
        this.changeDetector.markForCheck();
      },
      error: error => {
        if (!this.proyectoMensualVigente(version)) { this.sincronizarReporteProyectoMensual(); return; }
        this.fallarPreparacionProyectoMensual(error);
      },
      complete: () => {
        if (this.proyectoMensualVigente(version) && this.estadoReporteProyectoMensual === 'cargando') this.fallarPreparacionProyectoMensual(new Error('Las consultas de Reporte 3 terminaron sin los agregados requeridos.'));
      },
    });
    this.changeDetector.markForCheck();
  }
  private fallarPreparacionProyectoMensual(error: unknown): void {
    this.estadoReporteProyectoMensual = 'error'; this.exportandoReporteProyectoMensual = false;
    this.errorReporteProyectoMensual = error instanceof Error && !(error instanceof TypeError) ? error.message : 'No se pudieron validar los datos del proyecto para Reporte 3.';
    this.changeDetector.markForCheck();
  }
  confirmarRenderProyectoMensual(version: number): void {
    if (!this.proyectoMensualVigente(version) || this.datosReporteProyectoMensual?.version !== version || this.estadoReporteProyectoMensual !== 'preparando') return;
    this.estadoReporteProyectoMensual = 'listo';
    void this.capturarReporteProyectoMensual(this.datosReporteProyectoMensual);
  }
  fallarRenderProyectoMensual(error: IncidentProjectMonthlyRenderError): void {
    if (this.proyectoMensualVigente(error.version) && this.datosReporteProyectoMensual?.version === error.version) this.fallarPreparacionProyectoMensual(new Error(error.motivo === 'legibilidad'
      ? 'Reporte 3 no cabe en una composición horizontal legible. Reduce el rango de fechas para conservar todos los meses y valores sin recortes.'
      : 'No se pudo renderizar Reporte 3. Puedes reintentar la preparación.'));
  }
  reintentarReporteProyectoMensual(): void {
    if (!this.puedeGenerarReporteProyectoMensual) return;
    const datos = this.datosReporteProyectoMensual;
    if (!datos || !this.proyectoMensualVigente(datos.version)) { this.generarReporteProyectoMensual(); return; }
    this.datosReporteProyectoMensual = { ...datos, version: ++this.versionProyectoMensual };
    this.estadoReporteProyectoMensual = 'preparando'; this.errorReporteProyectoMensual = null; this.exportandoReporteProyectoMensual = true;
    this.changeDetector.markForCheck();
  }
  private async capturarReporteProyectoMensual(datos: IncidentProjectMonthlyReportData): Promise<void> {
    if (this.capturaProyectoMensualActiva || !this.proyectoMensualVigente(datos.version)) return;
    this.capturaProyectoMensualActiva = true;
    let enlace: HTMLAnchorElement | undefined, temporizador: ReturnType<typeof setTimeout> | undefined;
    try {
      const elemento = this.reporteProyectoMensualImagen?.nativeElement.querySelector<HTMLElement>('.report-document');
      if (!elemento) throw new Error('documento');
      const width = Math.ceil(elemento.scrollWidth), height = Math.ceil(elemento.scrollHeight);
      if (width !== 1400 || !Number.isFinite(height) || height <= 0) throw new Error('dimensiones');
      const pixelRatio = height > 4000 ? 1 : 2;
      if (width * pixelRatio > 16384 || height * pixelRatio > 16384 || width * height * pixelRatio ** 2 > 32000000) throw new Error('limite');
      const imagen = await Promise.race([
        toPng(elemento, {
          backgroundColor: '#F7F9FB', width, height, pixelRatio, skipFonts: true, skipAutoScale: true,
          style: { position: 'static', left: 'auto', top: 'auto', transform: 'none', margin: '0' }
        }),
        new Promise<never>((_, reject) => { temporizador = setTimeout(() => reject(new Error('timeout')), 30000); }),
      ]);
      if (this.proyectoMensualDestruido) return;
      if (!this.proyectoMensualVigente(datos.version) || this.datosReporteProyectoMensual !== datos) throw new Error('obsoleto');
      if (!imagen.startsWith('data:image/png;base64,') || imagen.length < 100) throw new Error('imagen');
      enlace = document.createElement('a'); enlace.href = imagen;
      enlace.download = `CANVIA-Tickets-Mes-Proyecto-Seleccionado-${datos.filtros.desde}_${datos.filtros.hasta}-${fechaLima(new Date())}.png`;
      document.body.appendChild(enlace); enlace.click();
    } catch (error) {
      if (!this.proyectoMensualDestruido) {
        const causa = error instanceof Error ? error.message : '';
        this.estadoReporteProyectoMensual = 'error';
        this.errorReporteProyectoMensual = causa === 'obsoleto' ? 'El proyecto o los filtros cambiaron durante la captura. Genera Reporte 3 nuevamente.'
          : causa === 'limite' ? 'Reporte 3 supera el tamaño de imagen permitido. Reduce el rango para descargarlo completo.'
            : causa === 'timeout' ? 'La captura de Reporte 3 superó el tiempo permitido. Puedes reintentar la descarga.'
              : 'No fue posible generar el PNG completo de Reporte 3. Puedes reintentar la descarga.';
      }
    } finally {
      clearTimeout(temporizador); enlace?.remove(); this.capturaProyectoMensualActiva = false; this.exportandoReporteProyectoMensual = false;
      if (!this.proyectoMensualDestruido) this.changeDetector.markForCheck();
    }
  }

  // R04 - ALERTAS: una consulta y estado de exportación propios en ambos modos.
  @ViewChild('reporteAlertasImagen') reporteAlertasImagen?: ElementRef<HTMLElement>;
  datosReporteAlertas: IncidentRecurringAlertsReportData | null = null;
  estadoReporteAlertas: 'inicial' | 'cargando' | 'analizando' | 'preparando' | 'listo' | 'sin_datos' | 'error' = 'inicial';
  errorReporteAlertas: string | null = null;
  exportandoReporteAlertas = false;
  private versionReporteAlertas = 0;
  private claveFiltrosReporteAlertas: string | null = null;
  private consultaReporteAlertas?: Subscription;
  private capturaAlertasActiva = false;
  private reporteAlertasDestruido = false;

  get puedeGenerarReporteAlertas(): boolean {
    return !this.reporteAlertasDestruido && !this.cargandoFiltros && !this.exportandoReporteAlertas &&
      filtrosReporteAlertasValidos(filtrosReporteAlertas(filtrosVisualesReporte(this.filtrosActuales), this.proyectoSeleccionado));
  }
  private invalidarReporteAlertas(): void {
    ++this.versionReporteAlertas; this.consultaReporteAlertas?.unsubscribe();
    this.datosReporteAlertas = null; this.claveFiltrosReporteAlertas = null;
    this.estadoReporteAlertas = 'inicial'; this.errorReporteAlertas = null;
    this.exportandoReporteAlertas = this.capturaAlertasActiva;
  }
  private sincronizarReporteAlertas(): void {
    if (this.claveFiltrosReporteAlertas !== null && this.claveFiltrosReporteAlertas !== claveReporteConGrupos(claveReporteAlertas(filtrosVisualesReporte(this.filtrosActuales), this.proyectoSeleccionado), this.filtrosActuales.grupo_resolutor)) this.invalidarReporteAlertas();
  }
  private alertasVigentes(version: number): boolean {
    return !this.reporteAlertasDestruido && version === this.versionReporteAlertas &&
      this.claveFiltrosReporteAlertas === claveReporteConGrupos(claveReporteAlertas(filtrosVisualesReporte(this.filtrosActuales), this.proyectoSeleccionado), this.filtrosActuales.grupo_resolutor);
  }
  generarReporteAlertas(): void {
    if (!this.puedeGenerarReporteAlertas) return;
    this.invalidarReporteAlertas();
    const version = this.versionReporteAlertas;
    const filtros = filtrosReporteAlertas(filtrosVisualesReporte(this.filtrosActuales), this.proyectoSeleccionado);
    const filtrosConsulta = filtrosConsultaReporte(filtros, this.filtrosActuales.grupo_resolutor);
    this.claveFiltrosReporteAlertas = claveReporteConGrupos(claveReporteAlertas(filtros, filtros.proyecto ?? null), this.filtrosActuales.grupo_resolutor);
    this.estadoReporteAlertas = 'cargando'; this.exportandoReporteAlertas = true;
    this.consultaReporteAlertas = forkJoin({ alertas: this.incidentConsolidatedService.obtenerIncidentesPorcentajes(filtrosConsulta, 5).pipe(timeout(30000)) }).pipe(
      catchError(() => throwError(() => new Error('No se pudieron consultar las alertas para Reporte 4. Reintenta la preparación.'))),
      switchMap(respuestas => {
        if (!this.alertasVigentes(version)) { this.sincronizarReporteAlertas(); return EMPTY; }
        // Enviar agregados GET exactos, no la representación transformada del gráfico.
        const solicitud = structuredClone({
          reporte: 'R04' as const,
          filtros: { ...filtrosConsulta, desde: filtros.desde!, hasta: filtros.hasta! },
          datos: { porcentajes: respuestas.alertas }
        });
        const local = crearReporteAlertas(respuestas.alertas, filtros, version, new Date().toISOString());
        if (!local.total) return of(local);
        this.estadoReporteAlertas = 'analizando';
        this.changeDetector.markForCheck();
        return this.narrativaReporteIA(
          () => this.incidentConsolidatedService.generarReporteAlertasRecurrentesIA(solicitud), local,
          respuesta => ({
            ...local, hallazgos: respuesta.hallazgos, conclusion: respuesta.conclusion,
            recomendaciones: respuesta.recomendaciones, narrativa: this.metadatosReporteIA(respuesta)
          }),
          (datos, narrativa) => ({ ...datos, narrativa }),
        );
      }),
    ).subscribe({
      next: datos => {
        if (!this.alertasVigentes(version)) { this.sincronizarReporteAlertas(); return; }
        this.datosReporteAlertas = datos.total > 0 ? datos : null;
        this.estadoReporteAlertas = datos.total > 0 ? 'preparando' : 'sin_datos';
        if (!datos.total) this.exportandoReporteAlertas = false;
        this.changeDetector.markForCheck();
      },
      error: error => {
        if (!this.alertasVigentes(version)) { this.sincronizarReporteAlertas(); return; }
        this.fallarPreparacionAlertas(error);
      },
      complete: () => {
        if (this.alertasVigentes(version) && this.estadoReporteAlertas === 'cargando') this.fallarPreparacionAlertas(new Error('La consulta de Reporte 4 terminó sin los agregados requeridos.'));
      },
    });
    this.changeDetector.markForCheck();
  }
  private fallarPreparacionAlertas(error: unknown): void {
    this.estadoReporteAlertas = 'error'; this.exportandoReporteAlertas = false;
    this.errorReporteAlertas = error instanceof Error && !(error instanceof TypeError) ? error.message : 'No se pudieron validar los agregados de Reporte 4.';
    this.changeDetector.markForCheck();
  }
  confirmarRenderAlertas(version: number): void {
    if (!this.alertasVigentes(version) || this.datosReporteAlertas?.version !== version || this.estadoReporteAlertas !== 'preparando') return;
    this.estadoReporteAlertas = 'listo'; void this.capturarReporteAlertas(this.datosReporteAlertas);
  }
  fallarRenderAlertas(error: IncidentRecurringAlertsRenderError): void {
    if (this.alertasVigentes(error.version) && this.datosReporteAlertas?.version === error.version) this.fallarPreparacionAlertas(new Error(error.motivo === 'legibilidad'
      ? 'Reporte 4 no cabe en una composición horizontal legible con las descripciones completas. Ajusta los filtros para descargarlo sin recortes.'
      : 'No se pudo renderizar Reporte 4. Puedes reintentar la preparación.'));
  }
  reintentarReporteAlertas(): void {
    if (!this.puedeGenerarReporteAlertas) return;
    const datos = this.datosReporteAlertas;
    if (!datos || !this.alertasVigentes(datos.version)) { this.generarReporteAlertas(); return; }
    this.datosReporteAlertas = { ...datos, version: ++this.versionReporteAlertas };
    this.estadoReporteAlertas = 'preparando'; this.errorReporteAlertas = null; this.exportandoReporteAlertas = true;
    this.changeDetector.markForCheck();
  }
  private async capturarReporteAlertas(datos: IncidentRecurringAlertsReportData): Promise<void> {
    if (this.capturaAlertasActiva || !this.alertasVigentes(datos.version)) return;
    this.capturaAlertasActiva = true;
    let enlace: HTMLAnchorElement | undefined, temporizador: ReturnType<typeof setTimeout> | undefined;
    try {
      const elemento = this.reporteAlertasImagen?.nativeElement.querySelector<HTMLElement>('.report-document');
      if (!elemento) throw new Error('documento');
      const width = Math.ceil(elemento.scrollWidth), height = Math.ceil(elemento.scrollHeight);
      if (width !== 1400 || !Number.isFinite(height) || height <= 0) throw new Error('dimensiones');
      const pixelRatio = height > 4000 ? 1 : 2;
      if (width * pixelRatio > 16384 || height * pixelRatio > 16384 || width * height * pixelRatio ** 2 > 32000000) throw new Error('limite');
      const imagen = await Promise.race([
        toPng(elemento, {
          backgroundColor: '#F7F9FB', width, height, pixelRatio, skipFonts: true, skipAutoScale: true,
          style: { position: 'static', left: 'auto', top: 'auto', transform: 'none', margin: '0' }
        }),
        new Promise<never>((_, reject) => { temporizador = setTimeout(() => reject(new Error('timeout')), 30000); }),
      ]);
      if (this.reporteAlertasDestruido) return;
      if (!this.alertasVigentes(datos.version) || this.datosReporteAlertas !== datos) throw new Error('obsoleto');
      if (!imagen.startsWith('data:image/png;base64,') || imagen.length < 100) throw new Error('imagen');
      enlace = document.createElement('a'); enlace.href = imagen;
      enlace.download = `CANVIA-Alertas-Recurrentes-${datos.modo}-${datos.filtros.desde}_${datos.filtros.hasta}-${fechaLima(new Date())}.png`;
      document.body.appendChild(enlace); enlace.click();
    } catch (error) {
      if (!this.reporteAlertasDestruido) {
        const causa = error instanceof Error ? error.message : '';
        this.estadoReporteAlertas = 'error';
        this.errorReporteAlertas = causa === 'obsoleto' ? 'El proyecto o los filtros cambiaron durante la captura. Genera Reporte 4 nuevamente.'
          : causa === 'limite' ? 'Reporte 4 supera el tamaño de imagen permitido. Ajusta los filtros para descargarlo completo.'
            : causa === 'timeout' ? 'La captura de Reporte 4 superó el tiempo permitido. Puedes reintentar la descarga.'
              : 'No fue posible generar el PNG completo de Reporte 4. Puedes reintentar la descarga.';
      }
    } finally {
      clearTimeout(temporizador); enlace?.remove(); this.capturaAlertasActiva = false; this.exportandoReporteAlertas = false;
      if (!this.reporteAlertasDestruido) this.changeDetector.markForCheck();
    }
  }

  // TABLA PAGINADA - EXPLORADOR DE TICKETS
  ticketsDetalle: IncidentConsolidatedTicketsOut | null = null;
  cargandoTickets = false;
  errorTickets: string | null = null;
  paginaTickets = 1;
  tamanoTickets = 10;
  ticketIdSeleccionado: string | null = null;
  private solicitudTickets = 0;




  //FIltro Proyectos
  opcionesProyectos: string[] = [];
  proyectoSeleccionado: string | null = null;
  proyectosExcluidos: string[] = [];
  private solicitudOpcionesProyectos = 0;
  private temporizadorExclusiones: ReturnType<typeof setTimeout> | null = null;



  // RENDIMIENTO POR RESOLUTOR
  rendimientoResolutores: IncidentConsolidatedRendimientoOut | null = null;
  cargandoRendimientoResolutores = false;
  paginaResolutores = 1;
  tamanoResolutores = 5;
  resolutorSeleccionado: string | null = null;
  metricaResolutores: ResolutorMetrica = 'tickets';
  // Metadato de la única selección global, no un segundo filtro independiente.
  private identidadResolutorHoras: ResolutorIdentidadHora | null = null;

  get resolutorVisible(): string | null {
    return seleccionVisible(this.metricaResolutores, this.resolutorSeleccionado,
      this.identidadResolutorHoras, this.rendimientoResolutores);
  }

  get opcionesResolutoresMetrica(): string[] {
    return opcionesMetrica(this.metricaResolutores, this.opcionesFiltros.nombres_resolutores,
      this.rendimientoResolutores, this.resolutorVisible);
  }

  get avisoResolutorIdentidad(): string {
    return avisoIdentidad(this.identidadResolutorHoras,
      this.metricaResolutores === 'horas' ? this.rendimientoResolutores : null);
  }

  cambiarMetricaResolutores(metrica: ResolutorMetrica): void {
    if (!['tickets', 'horas'].includes(metrica) || metrica === this.metricaResolutores) return;
    this.metricaResolutores = metrica;
    this.paginaResolutores = 1;
    // No relanzar otros indicadores ni mostrar los datos de la métrica anterior.
    this.rendimientoResolutores = null;
    this.ticketsPorResolutor = null;
    this.cargarRendimientoResolutores();
    this.cargarTicketsPorResolutor();
    this.changeDetector.markForCheck();
  }
  private solicitudRendimientoResolutores = 0;

  // EXPLORADOR POR DESCRIPCIONES
  exploradorDescripciones: IncidentConsolidatedExploradorDescripcionesOut | null = null;
  cargandoExploradorDescripciones = false;
  paginaDescripciones = 1;
  tamanoDescripciones = 5;
  busquedaDescripcion = '';
  descripcionSeleccionada: string | null = null;
  private solicitudExploradorDescripciones = 0;
  private temporizadorBusquedaDescripciones: ReturnType<typeof setTimeout> | null = null;

  // TABLA DETALLE DE EVENTOS TECNICOS
  detalleEventosTecnicos: IncidentConsolidatedDetalleEventosOut | null = null;
  cargandoDetalleEventosTecnicos = false;
  paginaDetalles = 1;
  tamanoDetalles = 5;
  busquedaDetalles = '';
  detalleSeleccionadoId: string | null = null;
  detalleSeleccionadoTexto: string | null = null;
  private solicitudDetalleEventosTecnicos = 0;
  private temporizadorBusquedaDetalles: ReturnType<typeof setTimeout> | null = null;

  // NRO DE INCIDENTES X PORCENTAJES
  incidentesPorcentajes: IncidentConsolidatedIncidentesPorcentajesOut | null = null;
  cargandoIncidentesPorcentajes = false;
  limiteIncidentesPorcentajes = 5;
  private solicitudIncidentesPorcentajes = 0;

  // TOP 10 DESCRIPCION Y PROYECTO
  topDescripcionesProyectos: IncidentConsolidatedTopDescripcionProyectoOut | null = null;
  cargandoTopDescripcionesProyectos = false;
  private solicitudTopDescripcionesProyectos = 0;

  // TOP 10 TICKETS POR DETALLE
  topDetalles: IncidentConsolidatedTopDetallesOut | null = null;
  cargandoTopDetalles = false;
  private solicitudTopDetalles = 0;

  // NUMERO DE TICKETS POR RESOLUTOR
  ticketsPorResolutor: IncidentConsolidatedTicketsPorResolutorOut | null = null;
  cargandoTicketsPorResolutor = false;
  limiteTicketsPorResolutor = 5;
  private solicitudTicketsPorResolutor = 0;


  //09/11/2026
  // PANTALLA COMPLETA DE GRÁFICOS
  graficoExpandido: string | null = null;

  async alternarPantallaCompleta(elemento: HTMLElement): Promise<void> {
    try {
      if (document.fullscreenElement === elemento) {
        await document.exitFullscreen();
      } else {
        await elemento.requestFullscreen();
      }
    } catch (error) {
      console.error('Error al cambiar pantalla completa:', error);
    }
  }

  @HostListener('document:fullscreenchange')
  actualizarPantallaCompleta(): void {
    this.graficoExpandido =
      (document.fullscreenElement as HTMLElement | null)?.id ?? null;

    this.changeDetector.markForCheck();
  }



  get cargandoDashboard(): boolean {
    return (
      this.cargandoKpis ||
      this.cargandoVolumenMensual ||
      this.cargandoProyectos ||
      this.cargandoTipos ||
      this.cargandoPrioridades ||
      this.cargandoTopProyectos ||
      this.cargandoPrioridadMensual ||
      this.cargandoRendimientoResolutores ||
      this.cargandoExploradorDescripciones ||
      this.cargandoDetalleEventosTecnicos ||
      this.cargandoIncidentesPorcentajes ||
      this.cargandoTopDescripcionesProyectos ||
      this.cargandoTopDetalles ||
      this.cargandoTicketsPorResolutor ||
      this.cargandoTickets
    );
  }


  constructor(
    private formBuilder: FormBuilder,
    private incidentConsolidatedService: IncidentConsolidatedService,
    private changeDetector: ChangeDetectorRef,
    private elementRef: ElementRef<HTMLElement>,
    @Optional() private readonly themeService?: ThemeService
  ) {
    if (this.themeService) {
      effect(() => {
        const dark = this.darkMode;
        if (this.chartEvolucionIA) {
          this.chartEvolucionIA.options = withCanviaChartTheme(this.chartOptionsLight, dark);
          this.chartEvolucionIA.update('none');
        }
      });
    }
  }

  get darkMode(): boolean { return this.themeService?.theme() === 'dark'; }



  private snapshotFiltrosIA(): FiltrosSnapshotIA {
    return {
      ...this.filtrosActuales,
      grupo_resolutor: filtroGruposResolutores(this.filtrosActuales.grupo_resolutor),
      proyectos_excluidos: [...(this.filtrosActuales.proyectos_excluidos ?? [])],
      tipo_incidente: [...(this.filtrosActuales.tipo_incidente ?? [])]
    };
  }

  private invalidarAnalisisIA(): void {
    this.destruirGraficoEvolucionIA();
    ++this.solicitudDiagnosticoIA;
    ++this.solicitudMitigacionIA;
    this.consultaDiagnosticoIA?.unsubscribe();
    this.consultaMitigacionIA?.unsubscribe();
    this.consultaDiagnosticoIA = undefined;
    this.consultaMitigacionIA = undefined;
    this.diagnosticoIA = null;
    this.mitigacionIA = null;
    this.cargandoDiagnosticoIA = false;
    this.cargandoMitigacionIA = false;
    this.errorDiagnosticoIA = null;
    this.errorMitigacionIA = null;
  }

  generarDiagnosticoIA(): void {
    this.destruirGraficoEvolucionIA();
    if (this.cargandoFiltros || this.cargandoDiagnosticoIA || !this.filtrosActuales.desde ||
      !this.filtrosActuales.hasta) return;

    const solicitudActual = ++this.solicitudDiagnosticoIA;
    this.consultaDiagnosticoIA?.unsubscribe();
    this.diagnosticoIA = null;
    this.errorDiagnosticoIA = null;
    this.cargandoDiagnosticoIA = true;
    const filtros = this.snapshotFiltrosIA();

    this.consultaDiagnosticoIA = this.incidentConsolidatedService.diagnosticarTendenciasIA({
      filtros,
      periodo_objetivo: filtros.periodo ?? null,
      alcance: filtros.proyecto ? 'proyecto' : 'global',
      limite_proyectos: 4,
      limite_descripciones: 8
    }).subscribe({
      next: (respuesta) => {
        if (solicitudActual !== this.solicitudDiagnosticoIA) return;
        this.diagnosticoIA = respuesta;
        this.cargandoDiagnosticoIA = false;
        this.changeDetector.markForCheck();
      },
      error: (error) => {
        if (solicitudActual !== this.solicitudDiagnosticoIA) return;
        console.warn('Diagnóstico IA no disponible (HTTP):', error?.status ?? 'desconocido');
        this.errorDiagnosticoIA = this.mensajeErrorIA(error, 'diagnostico');
        this.cargandoDiagnosticoIA = false;
        this.changeDetector.markForCheck();
      }
    });
  }

  generarMitigacionIA(): void {
    if (this.cargandoFiltros || this.cargandoMitigacionIA || !this.filtrosActuales.desde ||
      !this.filtrosActuales.hasta) return;

    const solicitudActual = ++this.solicitudMitigacionIA;
    this.consultaMitigacionIA?.unsubscribe();
    this.mitigacionIA = null;
    this.errorMitigacionIA = null;
    this.cargandoMitigacionIA = true;
    const filtros = this.snapshotFiltrosIA();

    this.consultaMitigacionIA = this.incidentConsolidatedService.mitigarAlertasIA({
      filtros,
      descripcion_objetivo: this.descripcionSeleccionada?.trim() || null,
      limite: 3,
      // Mismo texto de búsqueda del Explorador por Descripciones x Mes.
      buscar: this.descripcionSeleccionada ? null : (this.busquedaDescripcion.trim() || null)
    }).subscribe({
      next: (respuesta) => {
        if (solicitudActual !== this.solicitudMitigacionIA) return;
        this.mitigacionIA = respuesta;
        this.cargandoMitigacionIA = false;
        this.changeDetector.markForCheck();
      },
      error: (error) => {
        if (solicitudActual !== this.solicitudMitigacionIA) return;
        console.warn('Mitigación IA no disponible (HTTP):', error?.status ?? 'desconocido');
        this.errorMitigacionIA = this.mensajeErrorIA(error, 'mitigacion');
        this.cargandoMitigacionIA = false;
        this.changeDetector.markForCheck();
      }
    });
  }

  ngOnDestroy(): void {
    this.invalidarAnalisisIA();
    this.reporteAlertasDestruido = true;
    this.invalidarReporteAlertas();
    this.proyectoMensualDestruido = true;
    this.invalidarReporteProyectoMensual();
    this.reporteProyectosDestruido = true;
    this.invalidarReporteProyectos();
    this.reporteMensualDestruido = true;
    this.invalidarReporteMensual();
    this.reiniciarBusquedaDescripciones();
    this.reiniciarBusquedaDetalles();

    if (this.temporizadorExclusiones !== null) {
      clearTimeout(this.temporizadorExclusiones);
      this.temporizadorExclusiones = null;
    }

    this.solicitudDashboard++;
    this.solicitudExploradorDescripciones++;
    this.solicitudDetalleEventosTecnicos++;
    this.solicitudIncidentesPorcentajes++;
    this.solicitudTopDescripcionesProyectos++;
    this.solicitudTopDetalles++;
    this.solicitudTicketsPorResolutor++;
    this.solicitudTickets++;
  }

  ngOnInit(): void {
    this.crearFormularioFiltros();
    this.cargarOpcionesFiltros();
    //this.cargarOpcionesProyectos();
  }


  cargarDashboard(): void {
    this.invalidarAnalisisIA();
    this.sincronizarReporteAlertas();
    this.sincronizarReporteProyectoMensual();
    this.sincronizarReporteProyectos();

    if (this.temporizadorExclusiones !== null) {
      clearTimeout(this.temporizadorExclusiones);
      this.temporizadorExclusiones = null;
    }

    const solicitudActual = ++this.solicitudDashboard;

    this.errorDashboard = null;
    this.errorKpis = null;

    // REINICIAR PAGINACIONES
    this.paginaResolutores = 1;
    this.paginaDescripciones = 1;
    this.paginaDetalles = 1;
    this.paginaTickets = 1;


    // GRAFICOS EXISTENTES
    this.cargarKpis(solicitudActual);
    this.cargarVolumenMensual(solicitudActual);
    this.cargarProyectos(solicitudActual);
    this.cargarTipos(solicitudActual);
    this.cargarPrioridades(solicitudActual);
    this.cargarTopProyectos(solicitudActual);
    this.cargarPrioridadMensual(solicitudActual);

    // NUEVOS COMPONENTES
    this.cargarRendimientoResolutores(solicitudActual);
    this.cargarExploradorDescripciones(solicitudActual);
    this.cargarDetalleEventosTecnicos(solicitudActual);
    this.cargarIncidentesPorcentajes(solicitudActual);
    this.cargarTopDescripcionesProyectos(solicitudActual);
    this.cargarTopDetalles(solicitudActual);
    this.cargarTicketsPorResolutor(solicitudActual);
    this.cargarTickets(solicitudActual);

    this.changeDetector.markForCheck();
  }

  crearFormularioFiltros(): void {
    this.filtrosForm = this.formBuilder.group({
      desde: [null, Validators.required],
      hasta: [null, Validators.required],
      prioridad: [null],
      motivo_estado: [null],
      motivo_resolucion: [null],
      // feat/mejoras-analisis-incidentes-gpt
      grupo_resolutor: this.formBuilder.control([this.grupoResolutorPorDefecto], Validators.maxLength(200))
    });
    console.log(
      'Controles del formulario:',
      Object.keys(this.filtrosForm.controls)
    );
  }

  cargarOpcionesFiltros(): void {

    this.cargandoFiltros = true;

    this.incidentConsolidatedService
      .obtenerFiltros()
      .subscribe({

        next: (data) => {

          this.opcionesFiltros = data;
          this.cargandoFiltros = false;
          this.establecerFechasPorDefecto();
          this.cargarOpcionesProyectos();
          this.cargarDashboard();
          this.changeDetector.markForCheck();
        },
        error: (error) => {
          console.error('Error obteniendo filtros:', error);
          this.cargandoFiltros = false;
          this.cargarOpcionesProyectos();
          this.cargarDashboard();
          this.changeDetector.markForCheck();
        }
      });
  }


  aplicarFiltros(): void {
    if (this.filtrosForm.invalid) {
      return;
    }

    const valores = this.filtrosForm.getRawValue();

    this.filtrosActuales = {
      desde: this.formatearFecha(valores.desde),
      hasta: this.formatearFecha(valores.hasta),
      prioridad: valores.prioridad || undefined,
      motivo_estado: valores.motivo_estado || undefined,
      motivo_resolucion: valores.motivo_resolucion || undefined,
      grupo_resolutor: filtroGruposResolutores(valores.grupo_resolutor),

      // CONSERVAR PROYECTOS EXCLUIDOS
      proyectos_excluidos: this.proyectosExcluidos.length > 0
        ? [...this.proyectosExcluidos]
        : undefined
    };

    this.proyectoSeleccionado = null;
    this.identidadResolutorHoras = null;
    this.resolutorSeleccionado = null;
    this.descripcionSeleccionada = null;
    this.tiposIncidenteSeleccionados = [];
    this.periodoSeleccionado = null;
    this.detalleSeleccionadoId = null;
    this.detalleSeleccionadoTexto = null;
    this.ticketIdSeleccionado = null;

    this.reiniciarBusquedaDescripciones();
    this.reiniciarBusquedaDetalles();

    this.cargarOpcionesProyectos();
    this.cargarDashboard();
  }


  limpiarFiltros(): void {

    this.filtrosForm.reset({
      desde: null,
      hasta: null,
      prioridad: null,
      motivo_estado: null,
      motivo_resolucion: null,
      grupo_resolutor: [this.grupoResolutorPorDefecto]
    });

    // feat/mejoras-analisis-incidentes-gpt
    this.filtrosActuales = { grupo_resolutor: this.grupoResolutorPorDefecto };

    this.proyectosExcluidos = [];
    this.establecerFechasPorDefecto();

    this.proyectoSeleccionado = null;
    this.identidadResolutorHoras = null;
    this.resolutorSeleccionado = null;
    this.descripcionSeleccionada = null;

    // FILTROS DINAMICOS
    this.tiposIncidenteSeleccionados = [];
    this.periodoSeleccionado = null;
    this.ticketIdSeleccionado = null;
    this.detalleSeleccionadoId = null;
    this.detalleSeleccionadoTexto = null;

    // LIMPIAR BUSQUEDAS
    this.reiniciarBusquedaDescripciones();
    this.reiniciarBusquedaDetalles();

    // RECARGAR DATOS
    this.cargarOpcionesProyectos();
    this.cargarDashboard();
  }

  private formatearFecha(fecha: Date | null): string | undefined {
    if (!fecha) {
      return undefined;
    }
    const anio = fecha.getFullYear();
    const mes = String(fecha.getMonth() + 1).padStart(2, '0');
    const dia = String(fecha.getDate()).padStart(2, '0');
    return `${anio}-${mes}-${dia}`;
  }

  private registrarError(mensaje: string, error: unknown): void {
    console.error(mensaje, error);
    this.errorDashboard = 'Algunos elementos del dashboard no pudieron actualizarse.';
  }

  cargarKpis(solicitudActual: number = this.solicitudDashboard): void {
    this.cargandoKpis = true;
    this.incidentConsolidatedService
      .obtenerKpis({ ...this.filtrosActuales })
      .subscribe({
        next: (data) => {
          if (solicitudActual !== this.solicitudDashboard) {
            return;
          }
          this.kpis = data;
          this.cargandoKpis = false;
          this.changeDetector.markForCheck();
        },

        error: (error) => {
          if (solicitudActual !== this.solicitudDashboard) {
            return;
          }
          console.error('Error obteniendo KPIs:', error);
          this.errorKpis = 'No se pudieron actualizar los KPIs.';
          this.cargandoKpis = false;
          this.changeDetector.markForCheck();
        }
      });
  }

  // CARGAR NUMERO DE INCIDENTES POR MES
  cargarVolumenMensual(solicitudActual: number = this.solicitudDashboard): void {

    this.invalidarReporteMensual();
    const versionReporte = this.versionReporteMensual;
    this.cargandoVolumenMensual = true;

    const filtrosBase = filtrosReporteMensual(filtrosVisualesReporte(this.filtrosActuales));
    const filtrosConsulta = filtrosConsultaReporte(filtrosBase, this.filtrosActuales.grupo_resolutor);
    const disponibilidad = {
      fecha_min: this.opcionesFiltros.fecha_min,
      fecha_max: this.opcionesFiltros.fecha_max,
    };

    this.incidentConsolidatedService
      .obtenerVolumenMensual(filtrosConsulta)
      .pipe(timeout(30000))
      .subscribe({

        next: (data) => {

          // DESCARTAR RESPUESTAS OBSOLETAS
          if (solicitudActual !== this.solicitudDashboard || versionReporte !== this.versionReporteMensual || this.reporteMensualDestruido) {
            return;
          }

          this.volumenMensual = data;
          this.cargandoVolumenMensual = false;
          try {
            const fuente: SolicitudReporteConGrupos<IncidentReportR01IAIn> = structuredClone({
              reporte: 'R01' as const, filtros: filtrosConsulta,
              datos: { volumen: data, disponibilidad }
            });
            const reporte = crearReporteMensual(data, filtrosBase, disponibilidad, versionReporte, solicitudActual, new Date().toISOString());
            this.fuenteReporteMensual = reporte.total > 0 ? fuente : null;
            this.datosReporteMensual = reporte.total > 0 ? reporte : null;
            this.estadoReporteMensual = reporte.total > 0 ? 'preparando' : 'sin_datos';
          } catch (error) {
            this.estadoReporteMensual = 'error';
            this.errorReporteMensual = error instanceof Error ? error.message : 'No se pudieron validar los datos del reporte mensual.';
          }
          this.changeDetector.markForCheck();
        },

        error: (error) => {

          if (solicitudActual !== this.solicitudDashboard || versionReporte !== this.versionReporteMensual || this.reporteMensualDestruido) {
            return;
          }

          this.registrarError(
            'Error obteniendo volumen mensual:',
            error
          );

          this.cargandoVolumenMensual = false;
          this.estadoReporteMensual = 'error';
          this.errorReporteMensual = 'No se pudo cargar el volumen mensual. Reintenta la consulta.';
          this.changeDetector.markForCheck();
        }
      });
  }


  cargarProyectos(solicitudActual: number = this.solicitudDashboard): void {
    this.cargandoProyectos = true;
    this.incidentConsolidatedService
      .obtenerProyectos({ ...this.filtrosActuales })
      .subscribe({
        next: (data) => {
          if (solicitudActual !== this.solicitudDashboard) {
            return;
          }
          this.proyectos = data;
          this.cargandoProyectos = false;
          this.changeDetector.markForCheck();
        },
        error: (error) => {
          if (solicitudActual !== this.solicitudDashboard) {
            return;
          }
          this.registrarError('Error obteniendo proyectos:', error);
          this.cargandoProyectos = false;
          this.changeDetector.markForCheck();
        }
      });
  }



  // ====================================================
  // CARGAR DISTRIBUCION POR TIPO DE INCIDENTE
  // ====================================================

  cargarTipos(
    solicitudActual: number = this.solicitudDashboard
  ): void {

    this.cargandoTipos = true;

    const filtrosBase: IncidentConsolidatedMultiDashboardFilters = {
      ...this.filtrosActuales,
      tipo_incidente: undefined
    };

    this.incidentConsolidatedService
      .obtenerTipos(filtrosBase)
      .subscribe({

        next: (data) => {

          if (
            solicitudActual !== this.solicitudDashboard
          ) {
            return;
          }

          this.tipos = data;

          this.tiposGrafico = data.map(item => ({
            categoria: item.tipo_incidente,
            cantidad: item.cantidad
          }));

          this.cargandoTipos = false;

          this.changeDetector.markForCheck();
        },

        error: (error) => {

          if (
            solicitudActual !== this.solicitudDashboard
          ) {
            return;
          }

          this.registrarError(
            'Error obteniendo tipos de incidentes:',
            error
          );

          this.cargandoTipos = false;

          this.changeDetector.markForCheck();
        }

      });
  }


  cargarPrioridades(solicitudActual: number = this.solicitudDashboard): void {
    this.cargandoPrioridades = true;
    this.incidentConsolidatedService
      .obtenerPrioridades({ ...this.filtrosActuales })
      .subscribe({
        next: (data) => {
          if (solicitudActual !== this.solicitudDashboard) {
            return;
          }
          this.prioridades = data;
          this.prioridadesGrafico = data.map(item => ({
            categoria: item.prioridad,
            cantidad: item.cantidad
          }));
          this.cargandoPrioridades = false;
          this.changeDetector.markForCheck();
        },

        error: (error) => {
          if (solicitudActual !== this.solicitudDashboard) {
            return;
          }
          this.registrarError(
            'Error obteniendo prioridades:',
            error
          );
          this.cargandoPrioridades = false;
          this.changeDetector.markForCheck();
        }
      });
  }

  cargarTopProyectos(solicitudActual: number = this.solicitudDashboard): void {
    this.cargandoTopProyectos = true;
    this.incidentConsolidatedService
      .obtenerTopProyectos({ ...this.filtrosActuales })
      .subscribe({
        next: (data) => {
          if (solicitudActual !== this.solicitudDashboard) {
            return;
          }
          this.topProyectos = data;
          this.cargandoTopProyectos = false;
          this.changeDetector.markForCheck();
        },

        error: (error) => {
          if (solicitudActual !== this.solicitudDashboard) {
            return;
          }
          this.registrarError('Error obteniendo Top 10 proyectos:', error);
          this.cargandoTopProyectos = false;
          this.changeDetector.markForCheck();
        }
      });
  }

  cargarPrioridadMensual(solicitudActual: number = this.solicitudDashboard): void {
    this.cargandoPrioridadMensual = true;
    this.incidentConsolidatedService
      .obtenerPrioridadMensual({ ...this.filtrosActuales })
      .subscribe({
        next: (data) => {
          if (solicitudActual !== this.solicitudDashboard) {
            return;
          }
          this.prioridadMensual = data;
          this.cargandoPrioridadMensual = false;
          this.changeDetector.markForCheck();
        },
        error: (error) => {
          if (solicitudActual !== this.solicitudDashboard) {
            return;
          }
          this.registrarError('Error obteniendo prioridad mensual:', error);
          this.cargandoPrioridadMensual = false;
          this.changeDetector.markForCheck();
        }

      });

  }



  //Filtro Proyectos
  cargarOpcionesProyectos(): void {

    const solicitudActual = ++this.solicitudOpcionesProyectos;

    const filtrosBase: IncidentConsolidatedMultiDashboardFilters = {
      ...this.filtrosActuales,
      proyecto: undefined,
      proyectos_excluidos: undefined,
      ticket_id: undefined
    };

    this.incidentConsolidatedService
      .obtenerProyectos(filtrosBase)
      .subscribe({

        next: (data) => {

          if (solicitudActual !== this.solicitudOpcionesProyectos) {
            return;
          }

          this.opcionesProyectos = [
            ...new Set(
              data.map(item => item.proyecto)
            )
          ];

          this.changeDetector.markForCheck();
        },

        error: (error) => {

          if (solicitudActual !== this.solicitudOpcionesProyectos) {
            return;
          }

          console.error('Error obteniendo opciones de proyectos:', error);
          this.opcionesProyectos = [];
          this.changeDetector.markForCheck();
        }
      });
  }



  cambiarProyecto(proyecto: string | null): void {

    if (this.proyectoSeleccionado === proyecto) {
      return;
    }

    if (proyecto) {
      const claveProyecto = proyecto.trim().toLocaleLowerCase();
      this.proyectosExcluidos = this.proyectosExcluidos.filter(excluido => excluido.trim().toLocaleLowerCase() !== claveProyecto);
    }

    this.proyectoSeleccionado = proyecto;

    this.filtrosActuales = {
      ...this.filtrosActuales,
      proyecto: proyecto ?? undefined,

      proyectos_excluidos: this.proyectosExcluidos.length > 0
        ? [...this.proyectosExcluidos]
        : undefined
    };

    this.reiniciarBusquedaDescripciones();
    this.reiniciarBusquedaDetalles();

    this.cargarDashboard();
  }


  cargarRendimientoResolutores(solicitudActual: number = this.solicitudDashboard): void {
    const solicitudTabla = ++this.solicitudRendimientoResolutores;
    this.cargandoRendimientoResolutores = true;
    this.incidentConsolidatedService
      .obtenerRendimientoResolutores(
        filtrosMetrica(this.filtrosActuales, this.metricaResolutores, this.identidadResolutorHoras),
        this.paginaResolutores,
        this.tamanoResolutores, this.metricaResolutores
      )
      .subscribe({

        next: (data) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudTabla !== this.solicitudRendimientoResolutores
          ) {
            return;
          }

          this.rendimientoResolutores = data;
          this.cargandoRendimientoResolutores = false;
          this.changeDetector.markForCheck();
        },

        error: (error) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudTabla !== this.solicitudRendimientoResolutores
          ) {
            return;
          }

          if (this.metricaResolutores === 'horas') this.rendimientoResolutores = null;
          this.registrarError(
            'Error obteniendo rendimiento por resolutor:',
            error
          );

          this.cargandoRendimientoResolutores = false;
          this.changeDetector.markForCheck();
        }
      });
  }

  cambiarPaginaResolutores(evento: {
    pagina: number;
    tamano: number;
  }): void {

    if (
      this.paginaResolutores === evento.pagina &&
      this.tamanoResolutores === evento.tamano
    ) {
      return;
    }

    this.paginaResolutores = evento.pagina;
    this.tamanoResolutores = evento.tamano;

    this.cargarRendimientoResolutores();
  }

  // FILTRO GLOBAL POR RESOLUTOR
  cambiarResolutor(resolutor: string | null): void {
    const identidad = this.metricaResolutores === 'horas' && resolutor
      ? identidadDesdeHoras(resolutor, this.rendimientoResolutores) : null;
    const seleccion = identidad ? nombreAsignado(identidad) : resolutor;
    if (this.resolutorSeleccionado === seleccion &&
      (this.metricaResolutores === 'tickets' ||
        this.identidadResolutorHoras?.nombre_resolutor === identidad?.nombre_resolutor)) return;
    this.identidadResolutorHoras = identidad;
    this.resolutorSeleccionado = seleccion;

    this.filtrosActuales = {
      ...this.filtrosActuales,
      nombre_resolutor: seleccion ?? undefined
    };

    this.reiniciarBusquedaDescripciones();
    this.reiniciarBusquedaDetalles();
    this.cargarOpcionesProyectos();
    this.cargarDashboard();
  }

  cargarExploradorDescripciones(
    solicitudActual: number = this.solicitudDashboard
  ): void {
    const solicitudTabla = ++this.solicitudExploradorDescripciones;
    this.cargandoExploradorDescripciones = true;

    this.incidentConsolidatedService
      .obtenerExploradorDescripciones(
        { ...this.filtrosActuales },
        this.paginaDescripciones,
        this.tamanoDescripciones,
        this.busquedaDescripcion
      )
      .subscribe({
        next: (data) => {
          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudTabla !== this.solicitudExploradorDescripciones
          ) {
            return;
          }

          this.exploradorDescripciones = data;
          this.cargandoExploradorDescripciones = false;

          this.changeDetector.markForCheck();
        },

        error: (error) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudTabla !== this.solicitudExploradorDescripciones
          ) {
            return;
          }

          this.registrarError(
            'Error obteniendo explorador por descripciones:',
            error
          );

          this.cargandoExploradorDescripciones = false;
          this.exploradorDescripciones = null;

          this.changeDetector.markForCheck();
        }
      });
  }

  cambiarPaginaDescripciones(evento: {
    pagina: number;
    tamano: number;
  }): void {

    if (
      this.paginaDescripciones === evento.pagina &&
      this.tamanoDescripciones === evento.tamano
    ) {
      return;
    }

    this.paginaDescripciones = evento.pagina;
    this.tamanoDescripciones = evento.tamano;

    this.cargarExploradorDescripciones();
  }

  cambiarBusquedaDescripciones(busqueda: string): void {

    // La mitigación corresponde al Top visible bajo la búsqueda vigente.
    ++this.solicitudMitigacionIA;
    this.consultaMitigacionIA?.unsubscribe();
    this.mitigacionIA = null;
    this.errorMitigacionIA = null;
    this.cargandoMitigacionIA = false;
    this.busquedaDescripcion = busqueda;
    this.paginaDescripciones = 1;

    // INVALIDAR RESPUESTAS DE BUSQUEDAS ANTERIORES
    this.solicitudExploradorDescripciones++;
    this.cargandoExploradorDescripciones = true;

    if (this.temporizadorBusquedaDescripciones !== null) {
      clearTimeout(this.temporizadorBusquedaDescripciones);
    }

    this.temporizadorBusquedaDescripciones = setTimeout(() => {

      this.temporizadorBusquedaDescripciones = null;

      this.cargarExploradorDescripciones();

    }, 300);

    this.changeDetector.markForCheck();
  }

  // FILTRO GLOBAL POR DESCRIPCION
  cambiarDescripcion(descripcion: string | null): void {

    if (this.descripcionSeleccionada === descripcion) {
      return;
    }

    this.descripcionSeleccionada = descripcion;

    this.filtrosActuales = {
      ...this.filtrosActuales,
      descripcion: descripcion ?? undefined
    };

    this.reiniciarBusquedaDescripciones();
    this.reiniciarBusquedaDetalles();
    this.cargarOpcionesProyectos();
    this.cargarDashboard();
  }


  private reiniciarBusquedaDescripciones(): void {

    if (this.temporizadorBusquedaDescripciones !== null) {
      clearTimeout(this.temporizadorBusquedaDescripciones);
      this.temporizadorBusquedaDescripciones = null;
    }

    this.busquedaDescripcion = '';
  }


  // CARGAR TABLA DETALLE DE EVENTOS TECNICOS
  cargarDetalleEventosTecnicos(
    solicitudActual: number = this.solicitudDashboard
  ): void {

    const solicitudTabla =
      ++this.solicitudDetalleEventosTecnicos;
    this.cargandoDetalleEventosTecnicos = true;


    // EXCLUIR SOLO EL FILTRO PROPIO DE LA TABLA
    const filtrosBase: IncidentConsolidatedMultiDashboardFilters = {
      ...this.filtrosActuales,
      detalle_id: undefined
    };


    // REALIZAR PETICION
    this.incidentConsolidatedService
      .obtenerDetalleEventosTecnicos(
        filtrosBase,
        this.paginaDetalles,
        this.tamanoDetalles,
        this.busquedaDetalles
      )
      .subscribe({

        next: (data) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudTabla !== this.solicitudDetalleEventosTecnicos
          ) {
            return;
          }

          this.detalleEventosTecnicos = data;
          this.cargandoDetalleEventosTecnicos = false;
          this.changeDetector.markForCheck();
        },


        error: (error) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudTabla !== this.solicitudDetalleEventosTecnicos
          ) {
            return;
          }

          this.registrarError(
            'Error obteniendo detalle de eventos técnicos:',
            error
          );

          this.cargandoDetalleEventosTecnicos = false;
          this.detalleEventosTecnicos = null;
          this.changeDetector.markForCheck();
        }
      });

  }


  cambiarPaginaDetalles(evento: {
    pagina: number;
    tamano: number;
  }): void {

    if (
      this.paginaDetalles === evento.pagina &&
      this.tamanoDetalles === evento.tamano
    ) {
      return;
    }

    this.paginaDetalles = evento.pagina;
    this.tamanoDetalles = evento.tamano;

    this.cargarDetalleEventosTecnicos();
  }


  cambiarBusquedaDetalles(busqueda: string): void {

    this.busquedaDetalles = busqueda;
    this.paginaDetalles = 1;

    // INVALIDAR RESPUESTAS ANTERIORES
    this.solicitudDetalleEventosTecnicos++;
    this.cargandoDetalleEventosTecnicos = true;

    if (this.temporizadorBusquedaDetalles !== null) {
      clearTimeout(this.temporizadorBusquedaDetalles);
    }

    this.temporizadorBusquedaDetalles = setTimeout(() => {
      this.temporizadorBusquedaDetalles = null;
      this.cargarDetalleEventosTecnicos();
    }, 300);

    this.changeDetector.markForCheck();
  }

  private reiniciarBusquedaDetalles(): void {

    if (this.temporizadorBusquedaDetalles !== null) {
      clearTimeout(this.temporizadorBusquedaDetalles);
      this.temporizadorBusquedaDetalles = null;
    }

    this.busquedaDetalles = '';
  }

  cargarIncidentesPorcentajes(
    solicitudActual: number = this.solicitudDashboard
  ): void {

    const solicitudGrafico = ++this.solicitudIncidentesPorcentajes;

    this.cargandoIncidentesPorcentajes = true;

    this.incidentConsolidatedService
      .obtenerIncidentesPorcentajes(
        { ...this.filtrosActuales },
        this.limiteIncidentesPorcentajes
      )
      .subscribe({

        next: (data) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudGrafico !== this.solicitudIncidentesPorcentajes
          ) {
            return;
          }

          this.incidentesPorcentajes = data;
          this.cargandoIncidentesPorcentajes = false;

          this.changeDetector.markForCheck();
        },

        error: (error) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudGrafico !== this.solicitudIncidentesPorcentajes
          ) {
            return;
          }

          this.registrarError(
            'Error obteniendo incidentes por porcentajes:',
            error
          );

          this.incidentesPorcentajes = null;
          this.cargandoIncidentesPorcentajes = false;

          this.changeDetector.markForCheck();
        }
      });
  }


  cambiarLimiteIncidentesPorcentajes(limite: number): void {
    if (this.limiteIncidentesPorcentajes === limite) {
      return;
    }

    this.limiteIncidentesPorcentajes = limite;
    this.cargarIncidentesPorcentajes();
  }

  cargarTopDescripcionesProyectos(
    solicitudActual: number = this.solicitudDashboard
  ): void {

    const solicitudGrafico = ++this.solicitudTopDescripcionesProyectos;
    this.cargandoTopDescripcionesProyectos = true;
    this.incidentConsolidatedService
      .obtenerTopDescripcionesProyectos({
        ...this.filtrosActuales
      })
      .subscribe({

        next: (data) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudGrafico !== this.solicitudTopDescripcionesProyectos
          ) {
            return;
          }

          this.topDescripcionesProyectos = data;
          this.cargandoTopDescripcionesProyectos = false;

          this.changeDetector.markForCheck();
        },

        error: (error) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudGrafico !== this.solicitudTopDescripcionesProyectos
          ) {
            return;
          }

          this.registrarError(
            'Error obteniendo Top 10 por descripción y proyecto:',
            error
          );

          this.topDescripcionesProyectos = null;
          this.cargandoTopDescripcionesProyectos = false;

          this.changeDetector.markForCheck();
        }
      });
  }


  cargarTopDetalles(
    solicitudActual: number = this.solicitudDashboard
  ): void {

    const solicitudGrafico = ++this.solicitudTopDetalles;

    this.cargandoTopDetalles = true;

    this.incidentConsolidatedService
      .obtenerTopDetalles({
        ...this.filtrosActuales
      })
      .subscribe({

        next: (data) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudGrafico !== this.solicitudTopDetalles
          ) {
            return;
          }

          this.topDetalles = data;
          this.cargandoTopDetalles = false;

          this.changeDetector.markForCheck();
        },

        error: (error) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudGrafico !== this.solicitudTopDetalles
          ) {
            return;
          }

          this.registrarError(
            'Error obteniendo Top 10 por detalle:',
            error
          );

          this.topDetalles = null;
          this.cargandoTopDetalles = false;

          this.changeDetector.markForCheck();
        }
      });
  }



  // NUMERO DE TICKETS POR RESOLUTOR
  cargarTicketsPorResolutor(
    solicitudActual: number = this.solicitudDashboard
  ): void {

    const solicitudGrafico = ++this.solicitudTicketsPorResolutor;

    this.cargandoTicketsPorResolutor = true;

    this.incidentConsolidatedService
      .obtenerTicketsPorResolutor(
        filtrosMetrica(this.filtrosActuales, this.metricaResolutores, this.identidadResolutorHoras),
        this.limiteTicketsPorResolutor, this.metricaResolutores
      )
      .subscribe({

        next: (data) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudGrafico !== this.solicitudTicketsPorResolutor
          ) {
            return;
          }

          this.ticketsPorResolutor = data;
          this.cargandoTicketsPorResolutor = false;

          this.changeDetector.markForCheck();
        },

        error: (error) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudGrafico !== this.solicitudTicketsPorResolutor
          ) {
            return;
          }

          this.registrarError(
            'Error obteniendo número de tickets por resolutor:',
            error
          );

          this.ticketsPorResolutor = null;
          this.cargandoTicketsPorResolutor = false;

          this.changeDetector.markForCheck();
        }
      });
  }


  cambiarLimiteTicketsPorResolutor(limite: number): void {

    if (this.limiteTicketsPorResolutor === limite) {
      return;
    }

    this.limiteTicketsPorResolutor = limite;

    this.cargarTicketsPorResolutor();
  }

  // NAVEGACION INTERNA DEL DASHBOARD
  irASeccion(idSeccion: string): void {
    const contenedor = this.elementRef.nativeElement;
    const seccion = contenedor.querySelector<HTMLElement>(
      `#${idSeccion}`
    );
    const headerMaster = contenedor.querySelector<HTMLElement>(
      '.header-master'
    );
    if (!seccion || !headerMaster) {
      return;
    }
    const alturaHeader = Math.ceil(
      headerMaster.getBoundingClientRect().height
    );
    seccion.style.scrollMarginTop =
      `${alturaHeader + 20}px`;
    seccion.scrollIntoView({
      behavior: 'smooth',
      block: 'start',
      inline: 'nearest'
    });
  }

  // CONVERTIR FECHA DEL BACKEND A DATE

  private convertirFecha(fecha: string | null): Date | null {

    if (!fecha) {
      return null;
    }

    const [anio, mes, dia] = fecha.split('-').map(Number);

    return new Date(anio, mes - 1, dia);
  }

  // ESTABLECER RANGO DISPONIBLE POR DEFECTO
  private establecerFechasPorDefecto(): void {

    const desde = this.convertirFecha(
      this.opcionesFiltros.fecha_min
    );

    const hasta = this.convertirFecha(
      this.opcionesFiltros.fecha_max
    );

    // ACTUALIZAR LOS DATEPICKERS
    this.filtrosForm.patchValue(
      {
        desde,
        hasta
      },
      { emitEvent: false }
    );

    // ACTUALIZAR FILTROS QUE SE ENVIAN AL BACKEND
    this.filtrosActuales = {
      ...this.filtrosActuales,
      desde: desde ? this.formatearFecha(desde) : undefined,
      hasta: hasta ? this.formatearFecha(hasta) : undefined
    };
  }





  cambiarTiposIncidente(tipos: string[]): void {

    // VALIDAR TIPOS VISIBLES Y SELECCIONES PREVIAS
    const tiposPermitidos = new Set([
      ...this.tiposGrafico.map(item => item.categoria),
      ...this.tiposIncidenteSeleccionados
    ]);

    // NORMALIZAR Y ELIMINAR DUPLICADOS
    const seleccion = [
      ...new Set(
        tipos
          .map(tipo => tipo.trim())
          .filter(tipo =>
            tipo.length > 0 &&
            tiposPermitidos.has(tipo)
          )
      )
    ];

    // EVITAR CONSULTAS INNECESARIAS
    const anteriores = new Set(
      this.tiposIncidenteSeleccionados
    );

    const mismaSeleccion =
      anteriores.size === seleccion.length &&
      seleccion.every(tipo => anteriores.has(tipo));

    if (mismaSeleccion) {
      return;
    }

    this.tiposIncidenteSeleccionados = seleccion;

    this.filtrosActuales = {
      ...this.filtrosActuales,

      tipo_incidente: seleccion.length > 0
        ? [...seleccion]
        : undefined
    };
    this.reiniciarBusquedaDescripciones();
    this.reiniciarBusquedaDetalles();
    this.cargarOpcionesProyectos();
    this.cargarDashboard();
  }

  quitarTipoIncidente(tipo: string): void {

    this.cambiarTiposIncidente(
      this.tiposIncidenteSeleccionados.filter(
        seleccionado => seleccionado !== tipo
      )
    );

  }


  // CAMBIAR FILTRO DINAMICO MENSUAL
  cambiarPeriodo(periodo: string | null): void {

    // VALIDAR FORMATO ANTES DE ENVIAR AL BACKEND
    if (
      periodo !== null &&
      !/^(19|20)\d{2}-(0[1-9]|1[0-2])$/.test(periodo)
    ) {
      console.error(
        'Formato de periodo inválido:',
        periodo
      );
      return;
    }


    if (this.periodoSeleccionado === periodo) {
      return;
    }

    this.periodoSeleccionado = periodo;

    this.filtrosActuales = {
      ...this.filtrosActuales,

      periodo: periodo ?? undefined
    };

    this.reiniciarBusquedaDescripciones();
    this.reiniciarBusquedaDetalles();
    this.cargarOpcionesProyectos();
    this.cargarDashboard();
  }


  // FILTRO DINAMICO - CAMBIAR DETALLE TECNICO
  cambiarDetalleTecnico(
    fila: IncidentConsolidatedDetalleEventoItem | null
  ): void {
    const nuevoId = fila?.detalle_id ?? null;
    const nuevoTexto = fila?.detalle ?? null;
    if (
      this.detalleSeleccionadoId === nuevoId &&
      this.detalleSeleccionadoTexto === nuevoTexto
    ) {
      return;
    }

    this.detalleSeleccionadoId = nuevoId;
    this.detalleSeleccionadoTexto = nuevoTexto;
    this.filtrosActuales = {
      ...this.filtrosActuales,

      detalle_id: nuevoId ?? undefined
    };

    this.reiniciarBusquedaDescripciones();
    this.reiniciarBusquedaDetalles();
    this.cargarOpcionesProyectos();
    this.cargarDashboard();

  }


  get mostrarMesesEnEjeXResolutores(): boolean {

    const f = this.filtrosActuales;
    const fechasPersonalizadas =
      (
        !!f.desde &&
        f.desde !== this.opcionesFiltros.fecha_min
      ) ||
      (
        !!f.hasta &&
        f.hasta !== this.opcionesFiltros.fecha_max
      );

    return Boolean(
      fechasPersonalizadas ||
      f.prioridad ||
      f.motivo_estado ||
      f.motivo_resolucion ||
      f.grupo_resolutor ||
      f.proyecto ||
      f.nombre_resolutor ||
      f.descripcion ||
      f.periodo ||
      f.tipo_incidente?.length ||
      f.detalle_id ||
      f.proyectos_excluidos?.length ||
      f.ticket_id
    );
  }



  // FILTRO GLOBAL - EXCLUSION MULTIPLE DE PROYECTOS
  cambiarProyectosExcluidos(proyectos: string[]): void {

    // NORMALIZAR PROYECTOS Y ELIMINAR DUPLICADOS
    const vistos = new Set<string>();
    const seleccion: string[] = [];

    for (const proyecto of proyectos) {

      const nombre = proyecto.trim();
      const clave = nombre.toLocaleLowerCase();

      if (!nombre || vistos.has(clave)) {
        continue;
      }

      vistos.add(clave);
      seleccion.push(nombre);
    }

    // EVITAR CONSULTAS INNECESARIAS
    const anteriores = new Set(
      this.proyectosExcluidos.map(
        proyecto => proyecto.trim().toLocaleLowerCase()
      )
    );

    const mismaSeleccion =
      anteriores.size === seleccion.length &&
      seleccion.every(
        proyecto =>
          anteriores.has(proyecto.toLocaleLowerCase())
      );

    if (mismaSeleccion) {
      return;
    }

    this.proyectosExcluidos = seleccion;

    if (this.proyectoSeleccionado) {

      const proyectoActual =
        this.proyectoSeleccionado.trim().toLocaleLowerCase();

      const proyectoExcluido = seleccion.some(
        proyecto =>
          proyecto.toLocaleLowerCase() === proyectoActual
      );

      if (proyectoExcluido) {
        this.proyectoSeleccionado = null;
      }
    }

    // ACTUALIZAR FILTROS GLOBALES
    this.filtrosActuales = {
      ...this.filtrosActuales,

      proyecto: this.proyectoSeleccionado ?? undefined,

      proyectos_excluidos: seleccion.length > 0
        ? [...seleccion]
        : undefined
    };

    this.reiniciarBusquedaDescripciones();
    this.reiniciarBusquedaDetalles();

    // INVALIDAR RESPUESTAS ANTERIORES
    this.solicitudDashboard++;
    this.invalidarReporteMensual();
    this.sincronizarReporteProyectos();
    this.sincronizarReporteProyectoMensual();
    this.sincronizarReporteAlertas();

    // AGRUPAR CAMBIOS RAPIDOS DE LOS CHECKBOXES
    if (this.temporizadorExclusiones !== null) {
      clearTimeout(this.temporizadorExclusiones);
    }

    this.temporizadorExclusiones = setTimeout(() => {

      this.temporizadorExclusiones = null;

      // RECARGAR TODOS LOS COMPONENTES
      this.cargarDashboard();

    }, 300);

    this.changeDetector.markForCheck();
  }



  cambiarPaginaTickets(evento: {
    pagina: number;
    tamano: number;
  }): void {

    if (
      this.paginaTickets === evento.pagina &&
      this.tamanoTickets === evento.tamano
    ) {
      return;
    }

    this.paginaTickets = evento.pagina;
    this.tamanoTickets = evento.tamano;

    this.cargarTickets();
  }


  cargarTickets(
    solicitudActual: number = this.solicitudDashboard
  ): void {

    const solicitudTabla = ++this.solicitudTickets;

    this.cargandoTickets = true;
    this.errorTickets = null;

    this.incidentConsolidatedService
      .obtenerTickets(
        { ...this.filtrosActuales },
        this.paginaTickets,
        this.tamanoTickets
      )
      .subscribe({

        next: (data) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudTabla !== this.solicitudTickets
          ) {
            return;
          }

          this.ticketsDetalle = data;
          this.cargandoTickets = false;
          this.errorTickets = null;

          this.changeDetector.markForCheck();
        },

        error: (error) => {

          if (
            solicitudActual !== this.solicitudDashboard ||
            solicitudTabla !== this.solicitudTickets
          ) {
            return;
          }

          console.error(
            'Error obteniendo tabla de tickets:',
            error
          );

          this.ticketsDetalle = null;
          this.cargandoTickets = false;

          this.errorTickets =
            'No se pudieron cargar los tickets.';

          this.changeDetector.markForCheck();
        }

      });
  }


  // FILTRO DINÁMICO POR TICKET ID
  cambiarTicketId(ticketId: string | null): void {

    const nuevoTicketId = ticketId?.trim() || null;

    if (this.ticketIdSeleccionado === nuevoTicketId) {
      return;
    }

    this.ticketIdSeleccionado = nuevoTicketId;

    // CONSERVAR TODOS LOS DEMÁS FILTROS
    this.filtrosActuales = {
      ...this.filtrosActuales,
      ticket_id: nuevoTicketId ?? undefined
    };

    // REINICIAR BUSQUEDAS LOCALES EXISTENTES
    this.reiniciarBusquedaDescripciones();
    this.reiniciarBusquedaDetalles();

    // RECARGAR KPIS, GRAFICOS Y TABLAS
    this.cargarDashboard();
  }

}










