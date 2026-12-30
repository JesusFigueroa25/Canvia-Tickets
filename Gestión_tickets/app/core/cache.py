"""Cache-aside local al proceso. No contiene lógica SQL ni autorización HTTP."""
from collections import OrderedDict, Counter
from concurrent.futures import Future
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from logging import getLogger
from sys import getsizeof
from threading import RLock, BoundedSemaphore, local
from time import monotonic
from typing import Callable, Any
from uuid import UUID

from app.core.cache_keys import CacheKey
from app.core.config import settings
from app.core.resolutor_horas_cache_namespaces import NAMESPACES_HORAS
from app.core.parallel_profile import enabled as parallel_profile_enabled, logger as profile_logger

logger = getLogger(__name__)
_UNCACHED = object()
_SCALARS = {type(None), bool, int, float, str, bytes, date, datetime, time, timedelta, Decimal, UUID}
_CONTAINERS = {dict, list, tuple, set, frozenset}


def _data_size(value: Any, limit: int) -> int:
    """Estimación profunda para DTOs básicos, no RSS. Rechaza ORM/objetos arbitrarios."""
    seen = set()
    active = set()
    total = 0

    def visit(obj):
        nonlocal total
        t = type(obj)
        if t not in _SCALARS and t not in _CONTAINERS:
            raise TypeError(f'Tipo no admitido: {t.__name__}')
        oid = id(obj)
        if oid in active:
            raise TypeError('Estructura cíclica')
        if oid in seen:
            return
        seen.add(oid)
        total += getsizeof(obj)
        if total > limit:
            raise OverflowError('Entrada excede presupuesto')
        if t in _CONTAINERS:
            active.add(oid)
            if t is dict:
                for k, v in obj.items():
                    visit(k)
                    visit(v)
            else:
                for item in obj:
                    visit(item)
            active.remove(oid)
    visit(value)
    return total


@dataclass
class _Entry:
    value: Any
    expires: float
    weight: int


@dataclass
class _Flight:
    future: Future
    obsolete: bool = False


