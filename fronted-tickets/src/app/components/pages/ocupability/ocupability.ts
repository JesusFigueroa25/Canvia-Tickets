import { Component, OnInit, OnDestroy, ChangeDetectorRef, HostListener, ElementRef, ViewChild } from '@angular/core';
import { Observable, Subscription, Subject, firstValueFrom, takeUntil, timeout } from 'rxjs';
import { toPng } from 'html-to-image';
import { OcupabilityReportData, fechaLima, validarTablaReporte } from '../../charts/Ocupability/ocupability-report/ocupability-report.utils';
import {
  TicketsOcupabilidadFiltros, TicketsOcupabilidadFiltrosOut, TicketsOcupabilidadKPIOut,
  TicketsOcupabilidadConsultaTabla, TicketsOcupabilidadTablaOut, TicketsOcupabilidadGraficoOut,
  OcupabilidadDimension, TicketsOcupabilidadSemana, TicketsReportTimesVolumenItem,
  TicketsOcupabilidadConsultaExplorador, TicketsOcupabilidadTicketsOut, TicketsOcupabilidadIntervencionesOut
} from '../../../models/tickets-report-times';
import { TicketsReportTimesService } from '../../../services/tickets-report-times.service';
import { formatearTiempo } from '../../../utils/formatear-tiempo';
import { nombreMes, numero, entero, normalizar, semanasDisponibles } from '../../charts/Ocupability/ocupability.utils';

type Recurso = 'filtros' | 'kpis' | 'volumen' | 'graficoResolutor' | 'graficoProyecto' | 'resolutor' | 'proyecto' | 'explorador' | 'intervenciones';
interface Estado<T> { datos: T | null; cargando: boolean; error: string | null; }
const estado = <T>(): Estado<T> => ({ datos: null, cargando: false, error: null });
const consultaInicial = (): TicketsOcupabilidadConsultaTabla => ({ granularidad: 'mensual', pagina: 1, tamano: 25, buscar: '' });
@Component({ selector: 'app-ocupability', standalone: false, templateUrl: './ocupability.html', styleUrl: './ocupability.css' })
export class Ocupability implements OnInit, OnDestroy {
  readonly grupo = 'BASE DE DATOS Y EBS' as const;
  readonly formatearTiempo = formatearTiempo;
  readonly numero = numero;
  readonly entero = entero;
  readonly nombreMes = nombreMes;
  filtros = estado<TicketsOcupabilidadFiltrosOut>();
  kpis = estado<TicketsOcupabilidadKPIOut>();
  volumen = estado<TicketsReportTimesVolumenItem[]>();
  graficoResolutor = estado<TicketsOcupabilidadGraficoOut>();
  graficoProyecto = estado<TicketsOcupabilidadGraficoOut>();
  resolutor = estado<TicketsOcupabilidadTablaOut>();
  proyecto = estado<TicketsOcupabilidadTablaOut>();
  consultaResolutor: TicketsOcupabilidadConsultaTabla = {
    granularidad: 'semanal',
    pagina: 1,
    tamano: 50,
    buscar: ''
  };

