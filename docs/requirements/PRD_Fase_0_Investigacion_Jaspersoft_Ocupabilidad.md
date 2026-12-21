# PRD — Fase 0: Investigación de automatización de importaciones de Ocupabilidad

**Proyecto:** CANVIA — Gestión de Tickets  
**Estado:** Investigación pendiente; propuesta sin validar  
**Fecha:** 21/12/2026  
**Rama indicada por Jesús:** `docs/investigacion-automatizacion-ocupabilidad` (no verificada en este entorno)  
**Participantes:** Jesús y ChatGPT.  
**Destino previsto:** carpeta `requirements` del repositorio, para copia manual por Jesús.

## 1. Resumen y problema

Actualmente Jesús entra a ServiceAide/Jaspersoft, filtra dos vistas ad hoc de Ocupabilidad, exporta cada una a Excel y las carga en las respectivas tarjetas de Importaciones de CANVIA. El proceso es repetitivo y depende de acciones en el navegador y de sesiones activas.

La fase 0 busca determinar, mediante documentación y evidencias sanitizadas, si es viable obtener ambos Excel mediante HTTP desde una integración autorizada y, posteriormente, alimentar el ETL existente de CANVIA. La implementación se decidirá en una fase posterior. La alternativa de navegador automatizado queda sujeta al resultado de la investigación.

## 2. Objetivos y límites

### Objetivo principal

Determinar si puede obtenerse, bajo demanda, cada Excel completo, con los filtros y la estructura equivalentes a los exportados manualmente, y establecer qué autenticación, permisos y conectividad se necesitan.

### Objetivos específicos

1. Identificar recursos estables, versión y capacidades disponibles de Jaspersoft/ServiceAide.
2. Identificar cómo se aplican los filtros, se ejecutan las vistas y se exporta el XLSX sin paginar.
3. Verificar si existe una API documentada y autorizada para los recursos concretos; distinguirla de solicitudes internas del navegador.
4. Evaluar conectividad y autenticación desde el entorno que ejecutaría la integración.
5. Identificar, mediante revisión posterior del código actual, cómo reutilizar los ETL, sus contratos y el resultado por módulo.
6. Recomendar la siguiente fase y documentar incertidumbres, riesgos y evidencia.

### Fuera del alcance de fase 0

- Implementar endpoints, frontend, scripts de automatización, servicios, tareas programadas o despliegues.
- Crear skills, agentes, subagentes o depender de ellos: la investigación se hará con ChatGPT y Jesús.
- Importar en producción, modificar datos o configuración, cambiar/guardar vistas ad hoc, guardar nuevas vistas o crear reportes en Jaspersoft. Cualquier cambio requiere alcance y autorización posteriores.
- Compartir credenciales, cookies, tokens, datos reales de tickets o capturas de red sin sanitizar.

Abrir las vistas, aplicar filtros de forma temporal y exportar por la interfaz para observar el proceso forma parte de la investigación. No guardar cambios de las vistas.

## 3. Contexto observado y aportado

| Elemento | Información | Estado |
|---|---|---|
| Búsqueda | `https://csm3.serviceaide.com/reportservice/flow.html?_flowId=searchFlow&mode=search&searchText=Ocupabilidad` | Proporcionada y visible en captura; requiere sesión. |
| Fuente proceso | Vista ad hoc **Ocupabilidad - En Proceso** | Visible en captura. |
| Fuente manual | Vista ad hoc **Ocupabilidad - Tiempo Manual** | Visible en captura. |
| En proceso | Filtro `B.Action End Date` con operador «está entre»; también se observa `A.act_name = Accept Assignment`. | Visible; conservar los demás filtros. |
| Manual | Filtro `B.Date_Work_Created` con operador «está entre»; se observa otro filtro de tiempo con nombre truncado. | Fecha identificada por el flujo aportado; verificar la configuración completa del otro filtro. |
| Destino CANVIA | `https://10.100.18.201/canvia/importaciones` | Dirección privada; Jesús indica que requiere VPN. Es una ruta de interfaz, no se ha identificado un endpoint ETL. |
| Selección de módulos | `manual` para **Tickets Ocupabilidad - Tiempo Manual** y `proceso` para **Tickets Ocupabilidad - En Proceso**. | Según flujo previo; las tarjetas específicas no se ven en la captura parcial de importaciones. |
| Exportación | **Microsoft Excel (.xlsx)**, no **Microsoft Excel: paginado**. | Requisito del flujo. |
| Procesamiento | CANVIA recibe los archivos y ejecuta su ETL interno. | Indicado por Jesús; contratos internos no revisados. |

