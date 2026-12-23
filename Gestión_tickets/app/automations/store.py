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
        CREATE UNIQUE INDEX IF NOT EXISTS one_active ON runs((1)) WHERE state IN ('PENDIENTE','DESCARGANDO','VALIDANDO','IMPORTANDO','AUTENTICACION_REQUERIDA');''')
def config():
    with db() as c: return dict(c.execute('SELECT * FROM config').fetchone())
def configure(enabled,hour,mode):
    with db() as c: c.execute('UPDATE config SET enabled=?,hour=?,mode=? WHERE id=1',(enabled,hour,mode))
def enqueue(desde,hasta,mode,key=None):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='automation_session_command_v1'").fetchone():
            if c.execute("SELECT 1 FROM automation_session_command_v1 WHERE state IN ('PENDIENTE','EN_CURSO')").fetchone():
                raise sqlite3.IntegrityError("Accion de sesion activa")
        cur=c.execute('INSERT INTO runs(created,desde,hasta,mode,state,schedule_key,updated) VALUES(?,?,?,?,?,?,?)',(now(),desde,hasta,mode,'PENDIENTE',key,now())); return cur.lastrowid
def history():
    with db() as c: return [dict(r) for r in c.execute('SELECT * FROM runs ORDER BY id DESC LIMIT 100')]
def claim():
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='automation_session_command_v1'").fetchone():
            if c.execute("SELECT 1 FROM automation_session_command_v1 WHERE state IN ('PENDIENTE','EN_CURSO')").fetchone():
                return None
        r=c.execute("SELECT * FROM runs WHERE state='PENDIENTE' ORDER BY id LIMIT 1").fetchone()
        if r: c.execute("UPDATE runs SET state='DESCARGANDO',updated=? WHERE id=?",(now(),r['id']))
        return dict(r) if r else None
def state(id,status,result=None):
    with db() as c: c.execute('UPDATE runs SET state=?,result=?,updated=? WHERE id=?',(status,json.dumps(result,default=str) if result is not None else None,now(),id))
def recover():
    with db() as c: c.execute("UPDATE runs SET state='REVISION_REQUERIDA',updated=? WHERE state IN ('DESCARGANDO','VALIDANDO','IMPORTANDO')",(now(),))
def resume():
    with db() as c: c.execute("UPDATE runs SET state='PENDIENTE',updated=? WHERE state='AUTENTICACION_REQUERIDA'",(now(),))


def waiting_auth():
    with db() as c:
        return c.execute("SELECT 1 FROM runs WHERE state='AUTENTICACION_REQUERIDA' LIMIT 1").fetchone() is not None