class DashboardCache:
    def __init__(self, *, enabled: bool, modules, ttl: int = 1800,
                 max_per_module: int = 5, max_entries: int = 20,
                 max_bytes: int = 134217728, max_bytes_per_module: int = 67108864,
                 max_inflight: int = 4, clock: Callable[[], float] = monotonic,
                 max_per_namespace: dict[str, int] | None = None,
                 coherence_key: Callable[[CacheKey], CacheKey | None] | None = None,
                 prepare_coherence: Callable[[CacheKey], None] | None = None):
        if min(ttl, max_per_module, max_entries, max_bytes, max_bytes_per_module, max_inflight) <= 0:
            raise ValueError('Los límites de caché deben ser positivos')
        self.enabled = enabled
        self.modules = frozenset(modules)
        self.ttl = ttl
        self.max_per_module = max_per_module
        self._max_per_namespace = dict(max_per_namespace or {})
        if any(type(limit) is not int or limit <= 0 for limit in self._max_per_namespace.values()):
            raise ValueError('Los límites por namespace deben ser enteros positivos')
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self.max_bytes_per_module = min(max_bytes_per_module, max_bytes)
        self._clock = clock
        self._coherence_key = coherence_key
        self._prepare_coherence = prepare_coherence
        self._lock = RLock()
        self._slots = BoundedSemaphore(max_inflight)
        self._local = local()
        self._entries = OrderedDict()
        self._flights = {}
        self._stats = Counter()
        self._namespace_stats = {name: Counter() for name in self.modules}
        self._bytes = 0

    def _record(self, event, namespace='-'):
        self._stats[event] += 1
        if namespace in self._namespace_stats:
            self._namespace_stats[namespace][event] += 1
        if namespace == "tickets_manual_updates" and parallel_profile_enabled():
            profile_logger.info("[PARALLEL PROFILE] CACHE_EVENT | event=%s", event)
        logger.info('[CANVIA CACHE] %s | module=%s | entries=%d | estimated_bytes=%d',
                    event, namespace, len(self._entries), self._bytes)

    def _remove(self, key, event):
        entry = self._entries.pop(key)
        self._bytes -= entry.weight
        self._record(event, key.namespace)

    def _expire(self):
        now = self._clock()
        for key, entry in list(self._entries.items()):
            if entry.expires <= now:
                self._remove(key, 'EXPIRED')

    def _store(self, key, value, weight, ttl):
        # LRU por módulo y global; peso incluye valor y estimación de clave/entrada.
        module_keys = [k for k in self._entries if k.namespace == key.namespace]
        module_bytes = sum(self._entries[k].weight for k in module_keys)
        while module_keys and (len(module_keys) >= self._max_per_namespace.get(key.namespace, self.max_per_module) or
                               module_bytes + weight > self.max_bytes_per_module):
            victim = module_keys.pop(0)
            module_bytes -= self._entries[victim].weight
            self._remove(victim, 'EVICTED')
        while self._entries and (len(self._entries) >= self.max_entries or
                                 self._bytes + weight > self.max_bytes):
            self._remove(next(iter(self._entries)), 'EVICTED')
        self._entries[key] = _Entry(value, self._clock() + ttl, weight)
        self._bytes += weight
        self._record('STORED', key.namespace)

    def _run(self, loader):
        # Las funciones cacheadas no deben anidarse; las anidadas omiten caché.
        if getattr(self._local, 'loading', False):
            return loader()
        with self._slots:
            self._local.loading = True
            try:
                return loader()
            finally:
                self._local.loading = False

    def _copy(self, value, key, event):
        if key.namespace != "tickets_manual_updates" or not parallel_profile_enabled():
            return deepcopy(value)
        started = monotonic()
        try:
            return deepcopy(value)
        finally:
            profile_logger.info("[PARALLEL PROFILE] COPY | event=%s | seconds=%.6f",
                                event, monotonic() - started)

    @staticmethod
    def _epoch(key):
        versions = key.source_versions
        if versions and isinstance(versions[-1], tuple) and versions[-1][0] == "occupancy_epoch":
            return versions[-1]
        return None

    def _prune_generation(self, original, current):
        epoch = self._epoch(current) if current is not None else None
        def obsolete(k):
            return (k.namespace == original.namespace and k.bind == original.bind
                    and self._epoch(k) is not None and self._epoch(k) != epoch)
        for k in list(self._entries):
            if obsolete(k):
                self._remove(k, 'OBSOLETE_GENERATION')
        for k, flight in list(self._flights.items()):
            if obsolete(k):
                flight.obsolete = True
                del self._flights[k]

    def get_or_load(self, key: CacheKey | None, loader: Callable[[], Any], *, ttl: int | None = None):
        """Solo lecturas puras. El llamador valida permisos ANTES de invocar.
        No usar sobre una transacción que contiene escrituras no confirmadas.
        Los valores no soportados o demasiado grandes se devuelven sin cachear.
        """
        if ttl is not None and ttl <= 0:
            raise ValueError('TTL debe ser positivo')
        if (not self.enabled or key is None or key.namespace not in self.modules
                or getattr(self._local, 'loading', False)):
            with self._lock:
                self._record('BYPASS', key.namespace if key else '-')
            return loader()
        original_key = key
        # Posible consulta SQL fuera del bloqueo del motor.
        if self._prepare_coherence is not None:
            self._prepare_coherence(original_key)
        with self._lock:
            if self._coherence_key is not None:
                key = self._coherence_key(original_key)
                # Serializar la observación local de generaciones con el acceso
                # a entradas: un lector atrasado no elimina la generación nueva.
                self._prune_generation(original_key, key)
                if key is None:
                    self._record('BYPASS', original_key.namespace)
            if key is not None:
                self._expire()
                entry = self._entries.get(key)
                if entry is not None:
                    self._entries.move_to_end(key)
                    self._record('HIT', key.namespace)
                else:
                    flight = self._flights.get(key)
                    leader = flight is None
                    if leader:
                        flight = _Flight(Future())
                        self._flights[key] = flight
                        self._record('MISS', key.namespace)
                    else:
                        self._record('WAIT', key.namespace)
        if key is None:
            return loader()
        if entry is not None:
            return self._copy(entry.value, key, "HIT")
        if not leader:
            started = monotonic()
            try:
                result = flight.future.result()
            finally:
                logger.info('[CANVIA CACHE] WAIT_TIME | module=%s | seconds=%.4f',
                            key.namespace, monotonic() - started)
            return self._run(loader) if result is _UNCACHED else self._copy(result, key, "WAIT")
        started = monotonic()
        try:
            # Incluye la preparación del valor dentro del límite de productores.
            with self._slots:
                self._local.loading = True
                try:
                    queue_seconds = monotonic() - started
                    load_started = monotonic()
                    try:
                        value = loader()
                    finally:
                        logger.info('[CANVIA CACHE] LOAD_TIME | module=%s | queue_seconds=%.4f | seconds=%.4f',
                                    key.namespace, queue_seconds, monotonic() - load_started)
                    stored = _UNCACHED
                    profile_started = monotonic()
                    try:
                        key_weight = _data_size((key.namespace, key.operation, key.scope,
                                                 key.version, key.filters, key.source_versions),
                                                self.max_bytes_per_module)
                        weight = _data_size(value, self.max_bytes_per_module) + key_weight + 512
                        if weight > self.max_bytes_per_module:
                            raise OverflowError('Entrada excede presupuesto')
                        stored = self._copy(value, key, "STORE")
                        # La copia puede tener diferente tamaño de contenedores.
                        weight = max(weight, _data_size(stored, self.max_bytes_per_module) + key_weight + 512)
                        if weight > self.max_bytes_per_module:
                            raise OverflowError('Copia excede presupuesto')
                    except (TypeError, OverflowError, RecursionError, ValueError):
                        stored = _UNCACHED
                    if key.namespace == "tickets_manual_updates" and parallel_profile_enabled():
                        profile_logger.info("[PARALLEL PROFILE] ADMISSION | seconds=%.6f | weight_bytes=%s | queue_seconds=%.6f",
                                            monotonic() - profile_started,
                                            weight if stored is not _UNCACHED else -1, queue_seconds)
                    if self._prepare_coherence is not None:
                        self._prepare_coherence(original_key)
                    with self._lock:
                        self._expire()
                        if self._coherence_key is not None and not flight.obsolete:
                            current = self._coherence_key(original_key)
                            self._prune_generation(original_key, current)
                            if current != key:
                                flight.obsolete = True
                        if flight.obsolete:
                            self._record('DISCARDED', key.namespace)
                        elif stored is _UNCACHED:
                            self._record('SKIPPED', key.namespace)
                        else:
                            self._store(key, stored, weight, ttl if ttl is not None else self.ttl)
                        if self._flights.get(key) is flight:
                            del self._flights[key]
                        flight.future.set_result(stored)
                    return value
                finally:
                    self._local.loading = False
        except BaseException as exc:
            with self._lock:
                if self._flights.get(key) is flight:
                    del self._flights[key]
                self._record('LOAD_ERROR', key.namespace)
                if not flight.future.done():
                    flight.future.set_exception(exc)
            raise

    def invalidate(self, namespaces=None):
        """Invalida entradas y desacopla vuelos antiguos; las lecturas ya iniciadas
        pueden finalizar, pero no repueblan la caché. No es invalidación distribuida.
        """
        selected = None if namespaces is None else frozenset(namespaces)
        with self._lock:
            for key in list(self._entries):
                if selected is None or key.namespace in selected:
                    self._remove(key, 'INVALIDATED_ENTRY')
            for key, flight in list(self._flights.items()):
                if selected is None or key.namespace in selected:
                    flight.obsolete = True
                    del self._flights[key]
            self._record('INVALIDATED')

    def stats_for_namespace(self, namespace):
        with self._lock:
            self._expire()
            entries = [entry for key, entry in self._entries.items() if key.namespace == namespace]
            return {**self._namespace_stats.get(namespace, {}),
                    'entries': len(entries), 'estimated_bytes': sum(entry.weight for entry in entries),
                    'inflight_keys': sum(key.namespace == namespace for key in self._flights)}

    def stats(self):
        with self._lock:
            self._expire()
            return {**self._stats, 'entries': len(self._entries),
                    'estimated_bytes': self._bytes, 'inflight_keys': len(self._flights)}


