# PRD 12 — Optimización de dashboards mediante caché de backend

**Proyecto:** CANVIA — Gestión de Tickets  
**Fecha:** 10/12/2026  
**Rama:** `perf/cache-dashboards-canvia` (indicada por el usuario)  
**Estado:** propuesta técnica para implementación incremental; no implementada ni probada en esta entrega.  
**Ruta propuesta en Git:** `docs/requirements/12_cache_dashboards_canvia_PRD.md` (confirmar numeración libre antes de incorporarlo).

## 1. Problema y objetivo

Los dashboards pueden ejecutar consultas SQL y transformaciones repetidas para filtros iguales y entre endpoints que consumen una misma base analítica. El módulo Atención Paralela (`tickets_manual_updates`) dispone de una caché de snapshots en memoria; se desea extender el beneficio a los demás módulos analíticos elegibles, tanto en desarrollo local como en servidor. No se presupone que todos los endpoints sean costosos ni que compartan una base; se debe medir antes de elegir la granularidad.

Objetivos: reducir latencia caliente y trabajo repetido de SQL/Python, preservar exactamente contratos y reglas de negocio, limitar RAM, impedir reutilización entre ámbitos de acceso distintos y asegurar que las lecturas posteriores a importaciones confirmadas no consuman versiones anteriores en condiciones operativas soportadas. La primera carga fría seguirá necesitando construir datos; no prometer mejoras de SQL frío por la mera existencia de caché.

## 2. Fuentes y diagnóstico confirmado

- Estructura del repositorio: `Texto pegado(20261210-165139).txt`.
- Backend de referencia: `Texto pegado (2)(20261210-165142).txt`, especialmente `tickets_manual_updates_service.py`, `_snapshot`, `_rango`, `invalidar_cache_paralelos`, repositorio y SQL de paralelos.
- Frontend de referencia: `Texto pegado (3)(20261210-165146).txt`, padre `TicketsParallelAnalysis`, interfaces y servicio HTTP.
- Handoff: `CANVIA_HANDOFF_ATENCION_PARALELA_RENDIMIENTO_Y_CONCILIACION(2).md`, secciones 2.5, 5, 6, 7 y 9–10.

El código implementa `OrderedDict`, `RLock`, reloj `monotonic`, TTL 1800 s y LRU de 5 snapshots por proceso. La clave es `(db.get_bind(), scope, desde, hasta, grupo_resolutor)`. `scope` procede de `db.info['parallel_cache_scope']` o del opt-in `CANVIA_PARALLEL_SHARED_CACHE=1`; sin alcance no se cachea. Los filtros de prioridad, motivo, proyecto y tipo se aplican después de detectar relaciones: no deben cambiar de posición. La evidencia híbrida se carga por ID bajo demanda, sin mutar el snapshot. `_rango` y grupos pueden consultar SQL aun con snapshot caliente. La invalidación tras importaciones de las fuentes efectivas no está acreditada; el lock global serializa construcciones de claves distintas; no hay coherencia entre procesos ni medición completa de RAM.

Evidencia histórica (no benchmark controlado): carga fría inicial 23.2452 s, híbrida 7.0088 s, detalle híbrido 0.0715 s de servicio, 1 MISS y 6 HIT, siete GET HTTP 200. La reducción de ~69.85% combina optimización SQL, caché y proyección híbrida; no es atribuible exclusivamente a caché. No extrapolar al resto de dashboards. Despliegue de la última versión híbrida no confirmado.

## 3. Alcance

Inventario basado en nombres de archivos existentes, no en una auditoría de los endpoints de cada módulo. Prefijo de rutas backend: `Gestión_tickets/app/`; servicios en `services/`, repositorios en `repositories/`, controladores en `controllers/`. Para cada módulo, inventariar GET/lecturas puras, parámetros efectivos, dependencias de lectura y escritura, permisos, volumen, latencia y respuesta antes de habilitar.

