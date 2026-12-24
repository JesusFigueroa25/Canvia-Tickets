"""Transporte RFB binario transparente; sin captura de teclado ni credenciales."""
import asyncio
import sqlite3
from contextlib import suppress
from app.automations import remote_access as access
from pathlib import Path
import logging
from app.automations.rfb_auth import (
    authenticate_vnc,
    negotiate_novnc,
)
from starlette.websockets import WebSocketDisconnect
from app.automations.rfb_auth import (
    RFBAuthError,
    authenticate_vnc,
    negotiate_novnc,
)
VNC_PASSWORD_FILE = (
    Path(__file__).resolve().parents[2]
    / ".canvia"
    / "display"
    / "vnc.pass"
)

logger = logging.getLogger(__name__)

async def bridge(websocket):
    digest = None
    writer = None
    accepted = False
    tasks = []
    try:
        origin, host, port, _ = access.configuration()
        if websocket.headers.get("origin") != origin:
            raise access.RemoteDenied("Origen no autorizado")
        with access.bridge_lock():
            try:
                digest = await asyncio.to_thread(access.activate, websocket.cookies.get(access.COOKIE))
                reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=5)
                await asyncio.wait_for(
                    authenticate_vnc(
                        reader,
                        writer,
                        VNC_PASSWORD_FILE,
                    ),
                    timeout=15,
                )
                if not await asyncio.to_thread(access.live, digest):
                    raise access.RemoteDenied("Visor no disponible")
                subprotocol = "binary" if "binary" in websocket.scope.get("subprotocols", []) else None
                await websocket.accept(subprotocol=subprotocol)
                accepted = True
                await asyncio.wait_for(
                    negotiate_novnc(websocket),
                    timeout=15,
                )

                if not await asyncio.to_thread(access.live, digest):
                    raise access.RemoteDenied(
                        "Reserva del navegador no vigente"
                    )

                async def from_client():
                    while True:
                        data = await websocket.receive_bytes()
                        if len(data) > 262144 or not await asyncio.to_thread(access.live, digest):
                            return
                        writer.write(data)
                        await asyncio.wait_for(writer.drain(), timeout=5)

                async def from_vnc():
                    while True:
                        data = await reader.read(65536)
                        if not data or not await asyncio.to_thread(access.live, digest):
                            return
                        await websocket.send_bytes(data)

                async def watch():
                    while await asyncio.to_thread(access.live, digest):
                        await asyncio.sleep(0.5)

                tasks = [asyncio.create_task(f()) for f in (from_client, from_vnc, watch)]
                await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for task in tasks:
                    task.cancel()
                # Impedir nuevas escrituras incluso si el servidor cancela el handler.
                if writer is not None:
                    writer.close()
                    writer.transport.abort()
                try:
                    if tasks:
                        await asyncio.gather(*tasks, return_exceptions=True)
                    if writer is not None:
                        with suppress(OSError, asyncio.TimeoutError):
                            await asyncio.wait_for(writer.wait_closed(), timeout=3)
                finally:
                    if digest:
                        await asyncio.to_thread(access.release, digest)
    except WebSocketDisconnect:
        pass

    except RFBAuthError as exc:
        logger.warning("[VNC] Negociacion rechazada: %s", exc)

    except asyncio.IncompleteReadError:
        logger.warning("[VNC] Conexion interrumpida durante la negociacion")
    except (
        access.RemoteDenied,
        access.RemoteUnavailable,
        access.RemoteConflict,
        OSError,
        RuntimeError,
        sqlite3.Error,
        asyncio.TimeoutError,
        asyncio.IncompleteReadError,
    ):
        pass
    finally:
        with suppress(Exception):
            await websocket.close(code=1000 if accepted else 1008)
