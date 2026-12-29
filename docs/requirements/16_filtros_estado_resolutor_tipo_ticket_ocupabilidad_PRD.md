# PRD 16 — Filtros de Estado, Resolutor y Tipo de ticket en Ocupabilidad

| Control | Valor |
|---|---|
| Proyecto | CANVIA — Gestión de Tickets |
| Módulo | Ocupabilidad |
| Fecha | 29/12/2026 |
| Versión | 1.0 — pendiente de aprobación |
| Rama objetivo | feat/filtros-ocupabilidad-explorador |
| Base objetivo | main actualizado, preservando los cambios locales |
| Complejidad | Alta — conciliación SQL, API, caché y frontend |
| Fase actual | 0 — análisis técnico y PRD; no implementación |
| Ubicación propuesta | docs/requirements/16_filtros_estado_resolutor_tipo_ticket_ocupabilidad_PRD.md |

## 1. Resumen ejecutivo

Incorporar tres filtros a Ocupabilidad, sin modificar su motor de cálculo y sin revertir las funcionalidades o ajustes visuales aprobados.

1. **Estado:** selección múltiple global, con catálogo de SQL Server mediante el endpoint de filtros existente. Afecta todos los resultados efectivos del módulo y las acciones originales del explorador general.
2. **Resolutor:** búsqueda parcial de la identidad normalizada del especialista, sobre todas las acciones del explorador general, antes de agrupar y paginar.
3. **Tipo de ticket:** selección de un tipo real disponible en SQL Server, también antes de agrupar y paginar en el explorador general.

El buscador por Ticket ID se conserva. Los tres criterios del explorador pueden combinarse entre sí y con filtros globales. Los dos nuevos filtros exclusivos del explorador no afectarán KPIs globales, gráficos, matrices, drilldown de la matriz ni PNG. Los resultados, totales y detalle del explorador pertenecerán al mismo conjunto de acciones filtradas, no solo a la página actual.

### 1.1 Decisiones aprobadas por el usuario (29/12/2026)

| ID | Decisión |
|---|---|
| D01 | Alternativa A: filtrar las acciones del especialista antes de agrupar los tickets; no sumar acciones de otros especialistas que no coincidan. |
| D02 | Conciliar tiempos automáticos y manuales antes de aplicar Estado. |
| D03 | Estado automático = Report Times; manual autónomo = Manual Updates; regularizado = Report Times de referencia, con fallback a Manual Updates si aquel es nulo. |
| D04 | Estados nulos o vacíos se muestran como «Sin especificar». |
| D05 | Estado global; Resolutor y Tipo de ticket exclusivos del explorador general. |
| D06 | Explorador general usa Report Times original, sin regularizaciones. |
| D07 | Cinco fases 0–4, aprobación previa al avance y ZIP con solo archivos nuevos/modificados, completos y con sus rutas originales. |
| D08 | Conservar lógica, cálculos, regularizaciones, diseño vigente y contratos sin filtros nuevos. |

Las especificaciones adicionales de normalización, límites, implementación, pruebas y UX descritas a continuación se presentan para aprobación como parte de este PRD; no se han implementado.

## 2. Evidencia y estado actual

### 2.1 Fuentes revisadas

- Texto pegado(20261229-152000).txt: 15 archivos actuales (7 backend, 8 frontend).
- Texto pegado(20261229-152937).txt: 24 archivos complementarios (8 backend y 16 frontend, incluyendo cuatro scripts CJS y una prueba TypeScript). Contiene modelos ORM, caché, componente drilldown, reporte PNG y tabla de resolutores.
- Texto pegado (2)(20261229-152947).txt: árbol vigente del proyecto, directorios de pruebas y estructura docs/requirements/ con PRD 01–15.
- Decisiones aprobadas en la conversación del 29/12/2026.

En total, 39 archivos fuente y de prueba fueron aportados en los dos exportes de código. El árbol confirma el nombre del modelo manual: Gestión_tickets/app/models/tickets_manual_updates.py. Se identificaron las pruebas backend por sus rutas en el árbol, pero no se recibió su contenido.

**Limitación:** los adjuntos actuales no contienen la salida de Git; el segundo adjunto corresponde al árbol. No se cuenta con un checkout completo del repositorio ni una sesión SQL Server para esta fase. No se verificaron SHA/base, divergencias, cambios locales, Swagger, compilación ni datos reales. La revisión Git queda pendiente antes de la Fase 1.

### 2.2 Hallazgos comprobados en el código

| Área | Situación actual | Impacto |
|---|---|---|
| Filtros globales | _filtros_ocupabilidad y TicketsOcupabilidadFiltros incluyen fechas, grupo, periodo, proyectos y prioridad. | Extender solo el contrato de Ocupabilidad. |
| Motor efectivo | tickets_ocupabilidad_sql.py contiene _preparar(), _base_personal(), construir_consulta(), consultar(). Prioridad se aplica tras conciliación. | Añadir Estado después de conciliación. |
| Drilldown | Reutiliza _preparar() y _base_personal(); proyecta COALESCE(r.Estado,m.Estado). | Compartir Estado efectivo para filtrar y presentar. |
| Explorador original | tickets_ocupabilidad_explorador_sql.py usa Report Times, padrón y reglas BD/N1; agrupa por Ticket_ID y pagina en SQL. | Añadir filtros de acción a Base. |
| Resolutor múltiple | Nombre_Resolutor agregado es NULL cuando intervienen varios; Total_Resolutores cuenta identidades canónicas. | Buscar las acciones, no el campo agregado. |
| Frontend actual | actualizarFilasLocales() filtra datos.items; tiposTicket se extrae de la página visible; contador «coincidencias en esta página». | Sustituirlos por resultados/contadores del backend y catálogo. |
| Padre Angular | aplicados contiene filtros globales; consultaExplorador contiene página, tamaño, Ticket ID. cambiarConsultaExplorador() reconstruye consulta. abrirDetalleExplorador() pasa hoy solo filtros globales. | Separar ámbitos y propagar snapshot local al detalle. |
| PNG | descargarReporteOcupabilidad() obtiene matriz completa independiente de la página, copia proyectos y proyecta metadata de prioridad/proyectos. | Copiar estados, obtener matriz filtrada y mostrar Estado en metadata existente. |
| Caché | cached_consolidated_read() usa filtros.model_dump(mode='python') y params; cache_keys._freeze preserva orden de listas. | Canonizar Estados para evitar claves incompatibles/redundantes. |
| Invalidación | SOURCE_DEPENDENCIES conecta ambas fuentes con tickets_ocupabilidad; mecanismos de coherencia de escrituras/versiones ya existen. | Preservarlos y probar las variantes nuevas. |
| Pruebas | validar-ocupability-explorador-diseno.cjs exige hoy filtrado local, cero emisiones HTTP y aserciones de plantillas anteriores. | Actualizar las aserciones incompatibles con la funcionalidad aprobada; preservar las restantes. |

