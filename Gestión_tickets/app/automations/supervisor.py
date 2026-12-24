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
from threading import Event, Lock, Thread

from . import runtime, store

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]
START_TIMEOUT = 12.0
POLL_SECONDS = 0.2
MONITOR_SECONDS = 10
RESTART_WINDOW_SECONDS = 600
RESTART_MAX_ATTEMPTS = 3
RESTART_MIN_INTERVAL = 30
_startup_lock = Lock()
_startup_started = False


def enabled():
    return os.getenv("CANVIA_AUTOMATIONS_AUTOSTART", "0") == "1"


def continuous_enabled():
    return enabled() and os.getenv("CANVIA_AUTOMATIONS_SUPERVISE", "0") == "1"


class RestartLimited(runtime.CommandConflict):
    pass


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
                    if continuous_enabled() and not store.reserve_worker_launch(
                            time.time(), max_attempts=RESTART_MAX_ATTEMPTS,
                            window_seconds=RESTART_WINDOW_SECONDS, min_interval=RESTART_MIN_INTERVAL):
                        raise RestartLimited("Arranque temporalmente limitado por protección de reinicios.")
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


def _supervise(stop):
    """No mata procesos: con heartbeat vencido y lock activo, espera al operador."""
    last_issue = None
    while not stop.is_set() and continuous_enabled():
        try:
            ensure_worker()
        except Exception as exc:
            # Evitar llenar el log en un bloqueo persistente.
            issue = type(exc).__name__
            if issue != last_issue:
                log.warning("Supervision del worker: %s", issue)
            last_issue = issue
        else:
            if last_issue is not None:
                log.info("Supervision del worker: operativo.")
            last_issue = None
        stop.wait(MONITOR_SECONDS)


def start_background():
    global _startup_started
    if not enabled():
        return
    with _startup_lock:
        if _startup_started:
            return
        _startup_started = True

    def start():
        if continuous_enabled():
            _supervise(Event())
            return
        try:
            ensure_worker()
        except Exception as exc:
            log.warning("Arranque de automatizaciones no confirmado: %s", type(exc).__name__)
    try:
        Thread(target=start, name="canvia-worker-startup", daemon=True).start()
    except Exception:
        with _startup_lock:
            _startup_started = False
        raise


def status():
    state = runtime.status()
    state["arranque_disponible"] = enabled() and state["worker"] != "ACTIVO"
    state["supervision_habilitada"] = continuous_enabled()
    return state