  consultaProyecto = consultaInicial();
  explorador = estado<TicketsOcupabilidadTicketsOut>();
  intervenciones = estado<TicketsOcupabilidadIntervencionesOut>();
  consultaExplorador: TicketsOcupabilidadConsultaExplorador = { pagina: 1, tamano: 25, buscar_ticket: '' };
  ticketSeleccionado: string | null = null;
  prioridad = '';
  desde = ''; hasta = ''; proyectos: string[] = [];
  fechaDesde: Date | null = null;
  fechaHasta: Date | null = null;
  busquedaProyecto = '';
  graficoExpandido: string | null = null;
  errorPantallaCompleta = '';
  aplicados: TicketsOcupabilidadFiltros = { grupo_resolutor: this.grupo, todos_proyectos: true };
  semanas: TicketsOcupabilidadSemana[] = [];
  errorFiltro = '';
  private subs = new Map<Recurso, Subscription>();
  constructor(private readonly servicio: TicketsReportTimesService, private readonly cdr: ChangeDetectorRef) { }
  ngOnInit(): void { this.cargarFiltros(); }
  ngOnDestroy(): void {
    this.reporteDestruido = true;
    this.invalidarReporteOcupabilidad();
    this.cancelarReporte.complete();
    this.subs.forEach(s => s.unsubscribe());
  }
  private pedir<T>(clave: Recurso, destino: Estado<T>, obs: Observable<T>, alRecibir?: (v: T) => void): void {
    if (clave === 'filtros' || clave === 'kpis' || clave === 'resolutor') this.invalidarReporteOcupabilidad();
    this.subs.get(clave)?.unsubscribe();
    destino.datos = null; destino.error = null; destino.cargando = true;
    const sub = obs.subscribe({
      next: v => { destino.datos = v; destino.cargando = false; alRecibir?.(v); this.cdr.markForCheck(); },
      error: () => { destino.cargando = false; destino.error = 'No se pudo cargar la información.'; this.cdr.markForCheck(); }
    });
    this.subs.set(clave, sub);
  }
  cargarFiltros(): void {
    this.pedir('filtros', this.filtros, this.servicio.obtenerFiltrosOcupabilidad(), f => {
      // Inicio: año de la última actividad, hasta la última fecha importada.
      this.hasta = f.fecha_max ?? ''; this.desde = this.hasta ? `${this.hasta.slice(0, 4)}-01-01` : '';
      if (f.fecha_min && this.desde && f.fecha_min > this.desde) this.desde = f.fecha_min;
      this.prioridad = ''; this.proyectos = []; this.busquedaProyecto = ''; this.sincronizarFechas(); this.aplicarFiltros();
    });
  }
  aplicarFiltros(): void {
    this.errorFiltro = '';
    if (!this.desde || !this.hasta) { this.errorFiltro = 'Selecciona fechas válidas.'; return; }
    if (this.desde && this.hasta && this.desde > this.hasta) { this.errorFiltro = 'La fecha Desde no puede superar Hasta.'; return; }
    if (this.proyectos.length > 200) { this.errorFiltro = 'Seleccione como máximo 200 proyectos.'; return; }
    if (this.prioridad && !(this.filtros.datos?.prioridades ?? []).includes(this.prioridad)) {
      this.errorFiltro = 'Selecciona una prioridad válida.'; return;
    }
    this.aplicados = {
      desde: this.desde || undefined, hasta: this.hasta || undefined, grupo_resolutor: this.grupo,
      prioridad: this.prioridad || undefined, proyectos: [...this.proyectos], todos_proyectos: !this.proyectos.length
    };
    this.actualizarSemanas(); this.cargarVolumen(); this.cargarDetalle();
  }
  limpiarFiltros(): void {
    this.desde = this.filtros.datos?.fecha_min ?? ''; this.hasta = this.filtros.datos?.fecha_max ?? ''; this.prioridad = ''; this.proyectos = []; this.busquedaProyecto = ''; this.sincronizarFechas(); this.aplicarFiltros();
  }
  seleccionarMes(periodo: string): void {
    const actual = this.aplicados.periodo;
    const siguiente = actual === periodo ? undefined : periodo || undefined;
    if (actual === siguiente) return;
    this.aplicados = { ...this.aplicados, periodo: siguiente }; this.actualizarSemanas(); this.cargarDetalle();
  }
  private actualizarSemanas(): void {
    this.semanas = semanasDisponibles(this.filtros.datos?.semanas ?? [], this.aplicados);
    const ajustar = (q: TicketsOcupabilidadConsultaTabla): TicketsOcupabilidadConsultaTabla => ({
      ...q, pagina: 1,
      semana_desde: q.granularidad === 'semanal' ? (this.semanas.some(s => s.desde === q.semana_desde) ? q.semana_desde : this.semanas[this.semanas.length - 1]?.desde) : undefined
    });
    this.consultaResolutor = ajustar(this.consultaResolutor); this.consultaProyecto = ajustar(this.consultaProyecto);
  }
  cargarVolumen(): void { this.pedir('volumen', this.volumen, this.servicio.obtenerVolumenMensualOcupabilidad(this.aplicados)); }
  cargarKpis(): void { this.pedir('kpis', this.kpis, this.servicio.obtenerKpisOcupabilidad(this.aplicados)); }
  cargarGraficoResolutor(): void { this.pedir('graficoResolutor', this.graficoResolutor, this.servicio.obtenerOcupabilidadResolutoresGrafico(this.aplicados)); }
  cargarGraficoProyecto(): void { this.pedir('graficoProyecto', this.graficoProyecto, this.servicio.obtenerOcupabilidadProyectosGrafico(this.aplicados)); }
  private cargarDetalle(): void {
    this.cargarKpis(); this.cargarGraficoResolutor(); this.cargarGraficoProyecto();
    this.cargarTabla('resolutor'); this.cargarTabla('proyecto');
    this.consultaExplorador = { ...this.consultaExplorador, pagina: 1 };
    this.cargarExplorador();
  }

