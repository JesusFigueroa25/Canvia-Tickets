# PRD 10 — Dashboard de Reportes de Ocupabilidad (diaria, semanal y mensual)

**Proyecto:** CANVIA  
**Versión:** 1.1 — actualización de alcance: prioridad y explorador de tickets  
**Fecha:** 2026-12-15  
**Estado:** Base Fase 2.3 implementada y validada parcialmente; ampliación propuesta, pendiente de validación SQL, implementación y pruebas.  
**Rama original:** `feat/dashboard-ocupabilidad-resolutores` (referencia histórica).  
**Nueva rama sugerida:** `feat/ocupabilidad-prioridad-explorador-tickets` (no creada desde este documento).  
**Ruta en repositorio:** `docs/requirements/10_reporte_ocupabilidad_diaria_semanal_mensual_PRD.md`.

Este documento reemplaza la versión 0.1 del PRD 10. Conserva el alcance vigente y corrige decisiones preliminares que no corresponden al código compartido el 15/12/2026. El nuevo alcance se especifica como propuesta; no constituye evidencia de una implementación realizada. El PRD 11 continúa siendo la referencia del reporte PNG; esta ampliación solo exige propagar y rotular el filtro de prioridad en dicho reporte.

## 1. Objetivo

Mantener un dashboard independiente para analizar el **tiempo de trabajo registrado y regularizado** de los especialistas autorizados de Base de Datos y EBS, incluyendo actividad N1 bajo las condiciones vigentes. Desglosar por resolutor, proyecto, día, semana y mes, para incidentes, requerimientos y tareas.

Nuevas necesidades solicitadas:

- **RF-01 — Filtro global Prioridad:** incorporar un filtro en SQL Server, FastAPI y Angular que afecte todos los datos analíticos del módulo, incluido el PNG; tomar las opciones de los datos reales y conservar la opción Todas.
- **RF-02 — Explorador de Tickets:** añadir una sección final, debajo de «Horas de Ocupabilidad por Proyecto y Mes», con las 21 columnas solicitadas de `dbo.tickets_report_times`, búsqueda, paginación y consulta de detalle siguiendo el patrón de Incidentes Consolidados.

El tiempo efectivo de ocupabilidad es acumulado por evento. No representa por sí mismo asistencia, jornada contractual, capacidad disponible, tiempo SLA, tiempo cronológico sin simultaneidad ni productividad individual. Los colores del reporte son referencias de horas registradas, no sanciones ni evaluación de desempeño.

## 2. Dependencias y alcance

### 2.1. Fuentes y restricciones

| Fuente existente | Uso |
|---|---|
| `dbo.tickets_report_times` | Acciones automáticas, identidad del ejecutor, metadatos del ticket, prioridad e intervalos originales. PK `Report_Time_ID`; `Ticket_ID` no es único. |
| `dbo.tickets_manual_updates` | Registros manuales positivos, autor real, fecha del registro, minutos y proyecto. PK `Actualizacion_ID`. La DDL compartida anteriormente no tiene `Prioridad`; confirmar esquema real en fase SQL. |
| `PERSONAL_ACTIVO` en `tickets_ocupabilidad_sql.py` | Padrón estático de 28 personas con alias explícitos; no representa vigencia histórica. |
| Incidentes Consolidados y `ticket-explorer-table` | Referencia de filtro, presentación, paginación SQL y detalle. No son la fuente de verdad para horas ni se deben consultar sus tablas para sustituir la prioridad de ocupabilidad sin una regla validada. |

La tabla automática contiene `Prioridad NVARCHAR(30) NULL`. No se requieren inicialmente migraciones de esquema, cambios ETL, nuevas tablas persistentes ni dependencias nuevas. Los datos se consultan en modo de solo lectura; las tablas temporales pertenecen a la sesión SQL. No modificar los endpoints históricos de Report Times (incluido `/explorador-informes`), otros dashboards ni el proceso de importación.

**Fuera de alcance:** cambiar el padrón, recalcular regularizaciones, distribuir intervalos entre días, descontar paralelismo, limitar horas a 9/24, cambiar SLA, agrupar tickets por padre, rediseñar gráficos, incluir explorador en el PNG, modificar módulos N1 CEDSP o Incidentes Consolidados. Cualquier mejora de estas reglas se trata por separado.

### 2.2. Base implementada y evidencia

La Fase 2.3 conserva conciliación de eventos y corrección de fechas de Fase 2.2, con padrón activo aplicado antes de agregar. La ejecución histórica del usuario registró 55 pruebas backend aprobadas (1,61 s); comparación de la semana 23–29/11/2026: 25 resolutores con registros, 1.058,01 h globales, 24/24 especialistas de referencia encontrados, 1.057,97 h en la muestra equivalente frente a 1.055,24 h de referencia (diferencia neta 2,73 h). Son evidencias de la versión anterior, no de la ampliación.

El frontend compartido actualmente contiene el padre, los cinco hijos de análisis y el reporte PNG sin KPI visibles. Resolutor inicia semanal con 50 filas; proyecto mensual con 25. Los selectores y la propagación de eventos están presentes en el código; la validación integral posterior de estos ajustes y del PNG queda por confirmar. No inferir despliegue o merge a partir del código adjunto.

