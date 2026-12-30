# PRD — Distribución mensual de tickets y horas por resolutor

**Proyecto:** CANVIA  
**Versión:** 1.1 — alcance y filtro dinámico aprobados  
**Fecha:** 2026-12-30  
**Fase:** 1 — validación SQL de solo lectura; S06 pendiente de ejecución  
**Rama objetivo:** `feat/rendimiento-resolutor-horas`  
**Commit sugerido:** `feat(resolutores): incorporar metricas de tickets y horas`  
**Estado:** Fase 0 aprobada. S01–S05 y diagnóstico de cobertura SLA revisados; pendiente S06 para cerrar identidad nominal. Regla del filtro global único aprobada por el usuario. Backend/frontend todavía sin implementar; sin cambios Git ni pruebas de integración ejecutadas.

## 1. Objetivo y alcance

Agregar un indicador Tickets / Horas a Rendimiento por Resolutor y Número de Tickets por Resolutor, reutilizados por Incidentes, Requerimientos, Tareas y Cambios Consolidados, e Incidentes y Requerimientos SLA. Tickets será el modo inicial y conservará exactamente su método de cálculo y filtrado actual. Horas representará intervenciones reales de Report Times, por autor de acción y mes de inicio, no esfuerzo inferido del asignado del ticket.

**Incluido:** 12 endpoints existentes, dos componentes compartidos, coordinación de sus seis páginas padre, contratos y servicios HTTP, agregación reutilizable, caché de la nueva métrica, pruebas y contratos API. **Excluido:** nuevos dashboards; reglas de Ocupabilidad PAM/V3, regularizaciones manuales, cálculo de simultaneidad y motores de Reportes/Paralelos; cambios de ETL, datos, esquema SQL, SLA, catálogo, 180 HH/FTE y costo salarial anual deshabilitado. No habrá modificación de fórmulas ni criterios de otros indicadores. La selección dinámica de resolutor seguirá afectando a todo el dashboard con su semántica histórica.

## 2. Auditoría de Fase 0

Fuente revisada: adjunto de código `Texto pegado(20261230-192635).txt` (74 encabezados de archivo). Se comprobó estáticamente código de los seis controladores, repositorios, servicios, modelos, schemas, caché, servicios HTTP, páginas y componentes compartidos. El espacio accesible es una carpeta de trabajo, no un repositorio Git: no se pudo verificar rama, HEAD, working tree ni cambios no confirmados. No se dispone de los documentos ARCHITECTURE.md, API_CONTRACT.md, DB_SCHEMA.md, DESIGN_SYSTEM.md ni de todo el conjunto de pruebas del repositorio real; deberán confrontarse antes de implementación. Las instrucciones AGENTS.md fueron proporcionadas en el chat. No se deduce cobertura SQL ni funcionamiento real a partir del código.

### 2.1 Hallazgos de código

- `app/repositories/resolutor_dashboard_repository.py`: `consultar_rendimiento_resolutores` agrupa por resolutor, año y mes desde la tabla correspondiente, con los filtros de cada módulo y COUNT de filas. `normalizar_resolutor` usa TRIM y sustituye vacíos por «Sin especificar»; `obtener_nombres_resolutores` obtiene nombres agrupados. No se cambiará COUNT por DISTINCT en Tickets ni se alterará su normalización.
- `app/services/resolutor_dashboard_service.py`: `construir_rendimiento_resolutores` genera meses observados, total mensual/global, ranking descendente por total de tickets (desempate por nombre), y página; `construir_tickets_por_resolutor` reutiliza ese agregado para Top N. Los totales se calculan antes de recortar.
- Cinco módulos reutilizan estos helpers. Incidentes Consolidados mantiene su repositorio/servicio y schemas propios, `IncidentConsolidatedRendimientoOut` y `IncidentConsolidatedTicketsPorResolutorOut`; sus consumidores deben conservar compatibilidad. El branch Tickets no se migrará de forma innecesaria al helper compartido.
- Cada controlador expone `rendimiento-resolutores` (pagina 1, tamano 20, tamaño 1–100) y `tickets-por-resolutor` (tamano 5, tamaño 1–20). Los servicios usan `cached_consolidated_read` con operación `resolutores_agregado` y filtros comunes; se comparte agregado entre tabla y gráfico.
- `app/models/tickets_report_times_model.py`: `TicketReportTime` apunta a `dbo.tickets_report_times`; `Report_Time_ID` bigint PK, `Ticket_ID` obligatorio, `Ticket_type` opcional, `Nombre_Resolutor` y `Grupo_Resolutor` opcionales; `Action_Start_Date` obligatorio, `Action_End_Date` opcional; `Segundos DECIMAL(18,2)` nullable y `Horas DECIMAL(18,4)` no nullable. Una fila representa una acción. No usar Ticket_ID como granularidad de duración. Los modelos SLA declaran Ticket_ID como PK; verificar integridad real en F1.
- `resolver-performance-table.ts/html`: el selector tiene lista completa `opcionesResolutores`, búsqueda local dentro del desplegable, `resolutorChange` y `paginaChange`; la fila dispara la selección (también teclado); intensidad de la celda = tickets del mes / tickets de la fila. El footer usa totales backend; paginación remota.
- `resolver-monthly-tickets.ts/html`: `app-resolver-monthly-tickets` recibe datos, límite, `mostrarMesesEnEjeX` y emite `limiteChange`; mantiene lógica de comparación por especialista y detalle temporal cuando está seleccionado. Usa Chart.js y leyenda mensual. Conservar estilos, modo oscuro y contenedores/pantalla completa existentes.
- Los seis padres enlazan `resolutorChange` a `cambiarResolutor`; en Incidentes Consolidados el método actual modifica `filtrosActuales.nombre_resolutor`, reinicia búsquedas y recarga dashboard. Conservar ese evento y el estado global: en Horas los dos endpoints Resolver interpretarán la identidad seleccionada como autor RT; los demás endpoints mantienen asignación. Ver §3.3.

