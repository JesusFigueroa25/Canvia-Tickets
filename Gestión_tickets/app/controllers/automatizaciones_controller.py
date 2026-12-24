import sqlite3
from contextlib import asynccontextmanager
from fastapi import APIRouter, HTTPException, Depends
from app.controllers.automatizaciones_remote_controller import protect_when_enabled
from app.schemas.automatizaciones_schema import AccionSesion, Config, Run
from app.automations.runtime import CommandConflict
from app.services import automatizaciones_service as service

@asynccontextmanager
async def lifespan(_app):
    # Incluido en app.main; no requiere otro Uvicorn ni una tercera terminal.
    from app.automations.supervisor import start_background
    start_background()
    yield


router = APIRouter(prefix='/automatizaciones', tags=['Automatizaciones'], lifespan=lifespan, dependencies=[Depends(protect_when_enabled)])


@router.get('/config')
def get_config():
    return service.obtener_config()

@router.put('/config')
def set_config(body: Config):
    try:
        return service.guardar_config(body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

@router.get('/historial')
def history():
    return service.historial()

@router.post('/ejecutar', status_code=202)
def run(body: Run):
    try:
        return service.ejecutar(body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except service.EjecucionActiva as exc:
        raise HTTPException(409, str(exc)) from exc



@router.get('/coherencia-cache')
def coherencia_cache():
    try:
        return service.coherencia_cache()
    except (OSError, RuntimeError, sqlite3.Error) as exc:
        raise HTTPException(503, "Registro de coherencia no disponible") from exc




@router.get('/estado')
def estado_worker():
    try:
        return service.estado_worker()
    except (OSError, RuntimeError, sqlite3.Error) as exc:
        raise HTTPException(503, "Estado del worker no disponible") from exc


@router.post('/sesion', status_code=202)
def accion_sesion(body: AccionSesion):
    try:
        return service.solicitar_accion_sesion(body.accion)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except CommandConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except (OSError, RuntimeError, sqlite3.Error) as exc:
        raise HTTPException(503, "No se pudo registrar la accion") from exc


