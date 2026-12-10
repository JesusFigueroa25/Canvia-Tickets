"""Claves internas; no derivar scope ni identidad de BD de datos HTTP sin validar."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from math import isfinite
from typing import Hashable


def _freeze(value):
    """Preserva tipos y orden de secuencias. Solo ordena claves de diccionario."""
    t = type(value)
    if value is None:
        return ('none',)
    if t in (str, bool, int, bytes):
        return (t.__name__, value)
    if t is float:
        if not isfinite(value):
            raise ValueError('Filtro no finito')
        return ('float', value.hex())
    if t is Decimal:
        if not value.is_finite():
            raise ValueError('Filtro no finito')
        return ('decimal', tuple(value.as_tuple()))
    if t in (datetime, date, time):
        return (t.__name__, value.isoformat(), getattr(value, 'fold', 0))
    if t is timedelta:
        return ('timedelta', value.days, value.seconds, value.microseconds)
    if t in (list, tuple):
        return (t.__name__, tuple(_freeze(v) for v in value))
    if t is dict and all(type(k) is str for k in value):
        return ('dict', tuple((k, _freeze(v)) for k, v in sorted(value.items())))
    raise TypeError(f'Tipo de filtro no admitido: {t.__name__}')


@dataclass(frozen=True, repr=False)
class CacheKey:
    namespace: str
    operation: str
    bind: Hashable
    scope: str
    version: str
    filters: tuple
    source_versions: tuple


def build_cache_key(*, namespace: str, operation: str, bind: Hashable,
                    scope: str | None, version: str, filters: dict,
                    source_versions: dict | None = None) -> CacheKey | None:
    """Sin scope confiable o bind: bypass. Las versiones de fuentes son opcionales
    solo en modo local; el integrador debe exigirlas cuando se necesite coherencia.
    No deduplica listas ni hace casefold: eso corresponde a cada servicio.
    """
    if not scope or not isinstance(scope, str) or not scope.strip() or bind is None:
        return None
    if not all(isinstance(v, str) and v.strip() for v in (namespace, operation, version)):
        raise ValueError('namespace, operation y version son obligatorios')
    hash(bind)
    return CacheKey(namespace, operation, bind, scope, version,
                    _freeze(filters), _freeze(source_versions or {}))