| Módulo | Tabla universo | Fecha y autor de Tickets (verificado en código) | Tipo RT validado en F1 |
|---|---|---|---|
| Incidentes Consolidados | incident_consolidated | Fecha_Apertura / Nombre_Resolutor | Incident |
| Requerimientos Consolidados | requirement_consolidated | Fecha_Apertura / Nombre_Resolutor | Service Request |
| Tareas Consolidadas | task_consolidated | Fecha_Apertura / Nombre_Resolutor | Task Ticket |
| Cambios Consolidados | change_consolidated | Fecha_Creacion / Nombre_Resolutor | Change Request |
| Incidentes SLA | incident_sla | Fecha_Creacion / Usuario_Resolutor | Incident |
| Requerimientos SLA | requirement_sla | Fecha_Creacion / Usuario_Resolutor | Service Request |

## 3. Reglas de negocio aprobadas (identidad nominal pendiente de S06)

### 3.1 Tickets

Mantener rango de apertura/creación, filtro por autor asignado, conteo, grupos, categorías, prioridades, condiciones y demás filtros existentes. El selector/fila conserva el filtrado global, incluyendo el resto del dashboard. Sin parámetro metrica, comportamiento actual.

### 3.2 Horas

1. Construir el universo de IDs del módulo con sus filtros actuales: proyecto seleccionado y exclusiones, prioridad, grupo, estado/motivos, categorías/tipos, Ticket ID y condiciones SLA (cuando estén disponibles y activos). Solo en el camino Horas de los dos endpoints Resolver, reutilizar el helper de filtros con una copia sin `desde`, `hasta`, `periodo` ni el predicado de resolutor asignado (`nombre_resolutor` o campo equivalente vigente de cada módulo). Conservar el valor de identidad seleccionada aparte, para filtrar al autor RT después de vincular por Ticket_ID. No mutar los filtros globales. Esto permite intervenciones del seleccionado en tickets asignados a terceros; no aplicar fecha de apertura/creación a la población de acciones.
2. Consultar únicamente Report Times por tipo compatible con el módulo, mediante EXISTS (semijoin a IDs elegibles) o JOIN con IDs únicos. No enlazar por nombre. Otra alternativa equivalente será admitida si demuestra que no multiplica acciones. Una acción de un ticket creado antes del rango se incluye si está dentro del rango de acción. Una acción fuera del rango se excluye aunque el ticket se haya creado dentro.
3. Inicio inclusivo de desde, fin exclusivo hasta + 1 día; si hay filtro periodo, intersección con el mes seleccionado. Respetar fecha de acción `Action_Start_Date`. Si no hay límites, no inventar un rango; validar volumen y defaults existentes. Si la intersección está vacía, responder vacío con totals 0. Atribuir la duración completa al mes de inicio, aun si cruza medianoche/mes; no recortar duración, no usar Action_End_Date como filtro.
4. **Grupo (aprobado):** conservar el filtro del grupo del ticket en el universo y, cuando exista grupo seleccionado, aplicar la misma selección admitida al grupo de la acción en Report Times. Evita sumar esfuerzo de otras torres en análisis de torre. Alternativa: filtrar solo por grupo del ticket (mostraría también las intervenciones de otros grupos); no recomendada como visualización de esfuerzo de una torre. Sin grupo, incluir todas las acciones elegibles. S03 corregido confirmó la necesidad de conservar ambos predicados; respetar semántica de grupo único/múltiple por módulo.
5. **Precisión (aprobada):** sumar exclusivamente Segundos válidos no negativos con decimal de precisión suficiente; H = suma de segundos / 3600. Cero es válido; nulos y negativos no aportan duración, sin imputación, valor absoluto ni fallback a Horas o DATEDIFF. No redondear cada fila antes de agregar. Mostrar 2 decimales en UI; ordenar por segundos sin redondear. Action_End_Date nulo/anómalo no invalida segundos válidos por sí mismo. Las columnas Horas y duración entre fechas solo sirven como contraste de auditoría; no reemplazan Segundos.
6. Nombres: agrupar por autor de RT; vacíos/nulos se identifican para auditoría y no se imputan a una persona. Conservar nombres y metodología de Tickets. S06 compara nombres completos mediante texto exacto, normalización determinista de tildes vocálicas, mayúsculas y espacios, orden de tokens completos con multiplicidad, componentes RT Resolutor_Nombre/Resolutor_Apellido y alias explícitos del catálogo existente. No coincidencias aproximadas, iniciales, supresión de apellidos ni inferencia por tickets compartidos. El catálogo es referencia, no lista de inclusión: sin excluir otras torres ni por vigencia. Una candidata única exige evidencia de correspondencia antes de canonicalizar; múltiples nombres candidatos/IDs o evidencia contradictoria se revisan, y sin correspondencia se conserva la identidad de origen. No fusionar aliases automáticamente; pendientes S06 y revisión de casos reales.
7. Total = suma de segundos de todas las acciones elegibles de todos los autores; cada Report_Time_ID cuenta una vez. No deduplicar dos acciones del mismo ticket, ni acciones simultáneas. No exigir correspondencia de autor con asignado. Cero no significa que el ticket no exista. Horas registradas no equivalen a horas netas de presencia/ocupabilidad.
8. Períodos: propuesto mantener meses observados en el agregado filtrado, orden cronológico y cero para celdas faltantes (coherente con matriz actual). Si se solicita calendario completo incluidas columnas sin actividad, se puede aprobar explícitamente para Horas sin tocar Tickets.

