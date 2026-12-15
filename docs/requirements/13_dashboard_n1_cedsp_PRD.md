# PRD 13 — Dashboard N1 CEDSP

**Proyecto:** CANVIA — Gestión de Tickets | **Versión:** 0.1 | **Fecha:** 2026-12-14  
**Estado:** propuesta de Fase 0; reglas de negocio pendientes de validación en Fase 1.  
**Rama propuesta:** `feat/dashboard-n1-cedsp`  
**Ubicación sugerida:** `docs/requirements/13_dashboard_n1_cedsp_PRD.md`

## 1. Contexto y objetivo

N1 Cross Platforms & Infra fue creada en diciembre de 2026, según el responsable funcional. Sus integrantes también atienden actividades operativas de APLICACIONES SAP y BASE DE DATOS Y EBS. El grupo registrado en SQL puede cambiar a N1 sin que desaparezca la vinculación operativa de cada especialista. Se requiere un dashboard histórico, no limitado a la fecha de creación de N1, para cuantificar tickets atendidos, tiempo registrado y consultar las intervenciones que sustentan los indicadores.

**Resultado esperado:** identificar la contribución de los especialistas seleccionados por mes, torre operativa, proyecto y resolutor, con trazabilidad al ticket y a las acciones registradas. No se pretende medir la totalidad de tickets de ambas torres ni la productividad de los especialistas ajenos al catálogo.

## 2. Catálogo inicial autorizado para el alcance funcional

| Torre operativa | Resolutor |
|---|---|
| APLICACIONES SAP | Carlos Esteban Vega Moreno |
| APLICACIONES SAP | John Cristopher Rojas Rivera |
| APLICACIONES SAP | Leighton Hassler Campos Ricaldi |
| APLICACIONES SAP | Cesar Antonio Quispe Reyes |
| APLICACIONES SAP | David Mallqui Zavaleta |
| APLICACIONES SAP | Alvaro Yañez Ponce |
| BASE DE DATOS Y EBS | Pedro Tello Rosales |
| BASE DE DATOS Y EBS | Lisandro Reyes Cruz |
| BASE DE DATOS Y EBS | Henry Mendoza Requejo |
| BASE DE DATOS Y EBS | Estefany Santiago Rabines |
| BASE DE DATOS Y EBS | Nemberk Jesús Jara Figueroa |

Total: 6 SAP + 5 BD/EBS = 11. No se asignarán cargos individuales sin evidencia. Propuesta: catálogo versionado en backend, con clave canónica, nombre de presentación, torre operativa y alias SQL verificados. No se presupone que las grafías o el orden de apellidos del catálogo coincidan con los datos. No se requiere nueva tabla en la primera versión; evaluar configuración persistente si el equipo cambia frecuentemente. No alterar datos originales.

## 3. Alcance funcional

### RF-01 — Cabecera y navegación
- Título N1 CEDSP, subtítulo N1 Cross Platforms & Infra y navegación por Resumen Ejecutivo, Resolutores y Proyectos.
- Integración con menú lateral y rutas protegidas de CANVIA. Respetar diseño Aurora y tema vigente.

### RF-02 — Filtros globales
| Filtro | Comportamiento propuesto |
|---|---|
| Desde / Hasta | Rango inclusivo de días; por defecto, rango histórico disponible del equipo. |
| Grupo Resolutor | Selección múltiple con SAP y BD/EBS seleccionados por defecto. Interpretación inicial: torre operativa del especialista; validar atribución real del ticket en Fase 1. |
| Proyectos | Selección múltiple, buscador, todos los proyectos por defecto; sin heredar los cuatro proyectos de Informes Mensuales. |
| Limpiar | Restablecer fechas, ambas torres y todos los proyectos; definir aplicación automática o explícita conforme al patrón final. |
| Aplicar | Validar fechas y selección; actualizar todos los recursos con una misma instantánea de filtros. |

No aceptar grupos ajenos al catálogo. Propuesta: impedir aplicar una selección vacía de torres o una selección vacía de proyectos cuando no esté activada la opción todos. Conservar proyectos seleccionados válidos al cambiar grupos. Mostrar rango disponible y estado sin datos; no convertir silenciosamente una selección vacía en todos.

### RF-03 — Cinco KPIs
| KPI | Regla preliminar |
|---|---|
| Total Tickets | COUNT DISTINCT Ticket_ID en el universo de intervenciones elegibles. |
| Tiempo Total Registrado | SUM(COALESCE(Segundos, Horas * 3600, 0)); convertir para presentación. |
| Total Resolutores | COUNT DISTINCT identidad canónica con intervenciones elegibles (máximo 11). |
| Promedio Tiempo/Mes | Tiempo total / cantidad de meses con actividad, inicialmente siguiendo Informes Mensuales. |
| Promedio Tickets/Mes | SUM de tickets distintos de cada mes / cantidad de meses con actividad. |

