import type { ResolutorMetrica } from '../models/resolutor-dashboard';
import { normalizarGruposResolutores, type SolicitudReporteConGrupos } from '../utils/grupos-resolutores';
import { Injectable } from '@angular/core';
import { HttpClient, HttpErrorResponse, HttpParams } from '@angular/common/http';
import { Observable, TimeoutError, map, timeout } from 'rxjs';
import { IncidentConsolidatedDiagnosticoIAIn, IncidentConsolidatedDiagnosticoIAOut, IncidentConsolidatedMitigacionIAIn, IncidentConsolidatedMitigacionIAOut } from '../models/incident-consolidated';
import { IncidentConsolidatedFilters, IncidentConsolidatedMultiDashboardFilters, IncidentConsolidatedKPI, IncidentConsolidatedVolumenItem, IncidentConsolidatedProyectoItem, IncidentConsolidatedTipoItem, IncidentConsolidatedPrioridadItem, IncidentConsolidatedTopProyectos, IncidentConsolidatedPrioridadMensualItem, IncidentConsolidatedRendimientoOut, IncidentConsolidatedExploradorDescripcionesOut, IncidentConsolidatedDetalleEventosOut, IncidentConsolidatedIncidentesPorcentajesOut, IncidentConsolidatedTopDescripcionProyectoOut, IncidentConsolidatedTopDetallesOut, IncidentConsolidatedTicketsPorResolutorOut, IncidentConsolidatedTicketsOut, IncidentConsolidatedAnalisisEjecutivoIAOut } from '../models/incident-consolidated';
import { ImportResultado } from '../models/import-result';

import {
    IncidentConsolidatedAtribucionOut,
    IncidentConsolidatedTopServidoresOut,
    IncidentConsolidatedAnalisisCausasOut,
    IncidentConsolidatedDistribucionAjustadaOut,
    IncidentConsolidatedPrincipalesHallazgosOut,
    IncidentConsolidatedConclusionesOut
} from '../models/incident-consolidated';




import type {
    IncidentReportIACode, IncidentReportIAIn, IncidentReportIAOut,
    IncidentReportR01IAIn, IncidentReportR02IAIn, IncidentReportR03IAIn,
    IncidentReportR04IAIn, IncidentReportIAFailure,
} from '../models/incident-report-ai';

// Margen sobre los 40 s del proveedor, incluyendo conciliación SQL y transporte.
const REPORTE_IA_TIMEOUT_MS = 90_000;

class RespuestaReporteIAInvalida extends Error {
    constructor() {
        super('REPORTE_IA_RESPUESTA_INVALIDA');
        this.name = 'RespuestaReporteIAInvalida';
    }
}

function esObjeto(valor: unknown): valor is Record<string, unknown> {
    return typeof valor === 'object' && valor !== null && !Array.isArray(valor);
}

function esTexto(valor: unknown): valor is string {
    return typeof valor === 'string' && valor.trim().length > 0;
}

function esListaTextos(valor: unknown, minimo: number, maximo: number): valor is string[] {
    return Array.isArray(valor) && valor.length >= minimo && valor.length <= maximo && valor.every(esTexto);
}

function validarRespuestaReporteIA<R extends IncidentReportIACode>(
    valor: unknown, reporte: R
): IncidentReportIAOut<R> {
    const cantidadRecomendaciones = reporte === 'R01' ? 1 : 3;
    if (!esObjeto(valor) || valor['origen'] !== 'ia' || valor['reporte'] !== reporte ||
        !esTexto(valor['modelo']) || !esListaTextos(valor['hallazgos'], 1, 4) ||
        !esTexto(valor['conclusion']) ||
        !esListaTextos(valor['recomendaciones'], cantidadRecomendaciones, cantidadRecomendaciones) ||
        !(valor['advertencia'] === null || typeof valor['advertencia'] === 'string')) {
        throw new RespuestaReporteIAInvalida();
    }
    // No reconstruir ni modificar la narrativa que ya validó FastAPI.
    return {
        origen: 'ia', reporte, modelo: valor['modelo'], hallazgos: valor['hallazgos'],
        conclusion: valor['conclusion'], recomendaciones: valor['recomendaciones'],
        advertencia: valor['advertencia'],
    };
}