### 3.3 Decisión aprobada: una selección global, dos roles

Existe un único filtro dinámico de resolutor, propiedad de cada página padre. Seleccionar desde desplegable o fila, en Tickets u Horas, conserva el flujo global actual: se actualizan los filtros y todo el dashboard. No existe un selector independiente de intervención. El cambio de modalidad no limpia ni cambia la identidad.

| Acción | Modo Tickets y demás indicadores existentes | Modo Horas (dos endpoints Resolver) |
|---|---|---|
| Seleccionar fila/desplegable | Filtrar por resolutor asignado, con criterio histórico | Misma identidad global, traducida únicamente a nombre(s) RT confirmado(s); filtrar por autor de acción |
| Tickets asignados a terceros | Mantener criterio actual, no entrar por autor RT | Incluir acciones del especialista seleccionado aunque el asignado sea otro, si cumplen los demás filtros |
| Otros especialistas en un ticket del seleccionado | Mantener criterio de Tickets | Excluir sus acciones de las horas del seleccionado |
| Cambiar Tickets/Horas | Conservar identidad, filtros y Top N; reiniciar página de tabla | Conservar identidad; sincronizar tabla y gráfico; evitar respuestas obsoletas |
| Limpiar resolutor | Restaurar todo el dashboard a los demás filtros vigentes | Sin predicado de autor; restaurar agregado de todos los autores elegibles |
| Sin selección | Comportamiento actual | Agrupar por autores (incluidos no catalogados y de otras torres si cumplen filtros) |

**Ejemplo:** ticket T1 asignado a A, con 1 h de A y 2 h de B; T2 asignado a B, con 3 h de A. Si se selecciona A, Tickets y restantes indicadores conservan el alcance asignado a A; los endpoints Resolver en Horas muestran 4 h de A (T1 + T2), nunca las 2 h de B. Seleccionar B desde Horas filtra globalmente por B (asignado en los demás componentes); Horas muestra las acciones de B que cumplen todos los demás filtros. Las poblaciones no tienen por qué coincidir.