| Orden | Módulo / archivo de servicio existente | Estrategia inicial por validar |
|---|---|---|
| 1 | `tickets_manual_updates_service.py` | Migrar snapshot actual a infraestructura común, mantener engine y evidencia híbrida; cerrar frescura. |
| 2 | `incident_consolidated_service.py` | Piloto de segundo módulo; agregados por filtros o respuesta de lectura; IA separada. |
| 3 | `requirement_consolidated_service.py` | Reutilizar patrones verificados, sin trasladar fórmulas de incidentes. |
| 4 | `incident_sla_service.py`, `requirement_sla_service.py` | Agregados SLA, catálogo y filtros; conservar denominadores y reglas temporales. |
| 5 | `task_consolidated_service.py`, `change_consolidated_service.py` | Agregados y filtros propios; mapear dependencias cruzadas. |
| 6 | `tickets_report_times_service.py` | Report Times, tiempos y ocupabilidad; revisar `tickets_ocupabilidad_sql.py`, `requirement_ocupabilidad_sql.py` y rutas reales; no existe servicio de ocupabilidad independiente acreditado. |
| 7 | `resolutor_dashboard_service.py` | Servicio transversal; namespace y versiones por fuente efectiva; identificar consumidores. |
| 8 | `daily_report_service.py`, `home_service.py` | Lecturas derivadas, fechas y múltiples fuentes; confirmar dependencias. |
| 9 | `requirement_categorization_audit_service.py` | Solo lecturas de auditoría repetibles; invalidar al persistir resultados. No cachear ejecución de auditoría. |
| 10 | `incident_consolidated_ai_service.py`, `incident_analysis_ai_service.py`, `incident_analysis_ai_cross_service.py`, `incident_report_ai_service.py`, `services/ai/` | Evaluación separada: únicamente datos analíticos deterministas, reutilizar capa común si procede. No cachear conversación, generación LLM ni reportes generados bajo demanda por defecto. |

`auth_service.py`, `etl_test_service.py`, importaciones, escrituras, autenticación, tokens, exportaciones con efectos y errores no se cachean. Importadores participan en invalidación, no en almacenamiento de respuestas. No se modifica diseño UI, metodología de paralelismo, fórmulas de SLA, SQL de negocio ni modelo de datos de tickets por defecto. No introducir Redis, almacenamiento persistente de resultados ni caché del navegador en esta iteración sin evidencia y autorización adicionales.

## 4. Arquitectura propuesta

Una sola aplicación FastAPI con módulos analíticos, no servicios independientes por cada dashboard según el árbol aportado. Caché interna de aplicación en RAM del proceso, patrón cache-aside. La misma implementación se ejecutará localmente y en el servidor, con configuración y presupuestos independientes. No confundir caché de aplicación con buffer pool de SQL Server ni con caché HTTP. Un reinicio pierde la RAM; los datos oficiales permanecen en SQL Server.

```text
Angular -> controller (validación y autorización por request)
        -> service (filtros normalizados, scope, generación de fuentes)
        -> cache-aside común (namespace, clave, TTL, LRU)
           HIT  -> resultado seguro -> schema existente
           MISS -> repository -> SQL Server -> cálculo -> almacenamiento -> schema
ETL/escritura -> transacción confirmada -> invalidación de namespaces dependientes
```

Granularidades: snapshot por filtros base cuando varios endpoints comparten un cálculo pesado; agregación/resultado por operación cuando no exista una base común segura; catálogos ligeros solo si se comprueba su coste. Evitar cargar todas las filas únicamente para crear caché. Exploradores y detalles: preferir paginación SQL y recuperación bajo demanda; incluir búsqueda, orden, tamaño, página e identidad del detalle si se cachea la respuesta final. No cachear ORM vivos, `Session`, conexiones, cursores ni objetos mutables expuestos a consumidores; usar representaciones desacopladas, inmutables o copias controladas. Preservar tipos, orden, nulos y serialización.

Rutas **nuevas propuestas**, sujetas a revisión del código existente:

| Archivo | Responsabilidad |
|---|---|
| `Gestión_tickets/app/core/cache.py` | Motor LRU/TTL, estadísticas, límites por entradas y peso aproximado, exclusión de cargas por clave, bypass e invalidación. |
| `Gestión_tickets/app/core/cache_keys.py` | Identidad estable y normalización que preserve semántica. |
| `Gestión_tickets/app/core/cache_dependencies.py` | Registro de namespaces y fuentes de datos; invalidación/generación. |
| `Gestión_tickets/app/core/config.py` (existente) | Configuración validada, sin secretos. |
| `Gestión_tickets/test/test_dashboard_cache.py` (nuevo) | Tests unitarios deterministas del motor. |