## 3. Pantalla y elementos

### 3.1. Filtros globales

Mantener `desde`, `hasta`, `grupo_resolutor` fijo `BASE DE DATOS Y EBS`, proyectos múltiples y `todos_proyectos`. El rango se aplica a fecha efectiva de trabajo, no `Fecha_Creacion`. Mes `periodo` (`YYYY-MM`) se selecciona desde Resumen Ejecutivo y se puede limpiar independientemente. El gráfico histórico ignora solo el mes activo; respeta el resto de filtros.

**RF-01:** control Angular Material de selección única `prioridad`, con valor inicial Todas las prioridades. `prioridades` en opciones del backend; no hardcodear categorías ni códigos observados en otro dashboard. Propuesta de UX: opción diferenciada Sin especificar para valores nulos, vacíos o sin evidencia, si existen. El valor vacío o ausente significa sin restricción. El botón Aplicar actualiza el snapshot de filtros y recarga KPI, volumen, gráficos, matrices y explorador; Limpiar restablece prioridad a Todas. No lanzar recargas por cada cambio del control sin aplicar. Mantener la prioridad en cambios de mes, semana y paginación. La selección de semana de una matriz no afecta las demás vistas ni al explorador.

Las opciones de prioridad se obtendrán del conjunto efectivo autorizado, no de toda la tabla sin contexto. Mantener catálogo histórico del módulo como las opciones actuales de proyectos, sin filtrarse a sí mismo ni reducir la navegación de meses. Validar la normalización y si hay valores en blanco en fase 1.

### 3.2. Indicadores KPI (5)

| KPI vigente | Definición |
|---|---|
| Total de Tickets | `COUNT(DISTINCT Ticket_ID)` sobre la base efectiva filtrada. Una tarea se cuenta por su propio ID; no se transforma a padre. |
| Tiempo Total Registrado | `SUM(SegundosEfectivos)/3600`, precisión conservada hasta presentación. |
| Total Resolutores | Resolutores canónicos distintos con eventos efectivos en el padrón. |
| Promedio Tiempo/Mes | Total de segundos dividido entre meses con registros; luego conversión a horas. |
| Promedio Tickets/Mes | Suma de tickets distintos por mes dividida entre meses con registros. No es necesariamente total global de tickets / meses. |

Sin meses con registros, promedios cero. Prioridad filtra la base antes de agrupar; numeradores y denominadores se calculan nuevamente sobre esa población, no a partir de valores del frontend.

### 3.3. Gráficos (3)

- `app-ocupability-monthly-summary-chart`: barras agrupadas de tickets y horas mensuales; navegación por clic en mes, naranja `#FF620F` y verde `#16835B`. Ignora `periodo` para mantener navegación y respeta `prioridad`.
- `app-ocupability-resolver-chart`: barras horizontales por resolutor y mes, búsqueda/meses locales y total visible; conservar tooltips, orden y límites de presentación.
- `app-ocupability-project-chart`: horas por proyecto y mes, selector local de proyecto, ranking/series y tooltips existentes.

No se necesitan cálculos nuevos de prioridad dentro de los gráficos si reciben datos ya filtrados del backend.

### 3.4. Matrices (2)

`app-ocupability-resolver-table`: semanal por defecto (50 filas); `app-ocupability-project-table`: mensual por defecto (25 filas). Mantener tamaños 10/25/50/100, selección de semana, búsqueda local enviada al backend, ordenamiento de página visible y totales sobre todos los registros filtrados por esa búsqueda, no solo la página. Semana lunes a domingo; fuera de la intersección de fechas/mes activo mostrar sin alcance; los meses se construyen con el calendario del rango. Las matrices aplican la prioridad global sin cambiar su contrato de salida ni heatmap. El paginador y los selectores se deben comprobar tras cada recarga.

### 3.5. Reporte descargable PNG existente

Mantener diseño, cabecera, metadatos, matriz completa de resolutores sin KPIs visibles, pie de página y reglas del PRD 11. `descargarReporteOcupabilidad()` captura `aplicados` y `consultaResolutor`, solicita página 1 con tamaño 100 y verifica completitud antes de renderizar. La prioridad aplicada viajará en el snapshot y deberá mostrarse en `report-meta`. Respetar búsqueda, granularidad y semana de la tabla de resolutores. El explorador no se exporta. No tocar la semaforización: diario positivo menor de 7,50 h rojo, 7,50–9 neutro, mayor de 9 amarillo; cero/fuera de filtro sin evaluación; mensual proporcional a lunes-viernes cubiertos; totales sin umbral. Con prioridad/proyecto seleccionados, el reporte puede representar solo una fracción del trabajo y debe mantener esa advertencia.

### 3.6. RF-02 — Explorador de Tickets