## 3. Alcance y exclusiones

**Incluido:** catálogo SQL; filtro global Estado múltiple con limpieza; criterios de Resolutor, Tipo y Ticket ID combinables en el explorador; totales y detalle coherentes; propagación de Estado a KPIs, gráficos, matrices, drilldown y PNG; caché y pruebas; adaptación mínima de controles al diseño actual.

**Excluido:**

- Cambios de fórmulas, identidad de eventos, reglas de conciliación/sustitución, ventana temporal, ETL, importación, automatizaciones, turnos o asistencia.
- Cambios de padrón, columnas, colores por origen, ancho del modal, KPIs existentes o reglas de jornadas del PNG no solicitados.
- Cambios en Informes Mensuales, N1 CEDSP, Tickets en Paralelo u otros dashboards.
- DDL, índices permanentes, migraciones, escrituras de datos de negocio, cambios de configuración de producción.
- Nuevos endpoints por defecto, nuevas regularizaciones del explorador general, nuevos buscadores en drilldown o PNG.
- Crear rama, commit, push, merge, despliegue o ejecutar cambios de código durante Fase 0.

## 4. Datos y motor existente

### 4.1 Tablas SQL verificadas

| Tabla | Campos relevantes | Finalidad |
|---|---|---|
| dbo.tickets_report_times | Report_Time_ID (PK), Ticket_ID, Ticket_type, Nombre_Resolutor, Grupo_Resolutor, Proyecto, Prioridad, Estado, Action_Start_Date, Action_End_Date, Segundos, Minutos, Horas, Fecha_Creacion | Cada fila representa una acción automática. Fuente única del explorador original. |
| dbo.tickets_manual_updates | Actualizacion_ID (PK), Ticket_ID, Ticket_type, Estado, Grupo_Resolutor, Proyecto, Date_Work_Created, work_time_spent_mins, work_by_first_name, work_by_last_name | Cada fila representa una acción manual. Autor, fecha, estado y duración. |

Los modelos declaran Estado y Ticket_type como Unicode(50). El modelo Report Times especifica schema dbo y las consultas existentes acceden a ambas tablas mediante dbo. No se supone una FK física entre orígenes: la conciliación identifica candidatos por ticket, autor normalizado y evidencia temporal.

### 4.2 Invariantes a preservar

- Desde inclusivo, hasta exclusivo (día siguiente); intersección de mes activo y semana en las operaciones donde aplica. Volumen mensual conserva histórico dentro del rango global sin limitarse al mes activo.
- Grupo BASE DE DATOS Y EBS e incorporación N1 condicionada a actividad BD previa; PERSONAL_ACTIVO y aliases vigentes. No alterar padrón ni ampliar el alcance de grupos.
- _tipo() admite prefijos 100-, 300-, 500-. Mantener esta elegibilidad; el filtro Tipo de ticket usará Ticket_type, no sustituirá el criterio por prefijo.
- Identidades Report_Time_ID y Actualizacion_ID; evento efectivo identificado por Fuente + Evento_ID. Ticket_ID identifica agrupación, no una acción única.
- Automático: COALESCE(r.Segundos,r.Horas*3600) en decimal(28,8). Manual: work_time_spent_mins*60, positivo según motor.
- Preservar _preparar(), ventana de 120 s, decisión de candidato y desempates, fecha efectiva, proyecto efectivo, exclusión del automático sustituido, suma de manuales, historial recuperado y bordes de fechas. No modificar el tratamiento de acciones repetidas ni eliminar registros por similitud de metadata.
- Preservar fórmulas Decimal, precisión, redondeos, campos de respuesta y formatos de duración. No sumar horas previamente redondeadas.
- Prioridad y proyectos conservan su lógica actual. El nuevo Estado no alterará semillas, historia o candidatos.

## 5. Reglas de negocio

### RB01 — Estado efectivo y estado original

| Tipo de evento | Estado bruto elegido |
|---|---|
| AUTOMATICA | Estado de Report Times correspondiente a Evento_ID. |
| MANUAL_AUTONOMA | Estado de Manual Updates correspondiente a Evento_ID. |
| MANUAL_REGULARIZADA | Estado de Report Times correspondiente a IdCandidato; si es NULL, Estado de Manual Updates de la acción. |

Mantener la precedencia de COALESCE(r.Estado,m.Estado) verificada en drilldown. Normalizar el Estado elegido quitando espacios exteriores y convirtiendo NULL, cadena vacía o solo espacios en «Sin especificar». Si el Estado automático de referencia está vacío (no NULL) y el manual informado, se muestra «Sin especificar»: se respeta COALESCE original y la regla aprobada de vacíos. Este caso se probará expresamente en Fase 1.

La expresión normalizada debe ser única y reutilizable en catálogo efectivo, base personal, agregaciones y drilldown; el Estado mostrado por evento es el mismo usado para filtrar. El metadato representativo de un ticket se obtiene de una acción incluida.

El explorador original utiliza únicamente Report Times.Estado normalizado; no usa Manual Updates ni Estado de regularización. Los estados de un mismo ticket pueden variar entre acciones; se filtra por el estado de cada acción, no por el estado más reciente del ticket completo.

### RB02 — Orden de operaciones

