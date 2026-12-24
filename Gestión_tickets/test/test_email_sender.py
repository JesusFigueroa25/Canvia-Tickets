import os
import smtplib
import ssl
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from app.integrations.email import email_sender as email

ENV = {
    "CANVIA_EMAIL_PROVIDER": "smtp", "CANVIA_EMAIL_SMTP_HOST": "smtp.gmail.com",
    "CANVIA_EMAIL_SMTP_PORT": "465", "CANVIA_EMAIL_SMTP_SSL": "1",
    "CANVIA_EMAIL_SMTP_USER": "sender@example.test", "CANVIA_EMAIL_FROM": "sender@example.test",
    "CANVIA_EMAIL_SMTP_PASSWORD": "mock-secret", "CANVIA_EMAIL_TO": "receiver@example.test",
    "CANVIA_EMAIL_TIMEOUT_SECONDS": "15",
}


class EmailSenderTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, ENV, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.config = email.SMTPConfig.from_env()
        self.message = email.make_message(self.config, "Prueba CANVIA", "texto", "<b>html</b>", "<test@example.test>")

    def test_ssl_verified_and_single_recipient(self):
        with patch.object(email.smtplib, "SMTP_SSL") as factory:
            factory.return_value.send_message.return_value = {}
            email.send(self.config, self.message)
            self.assertEqual(factory.call_args.args, ("smtp.gmail.com", 465))
            context = factory.call_args.kwargs["context"]
            self.assertTrue(context.check_hostname)
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            factory.return_value.login.assert_called_once_with(self.config.user, self.config.password)
            factory.return_value.send_message.assert_called_once_with(self.message, from_addr=self.config.sender, to_addrs=[self.config.recipient])

    def test_multipart_message_and_no_secret(self):
        self.assertEqual(self.message.get_content_type(), "multipart/alternative")
        self.assertEqual(self.message.get_body(preferencelist=("plain",)).get_content().strip(), "texto")
        self.assertNotIn(self.config.password, self.message.as_string())
        self.assertNotIn(self.config.password, repr(self.config))

    def test_multiple_recipients(self):
        with patch.dict(os.environ, {"CANVIA_EMAIL_TO": "a@example.test, b@example.test,A@example.test"}):
            config = email.SMTPConfig.from_env()
        self.assertEqual(config.recipients, ("a@example.test", "b@example.test"))
        msg = email.make_message(config, "Test", "plain", "html", "<test@example.test>")
        self.assertEqual(str(msg["To"]), "a@example.test, b@example.test")
        with patch.object(email.smtplib, "SMTP_SSL") as factory:
            factory.return_value.send_message.return_value = {}
            email.send(config, msg)
            factory.return_value.send_message.assert_called_once_with(msg, from_addr=config.sender, to_addrs=list(config.recipients))

    def test_invalid_recipient_lists(self):
        for value in ("a@example.test,", "a@example.test,,b@example.test", "a@example.test; b@example.test", "a@example.test,invalid", "a@example.test,\nb@example.test"):
            with self.subTest(value=value), patch.dict(os.environ, {"CANVIA_EMAIL_TO": value}), self.assertRaises(email.ConfigError):
                email.SMTPConfig.from_env()

    def test_partial_acceptance_no_retry(self):
        with patch.dict(os.environ, {"CANVIA_EMAIL_TO": "a@example.test,b@example.test"}):
            config = email.SMTPConfig.from_env()
        with patch.object(email.smtplib, "SMTP_SSL") as factory:
            factory.return_value.send_message.return_value = {"b@example.test": (550, b"private")}
            with self.assertRaises(email.DeliveryError) as exc:
                email.send(config, self.message)
            self.assertEqual(exc.exception.code, "SMTP_ACEPTACION_PARCIAL")
            self.assertFalse(exc.exception.retry)
            self.assertTrue(exc.exception.uncertain)
            factory.return_value.send_message.assert_called_once()

    def test_all_recipients_refused(self):
        with patch.object(email.smtplib, "SMTP_SSL") as factory:
            factory.return_value.send_message.side_effect = smtplib.SMTPRecipientsRefused({"receiver@example.test": (550, b"private")})
            with self.assertRaises(email.DeliveryError) as exc:
                email.send(self.config, self.message)
            self.assertEqual(exc.exception.code, "SMTP_DIRECCION_RECHAZADA")
            self.assertFalse(exc.exception.retry)
            self.assertFalse(exc.exception.uncertain)

    def test_missing_password(self):
        with patch.dict(os.environ, {"CANVIA_EMAIL_SMTP_PASSWORD": ""}), self.assertRaises(email.ConfigError):
            email.SMTPConfig.from_env()

    def test_reject_cleartext_and_malformed_addresses(self):
        for k,v in (("SMTP_SSL","0"),("TO","x@example.test\nBcc: attacker@example.test"),("SMTP_PORT","-1"),("FROM","other@example.test"),("TIMEOUT_SECONDS","999")):
            with self.subTest(k=k), patch.dict(os.environ, {"CANVIA_EMAIL_"+k:v}), self.assertRaises(email.ConfigError):
                email.SMTPConfig.from_env()

    def test_connection_failure_retryable(self):
        with patch.object(email.smtplib, "SMTP_SSL", side_effect=TimeoutError("private")), self.assertRaises(email.DeliveryError) as exc:
            email.send(self.config, self.message)
        self.assertTrue(exc.exception.retry)
        self.assertNotIn("private", str(exc.exception))

    def test_auth_failure_not_retried(self):
        with patch.object(email.smtplib, "SMTP_SSL") as factory:
            factory.return_value.login.side_effect = smtplib.SMTPAuthenticationError(535, b"private")
            with self.assertRaises(email.DeliveryError) as exc:
                email.send(self.config, self.message)
            self.assertFalse(exc.exception.retry)
            factory.return_value.send_message.assert_not_called()

    def test_tls_failure_not_retried(self):
        with patch.object(email.smtplib, "SMTP_SSL", side_effect=ssl.SSLCertVerificationError("private")), self.assertRaises(email.DeliveryError) as exc:
            email.send(self.config, self.message)
        self.assertFalse(exc.exception.retry)

    def test_send_disconnect_uncertain(self):
        with patch.object(email.smtplib, "SMTP_SSL") as factory:
            factory.return_value.send_message.side_effect = smtplib.SMTPServerDisconnected("private")
            with self.assertRaises(email.DeliveryError) as exc:
                email.send(self.config, self.message)
            self.assertTrue(exc.exception.uncertain)
            self.assertFalse(exc.exception.retry)

    def test_accepted_then_close_failure_still_success(self):
        with patch.object(email.smtplib, "SMTP_SSL") as factory:
            factory.return_value.send_message.return_value = {}
            factory.return_value.close.side_effect = OSError()
            email.send(self.config, self.message)

    def test_load_only_email_and_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, ".env").write_text("CANVIA_EMAIL_SMTP_PASSWORD=other\nCANVIA_EMAIL_ENABLED=0\nDB_PASSWORD=not-loaded\n")
            email.load_email_environment(tmp)
            self.assertEqual(os.environ["CANVIA_EMAIL_SMTP_PASSWORD"], self.config.password)
            self.assertFalse(email.enabled())
            self.assertNotIn("DB_PASSWORD", os.environ)


if __name__ == "__main__":
    unittest.main()

