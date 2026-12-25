"""Diagnóstico opt-in, solo SELECT: comprueba la consulta real de auditoría.
Ejecutar desde Gestión_tickets. No importa Excel ni modifica SQL/SQLite.
"""
import sys
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env.cache.local", override=False)
load_dotenv(ROOT / ".env", override=False)


def main():
    try:
        from app.core.config import settings
        from app.core.cache_sql_coherence import _read_audit, AUDITED_SOURCES
        from app.database.sqlserver import sqlserver_engine
        print("Deteccion habilitada:", settings.CANVIA_CACHE_SQL_DETECTION)
        print("Intervalo local (s):", settings.CANVIA_CACHE_SQL_CHECK_SECONDS)
        for i in range(3):
            start = perf_counter()
            rows = _read_audit(sqlserver_engine)
            elapsed = (perf_counter() - start) * 1000
            versions = {source: (0, 0) for source in AUDITED_SOURCES}
            for source, ident, count in rows:
                if source not in versions or type(ident) is not int or type(count) is not int or ident <= 0 or count <= 0:
                    raise RuntimeError("Resultado inesperado")
                versions[source] = (ident, count)
            print(f"Lectura {i + 1}: {elapsed:.2f} ms")
            for source in sorted(versions):
                print(f"  {source}: ultimo_id={versions[source][0]}, confirmadas_con_cambios={versions[source][1]}")
        print("CONSULTA AUDITORIA: OK (solo lectura)")
        return 0
    except Exception as exc:
        # No imprimir excepciones SQL que pueden contener información sensible.
        print(f"CONSULTA AUDITORIA: ERROR ({type(exc).__name__})")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
