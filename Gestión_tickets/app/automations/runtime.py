"""Estado compartido API/worker; sin cookies, credenciales ni URLs."""
from datetime import datetime, timezone
from contextlib import contextmanager
from threading import Event, Lock, Thread
from uuid import uuid4
import os
import sqlite3
from . import store

HEARTBEAT_SECONDS = 5
STALE_SECONDS = 20
VERIFICATION_SECONDS = 300
COMMANDS = frozenset(("verificar", "login", "logout"))
ACTIVE_COMMAND_STATES = frozenset(("PENDIENTE", "EN_CURSO"))


class CommandConflict(Exception):
    pass


def ui_enabled():
    # Opt-in LOCAL o detrás de una pasarela autenticada y autorizada.
    return os.getenv("CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS", "0") == "1"


def import_enabled():
    return os.getenv("CANVIA_AUTOMATIONS_ALLOW_IMPORT", "0") == "1"


def age(value, now=None):
    try:
        delta = ((now or datetime.now(timezone.utc)) - datetime.fromisoformat(value)).total_seconds()
        return delta if delta >= -5 else float("inf")
    except (ValueError, TypeError):
        return float("inf")


def init():
    with store.db() as c:
        c.executescript("""
          CREATE TABLE IF NOT EXISTS automation_worker_v1 (
            id INTEGER PRIMARY KEY CHECK(id=1), instance TEXT NOT NULL,
            heartbeat TEXT NOT NULL, session TEXT NOT NULL, verified TEXT,
            busy TEXT, allow_import INTEGER NOT NULL, allow_actions INTEGER NOT NULL
          );
          CREATE TABLE IF NOT EXISTS automation_session_command_v1 (
            id INTEGER PRIMARY KEY CHECK(id=1), request_id TEXT NOT NULL,
            instance TEXT NOT NULL, action TEXT NOT NULL, state TEXT NOT NULL,
            updated TEXT NOT NULL
          );
        """)


def _status(c):
    row = c.execute(
        "SELECT * FROM automation_worker_v1 WHERE id=1"
    ).fetchone()

    if row is None:
        return dict(
            worker="NO_INICIADO",
            sesion="NO_VERIFICADA",
            heartbeat=None,
            ultima_verificacion=None,
            actividad=None,
            importacion_habilitada=False,
            acciones_habilitadas=False,
            comando=None,
            comando_activo=False,
            ocupado=False,
        )

    fresh = age(row["heartbeat"]) <= STALE_SECONDS
    alive = fresh and row["session"] != "DETENIDO"

    session = row["session"] if alive else "NO_VERIFICADA"

    if (
        session == "ACCESO_VERIFICADO"
        and age(row["verified"]) > VERIFICATION_SECONDS
    ):
        session = "VERIFICACION_VENCIDA"

    command = c.execute(
        "SELECT * FROM automation_session_command_v1 WHERE id=1"
    ).fetchone()

    public_command = None
    command_active = False

    if command and command["instance"] == row["instance"]:
        command_state = command["state"]

        if not alive and command_state in ACTIVE_COMMAND_STATES:
            command_state = "REVISION_REQUERIDA"

        command_active = (
            alive and command_state in ACTIVE_COMMAND_STATES
        )

        public_command = dict(
            id=command["request_id"],
            accion=command["action"],
            estado=command_state,
            actualizado=command["updated"],
        )

    activity = row["busy"] if alive else None

    return dict(
        worker="ACTIVO" if alive else "NO_DISPONIBLE",
        sesion=session,
        heartbeat=row["heartbeat"],
        ultima_verificacion=row["verified"],
        actividad=activity,
        importacion_habilitada=bool(
            alive and row["allow_import"] and import_enabled()
        ),
        acciones_habilitadas=bool(
            alive and row["allow_actions"] and ui_enabled()
        ),
        comando=public_command,
        comando_activo=command_active,
        ocupado=bool(activity or command_active),
    )


def status():
    store.init()
    init()
    with store.db() as c:
        return _status(c)


