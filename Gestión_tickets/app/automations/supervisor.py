"""Arranque local del worker desde FastAPI, sin navegador ni CLI interactivo.
El proceso conserva su vida entre recargas de Uvicorn. No se fuerza su cierre:
el operador debe cerrar sesión oficialmente desde Angular.
"""
import logging
import os
from pathlib import Path
import subprocess
import sys
import time
from threading import Lock, Thread

from . import runtime, store

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]
START_TIMEOUT = 12.0
POLL_SECONDS = 0.2
_startup_lock = Lock()
_startup_started = False


def enabled():
    return runtime.ui_enabled() and os.getenv("CANVIA_AUTOMATIONS_AUTOSTART", "1") == "1"


def _spawn():
    env = os.environ.copy()
    env.update(CANVIA_AUTOMATIONS_MANAGED="1", CANVIA_AUTOMATIONS_DB=str(store.path()),
               PYTHONUNBUFFERED="1")
    options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS} if os.name == "nt" else {"start_new_session": True}
    # Archivo local, no se devuelve por HTTP. No se pasan secretos en argumentos.
    logfile = store.path().with_suffix(".worker.log")
    logfile.parent.mkdir(parents=True, exist_ok=True)
    with logfile.open("ab") as output:
        return subprocess.Popen([sys.executable, str(ROOT / "run_automations.py")],
                                cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL,
                                stdout=output, stderr=subprocess.STDOUT, **options)


def ensure_worker():
    if not enabled():
        raise PermissionError("Arranque del worker deshabilitado por configuración.")
    deadline = time.monotonic() + START_TIMEOUT
    launch_path = store.path().with_suffix(".launch.lock")
    while time.monotonic() < deadline:
        state = runtime.status()
        if state["worker"] == "ACTIVO":
            if state["actividad"] != "INICIANDO":
                return
            time.sleep(POLL_SECONDS)
            continue
        try:
            with runtime.exclusive_worker(launch_path):
                state = runtime.status()
                if state["worker"] == "ACTIVO":
                    if state["actividad"] != "INICIANDO":
                        return
                    time.sleep(POLL_SECONDS)
                    continue
                # No generar un proceso nuevo si el worker anterior sigue sosteniendo
                # el bloqueo aunque su heartbeat haya vencido.
                try:
                    with runtime.exclusive_worker():
                        pass
                    child = _spawn()
                except SystemExit:
                    raise runtime.CommandConflict("Worker anterior ocupado o sin respuesta; no se iniciará otro.") from None
                # Recolectar el proceso cuando termine, incluso tras un timeout.
                Thread(target=child.wait, name="canvia-worker-reaper", daemon=True).start()
                while time.monotonic() < deadline:
                    state = runtime.status()
                    if state["worker"] == "ACTIVO" and state["actividad"] != "INICIANDO":
                        return
                    if child.poll() is not None:
                        raise RuntimeError("El worker no pudo iniciar; revisa el registro local.")
                    time.sleep(POLL_SECONDS)
                raise RuntimeError("El worker no confirmó su arranque.")
        except SystemExit:
            # Otra instancia de API está iniciando el mismo worker.
            time.sleep(POLL_SECONDS)
    raise RuntimeError("El worker no confirmó su arranque.")


def start_background():
    global _startup_started
    if not enabled():
        return
    with _startup_lock:
        if _startup_started:
            return
        _startup_started = True

    def start():
        try:
            ensure_worker()
        except Exception as exc:
            log.warning("Arranque de automatizaciones no confirmado: %s", type(exc).__name__)
    Thread(target=start, name="canvia-worker-startup", daemon=True).start()


def status():
    state = runtime.status()
    state["arranque_disponible"] = enabled() and state["worker"] != "ACTIVO"
    return state
