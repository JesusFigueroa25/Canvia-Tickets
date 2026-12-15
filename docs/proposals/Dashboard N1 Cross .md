Haremos una nueva implementación.
Crearemos un nuevo modulo que se llamara "N1 CEDSP" , es de la torre "N1 Cross Platforms & Infra"
Recuerda que dicha torre se creo en el Mes de Diciembre, si lo recuerdas no?.
Y lo que yo quiero es saber la cantidad de tickets, el tiempo y cuales son dichos tickets que se atendió de las torres de "APLICACIONES SAP" Y "BASE DE DATOS Y EBS", en todas las meses, Y se calculara de ciertos resolutores o especialistas que en su mayoría son practicante pre y pro, y algunos que son DBA y DBO. 
Osea en mi caso y en los demas casos de la lista pertenecemos en ambas torres, en mi caso pertenezco a "BASE DE DATOS Y EBS" y "N1 Cross Platforms & Infra", pero a nivel data o SQL sale que soy de "N1 Cross Platforms & Infra" y eso esta bien.
Te pasare la lista de estos Resolutores de ambas torres.

APLICACIONES SAP:
* Carlos Esteban Vega Moreno
* John Cristopher Rojas Rivera
* Leighton Hassler Campos Ricaldi
* Cesar Antonio Quispe Reyes
* David Mallqui Zavaleta
* Alvaro Yañez Ponce

"BASE DE DATOS Y EBS"
* Pedro Tello Rosales
* Lisandro Reyes Cruz
* Henry Mendoza Requejo
* Estefany Santiago Rabines
* Nemberk Jesús Jara Figueroa

Contexto:
- Estructura del proyecto
- Backend referencial (Informes mensuales), te pasare este backend porque maneja tanto el tiempo como Explorador de tickets, te pasare también de inc consolidados y req consolidados.
- Tablas SQL, de tickets_report_times, requirement_consolidated, requirement_consolidated
- Fronted referencia  (Informes mensuales)
- Imagen del equipo Seleccionado


Dashboard Estructura:
Cabecera.
Filtros: Fechas(Desde-Hasta), Grupo Resolutor(en este caso se tomara 2 por defecto, "APLICACIONES SAP" Y "BASE DE DATOS Y EBS", ósea será elección múltiple), Proyectos, Limpiar y Aplicar
KPIS: Total Ticket, Tiempo Total Registrado, Total Resolutores, Promedio Tiempo/Mes, Promedio Tickets/Mes
Componentes:
- Grafico de "Resumen Ejecutivo Mensual"
- Grafico "Horas Registradas por Resolutor" (basado de "Detalle de Tiempos por Resolutor")
- Tabla "Detalle de Tiempos por Resolutor" (aquí se podrá ver el detalle de Explorador de tickets e intervenciones)
- Tabla "Explorador de tickets e intervenciones" (basado en Detalle de Tiempos por Resolutor)
- Horas Registradas por Proyecto y Mes
- Detalle de Tiempos por Proyecto (basado de "Horas Registradas por Proyecto y Mes")

Pasos:
0 Revisar toda la información, contexto, y saber si entiendes el alcance, genéreme el PRD y la rama.
¿Debería crear otro backend o aplico los nuevos endpoints en un backend existente?
1 Definir las reglas de negocio
2 Backend, implementar los nuevos endpoints, y validarlos
3 Fronted, actualizar o crear el service y model, y generar los archivos del nuevo componente padre.
Comando para crear un componente:
Me daras los comandos para crear el comp Padre:
ng generate component components/pages nombre-del-componente --skip-tests --standalone=false

4 Fronted, generar los nuevos componentes, me daras los archivos, e integrarlo al componente padre.
Me daras los comandos para crear los comps Hijos:
ng generate component components/charts/N1CEDSP nombre-del-componente --skip-tests --standalone=false