from app.core.cache_coherence import coherent_cache_key
from app.core.cache_sql_coherence import prepare_sql_coherence

dashboard_cache = DashboardCache(
    coherence_key=coherent_cache_key,
    prepare_coherence=prepare_sql_coherence,
    enabled=settings.CANVIA_CACHE_ENABLED,
    modules=settings.CANVIA_CACHE_MODULES,
    ttl=settings.CANVIA_CACHE_TTL_SECONDS,
    max_per_module=settings.CANVIA_CACHE_MAX_ENTRIES_PER_MODULE,
    max_entries=settings.CANVIA_CACHE_MAX_TOTAL_ENTRIES,
    max_bytes=settings.CANVIA_CACHE_MAX_BYTES,
    max_bytes_per_module=settings.CANVIA_CACHE_MAX_BYTES_PER_MODULE,
    max_inflight=settings.CANVIA_CACHE_MAX_INFLIGHT,
    max_per_namespace={
        **{nombre: settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED for nombre in NAMESPACES_HORAS},
        'incident_consolidated': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'requirement_consolidated': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'incident_sla': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'requirement_sla': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'task_consolidated': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'change_consolidated': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'tickets_report_times': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'n1_cedsp': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'tickets_ocupabilidad': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'requirement_ocupabilidad': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'requirement_manual_updates': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'daily_report': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'home': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
        'requirement_categorization_audit': settings.CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED,
    },
)





