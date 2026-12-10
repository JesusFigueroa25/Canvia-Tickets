# Despliegue CANVIA — Gestión de Tickets

## Alcance y grado de verificación

Este runbook separa lo comprobado en el repositorio de la secuencia comunicada para el entorno CANVIA. El código local contiene un Dockerfile para FastAPI, configuración de build/serve Angular y un proxy de desarrollo. **No contiene** procedimiento versionado de WinSCP, Nginx, servicio Linux, directorios de publicación/respaldo ni rollback. Por ello, los datos operativos indicados por el equipo se consideran información pendiente de contrastar con el servidor.

No se ejecutó build, empaquetado, conexión SSH/SFTP, acción de servicio, migración ni operación productiva para redactar este documento.

## Arquitectura de despliegue comprobada en el repositorio

- Backend: `Gestión_tickets/Dockerfile` usa `python:3.11-slim`, instala `requirements.txt`, expone el puerto 8080 y arranca `uvicorn app.main:app --host 0.0.0.0 --port 8080`.
- Variables del backend: `DB_SERVER`, `DB_DATABASE`, `DB_USERNAME`, `DB_PASSWORD` y `JWT_SECRET_KEY`; las funciones IA leen `OPENAI_API_KEY` y `OPENAI_MODEL`. Los valores deben venir de configuración segura del entorno y no del artefacto.
- Frontend: Angular CLI, `npm run build`, configuración de build de producción con hashing. `angular.json` no declara `baseHref`, `deployUrl`, `outputPath` ni una configuración de despliegue para `/canvia/`.
- API en desarrollo: `proxy.conf.json` reenvía `/api` a `http://127.0.0.1:8080` y quita `/api`. CORS local permite `http://localhost:4200`. El proxy no es configuración de Nginx ni de producción.
- Los servicios Angular construyen rutas relativas `api/...`; las rutas FastAPI se sirven como `/home/...`, `/incident-consolidated/...`, etc. En producción debe existir un mapeo equivalente al proxy de desarrollo que enrute `/canvia/api/...` al path de backend sin ese prefijo.
- FastAPI publica `GET /`, que responde JSON con un mensaje de estado. No es una prueba completa de conexión a SQL Server ni de disponibilidad de OpenAI.

El proyecto también configura SQLite en `Gestión_tickets/assets/tickets_test.db` para el flujo ETL de prueba. Confirmar si ese archivo/directorio está presente y si contiene datos que deban persistirse en el host; no incluirlo ni eliminarlo a ciegas.

## Procedimiento reportado por el equipo, pendiente de validar

La secuencia indicada para el servidor CANVIA es: compilar Angular bajo `/canvia/`, empaquetar frontend y backend, transferir con WinSCP a un servidor Linux, servir el frontend mediante Nginx y ejecutar FastAPI como servicio. La estructura de pasos siguiente documenta esa secuencia; no equivale a un procedimiento confirmado ni proporciona comandos productivos no encontrados en el repositorio.

### 1. Preparar artefactos

1. Confirmar commit/versión que se va a publicar y construir frontend desde `fronted-tickets/` con base path `/canvia/`.
2. El repositorio define el script `npm run build`, pero no contiene un comando de publicación para el subpath. `npm run build -- --base-href /canvia/` es una forma candidata de pasar ese parámetro a Angular CLI; debe probarse en build de staging y confirmarse como comando oficial antes de adoptarla.
3. Confirmar el directorio real de salida del builder y el contenido que debe incluir cada paquete. `angular.json` no declara `outputPath`.
4. El árbol contiene `fronted-tickets/fronted-tickets-canvia.tar.gz` y `Gestión_tickets/gestion-tickets-backend-update.tar.gz`; su presencia no acredita que sean los artefactos vigentes. No se inspeccionaron sus contenidos, fecha, procedencia ni reproducibilidad.
5. Mantener fuera del paquete los secretos, credenciales y archivos de entorno. Generar el backend a partir del código y dependencias aprobadas; confirmar si el servidor ejecuta el código directamente o una imagen Docker.

### 2. Preparar servidor y respaldos

Antes de transferir, registrar con Infraestructura/Operaciones los siguientes valores (no aparecen en el repositorio):