Los meses sin actividad se visualizan con cero; el denominador propuesto excluye esos meses, conforme a la referencia. Mostrar definición y meses usados. Si se solicita promedio calendario, aprobar el cambio explícitamente. Si el denominador es cero, devolver cero. Un ticket repetido en diferentes meses cuenta en cada mes, pero una vez en el KPI global.

### RF-04 — Resumen Ejecutivo Mensual
Gráfico combinado: tickets distintos y horas registradas por año-mes, ejes independientes y tooltips; orden cronológico, meses intermedios sin actividad, filtros globales. Selección mensual local opcional coherente con la referencia; no alterar el rango global inadvertidamente.

### RF-05 — Horas Registradas por Resolutor
Gráfico derivado de la matriz de resolutores completa, no de una página de la tabla. Meses y total, todos los especialistas elegibles (sin top 10 que oculte al integrante 11). Diferenciación de torres mediante etiquetas/leyenda, sin depender exclusivamente del color.

### RF-06 — Detalle de Tiempos por Resolutor
Tabla matricial: resolutor, torre operativa, columnas año-mes, total de tiempo y tickets distintos del resolutor en el rango (si se muestra el total de tickets, obtenerlo directamente y no sumando meses). Búsqueda, ordenamiento, paginación visual, totales calculados sobre el universo completo y acceso a explorador. Propuesta: mostrar especialistas seleccionados sin actividad como filas cero si la interfaz distingue claramente el catálogo de los resolutores activos.

### RF-07 — Explorador de tickets e intervenciones
Tabla/diálogo basado en el patrón de Informes Mensuales, abierto desde un resolutor o una celda mensual. Conservar filtros globales aplicados, permitir filtros locales de mes, resolutor y Ticket_ID, búsqueda parcial escapada y paginación backend. Resumen: tickets distintos, intervenciones y tiempo; opcional proyectos y resolutores distintos. Mostrar Ticket_ID, tipo, proyecto, resolutor canónico, torre operativa, grupo registrado, fecha de creación, inicio y fin de acción, duración, descripción, prioridad y estado. Identificar la fuente de metadatos si se complementan. Una fila por intervención (Report_Time_ID); varias acciones del mismo ticket son válidas. Opcional vista agrupada por ticket, no obligatoria. Los totales del resumen no dependen de la página. No permitir ampliar los filtros locales fuera del conjunto global. Salir de fullscreen antes de abrir un diálogo Material.

### RF-08 — Horas Registradas por Proyecto y Mes
Gráfico de horas agrupadas por proyecto y año-mes, derivado de la matriz completa; permitir seleccionar proyectos/limitar la visualización si el volumen es alto sin alterar totales globales.

### RF-09 — Detalle de Tiempos por Proyecto
Matriz de proyectos y año-mes, total tiempo, búsqueda, ordenamiento y paginación visual. Si incluye tickets distintos y especialistas, calcularlos sobre los registros elegibles. Los totales no dependen de la página ni del top del gráfico.

## 4. Datos, reglas preliminares y decisiones pendientes

### 4.1 Fuentes
| Tabla existente | Grano / función |
|---|---|
| dbo.tickets_report_times | Principal. Una fila por acción registrada; Report_Time_ID, Ticket_ID, Nombre_Resolutor, Autor_created, Grupo_Resolutor, Proyecto, Action_Start_Date, Action_End_Date, Segundos, Horas. |
| dbo.incident_consolidated | Una fila por incidente; metadatos complementarios, incluido grupo y resolutor del consolidado. |
| dbo.requirement_consolidated | Una fila por requerimiento; metadatos complementarios. |

No sumar conteos de consolidados a conteos de acciones sin definir un universo y deduplicación. Enriquecimiento por Ticket_ID y tipo verificado mediante LEFT JOIN controlado (o catálogo unificado de metadatos con una fila por ticket); no usar INNER JOIN que descarte acciones sin consolidado. No utilizar el asignado actual del consolidado como ejecutor histórico. Si un Ticket_ID coincide con ambos consolidados, registrar discrepancia y resolver antes de usar metadatos. Revisar también significado de grupo y proyecto en cada fuente; no sustituir valores históricos automáticamente.

