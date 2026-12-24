"""Pruebas del coordinador con SQLite temporal, sin navegador, red ni SQL Server."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

from app.automations import engine, runtime, scheduled_auth, store


class ScheduledAuthTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {"CANVIA_AUTOMATIONS_DB": tmp.name + "/runs.sqlite3"})
        env.start()
        self.addCleanup(env.stop)
        store.init()
        runtime.init()
        self.ident = store.enqueue("01-12-2026", "24-12-2026", "validar", "2026-12-24")
        store.claim()
        store.state(self.ident, "AUTENTICACION_REQUERIDA")
        self.open = Mock()
        self.state = Mock(return_value="AUTENTICACION_REQUERIDA")
        self.verify = Mock(return_value=False)
        self.verification_state = Mock(return_value="AUTENTICACION_REQUERIDA")
        self.start = Mock(return_value={"estado": "AUTENTICACION_REQUERIDA"})
        self.publish = Mock()

    def tick(self, clock=None):
        scheduled_auth.tick(open_existing=self.open, session_state=self.state,
                            verify=self.verify, verification_state=self.verification_state,
                            start_sso=self.start, publish=self.publish, clock=clock)

    @patch("app.automations.report_integrity.validate_scheduled", return_value={"proceso":3,"manual":2})
    def test_one_sso_and_resume_same_run(self, integrity):
        self.tick()
        self.tick()
        self.start.assert_called_once()
        self.verify.assert_not_called()
        self.assertEqual(store.history()[0]["state"], "AUTENTICACION_REQUERIDA")
        self.state.return_value = None
        self.verify.return_value = True
        self.tick()
        row = store.claim()
        self.assertEqual((row["id"], row["desde"], row["hasta"]),
                         (self.ident, "01-12-2026", "24-12-2026"))
        engine.execute(row, Mock(), Mock(return_value={"proceso": 3}), Mock(),
                       scheduled_download=Mock(return_value={"estado": "COMPLETADO"}))
        self.assertEqual(store.history()[0]["state"], "COMPLETADO")

    def test_persisted_attempt_after_restart(self):
        self.tick()
        store.init()
        store.recover()
        self.tick()
        self.start.assert_called_once()

    def test_no_second_automatic_resume(self):
        self.state.return_value = None
        self.verify.return_value = True
        self.tick()
        store.claim()
        store.state(self.ident, "AUTENTICACION_REQUERIDA")
        self.tick()
        self.assertEqual(store.history()[0]["state"], "REVISION_REQUERIDA")
        self.start.assert_not_called()

    def test_timeout(self):
        self.tick()
        started = datetime.fromisoformat(store.scheduled_waiting_auth()["started"])
        self.tick(started + timedelta(minutes=scheduled_auth.WAIT_MINUTES))
        self.assertEqual(store.history()[0]["state"], "REVISION_REQUERIDA")
        self.start.assert_called_once()

    def test_conflict_or_denial(self):
        self.state.return_value = "CONFLICTO_LICENCIA"
        self.tick()
        self.start.assert_not_called()
        self.verify.assert_not_called()
        self.assertEqual(store.history()[0]["state"], "REVISION_REQUERIDA")

    def test_denial_after_mfa(self):
        self.tick()
        self.state.return_value = None
        self.verification_state.return_value = "ACCESO_DENEGADO"
        self.tick()
        self.assertEqual(store.history()[0]["state"], "REVISION_REQUERIDA")
        self.start.assert_called_once()

    def test_ambiguous_before_sso(self):
        self.state.return_value = "NO_VERIFICADA"
        self.tick()
        self.start.assert_not_called()
        self.assertEqual(store.history()[0]["state"], "REVISION_REQUERIDA")

    def test_remote_expiration(self):
        self.state.return_value = None
        self.tick()
        self.verify.assert_called_once()
        self.start.assert_called_once()

    def test_manual_pending_untouched(self):
        store.state(self.ident, "COMPLETADO")
        manual = store.enqueue("01-12-2026", "24-12-2026", "validar")
        store.claim()
        store.state(manual, "AUTENTICACION_REQUERIDA")
        self.tick()
        self.open.assert_not_called()
        self.start.assert_not_called()
        self.assertEqual(store.history()[0]["state"], "AUTENTICACION_REQUERIDA")

    def test_pending_session_command_blocks_reservation(self):
        with store.db() as c:
            c.execute("INSERT INTO automation_session_command_v1 VALUES(1,'x','y','login','PENDIENTE',?)", (store.now(),))
        self.tick()
        self.start.assert_not_called()
        self.assertIsNone(store.scheduled_waiting_auth()["started"])

    def test_sso_failure_requires_review(self):
        self.start.return_value = {"estado": "NO_CONFIRMADA"}
        self.tick()
        self.assertEqual(store.history()[0]["state"], "REVISION_REQUERIDA")

    def test_valid_profile_resumes_without_sso(self):
        self.state.return_value = None
        self.verify.return_value = True
        self.tick()
        self.start.assert_not_called()
        self.assertEqual(store.history()[0]["state"], "PENDIENTE")


class WorkerScheduledTests(unittest.TestCase):
    def test_worker_opens_one_profile_starts_sso_and_resumes(self):
        import sys
        from contextlib import contextmanager
        from pathlib import Path
        from types import SimpleNamespace
        from app.integrations.serviceaide import ocupabilidad_downloader as d
        import run_automations

        ctx, page = Mock(), Mock()
        page.is_closed.return_value = False
        ctx.pages = [page]
        authenticated = False
        launch = Mock()
        summary = {"estado": "AUTENTICACION_REQUERIDA"}

        def start(**kwargs):
            nonlocal authenticated
            self.assertEqual(kwargs, {"iniciar_solo": True})
            authenticated = True
            return dict(summary)
        reauth = Mock(side_effect=start)

        @contextmanager
        def session(**kwargs):
            launch(**kwargs)
            yield ctx, {}, RuntimeError, summary, reauth, {}

        def commands(_):
            if store.history()[0]["state"] in ("COMPLETADO", "REVISION_REQUERIDA", "ERROR", "PARCIAL", "IMPORTACION_BLOQUEADA"):
                return {"request_id": "stop", "action": "salir"}
            return None

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "CANVIA_AUTOMATIONS_DB": str(Path(tmp) / "worker.sqlite3"),
            "CANVIA_CACHE_REGISTRY_ID": "mock",
            "CANVIA_AUTOMATIONS_MANAGED": "1",
            "CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS": "1",
            "CANVIA_AUTOMATIONS_SCHEDULED_CHROMIUM": "1",
            "CANVIA_AUTOMATIONS_ALLOW_IMPORT": "0",
        }), patch.dict(sys.modules, {
            "app.services.ocupabilidad_importacion_service": SimpleNamespace(importar_descarga=Mock()),
            "app.core.cache_coherence": SimpleNamespace(status=lambda: {"registro_id": "mock"}),
        }), patch.object(sys, "argv", ["run_automations.py"]), \
            patch.object(run_automations.signal, "signal"), \
            patch.object(d, "EXCELS_DIR", Path(tmp)), \
            patch.object(d, "sesion_interactiva", side_effect=session), \
            patch.object(d, "login_state", side_effect=lambda _: ("OK" if authenticated else "LOGIN_LOCAL", page)), \
            patch.object(d, "session_cookies_absent", return_value=False), \
            patch.object(d, "verify_connection", return_value=True), \
            patch.object(d, "descargar_ambos", return_value={"estado": "COMPLETADO"}) as download, \
            patch.object(d, "evidencia_logout", return_value="POST_CONFIRMADO"), \
            patch.object(runtime, "claim_command", side_effect=commands), \
            patch.object(runtime, "finish_command"), \
            patch.object(engine.report_integrity, "validate_scheduled", return_value={"proceso": 3, "manual": 2}), \
            patch.object(scheduled_auth, "POLL_SECONDS", 0):
            store.init()
            ident = store.enqueue("01-12-2026", "24-12-2026", "validar", "2026-12-24")
            run_automations.main()
            launch.assert_called_once()
            self.assertFalse(launch.call_args.kwargs["iniciar_login"])
            reauth.assert_called_once_with(iniciar_solo=True)
            download.assert_called_once()
            self.assertTrue(download.call_args.kwargs["hasta_inclusivo"])
            self.assertEqual(store.history()[0]["id"], ident)
            self.assertEqual(store.history()[0]["state"], "COMPLETADO")


class BrowserStartTests(unittest.TestCase):
    def test_start_returns_without_waiting_for_mfa(self):
        from app.integrations.serviceaide import ocupabilidad_downloader as d
        ctx, page, playwright = Mock(), Mock(), Mock()
        ctx.pages = [page]
        ctx.new_page.return_value = page
        playwright.chromium.launch_persistent_context.return_value = ctx
        from unittest.mock import MagicMock
        manager = MagicMock()
        manager.__enter__.return_value = playwright
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "CANVIA_SERVICEAIDE_PROFILE": tmp, "DISPLAY": ":99"
        }), patch("playwright.sync_api.sync_playwright", return_value=manager), \
            patch.object(d, "login_state", return_value=("LOGIN_LOCAL", page)), \
            patch.object(d, "wait_for_condition", return_value=("LOGIN_LOCAL", page)) as wait:
            with d.sesion_interactiva(incluir_reautenticacion=True, iniciar_login=False) as session:
                _, _, _, live, reauth, _ = session
                result = reauth(iniciar_solo=True)
                self.assertEqual(result["estado"], "AUTENTICACION_REQUERIDA")
                self.assertEqual(live["estado"], "AUTENTICACION_REQUERIDA")
                self.assertEqual([c.args[2] for c in wait.call_args_list], [20, 20])
                self.assertEqual(sum(c.args[0] == d.SSO for c in page.goto.call_args_list), 1)


if __name__ == "__main__":
    unittest.main()

