"""Acceso exclusivo al display del worker. No contiene credenciales VNC/SSO."""
import hashlib
import os
import secrets
import time
from contextlib import contextmanager
from dataclasses import dataclass
from urllib.parse import urlsplit

from . import store

COOKIE = "canvia_remote_ticket"
TICKET_SECONDS = 30
SESSION_SECONDS = 1800


class RemoteUnavailable(Exception):
    pass


class RemoteConflict(Exception):
    pass


class RemoteDenied(Exception):
    pass


@dataclass(frozen=True)
class Operator:
    subject: str
    expires: float


def enabled():
    return os.getenv("CANVIA_AUTOMATIONS_REMOTE_BROWSER_ENABLED", "0") == "1"


def configuration():
    """Solo HTTPS de origen explícito y destino VNC loopback; nunca del cliente."""
    if not enabled() or os.name == "nt":
        raise RemoteUnavailable("Visor remoto deshabilitado")
    if os.getenv("CANVIA_AUTOMATIONS_SCHEDULED_CHROMIUM", "0").strip() == "1":
        raise RemoteUnavailable("Convivencia con programacion Chromium pendiente de validacion")
    origin = os.getenv("CANVIA_AUTOMATIONS_REMOTE_ORIGIN", "").strip()
    try:
        u = urlsplit(origin)
        _ = u.port
    except ValueError:
        raise RemoteUnavailable("Origen HTTPS invalido") from None
    if u.scheme != "https" or not u.hostname or u.path or u.query or u.fragment or u.username or u.password:
        raise RemoteUnavailable("Origen HTTPS del visor no configurado")
    host = os.getenv("CANVIA_AUTOMATIONS_REMOTE_VNC_HOST", "127.0.0.1")
    try:
        port = int(os.getenv("CANVIA_AUTOMATIONS_REMOTE_VNC_PORT", "5999"))
    except ValueError:
        raise RemoteUnavailable("Puerto VNC invalido") from None
    if host != "127.0.0.1" or not 1 <= port <= 65535:
        raise RemoteUnavailable("Destino VNC no permitido")
    path = os.getenv("CANVIA_AUTOMATIONS_REMOTE_COOKIE_PATH", "/canvia/api/automatizaciones/navegador")
    if not path.startswith("/") or any(x in path for x in (";", "\r", "\n", " ")):
        raise RemoteUnavailable("Ruta de cookie invalida")
    return origin, host, port, path


def authorize(token):
    """Reutiliza el JWT emitido por CANVIA; no autentica en ServiceAide."""
    from app.core.config import settings
    from jose import jwt, JWTError
    configuration()
    key = settings.JWT_SECRET_KEY or ""
    if len(key.encode()) < 32:
        raise RemoteUnavailable("Se requiere una clave JWT robusta y rotada")
    allowed = {x.strip().casefold() for x in os.getenv("CANVIA_AUTOMATIONS_REMOTE_OPERATORS", "").split(",") if x.strip()}
    if not allowed:
        raise RemoteUnavailable("Operadores del visor no configurados")
    try:
        payload = jwt.decode(token, key, algorithms=["HS256"], options={"require_exp": True, "require_sub": True})
        subject = payload["sub"]
        expires = float(payload["exp"])
        if not isinstance(subject, str) or subject.casefold() not in allowed or expires <= time.time():
            raise RemoteDenied("Operador no autorizado")
    except (JWTError, ValueError, TypeError, KeyError):
        raise RemoteDenied("Autorizacion invalida") from None
    return Operator(subject.casefold(), expires)


