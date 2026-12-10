# Contrato de API

## Alcance y convenciones

Este inventario se deriva de `Gestión_tickets/app/main.py`, los routers incluidos, sus `response_model` y los servicios HTTP de `fronted-tickets/src/app/services/`. Describe el contrato declarado en el código; no se ejecutó FastAPI ni se comparó contra una instancia desplegada. La respuesta efectiva también depende de la lógica del servicio y los datos disponibles.

Las rutas aquí se expresan tal como las publica FastAPI, sin prefijo `/api`. En `ng serve`, los servicios Angular anteponen `api/` y `proxy.conf.json` elimina `/api` antes de reenviar la solicitud. `db`, `response` y `BackgroundTasks` son dependencias/objetos internos de FastAPI, no parámetros HTTP.

En las tablas, los parámetros de una clase `*DashboardFilters` inyectada mediante `Depends` son query parameters. Las listas se tipan como repetibles/lista en FastAPI; el formato concreto de serialización de varios valores debe confirmarse con cada `HttpParams` consumidor.

## Registro consolidado al 09/12/2026

Actualización documental del **09/12/2026** por inspección estática; no se ejecutaron aplicaciones, pruebas, builds, SQL ni proveedores IA.

14 routers incluidos desde [main.py](../Gestión_tickets/app/main.py), 163 operaciones de router y GET raíz: **164 pares únicos**. La edición amplía 112 pares documentados con 52 faltantes; excluye rutas automáticas OpenAPI/docs. No se importó la aplicación.

| Router | Prefijo | Operaciones | Uso / consumidor |
| --- | --- | ---: | --- |
| [ai_chat_controller.py](../Gestión_tickets/app/controllers/ai_chat_controller.py) | `/ai-chat` | 4 | ai-chat.service.ts |
| [auth_controller.py](../Gestión_tickets/app/controllers/auth_controller.py) | `/auth` | 1 | Autenticación; user.service.ts |
| [change_consolidated_controller.py](../Gestión_tickets/app/controllers/change_consolidated_controller.py) | `/change-consolidated` | 17 | change-consolidated.service.ts |
| [daily_report_controller.py](../Gestión_tickets/app/controllers/daily_report_controller.py) | `/daily-report` | 6 | daily-report.service.ts |
| [etl_test_controller.py](../Gestión_tickets/app/controllers/etl_test_controller.py) | `/etl-test` | 2 | Prueba SQLite; sin consumidor Angular identificado |
| [home_controller.py](../Gestión_tickets/app/controllers/home_controller.py) | `/home` | 1 | home.service.ts |
| [incident_consolidated_controller.py](../Gestión_tickets/app/controllers/incident_consolidated_controller.py) | `/incident-consolidated` | 26 | incident-consolidated.service.ts |
| [incident_sla_controller.py](../Gestión_tickets/app/controllers/incident_sla_controller.py) | `/incident-sla` | 13 | incident-sla.service.ts |
| [requirement_categorization_audit_controller.py](../Gestión_tickets/app/controllers/requirement_categorization_audit_controller.py) | `/requirement-categorization-audit` | 17 | requirement-categorization-audit.service.ts |
| [requirement_consolidated_controller.py](../Gestión_tickets/app/controllers/requirement_consolidated_controller.py) | `/requirement-consolidated` | 19 | requirement-consolidated.service.ts |
| [requirement_sla_controller.py](../Gestión_tickets/app/controllers/requirement_sla_controller.py) | `/requirement-sla` | 22 | requirement-sla.service.ts |
| [task_consolidated_controller.py](../Gestión_tickets/app/controllers/task_consolidated_controller.py) | `/task-consolidated` | 12 | task-consolidated.service.ts |
| [tickets_manual_updates_controller.py](../Gestión_tickets/app/controllers/tickets_manual_updates_controller.py) | `/tickets-manual-updates` | 8 | Importación y Atención Paralela; tickets-manual-updates.service.ts |
| [tickets_report_times_controller.py](../Gestión_tickets/app/controllers/tickets_report_times_controller.py) | `/tickets-report-times` | 15 | tickets-report-times.service.ts |

GET raíz es auxiliar de estado, sin cliente Angular identificado, y no verifica BD ni IA. Los demás routers funcionales incluyen lectura y operaciones de escritura: POST de importación, chat y auditorías pueden producir efectos.

## Inventario de endpoints

### Base, autenticación y panel

| Método y ruta | Parámetros HTTP | Respuesta declarada | Consumidor Angular |
|---|---|---|---|
| `GET /` | — | Objeto JSON con `mensaje` | Sin servicio identificado |
| `POST /auth/login` | JSON `UserLogin`: `correo`, `password` | `TokenLogin` | `user.service.ts`; modelo `user.ts` / `token.ts` |
| `GET /home/resumen` | — | `HomeResumenOut` | `home.service.ts`; `home.ts` |

### SLA de incidentes

Los endpoints de consulta reciben los query parameters de `IncidentSLADashboardFilters`, salvo cuando se indica otra cosa.

| Método y ruta | Parámetros adicionales | Respuesta declarada | Consumidor Angular |
|---|---|---|---|
| `POST /incident-sla/import` | multipart `archivo` | `SLAImportOut` | `incident-sla.service.ts`; `import-result.ts` |
| `GET /incident-sla/filters` | — | `IncidentSLAFiltersOut` | `incident-sla.service.ts`; `incident-sla.ts` |
| `GET /incident-sla/kpis` | filtros SLA | `IncidentSLAKPIOut` | Ídem |
| `GET /incident-sla/insights` | filtros SLA | `IncidentSLAInsightsOut` | Ídem |
| `GET /incident-sla/sla-solucion-tendencia` | filtros SLA | `list[IncidentSLATrendItem]` | Ídem |
| `GET /incident-sla/volumen-incidentes` | filtros SLA | `list[IncidentSLAVolumenItem]` | Ídem |
| `GET /incident-sla/proyectos` | filtros SLA | `list[IncidentSLAProyectoItem]` | Ídem |
| `GET /incident-sla/pareto-tipos` | filtros SLA | `list[IncidentSLAParetoItem]` | Ídem |
| `GET /incident-sla/tendencia-incidentes` | filtros SLA | `IncidentSLATendenciaOut` | Ídem |
| `GET /incident-sla/resolutores` | filtros SLA | `list[IncidentSLAResolutorItem]` | Ídem |
| `GET /incident-sla/tickets` | filtros SLA; `pagina` ≥ 1 (default 1), `tamano` 1–100 (default 10) | `IncidentSLATicketsOut` | Ídem |

### SLA de requerimientos

Los endpoints de consulta reciben `RequirementSLADashboardFilters`, salvo cuando se indica otra cosa.