Ubicación exacta: sección nueva tras `oc-proyecto`, cuyo último elemento actual es `oc-project-chart`, antes de la nota final del módulo. Título «Explorador de Tickets». Propuesta: acceso desde navegación interna, tabla responsive con scroll horizontal, encabezado legible, pantalla completa, búsqueda exacta por Ticket ID (máximo 20 caracteres), limpiar búsqueda, paginador SQL (1-based, tamaños 10/25/50/100; 25 inicial), estado vacío, skeleton, error y reintento. Búsqueda/selección de fila local al explorador para no modificar otros gráficos sin solicitud expresa; reiniciar página al cambiar filtros o búsqueda. Modal/panel de detalle de la fila, texto largo legible; cerrar o actualizar al cambiar datos sin confundir eventos de un mismo ticket.

**Granularidad recomendada, pendiente de confirmar en SQL:** una fila por evento efectivo (`Fuente`, `Evento_ID`), no un ticket único. `Ticket_ID` puede repetirse por intervenciones válidas. Mantener contador de tickets distintos separado de eventos. Esta propuesta permite auditar y conciliar las horas con los KPI. Si se necesita una lista estrictamente de filas originales de Report Times, identificarla como vista de registros originales con alcance diferente; no presentar sus sumas como ocupabilidad efectiva. La agrupación en una fila por ticket necesitaría un contrato distinto (varios resolutores, prioridades e intervalos), no se presupone.

**21 campos solicitados** (exactamente las claves de la tabla original):

| Grupo | Campos |
|---|---|
| Identificación | `Ticket_ID`, `Ticket_type`, `Fecha_Creacion`, `Proyecto` |
| Categorización | `Categorizacion_Nivel_1`, `Categorizacion_Nivel_2`, `Categorizacion_Nivel_3` |
| Asignación | `Autor_created`, `Grupo_Resolutor`, `Resolutor_Apellido`, `Resolutor_Nombre`, `Nombre_Resolutor` |
| Datos del ticket | `Prioridad`, `Descripcion`, `Estado`, `Motivo` |
| Intervalo original | `Action_Start_Date`, `Action_End_Date` |
| Tiempos originales | `Segundos`, `Minutos`, `Horas` |

Agregar metadatos propuestos `Report_Time_ID` (referencia nullable), `Fuente`, `Evento_ID`, `Dia_Efectivo`, `Resolutor_Efectivo`, `Proyecto_Efectivo`, `Prioridad_Efectiva`, `Segundos_Efectivos`, `Horas_Efectivas`, `Fecha_Manual` (nullable), `Origen_Prioridad` para trazabilidad. No exponer hashes de importación, datos técnicos internos innecesarios ni credenciales. Los 21 campos originales se conservan como datos de la fila de Report Times asociada por PK: para automático conservado, su propia fila; para manual vinculado, la fila sustituida, claramente identificada como referencia original. Si el manual carece de candidato, solo `Ticket_ID` y campos inequívocamente disponibles podrán presentarse con origen explícito; resto `null`, especialmente intervalo y tiempos originales. No confundir `Autor_created` con autor real del trabajo, ni atribuir a un manual el intervalo del automático. Mostrar las horas efectivas como columna principal del cálculo; las originales son informativas y no se suman al total de ocupabilidad. Puede mostrarse el detalle completo de las 21 columnas mediante scroll y panel de detalle.

## 4. Reglas de negocio y fase 1 — Validación SQL Server

### 4.1. Reglas vigentes que deben conservarse

| Código | Regla vigente |
|---|---|
| RN-01 | Una fila automática es una intervención, identificada por `Report_Time_ID`; una manual por `Actualizacion_ID`; ID de evento se interpreta junto con `Fuente`. |
| RN-02 | Tiempo automático: `COALESCE(Segundos, Horas * 3600)`; manual positivo: `work_time_spent_mins * 60`. Decimal en SQL; redondeo HALF_UP a 2 decimales solo al mostrar horas. |
| RN-03 | Conciliar por ticket y autor normalizado; conservar un automático si no fue sustituido, excluirlo una sola vez si se vinculó un manual. Cada manual válido cuenta una vez, incluso si comparte candidato con otro. |
| RN-04 | Candidatos: prioridad técnica de vínculo 0 (dentro del intervalo), 1 (proximidad hasta 120 s después del fin o antes del inicio el mismo día), 2 (mismo día), 3 (anterior elegible de otro día). Orden por nivel, distancia, inicio descendente e ID descendente. No confundir este nivel numérico con `Prioridad` del ticket. |
| RN-05 | Día efectivo automático = fecha de inicio; manual conserva día del candidato si nivel 0/1 único o nivel 3 con todos los candidatos de ese nivel en el mismo día; en otro caso fecha del manual. Sin división a medianoche. |
| RN-06 | Alcance automático por `Nombre_Resolutor`; manual por `work_by_first_name` + `work_by_last_name`. N1 solo con historial BD anterior a fecha del evento, evaluado sin filtros de rango/proyecto/prioridad. |
| RN-07 | Tickets con prefijos `100-`, `300-`, `500-`; cada `Ticket_ID` es independiente. No JOIN a padres consolidados. |
| RN-08 | Proyecto efectivo manual: candidato, proyecto manual o Sin especificar. Automático: proyecto original normalizado o Sin especificar. |
| RN-09 | Normalización de nombres y alias/padrón de 28 al final de la conciliación antes de agregaciones; no ampliar alcance por datos descriptivos. |
| RN-10 | Rango desde inclusivo, hasta + 1 día exclusivo; intersección con mes y semana cuando apliquen. Semillas por fecha recuperan historia de tickets candidatos completa. |
| RN-11 | Sumar tiempo por evento efectivo, incluso solapamientos; no deduplicar por Ticket_ID ni recortar horas. |
| RN-12 | La base efectiva común alimenta opciones, resumen, volumen, dimensiones y, en la nueva versión, el explorador propuesto. |
| RN-13 | Tickets y resolutores distintos globales no se reconstruyen sumando conteos de categorías/meses. |