### 4.2 Universo provisional
1. Identificar al especialista del catálogo mediante identidad canónica. El campo inicial es Nombre_Resolutor, utilizado en Informes Mensuales; validar contra Autor_created y muestras de acciones antes de decidir si representa al ejecutor. No usar coincidencia parcial ni fusionar homónimos automáticamente.
2. Aplicar torre operativa seleccionada según catálogo. Conservar grupo original de la intervención y grupo del consolidado por separado. No excluir N1 por defecto ni imponer fecha mínima diciembre.
3. Si se requiere estrictamente que el ticket pertenezca a SAP o BD/EBS, resolver atribución a partir de evidencia del grupo del ticket y sus registros históricos; separar casos N1 sin evidencia y atención cruzada. El catálogo no prueba la torre real del ticket. Aprobar regla de inclusión antes de implementación.
4. Filtrar por Action_Start_Date >= desde y < hasta + 1 día. Año-mes de intervención, no fecha de creación/cierre. No prorratear acciones que cruzan meses inicialmente, conforme a Informes Mensuales. Validar fechas límite y rango vacío.
5. Filtrar proyectos seleccionados, normalizar espacios y nulos a Sin especificar (si se autoriza incluirlos en filtro). Todos los proyectos significa no restringir proyecto, nunca omitir el catálogo de especialistas.
6. No limitar a Elaboration/Elaboracion Informe Mensual ni copiar los cuatro proyectos predeterminados. No imponer tipo de ticket de forma silenciosa: validar tipos disponibles y si se incluyen tareas, cambios u otros además de incidentes y requerimientos.
7. El total de horas es tiempo registrado acumulado por intervención, no horas únicas de reloj ni utilización laboral. Usar segundos efectivos como magnitud canónica y redondear al presentar; cero de Segundos no activa fallback. Mantener diferencia entre 0 y NULL. No eliminar acciones legítimas repetidas por Ticket_ID.
8. Mismo universo para KPIs, gráficos, matrices, opciones pertinentes y explorador. El total global de tickets no equivale a sumas de tickets de distintos resolutores, proyectos o meses. La suma de horas sí debe reconciliarse si las dimensiones son exhaustivas y mutuamente excluyentes por intervención.

### 4.3 Pendientes que bloquean la aprobación de Fase 1
- Verificar grafías/alias y cobertura histórica de los 11 nombres; autor real vs asignado en acciones.
- Decidir si Grupo Resolutor representa torre operativa del especialista o torre del ticket, o si ambas restricciones se combinan. Verificar atención cruzada y registros en otros grupos.
- Determinar si se incluyen tickets sin acciones en tickets_report_times; recomendación inicial: no, porque no prueban intervención del equipo. Si se incluyen, definir indicador separado y atribución verificable.
- Confirmar tipos de tickets, proyectos nulos, tratamiento de meses sin actividad para los promedios y fechas de corte por incorporación individual (si existieran).
- Confirmar si se necesita exclusivamente tiempo de Report Times o integrar dbo.tickets_manual_updates. Ocupabilidad tiene lógica propia de regularización/sustitución de automáticos por manuales; no sumar ambas fuentes directamente. Integración manual fuera del alcance inicial hasta decisión explícita.
- Validar duplicados de Evento_Clave, divergencias entre Segundos y Horas, nulos y cobertura de metadatos; no aplicar deduplicación destructiva.

## 5. Arquitectura técnica propuesta

Mantener la misma aplicación FastAPI, conexión SQL Server, modelos, ETL, autenticación y despliegue. Crear un dominio independiente dentro del monolito modular. No modificar contratos actuales de Informes Mensuales ni Ocupabilidad. Reutilizar patrones de cálculo y presentación, no funciones privadas con reglas incompatibles. Nuevos archivos propuestos (no existentes en árbol recibido):

```text
Gestión_tickets/app/
├── controllers/n1_cedsp_controller.py
├── repositories/n1_cedsp_repository.py
├── schemas/n1_cedsp_schema.py
├── services/n1_cedsp_service.py
├── core/n1_cedsp_catalog.py
└── main.py                        [MODIFICAR: registrar router]
```

Modelos existentes: `tickets_report_times_model.py`, `incident_consolidated_model.py`, `requirement_consolidated_model.py`. No se prevé nuevo modelo ORM ni migración de datos en MVP. Validar en main.py la política real de seguridad; no suponer que el frontend protege el API. Consultas parametrizadas, límites de paginación y longitud, validación de listas, control de errores. Aplicar caché solo después de probar equivalencia e invalidación por todas las tablas consultadas y versión del catálogo; módulo de caché independiente si procede.

### 5.1 Contrato API preliminar