| Dato operativo | Valor que debe confirmar el equipo |
|---|---|
| Host/entorno y usuario de transferencia WinSCP | No documentado aquí |
| Directorio de releases/staging y directorio activo publicado | No documentado aquí |
| Raíz Nginx que sirve `/canvia/` y configuración habilitada | No se encontró archivo Nginx |
| Directorio y retención de respaldos | No documentado aquí |
| Nombre de unidad/servicio FastAPI, usuario Linux, working directory y puerto local | No se encontró unidad o script de servicio |
| Ubicación protegida de `.env`, `.venv`, `assets` y caché/modelos IA | Confirmar en servidor; no inferir rutas |

Crear y verificar el respaldo previo de frontend/backend antes de cambiar el enlace/directorio activo. Respaldar por separado configuración y datos persistentes. No sustituir ni borrar `.env`, `.venv`, `assets` o caché de modelos como parte de una copia genérica. Confirmar permisos y propietario con Operaciones.

### 3. Transferir y activar

El flujo indicado por el equipo usa WinSCP para copiar artefactos al servidor Linux. Transferir primero a un área de staging y validar que los archivos completos y corresponden a la versión aprobada. El repositorio no establece rutas de destino, nombres de paquetes de release, comandos de extracción, enlaces simbólicos ni orden de parada/inicio; obtener y registrar esos detalles en el runbook operativo antes de aplicar el cambio.

Nginx debe servir la SPA bajo `/canvia/`, permitir fallback de rutas Angular a su documento de entrada y reenviar el prefijo de API al backend eliminando `/canvia/api` (o el mapeo que se confirme). La configuración de desarrollo elimina solo `/api`; no valida automáticamente la ruta productiva `/canvia/api`.

FastAPI debe iniciarse desde su directorio de aplicación y con las variables de entorno necesarias. El servicio Linux y su gestor (por ejemplo, systemd u otro) no se identifican en el código; no hay nombre de unidad ni comando de reinicio verificado.

### 4. Verificaciones posteriores

Realizar estas verificaciones en staging/entorno autorizado antes de considerar la versión activa:

1. Solicitar `GET https://<host>/canvia/`; validar código HTTP esperado, documento Angular, carga de scripts/estilos y ausencia de errores de carga en navegador.
2. Solicitar el endpoint raíz del backend por su URL/puerto interno real; FastAPI declara `GET /` con JSON de estado. Esta señal confirma que Uvicorn responde, no que SQL Server, autenticación, chat IA o todas las vistas estén sanas.
3. Desde la SPA, inspeccionar una llamada `/canvia/api/...` y comprobar en Nginx que se transforma al path FastAPI correspondiente. La página `/canvia/` con API rota no es una publicación correcta.
4. Verificar una ruta de lectura representativa contra datos de prueba y confirmar filtros/respuesta. No ejecutar endpoints de importación para smoke test sin autorización y datos de ensayo.
5. Revisar logs de Nginx y del servicio FastAPI en la ruta/plataforma confirmada. Si el servicio resulta ser systemd, obtener del equipo el nombre de unidad antes de usar `systemctl`/`journalctl`; esos nombres y ubicaciones no constan aquí.
6. Revisar errores de base y OpenAI usando mensajes sanitizados. No registrar cuerpos con datos personales, tokens, contraseñas ni claves.

## Datos y archivos que deben conservarse

- **`.env`:** conservar configuración de entorno mediante el mecanismo seguro del host; no empaquetarlo, copiarlo a un destino público ni reemplazarlo con un archivo del repositorio. Los nombres de variables se describen en `README.md` y `API_CONTRACT.md`, sin valores.
- **`.venv`:** si el backend se ejecuta desde un entorno virtual existente, no eliminarlo como parte de una actualización de código ordinaria. Los cambios de dependencias requieren procedimiento separado: preparar/validar un entorno compatible y planificar sustitución controlada; conservar el anterior hasta confirmar rollback.
- **`assets/`:** preservar según contenido real. El código usa SQLite de ETL de prueba en `Gestión_tickets/assets/tickets_test.db`; confirmar si está en el servidor y qué datos contiene antes de copiar o reemplazarlo.
- **Modelos IA:** sentence-transformers configura un modelo multilingüe y puede depender de archivos descargados/caché local; la ubicación efectiva depende del entorno y no está fijada en el código inspeccionado. Identificarla en el host antes de limpiar o cambiar usuario de servicio. La integración OpenAI es externa y no debe confundirse con un modelo local descargado.
- **Respaldos:** confirmar directorio/retención y mantener disponibles al menos el artefacto previo y su configuración asociada durante la ventana de reversión.

