"""Transporte SMTP SSL reutilizable. No registra secretos ni respuestas SMTP."""
from dataclasses import dataclass, field
from email.message import EmailMessage
import os
from pathlib import Path
import re
import smtplib
import ssl
from dotenv import dotenv_values

PREFIX = "CANVIA_EMAIL_"


def load_email_environment(root):
    """Solo importar variables de correo; el entorno del proceso tiene prioridad."""
    for name, value in dotenv_values(Path(root) / ".env", interpolate=False).items():
        if name.startswith(PREFIX) and value is not None:
            os.environ.setdefault(name, value)


def enabled():
    return os.getenv(PREFIX + "ENABLED", "0").strip() == "1"


class ConfigError(ValueError):
    pass


class DeliveryError(Exception):
    """Codigo seguro; retry solo si no se invoco el envio SMTP."""
    def __init__(self, code, *, retry=False, uncertain=False):
        super().__init__(code)
        self.code = code
        self.retry = retry
        self.uncertain = uncertain


def _address(value, key):
    # Un unico buzón, sin nombres visibles, listas ni saltos de linea.
    if not re.fullmatch(r"[^\s@<>,;\x00-\x1f]+@[^\s@<>,;\x00-\x1f]+\.[^\s@<>,;\x00-\x1f]+", value):
        raise ConfigError(key)
    return value


@dataclass(frozen=True)
class SMTPConfig:
    host: str
    port: int
    user: str
    password: str = field(repr=False)
    sender: str
    recipient: str

    @property
    def recipients(self):
        return tuple(self.recipient.split(","))

    timeout: int

    @classmethod
    def from_env(cls):
        def get(key, default=""):
            return os.getenv(PREFIX + key, default).strip()

        if get("PROVIDER", "smtp") != "smtp":
            raise ConfigError("PROVIDER")
        if get("SMTP_SSL", "1") != "1":
            raise ConfigError("SMTP_SSL")
        host = get("SMTP_HOST", "smtp.gmail.com")
        if not re.fullmatch(r"[A-Za-z0-9.-]+", host):
            raise ConfigError("SMTP_HOST")
        try:
            port, timeout = int(get("SMTP_PORT", "465")), int(get("TIMEOUT_SECONDS", "15"))
        except ValueError:
            raise ConfigError("SMTP_PORT/TIMEOUT_SECONDS") from None
        if not 1 <= port <= 65535 or not 1 <= timeout <= 60:
            raise ConfigError("SMTP_PORT/TIMEOUT_SECONDS")
        user = _address(get("SMTP_USER"), "SMTP_USER")
        sender = _address(get("FROM"), "FROM")
        raw = get("TO")
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in os.getenv(PREFIX + "TO", "")):
            raise ConfigError("TO")
        addresses = [_address(part.strip(), "TO") for part in raw.split(",")]
        unique = {}
        for address in addresses:
            unique.setdefault(address.lower(), address)
        recipient = ",".join(unique.values())
        if sender.lower() != user.lower():
            raise ConfigError("FROM")
        password = get("SMTP_PASSWORD")
        if not password:
            raise ConfigError("SMTP_PASSWORD")
        return cls(host, port, user, password, sender, recipient, timeout)


def make_message(config, subject, plain, html, message_id):
    msg = EmailMessage()
    msg["From"] = config.sender
    msg["To"] = ", ".join(config.recipients)
    msg["Subject"] = subject
    msg["Message-ID"] = message_id
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")
    return msg


def send(config, message):
    """Aceptar SMTP no acredita entrega al buzón. No reintentar DATA incierto."""
    smtp = None
    try:
        try:
            smtp = smtplib.SMTP_SSL(config.host, config.port, timeout=config.timeout,
                                    context=ssl.create_default_context())
            smtp.login(config.user, config.password)
        except smtplib.SMTPAuthenticationError:
            raise DeliveryError("SMTP_AUTENTICACION_RECHAZADA") from None
        except ssl.SSLCertVerificationError:
            raise DeliveryError("SMTP_CERTIFICADO_INVALIDO") from None
        except (smtplib.SMTPException, OSError):
            raise DeliveryError("SMTP_CONEXION_NO_DISPONIBLE", retry=True) from None
        try:
            refused = smtp.send_message(message, from_addr=config.sender, to_addrs=list(config.recipients))
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused):
            raise DeliveryError("SMTP_DIRECCION_RECHAZADA") from None
        except (smtplib.SMTPException, OSError):
            raise DeliveryError("SMTP_RESULTADO_INCIERTO", uncertain=True) from None
        if refused:
            if len(refused) < len(config.recipients):
                raise DeliveryError("SMTP_ACEPTACION_PARCIAL", uncertain=True)
            raise DeliveryError("SMTP_DIRECCION_RECHAZADA")
    finally:
        if smtp is not None:
            # No transformar el envio ya aceptado en un fallo por QUIT.
            try:
                smtp.close()
            except (OSError, smtplib.SMTPException):
                pass

