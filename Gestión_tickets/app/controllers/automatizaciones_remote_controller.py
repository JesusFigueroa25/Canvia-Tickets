import sqlite3
from fastapi import APIRouter, Depends, HTTPException, Request, Response, WebSocket
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.automations import remote_access as access
from app.schemas.automatizaciones_remote_schema import EstadoNavegador
from app.services.automatizaciones_remote_service import bridge

router = APIRouter(prefix="/automatizaciones/navegador", tags=["Navegador remoto"])
bearer = HTTPBearer(auto_error=False)


def _error(exc):
    if isinstance(exc, access.RemoteDenied):
        return HTTPException(403, str(exc))
    if isinstance(exc, access.RemoteConflict):
        return HTTPException(409, str(exc))
    return HTTPException(503, "Visor remoto no disponible o no configurado")


def operator(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not credentials:
        raise HTTPException(401, "Autorizacion requerida")
    try:
        return access.authorize(credentials.credentials)
    except (access.RemoteDenied, access.RemoteUnavailable) as exc:
        raise _error(exc) from None


def protect_when_enabled(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    """No cambia el login ni el contrato de Windows; activo solo con el visor habilitado."""
    if access.enabled():
        return operator(credentials)


def origin_check(request: Request):
    try:
        origin, *_ = access.configuration()
        if request.headers.get("origin") != origin:
            raise access.RemoteDenied("Origen no autorizado")
    except (access.RemoteDenied, access.RemoteUnavailable) as exc:
        raise _error(exc) from None


@router.get("/estado", response_model=EstadoNavegador)
def estado(response: Response, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    response.headers["Cache-Control"] = "no-store"
    if access.enabled():
        operator(credentials)
    try:
        return access.state()
    except (access.RemoteUnavailable, sqlite3.Error, OSError) as exc:
        raise _error(exc) from None


@router.post("/conectar", status_code=201, dependencies=[Depends(origin_check)])
def conectar(response: Response, actor=Depends(operator)):
    try:
        ticket = access.reserve(actor)
        _, _, _, path = access.configuration()
        response.set_cookie(access.COOKIE, ticket, max_age=access.TICKET_SECONDS,
                            secure=True, httponly=True, samesite="strict", path=path)
        response.headers["Cache-Control"] = "no-store"
        return {"estado": "RESERVADO", "vence_en_segundos": access.TICKET_SECONDS}
    except (access.RemoteUnavailable, access.RemoteConflict, access.RemoteDenied, sqlite3.Error, OSError) as exc:
        raise _error(exc) from None


@router.post("/desconectar", dependencies=[Depends(origin_check)])
def desconectar(response: Response, actor=Depends(operator)):
    try:
        access.disconnect(actor)
        _, _, _, path = access.configuration()
        response.delete_cookie(access.COOKIE, path=path, secure=True, httponly=True, samesite="strict")
        response.headers["Cache-Control"] = "no-store"
        return {"estado": "DESCONEXION_SOLICITADA"}
    except (access.RemoteUnavailable, access.RemoteDenied, sqlite3.Error, OSError) as exc:
        raise _error(exc) from None


@router.websocket("/ws")
async def websocket_viewer(websocket: WebSocket):
    await bridge(websocket)
