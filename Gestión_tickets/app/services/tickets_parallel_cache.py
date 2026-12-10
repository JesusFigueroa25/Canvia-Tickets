"""Adaptador de ParallelSnapshot al motor central. No consulta SQL directamente."""
from collections import defaultdict
from logging import getLogger
from os import getenv
from app.core.cache import dashboard_cache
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
    data = cache.get_or_load(key, lambda: snapshot_to_data(loader()))
    stats = cache.stats()
    logger.info("[PARALLEL CACHE] CENTRAL | hits=%s | misses=%s | waits=%s | skipped=%s | entries=%s | estimated_bytes=%s",
                stats.get("HIT", 0), stats.get("MISS", 0), stats.get("WAIT", 0),
                stats.get("SKIPPED", 0), stats["entries"], stats["estimated_bytes"])
    return snapshot_from_data(data)
