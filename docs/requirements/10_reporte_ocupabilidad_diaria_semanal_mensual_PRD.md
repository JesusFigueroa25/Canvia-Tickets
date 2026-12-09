# PRD 10 — Dashboard de Reportes de Ocupabilidad (diaria, semanal y mensual)

**Proyecto:** CANVIA  
**Versión:** 0.1 — diseño funcional y técnico para validación SQL  
**Fecha:** 2026-12-04  
**Estado:** Propuesto, **no implementado ni probado**  
**Rama Git sugerida:** `feat/dashboard-ocupabilidad-resolutores`

## 1. Objetivo

Construir una pantalla independiente para medir el **tiempo de trabajo registrado** por el grupo `BASE DE DATOS Y EBS`, con desglose por resolutor, proyecto, día, semana y mes, incluyendo intervenciones de incidentes, requerimientos y tareas vinculadas a sus tickets padres. El sistema utilizará **dos fuentes de registro**: `dbo.tickets_report_times` y `dbo.tickets_manual_updates`.

**No interpretar las horas registradas como asistencia, jornada contractual, capacidad disponible, tiempo SLA o porcentaje de ocupación.** Ninguna de esas medidas puede derivarse con precisión solamente de estas tablas.

## 2. Dependencias y alcance

### Fuentes SQL Server

| Tabla existente | Uso | Columnas relevantes verificadas |
|---|---|---|
| `dbo.tickets_report_times` | Intervenciones exportadas, tiempo y ejecutor | `Report_Time_ID`, `Ticket_ID`, `Ticket_type`, `Proyecto`, `Grupo_Resolutor`, `Nombre_Resolutor`, `Action_Start_Date`, `Action_End_Date`, `Horas`, `Segundos`, `Evento_Clave` |
| `dbo.tickets_manual_updates` | Registros manuales de trabajo | `Actualizacion_ID`, `Ticket_ID`, `Ticket_type`, `Grupo_Resolutor`, `Nombre_Resolutor`, `Proyecto`, `Date_Work_Created`, `work_time_spent_mins`, `work_by_first_name`, `work_by_last_name`, `Evento_Clave` |
| `dbo.task_consolidated` | Identificar padre de tareas | `Ticket_ID`, `Ticket_Padre`, `Proyecto` |
| `dbo.incident_consolidated` | Validar y enriquecer incidentes padres | `Ticket_ID`, `Proyecto` |
| `dbo.requirement_consolidated` | Validar y enriquecer requerimientos padres | `Ticket_ID`, `Proyecto` |

**Dependencias existentes:** los módulos `tickets_report_times_controller.py`, `_service.py`, `_repository.py`, `_schema.py`, el modelo SQLAlchemy `tickets_report_times_model.py`, y en Angular `tickets-report-times.service.ts`, `tickets-report-times.ts`, las tablas/gráficos de `Report-Times`, `app-module.ts`, `app-routing-module.ts` y `sidenav/nav-data-canvia.ts`.

Se conservarán los endpoints del dashboard histórico de informes mensuales, sus filtros de categoría y sus importaciones. No se cambia ninguna tabla ni proceso ETL sin evidencia de necesidad.

## 3. Pantalla y elementos

### 3.1 Filtros globales

- Rango `desde` y `hasta` aplicados a **fecha de trabajo**, no fecha de creación del ticket.
- `grupo_resolutor = BASE DE DATOS Y EBS` por defecto.
- Proyectos múltiples y opción **Todos los proyectos**; en este módulo la carga inicial se propone con todos los proyectos del grupo, sin heredar la lista predeterminada del informe mensual.
- Mes `YYYY-MM` seleccionable en el **Resumen Ejecutivo Mensual** como filtro dinámico global. La barra histórica ignora deliberadamente este filtro para permitir cambiar de mes, pero respeta fechas, grupo y proyectos.
- «Limpiar mes» vuelve al rango global sin restringir período.

### 3.2 Indicadores KPI (5)

