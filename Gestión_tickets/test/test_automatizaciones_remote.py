"""Fase 8.3: SQLite temporal, identidad sintetica, VNC simulado. No abre Chromium."""
import asyncio
import os
import tempfile
import time
import unittest
from unittest.mock import patch
from contextlib import contextmanager

from app.automations import store, runtime, remote_access as r
from app.controllers.automatizaciones_remote_controller import router, operator
from fastapi import FastAPI
from fastapi.testclient import TestClient

ORIGIN = "https://canvia.example.test"


class RemoteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {
            "CANVIA_AUTOMATIONS_DB": tmp.name + "/test.sqlite3",
            "CANVIA_AUTOMATIONS_REMOTE_BROWSER_ENABLED": "1",
            "CANVIA_AUTOMATIONS_SCHEDULED_CHROMIUM": "0",
            "CANVIA_AUTOMATIONS_REMOTE_ORIGIN": ORIGIN,
            "CANVIA_AUTOMATIONS_REMOTE_OPERATORS": "op@example.test,other@example.test",
            "CANVIA_AUTOMATIONS_REMOTE_VNC_HOST": "127.0.0.1",
            "CANVIA_AUTOMATIONS_REMOTE_VNC_PORT": "5999",
            "CANVIA_AUTOMATIONS_REMOTE_COOKIE_PATH": "/",
            "CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS": "1",
        })
        env.start()
        self.addCleanup(env.stop)
        # Forzar el comportamiento Linux sin alterar os.name ni pathlib en Windows.
        real_config = r.configuration
        def config():
            if not r.enabled():
                raise r.RemoteUnavailable("deshabilitado")
            if os.name == "nt":
                # El transporte solo se despliega en Linux. Pruebas de lease son portables.
                return ORIGIN, "127.0.0.1", 5999, "/"
            return real_config()
        self.config_patch = patch.object(r, "configuration", side_effect=config)
        self.config_patch.start()
        self.addCleanup(self.config_patch.stop)
        store.init()
        runtime.init()
        r.init()
        self.op = r.Operator("op@example.test", time.time()+3600)
        self.other = r.Operator("other@example.test", time.time()+3600)
        self.publisher = runtime.Publisher(True)
        self.publisher.__enter__()
        self.addCleanup(self.publisher.__exit__, None,None,None)
        self.publisher.publish("AUTENTICANDO", busy="AUTENTICANDO")
        r.browser_state(self.publisher.instance, "gen", "SSO")

    def test_disabled(self):
        with patch.dict(os.environ, {"CANVIA_AUTOMATIONS_REMOTE_BROWSER_ENABLED":"0"}):
            self.assertEqual(r.state()["estado"], "DESHABILITADO")
            with self.assertRaises(r.RemoteUnavailable):
                r.reserve(self.op)

    def test_browser_not_started(self):
        r.browser_state(self.publisher.instance, "gen", "PREPARING")
        self.assertFalse(r.state()["puede_abrir"])
        with self.assertRaises(r.RemoteConflict):
            r.reserve(self.op)

    def test_single_operator_and_single_use(self):
        ticket = r.reserve(self.op)
        with self.assertRaises(r.RemoteConflict):
            r.reserve(self.other)
        with r.bridge_lock():
            digest = r.activate(ticket)
            self.assertTrue(r.live(digest))
            with self.assertRaises(r.RemoteDenied):
                r.activate(ticket)
            with self.assertRaises(r.RemoteConflict):
                r.reserve(self.other)
            r.release(digest)
        self.assertFalse(r.blocked())

    def test_reservation_blocks_job_and_command(self):
        r.reserve(self.op)
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            store.enqueue("01-12-2026","02-12-2026","validar")
        self.assertIsNone(store.claim())
        with self.assertRaises(runtime.CommandConflict):
            runtime.request("logout")
        r.disconnect(self.op)
        self.assertFalse(r.blocked())

    def test_revoke_keeps_block_until_tcp_done(self):
        ticket = r.reserve(self.op)
        with r.bridge_lock():
            digest = r.activate(ticket)
            r.disconnect(self.op)
            self.assertFalse(r.live(digest))
            self.assertTrue(r.blocked())
            r.release(digest)
        self.assertFalse(r.blocked())

    def test_other_operator_cannot_disconnect(self):
        r.reserve(self.op)
        with self.assertRaises(r.RemoteDenied):
            r.disconnect(self.other)

    def test_browser_replacement_revokes(self):
        ticket = r.reserve(self.op)
        with r.bridge_lock():
            digest = r.activate(ticket)
            r.browser_state(self.publisher.instance,"gen2","PREPARING")
            self.assertFalse(r.live(digest))
            self.assertTrue(r.blocked())
            r.release(digest)

    def test_auth_expiry_limits_connection(self):
        ticket = r.reserve(r.Operator(self.op.subject,time.time()+2))
        with r.bridge_lock():
            digest = r.activate(ticket)
            with store.db() as c:
                row = c.execute("SELECT auth_expires,expires FROM automation_remote_lease_v1").fetchone()
                self.assertLessEqual(row["expires"],row["auth_expires"])
            r.release(digest)

    def test_stale_worker_denied(self):
        with store.db() as c:
            c.execute("UPDATE automation_worker_v1 SET session='DETENIDO'")
        with self.assertRaises(r.RemoteConflict):
            r.reserve(self.op)

    def test_active_job_denied(self):
        store.enqueue("01-12-2026","02-12-2026","validar")
        store.claim()
        with self.assertRaises(r.RemoteConflict):
            r.reserve(self.op)

    def test_abandoned_gateway_recovered(self):
        ticket = r.reserve(self.op)
        with r.bridge_lock():
            r.activate(ticket)
        self.assertTrue(r.blocked())
        self.assertTrue(r.state()["puede_abrir"])
        self.assertFalse(r.blocked())

    def test_idle_ready_allows_reopening(self):
        self.publisher.publish("ACCESO_VERIFICADO",verified=True)
        r.browser_state(self.publisher.instance,"gen","READY")
        self.assertTrue(r.state()["puede_abrir"])

    def test_stale_sso_phase_after_verification_denied(self):
        self.publisher.publish("ACCESO_VERIFICADO", verified=True)
        self.assertFalse(r.state()["puede_abrir"])

    @unittest.skipIf(os.name == "nt", "Configuracion remota solo Linux")
    def test_scheduled_chromium_not_enabled_with_remote(self):
        with patch.dict(os.environ, {"CANVIA_AUTOMATIONS_SCHEDULED_CHROMIUM": "1"}):
            with self.assertRaises(r.RemoteUnavailable):
                r.configuration()

    def test_http_cookie_and_origin(self):
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[operator] = lambda: self.op
        with TestClient(app,base_url=ORIGIN) as client:
            self.assertEqual(client.post("/automatizaciones/navegador/conectar").status_code,403)
            result = client.post("/automatizaciones/navegador/conectar",headers={"Origin":ORIGIN})
            self.assertEqual(result.status_code,201)
            self.assertIn("HttpOnly",result.headers["set-cookie"])
            self.assertIn("Secure",result.headers["set-cookie"])
            self.assertNotIn("ticket",result.json())
            self.assertEqual(client.post("/automatizaciones/navegador/desconectar",headers={"Origin":ORIGIN}).status_code,200)

    def test_missing_authorization(self):
        app = FastAPI()
        app.include_router(router)
        with TestClient(app,base_url=ORIGIN) as client:
            self.assertEqual(client.post("/automatizaciones/navegador/conectar",headers={"Origin":ORIGIN}).status_code,401)

    def test_real_jwt_if_dependency_available(self):
        try:
            from jose import jwt
        except ImportError:
            self.skipTest("python-jose no instalado en el entorno de pruebas")
        from app.core.config import settings
        with patch.object(settings,"JWT_SECRET_KEY","x"*40):
            token=jwt.encode({"sub": self.op.subject,"exp":int(time.time()+60)}, "x"*40, algorithm="HS256")
            self.assertEqual(r.authorize(token).subject,self.op.subject)
            with self.assertRaises(r.RemoteDenied):
                r.authorize(jwt.encode({"sub":"unknown@example.test","exp":int(time.time()+60)}, "x"*40, algorithm="HS256"))
            with self.assertRaises(r.RemoteDenied):
                r.authorize(jwt.encode({"sub":self.op.subject,"exp":int(time.time()+60)}, "y"*40, algorithm="HS256"))


    def test_bridge_fake_vnc_binary_roundtrip(self):
        from app.services.automatizaciones_remote_service import bridge
        from app.automations import rfb_auth

        async def exercise():
            received = asyncio.Event()
            delivered = asyncio.Event()

            version = b"RFB 003.008\n"

            # Credenciales exclusivamente sinteticas para pruebas.
            password = b"SomeData"
            challenge = bytes(range(16))

            expected_response = bytes.fromhex(
                "7e211d1145e429fc7f06870976a4c467"
            )

            async def server(reader, writer):
                try:
                    # Version RFB
                    writer.write(version)
                    await writer.drain()

                    self.assertEqual(
                        await reader.readexactly(12),
                        version,
                    )

                    # Ofrecer autenticacion VNC
                    writer.write(b"\x01\x02")
                    await writer.drain()

                    self.assertEqual(
                        await reader.readexactly(1),
                        b"\x02",
                    )

                    # Desafio de autenticacion
                    writer.write(challenge)
                    await writer.drain()

                    response = await reader.readexactly(16)

                    self.assertEqual(
                        response,
                        expected_response,
                    )

                    # Autenticacion exitosa
                    writer.write(b"\x00\x00\x00\x00")
                    await writer.drain()

                    # Verificar transporte posterior
                    self.assertEqual(
                        await reader.readexactly(4),
                        b"PING",
                    )

                    received.set()

                    writer.write(b"PONG")
                    await writer.drain()

                    await asyncio.wait_for(
                        delivered.wait(),
                        timeout=3,
                    )

                finally:
                    writer.close()
                    await writer.wait_closed()

            srv = await asyncio.start_server(
                server,
                "127.0.0.1",
                0,
            )

            port = srv.sockets[0].getsockname()[1]

            try:
                with (
                    patch.object(
                        r,
                        "configuration",
                        return_value=(
                            ORIGIN,
                            "127.0.0.1",
                            port,
                            "/",
                        ),
                    ),
                    patch.object(
                        rfb_auth,
                        "_load_vnc_password",
                        return_value=password,
                    ),
                ):
                    ticket = r.reserve(self.op)

                    class WS:
                        headers = {"origin": ORIGIN}
                        cookies = {r.COOKIE: ticket}
                        scope = {"subprotocols": ["binary"]}

                        def __init__(self):
                            self.accepted = False
                            self.sent = []
                            self.incoming = asyncio.Queue()
                            self.code = None

                        async def accept(
                            self,
                            subprotocol=None,
                        ):
                            self.accepted = True

                        async def receive_bytes(self):
                            return await self.incoming.get()

                        async def send_bytes(self, data):
                            self.sent.append(data)

                            if data == version:
                                await self.incoming.put(version)

                            elif data == b"\x01\x01":
                                await self.incoming.put(b"\x01")

                            elif data == b"\x00\x00\x00\x00":
                                await self.incoming.put(b"PING")

                            elif data == b"PONG":
                                delivered.set()

                        async def close(self, code=1000):
                            self.code = code

                    ws = WS()

                    await asyncio.wait_for(
                        bridge(ws),
                        timeout=10,
                    )

                    self.assertTrue(ws.accepted)
                    self.assertTrue(received.is_set())
                    self.assertTrue(delivered.is_set())

                    self.assertEqual(
                        ws.sent,
                        [
                            version,
                            b"\x01\x01",
                            b"\x00\x00\x00\x00",
                            b"PONG",
                        ],
                    )

                    self.assertEqual(ws.code, 1000)
                    self.assertFalse(r.blocked())

            finally:
                srv.close()
                await srv.wait_closed()

        asyncio.run(exercise())


if __name__=="__main__":
    unittest.main()
