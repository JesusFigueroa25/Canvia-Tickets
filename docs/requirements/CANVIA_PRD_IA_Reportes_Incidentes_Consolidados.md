# PRD — Interpretación ejecutiva mediante IA para reportes PNG de Incidentes Consolidados

**Proyecto:** CANVIA  
**Fecha:** 2026-12-07  
**Rama propuesta:** `feat/ia-reportes-incidentes-consolidados`  
**Estado:** Diseño y revisión de alcance; implementación pendiente de validación por fases.

## 1. Objetivo

Agregar interpretación ejecutiva mediante OpenAI a los reportes PNG R01, R02, R03 y R04, exclusivamente en los textos de principales hallazgos, conclusión y recomendaciones. Conservar intactas las reglas de cálculo, filtros, gráficos, maquetación y exportación PNG. Ante indisponibilidad de IA, emplear los textos determinísticos que actualmente genera TypeScript.

## 2. Alcance

| ID | Componente | Sección | Datos existentes |
|---|---|---|---|
| R01 | `app-incident-monthly-report` | Gráficos Principales | `volumen-mensual` |
| R02 | `app-incident-project-report` | Empresa | `kpis`, `proyectos`, `top-proyectos`, `volumen-mensual` |
| R03 | `app-incident-project-monthly-report` | Empresa | `kpis`, `top-proyectos` |
| R04 | `app-incident-recurring-alerts-report` | Alertas | `incidentes-porcentajes?limite=5` |

## 3. Requisitos funcionales

- **RF01:** Un usuario genera el reporte por el flujo de descarga existente; la opción IA se ejecuta únicamente bajo demanda, no al cargar el dashboard.
- **RF02:** Se genera una narrativa diferente y pertinente al alcance de cada reporte, usando exclusivamente una instantánea validada de estadísticas e identificadores pertinentes.
- **RF03:** OpenAI no calcula ni reemplaza cifras, porcentajes, totales, rangos de cobertura, rankings ni denominadores.
- **RF04:** El backend devuelve salida tipada con `origen`, `modelo`, `hallazgos`, `conclusion`, `recomendaciones` y, si corresponde, `advertencia`, con textos de longitud controlada.
- **RF05:** Si la llamada IA falla por credencial ausente/revocada, permiso, cuota, conectividad, timeout, error del proveedor, respuesta incompleta o validación de la narrativa, Angular utiliza los textos TypeScript preexistentes y continúa la descarga.
- **RF06:** Errores de filtros, autorización o incompatibilidad/integridad de agregados no se enmascaran como fallas de IA; deben conservarse los controles existentes.
- **RF07:** Marcar la procedencia correcta (`ia` o `reglas`) en la visualización/metadata del PNG, sin acreditar a OpenAI textos de reglas.
- **RF08:** Respetar la identidad de filtros de cada reporte. R02 no incorpora selección local de proyecto; R03 requiere proyecto; R04 mantiene su modo general/proyecto; R01 usa su propio alcance.
- **RF09:** Invalidar resultados IA obsoletos cuando cambien filtros o proyecto; bloquear doble solicitud/exportación y evitar capturar HTML antes de la resolución de IA o fallback y el render validado.
- **RF10:** No permitir que la IA atribuya causalidad, recurrencia temporal o efectividad técnica no demostradas, especialmente en R04. Las recomendaciones de cambios productivos requieren verificación y aprobación.

## 4. Arquitectura propuesta

### Backend FastAPI

- Controlador: extender el router existente `incident-consolidated` con un endpoint específico de narrativa para reportes, sin alterar `/ia/diagnostico-tendencias`, `/ia/mitigacion-alertas` ni `/analisis-ejecutivo-ia`.
- Endpoint propuesto: `POST /incident-consolidated/ia/reportes-ejecutivos`.
- Entrada: `reporte: 'R01'|'R02'|'R03'|'R04'`, filtros efectivos y un resumen estadístico tipado y limitado, previamente preparado con los datos validados de cada reporte. Evaluar en implementación si recomputar/resolver una instantánea desde SQL Server para garantizar confianza en los agregados; evitar confiar en métricas arbitrarias del cliente.
- Salida: contrato único tipado para la narrativa. No devolver PNG, HTML, secretos ni texto íntegro de tickets.
- Servicio nuevo y schema nuevo bajo convenciones existentes; reutilizar utilidades seguras del proveedor `incident_consolidated_ai_provider` (códigos de errores, configuración OpenAI y formato estructurado), **sin alterar la semántica IA obligatoria de los endpoints actuales**.
- Repositorio: reutilizar agregados existentes cuando sea necesario validar/reconstruir una instantánea; evitar nueva consulta SQL si el diseño de validación garantiza equivalencia de datos de forma segura.

