import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import {
    TicketsManualUpdatesImportOut,
    TipoTicketParalelo,
    TicketsParallelDashboardFilters,
    TicketsParallelFilters,
    TicketsParallelKPI,
    TicketsParallelMonthlyItem,
    TicketsParallelResolverItem,
    TicketsParallelResolverPage,
    TicketsParallelResolverDurationPage,
    TicketsParallelProjectItem,
    TicketsParallelProjectPage,
    TicketsParallelTicketsOut,
    TicketsParallelContextPeriod,
    TicketsParallelDetailContextOut,
    TicketsParallelReportOut,
    TicketsParallelReportQuery,
    TicketsParallelDrilldownOut,
    TicketsParallelDrilldownQuery
} from '../models/tickets-manual-updates';

@Injectable({ providedIn: 'root' })
export class TicketsManualUpdatesService {

    private readonly apiUrl = 'api/tickets-manual-updates';

    constructor(private http: HttpClient) { }

    private construirParametros(
        filtros: TicketsParallelDashboardFilters = {}
    ): HttpParams {
        let params = new HttpParams();

        if (filtros.desde) {
            params = params.set('desde', filtros.desde);
        }
        if (filtros.hasta) {
            params = params.set('hasta', filtros.hasta);
        }
        // Omitir usa el grupo predeterminado del backend; vacío consulta todos.
        if (filtros.grupo_resolutor !== undefined) {
            params = params.set('grupo_resolutor', filtros.grupo_resolutor ?? '');
        }
        if (filtros.prioridad?.trim()) {
            params = params.set('prioridad', filtros.prioridad.trim());
        }
        if (filtros.motivo?.trim()) {
            params = params.set('motivo', filtros.motivo.trim());
        }
        if (filtros.ticket_type) {
            params = params.set('ticket_type', filtros.ticket_type);
        }
        params = params.set('todos_proyectos', String(filtros.todos_proyectos ?? false));
        // Conservar false explícito. Si se omite, FastAPI aplica true.
        if (filtros.incluir_tareas !== undefined) {
            params = params.set('incluir_tareas', String(filtros.incluir_tareas));
        }

        const proyectos = [...new Set(
            (filtros.proyectos ?? []).map(proyecto => proyecto.trim()).filter(Boolean)
        )];
        for (const proyecto of proyectos) {
            params = params.append('proyectos', proyecto);
        }
        return params;
    }

    private construirPaginacion(params: HttpParams, pagina: number, tamano: number): HttpParams {
        return params.set('pagina', pagina.toString()).set('tamano', tamano.toString());
    }

    importarExcel(archivo: File): Observable<TicketsManualUpdatesImportOut> {
        const formData = new FormData();
        formData.append('archivo', archivo, archivo.name);

        return this.http.post<TicketsManualUpdatesImportOut>(
            `${this.apiUrl}/import`,
            formData
        );
    }

    obtenerFiltros(
        grupoResolutor: string | null = 'BASE DE DATOS Y EBS',
        filtros: TicketsParallelDashboardFilters = {}
    ): Observable<TicketsParallelFilters> {
        const params = this.construirParametros({ ...filtros, grupo_resolutor: grupoResolutor });
        return this.http.get<TicketsParallelFilters>(`${this.apiUrl}/filters`, { params });
    }

    obtenerKpis(filtros: TicketsParallelDashboardFilters = {}): Observable<TicketsParallelKPI> {
        return this.http.get<TicketsParallelKPI>(`${this.apiUrl}/kpis`, {
            params: this.construirParametros(filtros)
        });
    }

    obtenerResumenEjecutivoMensual(
        filtros: TicketsParallelDashboardFilters = {}
    ): Observable<TicketsParallelMonthlyItem[]> {
        return this.http.get<TicketsParallelMonthlyItem[]>(`${this.apiUrl}/resumen-ejecutivo-mensual`, {
            params: this.construirParametros(filtros)
        });
    }

    /** Conjunto completo para gráficos, rankings y filtros locales. */
    obtenerParalelosResolutores(
        filtros: TicketsParallelDashboardFilters = {}
    ): Observable<TicketsParallelResolverItem[]> {
        return this.http.get<TicketsParallelResolverItem[]>(`${this.apiUrl}/paralelos-resolutores`, {
            params: this.construirParametros(filtros)
        });
    }

    obtenerParalelosResolutoresPaginados(
        filtros: TicketsParallelDashboardFilters = {},
        pagina: number = 1,
        tamano: number = 10
    ): Observable<TicketsParallelResolverPage> {
        const params = this.construirPaginacion(this.construirParametros(filtros), pagina, tamano);
        return this.http.get<TicketsParallelResolverPage>(`${this.apiUrl}/paralelos-resolutores`, { params });
    }

    /** Duración única por resolutor vigente. El rango filtra CADA periodo, no la suma total. */
    obtenerDuracionParalelosResolutores(
        filtros: TicketsParallelDashboardFilters = {},
        pagina: number = 1,
        tamano: number = 100,
        minimoSegundos: number | null = null,
        maximoSegundos: number | null = null
    ): Observable<TicketsParallelResolverDurationPage> {
        let params = this.construirPaginacion(this.construirParametros(filtros), pagina, tamano);
        if (minimoSegundos !== null) {
            params = params.set('duracion_min_segundos', String(minimoSegundos));
        }
        if (maximoSegundos !== null) {
            params = params.set('duracion_max_segundos', String(maximoSegundos));
        }
        return this.http.get<TicketsParallelResolverDurationPage>(
            `${this.apiUrl}/paralelos-resolutores-duracion`, { params }
        );
    }

