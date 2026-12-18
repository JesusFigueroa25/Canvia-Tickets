import type { ChartType, Plugin } from 'chart.js';

/** Aurora Futuristic Light V3 — exclusivamente local a los canvas del dashboard.
 * No modifica datos, escalas, callbacks, Chart.defaults ni plugins globales.
 * Se restauran las opciones originales antes de los datalabels y tooltips.
 */
type RGB = [number, number, number, number];
type DrawOptions = Record<string, unknown>;
type Drawable = {
  options?: DrawOptions; x?: number; y?: number; base?: number;
  width?: number; height?: number; horizontal?: boolean;
  innerRadius?: number; outerRadius?: number; circumference?: number;
  startAngle?: number; endAngle?: number; hidden?: boolean; skip?: boolean;
};

function readColor(value: unknown): RGB | null {
  if (typeof value !== 'string') return null;
  const s = value.trim();
  const hex = /^#([0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})$/i.exec(s);
  if (hex) {
    let h = hex[1];
    if (h.length < 5) h = [...h].map(c => c + c).join('');
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16),
      parseInt(h.slice(4, 6), 16), h.length === 8 ? parseInt(h.slice(6, 8), 16) / 255 : 1];
  }
  const rgb = /^rgba?\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)(?:\s*,\s*(\d*\.?\d+))?\s*\)$/i.exec(s);
  if (!rgb) return null;
  return [Math.min(255, +rgb[1]), Math.min(255, +rgb[2]), Math.min(255, +rgb[3]),
    rgb[4] === undefined ? 1 : Math.max(0, Math.min(1, +rgb[4]))];
}
function tint(c: RGB, target: number, amount: number, opacity = c[3]): string {
  return `rgba(${c.slice(0, 3).map(x => Math.round(x + (target - x) * amount)).join(', ')}, ${opacity})`;
}
function finite(...values: (number | undefined)[]): boolean {
  return values.every(v => typeof v === 'number' && Number.isFinite(v));
}
function capsule(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number): void {
  if (!(w > 0 && h > 0)) return;
  const radius = Math.max(0, Math.min(r, w / 2, h / 2));
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, radius);
  ctx.fill();
}

