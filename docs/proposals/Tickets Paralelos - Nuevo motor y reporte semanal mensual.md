Hola. Implementaremos un nuevo alcance en el módulo de Tickets Paralelos del proyecto CANVIA.

Trabajaremos en la rama feat/motor-reporte-tickets-paralelos, creada desde main actualizado. Esta rama incluirá el nuevo motor de paralelismo, los ajustes del dashboard y el reporte descargable semanal y mensual. Antes de comenzar, verifica el estado de Git y conserva los cambios existentes.

1. Contexto actual
Actualmente el motor utiliza las tablas dbo.tickets_report_times, dbo.task_consolidated, dbo.incident_consolidated y dbo.requirement_consolidated para identificar el ticket padre y comprobar si su responsable coincide con el especialista que registró tiempo.

Los consolidados se importan mensualmente, lo que limita la actualización diaria de los resultados.

2. Nuevo objetivo
Modificar el motor de Tickets Paralelos para que utilice exclusivamente dbo.tickets_report_times como fuente SQL de los tickets y tiempos.

Campos principales:
- Ticket_ID
- Ticket_type
- Nombre_Resolutor
- Grupo_Resolutor
- Action_Start_Date
- Action_End_Date
El campo Nombre_Resolutor identificará al especialista que registró la atención. Ya no se validará su coincidencia con el responsable del ticket padre.

3. Nuevo reporte
Transformar el componente app-parallel-resolver-monthly-table en Reporte de Tickets Paralelos por Resolutor, tomando Ocupabilidad como referencia de diseño y funcionamiento.
- Vista semanal: columnas de lunes a domingo.
- Vista mensual: columnas por mes.
- Filas: resolutores.
- Valores: cantidad de tickets distintos en paralelo y horas de simultaneidad.
- Totales, buscador, filtros, paginación y pantalla completa.
- Exploración del detalle al seleccionar una celda.
- Reporte descargable PNG, semanal y mensual, con información actualizada diariamente.
4. Reglas de negocio pendientes de definir

Antes de implementar, debemos definir y validar:
- Tipos de tickets incluidos y tratamiento de las tareas sin consultar consolidados.
- Identificación de tickets distintos.
- Consolidación de acciones repetidas del mismo ticket.
- Detección de intervalos simultáneos de un mismo resolutor.
- Cálculo de horas de simultaneidad sin duplicar periodos superpuestos.
- Distribución de los tiempos que atraviesan días, semanas o meses.
- Totales, filtros, metadatos y catálogo de resolutores.
- Impacto de abandonar la regla de cartera propia en los indicadores actuales.
5. Contexto que proporcionaré
- Backend y frontend de Ocupabilidad, incluido su reporte descargable.
- Backend y frontend de Tickets Paralelos.
- Documento Markdown de la implementación de Ocupabilidad.
6. Fases de implementación

Fase 0: revisar exclusivamente los archivos relevantes, entender el motor actual e identificar impactos. No modificar código todavía.

Fase 1: definir conmigo las reglas de negocio y comparar resultados del motor actual y el propuesto mediante consultas de solo lectura en SQL Server.

Fase 2: modificar el backend y actualizar el endpoint GET /tickets-manual-updates/paralelos-resolutores para soportar ambas vistas y métricas. Evaluar compatibilidad con los demás componentes consumidores y, si conviene, proponer un endpoint separado. Ejecutar pruebas.

Fase 3: actualizar el modelo, service y componente padre de Tickets Paralelos después de validar el backend.

Fase 4: adaptar los componentes hijos afectados, especialmente la matriz por resolutor, y desarrollar el reporte PNG siguiendo el patrón de Ocupabilidad.

Fase 5: validar SQL, API, frontend, reporte descargable y regresiones de los gráficos y exploradores existentes.

Trabajaremos fase por fase. No avances a la siguiente hasta que confirme la anterior. Utiliza Git como referencia y distingue lo implementado, lo probado y lo desplegado.