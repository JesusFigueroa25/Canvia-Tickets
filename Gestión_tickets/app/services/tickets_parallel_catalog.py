"""Catalogo local y cerrado de especialistas vigentes para Tickets en Paralelo.

No consulta la tabla de usuarios, no depende del frontend y nunca utiliza
comparacion difusa de personas. Se relee en cada consulta para que cambios
controlados del JSON no dependan de la vigencia de la cache SQL.
"""
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
from typing import Final, Mapping
from types import MappingProxyType

from app.services.tickets_parallel_engine import ownership_name_key

CATALOGO_PATH: Final[Path] = (
    Path(__file__).resolve().parent.parent / "data" / "catalogo_resolutores.json"
)
_MAX_BYTES = 512 * 1024
_MAX_USUARIOS = 5000
_MAX_ALIAS = 30
_CAMPOS_USUARIO = frozenset({
    "usuario_id", "nombre_catalogo", "estado", "aliases_report_times"
})


@dataclass(frozen=True, slots=True)
class IdentidadResolutor:
    usuario_id: int
    nombre_catalogo: str


@dataclass(frozen=True, slots=True)
class CatalogoVigentes:
    claves_activas: frozenset[str]
    total_usuarios: int
    total_activos: int
    total_inactivos: int
    version: int
    huella: str

    identidades_activas: Mapping[str, IdentidadResolutor] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def identificar(self, resolutor: str | None) -> IdentidadResolutor | None:
        """Identidad activa exacta; no usar nombres parciales como identidad."""
        return self.identidades_activas.get(ownership_name_key(resolutor))

    def esta_vigente(self, resolutor: str | None) -> bool:
        clave = ownership_name_key(resolutor)
        return bool(clave) and clave in self.claves_activas


def cargar_catalogo_vigentes(archivo: Path | None = None) -> CatalogoVigentes:
    """Carga y valida toda la identidad nominal; configuraciones fallidas no abren datos.

    Se rechazan nombres/alias ambiguos incluso si un usuario esta inactivo:
    una identidad no puede estar simultaneamente activa e inactiva.
    """
    ruta = CATALOGO_PATH if archivo is None else Path(archivo)
    try:
        contenido = ruta.read_bytes()
    except OSError as exc:
        raise RuntimeError("No se puede leer el catalogo de resolutores vigentes.") from exc
    if not contenido or len(contenido) > _MAX_BYTES:
        raise RuntimeError("El catalogo de resolutores esta vacio o supera su limite.")

    try:
        datos = json.loads(contenido.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("El catalogo de resolutores no contiene JSON valido.") from exc

    if type(datos) is not dict or type(datos.get("version")) is not int or datos["version"] != 1:
        raise RuntimeError("Version del catalogo de resolutores no admitida.")
    usuarios = datos.get("usuarios")
    if type(usuarios) is not list or not 1 <= len(usuarios) <= _MAX_USUARIOS:
        raise RuntimeError("El catalogo de resolutores no contiene una lista valida.")

    ids = set()
    propietarios: dict[str, int] = {}
    activos: set[str] = set()
    identidades: dict[str, IdentidadResolutor] = {}
    n_activos = 0
    n_inactivos = 0

    for fila in usuarios:
        if type(fila) is not dict or not _CAMPOS_USUARIO.issubset(fila) or set(fila) != _CAMPOS_USUARIO:
            raise RuntimeError("El catalogo contiene campos de usuario faltantes o no autorizados.")
        identificador = fila["usuario_id"]
        nombre = fila["nombre_catalogo"]
        estado = fila["estado"]
        alias = fila["aliases_report_times"]
        if type(identificador) is not int or identificador <= 0 or identificador in ids:
            raise RuntimeError("El catalogo contiene identificadores de usuario invalidos o duplicados.")
        ids.add(identificador)
        if type(nombre) is not str or not nombre.strip() or len(nombre) > 300:
            raise RuntimeError("El catalogo contiene nombres de usuario invalidos.")
        if estado not in ("A", "I") or type(estado) is not str:
            raise RuntimeError("El catalogo contiene un estado distinto de A/I.")
        if type(alias) is not list or len(alias) > _MAX_ALIAS:
            raise RuntimeError("El catalogo contiene una lista de alias invalida.")

        claves_usuario = set()
        for variante in [nombre, *alias]:
            if type(variante) is not str or not variante.strip() or len(variante) > 300:
                raise RuntimeError("El catalogo contiene un alias invalido.")
            clave = ownership_name_key(variante)
            if not clave:
                raise RuntimeError("El catalogo contiene un nombre o alias no normalizable.")
            anterior = propietarios.get(clave)
            if anterior is not None and anterior != identificador:
                raise RuntimeError("El catalogo contiene alias ambiguos entre usuarios.")
            propietarios[clave] = identificador
            claves_usuario.add(clave)

        if estado == "A":
            n_activos += 1
            activos.update(claves_usuario)
            identidad = IdentidadResolutor(identificador, nombre.strip())
            for clave in claves_usuario:
                identidades[clave] = identidad
        else:
            n_inactivos += 1

    if not n_activos:
        raise RuntimeError("No hay usuarios vigentes en el catalogo.")
    return CatalogoVigentes(
        claves_activas=frozenset(activos),
        total_usuarios=len(usuarios),
        total_activos=n_activos,
        total_inactivos=n_inactivos,
        version=datos["version"],
        huella=sha256(contenido).hexdigest()[:12],
        identidades_activas=MappingProxyType(identidades),
    )