export function auroraSoftChart<T extends ChartType = ChartType>(): Plugin<T> {
  const original = new Map<Drawable, DrawOptions>();
  const remember = (element: Drawable, options: DrawOptions) => {
    if (!original.has(element)) original.set(element, options);
  };
  const restore = () => {
    for (const [element, options] of original) element.options = options;
    original.clear();
  };
  let glowContext: CanvasRenderingContext2D | null = null;
  const closeGlow = () => { if (glowContext) { glowContext.restore(); glowContext = null; } };
  const reset = () => { closeGlow(); restore(); };

  return {
    id: 'canvia-aurora-soft-chart', // Mantener el identificador y las conexiones V2.
    beforeDraw: reset,
    beforeDatasetsDraw(chart) {
      reset();
      const a = chart.chartArea;
      if (!a || !(a.right > a.left && a.bottom > a.top)) return;
      const ctx = chart.ctx;
      // Solo canvas interactivos habilitados; los reportes conservan sus colores.
      const dark = chart.canvas.ownerDocument?.documentElement.getAttribute('data-canvia-theme') === 'dark'
        && chart.canvas.closest('.canvia-chart-theme') !== null;
      const visible = chart.getSortedVisibleDatasetMetas();
      const barCount = visible.filter(m => m.type === 'bar').reduce((n, m) => n + m.data.length, 0);
      const mixed = visible.some(m => m.type !== 'bar');
      const gradients = new Map<string, CanvasGradient>();
      ctx.save();
      try {
        ctx.beginPath(); ctx.rect(a.left, a.top, a.width, a.height); ctx.clip();
        for (const meta of visible) {
          const arc = meta.type === 'doughnut' || meta.type === 'pie';
          if (meta.type !== 'bar' && !arc && meta.type !== 'line') continue;
          const horizontal = meta.iScale?.axis === 'y';
          const ds = chart.data.datasets[meta.index];
          const stackId = (ds as unknown as { stack?: string }).stack;
          const stackedFlag = (meta.vScale?.options as { stacked?: boolean | string } | undefined)?.stacked;
          const stacked = stackedFlag === true || stackedFlag === 'single' || (stackedFlag === undefined && stackId !== undefined);
          const safeTracks = !mixed && !stacked && meta.vScale?.type === 'linear' && barCount <= 220;
          let ringDrawn = false;
          for (let i = 0; i < meta.data.length; i++) {
            const element = meta.data[i] as unknown as Drawable;
            const opts = element.options;
            if (!opts || element.hidden || element.skip || !chart.getDataVisibility(i)) continue;
            const color = readColor(opts['backgroundColor']);
            if (meta.type === 'line') {
              const radius = opts['radius'];
              if (typeof radius === 'number' && radius > 0) {
                remember(element, opts);
                element.options = { ...opts, radius: Math.max(radius, 3.5), borderWidth: Math.max(Number(opts['borderWidth']) || 0, 1.5) };
              }
              continue;
            }
            if (!color || color[3] <= 0) continue;
            let gradient: CanvasGradient;
            if (arc) {
              const { x, y, innerRadius, outerRadius, circumference } = element;
              if (!finite(x, y, innerRadius, outerRadius, circumference) || outerRadius! <= innerRadius! || circumference! <= 0) continue;
              // Aros de instrumentación: exclusivamente fuera del segmento de datos.
              if (!ringDrawn && innerRadius! > 60) {
                ringDrawn = true;
                ctx.save();
                ctx.strokeStyle = dark ? '#40594F' : '#C9E4D6'; ctx.lineWidth = 1;
                ctx.setLineDash([1.5, 5]);
                ctx.beginPath(); ctx.arc(x!, y!, innerRadius! - 7, 0, Math.PI * 2); ctx.stroke();
                ctx.setLineDash([]);
                ctx.strokeStyle = dark ? '#354152' : '#DDECE5';
                ctx.beginPath(); ctx.arc(x!, y!, innerRadius! - 11, 0, Math.PI * 2); ctx.stroke();
                if (x! - outerRadius! - 5 >= a.left && x! + outerRadius! + 5 <= a.right && y! - outerRadius! - 5 >= a.top && y! + outerRadius! + 5 <= a.bottom) {
                  ctx.setLineDash([2, 6]); ctx.beginPath(); ctx.arc(x!, y!, outerRadius! + 5, 0, Math.PI * 2); ctx.stroke();
                }
                ctx.restore();
              }
              gradient = ctx.createRadialGradient(x!, y!, innerRadius!, x!, y!, outerRadius!);
              gradient.addColorStop(0, tint(color, 0, .18));
              gradient.addColorStop(.48, tint(color, 0, .02));
              gradient.addColorStop(.88, tint(color, 255, .22));
              gradient.addColorStop(1, tint(color, 255, .34));
              remember(element, opts);
              // Las porciones pequeñas mantienen sus límites y ángulos originales.
              const radius = circumference! > .30 ? Math.min(9, (outerRadius! - innerRadius!) / 3) : 0;
              element.options = { ...opts, backgroundColor: gradient, borderRadius: radius };
            } else {
              const { x, y, base, width, height } = element;
              if (!finite(x, y, base, width, height)) continue;
              const length = Math.abs((horizontal ? x! : y!) - base!);
              const thickness = horizontal ? height! : width!;
              if (!(length > .4 && thickness > 0)) continue;
              // Pistas de referencia hasta el límite visible del eje, no hasta un 100% ficticio.
              // Sin pistas en apilados, combinados, logarítmicos, flotantes o series densas.
              const raw = ds?.data[i];
              const floating = Array.isArray(raw) || (typeof raw === 'object' && raw !== null && Object.values(raw).some(Array.isArray));
              const radius = Math.min(18, thickness / 2, length / 2);
              if (safeTracks && !floating && thickness >= 5 && color[3] >= .55) {
                const end = horizontal ? (x! >= base! ? a.right : a.left) : (y! <= base! ? a.top : a.bottom);
                const size = Math.abs(end - base!);
                ctx.fillStyle = tint(color, 255, .30, (dark ? .065 : .13) * color[3]);
                if (horizontal) capsule(ctx, Math.min(base!, end), y! - thickness / 2, size, thickness, thickness / 2);
                else capsule(ctx, x! - thickness / 2, Math.min(base!, end), thickness, size, thickness / 2);
              }
              // Reutilizar el gradiente si el tono, base y extremo coinciden (series diarias densas).
              const end = horizontal ? x! : y!;
              const key = `${horizontal}:${stacked}:${color.join(',')}:${base}:${end}`;
              const cached = gradients.get(key);
              if (cached) gradient = cached;
              else {
                gradient = horizontal ? ctx.createLinearGradient(base!, 0, end, 0) : ctx.createLinearGradient(0, base!, 0, end);
                gradient.addColorStop(0, tint(color, 0, .18));
                gradient.addColorStop(.42, tint(color, 0, .03));
                gradient.addColorStop(.82, tint(color, 255, stacked ? .08 : .25));
                gradient.addColorStop(1, tint(color, 255, stacked ? .15 : .43));
                gradients.set(key, gradient);
              }
              remember(element, opts);
              // Los stacks mantienen extremos unidos: Chart.js decide qué extremos son exteriores.
              element.options = { ...opts, backgroundColor: gradient,
                borderRadius: stacked ? Math.min(8, thickness / 2) : radius,
                borderSkipped: stacked ? 'middle' : false };
            }
          }
          if (meta.type === 'line' && meta.dataset) {
            const line = meta.dataset as unknown as Drawable;
            const opts = line.options;
            const dash = opts?.['borderDash'];
            // No convertir metas/umbrales discontinuos en series destacadas.
            if (opts && !(Array.isArray(dash) && dash.length) && Number(opts['borderWidth']) > 0) {
              remember(line, opts);
              line.options = { ...opts, borderWidth: Math.max(3, Number(opts['borderWidth'])), borderCapStyle: 'round', borderJoinStyle: 'round' };
            }
          }
        }
      } finally { ctx.restore(); }
    },
    beforeDatasetDraw(chart, args) {
      closeGlow();
      const meta = args.meta;
      if (meta.type !== 'line' || !meta.dataset) return;
      const opts = (meta.dataset as unknown as Drawable).options;
      const dash = opts?.['borderDash'];
      const color = readColor(opts?.['borderColor']);
      if (!color || color[3] === 0 || (Array.isArray(dash) && dash.length)) return;
      const ctx = chart.ctx;
      ctx.save(); glowContext = ctx;
      ctx.shadowColor = tint(color, 255, .05, .20 * color[3]); ctx.shadowBlur = 8;
    },
    afterDatasetDraw: closeGlow,
    afterDatasetsDraw: reset,
    afterDraw: reset,
    beforeDestroy: reset
  };
}
