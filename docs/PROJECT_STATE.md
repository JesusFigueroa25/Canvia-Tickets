# Estado del proyecto

## Cómo leer este documento

Este inventario refleja archivos, rutas y dependencias presentes en el repositorio. No implica que cada función esté desplegada, tenga datos productivos o haya sido validada en ejecución. No se ejecutaron la aplicación, las pruebas ni conexiones a bases de datos durante esta revisión.

## Estado vigente al 09/12/2026

Actualización documental del **09/12/2026** por inspección estática; no se ejecutaron aplicaciones, pruebas, builds, SQL ni proveedores IA.

Línea base: rama `docs/reorganizacion-documentacion`, HEAD `34a99445c351f2c2348630d7035ad2840e2c41fc`. Se conserva el renombramiento previo de ocho originales a `docs/proposals/`; los once PRD de `docs/requirements/` son históricos protegidos. Los resultados fechados de las secciones siguientes son antecedentes y no ejecuciones de esta actualización.

### Significado de los estados

- **Implementado en código:** existe lógica de producción identificada.
- **Integrado estáticamente:** hay registro de ruta, consumidor o montaje conectado en fuente; no acredita ejecución.
- **Validado históricamente:** existe evidencia fechada y acotada en [TEST_PLAN.md](TEST_PLAN.md).
- **Validado actualmente:** requiere ejecución de la versión actual. No realizada en esta tarea.
- **Desplegado:** exige evidencia del entorno operativo; **[Por confirmar]** para los módulos inventariados.
- **Propuesto:** alcance previsto sin implementación acreditada. **Parcial:** falta parte del comportamiento o integración.
- **Obsoleto:** material sustituido o fuera del flujo activo acreditado; una fecha antigua no basta para clasificarlo así.
- **Pendiente:** falta una decisión, regla, integración o verificación expresamente identificada.

### Inventario funcional completo

En las filas siguientes, I significa implementado y E integrado estáticamente. Validación actual y despliegue permanecen **[Por confirmar]** en todos los casos. Los ocho PNG tienen antecedentes de validación de alcance desigual; véanse las fechas, resultados y límites conservados más abajo y en el plan de pruebas.

| Módulo | Ruta Angular o ubicación | Estado y evidencia de fuente |
| --- | --- | --- |
| Home | `home`, `Home` | I/E; `home_service.obtener_resumen` consulta SLA y consolidados. |
| Incidentes Consolidados | `incidentes-consolidados` | I/E; `IncidentConsolidated`, router de incidentes; R01–R04 y diagnóstico/mitigación. |
| Análisis de Incidentes | `incident-cause-analysis` | I/E; `IncidentCauseAnalysis`; causas, atribución, servidores, análisis ejecutivo y dos reportes. |
| Incidentes SLA | `incidentes-sla` | I/E; `IncidentSla`, router SLA y resolutores. |
| Requerimientos Consolidados | `requerimientos-consolidados` | I/E; productividad, dotación, paralelismo potencial, manuales y DBA. |
| Requerimientos SLA | `requerimientos-sla` | I/E; condiciones, horario, categorías, tipos, Pareto y resolutores. |
| Tareas Consolidadas | `tareas-consolidados` | I/E; `TaskConsolidated`; ticket padre y resolutores. |
| Cambios Consolidados | `cambios-consolidados` | I/E; `ChangeConsolidated`; tareas, actividades BD y tiempos sin solapamiento por actor. |
| Reporte Diario | `report-diary` | I/E; `DailyReport`; conteos de tres consolidados por apertura. |
| Report Times | `tickets-report-times` | I/E del dashboard; seis KPI. PNG implementado, integración normal parcial: botón comentado. |
| Atención Paralela | `tickets-parallel-analysis` | I/E; `TicketsParallelAnalysis`, `tickets_parallel_engine` y siete GET bajo manuales. |
| Ocupabilidad general | `ocupability` | I/E; `Ocupability`; Report Times + manuales, semanas/meses y columnas diarias. |
| Ocupabilidad DBA tipos/clientes | Sección de Requerimientos | I/E; tres GET, reglas V3, PAM, catálogo, FTE y estimaciones económicas. Sin ruta propia. |
| Importaciones | `importaciones` | I/E; ocho tipos en `ImportacionesComponent`, cola `concatMap`; SQL Server. |
| Centro de IA | `centro-ia` | I/E; `AiChat`, conversaciones, herramientas, consulta y persistencia; protección backend pendiente. |
| Auditoría de Categorización | `category` | I/E; corridas/grupos, runner semántico binario y PNG. Calidad real [Por confirmar]. |
| Diagnóstico y mitigación IA | Incidentes Consolidados | I/E; dos POST en `incident_consolidated_controller`; inferencia obligatoria, errores 503. |
| Reportes descargables PNG | Cuatro de incidentes + largo + resumen + categorización + Report Times | Ocho implementaciones; siete con disparador normal identificado y Report Times con disparador comentado. No se probó navegador. |
| Modernización Aurora | Estilos globales, Material, layout y páginas | Adopción parcial en fuente; QA histórica de fases 2.4/2.5.1. Cumplimiento global [Por confirmar]. |
| ETL de prueba | Sin consumidor Angular identificado | I/E de dos rutas `/etl-test`; reemplaza tablas SQLite. No es carga funcional SQL Server. |
| Distribución ajustada de causas | Análisis de Incidentes | Contrato integrado, ajuste parcial/pendiente: cero reglas aprobadas, ajustes deshabilitados y copia del original. |

