# CANVIA — Fase 2: API de rendimiento por resolutor (Tickets/Horas)

Rama objetivo: `feat/rendimiento-resolutor-horas`  
Adenda a API_CONTRACT.md (el documento maestro no se sobrescribe; integrar en F5).
Estado: implementación en archivos adjuntos; pruebas locales sintéticas ejecutadas. Pendiente ejecución sobre aplicación completa y SQL Server.

## Rutas

Para cada uno de los seis prefijos `incident-consolidated`, `requirement-consolidated`, `task-consolidated`, `change-consolidated`, `incident-sla`, `requirement-sla`:

- GET /{prefijo}/rendimiento-resolutores: pagina=1, tamano=20 (1–100).
- GET /{prefijo}/tickets-por-resolutor: tamano=5 (1–20).

Nuevo parámetro opcional **metrica**: `tickets` (predeterminado) | `horas`. Valores inválidos HTTP 422. El OpenAPI expone ambas variantes de respuesta. Los límites históricos de nombre_resolutor se conservan (150 caracteres donde el módulo ya lo exige, 300 como límite adicional en Horas donde no existía). Los nombres observados en S06 no superaban 36 caracteres. Los contratos históricos de Tickets, incluidos los propios de Incidentes Consolidados, mantienen exactamente sus campos, sin campos adicionales ni cambios en la rama histórica de consulta/servicio. La ausencia de metrica en el JSON de respuesta indica el contrato histórico Tickets.

Ejemplo (métrica Horas):

```http
GET /requirement-consolidated/rendimiento-resolutores?desde=2026-10-01&hasta=2026-10-31&grupo_resolutor=GRUPO%20A&metrica=horas
```

## Campos en Horas

| Campo | Significado |
|---|---|
| metrica | "horas" |
| total_general_segundos / total_general_horas | Total del universo filtrado antes de página/Top; HH=segundos/3600 |
| total_general | 0 reservado (campo histórico de tickets; nunca representa HH) |
| resolutores[].total_segundos / total_horas | Acumulado por autor RT |
| resolutores[].total_tickets | 0 reservado |
| mensual[].segundos / horas / tickets | Matriz mensual; tickets reservado 0 |
| totales_mensuales | Global por mes, tanto tabla como gráfico Horas |
| periodos | Meses observados en resultado filtrado y orden cronológico; faltantes de cada fila 0 |
| total_resolutores | Autores del resultado después de filtro seleccionado y antes de página/Top |
| opciones_resolutores | Etiquetas RT del agregado previo a selección, sin recorte por página o Top N |
| identidades_resolutores | Correspondencia inversa para el padre Angular; no genera opciones de catálogo |
| resolutores[].identidad | Metadato de la misma identidad para cada fila |
| estado_resolutor | todos / exacta / unica / ambigua / sin_correspondencia |
| resolutor_horas | Autor RT resuelto o null |
| candidatos_resolutor | Etiquetas candidatas, nunca selección arbitraria |
| pagina/tamano/total_paginas | Tabla únicamente |
| limite | Gráfico únicamente |

HH y segundos son números JSON; los acumulados y el ranking se construyen en Decimal, sin redondeo por acción. Angular mostrará dos decimales y duración a partir de segundos en F3.

Ejemplo sintético de identidad en una fila:
```json
{
  "nombre_resolutor": "Ana Perez Soto",
  "nombre_resolutor_asignado": "Perez Soto,Ana",
  "estado_asignado": "unica",
  "candidatos_asignados": ["Perez Soto,Ana"]
}
```

## Filtros y selección global

