Hola. Implementaremos tres nuevos filtros en el módulo de Ocupabilidad del proyecto CANVIA, tanto en backend como en frontend.

Trabajaremos en la rama feat/filtros-ocupabilidad-explorador, creada desde main actualizado, conservando los cambios locales existentes.

1. Filtros globales: Estado

En el componente padre app-ocupability:
- Incorporar un filtro de Estado con selección múltiple.
- Obtener los estados disponibles desde SQL Server, mediante el endpoint de filtros existente.
- Permitir seleccionar varios estados y limpiar la selección. Sin selección, mostrar todos los estados.
- Combinar el filtro con las fechas, prioridad y proyectos actuales.
- Aplicarlo a todos los KPIs, gráficos, tablas, exploradores, detalles por celda y reportes PNG semanales y mensuales.
2. Explorador de Tickets

En el componente hijo app-ocupability-ticket-explorer:
- Actualizar el buscador por Resolutor y el filtro por Tipo de ticket. Actualmente filtran únicamente la página visible; deben funcionar sobre todos los resultados desde el backend, antes de paginar.
- Buscar por nombre del especialista, considerando la identidad normalizada y los tickets atendidos por varios resolutores.
- Mostrar los tipos de ticket disponibles, con la opción Todos.
- Conservar el buscador por Ticket ID y permitir combinar los tres criterios.
- Actualizar los resultados, totales y paginación. Reiniciar a la primera página cuando cambie un filtro.
- Mantener el diseño compacto y el modo oscuro.
Los filtros de Resolutor y Tipo de ticket serán exclusivos del Explorador de Tickets. No afectarán los KPIs, gráficos, matrices ni reportes descargables del módulo.

3. Backend

Revisar y modificar los siguientes archivos:
Gestión_tickets/app/
├── controllers/
│   └── tickets_report_times_controller.py
├── schemas/
│   └── tickets_report_times_schema.py
├── services/
│   └── tickets_report_times_service.py
└── repositories/
    ├── tickets_report_times_repository.py
    ├── tickets_ocupabilidad_sql.py
    ├── tickets_ocupabilidad_explorador_sql.py
    └── tickets_ocupabilidad_drilldown_sql.py

Actualizar TicketsOcupabilidadFiltros para soportar estados: list[str]. Incorporar buscar_resolutor y tipo_ticket únicamente en las consultas del explorador.

La conciliación de tiempos automáticos y manuales debe realizarse antes de aplicar el filtro de Estado. Definir previamente qué estado se utilizará para las acciones automáticas, manuales autónomas y regularizadas, manteniendo coherencia con el drilldown. El Explorador de Tickets seguirá utilizando Report Times sin regularizaciones.

Revisar la caché para evitar reutilizar resultados correspondientes a filtros diferentes.

4. Endpoints

Actualizar los siguientes endpoints GET existentes bajo el prefijo /tickets-report-times/ocupabilidad:

Endpoint	Modificación
/filters-ocupabilidad	Catálogo de Estados y tipos de ticket
/kpis-ocupabilidad	Estado múltiple
/volumen-mensual	Estado múltiple
/ocupabilidad-resolutores	Estado múltiple
/ocupabilidad-proyectos	Estado múltiple
/ocupabilidad-resolutores-grafico	Estado múltiple
/ocupabilidad-proyectos-grafico	Estado múltiple
/tickets	Estado, Resolutor y Tipo de ticket
/tickets/{ticket_id}/intervenciones	Estado y coherencia con las acciones mostradas
/drilldown-resolutor	Estado múltiple
Conservar la compatibilidad de las consultas existentes sin filtros nuevos.

5. Frontend
fronted-tickets/src/app/
├── models/
│   └── tickets-report-times.ts
├── services/
│   └── tickets-report-times.service.ts
└── components/
    ├── pages/
    │   └── ocupability/
    │       ├── ocupability.ts
    │       ├── ocupability.html
    │       └── ocupability.css
    └── charts/Ocupability/
        └── ocupability-ticket-explorer/
            ├── ocupability-ticket-explorer.ts
            ├── ocupability-ticket-explorer.html
            └── ocupability-ticket-explorer.css

Revisar adicionalmente app-ocupability-ticket-explorer-dialog y app-ocupability-report, para garantizar que el detalle por celda y el PNG respeten el filtro global de Estado. Modificarlos solo si es necesario.

6. Fases de implementación
- Fase 0: revisar el contexto, Git y los archivos relevantes. Definir las reglas de negocio y confirmar el inventario definitivo de archivos.
- Fase 1: implementar los cambios del backend y validar mediante SQL Server y los endpoints de la API.
- Fase 2: actualizar conjuntamente el model, service, componente padre y componentes hijos afectados.
- Fase 3: validar filtros combinados, paginación, tickets con varios resolutores, caché, modo oscuro, detalle por celda y reportes PNG.
No modificar la lógica existente de cálculo de horas y regularizaciones ni otros módulos. Mantener las funcionalidades y ajustes visuales ya implementados.

Trabajaremos fase por fase. No modifiques código hasta que apruebe la Fase 0. Indícame primero qué archivos actualizados debo proporcionarte, en formato árbol. En cada entrega, proporciona un ZIP con únicamente los archivos modificados, completos y con sus rutas originales.

Commit sugerido: feat(ocupabilidad): agregar filtros de estado, resolutor y tipo de ticket

Pasos de implementación actualizados:
1. Fase 0: analizar los archivos, revisar Git, definir las reglas de negocio y generar el PRD en Markdown, incluyendo alcance, arquitectura, endpoints, archivos afectados y criterios de aceptación.
2. Fase 1: validar los nuevos filtros en SQL Server mediante consultas de solo lectura.
3. Fase 2: implementar el backend y validar los endpoints mediante Swagger.
4. Fase 3: actualizar conjuntamente el model, service, componente padre y componentes hijos afectados.
5. Fase 4: realizar las pruebas integrales del dashboard, explorador, modales, reportes PNG y caché.
Comenzaremos con la Fase 0. No avances a la siguiente fase hasta que apruebe el PRD.