~~~mermaid
flowchart TD
 A[Report Times] --> C[Conciliación existente]
 B[Manual Updates] --> C
 C --> D[Eventos efectivos: identidad, día, segundos]
 D --> E[Padrón y metadatos efectivos]
 E --> F[Proyectos, prioridad y Estado]
 F --> G[KPI, volumen y gráficos]
 F --> H[Matrices semanal y mensual]
 F --> I[Drilldown de resolutor y día]
 H --> J[PNG semanal y mensual]
~~~

No aplicar Estado a semillas, automáticos, manuales, pares o decisiones. Si una regularización sustituye a un automático y el Estado efectivo no satisface el filtro, se excluye el evento efectivo; **el automático ya sustituido no reaparece**.

### RB03 — Semántica de Estado global

- Nuevo campo opcional estados: list[str]. Sin parámetro, selección vacía o limpiar = todos los estados.
- IN (OR entre valores de Estado); AND con fechas, prioridad, proyectos y periodo cuando aplique.
- Trim, eliminación de entradas vacías y duplicados; colación CI coherente con SQL. Verificar variantes de mayúsculas, tildes y collation en Fase 1; no modificar collation de la base.
- «Sin especificar» es un valor seleccionable distinto de Todos.
- Límites propuestos: máximo 100 estados y 50 caracteres por valor. Formato o longitud inválida: HTTP 422. Valores válidos sin coincidencias: respuesta vacía, sin lookup de catálogo en cada consulta.
- Canonizar, deduplicar y ordenar estados para claves de caché equivalentes, sin modificar normalizaciones globales ajenas.
- Usar parámetros SQL enlazados; para IN, bindparam(..., expanding=True) o mecanismo equivalente existente.

### RB04 — Catálogo de filtros

El GET /filters-ocupabilidad devuelve las listas aditivas estados y tipos_ticket y conserva claves actuales.

- Estados: unión de los valores de acciones efectivas y originales de la población elegible, con normalización aprobada. Esta unión permite seleccionar estados presentes en cualquiera de las dos vistas. Catálogo inicial sin Estado aplicado, sin paginación; no modificar proyectos, prioridades, fechas, semanas ni periodos actuales al añadirlo.
- Tipos: DISTINCT lógico de Ticket_type en Report Times elegible (no inferir por prefijo, ni hardcodear). Incluir «Sin especificar» si hay nulos/vacíos, como ya hace el filtro local. Valores ordenados y sin duplicados equivalentes. Todos es opción UI, no valor enviado a SQL.
- Catálogo independiente de página, Ticket ID, búsqueda de resolutor y otros filtros locales. No se requieren facetas dinámicas en esta versión. Un valor disponible históricamente sin resultados en la consulta actual da resultado vacío válido.

### RB05 — Resolutor (alternativa A)

Resolver identidad sobre cada acción mediante _nombre(r.Nombre_Resolutor), _personal_cte(), aliases y colación Latin1_General_100_CI_AI existentes. No buscar sobre Nombre_Resolutor agregado, que puede ser NULL, ni sobre «Varios resolutores».

- Búsqueda parcial literal, insensible a mayúsculas y tildes, con espacios y caracteres invisibles normalizados según _nombre. Buscar nombre canónico y aliases explícitos; propuesta: EXISTS sobre aliases de la identidad canónica, para no multiplicar acciones.
- buscar_resolutor ausente/vacío: sin filtro; máximo propuesto 301 caracteres, acorde con identidad canónica. CHARINDEX parametrizado o equivalente literal; % y _ no son comodines.
- Filtrar **acciones**, no solo tickets a los que pertenece el especialista. Agrupar después y obtener los recuentos, duración, fechas y metadato representativo únicamente del conjunto coincidente. No modificar su aritmética.
- Si coincide una identidad, mostrar su nombre; si coinciden varias, conservar «Varios resolutores (n)» calculado sobre el subconjunto.

Ejemplo ilustrativo:

| Acción | Resolutor | Horas |
|---|---|---:|
| A | Nemberk Jara | 1.50 |
| B | Nemberk Jara | 0.50 |
| C | Christian Casas | 2.00 |
| Total sin búsqueda | 2 resolutores / 3 acciones | 4.00 |
| Búsqueda Nember | 1 resolutor / 2 acciones | 2.00 |

Al buscar Nember, el ticket seguirá apareciendo y su detalle mostrará exclusivamente las dos acciones y 2.00 h.

### RB06 — Tipo y Ticket ID

- tipo_ticket es selección única opcional, igualdad con Ticket_type normalizado de la acción; máximo propuesto 50 caracteres. Todos o vacío omite condición; «Sin especificar» identifica tipos nulos/vacíos. No comparar con el tipo del evento representante de un ticket de metadatos variables.
- buscar_ticket conserva substring literal de Ticket_ID, máximo 20 caracteres.
- AND entre buscar_ticket, buscar_resolutor, tipo_ticket y todos los filtros globales.
- Exclusividad de explorador: no enviar estos dos criterios nuevos a las consultas efectivas. No sobrescribir semana, periodo ni la búsqueda de la matriz.

### RB07 — Agrupación, paginación, resumen y detalle

~~~mermaid
flowchart TD
 A[Report Times original] --> B[Alcance histórico BD/N1 y padrón]
 B --> C[Filtros globales y criterios exclusivos sobre acciones]
 C --> D[Agrupar Ticket ID y calcular resumen completo]
 D --> E[Ordenar y paginar SQL]
 E --> F[Tabla Angular]
 C --> G[Detalle del Ticket ID exacto]
~~~

