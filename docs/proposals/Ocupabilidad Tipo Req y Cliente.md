Bien, quiero hacer esta nuevo implementación, te voy a redactar todo, analizaras el backend de requerimientos consolidados y me ayudaras a hacer esto:

1. Crearemos otra endpoint de Distribución de meses o Volumen mensual, que se creara un .

Titulo: Distribución Mensual por Tipo de Requerimiento
Tipo: Gráfico de columnas agrupadas
Eje horizontal (X) — Tipos de Requerimientos
Dentro de cada tipo - Meses lado a lado
Eje vertical (Y) — Volumen de tickets
Tarjetas resumen (Cantidad tickets, Indicador del mes top ejm [Marzo - 903], Promedio mensual (ejm tenemos 5 meses con sus respectivos cantidades se hara la suma de esos 5 meses/5), y lo mismo con las horas Promedio de Horas)

Además, que al seleccionar elementos del grafico de "Distribución por Tipo de Requerimiento /tipos" se llene las barras de Distribución Mensual por Tipo de Requerimiento, Ejemplos: Checklist Diario, Validación de Servicios BD, Consulta de Usuario en BD.

Queremos mostrar los meses e indicar el mes top, ya tenemos el endpoint del volumen mensual "/volumen-mensual" para que te guíes.
Y en dicho grafico se filtrara localmente [Tickets/Horas](Cantidad de tickets/Cantidad de horas)

Referencia Componente Fronted (Top 10: Tickets por Proyecto y Mes)(Resumen Ejecutivo Mensual)

2. Además al seleccionar dichos tipos de  "Distribución por Tipo de Requerimiento /tipos " se muestre una nueva tabla de los tipos de requerimientos seleccionados con la cantidad de horas, el promedio de horas x mes, ejm 271.3 hh/mes y el porcentaje de las horas DBA.

Tabla
Nombre: Detalle de Horas por Tipo de Requerimiento 
Filas: Tipos de Requerimientos seleccionados
Columnas: Cantidad de horas, el promedio de horas x mes (ejm 271.3 hh/mes), el porcentaje de las horas DBA 

Referencia visual Componente Fronted (Detalle de Tiempos por Proyecto [app-report-times-project-table]) 

3. Ya además crearemos otra tabla, Top 5 clientes o Proyectos con las columnas de los tipos de requerimientos seleccionados previamente . y los datos son el prom o total hh/mes. 
Y también tendrá 2  columnas mas de Total hh/mes y % del bloque, y una fila Total. Y además se colocara un filtro local por PAM.

Tabla
Nombre: Distribución de Horas Mensuales por Cliente y Tipo
Filas: EL top 5 Proyectos, ordenado por (Total hh/mes) y al costado del nombre del proyecto se colocara si es PAM o no. 
ejm 
Unicon PAM
Sedapal
Aceros Arequipa PAM

Columnas:   Los 3 tipos de requerimientos seleccionados, Total hh/mes, % del bloque
Fila Total "Total Considerado"

Además se colocara un filtro local por PAM

Referencia visual Componente Fronted (Detalle de Tiempos por Proyecto [app-report-times-project-table])

4. Nuevos KPIS:
Total hh/mes
FTE
Salario año, base calculo 3.5k

 
Te pasare una imagen del contexto de la implementación para que te guíes.

Contexto inicial:
- Backend Requerimientos Consolidados
- Modulo Requerimientos Consolidados
- Excel de Proyectos, con el campo de PAM, PAM son de los proyectos que tienen políticas de seguridad para acceder, x ejm La Positiva, no accedemos directo a los servidores, xq tienen mas mecanismos para poder acceder.
- Criterios de búsqueda y query como ejemplo
- Estructura del proyecto
- Tablas SQL:
tickets_report_times
tickets_manual_updates
requirement_consolidated


Pasos
0.  Analizar toda esta información, el contexto inicial, tablas SQL, el Excel de Proyectos.
Y además me dirás que archivos debería pasarte aquí para mas contexto.

Categorizacion_Nivel_3 es el tipo de requerimiento

1. Crearemos una nueva tabla SQL donde aloje los proyectos con el campo de PAM, me ayudaras a crearla y definir el nombre, no crearemos otro backend para esa tabla SQL, solo utilizaremos para el endpoint del alcance.
Tiene los nombres de los campos de excel y los pondré los mismos nombres también en la tabla de esta forma [tabla]:
Cliente [Cliente]
Tipo Cliente [Tipo_Cliente]
TipoPAM [TipoPAM]
TipoVPN [TipoVPN]
TipoMotor [TipoMotor]

2. Definiremos la lógica de negocio, con SQL Server.
Cierto para saber la cantidad de horas usaremos la tabla de tickets_report_times que es sobre la ocupabilidad, ósea las horas de todo tipo de ticket y nosotros queremos de requerimientos, Ticket_type = "Service Request", Grupo_Resolutor = 'BASE DE DATOS Y EBS'.
Y los campos de tiempo son: Segundos, Minutos, Horas.

y Además, tengo criterios de búsqueda para aplicar en el query, lo pasare como contexto inicial porque es largo. 

3. Backend, Desarrollaremos los nuevos endpoints en el Requerimientos Consolidados

4. Fronted, si todo esta bien entonces actualizaremos el service y el model del fronted 
Te pasare como contexto el componente padre Requerimientos Consolidados, service y model, DESIGN SYSTEM y también el componente padre 
Haremos los nuevos KPIS .
Crearemos otra sección para alojar los nuevos KPIS y componentes.


5. Crearemos los nuevos componentes.
Ejemplo comando:
ng g c components/charts/Consolidated/Category/component --skip-tests=true --standalone=false

Primero crearemos:  "Distribución Mensual por Tipo de Requerimiento" y  "Detalle de Horas por Tipo de Requerimiento"
Luego "Distribución de Horas Mensuales por Cliente 

Te pasare los componentes de referencia, me haces acordar

