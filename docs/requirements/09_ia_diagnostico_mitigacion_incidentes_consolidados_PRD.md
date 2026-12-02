# PRD 09 — Diagnóstico inteligente y mitigación de incidentes consolidados

**Proyecto:** CANVIA — plataforma de análisis de tickets de TI  
**Fecha:** 2026-12-02  
**Estado:** Propuesto — fase 0 (análisis y diseño); **no implementado**  
**Rama sugerida:** `feat/ia-diagnostico-mitigacion-incidentes`  
**Módulo:** Incidentes Consolidados  
**Responsable de validar causas y ejecutar acciones:** especialista técnico / responsable de operación

## 1. Resumen ejecutivo

Incorporar inteligencia artificial contextual para responder, sobre los datos y filtros efectivos de Incidentes Consolidados:

1. ¿Por qué está aumentando el número de incidentes de un mes a otro?
2. ¿Qué proyecto o proyectos explican cuantitativamente el crecimiento, y qué tipos/descripciones se concentran en ellos?
3. ¿Qué alertas o descripciones recurrentes aparecen en `Explorador por Descripciones x Mes` y qué medidas priorizadas se recomiendan para reducir su recurrencia?

La solución combina **cálculos deterministas en SQL Server + interpretación en un modelo de IA**, emplea evidencias limitadas de tickets y etiqueta las causas no comprobadas como hipótesis. No debe atribuir culpabilidad, ejecutar remediaciones automáticas ni convertir una correlación temporal en causalidad.

## 2. Situación actual verificada en los archivos recibidos

### 2.1. Backend existente

Base: `Gestión_tickets/app/`.

- `controllers/incident_consolidated_controller.py` registra el prefijo `/incident-consolidated` y depende de `IncidentConsolidatedDashboardFilters`.
- `repositories/incident_consolidated_repository.py` contiene `aplicar_filtros_dashboard` y las agregaciones de volumen, proyectos, prioridad, descripciones y evidencias de tickets.
- `services/incident_consolidated_service.py` prepara los datos de respuesta de esas agregaciones y calcula hallazgos y conclusiones descriptivas basadas en reglas.
- `schemas/consolidated_import_schema.py` contiene los contratos existentes.
- `models/incident_consolidated_model.py` mapea `incident_consolidated`, con `Ticket_ID` como clave primaria, `Fecha_Apertura`, `Proyecto`, `Descripcion`, `Detalle`, `Causa`, `Solucion`, `Prioridad`, `Categorizacion_Nivel_3` y otros campos.

Endpoints confirmados:

| Ruta | Uso en nuevo diagnóstico | Observación |
|---|---|---|
| `GET /volumen-mensual` | Evolución global y comparación intermensual | Usar mismas reglas de filtros y fechas |
| `GET /proyectos` | Peso por proyecto | Conteo agregado, no tendencia mensual |
| `GET /top-proyectos` | Evolución por proyecto | Limitado a 10 proyectos; su ventana de visualización puede recortar meses |
| `GET /explorador-descripciones` | Ranking y evolución por descripción | Sin búsqueda: Top 10; con búsqueda: paginado; no equivale al universo completo |
| `GET /top-descripciones-proyectos` | Relación descripción × proyecto | Limitado a 10 combinaciones |
| `GET /tipos` y `GET /prioridad-mensual` | Segmentación por categoría/prioridad | Complementan el contexto |
| `GET /analisis-causas` | Factores técnicos preliminares | Reglas de clasificación; no prueba causa raíz |
| `GET /principales-hallazgos` | Contexto de hallazgos existentes | Descriptivo |
| `GET /conclusiones` | Contexto de recomendaciones actuales | Descriptivo/reglas |
| `POST /analisis-ejecutivo-ia` | Referencia de integración con modelo y fallback | El controlador delega en `incident_analysis_ai_service.generar_analisis_ejecutivo_ia` |

**No inspeccionado todavía:** contenido de `incident_analysis_ai_service.py`, `incident_analysis_ai_cross_service.py`, `incident_analysis_ai_decision.py`, `app/core/config.py` y configuración efectiva de credenciales/modelo. Su presencia se confirma en el árbol, pero no permite verificar su implementación ni el acceso vigente a OpenAI.

### 2.2. Frontend existente

