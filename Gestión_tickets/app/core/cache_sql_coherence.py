"""Observa importaciones confirmadas de Ocupabilidad; nunca escribe en SQL Server.

La consulta de auditoría se hace fuera del RLock de DashboardCache. Una sola
comprobación por intervalo y proceso. Si no hay una observación vigente,
no utilizar la RAM para las fuentes cubiertas.
"""
from logging import getLogger
from threading import Condition
from time import monotonic

from app.core.config import settings

logger = getLogger(__name__)
AUDITED_SOURCES = frozenset({"tickets_report_times", "tickets_manual_updates"})

AUDIT_QUERY = """
SELECT Eir_Tipo, MAX(Eir_ID) AS ultimo_id, COUNT(*) AS total
FROM import_run
WHERE Eir_Tipo IN ('tickets_report_times', 'tickets_manual_updates')
  AND Eir_Estado = 'SUCCESS'
  AND Eir_SQLServer_Status = 'SUCCESS'
  AND Eir_Fecha_Fin IS NOT NULL
  AND (Eir_Tickets_Nuevos > 0 OR Eir_Tickets_Modificados > 0)
GROUP BY Eir_Tipo
"""


def _read_audit(bind):
    """Usar el motor real de los dashboards y una conexión independiente.

    READ COMMITTED: no observar filas/contadores de una transacción fallida.
    El timeout de consulta de pyodbc se restaura antes de devolver al pool.
    """
    from sqlalchemy import text
    from app.database.sqlserver import sqlserver_engine
    if bind is not sqlserver_engine:
        raise RuntimeError("Bind SQL Server distinto del configurado")
    with bind.connect() as conn:
        conn = conn.execution_options(isolation_level="READ COMMITTED")
        driver = conn.connection.driver_connection
        original_timeout = driver.timeout
        try:
            driver.timeout = 3
            return conn.execute(text(AUDIT_QUERY)).all()
        finally:
            driver.timeout = original_timeout


class SQLAuditObserver:
    """Observaciones inmutables; no prestar resultados caducados ni de otro bind."""

    def __init__(self, read, *, interval=2, clock=monotonic, wait_seconds=1):
        self._read = read
        self._interval = interval
        self._clock = clock
        self._wait_seconds = wait_seconds
        self._condition = Condition()
        self._busy = False
        self._bind = None
        self._versions = None
        self._until = 0.0

    def refresh(self, bind):
        with self._condition:
            if self._busy:
                self._condition.wait_for(lambda: not self._busy, timeout=self._wait_seconds)
                # El lector posterior decidirá si aún existe un snapshot válido.
                return
            if self._bind is bind and self._clock() < self._until:
                return
            previous = self._versions if self._bind is bind else None
            self._busy = True
            self._bind = bind
            self._versions = None
            start = self._clock()
        versions = None
        try:
            values = {source: (0, 0) for source in AUDITED_SOURCES}
            for source, ident, count in self._read(bind):
                if source not in values or values[source] != (0, 0):
                    raise RuntimeError("Fuente SQL inesperada o duplicada")
                if type(ident) is not int or type(count) is not int or ident <= 0 or count <= 0:
                    raise RuntimeError("Version SQL invalida")
                values[source] = (ident, count)
            versions = tuple(sorted(values.items()))
            if previous is not None and previous != versions:
                logger.info("[CANVIA CACHE] SQL_AUDIT_CHANGED | fuentes=%s",
                            ",".join(s for s, v in versions if dict(previous).get(s) != v))
        except Exception:
            # No imprimir detalles SQL ni cadenas de conexión.
            logger.warning("[CANVIA CACHE] SQL_AUDIT_UNAVAILABLE | bypass")
        finally:
            with self._condition:
                self._versions = versions
                # Medir desde el inicio de la lectura, no desde su final:
                # una consulta lenta no extiende artificialmente la frescura.
                self._until = start + self._interval
                if versions is None:
                    # Amortiguar fallas sin reutilizar ninguna entrada anterior.
                    self._until = self._clock() + self._interval
                self._busy = False
                self._condition.notify_all()

    def versions(self, bind, relevant):
        """Sin IO; seguro bajo el RLock de DashboardCache."""
        with self._condition:
            if (self._busy or self._bind is not bind or self._versions is None
                    or self._clock() >= self._until):
                return None
            return tuple((source, epoch) for source, epoch in self._versions
                         if source in relevant)


observer = SQLAuditObserver(_read_audit, interval=settings.CANVIA_CACHE_SQL_CHECK_SECONDS)


def relevant_sources(namespace):
    from app.core.cache_dependencies import SOURCE_DEPENDENCIES
    return frozenset(source for source in AUDITED_SOURCES
                     if namespace == source or namespace in SOURCE_DEPENDENCIES[source])


def prepare_sql_coherence(key):
    if settings.CANVIA_CACHE_SQL_DETECTION and relevant_sources(key.namespace):
        observer.refresh(key.bind)


def sql_versions(key):
    """() fuera de alcance; None significa comprobación no disponible."""
    if not settings.CANVIA_CACHE_SQL_DETECTION:
        return ()
    relevant = relevant_sources(key.namespace)
    if not relevant:
        return ()
    return observer.versions(key.bind, relevant)