def request(action):
    if not ui_enabled():
        raise PermissionError("Control de sesion deshabilitado por configuracion.")
    if action not in COMMANDS:
        raise ValueError("Accion invalida")
    store.init()
    init()
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        from .remote_access import lease_blocks
        if lease_blocks(c):
            raise CommandConflict("Cierra el visor remoto antes de otra accion")
        s = _status(c)
        if not s["acciones_habilitadas"] or s["actividad"]:
            raise CommandConflict("Worker no disponible o ocupado")
        if s["comando_activo"]:
            raise CommandConflict("Existe una accion de sesion activa")
        active = c.execute("SELECT state FROM runs WHERE state IN ('PENDIENTE','DESCARGANDO','VALIDANDO','IMPORTANDO','AUTENTICACION_REQUERIDA')").fetchone()
        if active and (action == "logout" or active["state"] not in ("PENDIENTE","AUTENTICACION_REQUERIDA")):
            raise CommandConflict("Existe una ejecucion activa")
        if action == "login" and s["sesion"] in ("ACCESO_VERIFICADO","ACCESO_OBSERVADO","VERIFICACION_VENCIDA","CONFLICTO_LICENCIA"):
            raise CommandConflict("Sesion existente o conflicto de licencia; verificar antes de reautenticar")
        instance = c.execute("SELECT instance FROM automation_worker_v1 WHERE id=1").fetchone()[0]
        ident = uuid4().hex
        c.execute("INSERT OR REPLACE INTO automation_session_command_v1 VALUES(1,?,?,?,?,?)",
                  (ident, instance, action, "PENDIENTE", store.now()))
    return {"id": ident, "estado": "PENDIENTE"}


def claim_command(instance):
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT * FROM automation_session_command_v1 WHERE id=1 AND instance=? AND state='PENDIENTE'", (instance,)).fetchone()
        if row:
            c.execute("UPDATE automation_session_command_v1 SET state='EN_CURSO', updated=? WHERE request_id=?", (store.now(), row["request_id"]))
        return dict(row) if row else None


def finish_command(command, success):
    if command:
        with store.db() as c:
            c.execute("UPDATE automation_session_command_v1 SET state=?,updated=? WHERE request_id=?",
                      ("COMPLETADO" if success else "REVISION_REQUERIDA", store.now(), command["request_id"]))


class Publisher:
    """El hilo auxiliar solo escribe SQLite; nunca toca Playwright."""
    def __init__(self, allowed):
        self.instance = uuid4().hex
        self.allowed = allowed
        self.allow_actions = ui_enabled()
        self.session = "INICIANDO"
        self.verified = None
        self.busy = "INICIANDO"
        self.lock = Lock()
        self.stop = Event()

    def publish(self, session=None, *, busy=None, verified=False):
        with self.lock:
            if session is not None:
                self.session = session
                if session not in ("ACCESO_VERIFICADO","ACCESO_OBSERVADO"):
                    self.verified = None
            if verified:
                self.verified = store.now()
            self.busy = busy
            self._write()

    def _write(self):
        with store.db() as c:
            c.execute("UPDATE automation_worker_v1 SET heartbeat=?,session=?,verified=?,busy=? WHERE id=1 AND instance=?",
                      (store.now(), self.session, self.verified, self.busy, self.instance))

    def _beat(self):
        while not self.stop.wait(HEARTBEAT_SECONDS):
            try:
                with self.lock:
                    self._write()
            except (sqlite3.Error, OSError):
                print("[WORKER] Heartbeat no disponible; la API mostrara estado vencido.", flush=True)

    def __enter__(self):
        init()
        with store.db() as c:
            c.execute("INSERT OR REPLACE INTO automation_worker_v1 VALUES(1,?,?,?,?,?,?,?)",
                      (self.instance, store.now(), self.session, None, self.busy, int(self.allowed), int(self.allow_actions)))
            c.execute("UPDATE automation_session_command_v1 SET state='REVISION_REQUERIDA',updated=? WHERE state IN ('PENDIENTE','EN_CURSO')", (store.now(),))
        self.thread = Thread(target=self._beat, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()
        try:
            self.publish("DETENIDO")
        except (sqlite3.Error, OSError):
            pass


@contextmanager
def exclusive_worker(lock_path=None):
    """Bloqueo de proceso Windows y Linux; se libera al terminar el proceso."""
    p = lock_path or store.path().with_suffix(".lock")
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a+b") as lock:
        lock.seek(0, 2)
        if not lock.tell():
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit("Ya existe un worker activo") from exc
        yield