Las URLs de vistas incluyen `_flowExecutionKey=e5s1` y `_flowExecutionKey=e6s1`. Son claves de ejecución asociadas al flujo del navegador y posiblemente a la sesión; **no deben tratarse como identificadores permanentes de recurso ni incorporarse al código**. La correspondencia de cada URL con cada vista debe verificarse en la sesión, ya que el texto aportado repite «en proceso».

Las capturas muestran fechas históricas de ejemplo. El procedimiento compartido usa desde el primer día del mes hasta la fecha de ejecución. Falta decidir y verificar las horas exactas, zona horaria y si el límite superior incluye todo el día. La prueba previa hasta las 00:00 no demuestra que incluya el resto de ese día.

## 4. Flujo actual y flujo futuro deseado

### Flujo actual

1. Jesús inicia sesión en ServiceAide y abre el repositorio de Jaspersoft.
2. Abre cada vista ad hoc y aplica el rango solicitado sin alterar otros filtros.
3. Exporta cada vista como Excel sin paginar y guarda ambos archivos.
4. En CANVIA selecciona cada archivo en su tarjeta correspondiente y verifica la selección.
5. Previa confirmación para producción, inicia las dos importaciones; observa su ejecución y anota el resultado individual.

Se indicó una prueba del 20/12/2026 con 6.108 filas procesadas en Manual y 23.324 en Proceso, sin nuevas ni modificadas. Es evidencia de una ejecución previa comunicada, no garantía de equivalencia, de idempotencia ni de seguridad concurrente para futuras ejecuciones.

### Flujo futuro propuesto, sujeto a validación

1. Usuario solicita ejecución bajo demanda e indica o confirma el período.
2. Una integración autorizada obtiene ambos Excel desde Jaspersoft o una alternativa aprobada.
3. Se valida cada archivo, se identifica su tipo y se muestra un resumen.
4. El usuario confirma la importación en producción.
5. CANVIA reutiliza el ETL, si la revisión del código demuestra que es viable, y muestra resultados separados.

La concurrencia entre ambos módulos se mantiene como comportamiento deseado, sujeto a validar contratos, conexiones, bloqueos y seguridad del ETL. Una falla parcial se informa por módulo; no se reimporta automáticamente el que ya completó.

## 5. Nombres de archivos

Patrones solicitados: `manual_fecha_nrointento.xlsx` y `proceso_fecha_nrointento.xlsx`. Ejemplos proporcionados: `manual_21-dic_1.xlsx` y `proceso_21diciembre2026_1.xlsx`.

**Decisión pendiente:** elegir un formato único de fecha (por ejemplo, `YYYY-MM-DD`), definir cómo se asigna el número de intento y cómo se controla la concurrencia. Los ejemplos anteriores tienen formatos distintos y no se consideran una especificación uniforme. No sobrescribir archivos existentes. Verificar si el ETL depende del nombre antes de fijar el patrón definitivo.

## 6. Investigación de Jaspersoft y HTTP

### 6.1 Lo que está documentado y lo que aún falta probar

La documentación oficial de Jaspersoft describe:

- Exportación de vistas ad hoc en Excel paginado y Excel, entre otros formatos [1].
- Servicios REST para ejecutar reportes y obtener resultados XLSX sincrónicamente [2] o mediante una ejecución asíncrona con consulta de estado y descarga [3].
- Controles de entrada que pueden corresponder, entre otros recursos, a `adhocDataView` [4]. Esto no demuestra que los filtros ad hoc visibles sean controles de entrada ni que se exporten directamente mediante el servicio de reportes.

**No está confirmado** que la versión de ServiceAide exponga esos servicios, su ruta base, que permita exportar directamente estas vistas ad hoc o que los resultados sean equivalentes al Excel manual. Versiones, permisos, autenticación, report units asociados, parámetros y restricciones del proveedor deben verificarse. No crear ni guardar un reporte asociado durante fase 0.

### 6.2 Hipótesis de integración