/** Decide la acción; el componente padre valida vigencia antes del fallback/PNG. */
export function clasificarErrorReporteIA(error: unknown): IncidentReportIAFailure {
    if (error instanceof RespuestaReporteIAInvalida) {
        return { accion: 'reglas', codigo: 'REPORTE_IA_RESPUESTA_INVALIDA' };
    }
    if (error instanceof TimeoutError) {
        return { accion: 'reglas', codigo: 'REPORTE_IA_TIMEOUT' };
    }
    if (error instanceof HttpErrorResponse) {
        const cuerpo: unknown = error.error;
        const detalle = esObjeto(cuerpo) ? cuerpo['detail'] : null;
        if (error.status === 409) {
            return { accion: 'actualizar', codigo: 'REPORTE_DATOS_DESACTUALIZADOS' };
        }
        if (error.status === 400 || error.status === 422) {
            return { accion: 'bloquear', codigo: 'REPORTE_SOLICITUD_INVALIDA' };
        }
        if (error.status === 401 || error.status === 403) {
            return { accion: 'bloquear', codigo: 'REPORTE_ACCESO_DENEGADO' };
        }
        if (error.status === 503 && esObjeto(detalle) && detalle['codigo'] === 'REPORTE_IA_NO_DISPONIBLE') {
            return { accion: 'reglas', codigo: 'REPORTE_IA_NO_DISPONIBLE' };
        }
        if (error.status === 0) {
            return { accion: 'reglas', codigo: 'REPORTE_IA_ERROR_CONEXION' };
        }
        if (error.status === 502 || error.status === 504) {
            return { accion: 'reglas', codigo: 'REPORTE_IA_ERROR_GATEWAY' };
        }
        // Angular puede reportar error de parseo JSON aun con HTTP 2xx.
        if (error.status >= 200 && error.status < 300) {
            return { accion: 'reglas', codigo: 'REPORTE_IA_RESPUESTA_INVALIDA' };
        }
    }
    // 500 SQL, ruta inexistente o errores desconocidos no se ocultan como fallback.
    return { accion: 'bloquear', codigo: 'REPORTE_ERROR_NO_CLASIFICADO' };
}

@Injectable({ providedIn: 'root' })
export class IncidentConsolidatedService {
    private readonly apiUrl = 'api/incident-consolidated';

    constructor(private http: HttpClient) { }

    // IA: los filtros viajan en el cuerpo POST, no como HttpParams.
    diagnosticarTendenciasIA(
        solicitud: IncidentConsolidatedDiagnosticoIAIn
    ): Observable<IncidentConsolidatedDiagnosticoIAOut> {
        return this.http.post<IncidentConsolidatedDiagnosticoIAOut>(
            `${this.apiUrl}/ia/diagnostico-tendencias`, solicitud
        );
    }

    mitigarAlertasIA(
        solicitud: IncidentConsolidatedMitigacionIAIn
    ): Observable<IncidentConsolidatedMitigacionIAOut> {
        return this.http.post<IncidentConsolidatedMitigacionIAOut>(
            `${this.apiUrl}/ia/mitigacion-alertas`, solicitud
        );
    }

    // Reportes PNG R01–R04: llamar solo al solicitar la descarga.
    generarReporteMensualIA(solicitud: SolicitudReporteConGrupos<IncidentReportR01IAIn>): Observable<IncidentReportIAOut<'R01'>> {
        return this.solicitarReporteIA('R01', solicitud);
    }

    generarReporteProyectosIA(solicitud: SolicitudReporteConGrupos<IncidentReportR02IAIn>): Observable<IncidentReportIAOut<'R02'>> {
        return this.solicitarReporteIA('R02', solicitud);
    }

    generarReporteProyectoMensualIA(solicitud: SolicitudReporteConGrupos<IncidentReportR03IAIn>): Observable<IncidentReportIAOut<'R03'>> {
        return this.solicitarReporteIA('R03', solicitud);
    }

    generarReporteAlertasRecurrentesIA(solicitud: SolicitudReporteConGrupos<IncidentReportR04IAIn>): Observable<IncidentReportIAOut<'R04'>> {
        return this.solicitarReporteIA('R04', solicitud);
    }

    private solicitarReporteIA<R extends IncidentReportIACode>(
        reporte: R, solicitud: SolicitudReporteConGrupos<Extract<IncidentReportIAIn, { readonly reporte: R }>>
    ): Observable<IncidentReportIAOut<R>> {
        return this.http.post<unknown>(
            `${this.apiUrl}/ia/reportes-ejecutivos/${reporte.toLowerCase()}`, solicitud
        ).pipe(
            timeout(REPORTE_IA_TIMEOUT_MS),
            map(respuesta => validarRespuestaReporteIA(respuesta, reporte))
        );
    }

