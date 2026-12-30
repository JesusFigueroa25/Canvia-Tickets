import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { TicketsReportTimesDashboardFilters, TicketsReportTimesFilters, TicketsReportTimesKPI, TicketsReportTimesVolumenItem, TicketsReportTimesResolverTabla, TicketsReportTimesProjectTabla, TicketsReportTimesGrafico, TicketsReportTimesImportResult } from '../models/tickets-report-times';

import { TicketsReportTimesExploradorOut,
  TicketsReportTimesResolverMatriz, TicketsReportTimesProjectMatriz } from '../models/tickets-report-times';

import { TicketsOcupabilidadFiltros, TicketsOcupabilidadFiltrosOut, TicketsOcupabilidadKPIOut,
  TicketsOcupabilidadConsultaTabla, TicketsOcupabilidadTablaOut, TicketsOcupabilidadGraficoOut,
  TicketsOcupabilidadConsultaExplorador, TicketsOcupabilidadTicketsOut, TicketsOcupabilidadIntervencionesOut } from '../models/tickets-report-times';

import { TicketsOcupabilidadDrilldownConsulta, TicketsOcupabilidadDrilldownOut } from '../models/tickets-report-times';

@Injectable({
  providedIn: 'root'
})
export class TicketsReportTimesService {

  private readonly apiUrl = 'api/tickets-report-times';
  constructor(private http: HttpClient) { }

  private construirParametros(filtros: TicketsReportTimesDashboardFilters = {}): HttpParams {

    let params = new HttpParams();

    if (filtros.desde) {
      params = params.set('desde', filtros.desde);
    }

    if (filtros.hasta) {
      params = params.set('hasta', filtros.hasta);
    }

    if (filtros.grupo_resolutor !== undefined) {
      params = params.set(
        'grupo_resolutor',
        filtros.grupo_resolutor ?? ''
      );
    }

    if (filtros.periodo) {
      params = params.set('periodo', filtros.periodo);
    }

    params = params.set(
      'todos_proyectos',
      String(filtros.todos_proyectos ?? false)
    );

    const proyectos = [
      ...new Set(
        (filtros.proyectos ?? [])
          .map(proyecto => proyecto.trim())
          .filter(Boolean)
      )
    ];

    for (const proyecto of proyectos) {
      params = params.append('proyectos', proyecto);
    }

    return params;
  }

  importarExcel(archivo: File): Observable<TicketsReportTimesImportResult> {
    const formData = new FormData();
    formData.append('archivo', archivo, archivo.name);

    return this.http.post<TicketsReportTimesImportResult>(
      `${this.apiUrl}/import`,
      formData
    );
  }

  obtenerFiltros(grupoResolutor: string | null = 'BASE DE DATOS Y EBS'): Observable<TicketsReportTimesFilters> {
    const params = new HttpParams().set(
      'grupo_resolutor',
      grupoResolutor ?? ''
    );

    return this.http.get<TicketsReportTimesFilters>(
      `${this.apiUrl}/filters`,
      { params }
    );
  }

  obtenerKpis(filtros: TicketsReportTimesDashboardFilters = {}): Observable<TicketsReportTimesKPI> {
    return this.http.get<TicketsReportTimesKPI>(
      `${this.apiUrl}/kpis`,
      { params: this.construirParametros(filtros) }
    );
  }

  obtenerVolumenMensual(filtros: TicketsReportTimesDashboardFilters = {}): Observable<TicketsReportTimesVolumenItem[]> {
    return this.http.get<TicketsReportTimesVolumenItem[]>(
      `${this.apiUrl}/volumen-mensual`,
      { params: this.construirParametros(filtros) }
    );
  }

  obtenerTiemposResolutores(filtros: TicketsReportTimesDashboardFilters = {}, pagina: number = 1, tamano: number = 25):
    Observable<TicketsReportTimesResolverTabla> {
    const params = this.construirParametros(filtros)
      .set('pagina', pagina.toString())
      .set('tamano', tamano.toString());

    return this.http.get<TicketsReportTimesResolverTabla>(
      `${this.apiUrl}/tiempos-resolutores`,
      { params }
    );
  }

  /** Matriz completa: una fila por resolutor y mes, sin páginas. */
  obtenerTiemposResolutoresMatriz(
    filtros: TicketsReportTimesDashboardFilters = {}
  ): Observable<TicketsReportTimesResolverMatriz> {
    return this.http.get<TicketsReportTimesResolverMatriz>(
      `${this.apiUrl}/tiempos-resolutores-matriz`,
      { params: this.construirParametros(filtros) }
    );
  }

  obtenerTiemposResolutoresGrafico(
    filtros: TicketsReportTimesDashboardFilters = {},
    limite: number = 10
  ): Observable<TicketsReportTimesGrafico> {
    const params = this.construirParametros(filtros)
      .set('limite', limite.toString());

    return this.http.get<TicketsReportTimesGrafico>(
      `${this.apiUrl}/tiempos-resolutores-grafico`,
      { params }
    );
  }