- Padre: `fronted-tickets/src/app/components/pages/incident-consolidated/incident-consolidated.{ts,html,css}`.
- Modelo: `fronted-tickets/src/app/models/incident-consolidated.ts`.
- Servicio HTTP: `fronted-tickets/src/app/services/incident-consolidated.service.ts`.
- `filtrosActuales` concentra los filtros aplicados; el grupo resolutor predeterminado es `BASE DE DATOS Y EBS`.
- La selección de proyecto, descripción, tipo, periodo, detalle, resolutor y ticket puede afectar otras vistas y provoca `cargarDashboard()`.
- `app-description-month-explorer` emite eventos de selección de descripción, búsqueda y paginación.
- Se conservan los reportes PNG R01–R04, las secciones y los diseños Aurora.

## 3. Objetivos y alcance funcional

### RF-01 — Diagnóstico del crecimiento mensual

- Detectar aumentos absolutos y relativos mes a mes para la ventana comparada.
- Mostrar mes analizado, mes base, total anterior, total actual, diferencia absoluta y variación porcentual cuando sea matemáticamente válida.
- Identificar proyectos, tipos y descripciones que más aportan al incremento.
- Explicar qué se observa **en los datos**, separado de hipótesis técnicas y recomendaciones.
- Si los dos meses difieren en días observados (ej. mes actual incompleto), utilizar comparación de días equivalentes o advertir explícitamente que la comparación no es homogénea. No ocultar meses con cero cuando el alcance temporal los incluye.
- Cuando la base sea cero, mostrar «aparición de casos», no un porcentaje infinito.

### RF-02 — Diagnóstico por proyecto

- Respetar `filtros.proyecto` si se seleccionó un proyecto en `Explorador por Proyectos`.
- Si no se seleccionó ninguno, informar los principales proyectos contribuyentes al cambio global, no solo sus mayores volúmenes absolutos.
- Mostrar, para cada contribuyente, el cambio por mes y las descripciones/tipos asociados.
- Para atribuir contribución, comparar conteos del **mismo universo** de tickets en ambos meses y sumar los cambios; incluir el grupo `Otros` o `Sin especificar` cuando corresponda para cuadrar el total.
- Respetar proyectos excluidos.

### RF-03 — Mitigación de alertas por descripción

- Desde la sección `Alertas`, permitir analizar el Top de descripciones y una descripción seleccionada de `Explorador por Descripciones x Mes`.
- Describir la recurrencia mensual y los proyectos, tipos y prioridades afectados.
- Consultar de manera controlada evidencia de `Detalle`, `Causa`, `Solucion` y tickets vinculados. Priorizar hechos comprobables y no reenviar textos completos indiscriminadamente.
- Recomendar acciones concretas: diagnóstico/validación, contención, corrección preventiva, monitoreo y criterio para comprobar reducción.
- Marcar claramente si la recomendación depende de validar una hipótesis. Evitar medidas técnicas destructivas o cambios automáticos.
- Tratar `Descripcion = 'Sin especificar'` como problema de calidad de datos, no como una alerta técnica diagnosticada.

### RF-04 — Explicaciones trazables

Cada afirmación cuantitativa relevante debe incluir sus valores y evidencia identificable (`periodo`, `proyecto`, `descripcion` y/o IDs de ticket autorizados); cada recomendación debe incluir justificación, prioridad, responsable sugerido por rol y verificación.

### RF-05 — Filtros y estados

- Las peticiones usan el **snapshot de `filtrosActuales` aplicado**; nunca formularios aún no aplicados ni un contexto autónomo del navegador.
- Al modificar filtros, invalidar análisis previos y descartar respuestas obsoletas.
- No enviar llamadas al modelo durante la carga inicial ni por cada pulsación en un buscador. Usar botones explícitos.
- Gestionar `cargando`, `sin_datos`, `error`, `origen = ia|reglas|sin_datos` y advertencias visibles.

## 4. Diseño UX/UI propuesto

**Ubicación A — nueva sección principal:** después de los cuatro KPI y antes de `Gráficos Principales`. Título: **«Diagnóstico inteligente de incidentes»**. Agregar acceso «IA» a la navegación existente.

Estructura sugerida: dos tarjetas de diagnóstico («Evolución mensual» y «Proyectos que explican el incremento»), un bloque de evidencias y un bloque «Acciones priorizadas». CTA «Generar análisis con IA», estados de carga/error y sello «Análisis basado en datos» / «Hipótesis por validar». Respetar naranja `#FF620F`, verde `#16835B`, fondo `#F7F9FB`, bordes `#E5E9EE` y estilos Aurora ya aplicados.

