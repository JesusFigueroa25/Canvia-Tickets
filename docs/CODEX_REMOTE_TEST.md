# Prueba de Codex Remote

Codex Remote permite delegar tareas de desarrollo a Codex en un entorno remoto en la nube. Puede investigar errores, preparar cambios y ejecutar comprobaciones con las herramientas disponibles en ese entorno. La documentación oficial describe esta modalidad como Codex Cloud.

Sus principales ventajas son:

- **Continuidad:** las tareas pueden seguir ejecutándose aunque el equipo local esté suspendido.
- **Espacio propio:** cada tarea dispone de su propio espacio de trabajo.
- **Revisión:** permite inspeccionar los archivos modificados y los resultados antes de integrar los cambios.
- **Reutilización:** los entornos publicados permiten aprovechar la misma configuración de repositorios y herramientas en futuras tareas.

Este archivo sirve como prueba documental en la rama `docs/test-codex-remote`; no acredita que se haya ejecutado una tarea remota.

Fuente: [documentación oficial de Codex Cloud](https://learn.chatgpt.com/docs/cloud).


## Contexto histórico y alcance de esta guía

La introducción y su rama de prueba se conservan como antecedente documental. Las capacidades generales descritas allí y su referencia externa no se verificaron en esta actualización; configuración y disponibilidad remota actuales: **[Por confirmar]**. El documento no acredita una sesión Cloud ni una prueba remota ejecutada.

## Procedimiento propuesto de validación remota

1. Identificar entorno autorizado, rama, HEAD, diff, índice y archivos sin seguimiento; preservar cambios preexistentes y registrar hashes de propuestas/PRD.
2. Empezar por lectura estática de AGENTS, INDEX, arquitectura, contratos y código. No importar app.main para inventariar rutas: puede crear assets e inicializar configuración. Partir de include_router y decoradores activos.
3. Separar cualquier ejecución posterior: revisar imports y efectos de cada prueba, dependencias ya disponibles, escritura de temporales/modelos/caché, destinos y necesidad de red. No instalar ni levantar servicios por implicación.
4. Si se autoriza una prueba aislada, usar datos sintéticos sin identificadores reales, mocks de BD/proveedor y destino efímero explícito. No usar pytest global como garantía de aislamiento. Build/navegador/capturas escriben artefactos y necesitan autorización de ese alcance.
5. Acceso SQL Server, incluso SELECT, requiere autorización del entorno/datos. Importaciones, auditorías de categorización, scripts de regularización y migraciones pueden escribir; no ejecutarlos contra bases compartidas sin autorización específica.
6. OpenAI u otro proveedor requiere autorización de conexión, datos y coste; simularlo cuando se busque validación unitaria. Defaults del modelo no demuestran acceso ni cuota.
7. Registrar comando exacto, fecha/zona, commit/árbol, entorno sanitizado, datos sintéticos, códigos de salida, aprobadas/fallidas y efectos producidos. Conservar fallos previos; indicar [Por confirmar] para toda condición no comprobada.
8. Revisar diff/estado e integridad de archivos protegidos; devolver evidencia al solicitante. Commits, push, cambios de rama y despliegues requieren autorización independiente.

La actualización del 09/12/2026 realizó solo comprobaciones documentales locales. No se ejecutó este procedimiento remoto ni pruebas de aplicación. Catálogo y evidencias históricas: [TEST_PLAN](TEST_PLAN.md); operación pendiente: [DEPLOYMENT](DEPLOYMENT.md).
