import { Component, ElementRef, EventEmitter, Input, OnChanges, OnDestroy, Output, ViewChild } from '@angular/core';
import { IncidentRecurringAlertsRenderError, IncidentRecurringAlertsReportData } from '../../../../models/incident-recurring-alerts-report';

interface ParteHallazgo { texto: string; destacado: boolean; }

// Corrección exclusivamente visual. No reescribe el agregado ni sus claves de agrupación.
const CARACTERES_VISUALES: Readonly<Record<string, string>> = {
  "\u00c3\u00a1": "á",
  "\u00c3\u00a9": "é",
  "\u00c3\u00ad": "í",
  "\u00c3\u00b3": "ó",
  "\u00c3\u00ba": "ú",
  "\u00c3\u00bc": "ü",
  "\u00c3\u00b1": "ñ",
  "\u00c3\u0081": "Á",
  "\u00c3\u0089": "É",
  "\u00c3\u2030": "É",
  "\u00c3\u008d": "Í",
  "\u00c3\u0093": "Ó",
  "\u00c3\u201c": "Ó",
  "\u00c3\u009a": "Ú",
  "\u00c3\u0161": "Ú",
  "\u00c3\u009c": "Ü",
  "\u00c3\u0153": "Ü",
  "\u00c3\u0091": "Ñ",
  "\u00c3\u2018": "Ñ",
  "\u00c2\u00bf": "¿",
  "\u00c2\u00a1": "¡"
};

export function descripcionVisual(texto: string): string {
  // Una sola pasada; no intenta adivinar caracteres perdidos ni recodificar identificadores.
  const corregido = texto.replace(/[ÃÂ][\u0080-\u00bf\u2018-\u201e\u2020-\u2022\u2026\u2030\u2039\u203a\u20ac\u2122\u0152\u0153\u0160\u0161\u0178\u017d\u017e]/g,
    secuencia => CARACTERES_VISUALES[secuencia] ?? secuencia);
  // Variante concreta observada en el reporte: no es una decodificación reversible.
  return corregido.replace(/(?<![\p{L}\p{N}_])([Ee])jecuciC3n(?![\p{L}\p{N}_])/gu, '$1jecución');
}

@Component({
  selector: 'app-incident-recurring-alerts-report', standalone: false,
  templateUrl: './incident-recurring-alerts-report.html', styleUrl: './incident-recurring-alerts-report.css',
})
export class IncidentRecurringAlertsReport implements OnChanges, OnDestroy {
  @Input() datos!: IncidentRecurringAlertsReportData;
  @Output() renderizado = new EventEmitter<number>();
  @Output() errorRenderizado = new EventEmitter<IncidentRecurringAlertsRenderError>();
  @ViewChild('documento') documento?: ElementRef<HTMLElement>;
  readonly colores = ['#FF620F', '#16835B', '#E8AD24', '#63B891', '#D97706'];
  readonly iconos = {
    barras: 'M4 3v22h21M8 8h14M8 14h10M8 20h6',
    dona: 'M13 3a11 11 0 1 0 11 12H13V3Zm4 0v8h8a10 10 0 0 0-8-8Z',
    hallazgos: 'M10 21h8m-7 4h6M9 17c-7-7-2-14 5-14s12 7 5 14l-1 3h-8l-1-3Z',
    ejecutivo: 'M7 3h12v21H4V6h3m0-3v3h9V3M8 12l3 3 6-6M8 20h8',
  };
  periodo = '';
  filtros: string[] = [];
  maximo = 1;
  fuenteTotal = 28;
  hallazgos: { texto: string; partes: ParteHallazgo[] }[] = [];
  correccionVisualAplicada = false;
  conclusionVisual = '';
  recomendacionesVisuales: string[] = [];
  segmentos: { nombre: string; cantidad: number; porcentaje: number; color: string; trazo: string; offset: number }[] = [];
  private revision = 0;
  private cancelarRender?: () => void;

