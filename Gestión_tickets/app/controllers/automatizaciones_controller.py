import sqlite3
from fastapi import APIRouter, HTTPException
from app.schemas.automatizaciones_schema import Config, Run
from app.services import automatizaciones_service as service

router = APIRouter(prefix='/automatizaciones', tags=['Automatizaciones'])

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
