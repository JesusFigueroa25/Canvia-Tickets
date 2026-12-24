import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from unittest.mock import Mock, patch
from app.automations import engine, notifications as n, store, scheduled_auth
from app.integrations.email import email_sender as email


class NotificationsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {
            "CANVIA_AUTOMATIONS_DB": tmp.name + "/runs.sqlite3", "CANVIA_EMAIL_ENABLED": "1",
            "CANVIA_EMAIL_PROVIDER": "smtp", "CANVIA_EMAIL_SMTP_HOST": "smtp.gmail.com",
            "CANVIA_EMAIL_SMTP_PORT": "465", "CANVIA_EMAIL_SMTP_SSL": "1",
            "CANVIA_EMAIL_SMTP_USER": "sender@example.test", "CANVIA_EMAIL_FROM": "sender@example.test",
            "CANVIA_EMAIL_SMTP_PASSWORD": "mock-secret", "CANVIA_EMAIL_TO": "receiver@example.test",
            "CANVIA_EMAIL_TIMEOUT_SECONDS": "15",
        })
        env.start()
        self.addCleanup(env.stop)
        store.init()
        self.config = email.SMTPConfig.from_env()
        self.id = store.enqueue("01-12-2026","24-12-2026","validar","2026-12-24")
        store.claim()
        self.send = Mock()

    def rows(self):
        with store.db() as c:
            return [dict(r) for r in c.execute("SELECT * FROM automation_email_outbox_v1 ORDER BY id")]

    def dispatch(self):
        return n.dispatch_one(self.config, self.send)

    def test_disabled_no_notifications_or_thread(self):
        with patch.dict(os.environ, {"CANVIA_EMAIL_ENABLED":"0"}), patch.object(n, "Thread") as thread:
            store.state(self.id, "COMPLETADO")
            with n.worker():
                pass
        self.assertEqual(self.rows(), [])
        thread.assert_not_called()

    def test_manual_excluded(self):
        store.state(self.id, "COMPLETADO")
        manual = store.enqueue("01-12-2026","24-12-2026","validar")
        store.claim()
        store.state(manual,"AUTENTICACION_REQUERIDA")
        store.state(manual,"COMPLETADO")
        self.assertEqual(len(self.rows()),1)

    def test_unique_event_persists_after_reinit(self):
        store.state(self.id,"AUTENTICACION_REQUERIDA")
        store.init()
        store.state(self.id,"AUTENTICACION_REQUERIDA")
        self.assertEqual(len(self.rows()),1)

    def test_auth_send_no_sensitive_result(self):
        store.state(self.id,"AUTENTICACION_REQUERIDA",{"secret":"DO-NOT-INCLUDE"})
        self.assertTrue(self.dispatch())
        msg = self.send.call_args.args[1]
        plain = msg.get_body(preferencelist=("plain",)).get_content()
        self.assertIn("VNC",plain)
        self.assertNotIn("DO-NOT-INCLUDE",msg.as_string())
        self.assertEqual(self.rows()[0]["status"], "ENVIADO")
        self.assertEqual(store.history()[0]["state"],"AUTENTICACION_REQUERIDA")
        self.assertFalse(self.dispatch())
        self.send.assert_called_once()

    def test_auth_obsolete_after_resume(self):
        store.state(self.id,"AUTENTICACION_REQUERIDA")
        store.resume()
        self.assertFalse(self.dispatch())
        self.assertEqual(self.rows()[0]["status"],"OMITIDO")
        self.send.assert_not_called()

    def test_auth_timeout_event(self):
        store.state(self.id,"AUTENTICACION_REQUERIDA")
        store.reserve_scheduled_auth(self.id)
        started = datetime.fromisoformat(store.scheduled_waiting_auth()["started"])
        scheduled_auth.tick(open_existing=Mock(),session_state=Mock(),verify=Mock(),
                            verification_state=Mock(),start_sso=Mock(),publish=Mock(),
                            clock=started+timedelta(minutes=30))
        self.assertTrue(self.dispatch())
        self.assertEqual([r["event"] for r in self.rows()],[n.AUTH,n.TIMEOUT])
        self.assertEqual([r["status"] for r in self.rows()],["OMITIDO","ENVIADO"])

    def test_complete_validar_does_not_claim_import(self):
        store.state(self.id,"COMPLETADO")
        self.dispatch()
        plain = self.send.call_args.args[1].get_body(preferencelist=("plain",)).get_content()
        self.assertIn("no se realizó importación",plain)

    @patch("app.automations.report_integrity.validate_scheduled", return_value={"proceso":3,"manual":2})
    def test_engine_complete_with_smtp_failure_preserves_state(self, integrity):
        # Recuperar la fila reclamada para simular engine.execute real.
        run = store.history()[0]
        engine.execute(run, Mock(), Mock(return_value={"proceso":1}), Mock(),
                       scheduled_download=Mock(return_value={"estado":"COMPLETADO"}))
        self.send.side_effect = email.DeliveryError("SMTP_RESULTADO_INCIERTO", uncertain=True)
        self.dispatch()
        self.assertEqual(store.history()[0]["state"],"COMPLETADO")
        self.assertEqual(self.rows()[0]["status"],"REVISION_REQUERIDA")
        self.assertFalse(self.dispatch())

    def test_retry_only_before_data_max_three(self):
        store.state(self.id,"COMPLETADO")
        self.send.side_effect = email.DeliveryError("SMTP_CONEXION_NO_DISPONIBLE",retry=True)
        for _ in range(3):
            self.assertTrue(self.dispatch())
            with store.db() as c:
                c.execute("UPDATE automation_email_outbox_v1 SET next_attempt=?", (store.now(),))
        self.assertEqual(self.rows()[0]["attempts"],3)
        self.assertEqual(self.rows()[0]["status"],"FALLIDO")
        self.assertFalse(self.dispatch())

    def test_error_terminal_statuses(self):
        for state in ("ERROR","PARCIAL","REVISION_REQUERIDA","IMPORTACION_BLOQUEADA"):
            with self.subTest(state=state):
                store.state(self.id,state)
                self.assertEqual(self.rows()[0]["event"],n.ERROR)
        self.assertEqual(len(self.rows()),1)

    def test_recovery_interrupted_send_never_replays(self):
        store.state(self.id,"COMPLETADO")
        self.assertIsNotNone(n.claim())
        n.recover()
        self.assertEqual(self.rows()[0]["status"],"REVISION_REQUERIDA")
        self.assertFalse(self.dispatch())

    def test_recovery_interrupted_job_enqueues_error(self):
        store.recover()
        self.assertEqual(store.history()[0]["state"],"REVISION_REQUERIDA")
        self.assertEqual(self.rows()[0]["event"],n.ERROR)

    def test_claim_concurrent_once(self):
        store.state(self.id,"COMPLETADO")
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows=list(pool.map(lambda _:n.claim(),range(2)))
        self.assertEqual(sum(x is not None for x in rows),1)

    def test_outbox_failure_preserves_business_result(self):
        import sqlite3
        with patch.object(n,"enqueue",side_effect=sqlite3.OperationalError("mock")):
            store.state(self.id,"COMPLETADO")
        self.assertEqual(store.history()[0]["state"],"COMPLETADO")

    def test_background_worker_sends_and_stops(self):
        from threading import Event
        accepted = Event()
        store.state(self.id,"COMPLETADO")
        def fake_send(*args):
            accepted.set()
        with patch.object(email,"send",side_effect=fake_send) as sender:
            with n.worker():
                self.assertTrue(accepted.wait(3))
            sender.assert_called_once()
        self.assertEqual(self.rows()[0]["status"],"ENVIADO")

    def test_enabled_invalid_config_does_not_start_worker(self):
        with patch.dict(os.environ, {"CANVIA_EMAIL_SMTP_PASSWORD":""}), patch.object(n,"Thread") as thread:
            with n.worker():
                pass
        thread.assert_not_called()


if __name__ == "__main__":
    unittest.main()