- Conservar orden Ultimo_Inicio DESC, Ticket_ID ASC y representante por Action_Start_Date / Report_Time_ID descendentes, entre acciones filtradas.
- total = resumen.tickets_distintos en todo el conjunto. resumen.intervenciones, resumen.resolutores_distintos, segundos/minutos/horas se calculan antes de paginar. La suma de tiempos de tickets de todas las páginas coincide con resumen; resolutores distintos no son aditivos entre tickets.
- Página 1 al cambiar cualquier criterio global/local, mes activo o tamaño; navegación conserva filtros. Tamaños UI 10/25/50/100 y límite API 100. Si cambios de datos dejan la página fuera de rango, corregir cliente a página válida sin mostrar resultados viejos; preservar API compatible.
- Sin coincidencias: items [], total 0, total_paginas 0, resumen en cero; sin mensaje «coincidencias en esta página».
- GET /tickets/{ticket_id}/intervenciones recibe estados, buscar_resolutor y tipo_ticket aplicados en la lista, además de filtros existentes. No requiere búsqueda parcial de ID ni paginar las acciones: el path identifica el ticket exacto visible.
- Las acciones, resolutores y tiempo del detalle coinciden con la fila agrupada bajo el mismo snapshot de datos. Si hay importación concurrente, distinguir cambio de datos de defecto lógico; conservar recarga/cancelación.
- Drilldown semanal conserva día, semana, resolutor fijo y su búsqueda Ticket ID. segundos_celda equivale a la celda con Estados aplicados, sin la búsqueda interna. resumen.segundos_totales sí incluye búsqueda interna. Acciones anidadas suman el tiempo de cada ticket.

### RB08 — Reportes PNG y diseño existente

- Exportar matriz completa con el snapshot de filtros globales, granularidad y semana/mes; no depender del buscador de matriz ni filtros del explorador. Clonar arrays de Estado/proyectos, invalidar exportaciones obsoletas con el mecanismo existente. Conservar descarga, filename, validación de matriz y límites.
- Mostrar Estado seleccionado o «Todos los estados» dentro del bloque actual de metadata PNG, sin rediseñar; wrapping únicamente si necesario.
- Preservar prepararTablaReporte(), exclusión de Ledy Fonseca Bustamante solo en PNG y recálculo de totales desde segundos; jornadas diferenciadas de Pedro David Rey Valdiviezo y Pedro Tello Rosales. No retirar a Ledy del padrón SQL ni cambiar umbrales. Diferencias PNG/matriz debidas a esa exclusión previa no son error.
- Mantener tabla principal del explorador general de diez columnas y modal de seis columnas/dos KPI. Drilldown: once columnas, Registro de intervenciones primera/última sin repetir, modal de seis columnas, ancho 1100 px, colores originales de Origen, tiempo decimal y HH:mm:ss, sin botón Descripción individual. No incorporar leyendas, modificaciones de color o ajustes estéticos no solicitados.

## 6. Arquitectura e implementación prevista

~~~mermaid
flowchart TD
 P[app-ocupability: filtros globales] --> H[Servicio HTTP]
 E[Explorador: ID, resolutor, tipo] --> Q[Consulta exclusiva]
 Q --> H
 P --> D[Snapshot drilldown y PNG]
 D --> H
 H --> C[Controller y schemas FastAPI]
 C --> V[Service Ocupabilidad]
 V --> R[Repository fachada]
 R --> M[SQL efectivo]
 R --> O[SQL Report Times original]
 R --> I[SQL drilldown efectivo]
 M --> DB[(SQL Server)]
 O --> DB
 I --> DB
 V --> K[Caché agregada existente]
~~~

### 6.1 Backend

1. Schema: estados: list[str] con default_factory=list en TicketsOcupabilidadFiltros, validación/canonización en validator. Añadir estados y tipos_ticket con default vacío a TicketsOcupabilidadFiltrosOut. No añadir los criterios locales al contrato global ni a schemas de otros módulos.
2. Controller: _filtros_ocupabilidad admite query repetida estados, opcional; dos endpoints del explorador reciben buscar_resolutor y tipo_ticket opcionales. Mantener auth, dependencias, validaciones y manejo de errores.
3. SQL efectivo: compartir normalización/proyección del Estado en _base_personal() después de _preparar(). En evento manual, unir por identidad de Actualizacion_ID y la decisión IdCandidato para referencia automática. Joins 1:1 por PK, nunca por Ticket_ID que multiplique filas. Mantener camino histórico sin filtro salvo metadata normalizada y catálogo; evitar joins innecesarios cuando no se usan.
4. Drilldown: reutilizar base personal filtrada y proyectar el Estado efectivo de Base, no otra expresión divergente. Mantener contexto y campos restantes.
5. Explorador: extender construir_consulta_explorador()/consultar_explorador() con flags y parámetros opcionales; aplicar predicados en Base antes de GROUP BY y OFFSET. Catálogo de estados originales y tipos junto al catálogo actual de prioridades. No mover agrupación a Python/frontend.
6. Fachada repository y service: propagar parámetros con defaults al final de firmas para compatibilidad. Unificar catálogos sin alterar rangos existentes. Mantener formatos, precisión, counts, estructura de respuesta y endpoints históricos.
7. Modelos ORM, ETL y caché compartida sin cambios previstos. Si se identifica dependencia adicional, justificar y solicitar aprobación.

### 6.2 Frontend Angular

- Models: estados?: string[] en TicketsOcupabilidadFiltros; nuevos catálogos en output; buscar_resolutor?: string y tipo_ticket?: string en TicketsOcupabilidadConsultaExplorador. Defaults compatibles; conservar todos los demás campos.
- HTTP service: parametrosOcupabilidad() serializa estados repetidos, omite lista vacía. Todas las operaciones del módulo reutilizan este helper. obtenerTicketsOcupabilidad() añade criterios exclusivos; obtenerIntervencionesOcupabilidad() recibe opcionalmente snapshot local para enviar tipo/resolutor. No cambiar construirParametros() de otros dashboards.
- Padre: selección editable y aplicada de Estado, con selector múltiple y limpieza similar a controles existentes. Sin selección inicial = todos. Aplicar/limpiar recarga recursos globales y explorador; conserva comportamiento actual de periodo/semana. consultaExplorador separada, página 1 al cambiar filtros; cambiar solo criterios exclusivos carga únicamente el explorador.
- Hijo: recibir tipos desde catálogo del padre; usar datos.items como fuente autoritativa. Quitar filtrado de página y contador engañoso. Mantener layout compacto y búsqueda por ID. Propuesta: búsqueda parcial de resolutor con debounce 300 ms, distinct y cancelación; tipo emite al cambiar. Sin dobles emisiones al limpiar; no perder una nueva intención si había petición pendiente.
- Gestión de estado: conservar RxJS, cancelación, errores, reintento y prevención de resultados obsoletos. Cerrar detalle previo ante cambio de filtros/página; usar snapshot de consulta aplicada para detalle. Al abrir drilldown y generar PNG copiar arrays de filtros para no mutar datos.
- Dialog de celda: revisar copia de estados en constructor, enviar filtros recibidos a servicio; sin nuevos controles/columnas. Cambios en HTML/CSS solo si imprescindibles.
- Reporte PNG: usar snapshot filtrado, añadir metadata Estado en HTML; CSS solo si hace falta ajuste mínimo de wrapping. Mantener cálculos, estilos y layout existentes.
- Accesibilidad y UX: selector identificado, limpieza visible, teclado, mensajes de carga/vacío/error, modo oscuro legible; no agregar librerías por defecto.