| Método y ruta | Parámetros adicionales | Respuesta declarada | Consumidor Angular |
|---|---|---|---|
| `POST /requirement-sla/import` | multipart `archivo` | `SLAImportOut` | `requirement-sla.service.ts`; `import-result.ts` |
| `GET /requirement-sla/filters` | — | `RequirementSLAFiltersOut` | `requirement-sla.service.ts`; `requirement-sla.ts` |
| `GET /requirement-sla/kpis` | filtros SLA | `RequirementSLAKPIOut` | Ídem |
| `GET /requirement-sla/sla-solucion-tendencia` | filtros SLA | `list[RequirementSLASolucionTendenciaItem]` | Ídem |
| `GET /requirement-sla/volumen-requerimientos` | filtros SLA | `list[RequirementSLAVolumenItem]` | Ídem |
| `GET /requirement-sla/proyectos` | filtros SLA | `list[RequirementSLAProyectoItem]` | Ídem |
| `GET /requirement-sla/pareto-requerimientos` | filtros SLA | `list[RequirementSLAParetoItem]` | Ídem |
| `GET /requirement-sla/tendencia-requerimientos` | filtros SLA; `ranking_desde` (default 1), `ranking_hasta` (default 5) | `list[RequirementSLATendenciaItem]` | Ídem |
| `GET /requirement-sla/resolutores` | filtros SLA | `list[RequirementSLAResolutorItem]` | Ídem |
| `GET /requirement-sla/participacion-proyectos` | filtros SLA | `list[RequirementSLAParticipacionProyectoItem]` | Ídem |
| `GET /requirement-sla/explorador-tipos` | filtros SLA | `RequirementSLAExploradorTiposOut` | Ídem |
| `GET /requirement-sla/distribucion-condicion-dia` | filtros SLA | `RequirementSLACondicionDiaOut` | Ídem |
| `GET /requirement-sla/porcentaje-cumplimiento-sla` | filtros SLA | `RequirementSLACumplimientoOut` | Ídem |
| `GET /requirement-sla/cumplimiento-sla-horario` | filtros SLA | `RequirementSLACumplimientoHorarioOut` | Ídem |
| `GET /requirement-sla/cumplimiento-sla-prioridad` | filtros SLA | `RequirementSLACumplimientoPrioridadOut` | Ídem |
| `GET /requirement-sla/top10-cumplimiento-sla-categoria` | filtros SLA | `RequirementSLATop10CategoriaOut` | Ídem |
| `GET /requirement-sla/cumplimiento-sla-tipo` | filtros SLA; `limite` opcional 1–100 | `RequirementSLACumplimientoTipoOut` | Ídem |
| `GET /requirement-sla/pareto-sla-categorias` | filtros SLA | `RequirementSLAParetoCategoriaOut` | Ídem |
| `GET /requirement-sla/pareto-sla-categorias-grafico` | filtros SLA | `RequirementSLAParetoGraficoOut` | Ídem |
| `GET /requirement-sla/tickets` | filtros SLA; `pagina` ≥ 1 (default 1), `tamano` 1–100 (default 10) | `RequirementSLATicketsOut` | Ídem |

### Incidentes consolidados

Las consultas reciben los query parameters de `IncidentConsolidatedDashboardFilters`, además de los específicos indicados.

| Método y ruta | Parámetros adicionales | Respuesta declarada | Consumidor Angular |
|---|---|---|---|
| `POST /incident-consolidated/import` | multipart `archivo` | `ConsolidatedImportOut` | `incident-consolidated.service.ts`; `import-result.ts` |
| `GET /incident-consolidated/filters` | — | `IncidentConsolidatedFiltersOut` | `incident-consolidated.service.ts`; `incident-consolidated.ts` |
| `GET /incident-consolidated/kpis` | filtros consolidados | `IncidentConsolidatedKPIOut` | Ídem |
| `GET /incident-consolidated/volumen-mensual` | filtros consolidados | `list[IncidentConsolidatedVolumenItem]` | Ídem |
| `GET /incident-consolidated/tipos` | filtros; `limite` 1–100 (default 10) | `list[IncidentConsolidatedTipoItem]` | Ídem |
| `GET /incident-consolidated/rendimiento-resolutores` | filtros; `pagina` ≥ 1 (default 1), `tamano` 1–100 (default 20) | `IncidentConsolidatedRendimientoOut` | Ídem |
| `GET /incident-consolidated/tickets-por-resolutor` | filtros; `tamano` 1–20 (default 5) | `IncidentConsolidatedTicketsPorResolutorOut` | Ídem |
| `GET /incident-consolidated/proyectos` | filtros consolidados | `list[IncidentConsolidatedProyectoItem]` | Ídem |
| `GET /incident-consolidated/top-proyectos` | filtros consolidados | `IncidentConsolidatedTopProyectosOut` | Ídem |
| `GET /incident-consolidated/prioridad-mensual` | filtros consolidados | `list[IncidentConsolidatedPrioridadMensualItem]` | Ídem |
| `GET /incident-consolidated/explorador-descripciones` | filtros; `buscar` opcional; `pagina` ≥ 1 (default 1); `tamano` 1–100 (default 10) | `IncidentConsolidatedExploradorDescripcionesOut` | Ídem |
| `GET /incident-consolidated/detalle-eventos-tecnicos` | mismos parámetros de explorador | `IncidentConsolidatedDetalleEventosOut` | Ídem |
| `GET /incident-consolidated/incidentes-porcentajes` | filtros; `limite` 1–100 (default 20) | `IncidentConsolidatedIncidentesPorcentajesOut` | Ídem |
| `GET /incident-consolidated/prioridades` | filtros consolidados | `list[IncidentConsolidatedPrioridadItem]` | Ídem |
| `GET /incident-consolidated/top-descripciones-proyectos` | filtros consolidados | `IncidentConsolidatedTopDescripcionProyectoOut` | Ídem |
| `GET /incident-consolidated/top-detalles` | filtros consolidados | `IncidentConsolidatedTopDetallesOut` | Ídem |
| `GET /incident-consolidated/tickets` | filtros; `pagina` ≥ 1 (default 1); `tamano` 1–100 (default 10) | `IncidentConsolidatedTicketsOut` | Ídem |
| `GET /incident-consolidated/atribucion-incidentes` | filtros consolidados | `IncidentConsolidatedAtribucionOut` | Ídem |
| `GET /incident-consolidated/top-servidores` | filtros; `limite` 1–50 (default 10) | `IncidentConsolidatedTopServidoresOut` | Ídem |
| `GET /incident-consolidated/analisis-causas` | filtros consolidados | `IncidentConsolidatedAnalisisCausasOut` | Ídem |
| `GET /incident-consolidated/distribucion-ajustada-causas` | filtros consolidados | `IncidentConsolidatedDistribucionAjustadaOut` | Ídem |
| `GET /incident-consolidated/principales-hallazgos` | filtros; `incluir_servidores` (default `false`) | `IncidentConsolidatedPrincipalesHallazgosOut` | Ídem |
| `GET /incident-consolidated/conclusiones` | filtros; `incluir_servidores` (default `false`) | `IncidentConsolidatedConclusionesOut` | Ídem |
| `POST /incident-consolidated/analisis-ejecutivo-ia` | JSON `IncidentConsolidatedDashboardFilters`; query `incluir_servidores` (default `false`) | `IncidentConsolidatedAnalisisEjecutivoIAOut` | `incident-consolidated.service.ts`; `incident-consolidated.ts` |