  obtenerTiemposProyectos(
    filtros: TicketsReportTimesDashboardFilters = {},
    pagina: number = 1,
    tamano: number = 25
  ): Observable<TicketsReportTimesProjectTabla> {

    const params = this.construirParametros(filtros)
      .set('pagina', pagina.toString())
      .set('tamano', tamano.toString());

    return this.http.get<TicketsReportTimesProjectTabla>(
      `${this.apiUrl}/tiempos-proyectos`,
      { params }
    );
  }

  /** Matriz completa: una fila por proyecto y mes, sin páginas. */
  obtenerTiemposProyectosMatriz(
    filtros: TicketsReportTimesDashboardFilters = {}
  ): Observable<TicketsReportTimesProjectMatriz> {
    return this.http.get<TicketsReportTimesProjectMatriz>(
      `${this.apiUrl}/tiempos-proyectos-matriz`,
      { params: this.construirParametros(filtros) }
    );
  }

  obtenerTiemposProyectosGrafico(
    filtros: TicketsReportTimesDashboardFilters = {},
    limite: number = 10
  ): Observable<TicketsReportTimesGrafico> {

    const params = this.construirParametros(filtros)
      .set('limite', limite.toString());

    return this.http.get<TicketsReportTimesGrafico>(
      `${this.apiUrl}/tiempos-proyectos-grafico`,
      { params }
    );
  }

  obtenerExploradorInformes(
    filtros: TicketsReportTimesDashboardFilters,
    resolutor: string | null,
    pagina: number = 1,
    tamano: number = 25,
    buscarTicket: string = ''
  ): Observable<TicketsReportTimesExploradorOut> {
    let params = this.construirParametros(filtros)
      .set('pagina', String(pagina))
      .set('tamano', String(tamano));
    if (resolutor) params = params.set('resolutor', resolutor);
    if (buscarTicket.trim()) params = params.set('buscar_ticket', buscarTicket.trim());
    return this.http.get<TicketsReportTimesExploradorOut>(
      `${this.apiUrl}/explorador-informes`, { params }
    );
  }

  // Las rutas históricas y su constructor de parámetros quedan intactos.
  private readonly ocupabilidadUrl = `${this.apiUrl}/ocupabilidad`;

  private parametrosOcupabilidad(f: TicketsOcupabilidadFiltros): HttpParams {
    const proyectos = [...new Set((f.proyectos ?? []).map(p => p.trim()).filter(Boolean))];
    const todos = f.todos_proyectos === true || proyectos.length === 0;
    let p = new HttpParams().set('grupo_resolutor', 'BASE DE DATOS Y EBS')
      .set('todos_proyectos', String(todos));
    if (f.desde) p = p.set('desde', f.desde);
    if (f.hasta) p = p.set('hasta', f.hasta);
    if (f.periodo) p = p.set('periodo', f.periodo);
    const prioridad = f.prioridad?.trim();
    if (prioridad) p = p.set('prioridad', prioridad);
    if (!todos) for (const proyecto of proyectos) p = p.append('proyectos', proyecto);
    // Lista repetida, sin CSV. Canonización compatible con el backend, sin mutar el snapshot.
    const estados = [...new Set((f.estados ?? []).map(e => e.trim().toLowerCase()).filter(Boolean))].sort();
    for (const estado of estados) p = p.append('estados', estado);
    return p;
  }
  obtenerFiltrosOcupabilidad(): Observable<TicketsOcupabilidadFiltrosOut> {
    return this.http.get<TicketsOcupabilidadFiltrosOut>(`${this.ocupabilidadUrl}/filters-ocupabilidad`,
      { params: new HttpParams().set('grupo_resolutor', 'BASE DE DATOS Y EBS') });
  }
  obtenerKpisOcupabilidad(f: TicketsOcupabilidadFiltros): Observable<TicketsOcupabilidadKPIOut> {
    return this.http.get<TicketsOcupabilidadKPIOut>(`${this.ocupabilidadUrl}/kpis-ocupabilidad`, { params: this.parametrosOcupabilidad(f) });
  }
  obtenerVolumenMensualOcupabilidad(f: TicketsOcupabilidadFiltros): Observable<TicketsReportTimesVolumenItem[]> {
    return this.http.get<TicketsReportTimesVolumenItem[]>(`${this.ocupabilidadUrl}/volumen-mensual`, { params: this.parametrosOcupabilidad({...f, periodo: undefined}) });
  }
  private parametrosTablaOcupabilidad(f: TicketsOcupabilidadFiltros, q: TicketsOcupabilidadConsultaTabla): HttpParams {
    let p = this.parametrosOcupabilidad(f).set('granularidad', q.granularidad)
      .set('pagina', String(q.pagina)).set('tamano', String(q.tamano)).set('buscar', q.buscar.trim());
    if (q.granularidad === 'semanal' && q.semana_desde) p = p.set('semana_desde', q.semana_desde);
    return p;
  }
  obtenerOcupabilidadResolutores(f: TicketsOcupabilidadFiltros, q: TicketsOcupabilidadConsultaTabla): Observable<TicketsOcupabilidadTablaOut> {
    return this.http.get<TicketsOcupabilidadTablaOut>(`${this.ocupabilidadUrl}/ocupabilidad-resolutores`, { params: this.parametrosTablaOcupabilidad(f,q) });
  }
  obtenerOcupabilidadProyectos(f: TicketsOcupabilidadFiltros, q: TicketsOcupabilidadConsultaTabla): Observable<TicketsOcupabilidadTablaOut> {
    return this.http.get<TicketsOcupabilidadTablaOut>(`${this.ocupabilidadUrl}/ocupabilidad-proyectos`, { params: this.parametrosTablaOcupabilidad(f,q) });
  }
  obtenerOcupabilidadResolutoresGrafico(f: TicketsOcupabilidadFiltros): Observable<TicketsOcupabilidadGraficoOut> {
    return this.http.get<TicketsOcupabilidadGraficoOut>(`${this.ocupabilidadUrl}/ocupabilidad-resolutores-grafico`, { params: this.parametrosOcupabilidad(f) });
  }
  obtenerOcupabilidadProyectosGrafico(f: TicketsOcupabilidadFiltros): Observable<TicketsOcupabilidadGraficoOut> {
    return this.http.get<TicketsOcupabilidadGraficoOut>(`${this.ocupabilidadUrl}/ocupabilidad-proyectos-grafico`, { params: this.parametrosOcupabilidad(f) });
  }

