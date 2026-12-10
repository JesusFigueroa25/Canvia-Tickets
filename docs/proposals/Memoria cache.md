Haremos una mejora, a nivel backend, implementaremos memoria cache tanto a nivel local y al servidor.
Lo incluiremos a cada backend, por ahora lo tengo implementado solo a uno, que es a los tickets paralelos (tickets_manual_updates) y lo tomaremos como referencia, y lo implementaremos a los demás backends.
Contexto:
- Estructura del proyecto
- Backend de referencia (tickets_manual_updates)
- Fronted de tickets paralelos
- El archivo .md de la implementación del backend de tickets_manual_updates, donde esta la lógica de la memoria cache

Pasos:
0. Revisaras la info, y el contexto, me generaras el PRD, la rama ya lo tengo:
git switch -c  perf/cache-dashboards-canvia
Me darás el roadmap o fases de esta mejora
1. Backend, implementaremos la memoria cache a cada backend.
2. Me darás los comandos de memoria cache para el local y servidor
2. Fronted, si es necesario actualizaremos los services, los models y los componentes.


    