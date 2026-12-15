import type { TicketsParallelDetailOut, TicketsParallelDetailItem } from '../../../../models/tickets-manual-updates';

export interface Intervalo { inicio: number; fin: number; }
export interface Cruce extends Intervalo { detalle: TicketsParallelDetailItem; }
export interface Episodio extends Intervalo { cruces: Cruce[]; }
export interface Tramo extends Intervalo { cantidad: number; }
export interface Barra extends Intervalo {
  ticket: string; origen: string; tipo: string; id: number; proyecto: string; base: boolean;
}

// SQL Server entrega fechas sin zona. Se interpretan como hora de Perú, no del navegador.
export function fechaMs(valor: string): number {
  const s = valor?.trim().replace(' ', 'T');
  if (!s || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?$/i.test(s)) return NaN;
  return Date.parse(/(?:Z|[+-]\d{2}:\d{2})$/i.test(s) ? s : `${s}-05:00`);
}
function intervalo(inicio: string, fin: string): Intervalo | null {
  const a = fechaMs(inicio), b = fechaMs(fin);
  return Number.isFinite(a) && Number.isFinite(b) && b > a ? { inicio: a, fin: b } : null;
}
export function episodios(datos: TicketsParallelDetailOut): Episodio[] {
  const cruces: Cruce[] = [];
  for (const detalle of datos.coincidencias) {
    const rango = intervalo(detalle.inicio_paralelo, detalle.fin_paralelo);
    if (rango && detalle.ticket_relacionado !== datos.ticket.ticket_id) cruces.push({ ...rango, detalle });
  }
  cruces.sort((a,b) => a.inicio-b.inicio || a.fin-b.fin);
  const salida: Episodio[] = [];
  for (const c of cruces) {
    const ultimo = salida[salida.length-1];
    if (ultimo && c.inicio <= ultimo.fin) { ultimo.fin = Math.max(ultimo.fin,c.fin); ultimo.cruces.push(c); }
    else salida.push({ inicio:c.inicio, fin:c.fin, cruces:[c] });
  }
  return salida;
}
// Barrido por límites de coincidencias DEVUELTAS por API; cuenta padres distintos, no filas ni tareas.
export function tramos(ep: Episodio): Tramo[] {
  const eventos = new Map<number, Map<string, number>>();
  const agregar = (t:number, id:string, delta:number) => {
    const m = eventos.get(t) ?? new Map<string,number>();
    m.set(id, (m.get(id) ?? 0) + delta); eventos.set(t,m);
  };
  for (const c of ep.cruces) { agregar(c.inicio,c.detalle.ticket_relacionado,1); agregar(c.fin,c.detalle.ticket_relacionado,-1); }
  const limites = [...eventos.keys()].sort((a,b)=>a-b), activos = new Map<string,number>(), salida: Tramo[]=[];
  for (let i=0;i<limites.length-1;i++) {
    const t=limites[i];
    for (const [id,delta] of eventos.get(t)!) {
      const n=(activos.get(id)??0)+delta;
      if(n>0) activos.set(id,n); else activos.delete(id);
    }
    const fin=limites[i+1], cantidad=activos.size+1;
    if(cantidad<2 || fin<=t) continue;
    const previo=salida[salida.length-1];
    if(previo && previo.fin===t && previo.cantidad===cantidad) previo.fin=fin;
    else salida.push({inicio:t,fin,cantidad});
  }
  return salida;
}
export function barras(datos: TicketsParallelDetailOut, ep: Episodio): Barra[] {
  const base=datos.ticket.ticket_id, mapa=new Map<string,Barra>();
  for (const c of ep.cruces) for (const e of c.detalle.evidencia ?? []) {
    const seleccionado=e.rol==='Seleccionado';
    if (!seleccionado && e.rol!=='Relacionado') continue;
    if (e.ticket_padre !== (seleccionado ? base : c.detalle.ticket_relacionado)) continue;
    const r=intervalo(e.inicio_original,e.fin_original);
    if(!r || r.inicio>=c.fin || r.fin<=c.inicio) continue;
    const key=JSON.stringify([e.ticket_padre,e.report_time_id]);
    mapa.set(key,{...r,ticket:e.ticket_padre,origen:e.ticket_origen,tipo:e.tipo_origen,id:e.report_time_id,
      proyecto:(seleccionado?datos.ticket.proyecto:c.detalle.proyecto_relacionado) || 'Sin especificar',base:seleccionado});
  }
  return [...mapa.values()].sort((a,b)=>Number(b.base)-Number(a.base)||a.ticket.localeCompare(b.ticket)||a.inicio-b.inicio);
}
// Un registro original puede exceder el episodio. La vista focal conserva ese contexto sin alargar el eje días enteros.
export function limitesVista(ep:Episodio, bs:Barra[], completo:boolean):Intervalo {
  if(completo) return bs.reduce((r,b)=>({inicio:Math.min(r.inicio,b.inicio),fin:Math.max(r.fin,b.fin)}),{inicio:ep.inicio,fin:ep.fin});
  const margen=Math.max(5*60000,Math.min(30*60000,(ep.fin-ep.inicio)*.30));
  return {inicio:ep.inicio-margen,fin:ep.fin+margen};
}