    private construirParametros(filtros: IncidentConsolidatedMultiDashboardFilters = {}): HttpParams {
        let params = new HttpParams();
        if (filtros.desde) {
            params = params.set(
                'desde',
                filtros.desde
            );
        }

        if (filtros.hasta) {
            params = params.set(
                'hasta',
                filtros.hasta
            );
        }

        if (filtros.prioridad) {
            params = params.set(
                'prioridad',
                filtros.prioridad
            );
        }

        if (filtros.motivo_estado) {
            params = params.set(
                'motivo_estado',
                filtros.motivo_estado
            );
        }

        if (filtros.motivo_resolucion) {
            params = params.set(
                'motivo_resolucion',
                filtros.motivo_resolucion
            );
        }

        for (const grupo of normalizarGruposResolutores(filtros.grupo_resolutor)) {
            params = params.append('grupo_resolutor', grupo);
        }

        if (filtros.proyecto) {
            params = params.set(
                'proyecto',
                filtros.proyecto
            );
        }


        if (filtros.proyectos_excluidos?.length) {

            const proyectos = [
                ...new Set(
                    filtros.proyectos_excluidos
                        .map(proyecto => proyecto.trim())
                        .filter(proyecto => proyecto.length > 0)
                )
            ];

            for (const proyecto of proyectos) {

                params = params.append(
                    'proyectos_excluidos',
                    proyecto
                );

            }
        }


        if (filtros.nombre_resolutor) {
            params = params.set(
                'nombre_resolutor',
                filtros.nombre_resolutor
            );
        }

        if (filtros.descripcion) {
            params = params.set(
                'descripcion',
                filtros.descripcion
            );
        }

        if (filtros.periodo) {
            params = params.set(
                'periodo',
                filtros.periodo
            );
        }

        if (filtros.tipo_incidente?.length) {

            const tipos = [
                ...new Set(
                    filtros.tipo_incidente
                        .map(tipo => tipo.trim())
                        .filter(tipo => tipo.length > 0)
                )
            ];

            for (const tipo of tipos) {

                params = params.append(
                    'tipo_incidente',
                    tipo
                );

            }
        }

        if (filtros.detalle_id) {
            params = params.set(
                'detalle_id',
                filtros.detalle_id
            );
        }

        // FILTRO DINÁMICO POR TICKET ID
        if (filtros.ticket_id) {
            params = params.set(
                'ticket_id',
                filtros.ticket_id.trim()
            );
        }

        return params;
    }


    importarExcel(archivo: File): Observable<ImportResultado> {
        const formData = new FormData();
        formData.append('archivo', archivo, archivo.name);

        return this.http.post<ImportResultado>(
            `${this.apiUrl}/import`,
            formData
        );
    }


    obtenerFiltros(): Observable<IncidentConsolidatedFilters> {
        return this.http.get<IncidentConsolidatedFilters>(
            `${this.apiUrl}/filters`
        );
    }

    obtenerKpis(filtros: IncidentConsolidatedMultiDashboardFilters = {}): Observable<IncidentConsolidatedKPI> {
        return this.http.get<IncidentConsolidatedKPI>(
            `${this.apiUrl}/kpis`,
            {
                params: this.construirParametros(filtros)
            }
        );
    }

    obtenerVolumenMensual(filtros: IncidentConsolidatedMultiDashboardFilters = {}): Observable<IncidentConsolidatedVolumenItem[]> {
        return this.http.get<IncidentConsolidatedVolumenItem[]>(
            `${this.apiUrl}/volumen-mensual`,
            {
                params: this.construirParametros(filtros)
            }
        );
    }

    obtenerProyectos(filtros: IncidentConsolidatedMultiDashboardFilters = {}): Observable<IncidentConsolidatedProyectoItem[]> {
        return this.http.get<IncidentConsolidatedProyectoItem[]>(
            `${this.apiUrl}/proyectos`,
            {
                params: this.construirParametros(filtros)
            }
        );
    }

    obtenerTipos(filtros: IncidentConsolidatedMultiDashboardFilters = {}): Observable<IncidentConsolidatedTipoItem[]> {
        return this.http.get<IncidentConsolidatedTipoItem[]>(
            `${this.apiUrl}/tipos`,
            {
                params: this.construirParametros(filtros)
            }
        );
    }