**Ubicación B — análisis contextual en Alertas:** botón «Analizar con IA» próximo a `Explorador por Descripciones x Mes`, con panel de recomendaciones **debajo del explorador y antes de `Detalle de Eventos Técnicos`**. Si el usuario selecciona una descripción, el panel analiza esa descripción; si no, muestra un Top recalculado desde backend con los filtros efectivos.

No tocar la lógica de descarga PNG ni mezclar los estados de IA con los de los reportes.

## 5. Datos que necesita recibir la IA

**Principio:** Angular solo envía filtros e intención; FastAPI reconstruye el contexto en SQL Server y realiza las verificaciones numéricas. El modelo NO recibe acceso SQL ni inventa conteos.

| Contexto | Fuente efectiva | Campos necesarios | Prioridad |
|---|---|---|---|
| Filtros/snapshot | `IncidentConsolidatedDashboardFilters` | Fechas, grupo, proyecto/exclusiones, descripción, periodo, tipos, etc. | Obligatoria |
| Evolución mensual | Agregación de `Fecha_Apertura` | Año, mes, tickets, fechas/días efectivos | Obligatoria |
| Contribución por proyecto y mes | Agregación SQL nueva con filtros | Proyecto, periodo, tickets y deltas | Obligatoria |
| Descripciones por mes | Agregación SQL nueva; misma normalización que explorador | Descripción, periodo, tickets y deltas | Obligatoria |
| Cruce proyecto × descripción × mes | Agregación SQL nueva | Intersecciones reales y cambios | Obligatoria para atribución |
| Tipos, prioridades | Columnas y agregaciones existentes | Categoria N3, prioridad, volumen y variación | Alta |
| Evidencia técnica | `Detalle`, `Causa`, `Solucion` y `Ticket_ID` | Extractos acotados, sanitizados y etiquetados | Alta para recomendaciones |
| Reglas de causas / hallazgos | Análisis de causas y conclusiones existentes | Factores preliminares y recomendaciones validadas por reglas | Complementaria |

**Límites:** el ranking enviado al modelo puede recortarse (p. ej. 10 contribuyentes, 10 descripciones y 2–3 evidencias por caso), pero las métricas totales, diferencias y participación deben calcularse en la población filtrada completa. Indicadores de cobertura y muestreo deben viajar con el contexto.

**Privacidad:** retirar secretos, credenciales, correos, nombres de usuarios, IP públicas e identificadores sensibles de los textos libres antes de enviar al proveedor; revisar con el área responsable las reglas de datos corporativos. El identificador del ticket puede quedarse en backend o mostrarse solo a usuarios autorizados; evitar exponerlo al modelo cuando no sea necesario.

## 6. Reglas de cálculo y causalidad

1. **Volumen:** contar tickets sobre `incident_consolidated` por `Ticket_ID` único. Con PK existente, el conteo de filas equivale a tickets únicos mientras la consulta no multiplique filas mediante joins.
2. **Delta:** `delta = tickets_mes_actual - tickets_mes_anterior`.
3. **Variación porcentual:** `round(delta / tickets_mes_anterior * 100, 2)` si el mes anterior tiene tickets; si vale cero, `null` y una etiqueta de aparición de casos.
4. **Contribución:** `delta_proyecto = actual_proyecto - anterior_proyecto`. La suma de deltas de todos los proyectos del alcance, incluidos otros/no especificados, debe coincidir con el delta global.
5. **Filtro de período:** `periodo` es un filtro de un único mes; no debe provocar una comparación contra sí mismo. Para explicar la tendencia, se tratará como `periodo_objetivo` y se construirá una ventana de comparación válida, indicando si el mes previo queda fuera del filtro de pantalla.
6. **Rango de fechas:** si el rango es parcial se deben mostrar días cubiertos e indicar si se comparan días equivalentes. No comparar automáticamente un mes en curso parcial con otro mes completo como si fueran homogéneos.
7. **Diferenciar afirmaciones:** «El proyecto A aportó 45 incidentes adicionales» es una contribución cuantitativa; «una falla de backup causó el aumento» requiere evidencia técnica y validación adicional.
8. **Descripciones:** igualar descripciones debe seguir las reglas ya usadas por el repositorio; no fusionar descripciones semánticamente similares sin una decisión de negocio aprobada.
9. **Causas:** el clasificador V3 produce factores preliminares; la IA no debe atribuir automáticamente una causa raíz ni responsabilidad a un equipo.
10. **Alta criticidad:** el KPI actual cuenta `1-Critical`; si se necesita la categoría «Critical + High» debe definirse como métrica separada, nunca modificar silenciosamente el KPI existente.