| Opción | Hipótesis | Qué comprobar | Condición para considerarla |
|---|---|---|---|
| A. API oficial | Existe un recurso admitido que produce ambos XLSX. | Exposición del servicio, URI estable, tipo de recurso, permisos, controles, XLSX y equivalencia. | Admitida por proveedor/organización y verificada en esta instancia. |
| B. Flujo HTTP interno | El navegador intercambia solicitudes de sesión para aplicar filtros y exportar. | Secuencia, dependencias de sesión, protección de solicitudes y permiso de uso. | Solo si el proveedor y la organización autorizan su uso; puede cambiar sin aviso. |
| C. Automatización del navegador | Puede reproducirse la operación manual. | Compatibilidad con SSO/MFA, sesión, selectores, descargas y entorno. | Alternativa si A no es viable; también requiere aprobación y pruebas. |
| D. Procedimiento manual | Continuar el flujo actual. | Disponibilidad y confiabilidad operativa. | Si no existe una integración autorizada y fiable. |

### 6.3 Modelo conceptual de una futura llamada

Un cliente backend autorizado podría autenticarse de la manera aprobada, identificar el recurso estable, enviar o seleccionar el rango en el mecanismo compatible, solicitar la generación, esperar su finalización y descargar el XLSX. Esto es un **modelo conceptual**, no una URL operativa ni una promesa de que sea posible con las vistas actuales. No se reutilizarán claves de flujo ni credenciales copiadas del navegador como solución permanente.

## 7. Procedimiento de investigación en Brave

Jesús realizará estas acciones desde su PC y sesión de trabajo. Trabajar con un rango reducido autorizado cuando sea posible; no guardar cambios del recurso ni importar en CANVIA durante esta fase.

1. Entrar a ServiceAide y abrir **Ocupabilidad - En Proceso**.
2. Pulsar `F12` y abrir **Network / Red**; activar **Preserve log / Conservar registro**.
3. Limpiar la lista de solicitudes; aplicar el rango. Esperar a que termine la carga y anotar qué solicitudes aparecen.
4. Exportar como **Microsoft Excel (.xlsx)** sin paginar; registrar las solicitudes nuevas, su orden y si se completa la descarga.
5. Repetir por separado para **Ocupabilidad - Tiempo Manual**, limpiando la lista antes de cada observación.
6. Para cada solicitud relevante, registrar solo información sanitizada: acción, método HTTP, ruta genérica con identificadores sensibles reemplazados, código de estado, tipo de contenido, duración aproximada, nombres de parámetros y sus tipos, y relación entre solicitudes. No asumir que una sola llamada corresponde a toda la exportación.
7. Si el resultado está en varias llamadas o se genera de forma asíncrona, documentar qué evento precede a la descarga y los estados observados sin copiar identificadores de ejecución reales.
8. Compartir primero una captura de la **lista de solicitudes**, previa revisión para ocultar URL sensibles, identificadores y datos. Si hace falta, solicitar una captura de **Headers** que muestre solo método, estado y ruta sanitizada. Repetir con cada vista.

**No enviar HAR, Copy as cURL, cabeceras completas, Request/Response completos, cookies, Authorization, CSRF, claves de sesión, identificadores de ejecución, nombres de clientes, registros de tickets ni capturas de datos sensibles.** Sustituirlos localmente por marcadores como `<REDACTADO>`. La descarga del Excel se mantiene local; compartir columnas o conteos agregados solo si está permitido y sin datos personales.

## 8. Comprobaciones técnicas y criterios de equivalencia

### Autenticación y permisos

- Identificar si hay SSO, MFA, redirecciones, caducidad de sesión y qué modalidad de integración aprueba el administrador/proveedor.
- Definir una identidad autorizada y una gestión de secretos aprobada. No pedir contraseñas por chat ni incluir secretos en código, repositorio o logs.
- Probar acceso solo con permisos asignados; no eludir controles ni convertir cookies extraídas en una solución productiva.

### Conectividad y despliegue

- Jesús usa VPN para acceder a CANVIA. Verificar por separado si el servidor backend CANVIA puede alcanzar Jaspersoft, DNS, proxy y reglas de salida corporativas; que la PC pueda conectarse no demuestra conectividad desde el servidor.
- La captura de CANVIA muestra una advertencia de conexión no segura; investigar la cadena del certificado y confianza TLS con el equipo responsable. No desactivar la verificación TLS como solución.
- Definir dónde se ejecutaría la integración y cómo recibe credenciales; todavía no se ha elegido.