def init():
    store.init()
    with store.db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS automation_remote_browser_v1 (
            id INTEGER PRIMARY KEY CHECK(id=1), instance TEXT NOT NULL, generation TEXT NOT NULL, phase TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS automation_remote_lease_v1 (
            id INTEGER PRIMARY KEY CHECK(id=1), digest TEXT NOT NULL,
            subject TEXT NOT NULL, instance TEXT NOT NULL, generation TEXT NOT NULL,
            state TEXT NOT NULL, expires REAL NOT NULL, auth_expires REAL NOT NULL
        );
        """)


def lease_blocks(c, now=None):
    """Dentro de la misma transaccion que claim/enqueue/request.
    Una conexion activa o revocada no se libera por timeout: el puente debe cerrar TCP primero.
    """
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='automation_remote_lease_v1'").fetchone():
        return False
    return c.execute("""SELECT 1 FROM automation_remote_lease_v1 WHERE
        state IN ('ACTIVE','REVOKED') OR (state='RESERVED' AND expires>?)""",
        (time.time() if now is None else now,)).fetchone() is not None


def blocked():
    with store.db() as c:
        return lease_blocks(c)


def browser_state(instance, generation, phase):
    init()
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("""INSERT OR REPLACE INTO automation_remote_browser_v1 VALUES (1,?,?,?)""",
                  (instance, generation, phase))
        if phase not in ("SSO", "READY"):
            c.execute("DELETE FROM automation_remote_lease_v1 WHERE state='RESERVED'")
            c.execute("UPDATE automation_remote_lease_v1 SET state='REVOKED' WHERE state='ACTIVE'")


def _eligible(c):
    from . import runtime
    s = runtime._status(c)
    b = c.execute("SELECT * FROM automation_remote_browser_v1 WHERE id=1").fetchone()
    worker = c.execute("SELECT instance FROM automation_worker_v1 WHERE id=1").fetchone()
    if not b or not worker or s["worker"] != "ACTIVO" or b["instance"] != worker["instance"]:
        return None
    if s["sesion"] in ("CONFLICTO_LICENCIA", "ACCESO_DENEGADO", "SESION_CERRADA", "DETENIDO"):
        return None
    if c.execute("SELECT 1 FROM runs WHERE state IN ('DESCARGANDO','VALIDANDO','IMPORTANDO')").fetchone():
        return None
    if (b["phase"] == "SSO" and s["sesion"] in ("AUTENTICANDO", "AUTENTICACION_REQUERIDA")
            and s["actividad"] in (None, "AUTENTICANDO")):
        cmd = s["comando"]
        if s["comando_activo"] and (not cmd or cmd["accion"] != "login"):
            return None
        return b
    if b["phase"] == "READY" and not s["ocupado"] and not c.execute("SELECT 1 FROM runs WHERE state IN ('PENDIENTE','AUTENTICACION_REQUERIDA')").fetchone():
        return b
    return None


def state():
    if not enabled():
        return {"habilitado": False, "disponible": False, "estado": "DESHABILITADO", "visor_conectado": False, "puede_abrir": False}
    configuration()
    from . import runtime
    runtime.init()
    init()
    reap_abandoned()
    with store.db() as c:
        b = _eligible(c)
        row = c.execute("SELECT * FROM automation_remote_lease_v1 WHERE id=1").fetchone()
        occupied = lease_blocks(c)
        return {"habilitado": True, "disponible": b is not None,
                "estado": ("CONECTADO" if row and row["state"] == "ACTIVE" else "OCUPADO") if occupied else ("DISPONIBLE" if b else "NO_DISPONIBLE"),
                "visor_conectado": bool(row and row["state"] == "ACTIVE"),
                "puede_abrir": b is not None and not occupied}


@contextmanager
def bridge_lock():
    """Exclusion entre procesos API; se mantiene hasta que se cierra el socket VNC."""
    from . import runtime
    try:
        with runtime.exclusive_worker(store.path().with_suffix(".remote-viewer.lock")):
            yield
    except SystemExit:
        raise RemoteConflict("Existe un visor activo") from None


def reap_abandoned():
    """Un lock OS libre demuestra que no hay puente vivo; no vence conexiones activas por reloj."""
    try:
        with bridge_lock(), store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM automation_remote_lease_v1 WHERE state IN ('ACTIVE','REVOKED') OR (state='RESERVED' AND expires<=?)", (time.time(),))
    except RemoteConflict:
        pass


def reserve(operator):
    configuration()
    from . import runtime
    runtime.init()
    init()
    # Si un proceso API murio, solo recuperamos una concesion activa al tomar el lock OS.
    with bridge_lock(), store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM automation_remote_lease_v1 WHERE state IN ('ACTIVE','REVOKED') OR expires<=?", (time.time(),))
        if lease_blocks(c):
            raise RemoteConflict("Existe una reserva de visor")
        b = _eligible(c)
        if not b:
            raise RemoteConflict("Navegador no disponible o worker ocupado")
        ticket = secrets.token_urlsafe(32)
        expires = min(operator.expires, time.time() + TICKET_SECONDS)
        c.execute("INSERT INTO automation_remote_lease_v1 VALUES (1,?,?,?,?,?,?,?)",
                  (_digest(ticket), operator.subject, b["instance"], b["generation"], "RESERVED", expires, operator.expires))
    return ticket


def _digest(ticket):
    return hashlib.sha256(ticket.encode()).hexdigest()


def activate(ticket):
    """Requiere bridge_lock. Consumir ticket de un solo uso antes de conectar al VNC."""
    configuration()
    if not ticket or len(ticket) > 128:
        raise RemoteDenied("Ticket ausente")
    digest = _digest(ticket)
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT * FROM automation_remote_lease_v1 WHERE digest=? AND state='RESERVED' AND expires>?", (digest, time.time())).fetchone()
        b = _eligible(c)
        if not row or not b or (row["instance"], row["generation"]) != (b["instance"], b["generation"]):
            raise RemoteDenied("Ticket invalido o navegador no disponible")
        deadline = min(row["auth_expires"], time.time()+SESSION_SECONDS)
        c.execute("UPDATE automation_remote_lease_v1 SET state='ACTIVE',expires=? WHERE digest=?", (deadline,digest))
    return digest


def live(digest):
    configuration()
    with store.db() as c:
        row = c.execute("SELECT * FROM automation_remote_lease_v1 WHERE digest=? AND state='ACTIVE' AND expires>?", (digest,time.time())).fetchone()
        b = _eligible(c)
        allowed = {x.strip().casefold() for x in os.getenv("CANVIA_AUTOMATIONS_REMOTE_OPERATORS", "").split(",") if x.strip()}
        return bool(row and b and row["subject"] in allowed and (row["instance"],row["generation"]) == (b["instance"],b["generation"]))


def disconnect(operator):
    configuration()
    init()
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT * FROM automation_remote_lease_v1 WHERE id=1").fetchone()
        if row and row["subject"] != operator.subject:
            raise RemoteDenied("Visor de otro operador")
        c.execute("DELETE FROM automation_remote_lease_v1 WHERE state='RESERVED' AND subject=?", (operator.subject,))
        c.execute("UPDATE automation_remote_lease_v1 SET state='REVOKED' WHERE state='ACTIVE' AND subject=?", (operator.subject,))
    reap_abandoned()


def release(digest):
    """Solo el puente, despues de cerrar el socket TCP."""
    with store.db() as c:
        c.execute("DELETE FROM automation_remote_lease_v1 WHERE digest=?", (digest,))