    obtenerPrioridades(filtros: IncidentConsolidatedMultiDashboardFilters = {}): Observable<IncidentConsolidatedPrioridadItem[]> {
        return this.http.get<IncidentConsolidatedPrioridadItem[]>(
            `${this.apiUrl}/prioridades`,
            {
                params: this.construirParametros(filtros)
            }
        );
    }

    obtenerTopProyectos(filtros: IncidentConsolidatedMultiDashboardFilters = {}): Observable<IncidentConsolidatedTopProyectos> {
        return this.http.get<IncidentConsolidatedTopProyectos>(
            `${this.apiUrl}/top-proyectos`,
            {
                params: this.construirParametros(filtros)
            }
        );
    }

    obtenerPrioridadMensual(filtros: IncidentConsolidatedMultiDashboardFilters = {}): Observable<IncidentConsolidatedPrioridadMensualItem[]> {
        return this.http.get<IncidentConsolidatedPrioridadMensualItem[]>(
            `${this.apiUrl}/prioridad-mensual`,
            {
                params: this.construirParametros(filtros)
            }
        );
    }

    obtenerRendimientoResolutores(
        filtros: IncidentConsolidatedMultiDashboardFilters = {},
        pagina: number = 1,
        tamano: number = 20,
        metrica: ResolutorMetrica = 'tickets'
    ): Observable<IncidentConsolidatedRendimientoOut> {

        const params = this.construirParametros(filtros)
            .set('pagina', pagina.toString())
            .set('tamano', tamano.toString())
            .set('metrica', metrica);

        return this.http.get<IncidentConsolidatedRendimientoOut>(
            `${this.apiUrl}/rendimiento-resolutores`,
            { params }
        );
    }


    obtenerExploradorDescripciones(
        filtros: IncidentConsolidatedMultiDashboardFilters = {},
        pagina: number = 1,
        tamano: number = 20,
        buscar?: string
    ): Observable<IncidentConsolidatedExploradorDescripcionesOut> {

        let params = this.construirParametros(filtros)
            .set('pagina', pagina.toString())
            .set('tamano', tamano.toString());

        if (buscar?.trim()) {
            params = params.set('buscar', buscar.trim());
        }

        return this.http.get<IncidentConsolidatedExploradorDescripcionesOut>(
            `${this.apiUrl}/explorador-descripciones`,
            { params }
        );
    }


    obtenerDetalleEventosTecnicos(
        filtros: IncidentConsolidatedMultiDashboardFilters = {},
        pagina: number = 1,
        tamano: number = 20,
        buscar?: string
    ): Observable<IncidentConsolidatedDetalleEventosOut> {

        let params = this.construirParametros(filtros)
            .set('pagina', pagina.toString())
            .set('tamano', tamano.toString());

        if (buscar?.trim()) {
            params = params.set('buscar', buscar.trim());
        }

        return this.http.get<IncidentConsolidatedDetalleEventosOut>(
            `${this.apiUrl}/detalle-eventos-tecnicos`,
            { params }
        );
    }


    obtenerIncidentesPorcentajes(
        filtros: IncidentConsolidatedMultiDashboardFilters = {},
        limite: number = 20
    ): Observable<IncidentConsolidatedIncidentesPorcentajesOut> {

        const params = this.construirParametros(filtros)
            .set('limite', limite.toString());

        return this.http.get<IncidentConsolidatedIncidentesPorcentajesOut>(
            `${this.apiUrl}/incidentes-porcentajes`,
            { params }
        );
    }


    obtenerTopDescripcionesProyectos(
        filtros: IncidentConsolidatedMultiDashboardFilters = {}
    ): Observable<IncidentConsolidatedTopDescripcionProyectoOut> {

        return this.http.get<IncidentConsolidatedTopDescripcionProyectoOut>(
            `${this.apiUrl}/top-descripciones-proyectos`,
            {
                params: this.construirParametros(filtros)
            }
        );
    }

    obtenerTopDetalles(
        filtros: IncidentConsolidatedMultiDashboardFilters = {}
    ): Observable<IncidentConsolidatedTopDetallesOut> {

        return this.http.get<IncidentConsolidatedTopDetallesOut>(
            `${this.apiUrl}/top-detalles`,
            {
                params: this.construirParametros(filtros)
            }
        );
    }

