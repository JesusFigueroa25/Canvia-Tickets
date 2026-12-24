"""Negociación RFB autenticada entre FastAPI, x11vnc y noVNC."""

import asyncio
import os
import stat
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, modes

try:
    from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
except ImportError:
    from cryptography.hazmat.primitives.ciphers.algorithms import TripleDES


RFB_VERSION = b"RFB 003.008\n"
SECURITY_NONE = 1
SECURITY_VNC = 2
TIMEOUT = 5

# Clave fija definida por el formato clásico de archivos VNC.
# No corresponde a una contraseña del usuario.
VNC_FILE_KEY = bytes([
    23, 82, 107, 6, 35, 78, 88, 7
])


class RFBAuthError(RuntimeError):
    """Error controlado durante la negociación RFB."""


def _reverse_bits(value: int) -> int:
    return int(f"{value:08b}"[::-1], 2)


def _des_key(key: bytes) -> bytes:
    return key * 3


def _load_vnc_password(path: Path) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)

    fd = os.open(path, flags)

    with os.fdopen(fd, "rb") as file:
        info = os.fstat(file.fileno())

        if not stat.S_ISREG(info.st_mode):
            raise RFBAuthError("Archivo VNC invalido")

        if info.st_mode & 0o077:
            raise RFBAuthError("Permisos VNC inseguros")

        encrypted = file.read(9)

    if len(encrypted) != 8:
        raise RFBAuthError("Formato VNC invalido")

    reversed_file_key = bytes(
        _reverse_bits(value) for value in VNC_FILE_KEY
    )

    cipher = Cipher(
        TripleDES(_des_key(reversed_file_key)),
        modes.ECB(),
    )

    decryptor = cipher.decryptor()

    return (
        decryptor.update(encrypted)
        + decryptor.finalize()
    )


def _challenge_response(
    password: bytes,
    challenge: bytes,
) -> bytes:

    if len(challenge) != 16:
        raise RFBAuthError("Desafio RFB invalido")

    key = password[:8].ljust(8, b"\x00")

    reversed_key = bytes(
        _reverse_bits(value) for value in key
    )

    cipher = Cipher(
        TripleDES(_des_key(reversed_key)),
        modes.ECB(),
    )

    encryptor = cipher.encryptor()

    return (
        encryptor.update(challenge)
        + encryptor.finalize()
    )


async def _read(reader, size: int) -> bytes:
    return await asyncio.wait_for(
        reader.readexactly(size),
        timeout=TIMEOUT,
    )


async def _write(writer, data: bytes):
    writer.write(data)

    await asyncio.wait_for(
        writer.drain(),
        timeout=TIMEOUT,
    )


async def authenticate_vnc(
    reader,
    writer,
    password_file: Path,
):
    """Autentica FastAPI frente a x11vnc mediante RFB 3.8."""

    version = await _read(reader, 12)

    if version != RFB_VERSION:
        raise RFBAuthError("Version RFB no soportada")

    await _write(writer, RFB_VERSION)

    count = (await _read(reader, 1))[0]

    if count == 0:
        raise RFBAuthError("Servidor VNC rechazo conexion")

    security_types = await _read(reader, count)

    if SECURITY_VNC not in security_types:
        raise RFBAuthError(
            "Autenticacion VNC no disponible"
        )

    await _write(writer, bytes([SECURITY_VNC]))

    challenge = await _read(reader, 16)

    password = _load_vnc_password(password_file)

    try:
        response = _challenge_response(
            password,
            challenge,
        )

        await _write(writer, response)

    finally:
        del password

    result = await _read(reader, 4)

    if result != b"\x00\x00\x00\x00":
        raise RFBAuthError(
            "Autenticacion VNC rechazada"
        )


async def negotiate_novnc(websocket):
    """Negocia RFB 3.8 con un visor previamente autorizado."""

    await websocket.send_bytes(RFB_VERSION)

    version = await asyncio.wait_for(
        websocket.receive_bytes(),
        timeout=TIMEOUT,
    )

    if version != RFB_VERSION:
        raise RFBAuthError(
            "Version del visor no soportada"
        )

    # Un único mecanismo de seguridad ofrecido al visor.
    # La autenticación real ya fue realizada por FastAPI.
    await websocket.send_bytes(
        bytes([1, SECURITY_NONE])
    )

    selected = await asyncio.wait_for(
        websocket.receive_bytes(),
        timeout=TIMEOUT,
    )

    if selected != bytes([SECURITY_NONE]):
        raise RFBAuthError(
            "Negociacion del visor invalida"
        )

    await websocket.send_bytes(
        b"\x00\x00\x00\x00"
    )