## 7. Propuesta de arquitectura (fase 1)

### 7.1. Componentes afectados

**Backend:**

- **Repositorio:** agregar consultas agregadas de contribución temporal, cruce proyecto × descripción × mes y evidencias seleccionadas. Puede aislarse en un nuevo módulo `repositories/incident_consolidated_ai_repository.py` si simplifica el mantenimiento.
- **Servicio de dominio:** propuesto `services/incident_consolidated_ai_service.py` para cómputos, validación de integridad, consolidación y preparación de contexto.
- **Servicio proveedor OpenAI:** reutilizar la implementación de `incident_analysis_ai_service.py` o extraer un cliente reutilizable si el código actual lo permite; NO duplicar lógica sin revisar primero.
- **Schemas:** definir contratos específicos, propuestos en `schemas/incident_consolidated_ai_schema.py` para evitar seguir creciendo el schema compartido.
- **Controlador:** extender `incident_consolidated_controller.py` con rutas POST. Mantener todos los GET existentes intactos.

**Frontend (fase 2):**

- `models/incident-consolidated.ts` — nuevos request/response tipados.
- `services/incident-consolidated.service.ts` — nuevos métodos HTTP POST.
- `components/pages/incident-consolidated/incident-consolidated.ts` — orquestación de filtros, estado de IA, cancelación e invalidación.
- `components/pages/incident-consolidated/incident-consolidated.html` — nuevo bloque y panel contextual.
- `components/pages/incident-consolidated/incident-consolidated.css` — estilos responsivos.
- Componente hijo propuesto `components/charts/Consolidated/incident-ai-insights/` — visualización reutilizable de hallazgos/evidencias/acciones; crear en la fase 2 después de confirmar la convención vigente en `app-module.ts`.

### 7.2. Nuevos endpoints propuestos (sujetos a validación antes de codificar)

**A. `POST /incident-consolidated/ia/diagnostico-tendencias`**

Entrada de ejemplo:

```json
{
  "filtros": {
    "desde": "2026-01-01",
    "hasta": "2026-11-30",
    "grupo_resolutor": "BASE DE DATOS Y EBS",
    "proyecto": null,
    "proyectos_excluidos": []
  },
  "alcance": "global",
  "periodo_objetivo": "2026-11"
}
```

`alcance = "global" | "proyecto"` (si es `proyecto`, debe existir un proyecto efectivo). `periodo_objetivo` puede ser nulo para comparar los últimos meses completos y comparables. Respuesta estructurada propuesta: `origen`, `modelo`, `advertencia`, `fecha_corte`, `filtros_efectivos`, `comparacion` (dos meses, totales, delta, porcentaje, cobertura), `proyectos_contribuyentes`, `descripciones_contribuyentes`, `hallazgos`, `hipotesis_por_validar`, `acciones`, `evidencias`, `metodologia`.

**B. `POST /incident-consolidated/ia/mitigacion-alertas`**

Entrada de ejemplo:

```json
{
  "filtros": {
    "desde": "2026-01-01",
    "hasta": "2026-11-30",
    "grupo_resolutor": "BASE DE DATOS Y EBS"
  },
  "descripcion_objetivo": null,
  "limite": 10
}
```

Con `descripcion_objetivo = null`: Top global recalculado respetando filtros; con descripción: análisis puntual. Contrato propuesto: `origen`, `modelo`, `advertencia`, `filtros_efectivos`, `total_incidentes`, `alertas[]` (descripción, total, mensual, proyectos, prioridades, evidencia resumida, hipótesis, acciones, confianza y validación requerida), `metodologia`.

**Concurrencia y errores:** POST solo bajo acción del usuario; timeout y fallback explícito. Si OpenAI falla, entregar métricas deterministas y `origen="reglas"`, jamás presentar texto fallback como si fuera respuesta del modelo. Si no hay datos, `origen="sin_datos"`.

### 7.3. Flujo de información

