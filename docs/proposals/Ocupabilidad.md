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
--------------------------------------------------------------------------

En el dashboard de Ocupabilidad, necesito agregarle un nuevo filtro global, de Prioridad, tanto nivel backend como fronted.
Además, debo agregarle un "Explorador de Tickets" en el dashboard de Ocupabilidad, al final de todo, ósea debajo de "Horas de Ocupabilidad por Proyecto y Mes".
Y que tome todas las columnas importantes de la tabla SQL "tickets_report_times":
Ticket_ID
Ticket_type
Fecha_Creacion
Proyecto
Categorizacion_Nivel_1
Categorizacion_Nivel_2
Categorizacion_Nivel_3
Autor_created
Grupo_Resolutor
Resolutor_Apellido
Resolutor_Nombre
Nombre_Resolutor
Prioridad
Descripcion
Estado
Motivo
Action_Start_Date
Action_End_Date
Segundos
Minutos
Horas




Contexto:
- Backend de Ocupabilidad [tickets_report_times]
- Fronted Ocupabilidad, Service , model, Componente padre, componentes hijos
- 10_reporte_ocupabilidad_diaria_semanal_mensual_PRD.md
- Estructura del proyecto.
- Tabla SQL tickets_report_times
- Backend y fronted referencial, Incidentes Consolidados, donde se encuentra el filtro por Prioridad y el Explorador de Tickets, y también te pasare el componente referencial de Explorador de Tickets.


Pasos:
0. Revisaras este nuevo alcance en esta funcionalidad existente, analizaras la información y el contexto, me darás la nueva rama.
Actualizaremos el PRD existente "10_reporte_ocupabilidad_diaria_semanal_mensual_PRD.md"
1. Definir la regla de negocio de este alcance, con SQL server.
2. Incluir el nuevo endpoint y agregar el nuevo filtro global, y lo validaremos.
3. Fronted, actualizaremos el model y service, y también el componente padre Ocupabilidad, me dirás cuales son los archivos.
4. Fronted, te pasare los componentes hijos para actualizarlos:
# Project Structure

```
Ocupability/
├── ocupability-monthly-summary-chart
│   ├── ocupability-monthly-summary-chart.css
│   ├── ocupability-monthly-summary-chart.html
│   └── ocupability-monthly-summary-chart.ts
├── ocupability-project-chart
│   ├── ocupability-project-chart.css
│   ├── ocupability-project-chart.html
│   └── ocupability-project-chart.ts
├── ocupability-project-table
│   ├── ocupability-project-table.css
│   ├── ocupability-project-table.html
│   └── ocupability-project-table.ts
├── ocupability-report
│   ├── ocupability-report.css
│   ├── ocupability-report.html
│   ├── ocupability-report.ts
│   ├── ocupability-report.utils.spec.ts
│   └── ocupability-report.utils.ts
├── ocupability-resolver-chart
│   ├── ocupability-resolver-chart.css
│   ├── ocupability-resolver-chart.html
│   └── ocupability-resolver-chart.ts
├── ocupability-resolver-table
│   ├── ocupability-resolver-table.css
│   ├── ocupability-resolver-table.html
│   └── ocupability-resolver-table.ts
└── ocupability.utils.ts
```




Tabla SQL tickets_report_times:
-- ============================================================
-- 20. tickets_report_times
-- Tabla oficial: tiempos de acciones de tickets
-- ============================================================

CREATE TABLE dbo.tickets_report_times (
    Report_Time_ID BIGINT IDENTITY(1,1) NOT NULL,

    -- Identificacion del ticket
    Ticket_ID VARCHAR(20) NOT NULL,
    Ticket_type NVARCHAR(50) NULL,
    Fecha_Creacion DATETIME2(0) NOT NULL,
    Proyecto NVARCHAR(200) NULL,

    -- Categorizacion
    Categorizacion_Nivel_1 NVARCHAR(150) NULL,
    Categorizacion_Nivel_2 NVARCHAR(150) NULL,
    Categorizacion_Nivel_3 NVARCHAR(200) NULL,

    -- Asignacion
    Autor_created NVARCHAR(200) NULL,
    Grupo_Resolutor NVARCHAR(150) NULL,
    Resolutor_Apellido NVARCHAR(150) NULL,
    Resolutor_Nombre NVARCHAR(150) NULL,
    Nombre_Resolutor NVARCHAR(300) NULL,

    -- Datos del ticket
    Prioridad NVARCHAR(30) NULL,
    Descripcion NVARCHAR(MAX) NULL,
    Estado NVARCHAR(50) NULL,
    Motivo NVARCHAR(250) NULL,

    -- Intervalo de trabajo
    Action_Start_Date DATETIME2(0) NOT NULL,
    Action_End_Date DATETIME2(0) NULL,

    -- Tiempo reportado
    Segundos DECIMAL(18,2) NULL,
    Minutos DECIMAL(18,2) NULL,
    Horas DECIMAL(18,4) NOT NULL,

    -- Control de importaciones
    Evento_Clave BINARY(32) NOT NULL,
    Contenido_Hash BINARY(32) NOT NULL,
    Fecha_Importacion DATETIME2(0) NOT NULL
        DEFAULT (SYSUTCDATETIME()),

    CONSTRAINT PK_tickets_report_times
        PRIMARY KEY (Report_Time_ID),

    CONSTRAINT CK_trt_tiempos
        CHECK (
            (Segundos IS NULL OR Segundos >= 0)
            AND (Minutos IS NULL OR Minutos >= 0)
            AND Horas >= 0
        ),

    CONSTRAINT CK_trt_fechas
        CHECK (
            Action_End_Date IS NULL
            OR Action_End_Date >= Action_Start_Date
        )
);
