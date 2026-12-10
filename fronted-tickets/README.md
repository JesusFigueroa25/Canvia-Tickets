# Frontend CANVIA

SPA Angular para análisis de tickets, tiempos, SLA, importaciones, categorización e IA. Sustituye la presentación genérica histórica ProyectoPrueba/Angular CLI 22.2.1 por esta guía específica. Actualización documental del **09/12/2026** por inspección estática; no se ejecutaron aplicaciones, pruebas, builds, SQL ni proveedores IA.

## Tecnologías y requisitos

| Elemento | Declaración / lockfile |
| --- | --- |
| Angular core, Material, CLI | Resolución 22.2.1 |
| TypeScript | ~6.0.2 declarado; 6.0.3 resuelto |
| Chart.js / ng2-charts | 4.5.1 / 11.0.0 resueltos |
| RxJS / html-to-image | 7.8.2 / 1.11.13 resueltos |
| Vitest / jsdom | 5.0.3 / 30.1.2 resueltos |
| npm | packageManager npm@11.17.0 |
| Node | Versión de proyecto no fijada; compatibilidad del entorno [Por confirmar] |

Fuentes: [package.json](package.json), [lockfile](package-lock.json) y [angular.json](angular.json). Estas versiones no acreditan instalación ni ejecución actual. Backend funcional requiere SQL Server y ODBC; seguir [README general](../README.md) y [DEPLOYMENT](../docs/DEPLOYMENT.md).

## Organización e integración

src/main.ts inicia AppModule; AppRoutingModule conecta landing/login públicos y Body con 15 rutas protegidas. components/pages contiene padres, charts contiene hijos/gráficos/tablas, services clientes HTTP y models contratos TypeScript. material/material-module integra Material; material-theme.scss aplica tema y ámbitos selectivos. No migrar a standalone por inferencia del framework: el resumen ejecutivo es una excepción standalone cargada dinámicamente.

Páginas: Home, incidentes consolidados/análisis/SLA, requerimientos consolidados/SLA, tareas, cambios, diario, Report Times, paralelos, Ocupability, importaciones, Centro IA y categorización. DBA es sección de Requerimientos. Fuentes: [routing](src/app/app-routing-module.ts), [módulo](src/app/app-module.ts), [arquitectura](../docs/ARCHITECTURE.md#mapa-de-módulos-y-dependencias-actuales).

Chart.js/ng2-charts y datalabels mantienen opciones en componentes. Los padres coordinan filtros/estado; las interfaces TS no validan JSON en runtime. Angular controla sesión local, sin acreditar autorización de API. Contratos backend y consumidores: [API_CONTRACT](../docs/API_CONTRACT.md).

## Scripts y ejecución local propuesta

Ejecutar desde fronted-tickets, únicamente en un entorno autorizado. Estos comandos no se ejecutaron para esta actualización.

| Script npm | Comando declarado | Propósito |
| --- | --- | --- |
| ng | ng | Acceso CLI; generación disponible mediante ng generate, no ejecutada aquí |
| start | ng serve | Servidor de desarrollo |
| build | ng build | Compilación con configuración predeterminada production |
| watch | ng build --watch --configuration development | Compilación continua de desarrollo |
| test | ng test | Builder @angular/build:unit-test |

Preparación: npm ci; inicio: npm start. Build: npm run build. Pruebas sin vigilancia: npm test -- --watch=false, tras revisar alcance y permisos. Configuración de salida efectiva de dist, instalación limpia y ejecución actual [Por confirmar]; no se declara outputPath explícito en angular.json.

[proxy.conf.json](proxy.conf.json) reenvía /api hacia 127.0.0.1:8080 y elimina el prefijo. CORS local backend permite localhost:4200. Servicios usan rutas relativas api/...; el proxy es de desarrollo y no configura Nginx ni /canvia/api productivo. Base href/subpath y rewrite operativo [Por confirmar].

angular.json no contiene target e2e: el comando ng e2e de la plantilla anterior no es una suite configurada. Tampoco se acredita SSR operativo por provideClientHydration. Producción tiene hashing y presupuestos 6/8 MB initial, 32/64 kB por estilo de componente; valores de builds históricos no cambian retrospectivamente.

## Aurora y ocho documentos PNG

[DESIGN_SYSTEM](../docs/DESIGN_SYSTEM.md) conserva normativa Aurora, tokens, Material selectivo, Sidenav/layout, skeletons y límites. Presencia de clases no acredita QA visual. Proteger CSS heredado, fuentes, canvas, filtros y exportaciones durante una tarea visual.

Reportes: R01–R04 de Incidentes Consolidados, largo de Análisis, resumen ejecutivo, categorización e informes mensuales. Usan coordinadores distintos, datos/filtros/versiones y html-to-image; el resumen se carga con import()/createComponent. Snapshot conciliado no equivale a transacción SQL. El botón normal de Report Times está comentado; no afirmar descarga actual validada. [Inventario y límites](../docs/ARCHITECTURE.md#inventario-de-los-ocho-documentos-png).

## Pruebas, historia y documentación

Hay 26 specs bajo src/app; su existencia no significa aprobación. [TEST_PLAN](../docs/TEST_PLAN.md) conserva comandos, resultados y fallos preexistentes fechados, además del catálogo actual. No se ejecutaron tests/builds/navegador en esta edición. styles.css/index.html conservan fuentes/iconos externos que pueden requerir red; no se descargaron recursos.

Colaboración: [AGENTS](../AGENTS.md). Estado/riesgos: [PROJECT_STATE](../docs/PROJECT_STATE.md). Propuestas y once PRD protegidos, contratos y operación: [INDEX](../docs/INDEX.md). Las referencias externas de la antigua plantilla Angular CLI se conservan como procedencia: [CLI](https://angular.dev/tools/cli), [repositorio Angular CLI](https://github.com/angular/angular-cli) y [Vitest](https://vitest.dev/); no se verificaron externamente en esta tarea.