```text
Usuario selecciona filtros / proyecto / descripción
          ↓
Angular (componente padre) — POST al pulsar «Analizar con IA»
          ↓
FastAPI (valida alcance, permisos y filtros)
          ↓
Repositorio SQL Server — agrega población filtrada completa
          ↓
Servicio de dominio — calcula deltas, contribuciones, cobertura,
                      evidencia, límites, privacidad y consistencia
          ↓
Servicio IA — interpreta un JSON verificado (sin acceso directo a SQL)
          ↓
Validación Pydantic de salida + anclaje a evidencia + fallback
          ↓
Angular — gráficos/datos verificables + hipótesis + plan de mitigación
```

## 8. Integración y validación de OpenAI (paso previo obligatorio)

**Estado a 2026-12-02: no verificado en el entorno real.** La existencia de `OPENAI_API_KEY` o del endpoint anterior no demuestra que la clave esté vigente ni que exista cuota/modelo accesible.

1. Inspeccionar `app/core/config.py` y `services/incident_analysis_ai_service.py` para comprobar cómo cargan `OPENAI_API_KEY`, el modelo y el SDK actual; revisar `requirements.txt` sin reinstalar ni modificar dependencias de manera innecesaria.
2. Confirmar que la clave se carga **solo en FastAPI**, desde variable de entorno o gestor de secretos; no mostrarla en terminal, logs, Angular, Git ni archivos entregables.
3. Probar autenticación y una **respuesta mínima real del modelo configurado** con timeout y límites de tokens. La consulta de modelos puede comprobar autenticación, pero una generación real confirma además acceso al modelo y cuota efectiva.
4. Interpretar por separado: `401` credencial inválida o revocada; `403` acceso/permisos insuficientes; `404` modelo o ruta inaccesible; `429` rate limit o cuota/facturación según `error.code`; otros `5xx` fallas del proveedor/transitorias.
5. Verificar costos/facturación de API por separado de la suscripción ChatGPT. Aplicar máximo de tokens, timeout, límites por usuario, frecuencia de generación, caché por filtros/datos y trazas sin contenido sensible.
6. Para nuevas integraciones, considerar `Responses API` con salida estructurada y `store=false` según compatibilidad; reutilizar integración vigente si funciona correctamente y satisface el contrato.
7. Confirmar políticas corporativas de transferencia de datos antes de enviar extractos de incidentes a un tercero.

Referencias oficiales consultadas para diseño: API Responses, autenticación, Structured Outputs, datos y retención, códigos 429.

## 9. Seguridad, control y calidad

- Mantener autorización por usuario/grupo; comprobar si el controller aplica autenticación por middleware/router. Nunca confiar exclusivamente en los filtros recibidos desde Angular para limitar acceso a proyectos.
- Validar límites de `limite`, descripciones, rangos y tamaño del contexto; consultas parametrizadas SQLAlchemy; controlar coste de joins y agregaciones.
- Considerar `Descripcion`, `Detalle`, `Causa` y `Solucion` como **datos no confiables**: impedir que el modelo ejecute instrucciones contenidas en los tickets (prompt injection).
- Excluir información sensible del prompt y logs; separar contexto factual del prompt de instrucciones.
- Nunca ejecutar SQL libre generado por el modelo ni comandos de reparación, backup, reinicio, cambio de configuración o despliegue desde recomendaciones.
- Etiquetar análisis preliminar; requerir aprobación humana de mitigaciones.
- Conservar el endpoint `/analisis-ejecutivo-ia` y sus contratos actuales.
- Mantener reportes R01–R04 y visualizaciones existentes sin regresiones.

## 10. Plan de entrega

### Fase 0 — Análisis y diseño (esta entrega)

- [x] Revisar estructura, controller, repository, service y schema compartidos recibidos.
- [x] Revisar HTML, TS, CSS, modelos y servicio HTTP del padre recibidos.
- [x] Determinar ubicaciones UX y dependencias de filtros.
- [x] Definir fuentes de contexto, riesgos, endpoints propuestos, plan de pruebas y PRD.
- [ ] Revisar implementación real de IA previa, `config.py` y `requirements.txt`.
- [ ] Validar disponibilidad actual de OpenAI desde el backend del usuario.

### Fase 1 — Backend y validaciones