1. **Total de Tickets:** `COUNT(DISTINCT Ticket_Padre_Efectivo)` para tickets padres incluidos; el ID de tarea no añade otro ticket a este conteo. Las tareas sin padre reconocido requieren clasificación o advertencia, no se suman silenciosamente como padres.
2. **Tiempo Total:** suma de horas de acciones **efectivamente distintas y conciliadas**, manteniendo precisión decimal y redondeando solo al presentar; devolver también segundos equivalentes cuando estén disponibles.
3. **Promedio Tiempo/Mes:** `Tiempo Total / N.º de meses con registros` del conjunto filtrado, según definición histórica. Mostrar explícitamente el denominador.
4. **Promedio Tickets/Mes:** suma de `COUNT(DISTINCT Ticket_Padre_Efectivo)` **por cada mes** dividida entre el número de meses con registros; un mismo ticket puede figurar en meses distintos. Este promedio no siempre coincide con `Total Tickets / meses`.
5. **Total Resolutores:** `COUNT(DISTINCT Resolutor_Canonico)` de ejecutores identificados del grupo, excluyendo nulos o vacíos; la categoría «Sin especificar» se muestra aparte para auditar calidad.

Si se cambia la definición de «meses con registros» a meses calendario del rango, hacerlo explícito y aplicar de forma uniforme.

### 3.3 Gráficos (3)

**Gráfico 1. Resumen Ejecutivo Mensual** — `app-ocupability-monthly-summary-chart`.
- Barras agrupadas, X `YYYY-MM`, Y izquierda tickets distintos de padres por mes, Y derecha horas registradas por mes.
- Colores CANVIA: tickets `#FF620F`, horas `#16835B`; datalabels, leyenda y tooltips con unidades.
- Clic en mes = filtro global de los KPI, gráficos secundarios y matrices. El histórico siempre conserva el conjunto de meses del rango global.

**Gráfico 2. Horas Ocupabilidad por Resolutor** — `app-ocupability-resolver-chart`.
- Barras horizontales apiladas por mes, X horas, Y resolutores.
- Búsqueda local por nombre, selector local de meses entre los meses disponibles, ranking configurable y etiqueta de **total visible** al final de cada barra.
- Si la búsqueda debe encontrar resolutores fuera de un Top N, emplear búsqueda backend; nunca afirmar que una búsqueda local recorre toda la base si se cargó un ranking limitado.

**Gráfico 3. Horas Ocupabilidad por Proyecto y Mes** — `app-ocupability-project-chart`.
- Barras verticales agrupadas; X meses, Y horas, series por proyecto; selector local de proyecto.
- Etiquetas positivas, tooltips con nombre completo, barras legibles con desplazamiento horizontal para muchas series.

### 3.4 Matrices (2)

**Tabla 1. Reporte Ocupabilidad por Resolutor** — `app-ocupability-resolver-table`.
- Filas: **resolutores**, más fila final **Total**.
- Alternancia local **Semanal / Mensual**, buscador por resolutor, ordenamiento, paginación por **resolutor completo**.
- Vista semanal: selector de semana del mes; siete columnas `Lun dd/MM` a `Dom dd/MM` y `Total`.
- Vista mensual: columnas `ENE YYYY` a `DIC YYYY` (según rango global) más `Total`.
- Formato numérico de horas con dos decimales, tooltip con tiempo legible, scroll horizontal, primera y última columna fijas. Colores condicionales de calor opcionales; conservar accesibilidad y contraste.

**Tabla 2. Reporte Ocupabilidad por Proyecto** — `app-ocupability-project-table`.
- Mismo comportamiento, reemplazando filas por **proyecto** y buscador de proyecto.
- La suma de horas de proyectos y resolutores debe coincidir con el KPI general **si** cada acción conciliada se asigna a exactamente un proyecto y resolutor (incluidos agrupadores «Sin especificar»). Si hay exclusiones por calidad, exponer las diferencias.