  // El explorador usa filtros globales y mes activo, no las semanas ni búsquedas de las matrices.
  cargarExplorador(): void {
    this.cerrarDetalleExplorador();
    this.pedir('explorador', this.explorador,
      this.servicio.obtenerTicketsOcupabilidad(this.aplicados, this.consultaExplorador));
  }

  cambiarConsultaExplorador(q: TicketsOcupabilidadConsultaExplorador): void {
    const buscar_ticket = q.buscar_ticket.trim();
    if (!Number.isInteger(q.pagina) || q.pagina < 1 || !Number.isInteger(q.tamano) ||
      q.tamano < 1 || q.tamano > 100 || buscar_ticket.length > 20) return;
    const reiniciar = q.tamano !== this.consultaExplorador.tamano || buscar_ticket !== this.consultaExplorador.buscar_ticket;
    this.consultaExplorador = { pagina: reiniciar ? 1 : q.pagina, tamano: q.tamano, buscar_ticket };
    this.cargarExplorador();
  }

  abrirDetalleExplorador(ticketId: string): void {
    if (this.explorador.cargando || !this.explorador.datos?.items.some(t => t.Ticket_ID === ticketId)) return;
    this.ticketSeleccionado = ticketId;
    this.pedir('intervenciones', this.intervenciones,
      this.servicio.obtenerIntervencionesOcupabilidad(this.aplicados, ticketId));
  }

  cerrarDetalleExplorador(): void {
    this.subs.get('intervenciones')?.unsubscribe();
    this.subs.delete('intervenciones');
    this.ticketSeleccionado = null;
    this.intervenciones = estado<TicketsOcupabilidadIntervencionesOut>();
  }

  reintentarDetalleExplorador(): void {
    if (this.ticketSeleccionado) this.abrirDetalleExplorador(this.ticketSeleccionado);
  }
  cambiarTabla(d: OcupabilidadDimension, q: TicketsOcupabilidadConsultaTabla): void {
    if (d === 'resolutor') this.consultaResolutor = q; else this.consultaProyecto = q;
    this.cargarTabla(d);
  }
  cargarTabla(d: OcupabilidadDimension): void {
    const r = d === 'resolutor'; const q = r ? this.consultaResolutor : this.consultaProyecto;
    this.pedir(d, r ? this.resolutor : this.proyecto, r ? this.servicio.obtenerOcupabilidadResolutores(this.aplicados, q) : this.servicio.obtenerOcupabilidadProyectos(this.aplicados, q));
  }

