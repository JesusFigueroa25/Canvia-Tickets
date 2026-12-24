"""Recuperacion y supervisor continuo; SQLite temporal, sin Chromium, SMTP ni SQL Server."""
import os
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

from app.automations import runtime, store, supervisor, engine


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {
            "CANVIA_AUTOMATIONS_DB": str(Path(tmp.name) / "runs.sqlite3"),
            "CANVIA_EMAIL_ENABLED": "0",
            "CANVIA_AUTOMATIONS_AUTOSTART": "1",
            "CANVIA_AUTOMATIONS_SUPERVISE": "1",
        })
        env.start()
        self.addCleanup(env.stop)
        store.init()
        runtime.init()

    def enqueue(self, state, *, scheduled=True, mode="importar"):
        ident = store.enqueue("01-12-2026", "24-12-2026", mode,
                              "2026-12-24" if scheduled else None)
        if state != "PENDIENTE":
            store.claim()
            store.state(ident, state)
        return ident

    def test_supervision_explicit_and_autostart_required(self):
        self.assertTrue(supervisor.continuous_enabled())
        with patch.dict(os.environ, {"CANVIA_AUTOMATIONS_AUTOSTART":"0"}):
            self.assertFalse(supervisor.continuous_enabled())
        with patch.dict(os.environ):
            os.environ.pop("CANVIA_AUTOMATIONS_SUPERVISE",None)
            self.assertFalse(supervisor.continuous_enabled())

    def test_monitor_resumes_after_failure_and_stops(self):
        stop = Event()
        steps = []
        def step():
            steps.append(1)
            if len(steps) == 1:
                raise RuntimeError("simulated")
            stop.set()
        with patch.object(supervisor,"ensure_worker",side_effect=step), patch.object(supervisor,"MONITOR_SECONDS",0.001):
            supervisor._supervise(stop)
        self.assertEqual(len(steps),2)

    def test_monitor_disabled_no_attempts(self):
        with patch.dict(os.environ, {"CANVIA_AUTOMATIONS_SUPERVISE":"0"}), patch.object(supervisor,"ensure_worker") as ensure:
            supervisor._supervise(Event())
        ensure.assert_not_called()

    def test_budget_persists_and_expires(self):
        def reserve(t):
            return store.reserve_worker_launch(t,max_attempts=3,window_seconds=600,min_interval=30)
        self.assertTrue(reserve(1000))
        self.assertFalse(reserve(1010))
        self.assertTrue(reserve(1030))
        self.assertTrue(reserve(1060))
        store.init()
        self.assertFalse(reserve(1090))
        self.assertTrue(reserve(1600))

    def test_shared_launch_budget_atomic(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:store.reserve_worker_launch(1000,max_attempts=3,window_seconds=600,min_interval=30),range(4)))
        self.assertEqual(results.count(True),1)

    def test_ensure_worker_respects_cooldown_on_failed_start(self):
        child = Mock()
        child.poll.return_value = 1
        with patch.object(supervisor,"_spawn",return_value=child) as spawn:
            with self.assertRaises(RuntimeError):
                supervisor.ensure_worker()
            with self.assertRaises(supervisor.RestartLimited):
                supervisor.ensure_worker()
        spawn.assert_called_once()

    def test_stale_locked_worker_not_killed_or_duplicated(self):
        with runtime.exclusive_worker(), patch.object(supervisor,"_spawn") as spawn:
            with self.assertRaises(runtime.CommandConflict):
                supervisor.ensure_worker()
        spawn.assert_not_called()
        with store.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM automation_launch_attempt_v1").fetchone()[0],0)

    def test_recover_download_same_id_and_range_once(self):
        ident=self.enqueue("DESCARGANDO")
        store.recover(retry_preimport=True)
        row=store.claim()
        self.assertEqual((row["id"],row["desde"],row["hasta"],row["schedule_key"]),
                         (ident,"01-12-2026","24-12-2026","2026-12-24"))
        self.assertEqual(row["mode"],"importar")
        store.recover(retry_preimport=True)
        self.assertEqual(store.history()[0]["state"],"REVISION_REQUERIDA")
        self.assertIsNone(store.claim())

    @patch("app.automations.report_integrity.import_confirmed", return_value=True)
    @patch("app.automations.report_integrity.verify_unchanged")
    @patch("app.automations.report_integrity.validate_scheduled", return_value={"proceso":3,"manual":2})
    def test_recover_validation_then_execute_once(self, integrity, unchanged, confirmed):
        ident=self.enqueue("VALIDANDO")
        store.recover(retry_preimport=True)
        scheduled_download=Mock(return_value={"estado":"COMPLETADO"})
        importer=Mock(return_value={"estado":"COMPLETADO","reportes":[]})
        engine.execute(store.claim(),Mock(),Mock(return_value={}),importer,
                       allow_import=True,scheduled_download=scheduled_download)
        self.assertEqual(store.history()[0]["id"],ident)
        self.assertEqual(store.history()[0]["state"],"COMPLETADO")
        importer.assert_called_once()
        scheduled_download.assert_called_once_with("01-12-2026","24-12-2026")

    def test_importing_never_resumed(self):
        self.enqueue("IMPORTANDO")
        store.recover(retry_preimport=True)
        self.assertEqual(store.history()[0]["state"],"REVISION_REQUERIDA")
        self.assertIsNone(store.claim())

    def test_manual_preimport_stays_review(self):
        self.enqueue("VALIDANDO",scheduled=False)
        store.recover(retry_preimport=True)
        self.assertEqual(store.history()[0]["state"],"REVISION_REQUERIDA")

    def test_pending_untouched(self):
        ident=self.enqueue("PENDIENTE")
        store.recover(retry_preimport=True)
        self.assertEqual(store.claim()["id"],ident)

    def test_auth_attempt_and_pending_untouched(self):
        ident=self.enqueue("AUTENTICACION_REQUERIDA")
        self.assertTrue(store.reserve_scheduled_auth(ident))
        before=store.scheduled_waiting_auth()
        store.recover(retry_preimport=True)
        self.assertEqual(store.scheduled_waiting_auth(),before)

    def test_no_error_email_on_safe_retry_but_review_after_second(self):
        with patch.dict(os.environ,{"CANVIA_EMAIL_ENABLED":"1"}):
            self.enqueue("DESCARGANDO")
            store.recover(retry_preimport=True)
            with store.db() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM automation_email_outbox_v1").fetchone()[0],0)
            store.claim()
            store.recover(retry_preimport=True)
            with store.db() as c:
                self.assertEqual(c.execute("SELECT event FROM automation_email_outbox_v1").fetchone()[0],"ERROR")

    def test_real_subprocess_crash_and_replacement(self):
        """Usa procesos propios de prueba; no abre navegador ni ejecuta ETL."""
        root=store.path().parent
        script=root/"run_automations.py"
        script.write_text(
            "from app.automations import runtime,store\n"
            "import time\nfrom pathlib import Path\n"
            "store.init()\n"
            "with runtime.exclusive_worker(),runtime.Publisher(False) as pub:\n"
            "    pub.publish('AUTENTICACION_REQUERIDA')\n"
            "    while not Path('stop').exists(): time.sleep(.05)\n",encoding="utf-8")
        children=[]
        spawn=supervisor._spawn
        def tracked():
            child=spawn()
            children.append(child)
            return child
        py_path=str(Path(__file__).resolve().parents[1])
        try:
            with patch.object(supervisor,"ROOT",root), patch.object(supervisor,"_spawn",side_effect=tracked), patch.object(supervisor,"RESTART_MIN_INTERVAL",0), patch.dict(os.environ,{"PYTHONPATH":py_path}):
                supervisor.ensure_worker()
                with store.db() as c:
                    old=c.execute("SELECT instance FROM automation_worker_v1").fetchone()[0]
                children[0].kill()
                children[0].wait(timeout=10)
                # Simula el vencimiento del heartbeat sin esperar 20 s.
                with store.db() as c:
                    c.execute("UPDATE automation_worker_v1 SET heartbeat='2000-01-01T00:00:00+00:00'")
                stop=Event()
                def wait_once(_):
                    stop.set()
                    return True
                with patch.object(stop,"wait",side_effect=wait_once):
                    supervisor._supervise(stop)
                with store.db() as c:
                    new=c.execute("SELECT instance FROM automation_worker_v1").fetchone()[0]
                self.assertNotEqual(old,new)
                self.assertEqual(runtime.status()["worker"],"ACTIVO")
                supervisor.ensure_worker()
                self.assertEqual(len(children),2)
        finally:
            (root/"stop").touch()
            for child in children:
                try:
                    child.wait(timeout=10)
                except Exception:
                    child.kill()
                    child.wait(timeout=10)


if __name__ == "__main__":
    unittest.main()