Fuentes: [routing](../fronted-tickets/src/app/app-routing-module.ts), [AppModule](../fronted-tickets/src/app/app-module.ts), [registro FastAPI](../Gestión_tickets/app/main.py), [servicios](../Gestión_tickets/app/services/) y [contrato completo](API_CONTRACT.md). Inventario revalidado: 14 routers, 164 pares método/ruta, 15 rutas protegidas; persistencia: 25 nombres identificados y 19 CREATE TABLE, sin inspección de bases.

### Trazabilidad de propuestas y PRD protegidos

El flujo es propuesta personal → PRD con ChatGPT → planificación → implementación → validación → documentación. Las fuentes originales no son ADR. Se registran aquí las diferencias sin reescribirlas.

| Fuente original / PRD | Estado técnico y evolución |
| --- | --- |
| `proposals/Categorizacion.md` | Alternativas LLM/estado dudoso frente a runner MiniLM binario CORRECT/INCORRECT; evaluación humana y precisión pendientes. |
| `proposals/Reportes_time.md` → PRD01 | Exportación implementada; botón normal comentado. Fechas por creación, categoría mensual sin filtro exclusivo de tipo; proyectos afectan KPI/volumen. |
| PRD03 / PRD04 | Promedios y segundos/formato min/h presentes; evidencia en `tickets_report_times_service.obtener_kpis` y `formatearTiempo`. |
| `proposals/Reporte mensual descargable.md` → PRD05 | Propuesta de diez reportes formalizada en cuatro R01–R04; no se infieren seis pendientes adicionales. |
| PRD02, apéndice PRD05 y PRD06 | Revisiones relacionadas de categorización; no son tres implementaciones independientes por construir. |
| `proposals/ResolutoresDashboards.md` → archivo PRD07 | Título histórico PRD06/estado pendiente frente a diez GET en los cinco dashboards previstos. Cambios tiene otros dos GET. |
| `proposals/Tickets Paralela.md` → PRD08 | Estado propuesto/no implementado histórico frente a página y siete GET actuales; distinguir intervalos reales de paralelismo potencial. |
| `proposals/Analisis Alertas IA.md` → PRD09 | Ambos POST y suite de IA contextual presentes; configuración y calidad del proveedor [Por confirmar]. |
| `proposals/Ocupabilidad.md` → PRD10 | Siete GET y página presentes pese al estado histórico no implementado. |
| `proposals/Ocupabilidad Tipo Req y Cliente.md` | Reglas V3 y tres GET implementados; sin PRD propio identificado. No se genera uno en esta tarea. |
| PRD NN modernización | Fase 2 no iniciada en el histórico; código y QA de 2.4/2.5.1 muestran evolución posterior. |

Los nombres y enlaces de los ocho originales y once PRD están en [INDEX.md](INDEX.md). La errata interna `docs/desicions` del original de resolutores permanece protegida.

### Antecedente de IA para R01–R04

No se identificaron cuatro endpoints específicos de narrativa IA para R01–R04 en los routers registrados, schemas ni consumidores HTTP de la rama revisada. Las utilidades `incident-monthly-report`, `incident-project-report`, `incident-project-monthly-report` e `incident-recurring-alerts-report` generan textos determinísticos. Los GET de hallazgos/conclusiones y el POST de análisis ejecutivo pertenecen a Análisis de Incidentes; no acreditan ese antecedente de cuatro endpoints. Estado: **no identificado en la rama auditada; [Por confirmar] en otras versiones**.