## 7. Contratos API

Prefijo backend verificado /tickets-report-times/ocupabilidad. Angular usa api/tickets-report-times/ocupabilidad mediante su configuración actual. Se mantienen los diez GET; no se requieren nuevos endpoints.

| GET (sufijo) | Parámetros nuevos | Respuesta / criterio |
|---|---|---|
| /filters-ocupabilidad | Ninguno obligatorio | + estados: string[], tipos_ticket: string[]; resto intacto |
| /kpis-ocupabilidad | estados (repetido, opcional) | Resumen efectivo |
| /volumen-mensual | estados | Histórico del rango global, sin limitarse al mes activo |
| /ocupabilidad-resolutores | estados | Matriz semanal/mensual; preserva semana, granularidad, búsqueda y página |
| /ocupabilidad-proyectos | estados | Matriz equivalente por proyecto |
| /ocupabilidad-resolutores-grafico | estados | Series efectivas; límite actual |
| /ocupabilidad-proyectos-grafico | estados | Series efectivas; límite actual |
| /tickets | estados, buscar_resolutor, tipo_ticket | Originales, con buscar_ticket y página/tamaño existentes |
| /tickets/{ticket_id}/intervenciones | estados, buscar_resolutor, tipo_ticket | Acciones originales del mismo conjunto de la fila |
| /drilldown-resolutor | estados | Acciones efectivas del resolutor/día/semana; búsqueda ID y paginación existentes |

Ejemplos ilustrativos, no resultados de API:

~~~http
GET /tickets-report-times/ocupabilidad/kpis-ocupabilidad?desde=2026-12-01&hasta=2026-12-29&todos_proyectos=true&estados=Resolved&estados=Active
GET /tickets-report-times/ocupabilidad/tickets?desde=2026-12-01&hasta=2026-12-29&todos_proyectos=true&estados=Resolved&buscar_ticket=100-&buscar_resolutor=Nember&tipo_ticket=Service%20Request&pagina=1&tamano=25
GET /tickets-report-times/ocupabilidad/tickets/100-385318/intervenciones?desde=2026-12-01&hasta=2026-12-29&todos_proyectos=true&estados=Resolved&buscar_resolutor=Nember&tipo_ticket=Service%20Request
~~~

Estados y tipos de ejemplo sujetos al catálogo real; no se afirma que ese ID coincida. Codificación con HttpParams/cliente HTTP; consulta sin parámetros nuevos mantiene comportamiento y estructura actual, salvo adiciones de catálogo y texto de Estado nulo aprobado.

## 8. Caché, seguridad y rendimiento

### 8.1 Caché

- cached_consolidated_read() usa el modelo serializado y params; cache_keys._freeze conserva orden de secuencias. Canonizar lista de Estados en Ocupabilidad (deduplicada y ordenada, equivalencia SQL verificada). No cambiar _freeze compartido.
- Estados [Active, Resolved] y [Resolved, Active] deben representar la misma clave lógica; distintas de [] y [Resolved]. Preservar filtros existentes, operación, dimensión, granularidad, semana, scope, bind y versiones de fuentes.
- Conservar bypass de prioridad y demás guardas de caché. Con solo Estado, reutilizar caché agregada heredada si las pruebas demuestran aislamiento/coherencia; si no puede verificarse, bypass localizado para estados seleccionados hasta corregirlo, sin cambios generales.
- No introducir caché nueva en catálogo, explorador original, detalle ni drilldown (actualmente directos); no introducir texto libre de resolutor en claves de otros recursos.
- SOURCE_DEPENDENCIES confirma que tickets_report_times y tickets_manual_updates invalidan tickets_ocupabilidad. coherent_cache_key y sql_versions controlan épocas/versiones y bypass mientras hay escritor o auditoría no disponible. Verificar mediante fixtures que cambios confirmados invalidan variantes filtradas; rollback no publica datos incorrectos. Mantener sistema vigente.
- No cambiar TTL, scopes, límites, namespace o versión global. Si el despliegue requiere invalidar datos incompatibles de Ocupabilidad, usar mecanismo localizado y controlado.

### 8.2 Rendimiento y seguridad

- Filtrar y agrupar en SQL, paginar sin cargar todos los registros en Angular, sin N+1 para identificar resolutores.
- Joins de cardinalidad 1:1 por PK; EXISTS para aliases; evitar productos cartesianos. Comprobar no duplicación de Fuente/Evento_ID.
- Fase 1 medir baseline y consultas filtradas en rangos representativos; planes/IO si permisos permiten. Fase 2 medir latencia fría/caliente y documentar ambiente y resultados. No se fija SLA numérico arbitrario sin baseline; degradación relevante debe investigarse antes de ampliar alcance.
- Parametrizar todos los valores, limitar cantidad/longitud, validar 422; no exponer SQL/credenciales en errores. Mantener autenticación/autorización. No introducir DDL ni modificar índices sin aprobación separada.

## 9. Matriz de aplicación

