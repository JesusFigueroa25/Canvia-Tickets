# Guía para agentes

## Contexto

Este repositorio reúne una SPA Angular (`fronted-tickets/`) y una API FastAPI (`Gestión_tickets/`). La API utiliza SQL Server en sus dominios principales y SQLite en un flujo ETL de prueba. Lee [README.md](README.md) para ejecución local.

## Reglas de trabajo

- Antes de cambiar código, revisa los documentos pertinentes en `docs/` y sigue los consumidores frontend/backend del flujo afectado.
- Mantén contratos y nombres de rutas sincronizados entre servicios Angular, controladores FastAPI y schemas. No supongas que una modificación de un lado basta.
- No expongas credenciales, tokens, datos personales ni contenido de archivos de entorno en documentación, logs o ejemplos. Usa marcadores ficticios cuando un ejemplo sea imprescindible.
- No cambies esquemas, datos ni configuración de bases compartidas sin autorización explícita.
- No afirmes que una funcionalidad, prueba o despliegue funciona sin evidencia de ejecución. Indica claramente lo que no pudo verificarse.
- No realices commits ni despliegues salvo solicitud explícita.

## Convenciones observadas 

- Frontend organizado en páginas y componentes (`src/app/components/`), servicios HTTP (`src/app/services/`) y modelos TypeScript (`src/app/models/`). La aplicación usa `AppModule` y `AppRoutingModule`.
- Backend organizado en `controllers/`, `schemas/`, `services/`, `repositories/`, `models/`, `database/` y `etl/`.
- Conserva la separación entre SQL Server y SQLite. No cambies el motor de un flujo sin rastrear las dependencias y validar la persistencia objetivo.
- Los paquetes Python no tienen versiones fijadas en su mayoría. No introduzcas ni actualices dependencias sin necesidad y sin reflejarlo en los manifiestos correspondientes.

## Documentación

- [README.md](README.md): descripción e inicio local.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): componentes, capas y flujos de datos.
- [docs/PROJECT_STATE.md](docs/PROJECT_STATE.md): funcionalidades observadas y pendientes de confirmación.
- [docs/API_CONTRACT.md](docs/API_CONTRACT.md): inventario estático completo de rutas, parámetros, schemas y consumidores; instancia desplegada [Por confirmar].
- [docs/DB_SCHEMA.md](docs/DB_SCHEMA.md): contraste DDL/ORM/SQL directo; requiere cotejo autorizado con SQL Server.
- `docs/DESIGN_SYSTEM.md`: patrones visuales frontend.
- `docs/TEST_PLAN.md`: alcance y ejecución de pruebas.
- `docs/DEPLOYMENT.md`: despliegue y operación.

Actualiza la documentación técnica correspondiente cuando un cambio autorizado altere arquitectura o comportamiento observable. Evita duplicar detalles: enlaza al documento que mantiene la fuente de verdad.

## Flujo de desarrollo

- Consulta docs/INDEX.md para localizar documentación.
- Para nuevas funcionalidades, revisa el PRD
  correspondiente en docs/requirements/.
- Utiliza Plan Mode para cambios complejos.
- Ejecuta las pruebas pertinentes antes de finalizar solo dentro del alcance autorizado, tras revisar efectos/imports y destinos. En tareas exclusivamente documentales usa comprobaciones locales de diff, enlaces, inventario e integridad; no ejecutar aplicación, tests o build sin autorización.
- Utiliza ramas feat/, fix/, refactor/, docs/,
  perf/ o test/, según el alcance.
- Sigue Conventional Commits.
- No realices push sin autorización explícita.

## Flujo documental y fuentes protegidas

El flujo es propuesta original del propietario → PRD formalizado con ChatGPT → planificación → implementación → validación → actualización técnica. docs/proposals contiene necesidades y alcances personales, no registros ADR. docs/requirements conserva once PRD históricos; sus estados pueden anteceder al código actual.

Ambas carpetas son fuentes históricas protegidas de solo lectura en la actualización documental. No corregir erratas, actualizar estados, eliminar, mover, renombrar ni reorganizar originales; no generar nuevos PRD por iniciativa propia. Registrar diferencias en [PROJECT_STATE](docs/PROJECT_STATE.md) y documentos técnicos, con trazabilidad y evidencia. Conservar el renombramiento previo a proposals; no preparar ni revertirlo como parte de otra tarea.

Preservar evidencia histórica: fechas, comandos, cantidades aprobadas/fallidas, builds, hashes, dimensiones PNG, decisiones, límites y ubicaciones. Añadir contexto temporal sin reescribir resultados; evidencia no disponible queda [Por confirmar]. Distinguir implementado, integrado estáticamente, validado histórica/actualmente, desplegado, propuesto, parcial, obsoleto y pendiente.

## Contratos y reglas que no deben generalizarse

- Fuente de registro backend: [main.py](Gestión_tickets/app/main.py), include_router → controlador → schemas → servicio → repositorio → consumidor Angular. Excluir comentarios/backups y rutas automáticas de documentación del inventario funcional.
- No importar la aplicación para inspeccionar OpenAPI en una tarea sin efectos: database.py puede crear assets y cargar configuración. Leer como texto; no acceder a entornos ni secretos.
- Conservar AppModule/AppRoutingModule y la separación SQL Server/SQLite; metadata compartida no fija motor de la sesión. No atribuir existencia física a una tabla por aparecer en ORM.
- Report Times, Ocupabilidad general/DBA, paralelismo potencial/real y tiempos de Cambios tienen fuentes, fechas y denominadores distintos. Consultar [arquitectura](docs/ARCHITECTURE.md#motores-y-reglas-vigentes) antes de editar reglas o textos.
- Mantener sincronizados nombres/rutas, Pydantic, TypeScript, unidades y filtros; no inferir igualdad entre acciones, tickets, horas y resolutores. No ampliar alcance con endpoints IA no registrados.
- Las ocho exportaciones y sus dependencias están protegidas durante modernización visual. Estándar Aurora, adopción en código y QA ejecutada son niveles distintos; guía en [DESIGN_SYSTEM](docs/DESIGN_SYSTEM.md).
- Login/JWT emitido no acredita autorización API. Cualquier nueva comprobación de seguridad debe separar observación estática de impacto productivo no demostrado.

## Navegación y validación de cambios

[INDEX](docs/INDEX.md) enlaza las nueve referencias principales, propuestas y PRD; [TEST_PLAN](docs/TEST_PLAN.md) mantiene catálogo/historia; [DEPLOYMENT](docs/DEPLOYMENT.md) describe operación con pendientes; [CODEX_REMOTE_TEST](docs/CODEX_REMOTE_TEST.md) conserva contexto y propone validación remota segura.

Antes y después, registrar rama/HEAD/estado/índice y preservar archivos sin seguimiento. Para cambios documentales revisar diff completo, diff --check, enlaces/anchors, inventarios y hashes de fuentes protegidas. No usar diff como única prueba de integridad. No instalar, importar datos, consumir IA, consultar BD, migrar, desplegar ni modificar Git sin la autorización correspondiente. Mantener las convenciones de ramas y Conventional Commits ya indicadas; una rama histórica distinta no autoriza cambiarla. No hacer git add/reset/restore/stash por implicación de una edición documental.