    obtenerParalelosTickets(
        filtros: TicketsParallelDashboardFilters = {},
        pagina: number = 1,
        tamano: number = 25,
        tipoTicketLocal: TipoTicketParalelo | null = null,
        resolutorBusqueda: string = '',
        ticketBusqueda: string = ''
    ): Observable<TicketsParallelTicketsOut> {

        let params = this.construirPaginacion(
            this.construirParametros(filtros),
            pagina,
            tamano
        );

        if (tipoTicketLocal) {
            params = params.set(
                'tipo_ticket_local',
                tipoTicketLocal
            );
        }

        if (resolutorBusqueda.trim()) {
            params = params.set(
                'resolutor_busqueda',
                resolutorBusqueda.trim()
            );
        }

        if (ticketBusqueda.trim()) {
            params = params.set('ticket_busqueda', ticketBusqueda.trim());
        }

        return this.http.get<TicketsParallelTicketsOut>(
            `${this.apiUrl}/paralelos-tickets`,
            { params }
        );
    }

    /** La API identifica el ticket/atención por Ticket_ID, tipo y resolutor canónico.
     * El periodo opcional recupera también las acciones originales de una celda.
     */
    obtenerDetalleTicketParalelo(
        ticketId: string,
        tipoTicket: TipoTicketParalelo,
        resolutor: string,
        filtros: TicketsParallelDashboardFilters = {},
        periodo?: TicketsParallelContextPeriod
    ): Observable<TicketsParallelDetailContextOut> {
        let params = this.construirParametros(filtros)
            .set('tipo_ticket', tipoTicket)
            .set('resolutor', resolutor);
        if (periodo) {
            params = params.set('periodo_desde', periodo.periodo_desde)
                .set('periodo_hasta', periodo.periodo_hasta);
        }
        return this.http.get<TicketsParallelDetailContextOut>(
            `${this.apiUrl}/paralelos-tickets/${encodeURIComponent(ticketId)}/detalle`,
            { params }
        );
    }


    /** Reporte V2. Los totales de la respuesta son independientes de la página. */
    obtenerReporteParalelosResolutores(
        filtros: TicketsParallelDashboardFilters = {},
        opciones: TicketsParallelReportQuery = {}
    ): Observable<TicketsParallelReportOut> {
        const vista = opciones.vista ?? 'mensual';
        let params = this.construirPaginacion(this.construirParametros(filtros),
            opciones.pagina ?? 1, opciones.tamano ?? 25)
            .set('vista', vista)
            .set('orden', opciones.orden ?? 'tickets')
            .set('direccion', opciones.direccion ?? 'desc');
        if (vista === 'semanal' && opciones.semana) {
            params = params.set('semana', opciones.semana);
        }
        if (opciones.resolutor_busqueda?.trim()) {
            params = params.set('resolutor_busqueda', opciones.resolutor_busqueda.trim());
        }
        if (opciones.incluir_resolutores_sin_paralelismo === true) {
            params = params.set('incluir_resolutores_sin_paralelismo', 'true');
        }
        return this.http.get<TicketsParallelReportOut>(
            `${this.apiUrl}/paralelos-resolutores-reporte`, { params }
        );
    }

    /** Mantener filtros del reporte original y recortar únicamente el periodo de la celda. */
    obtenerDrilldownParalelosResolutores(
        filtros: TicketsParallelDashboardFilters,
        opciones: TicketsParallelDrilldownQuery
    ): Observable<TicketsParallelDrilldownOut> {
        let params = this.construirPaginacion(this.construirParametros(filtros),
            opciones.pagina ?? 1, opciones.tamano ?? 25)
            .set('usuario_id', String(opciones.usuario_id))
            .set('periodo_desde', opciones.periodo_desde)
            .set('periodo_hasta', opciones.periodo_hasta)
            .set('orden', opciones.orden ?? 'tiempo');
        if (opciones.ticket_busqueda?.trim()) {
            params = params.set('ticket_busqueda', opciones.ticket_busqueda.trim());
        }
        return this.http.get<TicketsParallelDrilldownOut>(
            `${this.apiUrl}/paralelos-resolutores-drilldown`, { params }
        );
    }

    /** Conjunto completo para gráficos y filtros locales por nombre o ALP. */
    obtenerParalelosProyectos(
        filtros: TicketsParallelDashboardFilters = {}
    ): Observable<TicketsParallelProjectItem[]> {
        return this.http.get<TicketsParallelProjectItem[]>(`${this.apiUrl}/paralelos-proyectos`, {
            params: this.construirParametros(filtros)
        });
    }

    obtenerParalelosProyectosPaginados(
        filtros: TicketsParallelDashboardFilters = {},
        pagina: number = 1,
        tamano: number = 10
    ): Observable<TicketsParallelProjectPage> {
        const params = this.construirPaginacion(this.construirParametros(filtros), pagina, tamano);
        return this.http.get<TicketsParallelProjectPage>(`${this.apiUrl}/paralelos-proyectos`, { params });
    }
}