### Frontend Angular

- Modelo nuevo para solicitud/respuesta IA de reportes; extender de manera compatible los cuatro `ReportData` con metadatos y narrativas ya existentes.
- Service: nuevo `POST` tipado y reutilizable.
- Componente padre: coordina petición IA o fallback, estados/versiones y captura PNG; preserva los flujos R01–R04.
- Hijos: siguen siendo componentes presentacionales; mostrar textos recibidos sin iniciar HTTP; adaptar longitud y etiqueta de procedencia sin rediseñar gráficos.
- Utils actuales: conservar la generación de hallazgos, conclusiones y recomendaciones TypeScript como fallback, sin duplicar reglas en backend.

## 5. Estrategia de fallback

1. Construir primero el reporte determinístico existente y validarlo.
2. Solicitar narrativa IA con datos correspondientes al reporte y a la versión vigente.
3. Si la respuesta IA es completa, coherente y válida, sustituir únicamente las secciones narrativas.
4. Si falla la dependencia IA, conservar la narrativa TypeScript, registrar código seguro y continuar la exportación.
5. Si falla la obtención/conciliación de estadísticas o la integridad de filtros, NO exportar una instantánea no válida.
6. Nunca mezclar campos incompletos de IA con reglas atribuyéndolos en conjunto a IA; respuesta IA atómica.

## 6. Reglas de integridad

- R01: comparaciones únicamente entre meses completos consecutivos; no confundir cobertura de calendario con importaciones exhaustivas.
- R02: totales de KPI, distribución y volumen conciliados; Top 5/Otros con mismo denominador; no contaminar con proyecto seleccionado.
- R03: un proyecto seleccionado, cifras mensuales y variaciones comparables; no inferir tendencia sostenida desde cambio neto.
- R04: Top 5 por descripción, `Otros = total general - Top 5`; una descripción frecuente no prueba persistencia temporal ni causa técnica.
- Todas las salidas: no inventar cifras, causas, nombres de infraestructura, diagnósticos confirmados ni efectos de recomendaciones.

## 7. Pruebas mínimas

- Backend: schema válido e inválido, R01–R04, proveedor correcto/incorrecto, rechazo/timeout/cuota/credencial revocada, respuesta incompleta, cifras inventadas, filtros incorrectos, sin datos.
- Frontend: IA exitosa, fallback al recibir HTTP 503/error de red/timeout, sin fallback ante errores de datos, versión obsoleta, cambio de proyecto/filtros, doble clic, PNG completo y rotulado de origen.
- Regresión: visualización y cálculos sin IA; pruebas específicas de cada `.utils.spec.ts`, hijos y pruebas de integración del padre; `ng build` y PNG final para los cuatro reportes.
- Validación final con `OPENAI_API_KEY` válida y revocada/simulada. No manipular claves reales en logs.

## 8. Etapas

1. **Backend:** schema, servicio, endpoint, pruebas de respuesta y de error.
2. **Validación backend:** pruebas automáticas y peticiones representativas para R01–R04.
3. **Frontend — contracts:** modelo TypeScript y servicio HTTP.
4. **Frontend — orchestration:** componente padre y fallback por reporte.
5. **Frontend — display:** actualizar los cuatro componentes hijo `.ts`, `.html`, `.css` solo donde haga falta.
6. **Regresión visual:** exportaciones PNG IA y fallback para cada reporte.

## 9. Fuera de alcance

- Modificar fórmulas, SQL de negocio, ETL, filtros ya aprobados, estructura visual central o formato PNG.
- Cambiar la política de fallback de otros endpoints IA del sistema.
- Generar causas raíz no verificadas, ejecutar mitigaciones o introducir nuevas tablas sin necesidad demostrada.
- Hacer commit, push o despliegue sin autorización.

## 10. Puntos por confirmar en la implementación

- Nombre definitivo de módulo/archivo nuevo de schema y servicio.
- Si los agregados se recalcularán en backend o se verificarán mediante una estrategia de snapshot firmada/validada; nunca aceptar conteos proporcionados arbitrariamente como hechos.
- Política final de activación del modo IA (automática al generar o selector explícito), sin alterar generación base existente.
- Límite concreto de extensión por sección, ajustado a los 1400 px de los documentos PNG.
