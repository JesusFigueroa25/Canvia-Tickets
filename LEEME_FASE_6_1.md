# CANVIA — Fase 6.1 · Operación de automatizaciones, trazabilidad SQL y Aurora

Rama actual: `feat/centro-automatizaciones-frontend`. Este paquete contiene archivos nuevos y de reemplazo en las dos raíces ya existentes: `Gestión_tickets/` y `fronted-tickets/`. No contiene archivos de entorno, sesión, reportes Excel ni bases de datos. No ejecutar un instalador: copiar conservando las rutas. No cambiar ramas ni hacer commit hasta pasar las pruebas.

## Cambios

- FastAPI continúa en 8080; el router existente agrega `GET /automatizaciones/estado` y `POST /automatizaciones/sesion`. Angular consulta el estado cada 5 segundos. Un heartbeat del worker es distinto de la prueba de acceso a informes. Si no se observa heartbeat por 20 s, el worker se muestra no disponible. La comprobación remota tiene una ventana informativa de 5 minutos: no certifica acceso futuro. No se realizan consultas remotas cada 5 segundos. Se verifica al autenticar, a petición del usuario o al descargar satisfactoriamente.
- Con `CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS=1` en API y worker, Angular puede solicitar verificar, login y logout. El login **siempre** requiere completar Microsoft y Authenticator en el Chromium del worker. Las solicitudes y ejecuciones se serializan en SQLite. Logout usa el mecanismo probado, deja Chromium abierto y limpia cookies y caché HTTP solo después de observar salida. La liberación de licencia remota sigue sin verificarse.
- El worker consume el permiso existente `CANVIA_AUTOMATIONS_ALLOW_IMPORT=1` sin exigir el argumento CLI cada vez. `--solo-validar` fuerza el bloqueo de escritura. `--permitir-importacion` se conserva por compatibilidad y exige ese permiso. Las pruebas de importación no deben ejecutarse contra SQL real sin aprobación. Se conservan commits e invalidación de caché de fase 5.2.
- Los ETL devuelven `auditoria_id` (Eir_ID obtenido antes de confirmar). Un lector independiente verifica por ID, tipo, archivo, estados SUCCESS y conteos del registro ya confirmado en SQL Server. El resultado se guarda en el historial local como `auditoria: {id, estado, verificado_en}`. Fallar esa lectura NO implica rollback ni permite reintentar automáticamente. Los registros previos sin ID no se convierten en confirmados retrospectivamente.
- UI Aurora Soft conforme al DESIGN_SYSTEM y al patrón de Ocupabilidad: encabezado, navegación, tarjetas KPI, superficies sólidas, estados y tema oscuro existente. No se modifican otros dashboards, estilos globales, fórmulas ni la programación diaria existente.

## 1. Pruebas locales

Si hay un worker anterior abierto, terminar la ejecución activa; usar su comando salir o logout oficial antes de sustituir código. No cerrar Chromium de forma forzada. Detener API y Angular normalmente. Copiar el contenido del paquete a `C:\PROYECTO - GESTION TICKETS`.

En PowerShell:

```powershell
cd "C:\PROYECTO - GESTION TICKETS\Gestión_tickets"
py -m unittest discover -s test -p "test_*.py" -v
py run_automations.py --help
cd "C:\PROYECTO - GESTION TICKETS\fronted-tickets"
node --test .\test\validar-automatizaciones.mjs
npm run build
```

Añadir SOLO esta línea a `Gestión_tickets\.env.cache.local` para la prueba en el equipo local:

```dotenv
CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS=1
```

No reemplazar el resto del archivo: conservar `CANVIA_CACHE_REGISTRY_ID`, `CANVIA_AUTOMATIONS_DB`, TTL y todos los parámetros actuales. Si se autorizó la importación real, mantener `CANVIA_AUTOMATIONS_ALLOW_IMPORT=1`; de otro modo usar 0. API y worker deben apuntar a la misma SQLite y al mismo SQL Server.

Terminal 1:
```powershell
cd "C:\PROYECTO - GESTION TICKETS\Gestión_tickets"
py -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --env-file .env.cache.local
```

Terminal 2:
```powershell
cd "C:\PROYECTO - GESTION TICKETS\fronted-tickets"
npm start -- --proxy-config proxy.conf.json
```

Terminal 3 (solo una vez para iniciar el worker local):
```powershell
cd "C:\PROYECTO - GESTION TICKETS\Gestión_tickets"
py run_automations.py
```

