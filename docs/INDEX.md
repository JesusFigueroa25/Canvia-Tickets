# Índice de documentación de CANVIA

Revisión documental del 09/12/2026. Orden recomendado: [README general](../README.md) → [arquitectura](ARCHITECTURE.md) → [contrato API](API_CONTRACT.md) → [persistencia](DB_SCHEMA.md) → [estado y trazabilidad](PROJECT_STATE.md). Consultar pruebas, diseño y operación según el flujo afectado.

## Inicio y colaboración

| Documento | Contenido |
| --- | --- |
| [README general](../README.md) | Objetivo, módulos, estructura, requisitos e inicio local no ejecutado aquí. |
| [AGENTS](../AGENTS.md) | Reglas de colaboración, contratos, seguridad, Git y conservación histórica. |
| [README frontend](../fronted-tickets/README.md) | Angular, organización, scripts/proxy y límites de e2e/SSR. |

## Nueve documentos principales de docs

| Documento | Fuente de verdad |
| --- | --- |
| [ARCHITECTURE](ARCHITECTURE.md) | Capas, rutas/padres/hijos, fuentes, fórmulas, IA, caché y ocho PNG. |
| [API_CONTRACT](API_CONTRACT.md) | 164 rutas explícitas, registro por router, filtros/schemas, errores y consumidores. |
| [DB_SCHEMA](DB_SCHEMA.md) | 25 nombres identificados, 19 CREATE TABLE, ORM/SQL, granularidad e incompatibilidades. |
| [DESIGN_SYSTEM](DESIGN_SYSTEM.md) | Normativa Aurora, tokens, consumidores y límites de QA visual. |
| [PROJECT_STATE](PROJECT_STATE.md) | Implementación/integración, trazabilidad de propuestas/PRD, riesgos y pendientes. |
| [TEST_PLAN](TEST_PLAN.md) | Catálogo actual, historia íntegra de validaciones y efectos de procedimientos. |
| [DEPLOYMENT](DEPLOYMENT.md) | Requisitos/configuración, procedimientos candidatos y desconocidos productivos. |
| [CODEX_REMOTE_TEST](CODEX_REMOTE_TEST.md) | Contexto histórico y procedimiento remoto propuesto, sin ejecución acreditada. |
| [INDEX](INDEX.md) | Navegación y clasificación de fuentes; este documento. |

## Propuestas originales protegidas

Ocho necesidades, propuestas y alcances redactados personalmente por el propietario; no son registros ADR. Flujo: propuesta → PRD con ChatGPT → planificación → implementación → validación → documentación. Conservar íntegros contenido, nombres y organización; las diferencias actuales se registran en PROJECT_STATE.

| Original | Contexto |
| --- | --- |
| [Analisis Alertas IA](<proposals/Analisis Alertas IA.md>) | Diagnóstico y mitigación de alertas; antecedente del PRD09. |
| [Categorizacion](<proposals/Categorizacion.md>) | Necesidad original de coherencia de categorías y alternativas de análisis. |
| [Ocupabilidad Tipo Req y Cliente](<proposals/Ocupabilidad Tipo Req y Cliente.md>) | Análisis DBA por tipos/clientes, PAM y estimaciones. |
| [Ocupabilidad](<proposals/Ocupabilidad.md>) | Ocupabilidad diaria, semanal y mensual; antecedente PRD10. |
| [Reporte mensual descargable](<proposals/Reporte mensual descargable.md>) | Alcance original de reportes; formalizado en cuatro R01–R04 por PRD05. |
| [Reportes_time](<proposals/Reportes_time.md>) | Solicitud original del PNG de tiempos de informes mensuales; PRD01. |
| [ResolutoresDashboards](<proposals/ResolutoresDashboards.md>) | Tablas/ranking en cinco dashboards; archivo PRD07 con título histórico PRD06. |
| [Tickets Paralela](<proposals/Tickets Paralela.md>) | Atención simultánea y aclaraciones del propietario; antecedente PRD08. |

## Once PRD históricos protegidos

Sus estados describen el momento de formalización y pueden diferir del código actual. No actualizar estados ni corregir títulos dentro de estos archivos. El archivo 07 conserva un título PRD06; la advertencia distingue identidad de archivo y numeración histórica.

| PRD / archivo | Contenido |
| --- | --- |
| [01_tiempos_atencion_informes_mensuales_PRD](requirements/01_tiempos_atencion_informes_mensuales_PRD.md) | Tiempos de informes mensuales y PNG. |
| [02_reporte_png_auditoria_categorizacion_PRD](requirements/02_reporte_png_auditoria_categorizacion_PRD.md) | Resumen PNG de categorización, agregados y análisis determinístico. |
| [03_kpis_promedio_horas_tickets_PRD](requirements/03_kpis_promedio_horas_tickets_PRD.md) | Promedios mensuales de horas y tickets. |
| [04_visualizacion_tiempos_minutos_horas_PRD](requirements/04_visualizacion_tiempos_minutos_horas_PRD.md) | Presentación de tiempos en minutos/horas. |
| [05_reportes_descargables_incidentes_consolidados_PRD](requirements/05_reportes_descargables_incidentes_consolidados_PRD.md) | Cuatro reportes R01–R04 y apéndice de resumen ejecutivo de Análisis. |
| [06_resumen_ejecutivo_auditoria_categorizacion_PRD](requirements/06_resumen_ejecutivo_auditoria_categorizacion_PRD.md) | Evolución del resumen ejecutivo de categorización. |
| [07_resolutores_cinco_dashboards_PRD](requirements/07_resolutores_cinco_dashboards_PRD.md) | Resolutores en cinco dashboards; título histórico PRD06. |
| [08_analisis_atencion_paralela_tickets_PRD](requirements/08_analisis_atencion_paralela_tickets_PRD.md) | Atención Paralela; estado histórico frente a implementación actual. |
| [09_ia_diagnostico_mitigacion_incidentes_consolidados_PRD](requirements/09_ia_diagnostico_mitigacion_incidentes_consolidados_PRD.md) | Diagnóstico/mitigación IA de incidentes. |
| [10_reporte_ocupabilidad_diaria_semanal_mensual_PRD](requirements/10_reporte_ocupabilidad_diaria_semanal_mensual_PRD.md) | Ocupabilidad diaria/semanal/mensual. |
| [NN_modernizacion_frontend_ux_ui_PRD](requirements/NN_modernizacion_frontend_ux_ui_PRD.md) | Modernización frontend; fases y restricciones históricas. |

El [apéndice PRD05.1](requirements/05_reportes_descargables_incidentes_consolidados_PRD.md#prd-051--resumen-ejecutivo-de-incidentes) pertenece al mismo archivo PRD05; no es un duodécimo PRD.

## Lectura temporal y evidencia

El código actual describe implementación; una ruta o spec no acredita despliegue/aprobación. TEST_PLAN conserva resultados históricos con su fecha y alcance. La referencia a output/playwright/fase-2.4.1 no está disponible localmente: [Por confirmar] recuperación, sin borrar procedencia. Las ubicaciones externas/ignoradas de otras evidencias no se acreditaron. Esta actualización no ejecutó aplicación, tests, build, SQL ni proveedor IA.