### Riesgos vigentes registrados sin corrección funcional

| Riesgo estático | Evidencia y límite |
| --- | --- |
| Autorización API y conversaciones | Routers con dependencia de BD, sin dependencia JWT transversal; `ai/chat_auth.get_current_chat_subject` no conectado. Listado/historial sin aislamiento de propietario observado; gateway y exposición productiva [Por confirmar]. |
| Credenciales y sesión | `auth_service.login` compara directamente con `Usu_Clave`, sin hashing observable; guard Angular valida estructura/expiración local, sin firma ni interceptor Authorization identificado. |
| Compatibilidad de persistencia | Columnas y granularidad manuales difieren del DDL; faltan cinco tablas ORM y Usuarios en el SQL; migraciones aplicadas [Por confirmar]. Véase [DB_SCHEMA](DB_SCHEMA.md). |
| Manejo de excepciones | Cuatro `importar` de incidentes/requerimientos consolidados/SLA usan `except Exception:` y `from error` sin ligar error. Defecto inspeccionado, no reproducido. |
| Caché | Paralelos opcional, por proceso, TTL 1800 s/capacidad 5; sin invalidación desde imports identificada. Detalle puede detectar evidencia obsoleta. |
| Universos distintos | Tickets, acciones, actor/ticket, meses con datos/calendario, fecha creación/apertura/acción y denominadores SLA difieren. Véase [arquitectura](ARCHITECTURE.md#motores-y-reglas-vigentes). |
| Límites retrospectivos | Padrón activo fijo aplicado a todos los períodos; FTE/costo DBA son estimaciones por constantes, no nómina acreditada. |
| IA | Análisis ejecutivo con respaldo por reglas; diagnóstico/mitigación con IA requerida y 503. Modelos efectivos [Por confirmar]. |
| Operación | ODBC/cifrado, imagen Docker, fuentes externas, versiones Python libres y despliegue no verificados; [DEPLOYMENT](DEPLOYMENT.md). |

## Reporte PNG de Auditoría de Categorización

Rediseñado el 25/11/2026 como «Resumen Ejecutivo Auditoría de Categorización»: tres KPI, cuatro gráficos en 2×2 y análisis determinístico con tres hallazgos, una conclusión y tres recomendaciones. Conserva el botón/componente y cuatro consultas existentes; las tablas extensas quedan fuera del PNG y permanecen intactas en el dashboard. El Top 10 del PNG prioriza incorrectas, total y nombre; motivos y meses conservan íntegramente los registros recibidos y sus denominadores.

Se validaron 52 pruebas específicas, compilación Angular y PNG reales en Edge con datos ficticios generales y filtrados. La regresión con Reporte 1 y R01–R04 registra 256 aprobadas y tres fallos presentes antes del cambio, en specs de Reporte 1 y R02. Se verificó que backend, servicios, modelos compartidos y reportes de otros módulos permanecen intactos. No se consultaron bases de datos ni datos productivos. Consultar [PRD 02](requirements/02_reporte_png_auditoria_categorizacion_PRD.md), [arquitectura y límites](ARCHITECTURE.md#reporte-png-de-auditoría-de-categorización) y [resultados de pruebas](TEST_PLAN.md#reporte-png-de-auditoría-de-categorización).

## Reporte PNG de Tiempos de Informes Mensuales

**Estado actual estático:** el botón normal está comentado en `tickets-report-times.html` (bloque 27–41); lógica, hijo y reintento siguen presentes. El antecedente de implementación y la validación del 18/11/2026 se conservan a continuación; no acreditan la disponibilidad actual del disparador.

Implementado en la página `tickets-report-times`: botón «Descargar PNG», seis secciones, rankings Top 10 y matrices completas. Reutiliza las seis respuestas iniciales y carga solo las páginas faltantes del detalle mediante los endpoints existentes; no añade dependencias ni cambios backend. Conserva el componente y la declaración local preexistentes, los filtros globales y dinámicos y las vistas del dashboard.

La exportación requiere respuestas válidas, tablas completas y renderizado confirmado. Utiliza snapshots y versiones, permite reintentar páginas fallidas y descargas, descarta capturas obsoletas y rechaza imágenes excesivas sin recortar filas. Los filtros locales no se exportan. La paginación visual posterior es independiente del reporte preparado.

La validación del 18/11/2026 incluye pruebas Angular, compilación y descarga real en Edge con datos ficticios locales. No acredita resultados de negocio ni funcionamiento contra SQL Server. Consultar [arquitectura y límites](ARCHITECTURE.md#reporte-png-de-tiempos-de-informes-mensuales) y [evidencia de pruebas](TEST_PLAN.md#reporte-png-de-tiempos-de-informes-mensuales). Persisten diferencias documentales del alcance original: la consulta actual no restringe `Ticket_type` a `Service Request` y la selección de proyectos afecta también al KPI y al volumen. Estas reglas no se modificaron.

## Reporte PNG R02 de Incidentes Consolidados

Implementado «Reporte 2» en Empresa: análisis general por proyecto con filtros globales efectivos y exclusiones, sin selección individual ni otros filtros dinámicos. Incluye tres KPI, Top 10 con barras verticales agrupadas, dona Top 5 + Otros sobre la distribución completa, tendencia y textos ejecutivos generados mediante reglas. Reutiliza la arquitectura y presentación de R01 sin modificar sus archivos; no cambia backend ni dependencias. El módulo contempla exactamente cuatro reportes; los estados de R03 y R04 se detallan a continuación.

El 24/11/2026 se aprobaron 71 pruebas relacionadas R01/R02 y la compilación Angular. Se descargaron PNG reales en Edge con datos ficticios, incluyendo nombres largos, un proyecto y rangos extensos; se verificó también la regresión de R01. No se consultó SQL Server ni se validaron datos productivos. Detalles y límites en la [arquitectura](ARCHITECTURE.md#reporte-png-r02-de-incidentes-consolidados) y la [evidencia de pruebas](TEST_PLAN.md#reporte-png-r02-de-incidentes-consolidados).

## Reporte PNG R03 de Incidentes Consolidados

Implementado «Reporte 3» junto a R02 en Empresa, habilitado por `proyectoSeleccionado` y fechas efectivas válidas. Consulta KPI y ranking filtrados por el proyecto, valida los totales y prepara su propia instantánea. Muestra tres KPI, un único gráfico mensual completo y tres hallazgos/conclusión/tres recomendaciones en composición horizontal 62/38. Conserva nombres íntegros y bloquea rangos ilegibles sin recortar. No modifica R01/R02, backend ni dependencias.

El 24/11/2026 se aprobaron las **42 pruebas nuevas R03** y la compilación Angular. El conjunto relacionado registró **113 aprobadas y un fallo previo de R02**, comprobado también antes de R03. Edge descargó PNG ficticios de uno a cuarenta meses, nombres extensos y extremos parciales, y bloqueó sesenta meses y denominadores incoherentes. No se consultaron bases de datos ni se validó información productiva. Consultar [arquitectura](ARCHITECTURE.md#reporte-png-r03-de-incidentes-consolidados) y [pruebas](TEST_PLAN.md#reporte-png-r03-de-incidentes-consolidados).

## Reporte PNG R04 de Incidentes Consolidados

Implementado «Reporte 4» en Alertas, general o del proyecto seleccionado, con filtros globales efectivos y exclusiones compatibles. Reutiliza exclusivamente `obtenerIncidentesPorcentajes(filtros, 5)`, preserva el ranking original y valida subtotal, denominador y porcentajes. Incluye tres KPI, barras horizontales, dona agregada Top 5/Otros, tres hallazgos, una conclusión y tres recomendaciones mediante funciones puras, sin GPT ni causas inferidas. Conserva nombres completos y estados de exportación propios, sin alterar R01–R03, backend o dependencias.

El 24/11/2026 se aprobaron **42 pruebas nuevas de R04**; el conjunto R01–R04 registró **158 aprobadas y el único fallo previo de R02**. La compilación Angular y las descargas PNG locales de ambos modos se validaron con datos ficticios, sin consultar bases de datos. El módulo completa sus cuatro reportes. Detalles, evidencias y límites en la [arquitectura](ARCHITECTURE.md#reporte-png-r04-de-incidentes-consolidados) y el [plan de pruebas](TEST_PLAN.md#reporte-png-r04-de-incidentes-consolidados).

## Resumen Ejecutivo de Incidentes — Reporte 1

Implementado en Análisis de Incidentes, a la derecha de Atribución. Reutiliza las fuentes y el análisis vigente, acepta respaldo por reglas identificado y no realiza nuevas consultas al descargar. Incluye tres KPI, franja única Servidores/Dona/Comparación (dos tarjetas sin servidores), hasta cuatro hallazgos y una pareja conclusión/recomendación priorizados mediante los tipos disponibles en el contrato, sin reescribir textos.

El 25/11/2026 pasaron las **48 pruebas nuevas**; el conjunto relacionado registró **206 aprobadas y el único fallo previo de R02**. Se compilaron Angular y PNG ficticios generales, filtrados, sin servidores y con respaldo. El reporte largo, R01–R04, backend y dependencias se conservaron. Este reporte pertenece a otro módulo y no amplía el alcance cerrado de cuatro reportes en Incidentes Consolidados. Evidencia y límites en [arquitectura](ARCHITECTURE.md#resumen-ejecutivo-de-incidentes--reporte-1) y [pruebas](TEST_PLAN.md#resumen-ejecutivo-de-incidentes--reporte-1).

## Tecnologías declaradas

- Frontend: Angular `^22.2.x`, TypeScript `~6.0.2`, RxJS `~7.8.0`, Angular Material, Chart.js y `ng2-charts`. `package-lock.json` registra resoluciones; `package.json` no declara una versión de Node.
- Backend: FastAPI, Uvicorn, SQLAlchemy, Pydantic, pandas, openpyxl, `pyodbc`, `python-jose`, OpenAI, numpy y sentence-transformers. La mayoría de las dependencias Python no tiene versión fijada en `requirements.txt`.
- El Dockerfile usa Python `3.11-slim`, instala `requirements.txt` y arranca Uvicorn en puerto 8080.
- Persistencia: SQL Server mediante ODBC Driver 18 para la mayoría de los controladores; SQLite en `assets/tickets_test.db` para el ETL de prueba.

## Estado de calidad y operación

### Comprobado en el árbol de archivos

- Hay pruebas frontend bajo `src/app` y un script de test configurado como `ng test` con el builder Angular de pruebas.
- `Gestión_tickets/test/` contiene pruebas de análisis IA y otros scripts de pruebas/validación de chat, consultas SQL Server y categorización.
- El frontend configura un proxy local hacia `127.0.0.1:8080`; CORS backend permite `http://localhost:4200`.
- Hay un Dockerfile para backend; DEPLOYMENT describe preparación/publicación candidata, sin proceso operativo ejecutado acreditado.

### No comprobado en esta revisión documental

Los registros fechados de pruebas y builds anteriores se conservan; esta lista describe lo no ejecutado ahora.

- Instalación limpia, compilación Angular, ejecución FastAPI y resultado de cualquier prueba.
- Conectividad, disponibilidad, esquema y datos de SQL Server o SQLite.
- Estado de despliegue, usuarios reales, telemetría, rendimiento, respaldo y recuperación.
- Alcance efectivo de autenticación/autorización: el login crea un JWT, pero la revisión de routers no acreditó protección transversal de los endpoints.
- Aceptación del producto, prioridades, responsables, incidentes abiertos y calendario de releases.

## Pendientes de validación técnica

1. **Modelo `ImportRun`:** está declarado sobre la `Base` SQLite y es usado por el servicio de importación de tareas que recibe una sesión SQL Server. Confirmar con DDL/DBA el destino real de `import_run`, sus columnas y el ciclo de vida esperado.
2. **Seguridad de SQL Server:** el código configura `Encrypt=no` y `TrustServerCertificate=yes`; confirmar con infraestructura la configuración que corresponde a cada entorno.
3. **Autenticación:** verificar almacenamiento/validación de contraseñas, dependencias JWT y protección de rutas. No asumir que emitir un token significa que el resto de la API lo exige.
4. **Entornos:** documentar variables requeridas y valores no sensibles en un ejemplo seguro, sin publicar credenciales; verificar versiones Python/Node y ODBC para desarrollo/producción.
5. **Contrato y esquema:** cotejar rutas y schemas con consumidores Angular y contrastar modelos SQLAlchemy con el esquema físico. Estos detalles pertenecen a `API_CONTRACT.md` y `DB_SCHEMA.md`.
6. **Pruebas:** establecer cómo se ejecutan pruebas con dependencias externas y qué cobertura crítica se exige. Los archivos de prueba existentes no demuestran por sí solos que el conjunto pase.

## Próxima actualización

Actualizar este documento cuando se comprueben cambios funcionales, despliegues o decisiones de estado. Mantener los procedimientos de ejecución en `README.md`, la descripción de componentes en `ARCHITECTURE.md` y los contratos/esquemas detallados en sus documentos técnicos.