**Identidad compartida:** las opciones de selección no pueden limitarse a la página ni al Top N ni al resultado del seleccionado; preservar las alternativas y representar también autores RT sin asignaciones cuando corresponda. Puede utilizarse un adaptador de identidad que guarde una selección única en el padre, con valores de origen necesarios para las solicitudes históricas y RT, sin crear un segundo filtro de interacción. Los nombres exactos y aliases admitidos se determinarán con S06, sin modificar el criterio histórico ni ampliar silenciosamente coincidencias en Tickets. Si una identidad no tiene correspondencia confirmada en el otro origen, mantener la selección y mostrar vacío/aviso explícito para esa fuente; no convertirla en «Todos», elegir arbitrariamente un homónimo ni atribuir horas ajenas. Si es ambigua, conservar la identidad original y requerir resolución verificable antes de traducirla. Una selección por nombre de autor existente en Report Times puede calcular sus propias horas aunque no tenga asignaciones; no excluir ese especialista.

La tabla identificará «Resolutor asignado» frente a «Especialista que intervino» y mostrará una nota breve de las dos semánticas. El buscador local del desplegable sigue buscando opciones; la selección que emite sí es global. Validar en F2/F3 el mecanismo exacto de identidad y contrato sin alterar los endpoints no Resolver.

## 4. Diseño de solución (F2, no implementado)

`Controlador → servicio por módulo → adaptador de universo filtrado → agregador RT compartido → agregado por autor/mes (segundos) → respuesta de tabla o Top N`. Mantener camino Tickets intacto. En el camino Horas, compartir agregación entre los 12 endpoints (un mismo universo por módulo y filtros); no consultar Report Times por fila, por mes ni desde Angular. Normalizar contrato en helper de servicio, incluido adaptador para Incidentes. Usar SQL parametrizado/SQLAlchemy, fechas sargables, semijoin sin explosión de filas, agregación en SQL, paginación/ranking luego de agregar. Comparar plan y lecturas reales en F1; evaluar índices existentes, no crear ni modificar índices en esta fase. No recurrir a temp tables dependientes de batch sin verificar alcance, ni a consultas N+1.

Top N: ranking por suma de segundos para Horas; por total_tickets para Tickets. Desempate determinista usando nombre/identidad. Total mensual y general calculados sobre todo el conjunto filtrado **antes** de paginar o limitar; la identidad global resuelta en cada modo es un filtro, no un Top. Página fuera de rango coherente con contrato existente; UI vuelve a página 1 al cambiar métrica/filtros. Ambos endpoints devuelven mismo total para mismos filtros y métrica. No sumar páginas ni totales de los componentes.

## 5. Contratos API propuestos

Prefijos existentes:
- /incident-consolidated
- /requirement-consolidated
- /task-consolidated
- /change-consolidated
- /incident-sla
- /requirement-sla

Cada uno: GET /{prefijo}/rendimiento-resolutores (pagina=1, tamano=20, 1–100) y GET /{prefijo}/tickets-por-resolutor (tamano=5, 1–20). Conservar filtros y validaciones. Agregar `metrica=tickets|horas` (default tickets, inválida 422). Reutilizar el filtro dinámico por resolutor vigente del módulo (p. ej. `nombre_resolutor` donde corresponda) como expresión de la misma identidad: asignado en Tickets; autor RT en Horas. No añadir un segundo filtro local `resolutor_intervencion`. Si el resultado de S06 evidencia formatos diferentes, resolver explícitamente la traducción de identidad en el adaptador y documentar sus valores de origen; el contrato de Tickets y de los demás endpoints sigue intacto. Validar longitud según campos reales, parámetros enlazados y ausencia/ambigüedad de equivalencia sin fallback a todos. La implementación exacta del transporte de identidad queda para F2, después de S06.

| Campo | Tickets | Horas |
|---|---|---|
| metrica (nuevo) | tickets | horas |
| resolutores[].nombre_resolutor | asignado | autor RT |
| resolutores[].total_tickets / mensual[].tickets | método histórico | 0, reservado/no calculado en este modo |
| total_general | total histórico | 0, reservado/no calculado |
| resolutores[].total_segundos / total_horas | ausente/nulo | decimal real, sin redondeo por acción |
| mensual[].segundos / horas | ausente/nulo | decimal real |
| totales_mensuales[].segundos / horas | ausente/nulo | todo el conjunto filtrado, también en gráfico si se expone |
| total_general_segundos / total_general_horas | ausente/nulo | decimal real |
| opciones_resolutores (nuevo, tabla Horas) | ausente/nulo; lista actual por opciones del dashboard | autores del agregado base previo a selección; identidad compartida y opciones completas según §3.3 |
| periodos, total_resolutores, pagina, tamano, total_paginas, limite | según endpoint, sin cambios de semántica | misma estructura y límites |

