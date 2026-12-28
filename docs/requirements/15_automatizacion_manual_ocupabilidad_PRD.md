# PRD 15 — Automatización Manual de Importaciones de Ocupabilidad

## 1. Información general

- Proyecto: Gestión de Tickets CANVIA.
- Módulo: Centro de Automatizaciones / Ocupabilidad.
- Investigación inicial: 21/12/2026.
- Actualización: 25/12/2026.
- Estado: implementado y validado funcionalmente en Windows y Red Hat.
- Referencia Git revisada: main, commit 06bf6ed.
- Documento sustituido: PRD_Fase_0_Investigacion_Jaspersoft_Ocupabilidad.md.
- Referencias relacionadas: PRD 10, PRD 11 y PRD 12.
- Fase 7 (automatización programada): fuera del alcance de este documento.

## 2. Contexto y problemática

La actualización de Ocupabilidad requería que el operador ingresara a ServiceAide, abriera Jaspersoft, configurara los filtros, descargara dos archivos Excel y los importara individualmente en CANVIA.

El procedimiento era repetitivo, dependía de una sesión autenticada y requería intervención en diferentes aplicaciones.

## 3. Objetivo

Automatizar bajo demanda la descarga, validación e importación de los dos reportes de Ocupabilidad desde el Centro de Automatizaciones de CANVIA.

Reutilizar los ETL existentes, conservar la intervención humana para Microsoft SSO/MFA y garantizar que el operador pueda consultar los resultados y la auditoría de cada importación sin ejecutar comandos manualmente durante la operación habitual.

## 4. Fuentes de información

| Reporte Jaspersoft | Filtro de fecha | Tabla SQL Server |
|---|---|---|
| Ocupabilidad - En Proceso | B.Action End Date | dbo.tickets_report_times |
| Ocupabilidad - Tiempo Manual | B.Date_Work_Created | dbo.tickets_manual_updates |

Se conservan los demás filtros originales de cada vista. El formato de exportación es Excel sin paginar (.xlsx), identificado por xlsxNoPag.

La solución utiliza el flujo autenticado de Jaspersoft mediante Playwright, Chromium persistente y solicitudes HTTP asociadas a la sesión. No debe confundirse con una API REST oficial independiente ni con una cuenta de servicio sin MFA.

## 5. Flujo funcional

1. El operador ingresa al Centro de Automatizaciones.
2. Conecta o reautentica ServiceAide.
3. Completa Microsoft SSO/MFA cuando sea requerido.
4. Verifica el acceso a ServiceAide y al catálogo de reportes Jaspersoft.
5. Selecciona las fechas Desde y Hasta.
6. Elige validar o confirma la importación real en SQL Server.
7. El worker descarga ambos reportes, verifica los archivos y reutiliza los ETL correspondientes.
8. Se importan secuencialmente En Proceso y Tiempo Manual.
9. Se verifican ambos registros de auditoría SQL Server.
10. Se registran los resultados individuales y se actualiza la caché afectada.
11. Se eliminan los archivos temporales.
12. El operador consulta el historial o cierra sesión.

## 6. Reglas de negocio

### 6.1 Fechas y exportación

- Formato de entrada: DD-MM-AAAA.
- El rango Desde debe ser anterior a Hasta.
- En el flujo manual actualmente publicado, ambos extremos se construyen con hora 00:00:00. No asumir que se incluye todo el día final.
- El alcance de medianoche deberá revisarse por separado si se requiere incluir el día Hasta completo.
- Se genera un clientKey de la vista autenticada; no reutilizar claves de ejecución fijas.
- Nombres de exportación: proceso_DD-MM-AAAA_N.xlsx y manual_DD-MM-AAAA_N.xlsx.
- No sobrescribir archivos ni importar si falta alguno de los dos reportes.

### 6.2 Importación y auditoría

- Modo validar: descarga y verifica los archivos mediante los parsers de los ETL, sin importar en SQL Server.
- Modo importar: requiere habilitación de la capacidad de importación y confirmación del operador desde la interfaz.
- Se reutilizan los servicios tickets_report_times_service y tickets_manual_updates_service.
- No cambiar la granularidad ni las reglas de duplicados existentes de cada ETL. En Report Times, las intervenciones válidas repetidas de un ticket se conservan conforme a la lógica de eventos.
- Cada reporte conserva sus conteos de filas, nuevos, modificados, sin cambios, rechazados y tickets distintos.
- La importación de ambos reportes no es una única transacción atómica. Ante un fallo parcial o resultado incierto, revisar auditoría antes de reintentar.
- La tabla import_run se consulta por auditoria_id, en una sesión SQL independiente posterior al commit.
- No sumar tickets distintos de ambos reportes sin deduplicar entre fuentes.

### 6.3 Memoria caché