Limitaciones conocidas: vínculos temporales inferidos, no FK de regularización oficial; un cambio de alias antes de conciliar puede impedir asociación aunque el padrón homologue al final. Un día puede superar 24 horas por solapamientos, cruce de medianoche y manuales sin intervalo. No corregir tales casos artificialmente en esta ampliación.

### 4.2. Nuevas reglas propuestas (sujetas a evidencia SQL)

| Código | Regla propuesta |
|---|---|
| RN-14 | Prioridad automática = `Prioridad` del `Report_Time_ID` que permanece efectivo. Conservar valor crudo para detalle; normalizar espacios y nulos en la clave de filtro. |
| RN-15 | Manual vinculado = prioridad del candidato elegido `IdCandidato` de la regularización vigente, aun si el candidato está fuera del rango. Si su prioridad es nula/vacía, clasificar Sin especificar. |
| RN-16 | Manual sin candidato = Sin especificar inicialmente. Evaluar cuántos casos podrían recuperarse con prioridad histórica inequívoca del mismo Ticket_ID, sin autor/proyecto arbitrario ni prioridad futura. No activar un fallback hasta validar evidencia y acordar regla. Nunca escoger TOP 1 por ticket sin criterio de negocio. |
| RN-17 | Aplicar prioridad **después** de construir vínculos y base efectiva, igual que el filtro de proyecto/padrón. No restringir historial, semillas, candidatos o `#cv_oc_bd` por prioridad. |
| RN-18 | Cada evento efectivo debe pertenecer a una única prioridad efectiva (incluido Sin especificar). Selección Todas conserva exactamente eventos y segundos de la versión anterior, incluyendo manuales sin prioridad. Un ticket con varias prioridades puede aparecer en más de una categoría; suma de tickets distintos por prioridad no necesariamente iguala el total único global. |
| RN-19 | Enriquecer usando `Report_Time_ID` del automático efectivo o `IdCandidato` del manual, no JOIN directo 1:N por Ticket_ID. No multiplicar filas por metadatos ni convertir valores de referencia en tiempos efectivos. |
| RN-20 | El explorador propuesto aplica los filtros globales y `periodo` sobre la misma base efectiva, sin heredar semana/búsqueda/página de una matriz. El filtro local `ticket_id` se aplica después de conciliar. El total de la tabla cuenta eventos; exponer también tickets distintos y suma de segundos efectivos de todo el conjunto filtrado. |

**Ejemplo sintético:** una acción de 12 h con prioridad A se regulariza a 4 h. El conjunto Todas debe sumar 4 h; A suma 4 h; B no recupera las 12 h aunque otra acción del ticket sea B. Si el manual es autónomo y no tiene evidencia de prioridad, suma en Todas y Sin especificar. Esto no cambia la elección del candidato ni el día efectivo.

### 4.3. Diagnósticos requeridos antes de implementar

1. Verificar columnas y tipos reales de ambas tablas con `sys.columns`/`sys.types`; confirmar si el esquema manual sigue sin prioridad. Verificar índices relevantes y colaciones.
2. Inventariar prioridades crudas y normalizadas (nulos, vacíos, variantes), por tipo, grupo y período; detectar tickets con más de una prioridad histórica. No asumir etiquetas de Incidentes Consolidados.
3. Ejecutar el motor vigente para obtener eventos efectivos e identificar manuales vinculados/no vinculados, candidatos con prioridad ausente y manuales sin candidato con prioridad histórica única/múltiple/ausente. Cuantificar registros, tickets y segundos. Conservar historial completo de candidatos, incluidas regularizaciones tardías.
4. Construir una proyección diagnóstica de prioridad efectiva sin alterar la conciliación; validar comparación por `(Fuente, Evento_ID)`, conteos y segundos, también por día/proyecto/resolutor. Contrastar Todas vs suma por categorías, incluida Sin especificar. Confirmar que el filtro no reintroduce eventos sustituidos.
5. Evaluar granularidad del explorador y cobertura de los 21 campos; comprobar que JOIN por PK produce como máximo una fila por evento, que los manuales autónomos no desaparecen, y que las horas originales no se suman junto con las efectivas. Comparar paginación estable y rendimiento.

**Consultas iniciales ilustrativas (solo lectura, no ejecutadas):**

