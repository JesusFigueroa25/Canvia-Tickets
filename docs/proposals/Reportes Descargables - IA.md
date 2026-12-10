Anteriormente implemente 4 reportes descargables, en imágenes, en Incidentes Consolidados, los implemente en:
Report 1 (Gráficos Principales)
Report 2 (Empresa)
Report 3 (Empresa Seleccionada)
Report 4 (Alertas)

Reporte	Nombre del reporte	Componente Angular	Sección del dashboard
R01	Análisis de Tickets Mensuales	app-incident-monthly-report	Gráficos Principales
R02	Análisis de Tickets por Proyecto	app-incident-project-report	Empresa
R03	Tickets por Mes — Proyecto Seleccionado	app-incident-project-monthly-report	Empresa
R04	Análisis de las Alertas Recurrentes	app-incident-recurring-alerts-report	Alertas

En cada reporte coloque Principales Hallazgos, Conclusiones y Recomendaciones, e hice que los genero con puro código TypeScript.
Y ahora quiero añadir la opción de que lo genere con IA, y lo implementaremos en el backend Incidentes Consolidados, y después el fronted lo llamara y los mostrara en los respectivos reportes.
Ojo, aquí quiero aplicar la lógica de que si la OPENAI_API_KEY esta invalida o revocada, ósea que ocurra un error en la llamada de la API, entonces que lo genere con TypeScript.
En el backend de Incidentes Consolidados, hay una implementación de IA , que te puedes guiar para que sepas como use la API y asi.

Contexto: 
- Backend Incidentes Consolidados.
- Componente Incidentes Consolidados
- Componentes de los 4 reportes
- Fronted, Service y model
- Las 4 primeras imágenes de los 4 reportes
- Y las ultimas 4 imágenes de las referencias de como se verían "Principales Hallazgos, Conclusiones y Recomendaciones"
- El .md de la implementación de los reportes descargables

Pasos:
0 Analizar la información, el PRD, la rama git, y decirme si entiendes el alcance
1 Implementaremos los nuevos endpoints en el backend
2 Una vez validado, actualizaremos el Service y model
3 Me generaras los archivos de los componentes de reporte actualizado