  ngOnChanges(): void {
    const revision = ++this.revision;
    this.cancelarRender?.();
    if (!this.datos) return;
    const d = this.datos, f = d.filtros;
    const mes = (fecha: string) => new Intl.DateTimeFormat('es-PE', { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${fecha.slice(0, 7)}-01T00:00:00Z`));
    this.periodo = `${mes(f.desde!)} a ${mes(f.hasta!)}`;
    this.filtros = [`Fechas: ${f.desde} — ${f.hasta}`,
      ...([['Prioridad', f.prioridad], ['Motivo de estado', f.motivo_estado], ['Motivo de resolución', f.motivo_resolucion],
        ['Proyectos excluidos', f.proyectos_excluidos?.join(', ')]] as const).filter(([, v]) => !!v).map(([k, v]) => `${k}: ${v}`)];
    this.maximo = Math.max(1, d.alertas[0]?.cantidad ?? 0);
    this.fuenteTotal = Math.min(28, 170 / this.numero(d.total).length);
    const circunferencia = Math.PI * 2 * 65;
    let acumulado = 0;
    this.segmentos = [
      { nombre: 'Top 5 acumulado', cantidad: d.topTotal, porcentaje: d.participacionTop, color: '#FF620F' },
      { nombre: 'Otros incidentes', cantidad: d.otros, porcentaje: d.participacionOtros, color: '#16835B' },
    ].map(s => {
      const longitud = d.total > 0 ? s.cantidad / d.total * circunferencia : 0;
      const segmento = { ...s, trazo: `${longitud} ${circunferencia}`, offset: -acumulado };
      acumulado += longitud; return segmento;
    });
    this.correccionVisualAplicada = [...d.alertas.map(a => a.descripcion), ...d.hallazgos, d.conclusion, ...d.recomendaciones]
      .some(texto => descripcionVisual(texto) !== texto);
    this.hallazgos = d.hallazgos.map(original => {
      const texto = descripcionVisual(original);
      return { texto, partes: this.partesHallazgo(texto) };
    });
    this.conclusionVisual = descripcionVisual(d.conclusion);
    this.recomendacionesVisuales = d.recomendaciones.map(descripcionVisual);
    void this.esperarRender(revision, d.version);
  }

  descripcionVisual(texto: string | null | undefined): string { return descripcionVisual(texto ?? ''); }

  get origenAnalisis(): string {
    const narrativa = this.datos?.narrativa;
    return narrativa?.origen === 'ia'
      ? `Análisis generado mediante IA · ${narrativa.modelo}`
      : 'Análisis descriptivo mediante reglas verificables.';
  }

  private partesHallazgo(texto: string): ParteHallazgo[] {
    const partes: ParteHallazgo[] = [];
    // No resaltar cifras que formen parte de las descripciones o del nombre del proyecto.
    const nombres = [...this.datos.alertas.map(a => a.descripcion), this.datos.filtros.proyecto ?? ''];
    const protegidos: { inicio: number; fin: number }[] = [];
    for (const nombre of new Set(nombres.map(descripcionVisual).filter(Boolean))) {
      let desde = 0;
      let indice: number;
      while ((indice = texto.indexOf(nombre, desde)) !== -1) {
        protegidos.push({ inicio: indice, fin: indice + nombre.length });
        desde = indice + nombre.length;
      }
    }
    // Solo números independientes, sin consumir fragmentos de IP, fechas o códigos alfanuméricos.
    const patron = /(?<![\p{L}\p{N}_./+-])[+-]?\d+(?:[.,]\d+)*(?:[ \u00a0\u202f]*%)?(?![\p{L}\p{N}_/+%-]|[.,]\d)/gu;
    let inicio = 0;
    for (const coincidencia of texto.matchAll(patron)) {
      const indice = coincidencia.index!;
      const fin = indice + coincidencia[0].length;
      if (protegidos.some(p => indice < p.fin && fin > p.inicio)) continue;
      // Excluir cadenas con varias partes decimales (por ejemplo una IPv4).
      if ((coincidencia[0].match(/\./g)?.length ?? 0) > 1 && !/^[-+]?\d{1,3}(?:\.\d{3})+(?:,\d+)?(?:\s*%)?$/.test(coincidencia[0])) continue;
      if (indice > inicio) partes.push({ texto: texto.slice(inicio, indice), destacado: false });
      partes.push({ texto: coincidencia[0], destacado: true });
      inicio = fin;
    }
    if (inicio < texto.length) partes.push({ texto: texto.slice(inicio), destacado: false });
    return partes;
  }

  tipoHallazgo(texto: string): 'frecuencia' | 'participacion' | 'tecnico' | 'informacion' {
    const inicio = texto.trim().toLocaleLowerCase('es-PE');
    if (/^(s[ií]ntomas|categor[ií]as t[eé]cnicas|patrones t[eé]cnicos)/.test(inicio)) return 'tecnico';
    if (/^(otros\b|el top\b|las (?:\d+|dos|tres|cuatro|cinco) (?:primeras )?descripciones (?:principales |mostradas )?(?:acumulan|re[uú]nen|cubren|concentran)|participaci[oó]n)/.test(inicio)) return 'participacion';
    if (/^(descripci[oó]n de mayor frecuencia|mayor registro|alerta (?:principal|de mayor frecuencia)|la primera descripci[oó]n|empate visible)/.test(inicio)) return 'frecuencia';
    return 'informacion';
  }

  iconoHallazgo(texto: string): string {
    switch (this.tipoHallazgo(texto)) {
      case 'frecuencia': return this.iconos.barras;
      case 'participacion': return this.iconos.dona;
      case 'tecnico': return this.iconos.hallazgos;
      default: return 'M14 3a11 11 0 1 0 0 22 11 11 0 0 0 0-22Zm0 9v7m0-11h.01';
    }
  }

  private async esperarRender(revision: number, version: number): Promise<void> {
    let temporizador: ReturnType<typeof setTimeout> | undefined, cancelar: (() => void) | undefined;
    try {
      await Promise.race([
        (async () => { await document.fonts?.ready; await new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))); })(),
        new Promise<never>((_, reject) => {
          cancelar = () => reject(new Error('cancelado')); this.cancelarRender = cancelar;
          temporizador = setTimeout(() => reject(new Error('render')), 30000);
        }),
      ]);
      if (revision !== this.revision) return;
      const el = this.documento?.nativeElement;
      if (!el || el.scrollWidth !== 1400 || el.scrollHeight <= 0) throw new Error('render');
      if (el.scrollHeight >= 1400 || this.fuenteTotal < 14 || !this.textosLegibles(el)) throw new Error('legibilidad');
      this.renderizado.emit(version);
    } catch (error) {
      if (revision === this.revision) this.errorRenderizado.emit({ version, motivo: error instanceof Error && error.message === 'legibilidad' ? 'legibilidad' : 'render' });
    } finally { clearTimeout(temporizador); if (this.cancelarRender === cancelar) this.cancelarRender = undefined; }
  }

  private textosLegibles(el: HTMLElement): boolean {
    const svg = el.querySelector<SVGSVGElement>('.alerts-donut');
    if (!svg || typeof svg.getBBox !== 'function') return true; // DOM de pruebas sin métricas SVG.
    const marco = svg.getBoundingClientRect();
    const cajas = Array.from(svg.querySelectorAll('text')).map(t => t.getBoundingClientRect());
    if (cajas.some(a => a.left < marco.left - 1 || a.right > marco.right + 1 || a.top < marco.top - 1 || a.bottom > marco.bottom + 1)) return false;
    for (let i = 0; i < cajas.length; i++) for (let j = i + 1; j < cajas.length; j++) {
      const a = cajas[i], b = cajas[j];
      if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) return false;
    }
    return !Array.from(el.querySelectorAll<HTMLElement>('.kpi,.report-panel,.header-copy,.alert-description,.alert-amounts'))
      .some(e => e.scrollWidth > e.clientWidth + 1);
  }

  ngOnDestroy(): void { ++this.revision; this.cancelarRender?.(); }
  numero(n: number): string { return n.toLocaleString('es-PE'); }
  porcentaje(n: number): string { return n.toLocaleString('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
}