| Recurso | Estado global | Resolutor del explorador | Tipo del explorador |
|---|:---:|:---:|:---:|
| KPIs globales | Sí | No | No |
| Volumen mensual | Sí | No | No |
| Gráficos por resolutor/proyecto | Sí | No | No |
| Matrices semanal/mensual por resolutor/proyecto | Sí | No | No |
| Explorador general de tickets | Sí | Sí | Sí |
| Detalle del explorador general | Sí | Sí | Sí |
| Drilldown de celda y eventos efectivos | Sí | No | No |
| PNG semanal y mensual | Sí | No | No |

El resolutor fijo y búsqueda Ticket ID de drilldown y la búsqueda propia de matrices se mantienen sin cambios funcionales.

## 10. Inventario definitivo previsto (sujeto a validación)

Los archivos con modificación prevista están identificados; no se modificó todavía ninguno. Si un archivo no requiere cambio real será excluido del ZIP.

### 10.1 Fase 2 — Backend (7 archivos previstos)

~~~text
Gestión_tickets/app/
├── controllers/tickets_report_times_controller.py
├── schemas/tickets_report_times_schema.py
├── services/tickets_report_times_service.py
└── repositories/
    ├── tickets_report_times_repository.py
    ├── tickets_ocupabilidad_sql.py
    ├── tickets_ocupabilidad_explorador_sql.py
    └── tickets_ocupabilidad_drilldown_sql.py
~~~

Revisados, sin modificaciones previstas: models/tickets_report_times_model.py, models/tickets_manual_updates.py, services/consolidated_dashboard_cache.py, core/cache.py, core/cache_keys.py, core/cache_dependencies.py, core/cache_coherence.py y core/cache_sql_coherence.py. No alterar otros segmentos de Report Times.

### 10.2 Fase 3 — Frontend (10 archivos previstos)

~~~text
fronted-tickets/src/app/
├── models/tickets-report-times.ts
├── services/tickets-report-times.service.ts
└── components/
    ├── pages/ocupability/
    │   ├── ocupability.ts
    │   ├── ocupability.html
    │   └── ocupability.css
    └── charts/Ocupability/
        ├── ocupability-ticket-explorer/
        │   ├── ocupability-ticket-explorer.ts
        │   ├── ocupability-ticket-explorer.html
        │   └── ocupability-ticket-explorer.css
        ├── ocupability-ticket-explorer-dialog/
        │   └── ocupability-ticket-explorer-dialog.ts
        └── ocupability-report/
            └── ocupability-report.html
~~~

8 archivos principales, copia de estados en dialog y metadata Estado en PNG. CSS del padre/explorador solo si requiere ajuste real para los controles. Revisados sin modificación prevista: ocupability.utils.ts, ocupability-resolver-table.{ts,html,css}, ocupability-ticket-explorer-dialog.{html,css}, ocupability-report.{ts,css}, ocupability-report.utils.ts y su spec. Si surge dependencia adicional, justificar y pedir aprobación. No sobrescribir ajustes locales recientes.

### 10.3 Pruebas y documentación

Pruebas existentes verificadas por árbol (se recibió contenido de cuatro CJS y del spec de reporte; el resto se revisará antes de ejecutar/modificar):

~~~text
Gestión_tickets/test/
├── test_tickets_ocupabilidad.py
├── test_ocupabilidad_coherencia.py
├── test_ocupabilidad_fase22.py
├── test_ocupabilidad_fase23.py
├── test_ocupabilidad_importacion.py
├── test_ocupabilidad_regularizaciones.py
├── test_ocupabilidad_prioridad_explorador.py
├── test_phase14_cache.py
├── test_consolidated_dashboard_cache.py
├── test_cache_coherencia_integral.py
├── test_cache_sql_coherence.py
├── validar_ocupabilidad_backend.sql
├── validar_explorador_ocupabilidad_padron.sql
└── Validar-Ocupabilidad-Prioridad-Explorador.py

fronted-tickets/test/
├── validar-ocupability-explorador-diseno.cjs
├── validar-ocupability-drilldown-celdas.cjs
├── validar-ocupability-drilldown-dialog.cjs
└── validar-ocupabilidad-png-jornadas.cjs
~~~

El antiguo validar-ocupability-drilldown-http.cjs mencionado en conversaciones no aparece en el árbol actualizado. No asumirlo disponible. Actualizar aserciones de la prueba de diseño que exigen filtrado local/no emisión, sustituyéndolas por pruebas de emisiones y resultados backend; corregir aserciones estáticas obsoletas según diseño ya aprobado, no eliminar cobertura. Mantener regresiones de jornadas, precisión, drilldown y conciliación.

Nuevos archivos propuestos para sus fases (no creados).
- Fase 1: Gestión_tickets/test/Validar-Filtros-Ocupabilidad-PRD16.sql (solo lectura; instrucciones y evidencia).
- Fase 2: Gestión_tickets/test/test_ocupabilidad_filtros_prd16.py (contratos, SQL, filtros, caché; reutilizar fixtures existentes cuando proceda).
- Fase 3: fronted-tickets/test/validar-ocupability-filtros-prd16-http.cjs (contrato y aislamiento HTTP); actualizar pruebas CJS existentes cuando corresponda.
- Fase 4: actualizar docs/API_CONTRACT.md, docs/TEST_PLAN.md y docs/PROJECT_STATE.md solo si necesitan reflejar el cambio y tras revisar versiones actuales. No modificar documentos ajenos.

## 11. Fases y puertas de salida

| Fase | Trabajo | Entrega y puerta |
|---|---|---|
| 0 — Análisis y PRD | Revisar contexto, archivos, Git, decisiones, inventario, arquitectura y criterios. | Este PRD. Aprobación expresa y verificación Git antes de Fase 1. Sin código. |
| 1 — SQL Server | Consultas de solo lectura de catálogos, estados de cada origen, alias, regularizaciones, filtros, agrupación y totales; baseline. | ZIP con script SQL únicamente; resultados SQL facilitados por usuario y aprobación antes de Fase 2. |
| 2 — Backend y Swagger | Implementar 7 archivos, pruebas automatizadas, 10 GET, compatibilidad, caché y errores. | ZIP con archivos modificados, pruebas y comandos. Comparar Swagger con SQL. Aprobación antes de Fase 3. |
| 3 — Frontend | Model, service, padre/hijos, selector Estado, filtros remotos, snapshots, PNG y pruebas HTTP/UI. | ZIP solo con cambios. Compilar y validar; aprobación antes de Fase 4. |
| 4 — Pruebas integrales | Filtros, paginación, multi-resolutor, modales, estados, modos claro/oscuro, PNG, caché y regresiones. | ZIP si hay correcciones/docs, evidencias, inventario final y revisión Git. Cierre sujeto a aprobación. |