    obtenerTicketsPorResolutor(
        filtros: IncidentConsolidatedMultiDashboardFilters = {},
        limite: number = 5,
        metrica: ResolutorMetrica = 'tickets'
    ): Observable<IncidentConsolidatedTicketsPorResolutorOut> {

        const params = this.construirParametros(filtros)
            .set('tamano', limite.toString())
            .set('metrica', metrica);

        return this.http.get<IncidentConsolidatedTicketsPorResolutorOut>(
            `${this.apiUrl}/tickets-por-resolutor`,
            { params }
        );

    }


    obtenerTickets(
        filtros: IncidentConsolidatedMultiDashboardFilters = {},
        pagina: number = 1,
        tamano: number = 10
    ): Observable<IncidentConsolidatedTicketsOut> {

        const params = this.construirParametros(filtros)
            .set('pagina', pagina.toString())
            .set('tamano', tamano.toString());

        return this.http.get<IncidentConsolidatedTicketsOut>(
            `${this.apiUrl}/tickets`,
            { params }
        );
    }





    // 1. DISTRIBUCION POR ATRIBUCION ORIGINAL
    obtenerAtribucionIncidentes(
        filtros: IncidentConsolidatedMultiDashboardFilters = {}
    ): Observable<IncidentConsolidatedAtribucionOut> {

        return this.http.get<IncidentConsolidatedAtribucionOut>(
            `${this.apiUrl}/atribucion-incidentes`,
            {
                params: this.construirParametros(filtros)
            }
        );
    }



    // 2. TOP DE SERVIDORES CON MAS INCIDENTES
    obtenerTopServidores(
        filtros: IncidentConsolidatedMultiDashboardFilters = {},
        limite: number = 10
    ): Observable<IncidentConsolidatedTopServidoresOut> {

        const params = this.construirParametros(filtros)
            .set('limite', limite.toString());

        return this.http.get<IncidentConsolidatedTopServidoresOut>(
            `${this.apiUrl}/top-servidores`,
            { params }
        );
    }



    // 3. ANALISIS DE CAUSAS V3
    obtenerAnalisisCausas(
        filtros: IncidentConsolidatedMultiDashboardFilters = {}
    ): Observable<IncidentConsolidatedAnalisisCausasOut> {

        return this.http.get<IncidentConsolidatedAnalisisCausasOut>(
            `${this.apiUrl}/analisis-causas`,
            {
                params: this.construirParametros(filtros)
            }
        );
    }



    // 4. DISTRIBUCION AJUSTADA POR ANALISIS DE CAUSA
    obtenerDistribucionAjustadaCausas(
        filtros: IncidentConsolidatedMultiDashboardFilters = {}
    ): Observable<IncidentConsolidatedDistribucionAjustadaOut> {

        return this.http.get<IncidentConsolidatedDistribucionAjustadaOut>(
            `${this.apiUrl}/distribucion-ajustada-causas`,
            {
                params: this.construirParametros(filtros)
            }
        );
    }



    // 5. PRINCIPALES HALLAZGOS
    obtenerPrincipalesHallazgos(
        filtros: IncidentConsolidatedMultiDashboardFilters = {},
        incluirServidores: boolean = false
    ): Observable<IncidentConsolidatedPrincipalesHallazgosOut> {

        const params = this.construirParametros(filtros)
            .set(
                'incluir_servidores',
                incluirServidores.toString()
            );

        return this.http.get<IncidentConsolidatedPrincipalesHallazgosOut>(
            `${this.apiUrl}/principales-hallazgos`,
            { params }
        );
    }



    // 6. CONCLUSIONES
    obtenerConclusiones(
        filtros: IncidentConsolidatedMultiDashboardFilters = {},
        incluirServidores: boolean = false
    ): Observable<IncidentConsolidatedConclusionesOut> {

        const params = this.construirParametros(filtros)
            .set(
                'incluir_servidores',
                incluirServidores.toString()
            );

        return this.http.get<IncidentConsolidatedConclusionesOut>(
            `${this.apiUrl}/conclusiones`,
            { params }
        );
    }



    // 7. ANÁLISIS EJECUTIVO CON INTELIGENCIA ARTIFICIAL
    generarAnalisisEjecutivoIA(
        filtros: IncidentConsolidatedMultiDashboardFilters = {},
        incluirServidores: boolean = false
    ): Observable<IncidentConsolidatedAnalisisEjecutivoIAOut> {

        const params = new HttpParams().set(
            'incluir_servidores',
            incluirServidores.toString()
        );

        return this.http.post<IncidentConsolidatedAnalisisEjecutivoIAOut>(
            `${this.apiUrl}/analisis-ejecutivo-ia`,
            filtros,
            { params }
        );
    }


}