`incidentes-porcentajes` devuelve `{ total_general, limite, descripciones: [{ descripcion, cantidad, porcentaje }] }`. La revisión estática del 24/11/2026 confirma que `total_general` cuenta todas las filas filtradas y que el ranking agrupa exactamente ese universo por descripción antes de `LIMIT`, sin mínimo de recurrencia ni descarte de categorías; NULL/vacíos se agrupan como «Sin especificar». Ordena por cantidad descendente y descripción ascendente; cada porcentaje usa el total general y dos decimales. Por ello, menos filas que el límite solicitado deben sumar el total bajo este contrato, aunque las dos consultas internas independientes no garantizan una instantánea transaccional. R04 usa `limite=5` y valida esas invariantes sin cambiar la API; filtros y consumidores en la [arquitectura R04](ARCHITECTURE.md#reporte-png-r04-de-incidentes-consolidados).

### Requerimientos consolidados

Las consultas reciben `RequirementConsolidatedDashboardFilters`, salvo cuando se indica otra cosa.

| Método y ruta | Parámetros adicionales | Respuesta declarada | Consumidor Angular |
|---|---|---|---|
| `POST /requirement-consolidated/import` | multipart `archivo` | `ConsolidatedImportOut` | `requirement-consolidated.service.ts`; `import-result.ts` |
| `GET /requirement-consolidated/filters` | — | `RequirementConsolidatedFiltersOut` | `requirement-consolidated.service.ts`; `requirement-consolidated.ts` |
| `GET /requirement-consolidated/kpis` | filtros consolidados | `RequirementConsolidatedKPIOut` | Ídem |
| `GET /requirement-consolidated/volumen-mensual` | filtros consolidados | `list[RequirementConsolidatedVolumenItem]` | Ídem |
| `GET /requirement-consolidated/proyectos` | filtros consolidados | `list[RequirementConsolidatedProyectoItem]` | Ídem |
| `GET /requirement-consolidated/tipos` | filtros; `limite` 1–100 (default 10) | `list[RequirementConsolidatedTipoItem]` | Ídem |
| `GET /requirement-consolidated/prioridades` | filtros consolidados | `list[RequirementConsolidatedPrioridadItem]` | Ídem |
| `GET /requirement-consolidated/top-proyectos` | filtros consolidados | `RequirementConsolidatedTopProyectosOut` | Ídem |
| `GET /requirement-consolidated/prioridad-mensual` | filtros consolidados | `list[RequirementConsolidatedPrioridadMensualItem]` | Ídem |
| `GET /requirement-consolidated/tickets` | filtros; `pagina` ≥ 1 (default 1); `tamano` 1–100 (default 10) | `RequirementConsolidatedTicketsOut` | Ídem |
| `GET /requirement-consolidated/productividad-proyectos` | filtros; `granularidad` ∈ `dia\|semana\|mes` (default `mes`); `limite_grafico` 1–20 (default 10); `pagina` ≥ 1; `tamano` 1–100 (default 25) | `RequirementProductividadOut` | Ídem |
| `GET /requirement-consolidated/dotacion-resolutores` | filtros; `pagina` ≥ 1; `tamano` 1–100 (default 25); `limite_grafico` 1–20 (default 10) | `RequirementDotacionOut` | Ídem |
| `GET /requirement-consolidated/atencion-paralela` | filtros; `pagina`, `tamano` 1–100 (default 25), `limite_grafico` 1–30 (default 10), `resolutor` opcional (máx. 150) | `RequirementAtencionParalelaOut` | Ídem |
| `GET /requirement-consolidated/actualizaciones-manuales` | filtros; paginación como atención paralela; `resolutor` opcional (máx. 150) | `RequirementActualizacionesManualesOut` | Ídem |

### Tareas consolidadas

Las consultas reciben `TaskConsolidatedDashboardFilters`, salvo cuando se indica otra cosa.

| Método y ruta | Parámetros adicionales | Respuesta declarada | Consumidor Angular |
|---|---|---|---|
| `POST /task-consolidated/import` | multipart `archivo` | `ConsolidatedImportOut` | `task-consolidated.service.ts`; `import-result.ts` |
| `GET /task-consolidated/filters` | — | `TaskConsolidatedFiltersOut` | `task-consolidated.service.ts`; `task-consolidated.ts` |
| `GET /task-consolidated/kpis` | filtros consolidados | `TaskConsolidatedKPIOut` | Ídem |
| `GET /task-consolidated/volumen-mensual` | filtros consolidados | `list[TaskConsolidatedVolumenItem]` | Ídem |
| `GET /task-consolidated/proyectos` | filtros consolidados | `list[TaskConsolidatedProyectoItem]` | Ídem |
| `GET /task-consolidated/tipos` | filtros; `limite` 1–100 (default 10) | `list[TaskConsolidatedTipoItem]` | Ídem |
| `GET /task-consolidated/prioridades` | filtros consolidados | `list[TaskConsolidatedPrioridadItem]` | Ídem |
| `GET /task-consolidated/top-proyectos` | filtros consolidados | `TaskConsolidatedTopProyectosOut` | Ídem |
| `GET /task-consolidated/prioridad-mensual` | filtros consolidados | `list[TaskConsolidatedPrioridadMensualItem]` | Ídem |
| `GET /task-consolidated/tickets` | filtros; `pagina` ≥ 1 (default 1); `tamano` 1–100 (default 10) | `TaskConsolidatedTicketsOut` | Ídem |

### Auditoría de categorización de requerimientos

| Método y ruta | Parámetros (query/path/body) | Respuesta declarada | Consumidor Angular |
|---|---|---|---|
| `POST /requirement-categorization-audit/runs` | JSON `AuditRunCreate`; ejecución en background | `AuditRunOut`, HTTP 202 | `requirement-categorization-audit.service.ts`; `requirement-categorization-audit.ts` |
| `GET /requirement-categorization-audit/runs` | `grupo_resolutor` opcional, `limite` 1–200 (default 50), `offset` ≥ 0 | `list[AuditRunOut]` | Ídem |
| `GET /requirement-categorization-audit/runs/{run_id}` | path `run_id` ≥ 1; `grupo_resolutor` opcional | `AuditRunOut` | Ídem |
| `GET /requirement-categorization-audit/summary` | `run_id` opcional > 0; `grupo_resolutor` opcional | `AuditSummaryOut` | Ídem |
| `GET /requirement-categorization-audit/tickets` | filtros de ticket detallados abajo; `page` 1+ (default 1), `page_size` 1–200 (default 25) | `AuditTicketListOut` | Ídem |
| `GET /requirement-categorization-audit/resolvers` | `run_id` opcional > 0; `grupo_resolutor` opcional | `AuditResolverListOut` | Ídem |
| `GET /requirement-categorization-audit/categories` | `grupo_resolutor` opcional; `limite` 1–1000 (default 200); `offset` ≥ 0 | `AuditCategoryListOut` | Ídem |
| `POST /requirement-categorization-audit/groups` | JSON `AuditGroupCreate` | `AuditGroupOut` | Ídem |
| `GET /requirement-categorization-audit/groups` | `grupo_resolutor` opcional; `limite` 1–200 (default 50); `offset` ≥ 0 | `list[AuditGroupOut]` | Ídem |
| `GET /requirement-categorization-audit/groups/{group_id}` | path `group_id` ≥ 1; `grupo_resolutor` opcional | `AuditGroupOut` | Ídem |
| `GET /requirement-categorization-audit/groups/{group_id}/runs` | path `group_id` ≥ 1; `grupo_resolutor` opcional | `list[AuditRunOut]` | Ídem |
| `GET /requirement-categorization-audit/groups/{group_id}/summary` | path `group_id`; `AuditDashboardFilters` | `AuditGroupSummaryOut` | Ídem |
| `GET /requirement-categorization-audit/groups/{group_id}/tickets` | path `group_id`; filtros; `page` 1+ (default 1), `page_size` 1–200 (default 25) | `AuditGroupTicketListOut` | Ídem |
| `GET /requirement-categorization-audit/groups/{group_id}/resolvers` | path `group_id`; `AuditDashboardFilters` | `AuditGroupResolverListOut` | Ídem |
| `GET /requirement-categorization-audit/groups/{group_id}/monthly-stats` | path `group_id`; `AuditDashboardFilters` | `AuditGroupMonthlyStatsOut` | Ídem |
| `GET /requirement-categorization-audit/groups/{group_id}/resolution-reasons` | path `group_id`; `AuditDashboardFilters` | `AuditGroupResolutionReasonListOut` | Ídem |
| `GET /requirement-categorization-audit/groups/{group_id}/filter-options` | path `group_id` | `AuditGroupFilterOptionsOut` | Ídem |

Los filtros comunes de auditoría son `desde`, `hasta`, `grupo_resolutor`, `proyecto`, `resultado`, `motivo_resolucion`, `mes`, `nombre_resolutor` y `ticket_id`. `mes` usa `YYYY-MM`. La lista de tickets añade `run_id` opcional, `resultado`, `nombre_resolutor`, `ticket_id`, `proyecto`, `desde` y `hasta`.

### Reporte diario

`DailyReportDashboardFilters` aporta los query parameters opcionales `desde`, `hasta`, `grupo_resolutor` y `proyecto`.

| Método y ruta | Parámetros | Respuesta declarada | Consumidor Angular |
|---|---|---|---|
| `GET /daily-report/filters` | — | `DailyReportFiltersOut` | `daily-report.service.ts`; `daily-report.ts` |
| `GET /daily-report/resumen` | filtros diarios | `DailyReportSummaryOut` | Ídem |
| `GET /daily-report/kpis` | filtros diarios | `DailyReportKPIOut` | Ídem |
| `GET /daily-report/diario` | filtros diarios | `list[DailyReportDayOut]` | Ídem |
| `GET /daily-report/proyectos` | filtros diarios | `list[DailyReportProyectoItem]` | Ídem |
| `GET /daily-report/top-proyectos` | filtros diarios | `DailyReportTopProyectosOut` | Ídem |

### Chat analítico IA

| Método y ruta | Parámetros | Respuesta declarada | Consumidor Angular |
|---|---|---|---|
| `POST /ai-chat/messages` | JSON `ChatMessageRequest`: `pregunta` (1–2000 caracteres), `conversation_id` opcional > 0. Responde HTTP 201 al crear conversación y 200 al continuar. | `ChatMessageResponse` | `ai-chat.service.ts`; `ai-chat.ts` |
| `GET /ai-chat/conversations` | `limit` 1–100 (default 30), `offset` ≥ 0 (default 0) | `ChatConversationListOut` | Ídem |
| `GET /ai-chat/conversations/{conversation_id}` | path `conversation_id` > 0 | `ChatConversationOut` | Ídem |
| `GET /ai-chat/conversations/{conversation_id}/messages` | path `conversation_id` > 0; `limit` 1–100 (default 50); `offset` ≥ 0 | `ChatHistoryOut` | Ídem |

El envío de mensaje se procesa en `app/services/ai/chat_service.py`. Ese flujo integra interpretación, planificación/consulta analítica, redacción y persistencia; los tests usan clientes simulados en los escenarios unitarios identificados. El acceso efectivo a OpenAI depende de configuración y del modo de generación.

### ETL de prueba y actualizaciones manuales

| Método y ruta | Parámetros | Respuesta declarada | Consumidor Angular |
|---|---|---|---|
| `POST /etl-test/upload/{tipo}` | path `tipo`; multipart `archivo` | `ETLImportOut` | Sin servicio Angular identificado |
| `GET /etl-test/data/{tipo}` | path `tipo`; `limit` 1–1000 (default 100) | `ETLDataOut` | Sin servicio Angular identificado |
| `POST /tickets-manual-updates/import` | multipart `archivo` | `TicketsManualUpdatesImportOut` | `tickets-manual-updates.service.ts`; `tickets-manual-updates.ts` |

El ETL de prueba acepta los tipos `incident_sla`, `requirement_sla`, `incident_consolidated` y `requirement_consolidated`. No es el endpoint de importación productiva de SQL Server.

## Operaciones incorporadas al inventario

Las siguientes tablas completan las 52 operaciones ausentes de la edición anterior. Las expresiones de parámetros conservan tipos, defaults y límites declarados; `query filtros: Modelo` remite al constructor de filtros del mismo controlador. Los objetos de sesión quedan excluidos.

### Cambios Consolidados

Fuente: [controlador](../Gestión_tickets/app/controllers/change_consolidated_controller.py).

| Método y ruta | Parámetros HTTP | Respuesta declarada |
| --- | --- | --- |
| `POST /change-consolidated/import` | `multipart archivo: UploadFile requerido` | `ConsolidatedImportOut` |
| `GET /change-consolidated/filters` | — | `ChangeConsolidatedFiltersOut` |
| `GET /change-consolidated/kpis` | `query filtros: ChangeConsolidatedDashboardFilters` | `ChangeConsolidatedKPIOut` |
| `GET /change-consolidated/volumen-mensual` | `query filtros: ChangeConsolidatedDashboardFilters` | `list[ChangeConsolidatedVolumenItem]` |
| `GET /change-consolidated/proyectos` | `query filtros: ChangeConsolidatedDashboardFilters` | `list[ChangeConsolidatedProyectoItem]` |
| `GET /change-consolidated/tipos` | `limite: int = Query(10, ge=1, le=100)`; `query filtros: ChangeConsolidatedDashboardFilters` | `list[ChangeConsolidatedTipoItem]` |
| `GET /change-consolidated/categorias` | `limite: int = Query(10, ge=1, le=100)`; `query filtros: ChangeConsolidatedDashboardFilters` | `list[ChangeConsolidatedCategoriaItem]` |
| `GET /change-consolidated/prioridades` | `query filtros: ChangeConsolidatedDashboardFilters` | `list[ChangeConsolidatedPrioridadItem]` |
| `GET /change-consolidated/top-proyectos` | `query filtros: ChangeConsolidatedDashboardFilters` | `ChangeConsolidatedTopProyectosOut` |
| `GET /change-consolidated/prioridad-mensual` | `query filtros: ChangeConsolidatedDashboardFilters` | `list[ChangeConsolidatedPrioridadMensualItem]` |
| `GET /change-consolidated/tickets` | `pagina: int = Query(1, ge=1)`; `tamano: int = Query(10, ge=1, le=100)`; `query filtros: ChangeConsolidatedDashboardFilters` | `ChangeConsolidatedTicketsOut` |
| `GET /change-consolidated/actividades-bd` | `pagina: int = Query(1, ge=1)`; `tamano: int = Query(10, ge=1, le=100)`; `incluir_solo_validacion: bool = Query(True)`; `query filtros: ChangeConsolidatedDashboardFilters` | `ChangeConsolidatedActividadesBDOut` |
| `GET /change-consolidated/horas-por-cambio` | `pagina: int = Query(1, ge=1)`; `tamano: int = Query(10, ge=1, le=100)`; `incluir_solo_validacion: bool = Query(True)`; `query filtros: ChangeConsolidatedDashboardFilters` | `ChangeConsolidatedHorasCambioOut` |
| `GET /change-consolidated/horas-por-resolutor` | `incluir_solo_validacion: bool = Query(True)`; `query filtros: ChangeConsolidatedDashboardFilters` | `list[ChangeConsolidatedHorasResolutorItem]` |
| `GET /change-consolidated/horas-mensuales` | `incluir_solo_validacion: bool = Query(True)`; `query filtros: ChangeConsolidatedDashboardFilters` | `list[ChangeConsolidatedHorasMensualesItem]` |
| `GET /change-consolidated/rendimiento-resolutores` | `pagina: int = Query(1, ge=1)`; `tamano: int = Query(20, ge=1, le=100)`; `query filtros: ChangeConsolidatedDashboardFilters` | `ResolverRendimientoOut` |
| `GET /change-consolidated/tickets-por-resolutor` | `tamano: int = Query(5, ge=1, le=20)`; `query filtros: ChangeConsolidatedDashboardFilters` | `ResolverTicketsPorResolutorOut` |

### IA contextual de Incidentes Consolidados

Fuente: [controlador](../Gestión_tickets/app/controllers/incident_consolidated_controller.py).

| Método y ruta | Parámetros HTTP | Respuesta declarada |
| --- | --- | --- |
| `POST /incident-consolidated/ia/diagnostico-tendencias` | `body JSON DiagnosticoTendenciasIAIn` | `DiagnosticoTendenciasIAOut` |
| `POST /incident-consolidated/ia/mitigacion-alertas` | `body JSON MitigacionAlertasIAIn` | `MitigacionAlertasIAOut` |

### Resolutores de Incidentes SLA

Fuente: [controlador](../Gestión_tickets/app/controllers/incident_sla_controller.py).

| Método y ruta | Parámetros HTTP | Respuesta declarada |
| --- | --- | --- |
| `GET /incident-sla/rendimiento-resolutores` | `pagina: int = Query(1, ge=1)`; `tamano: int = Query(20, ge=1, le=100)`; `query filtros: IncidentSLADashboardFilters` | `ResolverRendimientoOut` |
| `GET /incident-sla/tickets-por-resolutor` | `tamano: int = Query(5, ge=1, le=20)`; `query filtros: IncidentSLADashboardFilters` | `ResolverTicketsPorResolutorOut` |

### Resolutores y Ocupabilidad DBA de Requerimientos

Fuente: [controlador](../Gestión_tickets/app/controllers/requirement_consolidated_controller.py).

| Método y ruta | Parámetros HTTP | Respuesta declarada |
| --- | --- | --- |
| `GET /requirement-consolidated/rendimiento-resolutores` | `pagina: int = Query(1, ge=1)`; `tamano: int = Query(20, ge=1, le=100)`; `query filtros: RequirementConsolidatedDashboardFilters` | `ResolverRendimientoOut` |
| `GET /requirement-consolidated/tickets-por-resolutor` | `tamano: int = Query(5, ge=1, le=20)`; `query filtros: RequirementConsolidatedDashboardFilters` | `ResolverTicketsPorResolutorOut` |
| `GET /requirement-consolidated/volumen-mensual-tipos` | `filtro_pam: Literal["todos", "con_pam", "sin_pam"] = Query("todos")`; `query filtros: RequirementConsolidatedDashboardFilters` | `RequirementOcupabilidadMensualOut` |
| `GET /requirement-consolidated/horas-por-tipo` | `filtro_pam: Literal["todos", "con_pam", "sin_pam"] = Query("todos")`; `query filtros: RequirementConsolidatedDashboardFilters` | `RequirementOcupabilidadHorasTipoOut` |
| `GET /requirement-consolidated/horas-clientes-tipos` | `filtro_pam: Literal["todos", "con_pam", "sin_pam"] = Query("todos")`; `limite: int = Query(5, ge=1, le=100)`; `query filtros: RequirementConsolidatedDashboardFilters` | `RequirementOcupabilidadClientesOut` |

### Resolutores de Requerimientos SLA

Fuente: [controlador](../Gestión_tickets/app/controllers/requirement_sla_controller.py).

| Método y ruta | Parámetros HTTP | Respuesta declarada |
| --- | --- | --- |
| `GET /requirement-sla/rendimiento-resolutores` | `pagina: int = Query(1, ge=1)`; `tamano: int = Query(20, ge=1, le=100)`; `query filtros: RequirementSLADashboardFilters` | `ResolverRendimientoOut` |
| `GET /requirement-sla/tickets-por-resolutor` | `tamano: int = Query(5, ge=1, le=20)`; `query filtros: RequirementSLADashboardFilters` | `ResolverTicketsPorResolutorOut` |

### Resolutores de Tareas Consolidadas

Fuente: [controlador](../Gestión_tickets/app/controllers/task_consolidated_controller.py).

| Método y ruta | Parámetros HTTP | Respuesta declarada |
| --- | --- | --- |
| `GET /task-consolidated/rendimiento-resolutores` | `pagina: int = Query(1, ge=1)`; `tamano: int = Query(20, ge=1, le=100)`; `query filtros: TaskConsolidatedDashboardFilters` | `ResolverRendimientoOut` |
| `GET /task-consolidated/tickets-por-resolutor` | `tamano: int = Query(5, ge=1, le=20)`; `query filtros: TaskConsolidatedDashboardFilters` | `ResolverTicketsPorResolutorOut` |

### Atención Paralela

Fuente: [controlador](../Gestión_tickets/app/controllers/tickets_manual_updates_controller.py).

| Método y ruta | Parámetros HTTP | Respuesta declarada |
| --- | --- | --- |
| `GET /tickets-manual-updates/filters` | `query filtros: TicketsParallelFilters` | `TicketsParallelFiltersOut` |
| `GET /tickets-manual-updates/kpis` | `query filtros: TicketsParallelFilters` | `TicketsParallelKPIOut` |
| `GET /tickets-manual-updates/resumen-ejecutivo-mensual` | `query filtros: TicketsParallelFilters` | `list[TicketsParallelMonthlyItem]` |
| `GET /tickets-manual-updates/paralelos-resolutores` | `pagina: int \| None = Query(default=None, ge=1, description="Página de entidades; si se omite con tamano, usa 1.")`; `tamano: int \| None = Query(default=None, ge=1, le=100, description="Entidades por página; si se omite con pagina, usa 10.")`; `query filtros: TicketsParallelFilters` | `list[TicketsParallelResolverItem] \| TicketsParallelResolverPage` |
| `GET /tickets-manual-updates/paralelos-tickets` | `pagina: int = Query(default=1, ge=1)`; `tamano: int = Query(default=25, ge=1, le=100)`; `tipo_ticket_local: TipoTicketParalelo \| None = None`; `resolutor_busqueda: str \| None = Query( default=None, max_length=300 )`; `query filtros: TicketsParallelFilters` | `TicketsParallelTicketsOut` |
| `GET /tickets-manual-updates/paralelos-tickets/{ticket_id}/detalle` | `ticket_id: str`; `resolutor: str = Query(..., min_length=1, max_length=300)`; `tipo_ticket: TipoTicketParalelo = Query(...)`; `query filtros: TicketsParallelFilters` | `TicketsParallelDetailOut` |
| `GET /tickets-manual-updates/paralelos-proyectos` | `pagina: int \| None = Query(default=None, ge=1, description="Página de entidades; si se omite con tamano, usa 1.")`; `tamano: int \| None = Query(default=None, ge=1, le=100, description="Entidades por página; si se omite con pagina, usa 10.")`; `query filtros: TicketsParallelFilters` | `list[TicketsParallelProjectItem] \| TicketsParallelProjectPage` |

### Report Times y Ocupabilidad general

Fuente: [controlador](../Gestión_tickets/app/controllers/tickets_report_times_controller.py).

| Método y ruta | Parámetros HTTP | Respuesta declarada |
| --- | --- | --- |
| `POST /tickets-report-times/import` | `multipart archivo: UploadFile requerido` | `TicketsReportTimesImportOut` |
| `GET /tickets-report-times/filters` | `grupo_resolutor: str \| None = Query(default="BASE DE DATOS Y EBS", max_length=150)` | `TicketsReportTimesFiltersOut` |
| `GET /tickets-report-times/kpis` | `query filtros: TicketsReportTimesDashboardFilters` | `TicketsReportTimesKPIOut` |
| `GET /tickets-report-times/volumen-mensual` | `query filtros: TicketsReportTimesDashboardFilters` | `list[TicketsReportTimesVolumenItem]` |
| `GET /tickets-report-times/tiempos-resolutores` | `pagina: int = Query(default=1, ge=1)`; `tamano: int = Query(default=25, ge=1, le=100)`; `query filtros: TicketsReportTimesDashboardFilters` | `TicketsReportTimesResolverTablaOut` |
| `GET /tickets-report-times/tiempos-resolutores-grafico` | `limite: int = Query(default=10, ge=1, le=30)`; `query filtros: TicketsReportTimesDashboardFilters` | `TicketsReportTimesGraficoOut` |
| `GET /tickets-report-times/tiempos-proyectos` | `pagina: int = Query(default=1, ge=1)`; `tamano: int = Query(default=25, ge=1, le=100)`; `query filtros: TicketsReportTimesDashboardFilters` | `TicketsReportTimesProjectTablaOut` |
| `GET /tickets-report-times/tiempos-proyectos-grafico` | `limite: int = Query(default=10, ge=1, le=30)`; `query filtros: TicketsReportTimesDashboardFilters` | `TicketsReportTimesGraficoOut` |
| `GET /tickets-report-times/ocupabilidad/filters-ocupabilidad` | `grupo_resolutor: Literal["BASE DE DATOS Y EBS"] = "BASE DE DATOS Y EBS"` | `TicketsOcupabilidadFiltrosOut` |
| `GET /tickets-report-times/ocupabilidad/kpis-ocupabilidad` | `query filtros: TicketsOcupabilidadFiltros` | `TicketsOcupabilidadKPIOut` |
| `GET /tickets-report-times/ocupabilidad/volumen-mensual` | `query filtros: TicketsOcupabilidadFiltros` | `list[TicketsReportTimesVolumenItem]` |
| `GET /tickets-report-times/ocupabilidad/ocupabilidad-resolutores` | `granularidad: Literal["semanal", "mensual"] = "mensual"`; `semana_desde: date \| None = None`; `pagina: int = Query(default=1, ge=1)`; `tamano: int = Query(default=25, ge=1, le=100)`; `buscar: str = Query(default="", max_length=300)`; `query filtros: TicketsOcupabilidadFiltros` | `TicketsOcupabilidadTablaOut` |
| `GET /tickets-report-times/ocupabilidad/ocupabilidad-proyectos` | `granularidad: Literal["semanal", "mensual"] = "mensual"`; `semana_desde: date \| None = None`; `pagina: int = Query(default=1, ge=1)`; `tamano: int = Query(default=25, ge=1, le=100)`; `buscar: str = Query(default="", max_length=300)`; `query filtros: TicketsOcupabilidadFiltros` | `TicketsOcupabilidadTablaOut` |
| `GET /tickets-report-times/ocupabilidad/ocupabilidad-resolutores-grafico` | `limite: int \| None = Query(default=None, ge=1, le=1000)`; `query filtros: TicketsOcupabilidadFiltros` | `TicketsOcupabilidadGraficoOut` |
| `GET /tickets-report-times/ocupabilidad/ocupabilidad-proyectos-grafico` | `limite: int \| None = Query(default=None, ge=1, le=1000)`; `query filtros: TicketsOcupabilidadFiltros` | `TicketsOcupabilidadGraficoOut` |

## Filtros de consulta compartidos

Todos los filtros enumerados abajo son opcionales salvo que un tipo o validación lo restrinja. En endpoints que los reciben mediante `Depends`, los campos se exponen como query parameters, no como JSON body.

| Modelo Pydantic | Query fields |
|---|---|
| `IncidentSLADashboardFilters` | `nombre_resolutor` (máx. 150), `desde`, `hasta`, `grupo_resolutor`, `prioridad`, `proyecto`, `tipo_incidente` (lista), `periodo` (`YYYY-MM`), `proyectos_excluidos` (lista), `ticket_id` (máx. 20) |
| `RequirementSLADashboardFilters` | `nombre_resolutor` (máx. 150), `desde`, `hasta`, `grupo_resolutor`, `prioridad`, `categoria`, `proyecto`, `tipo_requerimiento` (lista), `condicion_dia`, `sla_solucion_condicion`, `periodo` (`YYYY-MM`), `proyectos_excluidos` (lista), `ticket_id` (máx. 20) |
| `IncidentConsolidatedDashboardFilters` | `desde`, `hasta`, `prioridad`, `motivo_estado`, `motivo_resolucion`, `grupo_resolutor`, `proyecto`, `proyectos_excluidos` (lista), `nombre_resolutor`, `descripcion`, `periodo` (`YYYY-MM`), `tipo_incidente` (lista), `detalle_id`, `ticket_id` |
| `RequirementConsolidatedDashboardFilters` | `nombre_resolutor` (máx. 150), `desde`, `hasta`, `prioridad`, `motivo_estado`, `motivo_resolucion`, `grupo_resolutor`, `proyecto`, `periodo` (`YYYY-MM`), `tipo_requerimiento` (lista), `proyectos_excluidos` (lista), `ticket_id` (máx. 20) |
| `TaskConsolidatedDashboardFilters` | `nombre_resolutor` (máx. 150), `desde`, `hasta`, `prioridad`, `motivo_estado`, `grupo_resolutor`, `proyecto`, `proyectos_excluidos` (lista), `periodo` (`YYYY-MM`), `tipo_tarea` (lista), `ticket_id` (máx. 20) |
| `DailyReportDashboardFilters` | `desde`, `hasta`, `grupo_resolutor`, `proyecto` |
| `AuditDashboardFilters` | `desde`, `hasta`, `grupo_resolutor`, `proyecto`, `resultado`, `motivo_resolucion`, `mes` (`YYYY-MM`), `nombre_resolutor`, `ticket_id` |


### Constructores vigentes de query parameters

La tabla siguiente precisa los tipos/defaults/restricciones de los filtros inyectados. `Query` y `Field` son declaraciones estáticas, no pruebas de validación ejecutadas. Las listas se envían con claves repetidas mediante `HttpParams.append` en los clientes nuevos. La serialización y compatibilidad completa en una instancia siguen [Por confirmar].

| Controlador / constructor | Declaración de parámetros HTTP |
| --- | --- |
| `change_consolidated_controller.py / _obtener_filtros_dashboard` | `desde: date \| None = None`; `hasta: date \| None = None`; `prioridad: str \| None = None`; `motivo: str \| None = None`; `grupo_resolutor: str \| None = None`; `estado: str \| None = None`; `proyecto: str \| None = None`; `periodo: str \| None = Query( default=None, pattern=r"^(19\|20)\d{2}-(0[1-9]\|1[0-2])$", )`; `tipo_cambio: list[str] \| None = Query(default=None)`; `proyectos_excluidos: list[str] \| None = Query(default=None)`; `nombre_resolutor: str \| None = Query(default=None, max_length=150)`; `ticket_id: str \| None = Query(default=None, max_length=20)` |
| `daily_report_controller.py / _obtener_filtros_dashboard` | `desde: date \| None = None`; `hasta: date \| None = None`; `grupo_resolutor: str \| None = Query(default=None, max_length=150)`; `proyecto: str \| None = Query(default=None, max_length=200)` |
| `incident_consolidated_controller.py / _obtener_filtros_dashboard` | `desde: date \| None = None`; `hasta: date \| None = None`; `prioridad: str \| None = None`; `motivo_estado: str \| None = None`; `motivo_resolucion: str \| None = None`; `grupo_resolutor: str \| None = None`; `proyecto: str \| None = None`; `nombre_resolutor: str \| None = None`; `descripcion: str \| None = None`; `periodo: str \| None = Query(default=None, pattern=r"^(19\|20)\d{2}-(0[1-9]\|1[0-2])$")`; `tipo_incidente: list[str] \| None = Query(default=None)`; `detalle_id: str \| None = Query(default=None, max_length=20)`; `proyectos_excluidos: list[str] \| None = Query(default=None)`; `ticket_id: str \| None = Query(default=None, max_length=20)` |
| `incident_sla_controller.py / _obtener_filtros_dashboard` | `desde: Optional[date] = None`; `hasta: Optional[date] = None`; `grupo_resolutor: Optional[str] = None`; `prioridad: Optional[str] = None`; `proyecto: Optional[str] = None`; `tipo_incidente: Optional[list[str]] = Query(default=None)`; `periodo: Optional[str] = Query( default=None, pattern=r"^(19\|20)\d{2}-(0[1-9]\|1[0-2])$" )`; `proyectos_excluidos: Optional[list[str]] = Query(default=None)`; `nombre_resolutor: str \| None = Query(default=None, max_length=150)`; `ticket_id: Optional[str] = Query(default=None, max_length=20)` |
| `requirement_categorization_audit_controller.py / _obtener_filtros_dashboard` | `desde: date \| None = None`; `hasta: date \| None = None`; `grupo_resolutor: str \| None = None`; `proyecto: str \| None = None`; `resultado: CategorizationStatus \| None = None`; `motivo_resolucion: str \| None = None`; `mes: str \| None = Query( default=None, pattern=r"^\d{4}-(0[1-9]\|1[0-2])$", )`; `nombre_resolutor: str \| None = None`; `ticket_id: str \| None = None` |
| `requirement_consolidated_controller.py / _obtener_filtros_dashboard` | `desde: date \| None = None`; `hasta: date \| None = None`; `prioridad: str \| None = None`; `motivo_estado: str \| None = None`; `motivo_resolucion: str \| None = None`; `grupo_resolutor: str \| None = None`; `proyecto: str \| None = None`; `periodo: str \| None = Query( default=None, pattern=r"^(19\|20)\d{2}-(0[1-9]\|1[0-2])$" )`; `tipo_requerimiento: list[str] \| None = Query(default=None)`; `proyectos_excluidos: list[str] \| None = Query(default=None)`; `nombre_resolutor: str \| None = Query(default=None, max_length=150)`; `ticket_id: str \| None = Query(default=None, max_length=20)` |
| `requirement_sla_controller.py / _obtener_filtros_dashboard` | `desde: date \| None = None`; `hasta: date \| None = None`; `grupo_resolutor: str \| None = None`; `prioridad: str \| None = None`; `categoria: str \| None = None`; `proyecto: str \| None = None`; `tipo_requerimiento: Optional[list[str]] = Query(default=None)`; `condicion_dia: Literal["Lun-Vie","Fuera Horario","Fin Sem."] \| None = None`; `sla_solucion_condicion: Literal["Cumplido","No cumplido"] \| None = None`; `periodo: str \| None = Query( default=None, pattern=r"^(19\|20)\d{2}-(0[1-9]\|1[0-2])$" )`; `proyectos_excluidos: Optional[list[str]] = Query(default=None)`; `nombre_resolutor: str \| None = Query(default=None, max_length=150)`; `ticket_id: str \| None = Query(default=None, max_length=20)` |
| `task_consolidated_controller.py / _obtener_filtros_dashboard` | `desde: date \| None = None`; `hasta: date \| None = None`; `prioridad: str \| None = None`; `motivo_estado: str \| None = None`; `grupo_resolutor: str \| None = None`; `proyecto: str \| None = None`; `periodo: str \| None = Query( default=None, pattern=r"^(19\|20)\d{2}-(0[1-9]\|1[0-2])$", )`; `tipo_tarea: list[str] \| None = Query(default=None)`; `proyectos_excluidos: list[str] \| None = Query(default=None)`; `nombre_resolutor: str \| None = Query(default=None, max_length=150)`; `ticket_id: str \| None = Query(default=None, max_length=20)` |
| `tickets_manual_updates_controller.py / _filtros_paralelos` | `desde: date \| None = None`; `hasta: date \| None = None`; `grupo_resolutor: str \| None = Query(default="BASE DE DATOS Y EBS", max_length=150)`; `prioridad: str \| None = Query(default=None, max_length=30)`; `motivo: str \| None = Query(default=None, max_length=250)`; `proyectos: list[str] \| None = Query(default=None)`; `todos_proyectos: bool = False`; `ticket_type: TipoTicketParalelo \| None = None` |
| `tickets_report_times_controller.py / _filtros_dashboard` | `desde: date \| None = None`; `hasta: date \| None = None`; `grupo_resolutor: str \| None = Query(default="BASE DE DATOS Y EBS", max_length=150)`; `periodo: str \| None = Query(default=None, pattern=r"^(19\|20)\d{2}-(0[1-9]\|1[0-2])$")`; `proyectos: list[str] \| None = Query(default=None)`; `todos_proyectos: bool = False` |
| `tickets_report_times_controller.py / _filtros_ocupabilidad` | `desde: date \| None = None`; `hasta: date \| None = None`; `grupo_resolutor: Literal["BASE DE DATOS Y EBS"] = "BASE DE DATOS Y EBS"`; `periodo: str \| None = Query(default=None, pattern=r"^(19\|20)\d{2}-(0[1-9]\|1[0-2])$")`; `proyectos: list[str] \| None = Query(default=None)`; `todos_proyectos: bool = False` |

## Schemas y modelos de datos del contrato

FastAPI define la forma de entrada/salida principalmente mediante Pydantic `response_model` y tipos de parámetros; Angular declara tipos TypeScript en `src/app/models/`. Los nombres y formas no son un contrato generado automáticamente y deben mantenerse sincronizados.

| Dominio | Schemas Pydantic principales | Modelos TypeScript |
|---|---|---|
| Login | `UserLogin`, `TokenLogin` (`schemas/auth_schema.py`) | `user.ts`, `token.ts` |
| Panel | `HomeResumenOut` y schemas anidados (`schemas/home_schema.py`) | `home.ts` |
| SLA | `SLAImportOut`, esquemas de KPI/filtros/series/tickets (`schemas/sla_import_schema.py`) | `incident-sla.ts`, `requirement-sla.ts`, `import-result.ts` |
| Consolidados | esquemas incidentes/requerimientos y respuesta de análisis IA (`schemas/consolidated_import_schema.py`) | `incident-consolidated.ts`, `requirement-consolidated.ts`, `import-result.ts` |
| Tareas | `TaskConsolidated*` (`schemas/task_consolidated_schema.py`) | `task-consolidated.ts`, `import-result.ts` |
| Auditoría | `AuditRunCreate`, `AuditGroupCreate`, `Audit*Out`, `CategorizationStatus` (`schemas/requirement_categorization_audit_schema.py`) | `requirement-categorization-audit.ts` |
| Reporte diario | `DailyReport*` (definidos en `controllers/daily_report_controller.py`) | `daily-report.ts` |
| Chat IA | `ChatMessageRequest`, `ChatMessageResponse`, `ChatConversation*`, `ChatHistoryOut` (`schemas/ai_chat_schema.py`) | `ai-chat.ts` |
| ETL de prueba | `ETLImportOut`, `ETLDataOut` (`schemas/etl_test_schema.py`) | No se encontró cliente/modelo específico Angular |
| Actualizaciones manuales | `TicketsManualUpdatesImportOut` (`schemas/tickets_manual_updates_schema.py`) | `tickets-manual-updates.ts` |

## Integración OpenAI

La API usa el SDK oficial Python `openai` desde servicios backend; Angular no llama directamente a OpenAI.

- `OPENAI_API_KEY`: credencial leída en servidor por los servicios de chat y análisis. Debe configurarse como variable de entorno protegida. Nunca debe incluirse en frontend, documentación con valor real, repositorio ni logs.
- `OPENAI_MODEL`: modelo leído por esos mismos flujos. En el chat se observan valores por defecto en algunos caminos de generación; los servicios de análisis ejecutivo exigen que la configuración exista. El nombre de modelo vigente debe definirse por entorno, no se fija aquí.
- **Chat:** `POST /ai-chat/messages` delega a `chat_service.py`, que usa llamadas `chat.completions` para interpretación/redacción según la ruta de generación. Puede reportar modo de generación y errores de proveedor en su respuesta/estado.
- **Análisis ejecutivo:** `POST /incident-consolidated/analisis-ejecutivo-ia` delega a `incident_analysis_ai_service.py` y `incident_analysis_ai_decision.py`; el servicio reúne datos analíticos, solicita una narrativa estructurada y tiene una ruta de respaldo basada en reglas/datos ante fallos. El contrato de salida es `IncidentConsolidatedAnalisisEjecutivoIAOut`.

La llamada externa requiere conectividad, SDK instalado y configuración válida; el contrato no garantiza que OpenAI responda ni que el modelo esté disponible. Las pruebas unitarias de análisis IA simulan la llamada para no usar credenciales ni consumir tokens.

## Errores y estados HTTP observados

- FastAPI/Pydantic valida tipos y restricciones; los errores de validación de parámetros/cuerpos producen normalmente HTTP 422.
- `POST /requirement-categorization-audit/runs` declara HTTP 202 porque la corrida se agenda como tarea de fondo.
- El chat devuelve 201 al crear una conversación y 200 al continuarla. El controlador convierte estados internos en HTTP 404, 409, 422, 502 o 503 según el caso, y usa 500 para fallos de persistencia/backend.
- Los controladores de importación de incidentes/requerimientos consolidados convierten `ValueError` en 400 y otros errores en 500; otros controladores tienen sus propios mapeos.
- No hay un catálogo global uniforme de errores ni una respuesta de error común para todos los routers.

## Pendientes de validación

1. Contrastar los filtros de lista con la serialización real de `HttpParams` (repetición de clave, formato de listas y codificación de fechas).
2. Comparar cada respuesta Pydantic con el modelo TypeScript correspondiente; los tipos de frontend son anotaciones estáticas y no validación runtime.
3. Confirmar autenticación/autorización efectiva por endpoint. El login emite JWT; la revisión de rutas no demuestra que todas las demás rutas lo exijan.
4. Confirmar el inventario contra OpenAPI de la instancia desplegada y verificar rutas que puedan añadirse fuera de los controladores inspeccionados.
5. Verificar semántica y errores HTTP de todos los endpoints con un entorno de prueba; esta documentación refleja código, no pruebas de contrato ejecutadas.
6. Confirmar configuración de OpenAI por entorno y manejo de datos enviados al proveedor. No se documentan valores efectivos del entorno; los defaults de código se distinguen en las políticas por motor.


## Contratos nuevos y consumidores

| Dominio | Schemas backend | Cliente y modelos TypeScript |
| --- | --- | --- |
| Cambios | [change_consolidated_schema.py](../Gestión_tickets/app/schemas/change_consolidated_schema.py), `ChangeConsolidated*` | `ChangeConsolidatedService`, `models/change-consolidated.ts`; página `ChangeConsolidated` |
| Report Times / Ocupabilidad | [tickets_report_times_schema.py](../Gestión_tickets/app/schemas/tickets_report_times_schema.py), `TicketsReportTimes*`, `TicketsOcupabilidad*` | `TicketsReportTimesService`, `models/tickets-report-times.ts`; páginas `TicketsReportTimes` y `Ocupability` |
| Atención Paralela | [tickets_manual_updates_schema.py](../Gestión_tickets/app/schemas/tickets_manual_updates_schema.py), `TicketsParallel*` | `TicketsManualUpdatesService`, `models/tickets-manual-updates.ts`; `TicketsParallelAnalysis` |
| Resolutores compartidos | [resolutor_dashboard_schema.py](../Gestión_tickets/app/schemas/resolutor_dashboard_schema.py), `ResolverRendimientoOut`, `ResolverTicketsPorResolutorOut` | Servicios de cada dashboard; `models/resolutor-dashboard.ts`; tabla/ranking reutilizados |
| DBA | [consolidated_import_schema.py](../Gestión_tickets/app/schemas/consolidated_import_schema.py), `RequirementOcupabilidad*` | `RequirementConsolidatedService`, `models/requirement-consolidated.ts` |
| IA contextual | [incident_consolidated_ai_schema.py](../Gestión_tickets/app/schemas/incident_consolidated_ai_schema.py) | `IncidentConsolidatedService`, `models/incident-consolidated.ts`; Incidentes Consolidados |

Recorrido: controlador → servicio de igual dominio → repositorio. Atención Paralela añade `tickets_parallel_sql` y `tickets_parallel_engine`; Ocupabilidad general añade `tickets_ocupabilidad_sql`; DBA añade `requirement_ocupabilidad_sql`. Estas dependencias se describen en [arquitectura](ARCHITECTURE.md#motores-y-reglas-vigentes).

`DiagnosticoTendenciasIAIn`: `filtros` requerido; `periodo_objetivo` opcional YYYY-MM; `alcance` global/proyecto (global); `limite_proyectos` 1–15 (4), con máximo efectivo de cuatro en servicio; `limite_descripciones` 1–15 (8). `MitigacionAlertasIAIn`: filtros requerido, descripción opcional 1–1000 caracteres, límite 1–10 (10), buscar opcional máximo 200. Las salidas incluyen origen, modelo y filtros efectivos; que el enum acepte reglas no acredita fallback operativo en estas dos rutas.

### Reglas de filtros, unidades y respuesta

- Report Times: fechas por creación del ticket, categoría mensual, proyectos también en KPI/volumen; seis KPI visibles (tickets, horas, proyectos, resolutores y dos promedios). Horas y segundos son campos separados. Promedios por meses con datos; tickets mensuales acumulados difieren de únicos del período.
- Ocupabilidad general: modelo de grupo fijo DBA, fechas entre 1900 y 2099, rango ordenado, máximo 200 proyectos de hasta 200 caracteres; selección vacía equivale a todos, sin lista de informes; semanas desde lunes entre 1900 y 2099. `semana_desde` solo con granularidad semanal. Las columnas diarias pertenecen a esa vista, sin endpoint diario adicional. Búsqueda/página de tabla no cambian el KPI global.
- Paralelos: rango ordenado, sin date.max; listas de hasta 200 proyectos no vacíos de máximo 200 caracteres. `TipoTicketParalelo` admite Incident/Service Request. El detalle usa ticket de máximo 20 caracteres, tipo y resolutor requerido; devuelve 404 sin coincidencias. Resolutores/proyectos devuelven lista si no se solicita paginación y objeto paginado si se solicita; defaults efectivos 1/10 al omitir uno de los dos parámetros.
- DBA: fechas ordenadas, hasta distinto de date.max y máximo 100 tipos. Tickets por apertura y horas por acción. PAM todos/con_pam/sin_pam; clientes límite predeterminado 5. Promedios por meses calendario y porcentajes del bloque sobre el ranking mostrado.
- SLA: cumplidos/medibles difiere de cumplidos/total. Alta criticidad conforme a prioridad 1-Critical. Resolutores mantiene totales del universo antes de paginar. Fórmulas y fuentes en [arquitectura](ARCHITECTURE.md#motores-y-reglas-vigentes).
- Cambios: filtros propios, tipos de cambio distintos de categorización nivel 3; horas sin solapamiento por actor y atribución por creación del cambio.

### Autenticación y errores por familia

`auth_service.login` compara directamente contra Usu_Clave, sin hashing observable, y emite JWT HS256 con expiración de 480 minutos. No se observa verificación JWT transversal en los routers ni middleware de autorización en main. `ai/chat_auth.get_current_chat_subject` existe pero no está conectado; su flag local no protege las rutas actuales. Las consultas de conversación no filtran propietario en el código inspeccionado. El frontend controla sesión local y expiración, sin verificación de firma ni interceptor Authorization identificado. Protección de gateway/producción: **[Por confirmar]**.

| Familia | Errores declarados/convertidos por el controlador |
| --- | --- |
| Cambios import | 400 formato/ValueError, 503 conexión, 500 fallo interno; HTTPException conserva estado |
| Report Times import | 400 extensión/vacío/validación, 413 más de 50 MB, 503 conexión y 500 interno; cierra archivo en finally |
| Manuales import | 400 validación/formato, 413 tamaño, 503 conexión y 500 interno; cierra archivo |
| Paralelos lectura | 422 parámetros, 503 BD, 500 interno; detalle 404 sin coincidencias |
| Ocupabilidad | 422 validación de filtros, granularidad y lunes; no asumir envoltura uniforme de errores SQL |
| IA contextual | 422 solicitud/ValueError; 503 con código IA_OBLIGATORIA_NO_DISPONIBLE y motivo seguro ante inferencia no válida |

La validación FastAPI puede producir 422 antes del servicio. Los fallos reales no se reprodujeron; existe deuda de manejo de excepciones en cuatro imports, registrada en [PROJECT_STATE](PROJECT_STATE.md#riesgos-vigentes-registrados-sin-corrección-funcional).

### Políticas IA independientes y antecedente R01–R04

Análisis ejecutivo delega a `incident_analysis_ai_decision`, con un reintento de validación y respaldo por reglas. Diagnóstico/mitigación usan `incident_consolidated_ai_provider.solicitar_json`: OPENAI_MODEL_INCIDENTES → OPENAI_MODEL → valor predeterminado gpt-4o-mini en fuente; timeout de 45 s y un retry SDK. Emplea Responses y recuperación específica hacia Chat Completions/reducción de contexto. Estos son defaults de código, no modelos acreditados en ejecución. El análisis ejecutivo exige su configuración OPENAI_MODEL y tiene timeout propio de 85 s.

No se identificaron cuatro endpoints específicos de generación IA para R01–R04 ni schemas/clientes correspondientes en esta rama. Sus textos se producen por reglas TypeScript; los GET de hallazgos/conclusiones y el POST ejecutivo son de Análisis de Incidentes. Antecedente pendiente de cotejo con otra versión: **[Por confirmar]**. No se añaden rutas inferidas al inventario.