```sql
SELECT c.name, t.name AS tipo, c.max_length, c.is_nullable
FROM sys.columns c JOIN sys.types t ON t.user_type_id = c.user_type_id
WHERE c.object_id = OBJECT_ID(N'dbo.tickets_manual_updates')
ORDER BY c.column_id;

SELECT COALESCE(NULLIF(LTRIM(RTRIM(Prioridad)), N''), N'Sin especificar') AS Prioridad,
       COUNT_BIG(*) AS Acciones, COUNT(DISTINCT Ticket_ID) AS Tickets
FROM dbo.tickets_report_times
GROUP BY COALESCE(NULLIF(LTRIM(RTRIM(Prioridad)), N''), N'Sin especificar');
```

La segunda consulta solo inventaría valores crudos de origen, no reproduce los KPI de ocupabilidad. El script completo de fase 1 deberá reutilizar el SQL vigente y no será un simple filtro directo a Report Times. La fase backend queda condicionada a los resultados SQL y definición final del tratamiento manual y del explorador.

## 5. Contratos HTTP

**Prefijo existente:** `/tickets-report-times/ocupabilidad` (GET). Frontend usa `api/tickets-report-times/ocupabilidad` mediante proxy existente. No alterar las rutas históricas fuera de ese prefijo.

| Ruta relativa al prefijo | Estado actual | Extensión propuesta |
|---|---|---|
| `/filters-ocupabilidad` | Existente; opciones de rango, proyectos, períodos, semanas y grupo. | Añadir `prioridades: list[str]` sin duplicar proyectos ni cambiar fechas/opciones existentes. |
| `/kpis-ocupabilidad` | Existente | Aplicar prioridad. |
| `/volumen-mensual` | Existente | Aplicar prioridad y seguir ignorando solo `periodo`. |
| `/ocupabilidad-resolutores` | Existente | Aplicar prioridad y mantener matriz. |
| `/ocupabilidad-resolutores-grafico` | Existente | Aplicar prioridad. |
| `/ocupabilidad-proyectos` | Existente | Aplicar prioridad y mantener matriz. |
| `/ocupabilidad-proyectos-grafico` | Existente | Aplicar prioridad. |
| `/tickets` | **Nuevo propuesto** | Explorador paginado de eventos efectivos. |

Transversales: `desde`, `hasta`, `grupo_resolutor` literal BD, `proyectos` repetido, `todos_proyectos`, `periodo`, nuevo `prioridad` opcional (cadena normalizada, máximo 30 caracteres; ausente/vacía sin filtro). Para Sin especificar usar representación explícita acordada tras diagnóstico, evitando colisión con valor literal de fuente. Validar longitud y tipo, normalizar consistentemente; no interpolar entradas SQL. Para valor no presente, respuesta vacía coherente, no quitar el filtro. Errores de parámetros inválidos 422. Mantener límites de fechas 1900–2099 y proyectos hasta 200.

Matrices: `granularidad=semanal|mensual`, `semana_desde` lunes ISO, `pagina` >=1, `tamano` 1–100, `buscar` <=300. Gráficos: `limite` opcional 1–1000. Explorador propuesto: mismos filtros transversales, `ticket_id` exacto opcional <=20, `pagina` >=1 (1 por defecto), `tamano` 1–100 (25 por defecto). No hereda los parámetros locales de matrices. Orden fijo determinista propuesto `Dia_Efectivo DESC, Fuente ASC, Evento_ID DESC` (o alternativa con fecha de evento validada), paginar en SQL antes de transportar descripciones largas. COUNT y resumen sobre conjunto completo, incluso si página vacía; cada página usa el mismo filtro y clave estable. No confundir `total` de eventos con tickets distintos.

### 5.1. Respuesta de matrices existente

`TicketsOcupabilidadTablaOut`: `granularidad`, `semana_desde`, `columnas`, `items` (`nombre`, `valores`, `segundos`, `horas_totales`, `segundos_totales`), `totales_columnas`, `segundos_columnas`, `horas_total_filtrado`, `segundos_total_filtrado`, `total_entidades`, `pagina`, `tamano`, `total_paginas`. Mantener contrato.

### 5.2. Contrato propuesto para explorador

`TicketsOcupabilidadExploradorOut` (nombre propuesto): `items` (21 campos originales y metadatos de RN-19/20 definidos en 3.6), `total` (eventos), `tickets_distintos`, `segundos_total_filtrado`, `horas_total_filtrado`, `pagina`, `tamano`, `total_paginas`. Tipos de metadatos originales según DDL; permitir `null` si no hay fila automática de referencia. `Evento_ID` y `Fuente` identifican la fila, `Report_Time_ID` puede ser nulo. Mantener precisión y serialización de IDs BIGINT (revisar rango seguro JS; si necesario identificador string en contrato nuevo). Fechas en ISO, sin inventar zona horaria de los DATETIME2. `Horas_Efectivas` deriva de segundos, no del campo original. `Descripcion` NVARCHAR(MAX) se devuelve para la página, no para toda la población. Si se reutiliza un hijo que exige `tickets`, adaptar explícitamente sin romper los contratos existentes.

Ejemplo sintético de sobre de respuesta (sin filas, para ilustrar estado vacío):

```json
{
  "items": [],
  "total": 0,
  "tickets_distintos": 0,
  "segundos_total_filtrado": 0,
  "horas_total_filtrado": 0,
  "pagina": 1,
  "tamano": 25,
  "total_paginas": 0
}
```

