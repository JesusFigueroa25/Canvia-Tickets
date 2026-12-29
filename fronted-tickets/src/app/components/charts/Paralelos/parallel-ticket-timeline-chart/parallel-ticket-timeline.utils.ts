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
  cruces.sort((a, b) => a.inicio - b.inicio || a.fin - b.fin);
  const salida: Episodio[] = [];
  for (const c of cruces) {
    const ultimo = salida[salida.length - 1];
    if (ultimo && c.inicio <= ultimo.fin) { ultimo.fin = Math.max(ultimo.fin, c.fin); ultimo.cruces.push(c); }
    else salida.push({ inicio: c.inicio, fin: c.fin, cruces: [c] });
  }
  return salida;
}
// Barrido por límites de coincidencias DEVUELTAS por API; cuenta tickets distintos, no filas de acciones.
export function tramos(ep: Episodio): Tramo[] {
  const eventos = new Map<number, Map<string, number>>();
  const agregar = (t: number, id: string, delta: number) => {
    const m = eventos.get(t) ?? new Map<string, number>();
    m.set(id, (m.get(id) ?? 0) + delta); eventos.set(t, m);
  };
  for (const c of ep.cruces) { agregar(c.inicio, c.detalle.ticket_relacionado, 1); agregar(c.fin, c.detalle.ticket_relacionado, -1); }
  const limites = [...eventos.keys()].sort((a, b) => a - b), activos = new Map<string, number>(), salida: Tramo[] = [];
  for (let i = 0; i < limites.length - 1; i++) {
    const t = limites[i];
    for (const [id, delta] of eventos.get(t)!) {
      const n = (activos.get(id) ?? 0) + delta;
      if (n > 0) activos.set(id, n); else activos.delete(id);
    }
    const fin = limites[i + 1], cantidad = activos.size + 1;
    if (cantidad < 2 || fin <= t) continue;
    const previo = salida[salida.length - 1];
    if (previo && previo.fin === t && previo.cantidad === cantidad) previo.fin = fin;
    else salida.push({ inicio: t, fin, cantidad });
  }
  return salida;
}
export function barras(datos: TicketsParallelDetailOut, ep: Episodio): Barra[] {
  const base = datos.ticket.ticket_id, mapa = new Map<string, Barra>();
  for (const c of ep.cruces) for (const e of c.detalle.evidencia ?? []) {
    const seleccionado = e.rol === 'Seleccionado';
    if (!seleccionado && e.rol !== 'Relacionado') continue;
    if (e.ticket_origen !== (seleccionado ? base : c.detalle.ticket_relacionado)) continue;
    const r = intervalo(e.inicio_original, e.fin_original);
    if (!r || r.inicio >= c.fin || r.fin <= c.inicio) continue;
    const key = JSON.stringify([e.ticket_origen, e.report_time_id]);
    mapa.set(key, {
      ...r, ticket: e.ticket_origen, origen: e.ticket_origen, tipo: e.tipo_origen, id: e.report_time_id,
      proyecto: (seleccionado ? datos.ticket.proyecto : c.detalle.proyecto_relacionado) || 'Sin especificar', base: seleccionado
    });
  }
  return [...mapa.values()].sort((a, b) => Number(b.base) - Number(a.base) || a.ticket.localeCompare(b.ticket) || a.inicio - b.inicio);
}
// Un registro original puede exceder el episodio. La vista focal conserva ese contexto sin alargar el eje días enteros.
export function limitesVista(ep: Episodio, bs: Barra[], completo: boolean): Intervalo {
  if (completo) return bs.reduce((r, b) => ({ inicio: Math.min(r.inicio, b.inicio), fin: Math.max(r.fin, b.fin) }), { inicio: ep.inicio, fin: ep.fin });
  const margen = Math.max(5 * 60000, Math.min(30 * 60000, (ep.fin - ep.inicio) * .30));
  return { inicio: ep.inicio - margen, fin: ep.fin + margen };
}
export interface CruceCelda extends Cruce {
  ticketOrigen: string;
  proyectoOrigen: string;
}

export interface EpisodioCelda extends Episodio {
  cruces: CruceCelda[];
}

