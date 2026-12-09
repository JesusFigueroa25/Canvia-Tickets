import { Component, OnInit, OnDestroy, ChangeDetectorRef, HostListener } from '@angular/core';
import { Observable, Subscription } from 'rxjs';
import {
  TicketsOcupabilidadFiltros, TicketsOcupabilidadFiltrosOut, TicketsOcupabilidadKPIOut,
  TicketsOcupabilidadConsultaTabla, TicketsOcupabilidadTablaOut, TicketsOcupabilidadGraficoOut,
  OcupabilidadDimension, TicketsOcupabilidadSemana, TicketsReportTimesVolumenItem
} from '../../../models/tickets-report-times';
import { TicketsReportTimesService } from '../../../services/tickets-report-times.service';
import { formatearTiempo } from '../../../utils/formatear-tiempo';
import { nombreMes, numero, entero, normalizar, semanasDisponibles } from '../../charts/Ocupability/ocupability.utils';

type Recurso = 'filtros' | 'kpis' | 'volumen' | 'graficoResolutor' | 'graficoProyecto' | 'resolutor' | 'proyecto';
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
  consultaResolutor = consultaInicial();
  consultaProyecto = consultaInicial();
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
  ngOnDestroy(): void { this.subs.forEach(s => s.unsubscribe()); }
  private pedir<T>(clave: Recurso, destino: Estado<T>, obs: Observable<T>, alRecibir?: (v: T) => void): void {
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
      this.proyectos = []; this.busquedaProyecto = ''; this.sincronizarFechas(); this.aplicarFiltros();
    });
  }
  aplicarFiltros(): void {
    this.errorFiltro = '';
    if (!this.desde || !this.hasta) { this.errorFiltro = 'Selecciona fechas válidas.'; return; }
    if (this.desde && this.hasta && this.desde > this.hasta) { this.errorFiltro = 'La fecha Desde no puede superar Hasta.'; return; }
    if (this.proyectos.length > 200) { this.errorFiltro = 'Seleccione como máximo 200 proyectos.'; return; }
    this.aplicados = { desde: this.desde || undefined, hasta: this.hasta || undefined, grupo_resolutor: this.grupo, proyectos: [...this.proyectos], todos_proyectos: !this.proyectos.length };
    this.actualizarSemanas(); this.cargarVolumen(); this.cargarDetalle();
  }
  limpiarFiltros(): void {
    this.desde = this.filtros.datos?.fecha_min ?? ''; this.hasta = this.filtros.datos?.fecha_max ?? ''; this.proyectos = []; this.busquedaProyecto = ''; this.sincronizarFechas(); this.aplicarFiltros();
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
  private cargarDetalle(): void { this.cargarKpis(); this.cargarGraficoResolutor(); this.cargarGraficoProyecto(); this.cargarTabla('resolutor'); this.cargarTabla('proyecto'); }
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
}