## Rollback

No se encontró un procedimiento automatizado de rollback. La reversión debe restaurar la versión anterior de frontend y backend desde el respaldo verificado, reactivar la configuración anterior de Nginx/servicio cuando esos componentes hayan cambiado y recuperar `.env`, entorno virtual, assets y caché/modelos conforme al plan del host. Después, repetir las verificaciones HTTP y revisar logs.

No revertir cambios de esquema con restauración de archivos solamente. Cualquier migración o cambio SQL Server requiere un plan y aprobación del DBA, respaldo de base y estrategia de compatibilidad explícita. No se identificó sistema de migraciones en el repositorio.

## Despliegues especiales

| Cambio | Consideraciones que requieren procedimiento específico |
|---|---|
| Dependencias Angular | Actualizar `package.json` y lockfile como cambio separado; reconstruir paquete estático y validar base `/canvia/`. |
| Dependencias Python | Cambia el entorno de ejecución; `requirements.txt` no fija versiones para la mayoría. Preparar y validar entorno nuevo antes de sustituir `.venv`/imagen, con rollback disponible. |
| Modelo/categorización IA | Verificar nombre/versión del modelo, caché, permisos y conectividad de descarga; planificar espacio y usuario de servicio. |
| Configuración OpenAI | Cambiar `OPENAI_API_KEY`/`OPENAI_MODEL` mediante gestión de secretos; validar respuesta con entorno y cuota aprobados sin imprimir valores. |
| Esquema/base de datos | Coordinar con DBA; documentar DDL, compatibilidad, respaldo, migración y recuperación. No hay migraciones automatizadas documentadas. |
| Nginx, subpath o dominio | Revisar base href, fallback SPA, prefijo y rewrite de `/canvia/api/`, TLS y reload según el procedimiento de Infraestructura. La configuración no está versionada en este repositorio. |

## Pendientes antes de declarar este runbook operativo

1. Obtener el procedimiento real de WinSCP y comandos/rutas aprobados de build, empaquetado y extracción.
2. Registrar directorios activos, staging y respaldo; verificar si los tarballs del repo son los paquetes oficiales y documentar cómo se generan.
3. Obtener configuración Nginx, nombre/gestor de servicio, puerto/health URL, ubicaciones de logs y comandos de restart/rollback.
4. Confirmar tratamiento y respaldo de `.env`, `.venv`, `assets` y cachés de modelos; establecer qué vive en disco persistente y qué se reconstruye.
5. Probar en staging la build `/canvia/` y el rewrite entre `/canvia/api/...` y las rutas backend, ya que el proxy solo está configurado para desarrollo.
6. Definir evidencia de aceptación, ventana de mantenimiento, responsable de aprobación y runbook de base de datos.

## Requisitos y compatibilidad revisados al 09/12/2026

Actualización documental del **09/12/2026** por inspección estática; no se ejecutaron aplicaciones, pruebas, builds, SQL ni proveedores IA.

### Versiones y procedimientos disponibles

| Capa | Declaración/resolución de archivo | Límite |
| --- | --- | --- |
| Frontend | Angular core/Material/CLI 22.2.1; TypeScript 6.0.3; Chart.js 4.5.1; ng2-charts 11.0.0; RxJS 7.8.2; html-to-image 1.11.13 | Lockfile, no ejecución instalada; Node no fijado |
| Herramientas | npm declarado 11.17.0; Vitest 5.0.3; jsdom 30.1.2 | No se ejecutaron instalación ni pruebas |
| Backend | Imagen Python 3.11-slim; sentence-transformers 6.2.0; NumPy >=1.26,<3; resto mayormente libre | Imagen y dependencias efectivas [Por confirmar] |
| Datos | SQL Server vía pyodbc/ODBC Driver 18; SQLite ETL de prueba separado | Esquema, driver del host/imagen y datos [Por confirmar] |

Fuente: [package.json](../fronted-tickets/package.json), [lockfile](../fronted-tickets/package-lock.json), [requirements](../Gestión_tickets/requirements.txt), [Dockerfile](../Gestión_tickets/Dockerfile). Procedimientos candidatos ya descritos de instalación/build se conservan, pero no se ejecutaron ahora. Scripts reales frontend: ng, start, build, watch y test. angular.json usa builder application, hashing de producción y presupuestos actuales 6/8 MB para initial y 32/64 kB para estilos de componente; presupuestos anteriores de TEST_PLAN son históricos, no deben reescribirse.

