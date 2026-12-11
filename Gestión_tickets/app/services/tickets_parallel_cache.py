"""Adaptador de ParallelSnapshot al motor central. No consulta SQL directamente."""
from collections import defaultdict
from logging import getLogger
from os import getenv
from time import perf_counter
from app.core.cache import dashboard_cache, _data_size
from app.core.parallel_profile import enabled as parallel_profile_enabled, logger as profile_logger
from app.core.cache_keys import build_cache_key
from app.core.config import settings
from app.services.tickets_parallel_engine import ParallelSnapshot, Relation

logger = getLogger("app.services.tickets_manual_updates_service")
NAMESPACE = "tickets_manual_updates"


def snapshot_to_data(snapshot: ParallelSnapshot) -> dict:
    # Solo DTOs básicos; no guardar clases de dominio ni sesiones SQLAlchemy.
    return {
        "months": snapshot.months,
        "parents": snapshot.parents,
        "relations": {key: [(r.other, r.start, r.end) for r in values]
                      for key, values in snapshot.relations.items()},
        "evaluated": dict(snapshot.evaluated),
        "parallel": dict(snapshot.parallel),
        "originals": dict(snapshot.originals),
        "explorer": snapshot.explorer,
    }


def snapshot_from_data(data: dict) -> ParallelSnapshot:
    # El motor ya entrega una copia independiente (o DTO recién construido).
    # Evitar volver a ejecutar detect_relations y _ticket en cada HIT.
    snapshot = ParallelSnapshot.__new__(ParallelSnapshot)
    snapshot.months = data["months"]
    snapshot.parents = data["parents"]
    snapshot.relations = {key: [Relation(*row) for row in values]
                          for key, values in data["relations"].items()}
    snapshot.evaluated = defaultdict(set, data["evaluated"])
    snapshot.parallel = defaultdict(set, data["parallel"])
    snapshot.originals = defaultdict(list, data["originals"])
    snapshot.explorer = data["explorer"]
    return snapshot


def get_parallel_snapshot(db, desde, hasta, grupo, loader, *, cache=dashboard_cache):
    if not cache.enabled or NAMESPACE not in cache.modules:
        return loader()
    # Una caché RAM no es coherente entre procesos, ni ante escrituras externas.
    # Este opt-in no concede permisos; solo certifica una topología revisada.
    if not settings.CANVIA_CACHE_PARALLEL_LOCAL_COHERENCE:
        logger.info("[PARALLEL CACHE] BYPASS | coherence not confirmed")
        return loader()
    scope = db.info.get("parallel_cache_scope")
    if scope is None and getenv("CANVIA_PARALLEL_SHARED_CACHE", "0") == "1":
        scope = "shared-authorized-db"
    key = build_cache_key(namespace=NAMESPACE, operation="snapshot", bind=db.get_bind(),
                          scope=scope, version="parallel-dto-v1",
                          filters={"desde": desde, "hasta": hasta, "grupo": grupo})
    if key is None:
        logger.info("[PARALLEL CACHE] BYPASS | no authorized scope")
        return loader()
    profile = parallel_profile_enabled()

    def load_data():
        snapshot = loader()
        started = perf_counter()
        dto = snapshot_to_data(snapshot)
        if profile:
            profile_logger.info("[PARALLEL PROFILE] DTO_BUILD | seconds=%.6f", perf_counter() - started)
            started = perf_counter()
            for field, value in dto.items():
                try:
                    weight = _data_size(value, cache.max_bytes_per_module)
                except (TypeError, OverflowError, RecursionError, ValueError):
                    weight = -1
                profile_logger.info("[PARALLEL PROFILE] STRUCTURE | field=%s | estimated_bytes=%s", field, weight)
            profile_logger.info("[PARALLEL PROFILE] SIZE_DIAGNOSTIC | seconds=%.6f", perf_counter() - started)
        return dto

    data = cache.get_or_load(key, load_data)
    stats = cache.stats()
    logger.info("[PARALLEL CACHE] CENTRAL | hits=%s | misses=%s | waits=%s | skipped=%s | entries=%s | estimated_bytes=%s",
                stats.get("HIT", 0), stats.get("MISS", 0), stats.get("WAIT", 0),
                stats.get("SKIPPED", 0), stats["entries"], stats["estimated_bytes"])
    started = perf_counter()
    snapshot = snapshot_from_data(data)
    if profile:
        profile_logger.info("[PARALLEL PROFILE] REBUILD | seconds=%.6f", perf_counter() - started)
        ns = cache.stats_for_namespace(NAMESPACE)
        profile_logger.info("[PARALLEL PROFILE] NAMESPACE | hits=%s | misses=%s | waits=%s | skipped=%s | evicted=%s | expired=%s | entries=%s | estimated_bytes=%s",
                            ns.get("HIT", 0), ns.get("MISS", 0), ns.get("WAIT", 0), ns.get("SKIPPED", 0),
                            ns.get("EVICTED", 0), ns.get("EXPIRED", 0), ns["entries"], ns["estimated_bytes"])
    return snapshot