Cada fase se inicia después de aprobación explícita. ZIP con rutas desde raíz de repositorio, solo archivos nuevos/modificados completos, incluidos scripts de pruebas de esa fase. Reemplazo manual por el usuario, sin instaladores ni secretos, dependencias o temporales. No ampliar alcance ni retroceder cambios manuales.

## 12. Fase 1 — Plan de validación SQL Server (aún no ejecutado)

Plan de solo lectura: SELECT/CTE y, si la ejecución del motor lo requiere, tablas temporales de sesión en tempdb sin alterar tablas de negocio. No ejecutar INSERT/UPDATE/DELETE de negocio, importaciones ni DDL permanente. No usar NOLOCK si compromete consistencia. Medir contra el mismo snapshot/rango de datos y registrar evidencia, fecha/ambiente. En ausencia de acceso, el usuario ejecutará en su SQL autorizado y compartirá resultados.

| Caso | Evidencia requerida |
|---|---|
| S01 | Catálogo: estados de fuentes, efectivos y originales elegibles, nulos/espacios/collation, tipos reales. |
| S02 | Baseline sin filtros nuevos: acciones, tickets, segundos por universo y contexto comparable. |
| S03 | Automático: Estado propio, filtro coincidente y no coincidente. |
| S04 | Manual autónomo: Estado manual, sin referencia; preservar día y segundos. |
| S05 | Regularizado: Estado referencia distinto al manual, candidato y sustitución conservados; no reaparición de automático. |
| S06 | Fallback referencia NULL + manual informado; referencia vacía + manual informado; ambos nulos/vacíos. |
| S07 | A, B y A+B: suma de segundos/acciones; distintos de unión, no suma aritmética si ticket aparece en varios estados. |
| S08 | Estado con proyecto, prioridad, fechas, periodo, límites de semana parcial. |
| S09 | Ticket multiresolutor: buscar una identidad, alias, tildes, mayúsculas; solo acciones coincidentes. |
| S10 | Combinación exacta tipo, ID, resolutor, Estado; tipo sin coincidencias/nulo y metadatos históricos mixtos. |
| S11 | Comparar resumen completo y páginas de varios tamaños; orden estable y representante filtrado. |
| S12 | Identidad y precisión: sin multiplicación por joins; preservar pares/decisiones y segundos por evento. |
| S13 | Comparar matriz semanal vs drilldown del mismo día/resolutor/set Estados, con y sin buscar Ticket ID. |
| S14 | Medir tiempo/filas/plan/IO si permisos permiten, escenarios pequeños y rango grande, versus baseline. |

Si falta un caso natural de estado en los datos, usar fixture aislado (CTE/consulta de solo lectura o prueba unitaria en Fase 2); jamás insertar registros de negocio para probarlo.

## 13. Criterios de aceptación

Todos están pendientes de ejecución; no se han validado funcionalidades nuevas.

| ID | Resultado exigido | Fase |
|---|---|---|
| CA01 | Catálogo estados y tipos_ticket desde población elegible, sin nulos ni duplicados de presentación. | 1–2 |
| CA02 | Sin parámetros nuevos/selección limpia, resultados históricos (segundos, conteos, fechas, páginas) idénticos, salvo adición de catálogo y presentación de nulos. | 1–2 |
| CA03 | OR entre estados; AND con globales; límites/formatos inválidos 422 y sin coincidencia vacío correcto. | 1–2 |
| CA04 | Estado efectivo aprobado de cada origen, NULL/vacío y precedencia; mismo valor en filtro y detalle. | 1–2 |
| CA05 | Estado posterior a conciliación no cambia candidatos ni resucita automático; conserva identidades/segundos/fechas. | 1–2 |
| CA06 | KPIs, volumen, gráficos y matrices responden al Estado. Volumen conserva rango histórico sin periodo activo; comparar resultados en contextos equivalentes. | 2–4 |
| CA07 | Búsqueda parcial canónica/alias, mayúsculas/tildes y cualquier página; no duplica acciones ni depende del nombre agregado. | 1–3 |
| CA08 | Caso multiresolutor alternativa A: fila, resumen y detalle solo de acciones coincidentes; sin filtro se mantienen todos. | 1–4 |
| CA09 | Tipo exacto, Ticket ID y resolutor combinados con Estado devuelven intersección; Todos omite filtro; catálogo independiente de página. | 2–4 |
| CA10 | Resumen completo previo a paginación; cambios de filtros/tamaño reinician página; navegar conserva criterios; cero filas/total/páginas correctos. | 2–4 |
| CA11 | Detalle original mantiene mismo conjunto, conteo de acciones/resolutores y segundos de fila, sin Manual Updates. | 2–4 |
| CA12 | Criterios exclusivos no disparan recargas ni alteran KPIs, matrices, gráficos, drilldown o PNG. | 3–4 |
| CA13 | Multiestado, limpiar Estado y limpiar globales; UI y filtros aplicados siempre consistentes. | 3–4 |
| CA14 | Cambios rápidos, retrasos, cancelación de peticiones obsoletas, loading/error/reintento; último filtro gana y no queda modal antiguo abierto. | 3–4 |
| CA15 | Segundos_celda = matriz semanal con Estado y mismo snapshot; búsqueda interna reduce resumen, no celda; detalle anidado consistente. | 2–4 |
| CA16 | PNG semanal/mensual: matriz completa filtrada, metadata aplicada, independencia del explorador; excluir solo Ledy del PNG y conservar dos jornadas diferenciadas. | 3–4 |
| CA17 | Cache sets de Estado equivalentes para orden/deduplicación; sets distintos y combinaciones de filtros/operaciones no colisionan; texto libre no se comparte. | 2–4 |
| CA18 | Commit de cualquiera de dos fuentes invalida variantes filtradas (fixtures); rollback/bypass guardan coherencia sin cambios generales. | 2–4 |
| CA19 | Contrato original y módulos compartidos: Informes Mensuales, N1 CEDSP y otros no modificados. | 2–4 |
| CA20 | Modo claro/oscuro, pantalla completa, buscadores/paginador, columnas, colores y KPI aprobados se conservan. | 3–4 |
| CA21 | Compilación y pruebas sin fallos nuevos; aserciones locales anteriores sustituidas por cobertura de HTTP/SQL, restantes conservadas. | 4 |
| CA22 | ZIP solo cambios reales completos/rutas originales, diff --check limpio; sin secretos ni archivos ajenos. | 2–4 |