No imponer estos nombres si el código actual contiene una abstracción equivalente. Revisar `app/main.py`, `database/sqlserver.py`, `security/auth.py` y configuración antes de integrar. Cambios de controllers y schemas solo si son necesarios; no se proponen nuevos endpoints públicos de administración de caché.

## 5. Requisitos funcionales y no funcionales

| ID | Requisito |
|---|---|
| RF-01 | Activar/desactivar la caché global y por namespace sin modificar código de negocio; desactivada debe ejecutar ruta original. |
| RF-02 | Identidad: entorno/BD o bind confiable, namespace y operación, versión de algoritmo/contrato, scope autorizado, generación de fuentes y filtros que afectan la representación almacenada. |
| RF-03 | Normalizar fechas efectivas, valores por defecto, nulos, listas y orden únicamente donde la semántica lo permita. No colapsar valores distintos por colación o casefold no demostrados; en snapshots no incluir filtros posteriores que no afectan la base. |
| RF-04 | TTL absoluto desde carga exitosa con monotonic; LRU por acceso; límites de entradas y peso por módulo y global; omitir objetos demasiado grandes. |
| RF-05 | Single-flight por clave: un productor, los demás esperan; claves distintas no se serializan por todo el cálculo. Limitar cargas simultáneas y gestionar fallos; eliminar locks/inflight al terminar; no cachear excepciones. |
| RF-06 | Invalidar dependientes después de commit exitoso (o actualizar generación compartida en misma transacción); rollback no publica cambios; no invalidar por operación sin cambios solo si se comprueba ausencia de cambios efectivos. No devolver error de importación falsamente si la BD ya confirmó. |
| RF-07 | Evitar repoblación vieja si una carga termina después de invalidación: capturar y revalidar generación; descartar o reintentar de forma acotada. Lecturas en vuelo pueden tener semántica anterior al commit, pero no publicar esa versión como vigente después. |
| RF-08 | Scope derivado de autorización confiable, no de request ni token bruto. Verificar permisos incluso en HIT; si no hay scope verificable, bypass. Compartir entre usuarios solo con visibilidad idéntica aprobada. |
| RF-09 | Log por módulo con HIT/MISS/EXPIRED/EVICTED/INVALIDATED/BYPASS, tiempos de construcción y espera, entradas y memoria aproximada; no registrar datos sensibles, filtros identificables, tokens ni payloads. |
| RF-10 | Mantener API, códigos de estado, fórmulas, filtros, orden, paginación y UI. No almacenar errores ni respuestas de escritura. No servir datos caducados como fallback ante fallo SQL. |
| RNF-01 | Controlar RAM total, incluyendo workers y cargas en vuelo; peso aproximado no equivale a RSS. Medir RSS real y fijar presupuesto según host. |
| RNF-02 | En HIT de cálculo elegible, no reconstruir consulta pesada ni cálculo; se permiten validaciones de versión/alcance y consultas ligeras justificadas. |
| RNF-03 | Si caché o versión no disponible, bypass seguro hacia repositorio; errores de SQL/negocio conservan comportamiento original. No reejecutar loaders con efectos. |
| RNF-04 | Rollout por módulo, rollback por configuración y observabilidad; compatibilidad con el patrón existente durante migración sin doble almacenamiento del mismo snapshot. |

## 6. Frescura y dependencias

Dependencia confirmada: Atención Paralela lee `tickets_report_times`, `incident_consolidated`, `requirement_consolidated`, `task_consolidated`. `tickets_manual_updates` no es fuente del motor actual; `change_consolidated` tampoco. No modificar fórmulas ni ampliar tipos en este PRD. Al importar cualquiera de las cuatro fuentes efectivas, invalidar el namespace de paralelos y el resto de consumidores reales de esa fuente. Matriz provisional para auditoría:

| Escritura confirmada | Invalidar mínimo / verificar |
|---|---|
| Report Times | Report Times, paralelos; ocupabilidad y demás consumidores reales. |
| Incidentes consolidados | Incidentes, paralelos; revisar resolutores, Home, diario, SLA, IA y ocupabilidad. |
| Requerimientos consolidados | Requerimientos, paralelos; revisar resolutores, Home, diario, SLA, auditoría y ocupabilidad. |
| Tareas consolidadas | Tareas, paralelos; revisar otros consumidores. |
| Cambios consolidados | Cambios y consumidores confirmados; no paralelos por su SQL vigente. |
| Importación SLA I/R | Namespace SLA correspondiente y consumidores confirmados. |
| Worklogs manuales | Consumidores efectivos de worklogs; no paralelos por su SQL vigente. |
| Escritura auditoría/catálogo | Auditoría y consumidores confirmados; versionar catálogo si afecta resultados. |

Completar matriz por inspección de SQL/repositorios y rutas ETL/importadores; no inferir dependencias solo por nombre. Un `clear()` local no cubre otros workers. Para proceso único y todas las escrituras gestionadas por el mismo proceso se acepta invalidación local con exclusión de generaciones, sin ventana post-commit no controlada. Si no puede cerrarse esa ventana o hay varios procesos o escritores externos, usar mecanismo de generación compartida y confiable o deshabilitar caché en namespaces afectados hasta resolverlo. Propuesta preferida sin introducir Redis: versión ligera por fuente en SQL Server, actualizada atómicamente dentro de la transacción de escritura, consultada antes de reutilizar y al terminar cargas sensibles; validar aislamiento, coste, permisos y necesidad de migración autorizada. No usar timestamp de importación, MAX(ID) o `import_run` como versión sin demostrar que cubre correcciones, borrados, escrituras externas y commit. Si no se controla a escritores externos, no garantizar frescura; exigir integración o bypass. Ninguna DDL/DML productiva está autorizada por este documento.

## 7. Configuración y operación

Variables **propuestas** para la fase base; no existen confirmadas en los archivos entregados:

| Variable | Valor inicial de piloto |
|---|---|
| `CANVIA_CACHE_ENABLED` | `0` por defecto; `1` en piloto |
| `CANVIA_CACHE_MODULES` | allowlist explícita; iniciar con `tickets_manual_updates` |
| `CANVIA_CACHE_TTL_SECONDS` | `1800` como referencia inicial, ajustar por fuente |
| `CANVIA_CACHE_MAX_ENTRIES_PER_MODULE` | `5` como referencia inicial, no multiplicar sin límite global |
| `CANVIA_CACHE_MAX_TOTAL_ENTRIES` | `20` provisional |
| `CANVIA_CACHE_MAX_BYTES` | `134217728` (128 MiB aproximados por proceso, provisional) |

No habilitar scope compartido automáticamente; reutilizar opt-in legado de paralelos solo para su compatibilidad hasta migración y tras verificar autorización. Política de scope de otros módulos debe confirmarse en Fase 0. Presupuestos y TTL pueden ser inferiores para datos pesados o volátiles. Registrar configuración efectiva sin secretos. Variables desconocidas no deben considerarse activas.

Comando **existente** para desarrollo (solo con autorización uniforme aprobada): desde `C:\PROYECTO - GESTION TICKETS\Gestión_tickets`, con entorno virtual activo:

```powershell
$env:CANVIA_PARALLEL_SHARED_CACHE = '1'
uvicorn app.main:app --reload --host 0.0.0.0 --port 8080
```

Comandos **futuros**, tras implementar configuración y autorización:

```powershell
Set-Location 'C:\PROYECTO - GESTION TICKETS\Gestión_tickets'
$env:CANVIA_CACHE_ENABLED = '1'
$env:CANVIA_CACHE_MODULES = 'tickets_manual_updates'
$env:CANVIA_CACHE_TTL_SECONDS = '1800'
$env:CANVIA_CACHE_MAX_ENTRIES_PER_MODULE = '5'
$env:CANVIA_CACHE_MAX_TOTAL_ENTRIES = '20'
$env:CANVIA_CACHE_MAX_BYTES = '134217728'
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
```

