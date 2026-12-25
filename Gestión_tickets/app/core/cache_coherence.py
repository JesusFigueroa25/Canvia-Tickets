"""Coherencia local entre procesos CANVIA para las fuentes registradas.

Registro durable en la base SQLite YA usada por las automatizaciones.
No contiene datos de tickets, credenciales ni modifica el esquema SQL Server.
"""
from contextlib import closing
from dataclasses import replace
import argparse
import logging
import os
import sqlite3
from uuid import uuid4

from app.automations import store

logger = logging.getLogger(__name__)
def sources():
    from app.core.cache_dependencies import SOURCE_DEPENDENCIES
    return tuple(sorted(SOURCE_DEPENDENCIES))


def _registry(connection):
    row = connection.execute("SELECT id FROM occupancy_cache_registry WHERE singleton=1").fetchone()
    if row is None:
        raise RuntimeError("Registro de coherencia sin identidad")
    expected = os.getenv("CANVIA_CACHE_REGISTRY_ID", "").strip()
    if expected and row[0] != expected:
        raise RuntimeError("Identidad SQLite distinta de CANVIA_CACHE_REGISTRY_ID")
    return row[0]



def _connect(timeout):
    path = store.path()
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path, timeout=timeout)


def _initialize(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS occupancy_cache_epoch (
            source TEXT PRIMARY KEY,
            epoch TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS occupancy_cache_writer (
            token TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            started TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS occupancy_cache_registry (
            singleton INTEGER PRIMARY KEY CHECK(singleton=1), id TEXT NOT NULL
        )
    """)
    existing = connection.execute("SELECT id FROM occupancy_cache_registry WHERE singleton=1").fetchone()
    if existing is None:
        if os.getenv("CANVIA_CACHE_REGISTRY_ID", "").strip():
            raise RuntimeError("SQLite no inicializado para la identidad configurada")
        connection.execute("INSERT INTO occupancy_cache_registry VALUES(1, ?)", (uuid4().hex,))
    _registry(connection)
    for source in sources():
        connection.execute(
            "INSERT OR IGNORE INTO occupancy_cache_epoch VALUES (?, ?)",
            (source, uuid4().hex),
        )


def _read(connection):
    return connection.execute("""
        SELECT e.source, e.epoch,
               EXISTS(SELECT 1 FROM occupancy_cache_writer w WHERE w.source=e.source)
        FROM occupancy_cache_epoch e ORDER BY e.source
    """).fetchall()


def _snapshot():
    # Migración aditiva del registro 5.1. No elimina historial ni marcadores.
    with closing(_connect(0.25)) as connection:
        try:
            _registry(connection)
        except sqlite3.OperationalError as exc:
            if "no such table" not in str(exc).lower():
                raise
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                _initialize(connection)
        _registry(connection)
        rows = _read(connection)
        if {row[0] for row in rows} != set(sources()):
            raise RuntimeError("Registro de coherencia incompleto")
        return rows


def coherent_cache_key(key):
    """Clave distinta después de cada commit; bypass mientras hay escritor.

    Un lector iniciado antes del commit puede terminar con su resultado;
    no puede publicar una entrada bajo la nueva generación.
    """
    # Importación diferida: cache_dependencies referencia dashboard_cache.
    from app.core.cache_dependencies import SOURCE_DEPENDENCIES
    relevant = tuple(source for source in sources()
                     if key.namespace in SOURCE_DEPENDENCIES[source]
                     or key.namespace == source)
    if not relevant:
        return key
    try:
        rows = _snapshot()
        selected = tuple((source, epoch) for source, epoch, dirty in rows
                         if source in relevant)
        if any(dirty for source, epoch, dirty in rows if source in relevant):
            logger.info("[CANVIA CACHE] BYPASS | module=%s | reason=occupancy_writer", key.namespace)
            return None
        from app.core.cache_sql_coherence import sql_versions
        observed = sql_versions(key)
        if observed is None:
            logger.info("[CANVIA CACHE] BYPASS | module=%s | reason=sql_audit_unavailable", key.namespace)
            return None
        # Mantener occupancy_epoch como última versión: cache.py ya utiliza
        # ese elemento para podar entradas y vuelos antiguos por namespace.
        if observed:
            selected = (*selected, ("sql_audit", observed))
        return replace(key, source_versions=(*key.source_versions, ("occupancy_epoch", selected)))
    except (OSError, sqlite3.Error, RuntimeError):
        logger.warning("[CANVIA CACHE] BYPASS | module=%s | reason=occupancy_coherence_unavailable", key.namespace)
        return None


def _begin(source):
    if source not in sources():
        raise ValueError("Fuente de caché desconocida")
    _snapshot()
    token = uuid4().hex
    with closing(_connect(15)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        # No reparar silenciosamente un registro existente incompleto.
        _registry(connection)
        if {row[0] for row in _read(connection)} != set(sources()):
            raise RuntimeError("Registro de coherencia incompleto")
        connection.execute(
            "INSERT INTO occupancy_cache_writer VALUES (?, ?, ?)",
            (token, source, store.now()),
        )
    return token


def _finish(token):
    # Cambiar generación y retirar marcador es una sola transacción SQLite.
    # Si esta transacción falla, se conserva el marcador y los lectores
    # afectados seguirán consultando SQL en lugar de usar caché.
    with closing(_connect(15)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        _registry(connection)
        row = connection.execute(
            "SELECT source FROM occupancy_cache_writer WHERE token=?", (token,)
        ).fetchone()
        if row is None:
            raise RuntimeError("Marcador de importacion no encontrado")
        changed = connection.execute(
            "UPDATE occupancy_cache_epoch SET epoch=? WHERE source=?",
            (uuid4().hex, row[0]),
        )
        if changed.rowcount != 1:
            raise RuntimeError("Generacion de la fuente no encontrada")
        connection.execute("DELETE FROM occupancy_cache_writer WHERE token=?", (token,))
    logger.info("[CANVIA CACHE] GENERACION_ACTUALIZADA | fuente=%s", row[0])


def commit_with_cache_coherence(db, source, *, changed=True):
    """Publicar marcador *antes* de confirmar cambios en SQL Server.

    Los dos ETL de Ocupabilidad pueden informar changed=False tras
    conciliar todo el lote: solo confirmar auditoría/staging sin invalidar.
    Para escrituras de negocio, si no es posible registrar el marcador, no ejecutar commit. Si el commit
    lanza una excepción, no presumir rollback: mantener bypass hasta revisión.
    Si falla SQLite después de un commit SQL confirmado, no reportarlo como una
    importación SQL fallida ni borrar el marcador.
    """
    if type(changed) is not bool:
        raise ValueError("changed debe ser bool")
    if not changed:
        # Solo los ETL revisados clasifican el lote completo antes de este
        # commit. No hay cambios de negocio que publicar. Validar registro
        # sin alterar sus generaciones ni sus marcadores previos.
        if source not in ("tickets_report_times", "tickets_manual_updates"):
            raise ValueError("Commit sin cambios no habilitado para esta fuente")
        _snapshot()
        db.commit()
        return
    token = _begin(source)
    try:
        db.commit()
    except BaseException:
        logger.warning("[CANVIA CACHE] COMMIT_INCIERTO | fuente=%s | revisar marcador=%s", source, token)
        raise
    try:
        _finish(token)
    except Exception:
        logger.exception("[CANVIA CACHE] SQL_CONFIRMADO | Bypass conservado; revisar marcador=%s", token)


def status():
    _snapshot()
    with closing(_connect(1)) as connection:
        return {
            "sqlite": str(store.path()),
            "registro_id": _registry(connection),
            "generaciones": dict(connection.execute("SELECT source, epoch FROM occupancy_cache_epoch")),
            "marcadores_pendientes": [
                {"id": token, "fuente": source, "inicio": started}
                for token, source, started in connection.execute(
                    "SELECT token, source, started FROM occupancy_cache_writer ORDER BY started"
                )
            ],
        }


def main():
    # Herramienta exclusivamente local; no es un endpoint de escritura.
    import json
    from dotenv import load_dotenv
    load_dotenv(".env.cache.local")
    parser = argparse.ArgumentParser(description="Registro de coherencia de CANVIA")
    parser.add_argument("--estado", action="store_true")
    parser.add_argument("--resolver", metavar="ID")
    parser.add_argument("--confirmar-escritores-detenidos-y-auditoria", action="store_true")
    args = parser.parse_args()
    if args.resolver:
        if not args.confirmar_escritores_detenidos_y_auditoria:
            parser.error("Deten todos los escritores y verifica la auditoria SQL antes de resolver")
        _finish(args.resolver)
    print(json.dumps(status(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()