export function episodiosCelda(
  detalles: TicketsParallelDetailOut[]
): EpisodioCelda[] {

  const mapa = new Map<string, CruceCelda>();

  for (const datos of detalles) {
    const origen = datos.ticket.ticket_id;

    for (const detalle of datos.coincidencias) {
      const relacionado = detalle.ticket_relacionado;

      if (origen === relacionado) continue;

      const rango = intervalo(
        detalle.inicio_paralelo,
        detalle.fin_paralelo
      );

      if (!rango) continue;

      const par = [origen, relacionado].sort();

      const clave = JSON.stringify([
        ...par,
        rango.inicio,
        rango.fin
      ]);

      const existente = mapa.get(clave);

      if (existente) {
        const evidencia = [
          ...(existente.detalle.evidencia ?? [])
        ];

        const invertido = existente.ticketOrigen !== origen;

        for (const e of detalle.evidencia ?? []) {
          const normalizada = {
            ...e,
            rol: invertido
              ? (e.rol === 'Seleccionado'
                ? 'Relacionado' as const
                : 'Seleccionado' as const)
              : e.rol
          };

          if (!evidencia.some(x =>
            x.ticket_origen === normalizada.ticket_origen &&
            x.report_time_id === normalizada.report_time_id &&
            x.rol === normalizada.rol
          )) {
            evidencia.push(normalizada);
          }
        }

        existente.detalle = {
          ...existente.detalle,
          evidencia
        };

        continue;
      }

      mapa.set(clave, {
        ...rango,
        ticketOrigen: origen,
        proyectoOrigen:
          datos.ticket.proyecto || 'Sin especificar',
        detalle: {
          ...detalle,
          evidencia: [...(detalle.evidencia ?? [])]
        }
      });
    }
  }

  const cruces = [...mapa.values()].sort(
    (a, b) => a.inicio - b.inicio || a.fin - b.fin
  );

  const salida: EpisodioCelda[] = [];

  for (const cruce of cruces) {
    const ultimo = salida[salida.length - 1];

    if (ultimo && cruce.inicio <= ultimo.fin) {
      ultimo.fin = Math.max(ultimo.fin, cruce.fin);
      ultimo.cruces.push(cruce);
    } else {
      salida.push({
        inicio: cruce.inicio,
        fin: cruce.fin,
        cruces: [cruce]
      });
    }
  }

  return salida;
}



// Agrupa únicamente para visualizar toda la celda. Conserva los cruces
// originales y sus huecos; tramosCelda calcula su unión sin rellenarlos.
export function agruparEpisodiosCelda(
  episodios: readonly EpisodioCelda[]
): EpisodioCelda | undefined {
  if (!episodios.length) return undefined;

  // episodiosCelda entrega episodios ordenados y disjuntos.
  return {
    inicio: episodios[0].inicio,
    fin: episodios[episodios.length - 1].fin,
    cruces: episodios.flatMap(ep => ep.cruces)
  };
}

export function tramosCelda(
  ep: EpisodioCelda
): Tramo[] {

  const eventos = new Map<number, Map<string, number>>();

  const agregar = (
    tiempo: number,
    ticket: string,
    delta: number
  ): void => {

    const mapa = eventos.get(tiempo)
      ?? new Map<string, number>();

    mapa.set(ticket, (mapa.get(ticket) ?? 0) + delta);
    eventos.set(tiempo, mapa);
  };

  for (const cruce of ep.cruces) {
    const tickets = [
      cruce.ticketOrigen,
      cruce.detalle.ticket_relacionado
    ];

    for (const ticket of tickets) {
      agregar(cruce.inicio, ticket, 1);
      agregar(cruce.fin, ticket, -1);
    }
  }

  const limites = [...eventos.keys()].sort((a, b) => a - b);
  const activos = new Map<string, number>();
  const salida: Tramo[] = [];

  for (let i = 0; i < limites.length - 1; i++) {

    const inicio = limites[i];
    const fin = limites[i + 1];

    for (const [ticket, delta] of eventos.get(inicio)!) {

      const cantidad = (activos.get(ticket) ?? 0) + delta;

      if (cantidad > 0) {
        activos.set(ticket, cantidad);
      } else {
        activos.delete(ticket);
      }
    }

    const cantidad = activos.size;

    if (cantidad < 2 || fin <= inicio) continue;

    const previo = salida[salida.length - 1];

    if (
      previo &&
      previo.fin === inicio &&
      previo.cantidad === cantidad
    ) {
      previo.fin = fin;
    } else {
      salida.push({ inicio, fin, cantidad });
    }
  }

  return salida;
}


