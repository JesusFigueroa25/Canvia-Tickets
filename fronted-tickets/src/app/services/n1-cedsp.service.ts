import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import {
  N1_CEDSP_TORRES, N1CedspDashboardFilters, N1CedspFiltersOut,
  N1CedspKPIOut, N1CedspVolumenItem, N1CedspMatrizOut,
  N1CedspExploradorConsulta, N1CedspExploradorOut,
  N1CedspExploradorAgrupadoOut, N1CedspExploradorAgrupadoConsulta, N1CedspDetalleTicketConsulta, N1CedspDetalleTicketOut,
} from '../models/n1-cedsp';

@Injectable({ providedIn: 'root' })
export class N1CedspService {
  private readonly apiUrl = 'api/n1-cedsp';
  constructor(private readonly http: HttpClient) {}

  private construirParametros(f: N1CedspDashboardFilters = {}): HttpParams {
    let p = new HttpParams();
    if (f.desde) p = p.set('desde', f.desde);
    if (f.hasta) p = p.set('hasta', f.hasta);
    const torres = f.grupo_resolutor ?? N1_CEDSP_TORRES;
    if (!torres.length || torres.some(t => !N1_CEDSP_TORRES.includes(t))) {
      throw new Error('Seleccione al menos una torre operativa válida.');
    }
    for (const torre of N1_CEDSP_TORRES) {
      if (torres.includes(torre)) p = p.append('grupo_resolutor', torre);
    }
    const proyectos = [...new Set((f.proyectos ?? []).map(v => v.trim()))].sort();
    if (proyectos.length > 200 || proyectos.some(v => !v || v.length > 200)) {
      throw new Error('Selección de proyectos inválida (máximo 200).');
    }
    const todos = f.todos_proyectos ?? proyectos.length === 0;
    if (todos && proyectos.length) throw new Error('No combine Todos con proyectos específicos.');
    if (!todos && !proyectos.length) throw new Error('Seleccione proyectos o Todos los proyectos.');
    p = p.set('todos_proyectos', String(todos));
    for (const proyecto of proyectos) p = p.append('proyectos', proyecto);
    return p;
  }

  obtenerFiltros(f: N1CedspDashboardFilters = {}): Observable<N1CedspFiltersOut> {
    return this.http.get<N1CedspFiltersOut>(`${this.apiUrl}/filters`, { params: this.construirParametros(f) });
  }
  obtenerKpis(f: N1CedspDashboardFilters = {}): Observable<N1CedspKPIOut> {
    return this.http.get<N1CedspKPIOut>(`${this.apiUrl}/kpis`, { params: this.construirParametros(f) });
  }
  obtenerVolumenMensual(f: N1CedspDashboardFilters = {}): Observable<N1CedspVolumenItem[]> {
    return this.http.get<N1CedspVolumenItem[]>(`${this.apiUrl}/volumen-mensual`, { params: this.construirParametros(f) });
  }
  obtenerTiemposResolutoresMatriz(f: N1CedspDashboardFilters = {}): Observable<N1CedspMatrizOut> {
    return this.http.get<N1CedspMatrizOut>(`${this.apiUrl}/tiempos-resolutores-matriz`, { params: this.construirParametros(f) });
  }
  obtenerTiemposProyectosMatriz(f: N1CedspDashboardFilters = {}): Observable<N1CedspMatrizOut> {
    return this.http.get<N1CedspMatrizOut>(`${this.apiUrl}/tiempos-proyectos-matriz`, { params: this.construirParametros(f) });
  }
  obtenerExplorador(f: N1CedspDashboardFilters, q: N1CedspExploradorConsulta = {}): Observable<N1CedspExploradorOut> {
    let p = this.construirParametros(f)
      .set('pagina', String(q.pagina ?? 1)).set('tamano', String(q.tamano ?? 25));
    if (q.resolutor_id !== undefined) p = p.set('resolutor_id', String(q.resolutor_id));
    if (q.periodo) p = p.set('periodo', q.periodo);
    if (q.buscar_ticket?.trim()) p = p.set('buscar_ticket', q.buscar_ticket.trim());
    return this.http.get<N1CedspExploradorOut>(`${this.apiUrl}/explorador-tickets`, { params: p });
  }

  obtenerExploradorAgrupado(f: N1CedspDashboardFilters, q: N1CedspExploradorAgrupadoConsulta = {}): Observable<N1CedspExploradorAgrupadoOut> {
    let p = this.construirParametros(f)
      .set('pagina', String(q.pagina ?? 1)).set('tamano', String(q.tamano ?? 25));
    if (q.resolutor_id !== undefined) p = p.set('resolutor_id', String(q.resolutor_id));
    if (q.periodo) p = p.set('periodo', q.periodo);
    if (q.buscar_ticket?.trim()) p = p.set('buscar_ticket', q.buscar_ticket.trim());
    if (q.tipo_ticket?.trim()) p = p.set('tipo_ticket', q.tipo_ticket.trim());
    return this.http.get<N1CedspExploradorAgrupadoOut>(`${this.apiUrl}/explorador-tickets-agrupados`, { params: p });
  }

  obtenerDetalleTicket(f: N1CedspDashboardFilters, q: N1CedspDetalleTicketConsulta): Observable<N1CedspDetalleTicketOut> {
    let p = this.construirParametros(f)
      .set('ticket_id', q.ticket_id).set('pagina', String(q.pagina ?? 1)).set('tamano', String(q.tamano ?? 25));
    if (q.resolutor_id !== undefined) p = p.set('resolutor_id', String(q.resolutor_id));
    if (q.periodo) p = p.set('periodo', q.periodo);
    if (q.tipo_ticket?.trim()) p = p.set('tipo_ticket', q.tipo_ticket.trim());
    return this.http.get<N1CedspDetalleTicketOut>(`${this.apiUrl}/explorador-tickets/detalle`, { params: p });
  }
}