Todos GET, prefijo `/n1-cedsp`. Filtros comunes: `desde`, `hasta`, `grupos_resolutores` (lista repetida), `proyectos` (lista repetida), `todos_proyectos`. Filtros locales de exploración: `periodo` YYYY-MM, `resolutor` canónico, `buscar_ticket`, `pagina`, `tamano` (máximo 100). Parámetros definitivos en Fase 1/2.

| Ruta relativa | Resultado |
|---|---|
| /filters | Fechas disponibles, dos grupos válidos, catálogo y proyectos. |
| /kpis | Cinco KPIs; meses con datos y magnitud canónica de tiempo. |
| /volumen-mensual | Serie mensual tickets, acciones, segundos y horas. |
| /tiempos-resolutores-matriz | Matriz completa, filas, meses y resúmenes. |
| /tiempos-resolutores-grafico | Opcional: proyección de matriz completa para gráfico; preferir derivación frontend si no añade valor. |
| /explorador-tickets | Resumen, intervenciones paginadas, opciones locales y total. |
| /tiempos-proyectos-matriz | Matriz completa, filas, meses y resúmenes. |
| /tiempos-proyectos-grafico | Opcional: proyección de matriz completa; misma fuente que tabla. |

Propuesta: seis endpoints obligatorios y dos opcionales. Respuestas tipadas, sin NaN, fechas ISO, orden estable, cero en indicadores vacíos. No multiplicar solicitudes por cada celda. No devolver descripciones extensas en matrices.

### 5.2 Frontend propuesto

```text
fronted-tickets/src/app/
├── models/n1-cedsp.ts
├── services/n1-cedsp.service.ts
├── components/
│   ├── pages/n1-cedsp/
│   │   ├── n1-cedsp.ts
│   │   ├── n1-cedsp.html
│   │   └── n1-cedsp.css
│   ├── charts/N1CEDSP/
│   │   ├── n1-cedsp-monthly-summary-chart/
│   │   ├── n1-cedsp-resolver-chart/
│   │   ├── n1-cedsp-resolver-table/
│   │   ├── n1-cedsp-ticket-explorer/
│   │   ├── n1-cedsp-project-chart/
│   │   └── n1-cedsp-project-table/
│   └── sidenav/nav-data-canvia.ts     [MODIFICAR]
├── app-routing-module.ts             [MODIFICAR]
└── app-module.ts                     [MODIFICAR]
```

Reutilizar kpi-card, utilidad de formato de tiempo y tokens visuales existentes si sus contratos lo permiten. El padre controla filtros aplicados, cancelación/identificación de solicitudes obsoletas, estados de carga/error y datos compartidos. Los hijos reciben datos y emiten eventos; no replicar reglas SQL ni recalcular tickets únicos a partir de agregados. El explorador solicita páginas mediante el nuevo servicio. Chart.js: destruir/reutilizar instancias, tooltips con unidades, responsive y fullscreen. Angular Material: controles accesibles, búsqueda sin perder selección y estados vacíos. No modificar componentes de reportes descargables. Confirmar nombres de archivos generados por CLI y registro en módulo antes de reemplazar.

## 6. Criterios de aceptación y plan de pruebas

| ID | Validación |
|---|---|
| CA-01 | Catálogo incluye exactamente 6 SAP y 5 BD/EBS; ningún especialista externo se incorpora. |
| CA-02 | Un miembro con registro histórico previo a diciembre y posterior bajo N1 aparece según regla aprobada, sin modificar SQL. |
| CA-03 | Seleccionar SAP, BD/EBS o ambos aplica el alcance esperado; casos cruzados se resuelven según evidencia. |
| CA-04 | Todas las métricas coinciden con consultas SQL independientes de control; un ticket con dos acciones cuenta una vez globalmente. |
| CA-05 | Un ticket activo en dos meses cuenta una vez por mes y una vez globalmente; promedios usan denominador documentado. |
| CA-06 | Suma de horas de meses, resolutores y proyectos completos reconcilia con KPI, sin redondeo prematuro. |
| CA-07 | Segundos NULL usa Horas*3600; segundos cero se conserva; diferencias entre fuentes documentadas. |
| CA-08 | Meses vacíos incluidos, rangos invertidos rechazados, fecha Hasta inclusiva, cambio de año correcto. |
| CA-09 | Explorador conserva filtros, muestra intervenciones de la celda elegida, búsqueda y paginación no alteran totales de su filtro. |
| CA-10 | Join de metadatos no aumenta ni reduce acciones elegibles; acción sin consolidado no se pierde. |
| CA-11 | Todos los proyectos y selecciones múltiples funcionan sin defaults de Informes Mensuales. |
| CA-12 | Sin datos devuelve ceros y estados claros; errores HTTP se muestran sin mezclar respuestas obsoletas. |
| CA-13 | Matrices completas, gráficos no truncados por paginación; los 11 especialistas pueden visualizarse. |
| CA-14 | Backend solo lectura para módulo; acceso conforme a autorización existente. |
| CA-15 | Informes Mensuales, Ocupabilidad y consolidados mantienen contratos y resultados; compilación Angular y pruebas backend satisfactorias. |