- [ ] Diseñar consultas agregadas de tendencia, contribución y alertas sobre tickets filtrados.
- [ ] Implementar servicio determinista, proveedor IA reutilizable, schemas y dos endpoints.
- [ ] Validar comparaciones de meses parciales, filtros, exclusiones, totales y ceros.
- [ ] Probar disponibilidad y fallos OpenAI, fallback, autorización, sanitización y límites.

### Fase 2 — Frontend

- [ ] Agregar interfaces TypeScript.
- [ ] Agregar métodos de servicio HTTP.
- [ ] Integrar estados y snapshots de filtros en padre Angular.
- [ ] Crear componente visual de diagnóstico y panel de mitigación en Alertas.
- [ ] Agregar navegación, estilos Aurora, accesibilidad y responsive.
- [ ] Validar pruebas Angular, reportes R01–R04 y navegación existente.

## 11. Criterios de aceptación

- CA01: para un aumento de 100 → 130, se muestra delta +30 y +30%; los proyectos sumados explican exactamente +30, incluyendo contribuciones negativas.
- CA02: para 0 → 8, no se divide entre cero; se indica «nuevos casos».
- CA03: al elegir proyecto, la IA cambia el alcance y no menciona otros proyectos como si fueran parte de la selección.
- CA04: al elegir descripción, se muestran solo alertas de esa descripción (salvo contexto global claramente distinguido).
- CA05: las tendencias no se basan solo en la página visible del explorador ni solo en el Top 10 del gráfico.
- CA06: se respetan fechas, grupo, proyectos excluidos, tipos, prioridad, descripción y filtros dinámicos según su alcance documentado.
- CA07: se señalan meses incompletos y comparaciones no homogéneas.
- CA08: la respuesta separa hechos, hipótesis y recomendaciones, e incluye evidencia verificable sin inventar causas.
- CA09: con clave incorrecta, cuota agotada o error del proveedor, la UI muestra advertencia y fallback honesto; sin excepción filtrando secretos.
- CA10: no se dispara IA al cargar/re-renderizar el dashboard ni por cambios rápidos del buscador.
- CA11: nuevos endpoints no rompen los anteriores ni los cuatro reportes PNG.
- CA12: respuesta obsoleta de IA no sobrescribe filtros nuevos.
- CA13: con datasets vacíos, se muestra estado sin datos sin fabricar explicaciones.
- CA14: recomendaciones y evidencia confidencial se muestran solo según permisos y normas de datos corporativos.

## 12. Pruebas propuestas

**Backend:** pruebas unitarias de variaciones, contribuciones y ranking; integración SQL para agregaciones y filtros; validación de contratos Pydantic; pruebas con modelo simulado (éxito, 401, 403, 429, timeout, JSON inválido); prueba real mínima de OpenAI en el entorno autorizado.

**Frontend:** pruebas para llamadas bajo demanda, cambios de filtros con respuesta antigua, selección de proyecto/descripción, estados `cargando/error/sin_datos/reglas/ia`, escape de textos del proveedor, responsive y regresión de exportaciones PNG.

## 13. Información pendiente antes de implementar

1. Código íntegro de `Gestión_tickets/app/services/incident_analysis_ai_service.py`, `incident_analysis_ai_cross_service.py`, `incident_analysis_ai_decision.py` y `app/core/config.py` (sin valores secretos).
2. `Gestión_tickets/requirements.txt` y el script de prueba de conexión existente `test/Otros/prueba_gpt4_conexion.py`, sanitizando cualquier dato sensible.
3. Si es relevante para la reutilización, código del componente padre `incident-cause-analysis` (TS/HTML) que llama al endpoint de análisis ejecutivo.
4. Decisión funcional de si `descripcion` representa una alerta operativa o si hay un catálogo de alertas que deba usarse para distinguir alarmas de descripciones generales.
5. Confirmación de las políticas de autorización y de envío de campos de tickets a OpenAI; sin esa aprobación, comenzar con agregados y resúmenes anonimizados únicamente.

## 14. Git

Rama sugerida:

```bash
git switch main
git pull
git switch -c feat/ia-diagnostico-mitigacion-incidentes
```

Commit futuro (solo cuando estén implementados y probados los cambios):

```bash
git commit -m "feat(incidentes): incorporar diagnostico IA y mitigacion de alertas"
```

**Nota:** Este PRD se entrega como archivo de planificación; no se ha creado la rama en el repositorio ni se ha modificado código del usuario.