- Reutilizar el mecanismo de invalidación selectiva de CANVIA y su mapa de dependencias.
- Invalidar las entradas afectadas tras importaciones confirmadas con registros nuevos o modificados.
- Conservar la caché cuando no existan cambios.
- Detectar importaciones auditadas confirmadas en SQL Server entre Windows y Linux, sin compartir memoria RAM ni sincronizar archivos SQLite.
- La detección aplica a las fuentes de Ocupabilidad auditadas; no garantiza detectar cualquier UPDATE directo ajeno al flujo ETL.
- No requerir reinicios manuales de FastAPI ni esperar el vencimiento del TTL para actualizar los resultados.

## 7. Arquitectura técnica

Angular → FastAPI → SQLite de automatizaciones → Worker Python → Chromium/Playwright → Jaspersoft → Excel temporal → ETL existente → SQL Server → Auditoría y caché → Historial en Angular.

### Componentes

- Angular: control de sesión, fechas, estado del worker, historial y navegador remoto.
- FastAPI: API de automatizaciones, validación, cola de ejecución y administración del worker.
- SQLite: configuración, cola, estado, historial, comandos y heartbeat local.
- Worker: autenticación interactiva, descarga, validación, importación y recuperación.
- SQL Server: datos de negocio, staging, auditoría de importaciones y origen de detección de cambios.
- Red Hat: Chromium, Xvfb, VNC local y visor remoto HTTPS/WebSocket integrado en Angular.

## 8. API implementada

Prefijo: /automatizaciones.

| Método | Endpoint | Función |
|---|---|---|
| GET | /estado | Estado del worker y sesión |
| POST | /sesion | Login, verificar o logout |
| POST | /ejecutar | Encolar ejecución manual |
| GET | /historial | Consultar ejecuciones y resultados |
| GET | /coherencia-cache | Diagnóstico de caché |
| GET | /config | Consultar configuración |
| PUT | /config | Actualizar configuración |

El navegador remoto utiliza /automatizaciones/navegador:

- GET /estado.
- POST /conectar.
- POST /desconectar.
- WebSocket /ws.

La configuración de horarios existe en la arquitectura compartida, pero la operación programada corresponde a la Fase 7.

## 9. Archivos principales

### Backend (Gestión_tickets/)

- run_automations.py
- app/controllers/automatizaciones_controller.py
- app/controllers/automatizaciones_remote_controller.py
- app/schemas/automatizaciones_schema.py
- app/schemas/automatizaciones_remote_schema.py
- app/repositories/automatizaciones_repository.py
- app/repositories/import_run_repository.py
- app/services/automatizaciones_service.py
- app/services/automatizaciones_remote_service.py
- app/services/ocupabilidad_importacion_service.py
- app/services/tickets_report_times_service.py
- app/services/tickets_manual_updates_service.py
- app/etl/tickets_report_times_etl.py
- app/etl/tickets_manual_updates_etl.py
- app/integrations/serviceaide/ocupabilidad_downloader.py
- app/automations/engine.py
- app/automations/runtime.py
- app/automations/store.py
- app/automations/supervisor.py
- app/automations/audit.py
- app/automations/temporary_exports.py
- app/automations/remote_access.py
- app/automations/rfb_auth.py
- app/core/cache.py
- app/core/cache_coherence.py
- app/core/cache_dependencies.py
- app/core/cache_sql_coherence.py
- app/core/config.py
- app/main.py
- requirements.txt

### Frontend (fronted-tickets/src/app/)

- components/pages/automatizaciones/automatizaciones.ts
- components/pages/automatizaciones/automatizaciones.html
- components/pages/automatizaciones/automatizaciones.css
- components/pages/automatizaciones/automatizaciones.utils.ts
- components/pages/automatizaciones/remote-browser-dialog/remote-browser-dialog.ts
- components/pages/automatizaciones/remote-browser-dialog/remote-browser-dialog.html
- components/pages/automatizaciones/remote-browser-dialog/remote-browser-dialog.css
- components/pages/automatizaciones/remote-browser.utils.ts
- models/automatizaciones.ts
- services/automatizaciones.service.ts
- app-routing-module.ts
- app-module.ts

Estos archivos son inventario de la arquitectura actual, no una lista de cambios de un único commit.

## 10. Seguridad y recuperación

- Mantener SSO/MFA bajo control del operador autorizado. No guardar contraseñas ni tokens en Git.
- Habilitar la importación y acciones de sesión mediante configuración explícita del entorno.
- El visor remoto debe estar restringido a operadores autorizados, con JWT, origen permitido, reserva temporal de conexión y VNC limitado a loopback. En el código actual la protección del router principal por operador se activa cuando el visor está habilitado; esto no sustituye validar las restricciones del servidor.
- Impedir ejecuciones simultáneas incompatibles y controlar la exclusión del worker.
- Informar sesión expirada, errores de acceso, importaciones parciales y auditorías no verificadas.
- No reintentar automáticamente una importación de estado incierto.
- Excluir del repositorio Excel reales, perfiles de Chromium, cookies, secretos, archivos SQLite operativos y paquetes de despliegue.