**Semanas:** convención **lunes-domingo**; usar rangos de fecha inequívocos `semana_desde`, `semana_hasta`. Las semanas seleccionables se obtienen de la intersección con el mes global elegido. Si una semana cruza el mes y el mes está filtrado globalmente, los días externos al mes se muestran fuera de alcance y no suman. La elección de semana afecta solo a la tabla correspondiente. El modo mensual muestra los meses del rango; si hay mes global activo, aparece solo ese mes.

Las columnas del reporte deben obtenerse del calendario/rango aplicado, **no exclusivamente** de las filas de la página. Los totales por columna deben especificar si representan **todos los registros filtrados** o **solo la página/búsqueda actual**; recomendación: total del conjunto completo en backend y, si se aplica búsqueda local, rotular el subtotal visible de forma separada.

## 4. Reglas de negocio por validar en SQL Server (fase 1)

| Código | Regla propuesta | Verificación necesaria |
|---|---|---|
| RN-01 | Una fila en `tickets_report_times` representa una acción; un ticket puede tener muchas acciones. | Conteos por `Report_Time_ID`, `Evento_Clave` y `Ticket_ID`. |
| RN-02 | Una fila en `tickets_manual_updates` representa un worklog manual; convertir `work_time_spent_mins / 60.0` a horas. | Ausentes, negativos, duplicados y precisión. |
| RN-03 | **Nunca ejecutar `UNION ALL` y sumar ambas fuentes a producción sin conciliación previa**: pueden registrar el mismo trabajo. | Comparar tickets, fecha, ejecutor, duración y claves; marcar coincidencias candidatas. |
| RN-04 | La fecha de actividad es `Action_Start_Date` (automática) o `Date_Work_Created` (manual). | Confirmar si `Date_Work_Created` corresponde al día trabajado o al día de creación del registro. |
| RN-05 | La pertenencia al grupo se evalúa sobre el **ejecutor de la acción**, no solo sobre el ticket padre. | Conciliar `Grupo_Resolutor`, `Nombre_Resolutor` y campos `work_by_*`. |
| RN-06 | Considerar incidentes padres, requerimientos padres y tareas relacionadas; nunca limitar a `Elaboracion Informe Mensual` ni a `Service Request`. | Distribución `Ticket_type`, prefijos y cruce `task_consolidated.Ticket_Padre`. |
| RN-07 | Las horas de tarea se acumulan donde hubo trabajo; el ticket se identifica por `Ticket_Padre` cuando exista y sea válido. | Conteos de tareas huérfanas y padres sin consolidado. |
| RN-08 | Proyecto del registro de trabajo como primera opción; si es nulo, completar por tarea/padre validado. | Comparar nombres/códigos y discrepancias de proyectos. |
| RN-09 | La identidad del resolutor debe normalizarse sin fusionar homónimos arbitrariamente. | Comparar `Nombre_Resolutor` con `work_by_first_name` y `work_by_last_name`. |
| RN-10 | Horas >= 0; suma por acción, agregado final en precisión decimal. | Segundos frente a horas, redondeo; acciones que cruzan medianoche. |
| RN-11 | Acciones con inicio y fin en días distintos requieren una regla diaria explícita; base mínima: atribuir al día de inicio. | Cuantificar casos antes de decidir si distribuir proporcionalmente. Manuales no tienen inicio/fin real documentado. |
| RN-12 | Todos los endpoints usan exactamente los mismos filtros base y la misma población de registros conciliados. | Conciliar KPI, mes, matrices y gráficos. |
| RN-13 | El total global de tickets distintos no se calcula sumando distintos por resolutor/proyecto/mes. | Pruebas con tickets registrados en más de una dimensión. |

**Criterio bloqueante:** no cerrar RN-03/RN-04/RN-05 sin ejecutar consultas de diagnóstico; el código compartido no demuestra que las fuentes sean mutuamente excluyentes.

## 5. Contratos HTTP propuestos (7 endpoints)

**Prefijo independiente:** `GET /tickets-report-times/ocupabilidad`.

El prefijo adicional permite conservar sin cambios el `GET /tickets-report-times/volumen-mensual` histórico. Se mantienen los siete nombres de endpoint solicitados como segmentos finales.