- Horas consulta exclusivamente Report Times para duración. Vincula acciones mediante EXISTS sobre Ticket_ID del módulo y tipo aprobado (Incident, Service Request, Task Ticket, Change Request). En SLA, solo IDs de su tabla.
- Aplicar filtros vigentes de cada repositorio (proyecto, exclusiones, prioridad, estado, categorías, motivos, Ticket ID, condiciones SLA aplicables). Retirar fecha del ticket, periodo y resolutor asignado exclusivamente de la copia usada para el universo Horas. Reaplicar desde/hasta/periodo a Action_Start_Date. Fin inclusive por día, implementado como fecha siguiente exclusiva.
- Grupo se aplica al ticket y al RT; Incidentes/Requerimientos/Tareas Consolidados conservan lista repetida de grupos; Cambios y SLA conservan el parámetro de grupo único. No se modifica la semántica histórica.
- Segundos >= 0; nulos/negativos sin imputación. Cada acción entra una vez mediante EXISTS. No simultaneidad, regularización manual, PAM ni V3.
- Se conserva el nombre original del autor. Una etiqueta RT exacta selecciona únicamente esa etiqueta. Para traducir un asignado, usar clave de tokens completos con repeticiones, normalización de mayúsculas, tildes vocálicas, espacios, coma y U+200C; mantener Ñ y no eliminar nombres/apellidos. Componentes RT y aliases explícitos del catálogo aportan evidencia. Ambigüedad/conflicto => no atribución automática. Catálogo no introduce opciones ni elimina personas, jefaturas, inactivos o autores de otras torres según su condición administrativa. Si hay acciones reales en el universo, cuentan.
- El parámetro existente `nombre_resolutor` representa la selección de la misma identidad. No existe un filtro de autor local independiente. Las opciones de Horas incluyen exclusivamente autores del agregado filtrado previo a la selección, incluso sin etiqueta asignada.
- F3: conservar el valor original seleccionado y enviar a los demás endpoints el nombre asignado confirmado. Para seleccionar desde Horas, usar `identidad.nombre_resolutor_asignado` si `estado_asignado=unica`; para Horas usar el nombre exacto RT. Si no hay candidato, conservar etiqueta RT y no quitar filtro; informar ausencia de equivalencia. Si se presentan varias etiquetas históricas de asignado (aunque sean variantes tipográficas), ofrecer elección explícita o mostrar aviso, no hacer OR ni escoger arbitrariamente. La consulta Tickets no cambia de colación ni de igualdad por este nuevo contrato. En modo Tickets, la selección ya existente se envía directamente a Horas para traducirla; si no se resuelve, resultado vacío y aviso. No convertir ausencia/ambigüedad a Todos.
- `Sin especificar` representa acciones sin nombre usable; no es una persona. En no seleccionado, esas acciones cuentan en el total sin atribuirlas.

## Caché

Operación existente `resolutores_agregado` con params distintivos de Horas y namespace por módulo:

```text
incident_consolidated_resolutores_horas
requirement_consolidated_resolutores_horas
task_consolidated_resolutores_horas
change_consolidated_resolutores_horas
incident_sla_resolutores_horas
requirement_sla_resolutores_horas
```

Añadir explícitamente los seis nombres a la lista existente de `CANVIA_CACHE_MODULES` para habilitar. No reemplazar los módulos que ya estén activos ni cambiar TTL/presupuestos/flags globales. Se requiere coherencia del módulo según su fase, coherencia de Report Times (PHASE14) y detección SQL activa; si no, bypass específico de Horas. Mantener el scope autorizado de cada módulo. La versión de importación se verifica con el mecanismo local/durable y SQL de auditoría existente; se agregan dependencias de RT y de la tabla de origen. El catálogo se consulta al construir la respuesta; no forma parte del agregado cacheado. La caché base conserva filtros y fechas, excluye selección/página/Top; la selección se aplica después de leer el agregado. No se almacena una respuesta paginada como total. Consultas de alta cardinalidad conservan el bypass existente.

No se ha ejecutado una importación de Report Times desde el entorno de entrega. La prueba real de importación/coherencia se hará en el entorno del usuario, sin reiniciar ETL ni provocar importaciones innecesarias.

## Pruebas

- Unitarias de identidad/contrato, agregación: 19 ejecutadas satisfactoriamente en snapshot.
- Cache-aside, aislamiento y dependencias: 5 ejecutadas satisfactoriamente con bootstrap simulado de módulos faltantes, sin SQL ni importación.
- 12 rutas / OpenAPI, respuesta Tickets, Horas y rechazo 422: verificadas en una ASGI aislada usando el código de los controladores y dependencias/servicios simulados. Prueba completa test_resolutor_horas_swagger.py pendiente en el proyecto real.
- Compilación de consultas con dialecto MSSQL real y pruebas HTTP: pendientes en el entorno completo. En el contenedor de entrega no está SQLAlchemy ni el repositorio íntegro.
- S01–S06 no se repiten.

Ejecutar desde Gestión_tickets:

```powershell
py -m unittest discover -s test -p "test_resolutor_horas.py" -v
py -m unittest discover -s test -p "test_resolutor_horas_cache.py" -v
py -m unittest discover -s test -p "test_resolutor_horas_integracion.py" -v
py -m unittest discover -s test -p "test_resolutor_horas_swagger.py" -v
py test/validar_resolutores_horas_http.py --modulo requirement-consolidated --grupo "BASE DE DATOS Y EBS"
py test/validar_resolutores_horas_http.py --modulo todos
```

El segundo comando HTTP utiliza mayo 2026 para SLA y octubre 2026 para Consolidados, según evidencia de cobertura; sin grupo analiza todos los grupos. Acepta --desde y --hasta, --grupo repetible para los tres Consolidados compatibles, --resolutor y --timeout.
