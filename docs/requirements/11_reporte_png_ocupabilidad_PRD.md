# PRD 11 — Reporte PNG de Ocupabilidad por Resolutor

## Objetivo
Descargar desde `app-ocupability` una imagen PNG de la matriz de ocupabilidad por resolutor, con los tres indicadores solicitados y codificación visual de horas registradas.

## Alcance
- Frontend Angular únicamente; conservar los endpoints y reglas de ocupabilidad de Fase 2.3.
- Componente `app-ocupability-report` no standalone, registrado en `AppModule`.
- Cabecera «Reporte de Ocupabilidad» con rango, granularidad y filtros; exactamente tres KPIs: Total de Tickets, Total Resolutores, Promedio Tiempo/Mes; matriz de resolutores con totales; leyenda metodológica breve.
- Sin gráficos, proyectos como dimensión, conclusiones, recomendaciones ni ajustes de paginación del dashboard.

## Datos y filtros
- KPIs: snapshot de `kpis.datos` del dashboard (filtros globales y mes activo; no se recalculan por semana ni búsqueda).
- Tabla: `obtenerOcupabilidadResolutores(aplicados, consultaResolutor)` con página 1, tamaño 100. Mantener granularidad, semana y búsqueda aplicada. No exportar solo la página visible. Si el servidor devuelve más páginas o filas incompletas, informar error; no truncar.
- Orden de filas: el devuelto por el backend (no replica ordenamientos locales de página). Totales y valores de horas: respuesta del servidor.
- Respetar fechas, proyectos, grupo y mes activo. Semana: siete días con días fuera del filtro en gris.

## Reglas visuales (propuestas)
- Horas positivas inferiores a 7,50: rojo; 7,50–9,00 inclusive: neutro; superiores a 9,00: amarillo. Se evalúan los valores de horas decimales devueltos por la API, no la asistencia.
- Cero, fuera de rango o sin referencia: neutro/gris. Los totales no se evalúan por el umbral diario.
- Semanal: referencia por día para cualquier día con horas positivas, incluidos sábados y domingos.
- Mensual: umbrales diarios multiplicados por el número de lunes a viernes dentro de la intersección del mes, filtros aplicados y fechas de disponibilidad general. No contempla turnos, vacaciones o feriados. Un mes sin días de referencia no se evalúa. Las horas de fin de semana siguen incluidas en el total mensual. Los colores no demuestran productividad individual.
- Los KPIs globales pueden no coincidir con el subconjunto de la matriz semanal o buscada; explicitar alcance.

## Exportación
- Botón «Descargar reporte» en navegación del padre, deshabilitado durante carga, error, ausencia de filas o exportación.
- Render fuera de pantalla de documento independiente, 1400 px mínimo, ancho dinámico según columnas. PNG con `html-to-image`, sin scroll ni recortes; resolución 2x cuando cabe, 1x si necesario. Ante límites de imagen, error visible y reducción de rango.
- Cancelar consulta al cambiar filtros/datos o destruir padre; descartar capturas obsoletas. Timeout de consulta y render/captura. Limpiar nodo y enlace de descarga.
- Nombre `CANVIA-Ocupabilidad-{semanal|mensual}-{periodo}-{fecha Lima}.png`.

## Criterios de aceptación
1. Los tres KPI coinciden con el dashboard bajo filtros globales aplicados.
2. La semana seleccionada muestra siete días y todos los resolutores filtrados, independientemente de la paginación.
3. Mensual conserva todos los meses devueltos por API; los umbrales se adaptan a días de referencia por mes y rango parcial.
4. Umbrales: 0 gris; 7,49 rojo; 7,50 neutro; 9,00 neutro; 9,01 amarillo. Con 22 días: 164,99 rojo; 165 y 198 neutros; 198,01 amarillo.
5. Totales coinciden con API; diferencias por redondeo se explican sin recalcular horas.
6. Cambiar filtros en plena consulta/captura no descarga un documento obsoleto; error/timeout permiten reintentar.
7. `ng build` y pruebas unitarias del proyecto pasan; validar PNG real semanal, mensual, búsqueda, filtros y rango parcial.

## Fuera de alcance
Cambios de backend, SQL Server, padrón, endpoints, fórmulas, tabla interactiva o evaluación contractual del personal.