Usar `0.0.0.0` solo si la integración autorizada necesita acceso desde otros equipos. Cambiar flags y reiniciar proceso para aplicar configuración. Un restart limpia caché de ese proceso; no sustituye invalidación automática.

Servidor: el handoff documenta systemd `gestion-tickets-backend`; confirmar servicio, workers, réplicas, límites y despliegue antes de configurar. Diagnóstico no destructivo:

```bash
sudo systemctl status gestion-tickets-backend --no-pager
sudo systemctl show gestion-tickets-backend -p MainPID -p TasksCurrent -p MemoryCurrent -p MemoryMax -p FragmentPath -p DropInPaths
sudo systemd-cgls --unit gestion-tickets-backend
```

Tras autorización, despliegue y pruebas, editar override preservando los existentes mediante `sudo systemctl edit gestion-tickets-backend`. Configuración propuesta inicialmente solo piloto:

```ini
[Service]
Environment="CANVIA_CACHE_ENABLED=1"
Environment="CANVIA_CACHE_MODULES=tickets_manual_updates"
Environment="CANVIA_CACHE_TTL_SECONDS=1800"
Environment="CANVIA_CACHE_MAX_ENTRIES_PER_MODULE=5"
Environment="CANVIA_CACHE_MAX_TOTAL_ENTRIES=20"
Environment="CANVIA_CACHE_MAX_BYTES=134217728"
```

```bash
sudo systemctl daemon-reload
sudo systemctl restart gestion-tickets-backend
sudo systemctl status gestion-tickets-backend --no-pager
sudo journalctl -u gestion-tickets-backend -n 100 --no-pager
```

Restart requiere ventana autorizada; no alterar número de workers para obtener caché sin evaluar disponibilidad. Rollback: desactivar flag común, retirar únicamente configuración de esta mejora si corresponde, reiniciar de forma controlada; verificar también que el flag legado no mantenga caché insegura durante transición. No publicar variables de entorno completas ni comandos con credenciales. Comandos no ejecutados.

## 8. Frontend

El padre de Tickets Paralelos ya limita concurrencia a 2 (`mergeMap`), cancela suscripciones, usa versión de solicitud, timeout y estados por sección; tablas y gráficos comparten arrays de agregados. El servicio usa `HttpClient` e interfaces existentes. La caché es transparente; no necesita incorporar `shareReplay`, `localStorage`, nuevos campos ni lógica de invalidación Angular. Mantener servicios/modelos/componentes sin cambios salvo evidencia de solicitudes redundantes, respuestas tardías o necesidad explícita de un contrato. Si cambia algo, seguir modelo -> servicio HTTP -> padre -> hijos y verificar build, filtros, paginación, skeleton, reportes y error/vacío. La IA de reportes continúa ejecutándose solo al descargar según diseño existente; no introducir precálculo de contenido LLM.

## 9. Roadmap y entregables

| Fase | Trabajo | Puerta de salida |
|---|---|---|
| 0 | PRD, inventario de operaciones y dependencias, topología y autorización, baseline frío/caliente. | Mapa de fuentes, configuración y objetivos aprobados. |
| 1.0 | Motor común, claves, límites, métricas y mecanismo de generación; tests sintéticos. | Tests de TTL/LRU/concurrencia/aislamiento/fallos. |
| 1.1 | Migrar Tickets Paralelos y cerrar invalidación en sus cuatro fuentes. | Paridad SQL/API/UI, detalle híbrido y frescura comprobados. |
| 1.2 | Incidentes Consolidados (piloto adicional), Requerimientos Consolidados. | Paridad, medición e invalidación por módulo. |
| 1.3 | Incidentes SLA, Requerimientos SLA, Tareas y Cambios. | Fórmulas y dependencias verificadas. |
| 1.4 | Report Times, Ocupabilidad, Resolutores. | Consultas cruzadas, rangos, paginación y consumo medidos. |
| 1.5 | Reporte Diario, Home, Auditoría de Categorización; revisión IA. | Lecturas elegibles cubiertas; exclusiones documentadas. |
| 2 | Configuración local y servidor; validación multiworker si aplica, rollout gradual y rollback. | Paridad, frescura y memoria aceptadas en entorno equivalente. |
| 3 | Revisión Angular por módulo, cambios solo justificados. | Build y pruebas de UX; sin cachear datos de otros usuarios. |
| 4 | Pruebas integrales, documentación, revisión Git y cierre. | Evidencia de aceptación por módulo y release autorizado. |