No reutilizar contadores para representar HH. Como los contadores actuales son ints requeridos en ambos schemas, reservar el 0 en modo Horas mantiene compatibilidad estructural; solo `metrica` determina qué campos son válidos. No interpretar esos ceros como ausencia de tickets. Alternativa opcional: hacerlos nullable, pero aumenta el impacto de contratos y no se recomienda en esta fase. Definir serialización de segundos/horas como número JSON compatible TS, Decimal en cálculo, con pruebas de precisión. La respuesta Tickets agrega únicamente metadatos/campos opcionales sin romper consumidores anteriores; si una prueba exige snapshot JSON idéntico, decidir exclusión selectiva de campos nuevos en Tickets sin perder campos existentes.

Ejemplo sintético resumido de tabla Horas (dos acciones, un autor, 2.5 h):

```json
{
  "metrica": "horas",
  "periodos": [{"anio": 2026, "mes": 10, "periodo": "OCT-26"}],
  "resolutores": [{"nombre_resolutor": "Especialista A", "total_tickets": 0,
    "total_segundos": 9000, "total_horas": 2.5,
    "mensual": [{"periodo": "OCT-26", "tickets": 0, "segundos": 9000, "horas": 2.5}]}],
  "totales_mensuales": [{"periodo": "OCT-26", "tickets": 0, "segundos": 9000, "horas": 2.5}],
  "total_general": 0,
  "total_general_segundos": 9000,
  "total_general_horas": 2.5,
  "opciones_resolutores": ["Especialista A"],
  "total_resolutores": 1, "pagina": 1, "tamano": 20, "total_paginas": 1
}
```
El contrato del gráfico conserva limite/periodos/resolutores/total_general; añade campos horas/segundos y, si se requiere el total mensual global, totales_mensuales. Swagger documentará semántica de fechas, autor, unidades y filtros; actualizar API_CONTRACT.md tras localizar ruta real. No crear endpoints nuevos.

## 6. Caché y coherencia

Evidencia: `cache_dependencies.py` declara que `tickets_report_times` invalida namespaces de módulos ya existentes (incluido change_consolidated y motores ajenos al alcance); los otros cinco dashboards no dependen actualmente de esa fuente. `cache_coherence.py` y `cache_sql_coherence.py` seleccionan fuentes según SOURCE_DEPENDENCIES/namespace; `cache.py` exige namespace habilitado. Por ello, no basta con agregar metrica a la clave actual: se necesita invalidación de las horas sin ampliar la invalidación del resto del dashboard.

Propuesta: mantener intacta clave/namespace de Tickets; usar namespace dedicado por módulo para Horas (nombres propuestos: <modulo>_resolutores_horas, 6) con operación `resolutores_agregado` y versión específica de semántica. Dependencias tanto de la fuente del módulo como de tickets_report_times. Habilitación explícita según configuración real (no entregada íntegramente), sin cambiar TTL, cuotas globales o política de otros módulos. Mantener dependencias previamente existentes. Agregado base por filtros (sin página, Top N ni identidad seleccionada si el filtro de autor se aplica de forma segura sobre el agregado base); aislar identidad del módulo, métrica, filtros, versión de correspondencia y selección si se aplica antes de agregar; nunca reutilizar un resultado filtrado como completo. Revisar `app/services/consolidated_dashboard_cache.py` y configuración real (no incluidas en el adjunto), flujo exitoso de importación RT/commit y epoch/auditoría SQL antes de cerrar diseño. No tocar ETL. Si el mecanismo vigente no invalida después de éxito/no detecta otra instancia, resolver en integración de caché autorizada, no cambiar silenciosamente flujo de importación. Fallback sin caché específico si no se garantiza coherencia. Pruebas: tickets/horas no se mezclan, tabla y Top comparten lectura, filtros y módulos aislados, invalidación después de éxito de RT y fuente del módulo, rollback sin publicar estado, comportamiento multiworker y solicitudes en curso; no crear invalidación global.

## 7. UX y estados

Mantener tabla horizontal, estilos compartidos, densidad visual, paginador, scroll, teclado, modo oscuro, pantalla completa en contenedores donde ya existe y tokens CANVIA. Selector compacto Tickets / Horas al lado del buscador en tabla y Top N en gráfico; **preferencia compartida por padre** (ambos controles reflejan el mismo indicador); al cambiar, recargar únicamente las consultas necesarias y descartar respuestas obsoletas con los mecanismos actuales. Mantener el Top N elegido.

| Elemento | Tickets | Horas |
|---|---|---|
| Tabla | Rendimiento por Resolutor; nombre asignado | Rendimiento por Resolutor; especialista que intervino |
| Total por fila y general | entero | HH decimales 2 dígitos |
| Intensidad | tickets del mes / total tickets fila | segundos del mes / total segundos fila; 0 si denominador 0 |
| Gráfico | Número de Tickets por Resolutor | Horas Registradas por Resolutor |
| Eje Y, etiquetas, tooltip | Tickets, entero | Horas (HH), 2 dígitos; duración exacta derivada de segundos cuando disponible |
| Top N | más tickets | más segundos; conservar colores por período y modo detalle |
| Vacío/carga | textos actuales | textos específicos de horas y acciones elegibles |

