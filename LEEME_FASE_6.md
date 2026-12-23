# CANVIA — Fase 6: Centro de Automatizaciones

## Instalación manual

Rama: `feat/centro-automatizaciones-frontend`.

Copiar la carpeta `fronted-tickets/` del ZIP sobre la existente en `C:\PROYECTO - GESTION TICKETS\`, respetando las subcarpetas. Aceptar reemplazar únicamente los tres archivos de integración (módulo, routing y menú) si coinciden con el contexto enviado. No reemplazar el directorio completo ni borrar sus demás archivos. No se modifica el backend, la configuración global, el proxy ni las dependencias.

## Contrato de la API

Se conserva `api/automatizaciones` (proxy `/api` a `127.0.0.1:8080`).

- GET `/config`: `id`, `enabled` (0/1), `hour`, `mode`.
- PUT `/config`: `enabled` booleano, `hour` HH:mm, `mode` validar/importar.
- GET `/historial`: array de las últimas 100 ejecuciones, resultado como texto JSON nullable.
- POST `/ejecutar`: `desde`, `hasta` DD-MM-YYYY, `mode`; respuesta 202 con id y estado. 409 cuando hay una ejecución activa. 422 para datos inválidos o falta de permiso de importación.
- GET `/coherencia-cache`: diagnóstico de solo lectura. No equivale a comprobar el worker o la sesión remota.

## Pruebas de instalación

Desde PowerShell:

```powershell
cd "C:\PROYECTO - GESTION TICKETS\fronted-tickets"
node --version
node --test .\test\validar-automatizaciones.mjs
npm run build
npm start -- --proxy-config proxy.conf.json
```

La prueba de utilidades usa TypeScript nativo de Node 24 (no agrega dependencias); si el entorno usa Node 22, probar `node --experimental-strip-types --test .\test\validar-automatizaciones.mjs`. Se requiere una versión de Node compatible con las dependencias Angular del proyecto. El build y la prueba en el navegador deben realizarse con el proyecto completo del usuario.

En otra terminal iniciar FastAPI como de costumbre desde `Gestión_tickets`:

```powershell
cd "C:\PROYECTO - GESTION TICKETS\Gestión_tickets"
py -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --env-file .env.cache.local
```

En una tercera terminal, si se va a probar una ejecución, iniciar el worker existente (solo validación) y completar SSO manualmente:

```powershell
cd "C:\PROYECTO - GESTION TICKETS\Gestión_tickets"
py run_automations.py
```

No iniciar otro worker si ya hay uno activo. Con la API y Angular funcionando, iniciar sesión en CANVIA y abrir la opción Centro de Automatizaciones, ruta `/centro-automatizaciones`. Si se usa un puerto Angular distinto del habitual, respetar el de la aplicación.

1. Verificar que configuración e historial coinciden con `/automatizaciones/config` y `/automatizaciones/historial` en FastAPI.
2. Verificar modo claro/oscuro y diseño responsive.
3. Verificar validación de fechas iguales e invertidas; el rango >30 días emite advertencia, sin bloqueo adicional.
4. Para la primera prueba, dejar desactivada la programación, elegir un rango pequeño y modo **Validar**, y pulsar Ejecutar ahora una vez. Verificar actualización del estado real y conteos. No debe escribir SQL Server.
5. Probar filtro de historial y detalle de una ejecución de importación existente.
6. Consultar coherencia desde Configuración (solo lectura).
7. Opcional: cambiar horario sin activar programación. Restaurar la configuración si fue una prueba.

## Decisiones y límites

- Ejecución manual: primer día del mes a fecha actual de Lima por defecto (el día 1 se ofrece el día anterior), con corte 00:00. El usuario puede cambiar ambas fechas.
- Programación: **el motor backend actual procesa el día anterior completo**, no todo el mes. Puede encolar después de la hora programada si se habilita tarde. No se cambia esta regla.
- El polling de historial se realiza cada 5 segundos y se cancela al abandonar la página. No reintenta POST ni PUT automáticamente. No se afirma que un job encolado haya sido descargado.
- Importación real requiere confirmación en pantalla y habilitación existente de API/worker. No se cambiaron las protecciones. La programación en modo importar exige confirmación si se va a habilitar.
- No hay endpoint para comprobar en vivo si Chromium o la sesión remota siguen activos, para iniciar login remoto desde Angular ni para cancelar trabajos. La página informa `AUTENTICACION_REQUERIDA` solo cuando aparece en el historial. Para autenticarse se usa `login` en la consola del worker. La ruta Angular hereda el guard de CANVIA; eso no agrega autorización a los endpoints FastAPI.
- Los KPIs del historial corresponden hasta 100 ejecuciones recientes, no al total histórico. La programación activa refleja únicamente la configuración guardada.
- El modo oscuro usa los tokens y componente `app-theme-toggle` existentes.
- La prueba local de utilidades Node pasó 11/11. No se pudo ejecutar un build Angular completo aquí porque la entrega se construyó a partir de los archivos de referencia suministrados, sin el árbol íntegro ni las dependencias instaladas. Tampoco se realizaron llamadas de escritura a la API real.
- Antes de publicar producción, verificar autorización de endpoints, estado real del worker y ejecución programada.
