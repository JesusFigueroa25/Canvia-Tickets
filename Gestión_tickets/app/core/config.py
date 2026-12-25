import os
from dotenv import load_dotenv

load_dotenv()

def _cache_bool(name: str, default: str = "0") -> bool:
    value = os.getenv(name, default).strip()
    if value not in {"0", "1"}:
        raise ValueError(f"{name} debe ser 0 o 1")
    return value == "1"


def _cache_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        raise ValueError(f"{name} debe ser un entero positivo") from None
    if value <= 0:
        raise ValueError(f"{name} debe ser un entero positivo")
    return value


class Settings:
    DB_SERVER: str | None = os.getenv("DB_SERVER")
    DB_DATABASE: str | None = os.getenv("DB_DATABASE")
    DB_USERNAME: str | None = os.getenv("DB_USERNAME")
    DB_PASSWORD: str | None = os.getenv("DB_PASSWORD")
    JWT_SECRET_KEY: str | None = os.getenv("JWT_SECRET_KEY")

    CANVIA_CACHE_ENABLED = _cache_bool("CANVIA_CACHE_ENABLED")
    CANVIA_CACHE_MODULES = frozenset(
        name.strip() for name in os.getenv("CANVIA_CACHE_MODULES", "").split(",")
        if name.strip()
    )
    CANVIA_CACHE_TTL_SECONDS = _cache_int("CANVIA_CACHE_TTL_SECONDS", 1800)
    CANVIA_CACHE_MAX_ENTRIES_PER_MODULE = _cache_int("CANVIA_CACHE_MAX_ENTRIES_PER_MODULE", 5)
    CANVIA_CACHE_MAX_TOTAL_ENTRIES = _cache_int("CANVIA_CACHE_MAX_TOTAL_ENTRIES", 20)
    CANVIA_CACHE_MAX_BYTES = _cache_int("CANVIA_CACHE_MAX_BYTES", 134217728)
    CANVIA_CACHE_MAX_BYTES_PER_MODULE = _cache_int("CANVIA_CACHE_MAX_BYTES_PER_MODULE", 67108864)
    # Opt-in only after verifying authorization and single-process writer topology.
    CANVIA_CACHE_PARALLEL_LOCAL_COHERENCE = _cache_bool("CANVIA_CACHE_PARALLEL_LOCAL_COHERENCE")
    # Consolidated GETs: one entry per aggregate/parameter combination.
    CANVIA_CACHE_CONSOLIDATED_LOCAL_COHERENCE = _cache_bool("CANVIA_CACHE_CONSOLIDATED_LOCAL_COHERENCE")
    CANVIA_CONSOLIDATED_SHARED_CACHE = _cache_bool("CANVIA_CONSOLIDATED_SHARED_CACHE")
    CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED = _cache_int("CANVIA_CACHE_MAX_ENTRIES_CONSOLIDATED", 32)
    # Fase 1.3: autorización y coherencia verificadas independientemente.
    CANVIA_CACHE_PHASE13_LOCAL_COHERENCE = _cache_bool("CANVIA_CACHE_PHASE13_LOCAL_COHERENCE")
    CANVIA_PHASE13_SHARED_CACHE = _cache_bool("CANVIA_PHASE13_SHARED_CACHE")
    # Fase 1.4: el catálogo requiere una garantía adicional de frescura.
    CANVIA_CACHE_PHASE14_LOCAL_COHERENCE = _cache_bool("CANVIA_CACHE_PHASE14_LOCAL_COHERENCE")
    CANVIA_PHASE14_SHARED_CACHE = _cache_bool("CANVIA_PHASE14_SHARED_CACHE")
    CANVIA_CACHE_PROJECT_CATALOG_LOCAL_COHERENCE = _cache_bool("CANVIA_CACHE_PROJECT_CATALOG_LOCAL_COHERENCE")
    # Fase 1.5: opt-in independiente; auditoría requiere control de escritores.
    CANVIA_CACHE_PHASE15_LOCAL_COHERENCE = _cache_bool("CANVIA_CACHE_PHASE15_LOCAL_COHERENCE")
    CANVIA_PHASE15_SHARED_CACHE = _cache_bool("CANVIA_PHASE15_SHARED_CACHE")
    CANVIA_CACHE_AUDIT_LOCAL_COHERENCE = _cache_bool("CANVIA_CACHE_AUDIT_LOCAL_COHERENCE")
    CANVIA_CACHE_MAX_INFLIGHT = _cache_int("CANVIA_CACHE_MAX_INFLIGHT", 4)
    # Opt-in de detección de importaciones SQL de Ocupabilidad.
    CANVIA_CACHE_SQL_DETECTION = _cache_bool("CANVIA_CACHE_SQL_DETECTION")
    CANVIA_CACHE_SQL_CHECK_SECONDS = _cache_int("CANVIA_CACHE_SQL_CHECK_SECONDS", 2)

settings = Settings()

