"""Pruebas del catalogo sin browser real ni conexiones externas."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from app.integrations.serviceaide import ocupabilidad_downloader as d


class BrowserError(RuntimeError):
    pass


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.workspace = Mock()
        self.workspace.url = d.BASE_URL + "/#WORKSPACES-SERVICE-DESK-Ticket-Center"
        self.workspace.is_closed.return_value = False
        self.jasper = Mock()
        self.jasper.url = d.JASPER_SEARCH
        self.jasper.is_closed.return_value = False
        self.jasper.goto.return_value = SimpleNamespace(status=200, headers={})
        self.context = Mock()
        self.context.pages = [self.workspace, self.jasper]
        self.context.cookies.return_value = [
            {"name": "ITSMSESSION", "domain": "csm3.serviceaide.com", "value": "mock-session"}
        ]
        self.frame = Mock()
        self.jasper.frames = [self.frame]
        self.names = {name: True for name in d.REPORT_NAMES}

        def locator(name, exact):
            self.assertTrue(exact)
            loc = Mock()
            loc.count.return_value = int(name in self.names)
            loc.nth.return_value.is_visible.return_value = self.names.get(name, False)
            return loc
        self.frame.get_by_text.side_effect = locator
        self.waiter = patch.object(d, "wait_for_condition",
                                   side_effect=lambda context, condition, timeout, **kw: condition())
        self.waiter.start()
        self.addCleanup(self.waiter.stop)

    def verify(self):
        return d.verify_connection(self.context, self.workspace, {}, BrowserError)

    def test_catalog_positive_no_editor_no_clientkey(self):
        with patch.object(d, "run_report") as deep, patch.object(d, "extract_client_key") as key:
            self.assertTrue(self.verify())
            self.jasper.goto.assert_called_once_with(d.JASPER_SEARCH, wait_until="domcontentloaded", timeout=d.QUICK_NAV_TIMEOUT)
            deep.assert_not_called()
            key.assert_not_called()
            self.context.request.get.assert_not_called()

    def test_open_advanced_reporting_if_jasper_absent(self):
        self.context.pages = [self.workspace]
        self.workspace.goto.side_effect = lambda *a, **k: self.context.pages.append(self.jasper)
        self.assertTrue(self.verify())
        self.workspace.goto.assert_called_once_with(d.ADVANCED_REPORTING, wait_until="domcontentloaded", timeout=d.QUICK_NAV_TIMEOUT)

    def test_no_catalog_on_http_200_without_both_names(self):
        self.names.pop(d.REPORT_NAMES[1])
        self.assertFalse(self.verify())

    def test_hidden_report_not_positive(self):
        self.names[d.REPORT_NAMES[1]] = False
        self.assertFalse(self.verify())

    def test_jasper_login_document_200(self):
        self.jasper.url = d.BASE_URL + "/reportservice/login.html"
        with self.assertRaisesRegex(d.SessionAccessError, "AUTENTICACION_REQUERIDA"):
            self.verify()

    def test_microsoft_redirect_200(self):
        self.jasper.goto.side_effect = lambda *a, **k: self._redirect("https://login.microsoftonline.com/example/saml2")
        with self.assertRaisesRegex(d.SessionAccessError, "AUTENTICACION_REQUERIDA"):
            self.verify()

    def _redirect(self, url):
        self.jasper.url = url
        return SimpleNamespace(status=200, headers={})

    def test_http_401(self):
        self.jasper.goto.return_value.status = 401
        with self.assertRaisesRegex(d.SessionAccessError, "AUTENTICACION_REQUERIDA"):
            self.verify()

    def test_http_403(self):
        self.jasper.goto.return_value.status = 403
        with self.assertRaisesRegex(d.SessionAccessError, "ACCESO_DENEGADO"):
            self.verify()

    def test_http_500_never_verified(self):
        self.jasper.goto.return_value.status = 500
        self.assertFalse(self.verify())

    def test_no_response_never_verified(self):
        self.jasper.goto.return_value = None
        self.assertFalse(self.verify())

    def test_generic_jasper_cookie_not_enough(self):
        self.context.cookies.return_value = [{"name":"JSESSIONID","domain":"csm3.serviceaide.com","value":"mock"}]
        with self.assertRaisesRegex(d.SessionAccessError, "AUTENTICACION_REQUERIDA"):
            self.verify()
        self.jasper.goto.assert_not_called()

    def test_serviceaide_login_detected_before_probe(self):
        self.workspace.url = d.BASE_URL + "/#login"
        with self.assertRaisesRegex(d.SessionAccessError, "AUTENTICACION_REQUERIDA"):
            self.verify()
        self.jasper.goto.assert_not_called()

    def test_serviceaide_expired_during_navigation(self):
        def expired(*args, **kwargs):
            self.workspace.url = d.BASE_URL + "/#login"
            return SimpleNamespace(status=200, headers={})
        self.jasper.goto.side_effect = expired
        with self.assertRaisesRegex(d.SessionAccessError, "AUTENTICACION_REQUERIDA"):
            self.verify()

    def test_unknown_destination_fails_closed(self):
        self.jasper.goto.side_effect = lambda *a, **k: self._redirect("https://example.org/")
        with self.assertRaisesRegex(d.SessionAccessError, "NO_CONFIRMADA"):
            self.verify()

    def test_deep_mode_keeps_run_report(self):
        with patch.object(d, "run_report", return_value=0) as deep:
            self.assertTrue(d.verify_connection(self.context, self.workspace, {}, BrowserError, fast=False))
            deep.assert_called_once_with(self.context, self.workspace, {}, BrowserError)

    def test_download_still_uses_deep_validation_for_both(self):
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.xlsx"
            path.write_bytes(b"fake")
            def download(*args, **kwargs):
                self.assertTrue(kwargs["apply"])
                self.assertTrue(kwargs["download"])
                kwargs["files"].append(path)
                return 0
            with patch.object(d, "run_report", side_effect=download) as deep:
                result = d.descargar_ambos(self.context, {}, BrowserError, "20-12-2026", "21-12-2026", folder)
            self.assertEqual(result["estado"], "COMPLETADO")
            self.assertEqual([c.kwargs["manual"] for c in deep.call_args_list], [False, True])


class WorkerLoginTests(unittest.TestCase):
    def test_new_browser_login_once_and_real_logout_flow(self):
        """Ejecuta el loop del worker con dependencias externas simuladas."""
        import os
        import sys
        import tempfile
        from contextlib import contextmanager
        from pathlib import Path
        from app.automations import runtime, engine, store
        import run_automations

        ctx = Mock()
        page = Mock()
        page.is_closed.return_value = False
        ctx.pages = [page]
        reauth = Mock()
        logout_evidence = {}
        abrir = Mock()

        @contextmanager
        def session(**kwargs):
            abrir(**kwargs)
            yield ctx, {}, BrowserError, {"estado": "AUTENTICADA"}, reauth, logout_evidence

        commands = [
            {"request_id": "login", "action": "login"},
            {"request_id": "logout", "action": "logout"},
            {"request_id": "salir", "action": "salir"},
        ]
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "CANVIA_AUTOMATIONS_DB": str(Path(folder) / "worker.sqlite3"),
            "CANVIA_CACHE_REGISTRY_ID": "mock",
            "CANVIA_AUTOMATIONS_MANAGED": "1",
            "CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS": "1",
            "CANVIA_AUTOMATIONS_FAST_VERIFY": "1",
        }), patch.dict(sys.modules, {
            "app.services.ocupabilidad_importacion_service": SimpleNamespace(importar_descarga=Mock()),
            "app.core.cache_coherence": SimpleNamespace(status=lambda: {"registro_id": "mock"}),
        }), patch.object(sys, "argv", ["run_automations.py"]), patch.object(run_automations.signal, "signal"), \
             patch.object(d, "sesion_interactiva", side_effect=session), \
             patch.object(d, "login_state", return_value=("OK", page)), \
             patch.object(d, "session_cookies_absent", return_value=False), \
             patch.object(d, "evidencia_logout", return_value="POST_CONFIRMADO"), \
             patch.object(d, "verify_connection", return_value=True) as verify, \
             patch.object(runtime, "claim_command", side_effect=commands), \
             patch.object(runtime, "finish_command"), \
             patch.object(engine, "schedule"), patch.object(store, "claim", return_value=None):
            run_automations.main()
            abrir.assert_called_once_with(incluir_reautenticacion=True, iniciar_login=True,
                                          verificacion_rapida=True)
            reauth.assert_not_called()
            verify.assert_called_once()
            ctx.clear_cookies.assert_called_once()
            ctx.close.assert_called_once()
            self.assertEqual(runtime.status()["worker"], "NO_DISPONIBLE")


if __name__ == "__main__":
    unittest.main()
