"""Outbox de notificaciones solo programadas; hilo SMTP independiente del ETL."""
from contextlib import contextmanager
from datetime import datetime, timedelta
from html import escape
import sqlite3
from threading import Event, Thread
from uuid import uuid4
from . import store
from app.integrations.email import email_sender

MAX_ATTEMPTS = 3
POLL_SECONDS = 2
AUTH = "AUTENTICACION_REQUERIDA"
TIMEOUT = "AUTENTICACION_AGOTADA"
COMPLETE = "COMPLETADO"
ERROR = "ERROR"
ACTIVE = frozenset(("PENDIENTE", "DESCARGANDO", "VALIDANDO", "IMPORTANDO"))
EVENTS = {
    AUTH: ("Se requiere autenticación en ServiceAide", "#FF620F"),
    TIMEOUT: ("Autenticación no completada", "#FF620F"),
    COMPLETE: ("Automatización de ocupabilidad completada", "#16835B"),
    ERROR: ("Automatización de ocupabilidad requiere revisión", "#B42318"),
}


def enqueue(c, run_id, status, result=None):
    if status in ACTIVE:
        return
    if status == AUTH:
        event = AUTH
    elif status == COMPLETE:
        event = COMPLETE
    elif status == "REVISION_REQUERIDA" and isinstance(result, dict) and result.get("error") == "PLAZO_AUTENTICACION_PROGRAMADA_AGOTADO":
        event = TIMEOUT
    elif status in ("ERROR", "PARCIAL", "REVISION_REQUERIDA", "IMPORTACION_BLOQUEADA"):
        event = ERROR
    else:
        return
    # Nunca guardar el resultado bruto, credenciales, cookies ni datos de tickets.
    stamp = store.now()
    c.execute("""INSERT OR IGNORE INTO automation_email_outbox_v1
        (run_id,event,run_status,status,created,updated,next_attempt,message_id)
        SELECT id,?,?,'PENDIENTE',?,?,?,? FROM runs
        WHERE id=? AND schedule_key IS NOT NULL""",
        (event, status, stamp, stamp, stamp, "<" + uuid4().hex + "@canvia-notifications.local>", run_id))


def recover():
    # Si se interrumpio despues de reservar, SMTP pudo haber aceptado el correo.
    # No reenviar automaticamente un resultado incierto.
    with store.db() as c:
        c.execute("""UPDATE automation_email_outbox_v1
            SET status='REVISION_REQUERIDA',last_code='ENVIO_INTERRUMPIDO',updated=?
            WHERE status='ENVIANDO'""", (store.now(),))


def claim():
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        stamp = store.now()
        # Evitar avisar de una autenticacion que ya no se necesita.
        c.execute("""UPDATE automation_email_outbox_v1 SET status='OMITIDO',
            last_code='AUTENTICACION_YA_NO_PENDIENTE',updated=?
            WHERE status='PENDIENTE' AND event=? AND NOT EXISTS
            (SELECT 1 FROM runs WHERE id=run_id AND state='AUTENTICACION_REQUERIDA')""", (stamp, AUTH))
        row = c.execute("""SELECT n.*,r.desde,r.hasta,r.mode,r.state AS run_state
            FROM automation_email_outbox_v1 n JOIN runs r ON r.id=n.run_id
            WHERE n.status='PENDIENTE' AND n.next_attempt<=?
            ORDER BY CASE WHEN n.event=? THEN 0 ELSE 1 END,n.id LIMIT 1""", (stamp, AUTH)).fetchone()
        if row is None:
            return None
        c.execute("""UPDATE automation_email_outbox_v1 SET status='ENVIANDO',
            attempts=attempts+1,updated=? WHERE id=?""", (stamp, row["id"]))
        item = dict(row)
        item["attempts"] += 1
        return item


def finish(item, status, code=None, delay=0):
    stamp = store.now()
    next_attempt = (datetime.fromisoformat(stamp) + timedelta(seconds=delay)).isoformat(timespec="seconds")
    with store.db() as c:
        c.execute("""UPDATE automation_email_outbox_v1
            SET status=?,last_code=?,updated=?,next_attempt=?
            WHERE id=? AND status='ENVIANDO'""", (status, code, stamp, next_attempt, item["id"]))


