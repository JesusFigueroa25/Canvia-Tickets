"""Archivos de trabajo exclusivos del worker; nunca borra exportaciones manuales."""
from contextlib import contextmanager
import logging
import os
from pathlib import Path
import re
import shutil
import tempfile

logger = logging.getLogger(__name__)
_RUN_DIR = re.compile(r"run-[0-9]+-[a-z0-9_]{8}")


def _linked(path):
    return path.is_symlink() or getattr(os.path, "isjunction", lambda _: False)(path)


def _root(excel_dir):
    base = Path(excel_dir)
    root = base / ".automation_tmp"
    if _linked(base) or _linked(root):
        raise OSError("Directorio temporal no seguro.")
    root.mkdir(parents=True, exist_ok=True)
    return root


def _remove(path):
    try:
        if _linked(path):
            logger.warning("[EXCEL] Se omite enlace en directorio temporal.")
            return
        shutil.rmtree(path)
    except FileNotFoundError:
        pass
    except OSError:
        # No convertir un commit SQL ya confirmado en un fallo de importacion.
        # La siguiente ejecucion o arranque vuelve a intentar la limpieza.
        logger.warning("[EXCEL] Limpieza pendiente; se reintentara.", exc_info=False)


def recover_temporary_exports(excel_dir):
    """Solo bajo el bloqueo exclusivo del worker, sin trabajos activos."""
    try:
        root = _root(excel_dir)
        for path in root.iterdir():
            if _RUN_DIR.fullmatch(path.name) and path.is_dir() and not _linked(path):
                _remove(path)
    except OSError:
        logger.warning("[EXCEL] No se pudo revisar el directorio temporal.")


@contextmanager
def temporary_exports(excel_dir, run_id):
    if type(run_id) is not int or run_id <= 0:
        raise ValueError("ID de ejecucion invalido.")
    root = _root(excel_dir)
    folder = Path(tempfile.mkdtemp(prefix=f"run-{run_id}-", dir=root))
    try:
        yield folder
    finally:
        _remove(folder)
