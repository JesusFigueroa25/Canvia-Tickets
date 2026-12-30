"""Dependencias verificadas de los dashboards. Ampliar únicamente tras revisar SQL y ETL."""
from types import MappingProxyType
from logging import getLogger
from app.core.cache import dashboard_cache, DashboardCache
from app.core.resolutor_horas_cache_namespaces import HORAS_POR_MODULO, NAMESPACES_HORAS

SOURCE_DEPENDENCIES = MappingProxyType({
    'tickets_report_times': frozenset({
        'change_consolidated',
        'requirement_ocupabilidad',
        'tickets_manual_updates',
        'tickets_parallel_v2',
        'tickets_ocupabilidad',
        'tickets_report_times',
        'n1_cedsp'
    }) | NAMESPACES_HORAS,
    'tickets_manual_updates': frozenset({'requirement_manual_updates', 'tickets_ocupabilidad'}),
    'project_catalog': frozenset({'requirement_ocupabilidad'}),
    'incident_consolidated': frozenset({'daily_report', 'home', 'incident_consolidated', 'tickets_manual_updates'}) | frozenset({HORAS_POR_MODULO['incident_consolidated']}),
    'requirement_consolidated': frozenset({'daily_report', 'home', 'requirement_categorization_audit', 'requirement_consolidated', 'requirement_manual_updates', 'requirement_ocupabilidad', 'tickets_manual_updates'}) | frozenset({HORAS_POR_MODULO['requirement_consolidated']}),
    'task_consolidated': frozenset({'change_consolidated', 'daily_report', 'home', 'task_consolidated', 'tickets_manual_updates'}) | frozenset({HORAS_POR_MODULO['task_consolidated']}),
    'change_consolidated': frozenset({'change_consolidated'}) | frozenset({HORAS_POR_MODULO['change_consolidated']}),
    'incident_sla': frozenset({'home', 'incident_sla'}) | frozenset({HORAS_POR_MODULO['incident_sla']}),
    'requirement_sla': frozenset({'home', 'requirement_sla'}) | frozenset({HORAS_POR_MODULO['requirement_sla']}),
    'requirement_categorization_audit': frozenset({'requirement_categorization_audit'}),
})


def invalidate_sources_after_commit(*sources: str, cache: DashboardCache = dashboard_cache):
    """Llamar solo DESPUÉS de commit exitoso. Fuentes desconocidas: limpiar todo
    por precaución. Solo afecta este proceso; las conexiones ETL se integran en 1.1.
    """
    if not sources:
        return frozenset()
    if any(source not in SOURCE_DEPENDENCIES for source in sources):
        cache.invalidate()
        return None
    namespaces = frozenset().union(*(SOURCE_DEPENDENCIES[s] for s in sources))
    cache.invalidate(namespaces)
    return namespaces


def invalidate_sources_safely_after_commit(*sources: str, cache: DashboardCache = dashboard_cache, changed: bool = True):
    """Un fallo de caché no debe reportar como fallida una importación confirmada.
    Si la invalidación falla, deshabilita el motor de este proceso (fail closed).
    """
    if not changed:
        return frozenset()
    try:
        return invalidate_sources_after_commit(*sources, cache=cache)
    except Exception:
        cache.enabled = False
        getLogger(__name__).exception("[CANVIA CACHE] INVALIDATION_ERROR | cache disabled")
        return None

