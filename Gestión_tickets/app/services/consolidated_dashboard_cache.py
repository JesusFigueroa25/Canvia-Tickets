"""Cache de lecturas agregadas de los dashboards, opt-in exclusivo para GETs.

No usar para importaciones, IA, validaciones de frescura o sesiones de escritura.
La autorización debe existir antes de este punto; el opt-in no concede permisos.
"""
from logging import getLogger
from app.core.cache import dashboard_cache
from app.core.cache_keys import build_cache_key
from app.core.config import settings
from app.core.resolutor_horas_cache_namespaces import MODULO_POR_HORAS, NAMESPACES_HORAS

logger = getLogger("uvicorn.error.canvia.consolidated_cache")
_PHASE13 = frozenset({'incident_sla', 'requirement_sla', 'task_consolidated', 'change_consolidated'})
_PHASE14 = frozenset({
    'requirement_manual_updates',
    'tickets_ocupabilidad',
    'tickets_report_times',
    'requirement_ocupabilidad',
    'n1_cedsp'
})
_PHASE15 = frozenset({'daily_report', 'home', 'requirement_categorization_audit'})
_NAMESPACES = frozenset({'incident_consolidated', 'requirement_consolidated'}) | _PHASE13 | _PHASE14 | _PHASE15 | NAMESPACES_HORAS
_VERSION = 'consolidated-aggregates-v1'


def cached_consolidated_read(db, namespace, operation, filtros, params, loader, *, cache=dashboard_cache):
    if namespace not in _NAMESPACES:
        raise ValueError('Namespace de consolidados no admitido')
    if not cache.enabled or namespace not in cache.modules:
        return loader()
    modulo_base = MODULO_POR_HORAS.get(namespace, namespace)
    if namespace in NAMESPACES_HORAS and (
        not settings.CANVIA_CACHE_PHASE14_LOCAL_COHERENCE
        or not settings.CANVIA_CACHE_SQL_DETECTION
    ):
        logger.info("[CONSOLIDATED CACHE] BYPASS | module=%s | reason=report_times_coherence", namespace)
        return loader()
    if modulo_base in _PHASE15:
        coherence = settings.CANVIA_CACHE_PHASE15_LOCAL_COHERENCE
        scope_name = 'phase15_cache_scope'
        shared = settings.CANVIA_PHASE15_SHARED_CACHE
        shared_scope = 'shared-authorized-phase15-db'
        if namespace == 'requirement_categorization_audit' and not settings.CANVIA_CACHE_AUDIT_LOCAL_COHERENCE:
            logger.info("[CONSOLIDATED CACHE] BYPASS | module=%s | reason=audit_coherence", namespace)
            return loader()
    elif modulo_base in _PHASE14:
        coherence = settings.CANVIA_CACHE_PHASE14_LOCAL_COHERENCE
        scope_name = 'phase14_cache_scope'
        shared = settings.CANVIA_PHASE14_SHARED_CACHE
        shared_scope = 'shared-authorized-phase14-db'
        if namespace == 'requirement_ocupabilidad' and not settings.CANVIA_CACHE_PROJECT_CATALOG_LOCAL_COHERENCE:
            logger.info("[CONSOLIDATED CACHE] BYPASS | module=%s | reason=project_catalog_coherence", namespace)
            return loader()
    elif modulo_base in _PHASE13:
        coherence = settings.CANVIA_CACHE_PHASE13_LOCAL_COHERENCE
        scope_name = 'phase13_cache_scope'
        shared = settings.CANVIA_PHASE13_SHARED_CACHE
        shared_scope = 'shared-authorized-phase13-db'
    else:
        coherence = settings.CANVIA_CACHE_CONSOLIDATED_LOCAL_COHERENCE
        scope_name = 'consolidated_cache_scope'
        shared = settings.CANVIA_CONSOLIDATED_SHARED_CACHE
        shared_scope = 'shared-authorized-consolidated-db'
    if not coherence:
        logger.info("[CONSOLIDATED CACHE] BYPASS | module=%s | reason=coherence", namespace)
        return loader()
    scope = db.info.get(scope_name)
    if scope is None and shared:
        scope = shared_scope
    if not isinstance(scope, str) or not scope.strip():
        logger.info("[CONSOLIDATED CACHE] BYPASS | module=%s | reason=scope", namespace)
        return loader()
    # No almacenar resultados de sesiones con cambios ORM pendientes.
    if any(getattr(db, name, ()) for name in ('new', 'dirty', 'deleted')):
        return loader()
    # No compartir resultados de una transacción abierta previamente, por ejemplo
    # una sesión con escrituras SQL Core ya ejecutadas o lecturas de otro instante.
    if hasattr(db, 'in_transaction') and db.in_transaction():
        return loader()
    fields = filtros.model_dump(mode='python') if filtros is not None else {}
    # Identidades/texto libre y páginas profundas: cardinalidad alta. Se preserva
    # la consulta original, incluyendo cadenas vacías y orden de las listas.
    if any(fields.get(k) for k in ('ticket_id', 'detalle_id', 'descripcion')):
        return loader()
    if params.get('buscar') or params.get('resolutor') or params.get('pagina', 1) > 1:
        return loader()
    try:
        key = build_cache_key(namespace=namespace, operation=operation,
                              bind=db.get_bind(), scope=scope, version=_VERSION,
                              filters={'filtros': fields, 'params': params})
    except (TypeError, ValueError, RecursionError):
        return loader()
    value = cache.get_or_load(key, loader)
    stats = cache.stats()
    logger.info("[CONSOLIDATED CACHE] CENTRAL | module=%s | operation=%s | global_hits=%s | global_misses=%s | global_entries=%s | estimated_bytes=%s",
                namespace, operation, stats.get("HIT", 0), stats.get("MISS", 0),
                stats["entries"], stats["estimated_bytes"])
    return value