En el frontend (http://localhost:4200), abrir Centro de Automatizaciones. Si el perfil no está autenticado, se mostrará Autenticación requerida. Pulsar Conectar / reautenticar y completar Microsoft/MFA en Chromium. Esperar la verificación de informes. Si se reutiliza una sesión válida no solicitar un nuevo SSO.

## 2. Aceptación funcional

1. Con worker detenido, el módulo muestra no disponible tras vencer el heartbeat y no permite ejecutar.
2. Iniciar worker; comprobar conexión, heartbeat e indicador de permiso. En la sesión actual, "Verificar conexión" confirma informes en solo lectura.
3. Ejecutar modo Validar con rango corto (20-12-2026 a 21-12-2026). La tabla SQL Server debe decir Sin importación.
4. Solo si se autoriza el SQL real, seleccionar Importar, confirmar y ejecutar. Observar descarga, validación e importación. Tras finalizar, abrir detalle. Deben mostrarse ambas filas con sus IDs diferenciados de auditoría y sus conteos. Si ambas auditorías coinciden, la columna SQL Server muestra Confirmado en SQL; si la lectura falla, muestra Auditoría no verificada; para registros anteriores sin IDs, Reportado por ETL; si no coinciden, Revisar auditoría. Una ejecución con cero cambios puede ser una importación confirmada.
5. La importación de ambos reportes sigue siendo secuencial, no una única transacción distribuida. Si falla el segundo, mostrar parcial, no repetir indiscriminadamente.
6. Probar cierre desde Angular y luego reautenticación. No lanzar segundo worker. No se confirma liberación de licencia.
7. Diagnóstico de lectura: `http://127.0.0.1:8080/automatizaciones/estado`, `/automatizaciones/historial`, `/automatizaciones/coherencia-cache`. En la importación, verificar que los marcadores pendientes se mantienen en cero o explicar por qué hay bypass; no eliminar marcadores manualmente. Para pruebas de coherencia reales usar el script fase 5.2 existente con baseline antes/después, sin reiniciar API entre ambas.
8. Revisar visualmente en claro/oscuro y viewport pequeño (cabecera, acciones, tabla con scroll horizontal, contraste).

## 3. Servidor — preparar, no desplegar todavía

La API sigue siendo un proceso separado del worker; este diseño evita lanzar Chromium desde las solicitudes HTTP de FastAPI. Ahora el bloqueo de proceso funciona también con fcntl en Linux. El perfil se configura con `CANVIA_SERVICEAIDE_PROFILE` (ruta privada absoluta), y en Linux es obligatorio que exista DISPLAY o WAYLAND_DISPLAY de una sesión gráfica autorizada. No usar root ni exponer CDP, cookies o credenciales. El usuario debe poder completar MFA en el escritorio del worker mediante un mecanismo de acceso remoto autorizado por CANVIA; abrir Microsoft en el navegador Angular del cliente no autentica el contexto del worker.

`Gestión_tickets/deploy/canvia-automations.service.example` es una plantilla no instalada para systemd de usuario. Ajustar la ruta real de backend e intérprete, comprobar sesión gráfica y dependencias Chromium, cuenta, permisos de SQLite compartida, perfil privado, conectividad SQL, e integración del entorno del servicio. Un servidor sin escritorio gráfico no satisface este requisito por sí solo. No configurar reinicios automáticos mientras el comportamiento de licencias no esté confirmado.

**Importante:** la bandera de acciones UI es un opt-in operativo, NO autenticación ni autorización. El router de la versión anterior fue suministrado sin dependencia de autorización. Para publicar, proteger todas las operaciones sensibles de automatizaciones (en particular ejecutar/importar, cambiar configuración y sesión) con la política de operadores de CANVIA o pasarela autenticada/autorizada; no habilitar dicha bandera en una API accesible a usuarios no autorizados. No se cambió `auth_controller`. Mantener los permisos SQL de mínimo privilegio y los archivos de entorno fuera de Git. La prueba local está pensada para 127.0.0.1 y el proxy de Angular.

## Resultados locales y límites

125 pruebas unitarias de backend (regresión y nuevas), 15 pruebas Node de utilidades frontend y 7 comprobaciones HTTP de un FastAPI aislado: todas correctas. Pruebas en una copia de referencia de los archivos: SQLite temporal, mocks SQL, coherencia e historial. No se abrió ServiceAide ni se hizo ninguna escritura real. La compilación Angular y la prueba integrada con los dos reportes y SQL Server real se deben ejecutar en el proyecto completo del usuario. Las importaciones anteriores no se auditaron retrospectivamente. No se instaló ni se probó systemd en el servidor.