### 13.1 Comandos previstos (no ejecutados)

En el entorno autorizado, tras revisar si las pruebas usan mocks/fixtures o entorno aislado. Backend:

~~~powershell
cd "C:\PROYECTO - GESTION TICKETS\Gestión_tickets"
.\.venv\Scripts\Activate.ps1
python -m pytest test/test_tickets_ocupabilidad.py test/test_ocupabilidad_coherencia.py test/test_ocupabilidad_fase22.py test/test_ocupabilidad_fase23.py test/test_ocupabilidad_regularizaciones.py test/test_ocupabilidad_prioridad_explorador.py test/test_phase14_cache.py test/test_consolidated_dashboard_cache.py
~~~

Añadir test nuevo al crearlo; pruebas de importación/coherencia integral solo si se confirma fixture/entorno aislado. Swagger local en URL donde se ejecute backend autorizado (ejemplo http://127.0.0.1:8080/docs; no asumir puerto/entorno de producción). Validar los diez GET.

Frontend, después de crear el nuevo script y actualizar tests según cambios de Fase 3:

~~~powershell
cd "C:\PROYECTO - GESTION TICKETS\fronted-tickets"
node --test test/validar-ocupability-explorador-diseno.cjs test/validar-ocupability-drilldown-celdas.cjs test/validar-ocupability-drilldown-dialog.cjs test/validar-ocupabilidad-png-jornadas.cjs test/validar-ocupability-filtros-prd16-http.cjs
npx ng build
~~~

Registrar fecha, commit, entorno, caso, esperado y obtenido, pass/fail y evidencia. Diferenciar análisis estático, fixture, SQL real lectura, API, UI manual y producción. Prueba estática no sustituye SQL ni navegador.

## 14. Git y preservación de cambios locales

**Pendiente:** salida Git de la máquina del usuario. No se ha creado rama, actualizado main ni cambiado staged/working tree.

Diagnóstico no destructivo desde raíz:

~~~powershell
cd "C:\PROYECTO - GESTION TICKETS"
git status --short --branch
git branch --show-current
git log -1 --oneline
git log -1 --oneline main
git log -1 --oneline origin/main
git diff --stat
git diff --cached --stat
git stash list
git ls-remote --heads origin refs/heads/main refs/heads/feat/filtros-ocupabilidad-explorador
~~~

Una vez comprobado, acordar plan para conservar cambios rastreados, staged y no rastreados (respaldo o commit selectivo en su rama, según estado). No ejecutar stash/reset/clean/switch/merge hasta revisar y acordar el camino. Con base limpia y main sincronizado por fast-forward, crear rama objetivo si no existe; si existe verificar commits y divergencia antes de reutilizarla. No mezclar cambios paralelos ni publicar/mergear sin autorización.

Commit acordado: feat(ocupabilidad): agregar filtros de estado, resolutor y tipo de ticket

Al cierre revisar archivos, diff, git diff --cached --check y git status, pruebas y evidencia. Commit/push/PR son acciones futuras a cargo del usuario o con autorización específica.

## 15. Riesgos y mitigaciones

| Riesgo | Nivel | Mitigación |
|---|---|---|
| Estado antes de conciliación, duplicación de tiempo | Alto | Base efectiva compartida; comparar decisiones, identidades y segundos. |
| Estados automático/manual discordantes | Alto | Precedencia única, verificación NULL/vacío y caso regularizado. |
| Joins/aliases multiplican eventos | Alto | PK o EXISTS, prueba de identidad y segundos. |
| Fila/detalle o totales/página discrepantes | Alto | Misma Base y snapshot, resumen previo a OFFSET. |
| Caché reutiliza filtros distintos | Alto | Canonizar listas, probar clave/invalidez; bypass local si no es seguro. |
| Cambios locales perdidos/base obsoleta | Alto | Diagnóstico Git y preservación acordada antes de crear rama. |
| Degradación por catálogos/joins/búsqueda | Medio/alto | Medición SQL/HTTP, parámetros, joins condicionales y debounce. |
| Diferencias históricas PNG/matriz | Medio | Mantener exclusión solo PNG, recálculo desde segundos y metadata. |
| Regresión UI/pruebas anteriores | Medio | Preservar diseño aprobado, sustituir aserciones obsoletas con cobertura equivalente. |

## 16. Estado de aprobación

- [x] Alcance, alternativa A, precedencia y estados nulos aprobados por el usuario.
- [x] Código relevante y árbol actual revisados.
- [x] Inventario, arquitectura, contratos, reglas y criterios documentados.
- [ ] Verificación de Git y preservación de cambios locales.
- [ ] Aprobación explícita de PRD 16 completo.
- [ ] Fase 1: SQL Server de solo lectura.
- [ ] Fase 2: Backend + Swagger.
- [ ] Fase 3: Frontend.
- [ ] Fase 4: pruebas integrales.

**Estado: PRD 16 listo para revisión. Pendiente de aprobación y evidencia Git.** No se modificaron código, base de datos ni repositorio, ni se ejecutaron pruebas SQL/API/Angular o despliegues. Este documento se entrega fuera del repositorio para su incorporación manual.

No avanzar a Fase 1 sin aprobación de este PRD y confirmación de Git que permita preservar el trabajo local.