  private convertirFecha(valor: string | null): Date | null {
    if (!valor) return null;
    const [a, m, d] = valor.split('-').map(Number);
    return new Date(a, m - 1, d);
  }
  private sincronizarFechas(): void {
    this.fechaDesde = this.convertirFecha(this.desde);
    this.fechaHasta = this.convertirFecha(this.hasta);
  }
  cambiarFecha(campo: 'desde' | 'hasta', fecha: Date | null): void {
    const valida = fecha instanceof Date && Number.isFinite(fecha.getTime());
    const iso = valida && fecha ? `${fecha.getFullYear()}-${String(fecha.getMonth() + 1).padStart(2, '0')}-${String(fecha.getDate()).padStart(2, '0')}` : '';
    if (campo === 'desde') { this.fechaDesde = valida ? fecha : null; this.desde = iso; }
    else { this.fechaHasta = valida ? fecha : null; this.hasta = iso; }
  }
  coincideProyecto(p: string): boolean { return normalizar(p).includes(normalizar(this.busquedaProyecto)); }
  get hayProyectosCoincidentes(): boolean { return (this.filtros.datos?.proyectos ?? []).some(p => this.coincideProyecto(p)); }
  irASeccion(id: string): void { document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  @HostListener('document:fullscreenchange')
  actualizarPantallaCompleta(): void { this.graficoExpandido = document.fullscreenElement?.id ?? null; this.cdr.markForCheck(); }
  async alternarPantallaCompleta(elemento: HTMLElement): Promise<void> {
    this.errorPantallaCompleta = '';
    try {
      if (document.fullscreenElement === elemento) await document.exitFullscreen();
      else { if (document.fullscreenElement) await document.exitFullscreen(); await elemento.requestFullscreen(); }
    } catch { this.errorPantallaCompleta = 'El navegador no permitió abrir la pantalla completa.'; this.cdr.markForCheck(); }
  }

  // Reporte PNG: snapshot independiente de la paginación del dashboard.
  @ViewChild('reporteOcupabilidadImagen') reporteOcupabilidadImagen?: ElementRef<HTMLElement>;
  datosReporteOcupabilidad: OcupabilityReportData | null = null;
  exportandoReporteOcupabilidad = false;
  errorReporteOcupabilidad = '';
  private versionReporte = 0;
  private reporteDestruido = false;
  private readonly cancelarReporte = new Subject<void>();

  get puedeDescargarReporteOcupabilidad(): boolean {
    return !this.reporteDestruido && !this.exportandoReporteOcupabilidad &&
      !this.filtros.cargando && !this.kpis.cargando && !this.resolutor.cargando &&
      !this.filtros.error && !this.kpis.error && !this.resolutor.error &&
      !!this.kpis.datos && !!this.resolutor.datos?.total_entidades &&
      (this.consultaResolutor.granularidad !== 'semanal' || !!this.consultaResolutor.semana_desde);
  }

  private invalidarReporteOcupabilidad(): void {
    ++this.versionReporte;
    this.cancelarReporte.next();
    this.datosReporteOcupabilidad = null;
    this.errorReporteOcupabilidad = this.exportandoReporteOcupabilidad && !this.reporteDestruido
      ? 'Los filtros o los datos cambiaron. Descarga el reporte actualizado.' : '';
  }

  private verificarReporteVigente(version: number): void {
    if (this.reporteDestruido || version !== this.versionReporte) throw new Error('obsoleto');
  }

  private async conLimiteReporte<T>(promesa: Promise<T>, ms = 30000): Promise<T> {
    let timer: ReturnType<typeof setTimeout> | undefined;
    try {
      return await Promise.race([promesa, new Promise<never>((_, reject) => {
        timer = setTimeout(() => reject(new Error('timeout')), ms);
      })]);
    } finally { clearTimeout(timer); }
  }

  async descargarReporteOcupabilidad(): Promise<void> {
    if (!this.puedeDescargarReporteOcupabilidad || !this.kpis.datos) return;
    const version = ++this.versionReporte;
    const filtros: TicketsOcupabilidadFiltros = { ...this.aplicados, proyectos: [...(this.aplicados.proyectos ?? [])] };
    const consulta: TicketsOcupabilidadConsultaTabla = { ...this.consultaResolutor, pagina: 1, tamano: 100 };
    const kpis = { ...this.kpis.datos };
    const fechaMin = this.filtros.datos?.fecha_min ?? null;
    const fechaMax = this.filtros.datos?.fecha_max ?? null;
    this.exportandoReporteOcupabilidad = true;
    this.errorReporteOcupabilidad = '';
    this.cdr.markForCheck();
    let enlace: HTMLAnchorElement | undefined;
    try {
      const tabla = await firstValueFrom(this.servicio.obtenerOcupabilidadResolutores(filtros, consulta)
        .pipe(timeout(30000), takeUntil(this.cancelarReporte)));
      this.verificarReporteVigente(version);
      validarTablaReporte(tabla, consulta);
      this.datosReporteOcupabilidad = { filtros, consulta, kpis, tabla, fechaMin, fechaMax, generadoEn: fechaLima(new Date()) };
      this.cdr.detectChanges();
      // El documento es estático y no contiene canvas, imágenes externas ni animaciones.
      await this.conLimiteReporte(document.fonts.ready);
      await this.conLimiteReporte(new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
      this.verificarReporteVigente(version);
      const elemento = this.reporteOcupabilidadImagen?.nativeElement.querySelector<HTMLElement>('.report-document');
      if (!elemento) throw new Error('documento');
      const width = Math.ceil(elemento.scrollWidth), height = Math.ceil(elemento.scrollHeight);
      if (width < 1400 || height <= 0) throw new Error('dimensiones');
      const cabe = (ratio: number) => width * ratio <= 16384 && height * ratio <= 16384 && width * height * ratio ** 2 <= 32000000;
      const pixelRatio = cabe(2) ? 2 : 1;
      if (!cabe(pixelRatio)) throw new Error('limite');
      const imagen = await this.conLimiteReporte(toPng(elemento, {
        backgroundColor: '#F7F9FB', width, height, pixelRatio, skipFonts: true, skipAutoScale: true,
        style: { position: 'static', left: 'auto', top: 'auto', transform: 'none', margin: '0' }
      }));
      this.verificarReporteVigente(version);
      if (!imagen.startsWith('data:image/png;base64,') || imagen.length < 100) throw new Error('imagen');
      const periodo = consulta.granularidad === 'semanal' ? consulta.semana_desde : (filtros.periodo || `${filtros.desde ?? 'inicio'}_${filtros.hasta ?? 'fin'}`);
      enlace = document.createElement('a'); enlace.href = imagen;
      enlace.download = `CANVIA-Ocupabilidad-${consulta.granularidad}-${periodo}-${fechaLima(new Date())}.png`;
      document.body.appendChild(enlace); enlace.click();
    } catch (error) {
      if (!this.reporteDestruido && version === this.versionReporte) {
        const causa = error instanceof Error ? error.message : '';
        this.errorReporteOcupabilidad = causa === 'limite' ? 'El reporte supera el tamaño PNG permitido. Reduce el rango de fechas.'
          : causa === 'timeout' || (error instanceof Error && error.name === 'TimeoutError') ? 'La generación superó el tiempo permitido. Reintenta.'
            : ['La respuesta', 'La consulta', 'No hay', 'Los períodos', 'La semana'].some(p => causa.startsWith(p)) ? causa
              : 'No se pudo generar el reporte PNG. Reintenta la descarga.';
      }
    } finally {
      enlace?.remove();
      this.datosReporteOcupabilidad = null;
      this.exportandoReporteOcupabilidad = false;
      if (!this.reporteDestruido) this.cdr.markForCheck();
    }
  }

}