## 10. Criterios de aceptación y pruebas

- Misma respuesta funcional con caché OFF, MISS y HIT para idéntica versión de datos; comparar JSON preservando tipos, nulos, orden significativo y paginación; resultados vacíos válidos también tienen paridad. Pruebas de filtro individual y combinación, rangos límite, mes, todos los grupos/proyectos, búsqueda, orden y página.
- Mismos filtros equivalentes -> HIT; distinto ámbito, BD, operación, versión o filtro relevante -> MISS. Datos restringidos nunca visibles en ámbito ajeno; sin autorización confiable, bypass. Prueba mutación de respuesta sin afectar caché.
- TTL exacto y LRU con reloj de prueba, límite global, objetos sobredimensionados, carga concurrente misma clave (un productor), claves distintas y excepciones sin deadlock; expiración no desborda recursos.
- Importación exitosa refleja cambios en todas las lecturas dependientes iniciadas después del commit; rollback no publica estado nuevo; carga antigua en vuelo no repuebla; verificar dos workers si aplica, detalle híbrido bajo cambios, importaciones externas o bypass documentado.
- Medir mínimo 10 solicitudes frías y 30 calientes por consulta representativa en dataset estable, mismo entorno, filtros y versión. Registrar p50/p95, errores, SQL pesado ejecutado, hit ratio, memoria RSS y cardinalidad. Meta provisional: reducir p95 caliente >=50% en consultas costosas elegibles; cero reconstrucciones pesadas en HIT; no degradar p95 frío más de 10% sin justificación; no exigir mejora de endpoints ya rápidos. No son SLA ni resultados obtenidos. Fijar presupuesto total real con operador del servidor y medir carga sostenida/expulsiones.
- Tests unitarios/integración con fixtures sintéticos y BD de pruebas autorizada, nunca importar datos reales para test sin permiso. Ejecutar suite relevante existente y pruebas Angular; confirmar comandos de repositorio antes de correr. No declarar éxito con solo HTTP 200.
- Release por allowlist, logs saneados, rollback probado, documentación de `ARCHITECTURE.md`, `PROJECT_STATE.md`, `DEPLOYMENT.md`, `TEST_PLAN.md` y `API_CONTRACT.md` si cambia contrato. Commit sugerido: `perf(cache): add shared dashboard cache with safe invalidation` (dividir por fases).

## 11. Riesgos, decisiones y pendientes

- No se ha inspeccionado código interno de otros módulos, `config.py`, `main.py`, `sqlserver.py`, `security/auth.py`, todos los importadores ni servicio systemd actual. Árbol no prueba que un endpoint sea cacheable o qué tablas consulta.
- Arquitectura RAM común, sin Redis inicial, límites de piloto, secuencia de módulos, variables y metas son propuestas. Confirmar si servidor requiere caché distribuida de resultados, o solo RAM local a cada worker con coherencia; son propiedades distintas. Si el requisito es compartir objetos entre instancias, abrir decisión específica de infraestructura y serialización.
- Validar permisos y homogeneidad de datos; evitar confiar solo en la existencia del guard Angular. Bloqueante para producción: frescura multiworker/escritores externos, scope y RAM sin evidencia.
- No se cambiaron archivos del repositorio, rama, SQL Server, ni configuración de infraestructura. Solo se creó este PRD. No se ejecutaron pruebas ni comandos de despliegue.

## 12. Siguiente insumo

Primero proporcionar `Gestión_tickets/app/core/config.py`, `app/main.py`, `app/database/sqlserver.py`, `app/security/auth.py`, `app/services/auth_service.py`, y `requirements.txt` (todos relativos a `Gestión_tickets/` excepto la primera ruta ya completa). También configuración de workers/servicio sin secretos. Luego proporcionar servicios de importación de Report Times, incidentes, requerimientos y tareas junto con sus rutas de commit. Backend de referencia ya disponible; no reenviar salvo cambios. Con ello se define motor común y mecanismo de invalidación antes de migrar dashboards.