def render(item):
    event = item["event"]
    title, color = EVENTS[event]
    mode = "Validación" if item["mode"] == "validar" else "Importación" if item["mode"] == "importar" else "No identificado"
    if event == AUTH:
        detail = ("La ejecución necesita autenticación. Accede al navegador de tu servidor mediante el canal VNC autorizado "
                  "y completa Microsoft SSO y MFA si se solicitan. La ejecución continuará al verificarse el acceso. "
                  "Revisa el Centro de Automatizaciones para conocer el estado vigente.")
    elif event == TIMEOUT:
        detail = "Se agotó el plazo de autenticación de la ejecución. Revisa el Centro de Automatizaciones antes de reintentar."
    elif event == COMPLETE:
        detail = ("Descarga y validación completadas; no se realizó importación." if item["mode"] == "validar"
                  else "El worker registró la ejecución como completada. Consulta la auditoría del Centro de Automatizaciones.")
    else:
        detail = "La ejecución no finalizó de forma satisfactoria o la importación fue bloqueada. Revisa el historial antes de reintentar."
    status_labels = {"AUTENTICACION_REQUERIDA": "Autenticación requerida", "COMPLETADO": "Completado",
                     "ERROR": "Error", "PARCIAL": "Parcial", "REVISION_REQUERIDA": "Revisión requerida",
                     "IMPORTACION_BLOQUEADA": "Importación bloqueada"}
    fields = (("Ejecución", str(item["run_id"])), ("Desde", item["desde"]), ("Hasta", item["hasta"]), ("Modo", mode),
              ("Estado", status_labels.get(item["run_status"], "Revisión requerida")))
    plain = title + "\n\n" + detail + "\n\n" + "\n".join(f"{k}: {v}" for k,v in fields)
    rows = "".join(f'<tr><td style="padding:8px;color:#667085">{escape(k)}</td><td style="padding:8px;font-weight:bold">{escape(str(v))}</td></tr>' for k,v in fields)
    html = f"""<!doctype html><html lang="es"><body style="margin:0;background:#F7F9FB;font-family:Arial;color:#101828">
    <table width="100%" cellpadding="18"><tr><td align="center"><table width="100%" style="max-width:600px;background:white;border:1px solid #E5E9EE;border-top:5px solid {color}" cellpadding="20">
    <tr><td><div style="font-weight:bold;color:#FF620F;font-size:19px">CANVIA | Centro de Automatizaciones</div>
    <h2 style="font-size:21px;color:{color}">{escape(title)}</h2><p>{escape(detail)}</p>
    <table width="100%" style="background:#F7F9FB">{rows}</table>
    <p style="font-size:12px;color:#667085">Notificación automática. No respondas con contraseñas ni códigos de autenticación.</p>
    </td></tr></table></td></tr></table></body></html>"""
    return "CANVIA — " + title, plain, html


def dispatch_one(config, sender=None):
    item = claim()
    if not item:
        return False
    try:
        subject, plain, html = render(item)
        msg = email_sender.make_message(config, subject, plain, html, item["message_id"])
        (sender or email_sender.send)(config, msg)
    except email_sender.DeliveryError as exc:
        if exc.uncertain:
            finish(item, "REVISION_REQUERIDA", exc.code)
        elif exc.retry and item["attempts"] < MAX_ATTEMPTS:
            finish(item, "PENDIENTE", exc.code, delay=60 * item["attempts"])
        else:
            finish(item, "FALLIDO", exc.code)
    except Exception:
        finish(item, "REVISION_REQUERIDA", "ERROR_ENVIO_NO_CLASIFICADO")
    else:
        finish(item, "ENVIADO", "SMTP_ACEPTADO")
    return True


@contextmanager
def worker():
    if not email_sender.enabled():
        yield
        return
    try:
        config = email_sender.SMTPConfig.from_env()
        recover()
    except (email_sender.ConfigError, sqlite3.Error, OSError):
        print("[EMAIL] Notificaciones pendientes: configuracion o SQLite no disponible.", flush=True)
        yield
        return
    stop = Event()

    def loop():
        while not stop.is_set():
            try:
                dispatched = dispatch_one(config)
            except (sqlite3.Error, OSError):
                print("[EMAIL] Cola temporalmente no disponible.", flush=True)
                dispatched = False
            if not dispatched:
                stop.wait(POLL_SECONDS)

    thread = Thread(target=loop, name="canvia-email", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