export function proyectosCelda(
  ep: EpisodioCelda
): Map<string, string> {

  const proyectos = new Map<string, string>();

  for (const cruce of ep.cruces) {

    proyectos.set(
      cruce.ticketOrigen,
      cruce.proyectoOrigen
    );

    proyectos.set(
      cruce.detalle.ticket_relacionado,
      cruce.detalle.proyecto_relacionado
      || 'Sin especificar'
    );
  }

  return proyectos;
}


export function barrasCelda(
  ep: EpisodioCelda
): Barra[] {

  const mapa = new Map<string, Barra>();

  for (const cruce of ep.cruces) {

    for (const e of cruce.detalle.evidencia ?? []) {

      if (
        e.rol !== 'Seleccionado' &&
        e.rol !== 'Relacionado'
      ) continue;

      const seleccionado = e.rol === 'Seleccionado';

      const ticketEsperado = seleccionado
        ? cruce.ticketOrigen
        : cruce.detalle.ticket_relacionado;

      if (e.ticket_origen !== ticketEsperado) continue;

      const rango = intervalo(
        e.inicio_original,
        e.fin_original
      );

      if (
        !rango ||
        rango.inicio >= cruce.fin ||
        rango.fin <= cruce.inicio
      ) continue;

      const clave = JSON.stringify([
        e.ticket_origen,
        e.report_time_id
      ]);

      mapa.set(clave, {
        ...rango,
        ticket: e.ticket_origen,
        origen: e.ticket_origen,
        tipo: e.tipo_origen,
        id: e.report_time_id,
        proyecto: (
          seleccionado
            ? cruce.proyectoOrigen
            : cruce.detalle.proyecto_relacionado
        ) || 'Sin especificar',
        base: false
      });
    }
  }

  return [...mapa.values()].sort(
    (a, b) =>
      a.ticket.localeCompare(b.ticket) ||
      a.inicio - b.inicio
  );
}


// Tiempo de coincidencia verificado por intervención original, en ms.
export function tiempoSimultaneoPorAccion(
  ep: Episodio,
  ticketBase: string | null
): Map<string, number> {

  const intervalos = new Map<string, Intervalo[]>();

  for (const cruce of ep.cruces) {

    const origen = (cruce as CruceCelda).ticketOrigen ?? ticketBase;

    for (const e of cruce.detalle.evidencia ?? []) {

      if (e.rol !== 'Seleccionado' && e.rol !== 'Relacionado') continue;

      const esperado = e.rol === 'Seleccionado'
        ? origen
        : cruce.detalle.ticket_relacionado;

      if (!esperado || e.ticket_origen !== esperado) continue;

      const r = intervalo(e.inicio_original, e.fin_original);
      if (!r) continue;

      const inicio = Math.max(r.inicio, cruce.inicio);
      const fin = Math.min(r.fin, cruce.fin);
      if (fin <= inicio) continue;

      const clave = JSON.stringify([e.ticket_origen, e.report_time_id]);
      const lista = intervalos.get(clave) ?? [];
      lista.push({ inicio, fin });
      intervalos.set(clave, lista);
    }
  }

  const resultado = new Map<string, number>();

  for (const [clave, lista] of intervalos) {
    lista.sort((a, b) => a.inicio - b.inicio || a.fin - b.fin);

    let inicio = lista[0].inicio;
    let fin = lista[0].fin;
    let total = 0;

    for (let i = 1; i < lista.length; i++) {
      const r = lista[i];
      if (r.inicio <= fin) {
        fin = Math.max(fin, r.fin);
      } else {
        total += fin - inicio;
        inicio = r.inicio;
        fin = r.fin;
      }
    }

    resultado.set(clave, total + fin - inicio);
  }

  return resultado;
}
