"""Prueba SMTP explicita; no usa SQLite, Chromium, ETL ni SQL Server."""
import argparse
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.integrations.email import email_sender


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--enviar-prueba", action="store_true")
    args = parser.parse_args()
    if not args.enviar_prueba:
        parser.error("Indica --enviar-prueba para autorizar un correo real.")
    email_sender.load_email_environment(ROOT)
    try:
        config = email_sender.SMTPConfig.from_env()
        msg = email_sender.make_message(config, "CANVIA — Prueba de notificaciones",
            "Prueba técnica de conectividad y envío SMTP. No contiene datos de producción.",
            "<h2 style='color:#FF620F'>CANVIA | Prueba de notificaciones</h2><p>Prueba técnica de envío SMTP. No contiene datos de producción.</p>",
            "<" + uuid4().hex + "@canvia-notifications.local>")
        email_sender.send(config, msg)
    except email_sender.ConfigError:
        print("ERROR: CONFIGURACION_EMAIL_INVALIDA")
        return 1
    except email_sender.DeliveryError as exc:
        print("ERROR:", exc.code)
        if exc.code == "SMTP_ACEPTACION_PARCIAL":
            print("Al menos un destinatario fue aceptado. No repetir sin revisar ambos buzones.")
        return 1
    print(f"SMTP_ACEPTADO: {len(config.recipients)} destinatario(s). Verifica todos los buzones.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

