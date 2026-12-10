Haremos una nueva implementación de otro dashboard. Que sera de Reportes de Ocupabilidad diaria, semanal y mensual de cada resolutor. Ósea el tiempo que trabaja los resolutores.
Y las tablas que usaremos son tickets_report_times, tickets_manual_updates.

Tengo imagen de un reporte semanal de ocupabilidad para que te guíes a nivel de datos.

Haremos 2 tablas:
1. Reporte Ocupabilidad por Resolutor
La primera es sobre el Reporte Ocupabilidad por Resolutor (BASE DE DATOS Y EBS), y tendrá un buscador y un filtro de Tiempo(Semanal y mensual).
Filas: 
- Resolutores
- Total
Columnas:
- Semanal: Dias de la semana (aquí se podrá seleccionar que semana del mes)
- Mensual: Meses 
- Total
Datos: Horas ocupabilidad
Componente Referencia: Detalle de Tiempos por Resolutor [app-report-times-resolver-table]


2. Reporte Ocupabilidad por Proyecto
La segunda es sobre el Reporte Ocupabilidad por Resolutor (BASE DE DATOS Y EBS), y tendrá un buscador y un filtro de Tiempo(Semanal y mensual).
Filas: 
- Proyecto
- Total
Columnas:
- Tiempo:
Semanal: Dias de la semana
Mensual: Meses 
- Total
Datos: Horas ocupabilidad
Componente Referencia: Detalle de Tiempos por Proyecto [app-report-times-project-table]

Haremos 3 gráficos:
3. Resumen Ejecutivo Mensual (Filtro global por mes, que afecta a todos los demás)
Tipo de gráfico: Gráfico de barras agrupadas
Eje X (horizontal): Tiempo agrupado por mes y año
Eje Y izquierdo (principal): Tickets
Eje Y derecho (secundario): Horas


4. Horas Ocupabilidad por Resolutor (Se basa en Reporte Ocupabilidad por Resolutor)
Tipo de gráfico: Gráfico de barras horizontales apiladas
Eje X (horizontal): Horas
Eje Y (vertical): Resolutores / Especialistas
Buscador a nivel fronted: Resolutor
Filtro Local: Meses del año
Componente Referencia: Horas Registradas por Resolutor [app-report-times-resolver-chart]

5. Horas Ocupabilidad por Proyecto y Mes (Se basa en Reporte Ocupabilidad por Proyecto)
Tipo de gráfico: Gráfico de barras agrupadas
Eje X (horizontal): Mes
Eje Y (vertical): Horas
Filtro Local: Proyecto
Componente Referencia: Horas Registradas por Proyecto y Mes [app-report-times-project-chart]

KPIS:
Total de Tickets
Tiempo Total
Promedio Tiempo/Mes
Promedio Tickets/Mes
Total Resolutores


Contexto:
- Te pasare un .md de otra implementación similar de tiempo de ocupabilidad pero era filtrado por una categoría especifica, era para analizar tiempo de que demoran los especialistas en hacer los reportes mensuales, aquí tiene un poco de lógica y contexto de las tablas y gráficos muy similares que haremos.
- Te dare los componentes visuales de la implementación de Referencia, "Análisis de Tickets de Reportes mensuales".
- Te dare el backend de Reportes mensuales (tickets_report_times), allí pondremos nuestros nuevos endpoints de Reportes de ocupabilidad.
- Te dare la estructura del proyecto y las tablas SQL
- Imagen de referencia de un Reporte de ocupabilidad semanal 

Pasos:
0. Analizaras toda la información, el .md, el contexto.
En total son 7 endpoints.
- "/filters-ocupabilidad"
- "/kpis-ocupabilidad"
- "/volumen-mensual"
- "/ocupabilidad-resolutores"
- "/ocupabilidad-resolutores-grafico"
- "/ocupabilidad-proyectos"
- "/ocupabilidad-proyectos-grafico"

Me darás los comandos para crear los componentes, padre e hijos.
Ejemplo:
ng g c components/charts/Consolidated/Ocupability/component --skip-tests=true --standalone=false
ng g c components/pages/Ocupability --skip-tests=true --standalone=false

Me generaras el PRD

1. Definiremos nuestras reglas de negocio con SQL Server
2. Backend, Agregaremos los nuevos endpoints.
Ojo, los reportes de ocupabilidad deberán tomar los 2 tipos de tickets, tanto incidentes y requerimientos, y también la tareas de los padres para sumar el tiempo
3. Fronted.
Actualizaras los archivos de Service, model, los componentes (padre e hijos); me haces acordar para pasarte esos archivos.

--------------------------------------------------------------------------

Bien ahora quiero implementar reporte descargable del modulo de Ocupabilidad, que es a nivel fronted.
Es del componente padre [app-ocupability].

Ojo, En cada celda o en cada valor de la hora se aplicara una lógica de color.
Según lo que sabemos, es que la cantidad que debe trabajar cada especialista son 9 horas, y si trabaja menos el color será rojo, en la imagen que te pasare veo que el color Rojo, cuando indica una cantidad menos productiva, es cuando es menor a 7.50 aprox. 
Además, cuando se supera la cantidad de 9 horas, se mostrara con un color Amarillo, indicando mayor productividad.

Ojo, el reporte solo tomara:
La cabecera "Reporte de Ocupabilidad"
Los KPIs: Total de Tickets, Total Resolutores, Promedio Tiempo/Mes
"Reporte de Ocupabilidad por Resolutor" (tomara el filtro local ya sea Semanal o Mensual).

Te brindare el contexto inicial:
- El componente padre de Ocupabilidad actualizado
- Un componente padre con un comp. hijo de Reporte para que te guíes a nivel del diseño y estilo.

Pasos:
0 Analizaras todo el contexto
1 Me darás el componente de reporte, me darás el comando para crear el componente, junto con el contenido.
2 Actualizaras el comp. padre, con el botón para Descargar.