### Comparación de resultados

Para **cada vista**, comparar con una exportación manual del mismo rango y configuración: formato XLSX válido y legible; nombres, orden y tipos esperados de columnas; recuento total; duplicados; valores vacíos; filtros adicionales; y, cuando esté autorizado, igualdad de claves y valores sobre una muestra o comparación local sin divulgar datos. Confirmar zona horaria y extremos de fechas con registros de frontera, incluyendo horas y precisión. Comprobar que no existan límites o truncamientos; tamaño y cantidad de filas por sí solos no prueban equivalencia.

### Integración futura con ETL

Revisar archivos actuales de Angular/FastAPI relevantes a Importaciones y Ocupabilidad para identificar rutas reales, contratos de carga, validaciones, gestión de errores, resultados, duplicados y concurrencia. No se afirma que el servicio sea reutilizable sin adaptación ni se inventan endpoints. Mantener los dos resultados independientes, la confirmación previa en producción y la ausencia de importaciones automáticas tras un fallo parcial.

## 9. Resultados y criterios de aceptación de la fase 0

La fase concluye con un informe que incluya:

1. Evidencia sanitizada por vista para filtros y exportación, con método, secuencia y limitaciones identificadas.
2. Tipo y URI estable de cada recurso, versión, permisos y método de autenticación aprobados, o bien constancia de que permanecen desconocidos.
3. Decisión sobre viabilidad de API oficial, flujo interno autorizado, navegador o proceso manual, con razones y evidencias; «no viable» o «pendiente de permisos» son resultados válidos.
4. Evidencia de conectividad desde el entorno previsto, o bloqueo explícito. No confundir disponibilidad desde PC con disponibilidad desde servidor.
5. Resultado por vista de la comparación con la exportación manual, incluidos límites de fecha y archivos completos, o pruebas pendientes documentadas.
6. Relación preliminar de las capas y contratos de CANVIA que requieren revisión; confirmación de que fase 0 no importó datos ni modificó código o vistas.
7. Recomendación y alcance de la siguiente fase, incluyendo riesgos, responsable y permisos requeridos.

No se considera demostrado que exista integración HTTP apta para producción hasta verificar autorización, autenticación, conectividad y equivalencia para ambas vistas.

## 10. Preguntas pendientes

1. ¿Cuál es la versión exacta de Jaspersoft y qué interfaces habilita ServiceAide?
2. ¿Cuáles son las URI estables y los tipos de los recursos? ¿Existen reportes asociados ya disponibles, sin crear ni modificar recursos?
3. ¿Los filtros de fecha son controles REST o filtros del editor ad hoc? ¿Cómo se conservan los demás filtros y la opción de duplicados?
4. ¿La exportación procesa todos los registros? ¿Existe límite, paginación o tiempo máximo?
5. ¿La fecha final debe ser medianoche del día seleccionado o incluir el día completo? ¿Qué zona horaria y precisión aplica la fuente?
6. ¿La organización autoriza la API, una cuenta de servicio o automatización de navegador? ¿Cómo se gestionará MFA o renovación de sesión?
7. ¿Desde qué máquina se ejecutará la solución y puede conectarse de forma confiable a ambos sistemas?
8. ¿Cuál será el formato único de fecha del nombre y cómo se asigna el intento?
9. ¿Qué componentes y reglas actuales de ETL hacen posible el procesamiento concurrente seguro y qué ocurre ante fallas o reintentos?

## 11. Fuentes oficiales para consulta

[1] Jaspersoft, editor y exportación ad hoc: https://docs.actian.com/jaspersoft/jasperreports-server/user-guide/adhoc/adhoc-data-source-selection/

[2] Jaspersoft, servicio de reportes sincrónicos: https://actiancorp.github.io/jaspersoft-docs/jasperreports-io/professional-user-guide/jasperreports-server-rest-api-reference/reports/

[3] Jaspersoft, servicio de ejecuciones asíncronas: https://actiancorp.github.io/jaspersoft-docs/jasperreports-server/rest-api-reference/reportexecutions/

[4] Jaspersoft, controles de entrada: https://actiancorp.github.io/jaspersoft-docs/jasperreports-server/rest-api-reference/jasperreports-server-rest-api-reference/inputcontrols/

La documentación puede corresponder a una versión distinta de la instalada. Confirmar versión y comportamiento antes de usarla como contrato.