Estos nombres nuevos son propuesta de diseño y se cerrarán en fase 1/2. No hay endpoint implementado ni salida real del nuevo explorador.

## 6. Componentes Angular

Rutas reales vigentes: `fronted-tickets/src/app/components/pages/ocupability/` y `fronted-tickets/src/app/components/charts/Ocupability/` (no `Consolidated/Ocupability`). Padre `Ocupability` (`app-ocupability`), registrado con NgModule. Conservar sus recursos de carga, cancelación de suscripciones, estados independientes, `aplicados`, `consultaResolutor`, `consultaProyecto`, `actualizarSemanas()`, `cargarDetalle()`, exportación PNG y pantalla completa.

### 6.1. Fase 3 — modelo, servicio y padre

| Ruta bajo `fronted-tickets/src/app/` | Cambio propuesto |
|---|---|
| `models/tickets-report-times.ts` | Extender `TicketsOcupabilidadFiltros` con prioridad, `TicketsOcupabilidadFiltrosOut` con catálogo; interfaces nuevas de explorador y consulta. No cambiar modelos históricos. |
| `services/tickets-report-times.service.ts` | Añadir prioridad en `parametrosOcupabilidad()`; `parametrosTablaOcupabilidad()` y todas las consultas actuales la heredan. Nuevo método para explorador. Mantener `construirParametros()` histórico y eliminación de `periodo` solo para volumen. |
| `components/pages/ocupability/ocupability.ts` | Estado de selección editable y aplicada de prioridad, reinicio en carga/limpieza, integración de recurso explorador, página/búsqueda local, cancelar solicitudes obsoletas, reintento, conservar snapshot de exportación. |
| `components/pages/ocupability/ocupability.html` | Selector de prioridad Material en filtros, sección nueva bajo proyecto y enlace interno, bindings de explorador. Mantener estructura actual (matrices preceden a sus gráficos). |
| `components/pages/ocupability/ocupability.css` | Adaptación puntual de grilla, skeleton y explorador si necesaria. Reusar clases/tokens existentes. |

### 6.2. Fase 4 — hijos

Se propone nuevo componente dedicado `components/charts/Ocupability/ocupability-ticket-explorer/` (`.ts`, `.html`, `.css`, pruebas según convención). Selector propuesto `app-ocupability-ticket-explorer`. Reusar diseño y patrones de `components/charts/ticket-explorer-table/` sin acoplar identidad de una intervención a Ticket_ID. El componente compartido de referencia utiliza `Ticket_ID` para recuperar/alternar el detalle y su unión `TipoDashboardTickets` no incluye ocupabilidad; extenderlo sin adaptación podría abrir una intervención equivocada cuando el mismo ticket se repite. Un componente dedicado evita regresiones en seis dashboards consumidores. Si se elige reutilizar el compartido en implementación, deberá parametrizar identidad, columnas y comportamiento sin cambiar otros módulos y probar regresiones. Esta elección es recomendación, no requerimiento del usuario.

Registrar nuevo componente en `fronted-tickets/src/app/app-module.ts` una vez revisada su versión actual. No se necesita nueva ruta de navegación del dashboard ni tocar `app-routing-module.ts` para una sección interna. Verificar `material/material-module.ts` si faltara alguna importación real.

| Hijo existente | Impacto previsto |
|---|---|
| `ocupability-monthly-summary-chart` | Sin cambio de fórmula; recibe volumen filtrado. |
| `ocupability-resolver-chart` | Sin cambio de fórmula; recibe series filtradas. |
| `ocupability-project-chart` | Sin cambio de fórmula; recibe series filtradas. |
| `ocupability-resolver-table` | Mantener semanal/50, búsqueda y paginador; datos/filtros actualizados desde padre. |
| `ocupability-project-table` | Mantener mensual/25 y filtros locales. |
| `ocupability-report` | Añadir metadato de prioridad en plantilla, preservar exportación, colores, geometría y ausencia de KPI visibles; verificar pruebas utils. |
| `ocupability.utils.ts` | Reutilizar calendario, nombres y formato. Solo cambiar si una necesidad demostrada lo exige. |

El padre solicita datos y coordina; el hijo explorador renderiza y emite eventos, no duplica consultas HTTP ni realiza sumas de tiempos originales. No cambiar los cinco hijos analíticos por el mero hecho de añadir prioridad; comprobar su reacción a entradas nuevas y corregir solo regresiones concretas. Las opciones de búsqueda local de gráficos deben derivarse de los datos que reciben, no quedar obsoletas.

## 7. Componentes / capas backend

Rutas bajo `Gestión_tickets/app/`:

| Archivo existente | Cambio propuesto |
|---|---|
| `repositories/tickets_ocupabilidad_sql.py` | Extender metadatos de la base efectiva y proyección de prioridad en `_preparar()` / `_base_personal()` preservando vínculos; `construir_consulta()` y `consultar()` incorporan filtros y detalle paginado. Mantener índices temporales, `NOCOUNT` y limpieza en misma sesión. La prioridad técnica de `#cv_oc_pairs` conserva su significado. |
| `repositories/tickets_report_times_repository.py` | Adaptar funciones de opciones/consultas de Ocupabilidad y añadir wrapper de explorador. No reutilizar `_base_informes` ni cambiar explorador histórico. |
| `services/tickets_report_times_service.py` | `obtener_opciones_ocupabilidad()` añade catálogo; evitar duplicar proyectos si SQL devuelve combinaciones proyecto/prioridad; preservar `_ocup_rango_datos`, calendarios, cálculo Decimal y matriz. Nuevo servicio de explorador. |
| `controllers/tickets_report_times_controller.py` | Extender `_filtros_ocupabilidad()` y añadir GET nuevo dentro del prefijo existente; conservar `_filtros_dashboard()` histórico. Validar parámetros y mantener 422. |
| `schemas/tickets_report_times_schema.py` | Extender `TicketsOcupabilidadFiltros` / `TicketsOcupabilidadFiltrosOut`; schemas separados para explorador, tipos/nulos alineados con DDL. |
| `models/tickets_report_times_model.py` | Reutilizar, ya contiene campos solicitados. Sin cambios previstos. |
| `models/tickets_manual_updates.py` | Inspeccionar esquema real/modelo para confirmar presencia/ausencia de prioridad; sin migración prevista. |
| `services/consolidated_dashboard_cache.py`, `core/cache_keys.py`, `core/cache_dependencies.py` | Revisar alcance e invalidación del caché `tickets_ocupabilidad` antes de implementar. No asumir que la normalización incluye el nuevo campo. |

**Rendimiento y caché:** las agregaciones actuales cachean resultados por filtros y dimensión (`cached_consolidated_read`, `dimension_agregada`). La prioridad debe formar parte de la clave canónica, incluidas las consultas del PNG; Todas debe ser equivalente a filtro ausente. Invalidar al cambiar versión de contrato y ante importaciones de ambas fuentes conforme a dependencias vigentes, verificando configuración real. El nuevo catálogo no debe devolver respuestas antiguas sin `prioridades`. Explorador propuesto sin caché de páginas/descripciones inicialmente por cardinalidad, tamaño y privacidad. Evitar descargar todas las filas al servicio; contar/resumir y paginar en SQL en una misma base materializada por solicitud. Enriquecer los campos extensos solo de la página. Medir con y sin caché, rangos semana/mes/año, prioridades comunes y raras, páginas profundas; no prometer tiempos antes de pruebas. Mantener parámetros SQL enlazados y autorización existente; revisar acceso al nuevo endpoint y al detalle descriptivo, no registrar descripciones completas en logs.

## 8. Diseño y experiencia de usuario

Paleta CANVIA: naranja `#FF620F`, verde `#16835B`, fondo `#F7F9FB`, blanco `#FFFFFF`, texto `#101828`, secundario `#667085`, borde `#E5E9EE`. Conservar estilos Aurora y compatibilidad con tema vigente, Angular Material, contraste, navegación teclado, formatos es-PE, scroll de tabla y pantalla completa. No incorporar cambios globales de estilos ni alterar diseño del PNG por añadir el filtro.

Orden actual + ampliación:

1. Cabecera y navegación interna; botón Descargar reporte.
2. Filtros globales (Desde, Hasta, Grupo Resolutor, Prioridad, Proyectos, Limpiar/Aplicar; disposición responsive).
3. Cinco KPI.
4. Resumen Ejecutivo Mensual.
5. Reporte por Resolutor y gráfico Horas Ocupabilidad por Resolutor.
6. Reporte por Proyecto y gráfico Horas de Ocupabilidad por Proyecto y Mes.
7. **Explorador de Tickets** (nuevo).
8. Nota metodológica final.

Mostrar total de eventos y tickets distintos con etiquetas claras, fila única por evento, identificación de origen automática/manual, horas efectivas y datos originales de referencia, sin confundir nulos con cero. En detalle, preservar saltos de línea y textos largos sin `innerHTML` inseguro. La semaforización de prioridad del ticket (si se adopta la referencia visual) debe distinguirse de los colores de horas del PNG. No hardcodear categorías ni niveles no comprobados.

## 9. Criterios de aceptación y pruebas

### 9.1. SQL y backend (pendientes de ampliación)

- [ ] Verificar DDL y distribución real de prioridades, incluyendo nulos, cambios y casos manuales.
- [ ] Cerrar RN-14–20 con resultados de fase 1; documentar regla elegida para manual sin candidato y granularidad del explorador.
- [ ] Todas o prioridad ausente reproduce los mismos eventos efectivos y segundos de Fase 2.3 bajo filtros equivalentes (misma instantánea de datos).
- [ ] Suma de segundos/eventos de prioridades exclusivas, incluyendo Sin especificar, coincide con Todas; no exigir aditividad de tickets distintos ni resolutores.
- [ ] Un automático sustituido nunca reaparece por filtrar prioridad; manual asociado fuera de rango conserva candidato/día, manual sin candidato permanece en Todas.
- [ ] Las 21 columnas se devuelven con tipos y nulos correctos y origen trazable; no hay duplicación por JOIN; detalle de varios eventos del mismo ticket es inequívoco.
- [ ] El nuevo endpoint, sin filtro local, concilia tickets/segundos/acciones con los agregados del mismo rango global y mes activo; comparar búsqueda local por separado. Para tabla semanal comparar el mismo intervalo y no mezclar alcance local con global.
- [ ] Los seis endpoints analíticos existentes aplican prioridad, conservan esquemas y lógica de `periodo`; catálogo contiene valores reales. Prioridad inválida por longitud da 422; no existente devuelve vacío.
- [ ] Paginación SQL estable (1/25/50/100, última página y sin resultados); total y segundos globales se mantienen al cambiar página; buscar Ticket ID no modifica los otros endpoints.
- [ ] Los 55 tests históricos siguen pasando; agregar casos de prioridad, nulos, cambios en ticket, manuales, compatibilidad y explorador. Ejecutar también pruebas de caché pertinentes y asegurar claves diferenciadas. Probar rendimiento e invalidación tras importaciones en entorno autorizado.