  private parametrosLocalesExplorador(p: HttpParams,
    q?: Pick<TicketsOcupabilidadConsultaExplorador, 'buscar_resolutor' | 'tipo_ticket' | 'motivos'>): HttpParams {
    const resolutor = q?.buscar_resolutor?.trim();
    const tipo = q?.tipo_ticket?.trim();
    if (resolutor) p = p.set('buscar_resolutor', resolutor);
    if (tipo && tipo.toLowerCase() !== 'todos') p = p.set('tipo_ticket', tipo);
    const motivos = [...new Set((q?.motivos ?? []).map(m => m.replace(/^ +| +$/g, '')).filter(Boolean))].sort();
    for (const motivo of motivos) p = p.append('motivos', motivo);
    return p;
  }

  obtenerTicketsOcupabilidad(f: TicketsOcupabilidadFiltros, q: TicketsOcupabilidadConsultaExplorador): Observable<TicketsOcupabilidadTicketsOut> {
    let params = this.parametrosLocalesExplorador(this.parametrosOcupabilidad(f), q)
      .set('pagina', String(q.pagina)).set('tamano', String(q.tamano));
    const buscar = q.buscar_ticket.trim();
    if (buscar) params = params.set('buscar_ticket', buscar);
    return this.http.get<TicketsOcupabilidadTicketsOut>(`${this.ocupabilidadUrl}/tickets`, { params });
  }

  obtenerIntervencionesOcupabilidad(f: TicketsOcupabilidadFiltros, ticketId: string,
    q?: Pick<TicketsOcupabilidadConsultaExplorador, 'buscar_resolutor' | 'tipo_ticket' | 'motivos'>): Observable<TicketsOcupabilidadIntervencionesOut> {
    return this.http.get<TicketsOcupabilidadIntervencionesOut>(
      `${this.ocupabilidadUrl}/tickets/${encodeURIComponent(ticketId)}/intervenciones`,
      { params: this.parametrosLocalesExplorador(this.parametrosOcupabilidad(f), q) });
  }

  /** Detalle efectivo de una celda semanal. No sustituir el rango global por el día. */
  obtenerDrilldownOcupabilidad(
    f: TicketsOcupabilidadFiltros,
    q: TicketsOcupabilidadDrilldownConsulta
  ): Observable<TicketsOcupabilidadDrilldownOut> {
    let params = this.parametrosOcupabilidad(f)
      .set('resolutor', q.resolutor.trim())
      .set('dia', q.dia)
      .set('semana_desde', q.semana_desde)
      .set('pagina', String(q.pagina))
      .set('tamano', String(q.tamano));
    const buscar = q.buscar_ticket.trim();
    if (buscar) params = params.set('buscar_ticket', buscar);
    return this.http.get<TicketsOcupabilidadDrilldownOut>(
      `${this.ocupabilidadUrl}/drilldown-resolutor`, { params });
  }
}