## 11. Implementación y evidencias

| Etapa | Estado |
|---|---|
| Fase 0 — Investigación de Jaspersoft | Completada; se implementó el flujo autenticado de exportación |
| Descarga, validación e importación mediante ETL | Implementadas |
| Orquestación, historial y gestión de sesión | Implementadas |
| Fase 6.4 — Centro de Automatizaciones manual | Validada localmente |
| Fase 7 — Automatización programada | Pospuesta; se documentará por separado |
| Fase 8 — Navegador remoto ServiceAide | Validada en producción el 24/12/2026 |
| Detección de cambios de caché por auditoría SQL | Validada en el alcance probado |

### Resultados registrados

| Validación | Resultado |
|---|---|
| Pruebas locales de Fase 8.5 | 201/202 aprobadas; 1 omitida por entorno, 0 fallidas |
| Validaciones funcionales locales | 12/12 |
| Importación local #19 | 2,561 filas; 552 nuevas; 45 modificadas; 0 rechazadas |
| Primera importación en Red Hat #1 | 2,826 filas; 265 nuevas; 88 modificadas; 0 rechazadas; 98 segundos |
| Validaciones funcionales de Fase 8 en producción | 15/15, según cierre del chat |
| Pruebas del detector de caché SQL | 57/57, según cierre del chat |
| Ejecución #5 de caché | 53,004 filas; 2,070 modificadas; 0 rechazadas |
| Reconstrucción y reutilización de caché Linux | MISS 21 → 29 → 29; HIT 49 → 49 → 79; mismo PID |

Las evidencias anteriores corresponden a entornos y escenarios específicos; no constituyen una nueva ejecución de pruebas. Git confirma los archivos publicados, pero no demuestra por sí solo el hash exacto desplegado. La procedencia Windows de la ejecución #5 quedó pendiente de confirmar formalmente en el chat.

## 12. Criterios de aceptación

- [x] Autenticación y verificación de ServiceAide.
- [x] Descarga de ambos reportes Excel sin paginar.
- [x] Importaciones mediante los ETL existentes.
- [x] Registro y verificación de auditoría independiente por reporte.
- [x] Historial, estado del worker y cierre de sesión.
- [x] Limpieza de archivos temporales.
- [x] Operación manual en Windows y Red Hat.
- [x] Navegador remoto integrado en CANVIA.
- [x] Coherencia de caché en los escenarios comprobados.
- [ ] Confirmar y documentar el tratamiento del límite superior de fechas manual.
- [ ] Consolidar evidencia de la versión desplegada y revisión general de seguridad del servidor.

## 13. Fuera de alcance

- Automatización programada y ejecución desatendida diaria (Fase 7).
- Gestión automática de MFA o credenciales.
- Rediseñar los ETL de Ocupabilidad.
- Reimplementar el motor de caché general.
- Modificar las vistas ad hoc de Jaspersoft.
- Garantizar detección de modificaciones directas no auditadas en SQL Server.

## 14. Referencias de evidencia

- [Repositorio: versión revisada de main (06bf6ed)](https://github.com/JesusFigueroa25/Canvia-Tickets/tree/06bf6edda679da835459acfd14fe57cdcdba287e).
- [Cierre de Fase 6.4](https://chatgpt.com/c/6b28566c-436c-83e8-8a1b-dff76907f52c?messageId=cbdbdaa7-7671-4911-be3d-334adb37b1d7).
- [Primera importación en Red Hat](https://chatgpt.com/c/6b28566c-436c-83e8-8a1b-dff76907f52c?messageId=2d1f461a-43c3-4ab4-9129-d437d7424c9a).
- [Cierre de Fase 8](https://chatgpt.com/c/6b28566c-436c-83e8-8a1b-dff76907f52c?messageId=4fed7f8a-dcd0-403b-950b-9c39c44d56ae).
- [Cierre validación de caché](https://chatgpt.com/c/6b28566c-436c-83e8-8a1b-dff76907f52c?messageId=d2aca431-d485-4be8-969f-0712c215e60f).

## 15. Cierre y mantenimiento documental

La investigación original queda sustituida por este PRD, que documenta la solución manual bajo demanda implementada y validada. Mantener la Fase 7 como alcance independiente. Registrar los cambios posteriores en Git y actualizar INDEX.md, API_CONTRACT.md, PROJECT_STATE.md, DEPLOYMENT.md y TEST_PLAN.md según corresponda.