Tooltip de horas: HH y duración h/min/s (hasta centésimas si hay segundos fraccionarios). No inferir segundos exactos a partir de horas redondeadas. Mostrar leyenda intensidad sin interpretar como SLA. Footer de tabla «Total general» fuera de página. En modo Horas mostrar «Horas registradas por el especialista» y aclarar que, al seleccionar un resolutor, este filtra todo el dashboard: los demás indicadores conservan el criterio asignado, mientras estos dos componentes usan autor RT. La selección es única, visible y persistente entre modalidades. Mostrar aviso de falta de correspondencia cuando proceda; no inventar horas. El selector no introduce filtros PAM ni modifica otros dashboards. Las propuestas visuales interactivas se presentan en chat con datos sintéticos; no son componentes Angular implementados.

## 8. Inventario de cambios previstos (sujeto a auditoría del repo real)

Raíz backend `Gestión_tickets/app/`:
- controllers/{incident_consolidated,requirement_consolidated,task_consolidated,change_consolidated,incident_sla,requirement_sla}_controller.py: 12 rutas y validación.
- repositories/resolutor_dashboard_repository.py: agregación común de horas; adapters mínimos en los seis repositorios homónimos.
- services/resolutor_dashboard_service.py y los seis servicios homónimos: contratos, ranking, caché, totales.
- schemas/resolutor_dashboard_schema.py y consolidated_import_schema.py (contratos propios de Incidentes); otros schemas solo si se demuestra necesidad.
- core/cache_dependencies.py y configuración/registro de namespace según sistema actual. core/cache.py, cache_coherence.py, cache_sql_coherence.py, cache_keys.py y services/consolidated_dashboard_cache.py: referencias a revisar, modificar solo lo imprescindible.
- models/*_model.py y repositories/tickets_report_times_repository.py: lectura de referencia; no cambio de modelos/ETL como parte del alcance.

Raíz frontend `fronted-tickets/src/app/`:
- models/resolutor-dashboard.ts, models/incident-consolidated.ts: campos/contratos.
- services/{incident-consolidated,requirement-consolidated,task-consolidated,change-consolidated,incident-sla,requirement-sla}.service.ts: parámetros nuevos de los 12 métodos.
- components/pages/{incident-consolidated,requirement-consolidated,task-consolidated,change-consolidated,incident-sla,requirement-sla}/: TS y HTML para indicador compartido, selección global única, adaptación de identidad, peticiones y estado; CSS de padres solo si imprescindible.
- components/charts/Consolidated/resolver-performance-table/{resolver-performance-table.ts,.html,.css} y resolver-monthly-tickets/{resolver-monthly-tickets.ts,.html,.css} (cada basename completo): dos modos, formateo y controles.
- Pruebas existentes: el adjunto incluye specs de páginas de Incidentes, no confirma todo el inventario de pruebas Resolver. Localizar rutas reales antes de implementar. Actualizar contratos API y documentación únicamente tras aprobación; ensayar pruebas en archivos/estructura existentes.

## 9. Fases y criterios de aceptación

| Fase | Entregable | Puerta de salida |
|---|---|---|
| 0 | Auditoría de código, decisión de roles, mockups interactivos, PRD | Aprobado; falta Git real y docs para cotejo antes de implementar |
| 1 | SQL Server solo lectura, informe de conciliación y regla final de duración/tipos/identidad | S01–S05 y diagnóstico SLA revisados; ejecutar S06 y resolver observaciones de identidad |
| 2 | Repositorio/servicio/controladores/schemas, API Swagger, caché | Tests backend y reconciliación de 12 rutas |
| 3 | Frontend completo: modelos TS, seis servicios HTTP, seis páginas padre y dos componentes hijos compartidos | Diseño aceptado; conexión global, ambas métricas, filtros, lint/compilación y funcionalidad preliminar |
| 4 | Validación integral: conciliación SQL/API/Angular de seis módulos, regresión, filtros, rendimiento y compilación | Matriz abajo probada, discrepancias resueltas y rendimiento medido |
| 5 | Documentación y cierre: API_CONTRACT.md/Swagger, documentación técnica pertinente, diff o ZIP de archivos completos y pruebas, commit preparado | Aprobación de usuario; nunca push/merge/despliegue sin aprobación |

### F1: estado de validaciones SQL de solo lectura

El usuario ejecutó S01–S05 y compartió los resultados; también se recibió el diagnóstico complementario `06_Diagnostico_Cobertura_SLA.sql`. No se repetirán las consultas ya aprobadas. No se efectuó ejecución directa SQL Server desde este entorno.

- **Tipos, granularidad y precisión:** reglas confirmadas por el usuario (Incident, Service Request, Task Ticket y Change Request; Report_Time_ID; Segundos sin fallback; Action_Start_Date). S03 corregido no detectó multiplicación de acciones en los cuatro Consolidados mostrados; evidencia de tickets con varias acciones y autores.
- **Grupo y fechas:** S03 corregido confirma el doble filtro. En Tareas, grupo del ticket solo: 565 acciones, 1033.228333 HH; filtro doble: 563 acciones, 1033.223333 HH (18 segundos de diferencia). En Incidentes y Requerimientos Consolidados, filtro doble: 1839 y 2083 acciones, respectivamente. Se conservarán acciones de tickets antiguos (p. ej. 63 acciones y 54.489167 HH de Requerimientos en la muestra). S03 no demuestra equivalencia nominal: muestra cero coincidencias textuales entre autor y asignado en la comparación de acciones de los cuatro módulos, lo cual puede deberse tanto al rol como al formato.
- **Cobertura SLA:** ambas tablas tienen fecha máxima 30/05/2026; no hay tickets ni acciones vinculadas en octubre de 2026. Sí hay cobertura histórica válida enero–mayo: 50,883 acciones vinculadas por tipo en Incidentes SLA, 80,312 en Requerimientos SLA; 5,754 y 7,927 respectivamente con doble grupo histórico. No interpretar octubre vacío como fallo de join. En F4 usar un período con datos SLA y otro vacío.
- **Pendiente S06 — identidad nominal:** `S06_Identidad_Resolutores.sql` consulta los seis módulos y Report Times, sin restringir torre/estado de catálogo/fechas. Fuente de referencia: snapshot V1 de `app/data/catalogo_resolutores.json` (48 filas, 12 aliases explícitos) recuperado del paquete de catálogo del 17/12/2026; confirmar si existe versión local más reciente. Evalúa en ambas direcciones asignado/autor, coincidencias completas deterministas, múltiples etiquetas e IDs, componentes RT contradictorios, nulos y ausencia de candidatos. No autoriza fusiones ni altera datos. S06 es una auditoría nominal independiente, no la repetición del diagnóstico SLA cuyo archivo también comienza por 06.
- **Puerta de salida F1:** revisar resultados S06, confirmar correspondencias necesarias para selección global y tratamiento de casos ambiguos/sin equivalencia según §3.3. Las pruebas de comportamiento del dashboard y rendimiento API son de fases posteriores. Hasta entonces F1 no se declara cerrada ni comienza F2.

### Matriz de aceptación

| ID | Criterio |
|---|---|
| CA01 | Sin metrica y metrica=tickets reproducen resultados históricos de las 12 rutas, mismos filtros y orden; no cambian KPIs externos. |
| CA02 | Horas de cada módulo = suma de segundos válidos del universo y tipo verificados, dividida por 3600. |
| CA03 | Acciones distintas del mismo ticket se suman; cada Report_Time_ID entra como máximo una vez; SLA no multiplica intervenciones. |
| CA04 | Ticket creado antes del rango con acción en rango incluido; acción fuera de rango excluida; límites de mes y día correctos. |
| CA05 | El seleccionado recibe solo sus horas RT: incluir acciones propias en tickets de terceros que cumplan demás filtros; excluir acciones ajenas incluso en tickets asignados al seleccionado. Probar con dos especialistas y tickets cruzados. |
| CA06 | Seleccionar mediante fila o desplegable en Tickets u Horas actualiza todo el dashboard en los seis módulos; demás indicadores y Tickets usan asignado, los dos endpoints Horas usan autor RT. Limpiar restaura todo el dashboard con los demás filtros vigentes. |
| CA07 | Proyecto, proyectos excluidos, grupo, prioridad, estado, categorías, motivos, SLA/OLA y demás filtros aplicables respetados; casos por módulo. |
| CA08 | Grupo de acción respeta decisión aprobada; comparar población con/ sin restricción explícita. |
| CA09 | Segundos nulos/negativos excluidos de duración sin imputación, cero válido, autor vacío no atribuido, acciones sin fin con segundos válidos incluidas y meses sin actividad según §3.2. Alias solo con evidencia confirmada de S06. |
| CA10 | Totales mensuales suman total global y coinciden tabla/gráfico; no dependen de página ni Top N. |
| CA11 | Ranking por segundos y desempate estable; Top N después de agregación; paginación remota, tamaño y fuera de rango. |
| CA12 | Horas API dispone de campos independientes y segundos exactos; enteros de tickets nunca contienen horas. Métrica inválida devuelve 422. |
| CA13 | Opciones de resolutor disponibles más allá de página y Top N, con autores RT sin asignación cuando corresponda; no limitar la lista al seleccionado ni al catálogo. Buscador, limpieza, teclado, scroll, fullscreen y responsive preservados. |
| CA14 | Ambos selectores sincronizados, Tickets inicial, selección de resolutor persistente en Tickets → Horas → Tickets, Top N y demás filtros conservados; respuestas obsoletas no sobrescriben el estado activo. |
| CA15 | Horas 2 decimales, ejes/etiquetas/tooltips/títulos/estados correctos; tooltip exacto al disponer de segundos; dark mode. |
| CA16 | Caché aislada por módulo/filtro/métrica, versión de identidad y autor cuando corresponda, sin duplicar consulta por página/Top; importación RT exitosa invalida las horas y fuentes propias invalidan cuando corresponde, sin ampliar caché global. |
| CA17 | SQL, API fría/caliente y rangos representativos medidos vs baseline; no prometer tiempos sin cifras. Acordar umbral basado en F1; sin N+1 ni multiplicación de acciones. |
| CA18 | Pruebas de regresión backend y Angular, compilación vigente, sin modificar V3 PAM/Ocupabilidad/Paralelos/ETL/SLA, 180 HH/FTE y deshabilitación costo anual intactos. |
| CA19 | Actualización de API_CONTRACT.md/Swagger, pruebas con entradas/esperados/resultados, ZIP de archivos completos o diff según espacio disponible. |
| CA20 | S06: nombres exactos, tildes, espacios, orden de nombre/apellido completo y alias explícito son evaluados determinísticamente en ambos sentidos y seis módulos; no emparejar por fragmentos ni similitud. |
| CA21 | Casos ambiguos (más de una etiqueta candidata, IDs catalogados en conflicto, componentes RT contradictorios) no generan fusión automática, selección arbitraria ni horas ajenas. Sin correspondencia confirmada mantiene identidad y estado vacío/aviso de la fuente correspondiente, nunca se transforma en Todos. |
| CA22 | Autor no catalogado, inactivo en catálogo u otra torre no se excluye por la referencia nominal; autor de RT sin asignación sigue seleccionable en Horas si cumple filtros del módulo. |
| CA23 | En Horas el predicado asignado y fecha de apertura/creación se retiran únicamente de la copia para el universo de tickets; ambos endpoints mantienen todos los demás filtros y se aplican fecha de acción, tipo y doble grupo. Objeto global sin mutar. |
| CA24 | Selección de identidad histórica se conserva al alternar, con traducción nominal confirmada si los formatos difieren; ningún endpoint no Resolver cambia su criterio histórico. |
| CA25 | SLA: conciliación de ambos módulos con datos de enero–mayo 2026 y rango posterior sin cobertura; el resultado vacío se comunica correctamente. |

Estado de la matriz: criterios actualizados y aprobados como alcance; las pruebas SQL previas aportan evidencia de reglas de datos, pero las pruebas de S06, implementación y F4 siguen pendientes. No se afirma aprobación de los 25 criterios en ejecución integral.

## 10. Git, entrega y aprobación

En el repo local (PowerShell), verificar exclusivamente estado antes de crear rama:

```powershell
git rev-parse --show-toplevel
git status --short --branch
git branch --show-current
git log -1 --oneline
```

No ejecutar cambios hasta autorización. Confirmar base de rama y cambios pendientes; no hacer stash/reset/checkout forzado. Tras aprobación y estado seguro, crear/usar rama feat/rendimiento-resolutor-horas sin perder trabajo previo. Pruebas Python en Windows con `py -m pytest` y selector real de pruebas después de identificarlo; Angular según scripts package.json reales. Commit de cierre sugerido, no ejecutado. Sin push/merge/deploy.

**Decisiones aprobadas:** (D1) filtro dinámico global único para todo el dashboard; Tickets y demás indicadores usan asignado y Horas usa autor RT, incluyendo tickets asignados a terceros; (D2) doble grupo; (D3) modo sincronizado, conservar selección al alternar, meses observados y limpieza global; (D4) campos independientes de API sin reutilizar cantidades para horas; (D5) Segundos como base exclusiva, identidades nominales sin coincidencia aproximada; S06 pendiente para confirmar traducciones; (D6) aislamiento de caché por módulo y métrica. La aprobación actual autoriza exclusivamente S06 SQL de solo lectura y actualización documental. No modificar backend ni frontend antes del cierre de F1 y aprobación de inicio de F2.
