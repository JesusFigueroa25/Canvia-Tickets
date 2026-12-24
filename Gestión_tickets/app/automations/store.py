import sqlite3, os, json
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta

TZ = timezone(timedelta(hours=-5))
def now(): return datetime.now(TZ).isoformat(timespec='seconds')
def path(): return Path(os.environ.get('CANVIA_AUTOMATIONS_DB', str(Path.home()/'.canvia'/'automations.sqlite3'))).resolve()
@contextmanager
def db():
    p=path(); p.parent.mkdir(parents=True, exist_ok=True)
    c=sqlite3.connect(p, timeout=15); c.row_factory=sqlite3.Row
    try:
        with c: yield c
    finally: c.close()
def init():
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL, hour TEXT NOT NULL, mode TEXT NOT NULL);
        INSERT OR IGNORE INTO config VALUES(1,0,'08:00','validar');
        CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, created TEXT NOT NULL, desde TEXT NOT NULL, hasta TEXT NOT NULL, mode TEXT NOT NULL, state TEXT NOT NULL, schedule_key TEXT UNIQUE, result TEXT, updated TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS automation_launch_attempt_v1(id INTEGER PRIMARY KEY, attempted_at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS automation_launch_recent_v1 ON automation_launch_attempt_v1(attempted_at);
        CREATE TABLE IF NOT EXISTS automation_preimport_recovery_v1(run_id INTEGER PRIMARY KEY, previous_state TEXT NOT NULL, recovered_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS scheduled_auth_v1(run_id INTEGER PRIMARY KEY, started TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS scheduled_auth_resume_v1(run_id INTEGER PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS automation_email_outbox_v1(
            id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, event TEXT NOT NULL, run_status TEXT NOT NULL,
            status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
            created TEXT NOT NULL, updated TEXT NOT NULL, next_attempt TEXT NOT NULL,
            last_code TEXT, message_id TEXT NOT NULL, UNIQUE(run_id,event));
        CREATE INDEX IF NOT EXISTS automation_email_pending_v1 ON automation_email_outbox_v1(status,next_attempt);
        CREATE UNIQUE INDEX IF NOT EXISTS one_active ON runs((1)) WHERE state IN ('PENDIENTE','DESCARGANDO','VALIDANDO','IMPORTANDO','AUTENTICACION_REQUERIDA');''')
def config():
    with db() as c: return dict(c.execute('SELECT * FROM config').fetchone())
def configure(enabled,hour,mode):
    with db() as c: c.execute('UPDATE config SET enabled=?,hour=?,mode=? WHERE id=1',(enabled,hour,mode))
def enqueue(desde,hasta,mode,key=None):
    from .remote_access import lease_blocks
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if lease_blocks(c):
            raise sqlite3.IntegrityError('Visor remoto activo')
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='automation_session_command_v1'").fetchone():
            if c.execute("SELECT 1 FROM automation_session_command_v1 WHERE state IN ('PENDIENTE','EN_CURSO')").fetchone():
                raise sqlite3.IntegrityError("Accion de sesion activa")
        cur=c.execute('INSERT INTO runs(created,desde,hasta,mode,state,schedule_key,updated) VALUES(?,?,?,?,?,?,?)',(now(),desde,hasta,mode,'PENDIENTE',key,now())); return cur.lastrowid
def history():
    with db() as c: return [dict(r) for r in c.execute('SELECT * FROM runs ORDER BY id DESC LIMIT 100')]
def claim():
    from .remote_access import lease_blocks
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if lease_blocks(c):
            return None
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='automation_session_command_v1'").fetchone():
            if c.execute("SELECT 1 FROM automation_session_command_v1 WHERE state IN ('PENDIENTE','EN_CURSO')").fetchone():
                return None
        r=c.execute("SELECT * FROM runs WHERE state='PENDIENTE' ORDER BY id LIMIT 1").fetchone()
        if r: c.execute("UPDATE runs SET state='DESCARGANDO',updated=? WHERE id=?",(now(),r['id']))
        return dict(r) if r else None
def _register_email(c, run_id, status, result=None):
    # El estado de negocio prevalece si falla únicamente el registro de correo.
    if os.getenv("CANVIA_EMAIL_ENABLED", "0").strip() != "1":
        return
    from . import notifications
    c.execute("SAVEPOINT email_event")
    try:
        notifications.enqueue(c, run_id, status, result)
    except sqlite3.Error:
        c.execute("ROLLBACK TO email_event")
        print("[EMAIL] No se pudo registrar el evento; estado de negocio conservado.", flush=True)
    finally:
        c.execute("RELEASE email_event")


def state(id,status,result=None):
    with db() as c:
        c.execute('UPDATE runs SET state=?,result=?,updated=? WHERE id=?',(status,json.dumps(result,default=str) if result is not None else None,now(),id))
        _register_email(c, id, status, result)


def reserve_worker_launch(attempted_at, *, max_attempts, window_seconds, min_interval):
    """Reserva compartida por todas las API; llamada bajo el bloqueo de lanzamiento."""
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        count, latest = c.execute("""SELECT COUNT(*),MAX(attempted_at)
            FROM automation_launch_attempt_v1 WHERE attempted_at>?""",
            (attempted_at-window_seconds,)).fetchone()
        if count >= max_attempts or (latest is not None and attempted_at-latest < min_interval):
            return False
        c.execute("INSERT INTO automation_launch_attempt_v1(attempted_at) VALUES(?)", (attempted_at,))
        return True


def recover(*, retry_preimport=False):
    """Recuperacion bajo el bloqueo del worker. Nunca repetir un IMPORTANDO.

    Opcionalmente, una nueva descarga/validacion programada por ID original.
    Los trabajos manuales mantienen el comportamiento conservador anterior.
    """
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        rows = c.execute("""SELECT id,state,schedule_key FROM runs
            WHERE state IN ('DESCARGANDO','VALIDANDO','IMPORTANDO')""").fetchall()
        for row in rows:
            run_id = row['id']
            if retry_preimport and row['schedule_key'] is not None and row['state'] in ('DESCARGANDO','VALIDANDO'):
                reserved = c.execute("""INSERT OR IGNORE INTO automation_preimport_recovery_v1
                    (run_id,previous_state,recovered_at) VALUES(?,?,?)""",
                    (run_id,row['state'],now()))
                if reserved.rowcount == 1:
                    c.execute("UPDATE runs SET state='PENDIENTE',updated=? WHERE id=?", (now(),run_id))
                    continue
            c.execute("UPDATE runs SET state='REVISION_REQUERIDA',updated=? WHERE id=?", (now(),run_id))
            if row['schedule_key'] is not None:
                _register_email(c, run_id, 'REVISION_REQUERIDA')

def resume():
    with db() as c: c.execute("UPDATE runs SET state='PENDIENTE',updated=? WHERE state='AUTENTICACION_REQUERIDA'",(now(),))


def waiting_auth():
    with db() as c:
        return c.execute("SELECT 1 FROM runs WHERE state='AUTENTICACION_REQUERIDA' LIMIT 1").fetchone() is not None



def scheduled_waiting_auth():
    """Solo ejecuciones programadas; el flujo manual conserva sus comandos."""
    with db() as c:
        row = c.execute("""SELECT r.id, a.started, b.run_id AS resumed FROM runs r
            LEFT JOIN scheduled_auth_v1 a ON a.run_id=r.id
            LEFT JOIN scheduled_auth_resume_v1 b ON b.run_id=r.id
            WHERE r.state='AUTENTICACION_REQUERIDA' AND r.schedule_key IS NOT NULL""").fetchone()
        return dict(row) if row else None


def reserve_scheduled_auth(run_id):
    """Reserva persistente antes de iniciar SSO; nunca repetir tras reinicio."""
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='automation_session_command_v1'").fetchone():
            if c.execute("SELECT 1 FROM automation_session_command_v1 WHERE state IN ('PENDIENTE','EN_CURSO')").fetchone():
                return False
        cur = c.execute("""INSERT OR IGNORE INTO scheduled_auth_v1(run_id, started)
            SELECT id, ? FROM runs WHERE id=? AND schedule_key IS NOT NULL
            AND state='AUTENTICACION_REQUERIDA'""", (now(), run_id))
        return cur.rowcount == 1

def resume_scheduled_once(run_id):
    """Una sola reanudacion automatica, atomica; nunca afecta solicitudes manuales."""
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute("SELECT id FROM runs WHERE id=? AND schedule_key IS NOT NULL AND state='AUTENTICACION_REQUERIDA'", (run_id,)).fetchone()
        if not row:
            return False
        cur = c.execute('INSERT OR IGNORE INTO scheduled_auth_resume_v1 VALUES(?)', (run_id,))
        if cur.rowcount != 1:
            return False
        c.execute("UPDATE runs SET state='PENDIENTE',updated=? WHERE id=?", (now(), run_id))
        return True