| N.º | Ruta completa | Función y salida |
|---|---|---|
| 1 | `/tickets-report-times/ocupabilidad/filters-ocupabilidad` | Fechas de actividad, grupos, proyectos, meses y semanas disponibles. |
| 2 | `/tickets-report-times/ocupabilidad/kpis-ocupabilidad` | Cinco KPI y metadatos de meses. |
| 3 | `/tickets-report-times/ocupabilidad/volumen-mensual` | `periodo`, `tickets`, `horas_totales` y opcionalmente acciones por mes. |
| 4 | `/tickets-report-times/ocupabilidad/ocupabilidad-resolutores` | Matriz con resolutores completos, columnas diarias o mensuales, totales, paginación. |
| 5 | `/tickets-report-times/ocupabilidad/ocupabilidad-resolutores-grafico` | Ranking de resolutores, series por mes y horas. |
| 6 | `/tickets-report-times/ocupabilidad/ocupabilidad-proyectos` | Matriz con proyectos completos, columnas, totales y paginación. |
| 7 | `/tickets-report-times/ocupabilidad/ocupabilidad-proyectos-grafico` | Ranking/series por proyecto y mes. |

**Parámetros transversales:** `desde`, `hasta`, `grupo_resolutor`, `proyectos` repetido, `todos_proyectos`, `periodo` opcional.  
**Parámetros de matrices:** `granularidad=semanal|mensual`, `semana_desde` (ISO `YYYY-MM-DD`, lunes), `pagina`, `tamano`, `buscar` (búsqueda global de la dimensión, validada en backend).  
**Gráficos:** `limite` y filtros locales cuando sea necesario admitir nombres fuera del ranking.  
**No aplicar `periodo` al endpoint de serie histórica** para conservar la navegación por meses; sí conservar fechas, grupo y proyectos.

### Respuesta sugerida para matrices

```json
{
  "granularidad": "semanal",
  "columnas": ["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"],
  "items": [
    { "nombre": "ESPECIALISTA EJEMPLO", "valores": { "2026-11-23": 8.5, "2026-11-24": 7.25 }, "horas_totales": 15.75 }
  ],
  "totales_columnas": { "2026-11-23": 8.5, "2026-11-24": 7.25 },
  "horas_total_filtrado": 15.75,
  "total_entidades": 1,
  "pagina": 1,
  "tamano": 25,
  "total_paginas": 1
}
```

*Este JSON es un ejemplo de contrato, no una respuesta real de SQL Server. Las horas individuales de la matriz son únicamente ilustrativas.*

## 6. Componentes Angular

**Padre:** `fronted-tickets/src/app/components/pages/Ocupability/` (selector propuesto `app-ocupability`).  
**Hijos:** `fronted-tickets/src/app/components/charts/Consolidated/Ocupability/`.

1. `ocupability-monthly-summary-chart`
2. `ocupability-resolver-chart`
3. `ocupability-project-chart`
4. `ocupability-resolver-table`
5. `ocupability-project-table`

**Extensión compatible del frontend:** ampliar interfaces en `models/tickets-report-times.ts`, métodos HTTP en `services/tickets-report-times.service.ts`; nuevo padre controla estado de filtros, cargas, errores, selección de mes y coordinación de los cinco hijos. Reutilizar `aurora-soft-chart`, `formatear-tiempo`, componentes KPI existentes y estilos Aurora CANVIA sin sobrescribir el dashboard original.

**Archivos adicionales a verificar antes de integrar navegación:** `app-module.ts`, `app-routing-module.ts`, `components/sidenav/nav-data-canvia.ts` y componentes de referencia **si cambiaron respecto a los archivos compartidos**.

## 7. Componentes / capas backend

En la implementación se modificarán de manera localizada, sin alterar endpoints vigentes:

