"""Adaptador temporal V2 para DashboardCache. No crea otra caché ni consulta SQL."""
from contextlib import contextmanager
from dataclasses import fields
from logging import getLogger
from os import getenv
from types import MappingProxyType

from app.core.cache import dashboard_cache
from app.core.cache_keys import build_cache_key
from app.core.config import settings
from app.services.tickets_parallel_cache import _pack_data, _decode_data
from app.services.tickets_parallel_temporal import Accion, Atencion, Cruce, SnapshotTemporal

logger = getLogger(__name__)
NAMESPACE = "tickets_parallel_v2"
VERSION = "parallel-temporal-v2-cache-1"
_ACCION_FIELDS = tuple(f.name for f in fields(Accion))
_CRUCE_FIELDS = tuple(f.name for f in fields(Cruce))


def snapshot_to_data(snapshot: SnapshotTemporal) -> dict:
    """DTO sin ORM, mappingproxy ni clases de dominio; conserva la evidencia."""
    return {
        "ventana": snapshot.ventana,
        "atenciones": {
            clave: (
                a.resolutor,
                tuple(tuple(getattr(x, f) for f in _ACCION_FIELDS) for x in a.acciones),
                a.intervalos,
                a.metadatos.report_time_id,
            )
            for clave, a in snapshot.atenciones.items()
        },
        "cruces": tuple(tuple(getattr(c, f) for f in _CRUCE_FIELDS) for c in snapshot.cruces),
    }


def snapshot_from_data(data: dict) -> SnapshotTemporal:
    """Reconstruir solo objetos inmutables; nunca detectar cruces en un HIT."""
    atenciones = {}
    for clave, (resolutor, filas, intervalos, meta_id) in data["atenciones"].items():
        acciones = tuple(Accion(*row) for row in filas)
        meta = next(a for a in acciones if a.report_time_id == meta_id)
        atenciones[clave] = Atencion(clave, resolutor, acciones, intervalos, meta)
    return SnapshotTemporal(
        data["ventana"], MappingProxyType(atenciones),
        tuple(Cruce(*row) for row in data["cruces"]),
    )


def _ambito(db, cache):
    # Conservar opt-in, alcance autorizado y aislamiento de transacciones V1.
    # V2 exige adicionalmente detección SQL entre hosts.
    if (not cache.enabled or NAMESPACE not in cache.modules
            or not settings.CANVIA_CACHE_PARALLEL_LOCAL_COHERENCE
            or not settings.CANVIA_CACHE_SQL_DETECTION):
        return None
    if any(getattr(db, name, ()) for name in ("new", "dirty", "deleted")):
        return None
    if db.in_transaction():
        return None
    scope = db.info.get("parallel_cache_scope")
    if scope is None and getenv("CANVIA_PARALLEL_SHARED_CACHE", "0") == "1":
        scope = "shared-authorized-db"
    if not isinstance(scope, str) or not scope.strip():
        return None
    bind = db.get_bind()
    # Solo sesiones ligadas a un Engine (no una Connection/transacción ajena).
    if bind is None or not callable(getattr(bind, "connect", None)):
        return None
    return bind, scope


@contextmanager
def lectura_previa_paralelos(db, *, cache=dashboard_cache):
    """Las lecturas auxiliares no deben abrir una transacción en la sesión
    que después usará la caché. Solo separar en el contexto elegible ya
    autorizado para compartir lecturas confirmadas; si no, usar la sesión.
    """
    contexto = _ambito(db, cache)
    if (contexto is None or db.info.get("parallel_cache_scope") is not None
            or getenv("CANVIA_PARALLEL_SHARED_CACHE", "0") != "1"):
        # Un ámbito particular puede depender de información de la sesión.
        # No trasladar ese contexto a una conexión independiente.
        yield db
    else:
        with contexto[0].connect() as conn:
            yield conn


def get_parallel_snapshot_v2(db, desde, hasta, grupo, catalogo, loader, *, cache=dashboard_cache):
    contexto = _ambito(db, cache)
    if contexto is None:
        logger.info("[PARALLEL V2 CACHE] BYPASS | cache/scope/coherence/transaction")
        return loader()
    bind, scope = contexto
    key = build_cache_key(
        namespace=NAMESPACE, operation="snapshot", version=VERSION,
        bind=bind, scope=scope,
        filters={"desde": desde, "hasta": hasta, "grupo": grupo},
        source_versions={"catalogo": catalogo.huella, "catalogo_version": catalogo.version},
    )

    def load_data():
        # Reutilizar el empaquetado restringido de la caché de paralelos V1.
        # Los bytes se producen localmente y nunca se leen de HTTP/SQL/disco.
        return _pack_data(snapshot_to_data(loader()))

    payload = cache.get_or_load(key, load_data)
    data = _decode_data(payload) if type(payload) is bytes else payload
    snapshot = snapshot_from_data(data)
    stats = cache.stats_for_namespace(NAMESPACE)
    logger.info(
        "[PARALLEL V2 CACHE] hits=%s | misses=%s | waits=%s | skipped=%s | "
        "entries=%s | estimated_bytes=%s",
        stats.get("HIT", 0), stats.get("MISS", 0), stats.get("WAIT", 0),
        stats.get("SKIPPED", 0), stats["entries"], stats["estimated_bytes"],
    )
    return snapshot