El Dockerfile copia el backend e instala pip requirements, pero no incluye instalación explícita de ODBC Driver 18 ni acredita una imagen ejecutable correctamente. No hay evidencia de build/arranque Docker en esta actualización. COPY . . exige revisar exclusión de secretos/entornos en el empaquetado; no se inspeccionaron archivos de entorno.

### Configuración identificada: nombres únicamente

| Nombre / mecanismo | Uso y precaución |
| --- | --- |
| DB_SERVER, DB_DATABASE, DB_USERNAME, DB_PASSWORD | Configuración SQL; módulo valida presencia. Nunca publicar valores/cadena de conexión |
| JWT_SECRET_KEY | Emisión JWT; no acredita validación transversal de las rutas |
| OPENAI_API_KEY | Credencial de proveedor, solo servidor |
| OPENAI_MODEL | Chat/análisis según motor; análisis ejecutivo requiere configuración propia |
| OPENAI_MODEL_INCIDENTES | Prevalece sobre OPENAI_MODEL en proveedor contextual; default de código y políticas en API_CONTRACT |
| CANVIA_PARALLEL_SHARED_CACHE | Flag opt-in de caché compartida por proceso; scope confiable de sesión puede controlar aislamiento |
| AI_CHAT_LOCAL_MODE | Helper local existente, no integrado en rutas actuales; no sirve como control operativo de acceso |
| PORT | Declarado en Dockerfile; CMD actual usa puerto explícito 8080 |

La configuración instalada, valores efectivos, disponibilidad de modelos/cuota y políticas de infraestructura permanecen **[Por confirmar]**. Ningún modelo configurado debe presentarse como efectivamente utilizado sin evidencia de ejecución. El runner MiniLM puede requerir descarga/caché local; no ejecutar auditorías para preparar documentación.

### Condiciones previas de persistencia y seguridad

[DB_SCHEMA](DB_SCHEMA.md#inventario-consolidado-de-persistencia-al-09122026) diferencia DDL, ORM y SQL directo. Antes de declarar compatibilidad operacional, cotejar en entorno autorizado las cinco tablas adicionales (Cambios/Report Times/staging/catálogo), Usuarios y las nueve columnas nuevas de manuales. El índice antiguo UNIQUE Ticket_ID no admite múltiples eventos; el índice de Evento_Clave requerido por sincronización no está acreditado físicamente. No hay migración versionada confirmada para estas transiciones.

DBA necesita project_catalog (Cliente, Tipo_Cliente y PAM, además de sus campos ORM); correspondencia de clientes y calidad del catálogo [Por confirmar], sin copiar filas. Los modelos sobre Base del módulo SQLite no fijan motor: las sesiones funcionales son SQL Server. Preservar assets de SQLite sin convertirlo en destino funcional.

Conexión SQL configura cifrado desactivado y confianza de certificado en fuente; adecuación por entorno [Por confirmar]. Login compara directamente sin hashing observable, routers sin dependencia JWT transversal y chat sin aislamiento de propietario observado. Gateway, TLS, alcance real y controles externos no se verificaron. Registrar estos riesgos no autoriza correcciones funcionales.

### Cachés, fuentes y topología

Paralelos: caché por proceso TTL 1800 s/cinco snapshots, sin invalidación por import identificada; workers no comparten estado. Documentar scopes y expectativa de frescura antes de activar. Los imports y detalle pueden cambiar la evidencia disponible.

styles.css/index.html referencian Google Fonts, iconos y CSS remoto; build/red pueden depender de disponibilidad externa. Las capturas de reportes con fuentes locales y skipFonts son otro ámbito. No se descargaron recursos para esta actualización.

Producción (Nginx, dominio, servicio Linux, releases, artefactos oficiales, logs, backups y rollback) sigue **[Por confirmar]**. Proxy Angular solo acredita /api en desarrollo; no prueba rewrite /canvia/api. SSR y target e2e no acreditados. Los ocho reportes tienen evidencia histórica separada; Report Times conserva botón normal comentado. Los pasos anteriores del runbook siguen propuestos o reportados, sin convertirse en operaciones ejecutadas.
