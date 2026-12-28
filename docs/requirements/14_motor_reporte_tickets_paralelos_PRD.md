# PRD 14 — Nuevo motor y reporte de Tickets Paralelos

## 1. Información general

- Proyecto: Gestión de Tickets CANVIA
- Módulo: Tickets Paralelos
- Estado: Propuesto, pendiente de implementación
- Fecha: 25/12/2026
- Rama: feat/motor-reporte-tickets-paralelos
- Complejidad: Alta
- Referencias: PRD 08, PRD 10 y PRD 11.

## 2. Contexto y problemática

El motor actual utiliza las tablas tickets_report_times, task_consolidated, incident_consolidated y requirement_consolidated para identificar los tickets padre y verificar la coincidencia entre su responsable y el resolutor que registró tiempo.

Los consolidados se importan mensualmente, lo que limita la disponibilidad de información actualizada para generar reportes de tickets paralelos durante la semana.

## 3. Objetivo

Rediseñar el motor de Tickets Paralelos para depender exclusivamente de dbo.tickets_report_times como fuente SQL de tickets e intervalos de atención.

Implementar un reporte descargable en formato PNG, con vistas semanal y mensual, que permita consultar la cantidad de tickets atendidos en paralelo y las horas de simultaneidad por especialista, utilizando los datos actualizados de cada importación.

## 4. Fuente de datos

Tabla: dbo.tickets_report_times.

Campos principales:

| Campo | Finalidad |
|---|---|
| Ticket_ID | Identificación del ticket |
| Ticket_type | Tipo de ticket |
| Nombre_Resolutor | Especialista que registró la atención |
| Grupo_Resolutor | Grupo resolutor |
| Action_Start_Date | Inicio de la atención |
| Action_End_Date | Fin de la atención |

Report_Time_ID permitirá conservar la trazabilidad de las acciones originales.

Se eliminará la dependencia de las tablas consolidadas para identificar al responsable del padre. Nombre_Resolutor representa al actor de la atención, no necesariamente al propietario del ticket.

## 5. Reglas de negocio propuestas

- Detectar simultaneidad entre tickets distintos del mismo resolutor.
- Excluir intervalos inválidos o sin resolutor.
- Consolidar los intervalos superpuestos del mismo ticket para evitar duplicidades.
- Considerar un cruce únicamente cuando los intervalos se superpongan durante un tiempo positivo.
- Calcular las horas de simultaneidad mediante la unión de los periodos donde existan dos o más tickets activos, evitando el doble conteo.
- Recortar los intervalos según el rango seleccionado y dividir los tiempos entre los periodos correspondientes.
- Contabilizar tickets únicos por resolutor y periodo.
- Mantener trazabilidad hacia las acciones originales.

Ejemplo:

- Ticket A: 09:00–11:00.
- Ticket B: 10:30–12:00.

Resultado: 2 tickets paralelos, 1 cruce y 0.50 horas de simultaneidad.

### Decisiones pendientes de validar

- Inclusión y tratamiento de Task Ticket sin conocer el ticket padre.
- Tipos de tickets admitidos, identificación de tickets distintos y catálogo de resolutores.
- Definición definitiva de horas, coincidencias y periodos únicos.
- Metadatos y filtros disponibles sin los consolidados.
- Diferencias de resultados respecto al motor anterior.

Estas decisiones deberán quedar aprobadas en la Fase 1.

## 6. Requerimientos funcionales

### RF-01. Nuevo motor

Actualizar las consultas SQL y el procesamiento del backend para aplicar la nueva lógica de atención paralela.

### RF-02. Reporte por resolutor

Renombrar la tabla Resumen Mensual de Tickets Propios en Paralelo por Resolutor a Reporte de Tickets Paralelos por Resolutor.

- Vista semanal: columnas de lunes a domingo.
- Vista mensual: columnas por mes.
- Filas: resolutores.
- Métricas: cantidad de tickets distintos en paralelo y horas de simultaneidad.
- Última columna: total por resolutor.
- Última fila: total filtrado.
- Buscador, ordenamiento, paginación y pantalla completa.
- Mapa de calor e interacción con el explorador de tickets.

Los totales de tickets deberán calcularse sin duplicar aquellos presentes en varios periodos.

### RF-03. Reporte descargable

Generar un PNG semanal o mensual tomando como referencia el reporte de Ocupabilidad.

Debe conservar los filtros aplicados y representar todos los resolutores filtrados, independientemente de la página visible.

### RF-04. Integración del dashboard

Actualizar los KPIs, gráficos, tablas y exploradores afectados para que sean consistentes con la nueva lógica y terminología.

## 7. Requerimientos técnicos

### Backend

Controller: tickets_manual_updates_controller.py

Endpoint actual:
GET /tickets-manual-updates/paralelos-resolutores

Evaluar la ampliación del contrato para las vistas semanal y mensual. Si afecta a otros consumidores, utilizar un endpoint independiente compatible.

Revisar los services, repositories, schemas y mecanismos de caché del módulo.

### Frontend

- Actualizar el modelo y service.
- Actualizar el componente padre tickets-parallel-analysis.
- Adaptar parallel-resolver-monthly-table.
- Actualizar los componentes hijos afectados.
- Crear el componente de reporte descargable, siguiendo el patrón de Ocupabilidad.
- Mantener compatibilidad con el modo claro y oscuro.

## 8. Fases de implementación

| Fase | Alcance |
|---|---|
| 0 | Auditoría del contexto, Git y arquitectura actual |
| 1 | Definición de reglas y comparación SQL de ambos motores |
| 2 | Backend, API, caché y pruebas |
| 3 | Modelo, service y componente padre del frontend |
| 4 | Componentes hijos y reporte descargable |
| 5 | Pruebas integrales y validación final |

Cada fase deberá ser validada antes de avanzar a la siguiente.

## 9. Criterios de aceptación

- La detección no depende de tablas consolidadas.
- El nuevo motor no cuenta cruces entre acciones del mismo ticket.
- Las horas de simultaneidad no se duplican.
- Los resultados semanales y mensuales coinciden con las consultas SQL de validación.
- Los filtros, totales, exploradores y gráficos son coherentes.
- El reporte PNG coincide con los datos filtrados del dashboard.
- Una importación autorizada de Report Times actualiza los resultados sin reinicios innecesarios.
- Se superan las pruebas nuevas y las pruebas de regresión relevantes.

## 10. Fuera de alcance

- Modificar el ETL de Report Times sin una necesidad validada.
- Cambiar las reglas del módulo de Ocupabilidad.
- Alterar directamente datos de producción.
- Programar el envío automático del PNG.
- Realizar el despliegue antes de aprobar las pruebas.

## 11. Git

Rama: feat/motor-reporte-tickets-paralelos

Commit sugerido:
feat(parallel): renovar motor y generar reportes semanales y mensuales