### 9.2. Frontend y reportes (pendientes de ampliación)

- [ ] El selector aparece con opciones del backend y Todas inicial; Aplicar propaga prioridad al servicio, Limpiar restaura, cambios de mes/semana conservan filtro. Sin recargas por cambio no aplicado.
- [ ] KPI, resumen histórico, gráficos y matrices reciben los datos filtrados; cero datos maneja skeleton/error/vacío; los cinco KPI y fórmulas se conservan.
- [ ] Explorador aparece debajo del último gráfico, muestra campos solicitados y trazabilidad, búsqueda/paginación funcionan por SQL, panel abre el evento correcto aunque Ticket_ID se repita, fullscreen y diseño responsive correctos.
- [ ] Tabla de resolutores sigue semanal/50, proyectos mensual/25; cambios de tamaño reflejan petición y respuesta, sin regresión de selectores.
- [ ] PNG muestra prioridad aplicada y la matriz completa de resolutores con filtros locales; sigue sin KPI visibles; no incorpora explorador; preserva semaforización y control de snapshot.
- [ ] Ejecutar `ng build`, pruebas unitarias/HTTP y revisión visual en Angular; no afirmar compilación/prueba real sin salida. Verificar Report Times histórico e Incidentes Consolidados sin regresiones.

Prueba histórica de regresión de backend (desde `Gestión_tickets`, ejecutada previamente por el usuario, repetir después de modificar):

```powershell
py -m pytest test/test_ocupabilidad_fase23.py test/test_ocupabilidad_fase22.py test/test_ocupabilidad_regularizaciones.py test/test_tickets_ocupabilidad.py -q
```

Añadir pruebas nuevas con nombres a definir en fase 2. La estructura actual contiene `test_consolidated_dashboard_cache.py`, `test_dashboard_cache.py`, `test_explorador_informes_mensuales.py` y `test_report_times_matrices_completas.py`, útiles para verificar compatibilidad. No se ha ejecutado SQL/API/Angular de la nueva ampliación al redactar este PRD.

## 10. Secuencia de trabajo y cierre

| Paso | Entrega | Estado |
|---|---|---|
| 0 | Revisión de fuentes, rama propuesta y actualización de este PRD. | Documentado; diseño de nuevas reglas propuesto. |
| 1 | Script de diagnóstico SQL Server de solo lectura, inventario de prioridades, conciliación por evento y definición final de RN-14–20. | Pendiente. |
| 2 | Cambios de repositorio, servicio, schema y controller; nuevo endpoint y prioridad en los existentes. Pruebas SQL/HTTP/pytest y caché. | Pendiente de fase 1. |
| 3 | Modelo y servicio Angular, padre TS/HTML/CSS, integración de nuevo estado y contratos. | Pendiente de fase 2. |
| 4 | Nuevo hijo explorador, registro NgModule, ajuste mínimo del reporte y verificación de los demás hijos. | Pendiente de fase 3; compilar al integrar padre e hijo. |
| 5 | Pruebas integrales y documentación; actualizar `docs/API_CONTRACT.md`, `docs/ARCHITECTURE.md`, `docs/TEST_PLAN.md`, `docs/PROJECT_STATE.md` e índice solo según implementación real. | Pendiente. |

**Preguntas a resolver por evidencia:** ¿qué valores de prioridad existen realmente?, ¿qué proporción de manuales no tiene candidato o tiene candidato sin prioridad?, ¿existen prioridades cambiantes por ticket?, ¿se acepta la vista efectiva con campos originales de referencia o se requiere una vista exclusivamente original diferenciada?, ¿el caché actual incluye automáticamente `prioridad` y se invalida con ambas importaciones? No inferir estas respuestas de Incidentes Consolidados.

**Fuentes:** PRD 10 v0.1 suministrado; backend y frontend actuales de Ocupabilidad; estructura de repositorio; backend/frontend y explorador referencial de Incidentes Consolidados; DDL de `dbo.tickets_report_times` del 15/12/2026; DDL anterior de `dbo.tickets_manual_updates` compartida el 04/12/2026 (esquema actual por verificar); pruebas y diagnóstico histórico de este módulo en el chat. No se dispone de ejecución nueva de SQL Server, contenido actualizado del modelo manual ni implementación completa de las capas de caché/AppModule en los cinco adjuntos de esta ampliación.