- `app/repositories/tickets_report_times_repository.py`: función de base conciliada + consultas agregadas para ocupabilidad; no reutilizar `_base_informes`.
- `app/services/tickets_report_times_service.py`: cálculos coherentes y respuestas de los siete endpoints.
- `app/controllers/tickets_report_times_controller.py`: subrouter de ocupabilidad y validación de parámetros.
- `app/schemas/tickets_report_times_schema.py`: schemas específicos de ocupabilidad sin romper contratos históricos.
- `app/models/tickets_report_times_model.py`: reutilizar mapeo existente; para manuales utilizar el modelo real `app/models/tickets_manual_updates.py` (contenido pendiente de revisar).

Si la consulta conciliada crece excesivamente, se podrá extraer a un repositorio propio **sin cambiar las URL**.

## 8. Diseño y experiencia de usuario

- Paleta: naranja `#FF620F`, verde `#16835B`, fondo `#F7F9FB`, blanco `#FFFFFF`, texto `#101828`, secundarios `#667085`, borde `#E5E9EE`.
- Orden de pantalla: filtros → 5 KPI → resumen ejecutivo mensual → dos gráficos → dos matrices.
- `skeleton` en KPI, gráficos y matrices, estado vacío y error con reintento; textos en español y formato `es-PE`.
- Tooltips y datalabels con unidad correcta, etiquetas sin recortes, navegación responsive, scroll lateral en matrices y accesibilidad con teclado.
- Mantener separación de filtros **globales**, filtro dinámico de mes y filtros **locales** sin recargas HTTP innecesarias.

## 9. Criterios de aceptación y pruebas

- [ ] Las siete rutas nuevas operan sin cambiar la ruta y respuesta histórica `/tickets-report-times/volumen-mensual`.
- [ ] La población incluye incidentes, requerimientos y tareas vinculadas (no filtra por categoría de informes mensuales).
- [ ] Los tiempos de `tickets_manual_updates` se incorporan solo tras conciliar posibles solapamientos con `tickets_report_times`.
- [ ] Un ticket padre con varias tareas o múltiples intervenciones suma todas las horas válidas sin multiplicar el conteo único de padres.
- [ ] La vista semanal del 23 al 29/11/2026 muestra lunes a domingo y total, como la imagen de referencia.
- [ ] Las vistas mensual y semanal respetan filtros y coinciden en totales al comparar ventanas equivalentes.
- [ ] El mes global actualiza KPI, dos gráficos y dos matrices; la serie histórica sigue permitiendo seleccionar otros meses.
- [ ] La paginación es por entidad completa: las columnas de un mismo resolutor/proyecto no desaparecen entre páginas.
- [ ] Los buscadores no ocultan registros por limitaciones implícitas de Top N; se distingue búsqueda local de global.
- [ ] Se verifican nulos, tareas huérfanas, manuales sin fecha, acciones cruzando medianoche, tiempos cero y registros sospechosos de duplicación.
- [ ] Se ejecutan conciliaciones SQL ↔ API, pruebas de FastAPI/pytest, `ng build`, pruebas visuales y de filtros, sin regresiones en el dashboard de informes mensuales.

## 10. Secuencia de trabajo

1. **SQL Server:** ejecutar diagnóstico de tipos, tareas/padres, solapamientos de fuentes y reglas temporales; cerrar RN-03/RN-04/RN-05.
2. **Backend:** repository → service → controller → schemas; validar las siete rutas, datos y rendimiento.
3. **Frontend:** ampliar interfaces TS y servicio HTTP; crear padre, 5 hijos, HTML/CSS y registrarlos en módulo, rutas y navegación.
4. **Pruebas y documentación:** conciliación, automatización de tests y actualizar `docs/API_CONTRACT.md`, `docs/ARCHITECTURE.md`, `docs/TEST_PLAN.md`, `docs/PROJECT_STATE.md` e índice de PRD.

**Fuentes de referencia:** documento `CANVIA_HANDOFF_ANALISIS_TIEMPOS_FILTROS_DOTACION(1).md`, códigos Angular/Backend y DDL SQL compartidos el 04/12/2026, e imagen de la semana 23–29/11/2026.