Pruebas propuestas: `Gestión_tickets/test/test_n1_cedsp.py`, `Gestión_tickets/test/validar_n1_cedsp.sql`, pruebas frontend focalizadas, comparación API/SQL, regresión de Informes Mensuales y build Angular. Medir tiempos de respuesta con rango histórico completo y todos los proyectos antes de decidir caché o índices. No ejecutar cambios de esquema sin autorización.

## 7. Fases y entregables

| Fase | Entregable | Condición de cierre |
|---|---|---|
| 0 | Revisión de alcance, PRD y rama | Diseño propuesto revisado. |
| 1 | SQL de diagnóstico solo lectura, reglas de negocio y casos de control | Identidad, atribución, fuentes y métricas aprobadas. |
| 2 | Repository, service, schemas, controller, registro de router y pruebas | Endpoints reconciliados con SQL y regresión. |
| 3 | Modelo, servicio HTTP, página padre, navegación, filtros y KPIs | Integración y estados correctos. |
| 4 | Seis hijos, integración, interacción explorador, validación final | Dashboard completo y build verificado. |

### Comandos propuestos (no ejecutados)

Desde raíz `Version 13`, después de verificar árbol limpio:

```powershell
git status
git switch main
git pull --ff-only origin main
git switch -c feat/dashboard-n1-cedsp
```

Desde `fronted-tickets`, ejecutar únicamente al llegar a las fases correspondientes:

```powershell
ng generate component components/pages/n1-cedsp --skip-tests --standalone=false
ng generate component components/charts/N1CEDSP/n1-cedsp-monthly-summary-chart --skip-tests --standalone=false
ng generate component components/charts/N1CEDSP/n1-cedsp-resolver-chart --skip-tests --standalone=false
ng generate component components/charts/N1CEDSP/n1-cedsp-resolver-table --skip-tests --standalone=false
ng generate component components/charts/N1CEDSP/n1-cedsp-ticket-explorer --skip-tests --standalone=false
ng generate component components/charts/N1CEDSP/n1-cedsp-project-chart --skip-tests --standalone=false
ng generate component components/charts/N1CEDSP/n1-cedsp-project-table --skip-tests --standalone=false
```

## 8. Fuera de alcance inicial

Nuevo servidor/API, cambios históricos de grupo, importaciones nuevas, exportables PNG/PDF, IA, SLA, ocupabilidad real, paralelismo, cambios a módulos existentes no relacionados, administración de catálogo en pantalla y regularizaciones manuales (hasta decisión expresa).

## 9. Evidencia revisada y limitaciones

- Estructura Version 13, archivo de contexto `Pasted text(20261214-174920).txt`: docs/requirements, capas backend, páginas, modelos, servicios, menú, pruebas.
- Backend referencial `Pasted text (2)(20261214-174924).txt`: modelos y controladores; repositorio Report Times líneas 1703–2277 (defaults, filtro de informes, segundos efectivos, KPIs, matrices, explorador); servicio líneas 7045–7102 (promedios) y 7267–7305 (explorador); SQL de ocupabilidad líneas 5337–5387 y 5391–5447 (N1 y manuales).
- Frontend referencial `Pasted text (3)(20261214-174937).txt`: plantilla líneas 1925–2585 (cabecera, filtros, KPI, gráficos y tablas); padre líneas 4264–4285 (diálogo y fullscreen); modelos, servicio y estilos incluidos.
- DDL de las tres tablas y catálogo de once especialistas suministrados por el responsable funcional.
- No se adjuntó una imagen independiente del equipo en los tres archivos recibidos. No se dispone aquí de filas reales ni de ejecución de SQL Server; no se han comprobado alias, cobertura histórica, autoría ni reglas de atribución. Tampoco se ha inspeccionado el código fuente de los hijos de Informes Mensuales, main.py, ni la configuración real de autorización en esta entrega. Rutas y nombres nuevos son propuestas, no archivos creados en el repositorio. No se implementó ni probó código en esta fase.
