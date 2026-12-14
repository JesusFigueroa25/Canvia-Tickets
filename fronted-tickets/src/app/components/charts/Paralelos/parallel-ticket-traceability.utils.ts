import type { TicketsParallelEvidenceItem } from '../../../models/tickets-manual-updates';

/** Solo presentación: no usar para comparar identidades ni para consultar la API. */
export function responsableParalelo(nombre: string | null | undefined): string {
  const valor = nombre?.trim();
  if (!valor) return 'Sin responsable confirmado';
  const partes = valor.split(',').map(p => p.trim());
  return partes.length === 2 && partes.every(Boolean)
    ? `${partes[1]} ${partes[0]}`
    : valor;
}

export interface OrigenCruceParalelo {
  ticket: string;
  tipo: string;
}

export function origenesCruce(evidencias: TicketsParallelEvidenceItem[], rol: TicketsParallelEvidenceItem['rol']): OrigenCruceParalelo[] {
  const unicos = new Map<string, OrigenCruceParalelo>();
  for (const e of evidencias) {
    if (e.rol !== rol) continue;
    const clave = JSON.stringify([e.ticket_origen, e.tipo_origen]);
    const tipo = e.tipo_origen === 'Task Ticket' ? 'Tarea'
      : e.tipo_origen === 'Incident' ? 'Incidente'
      : e.tipo_origen === 'Service Request' ? 'Requerimiento' : e.tipo_origen;
    unicos.set(clave, { ticket: e.ticket_origen, tipo });
  }
  return [...unicos.values()];
}
