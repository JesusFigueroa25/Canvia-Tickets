import re
import os
import sqlite3
from datetime import datetime
from app.repositories import automatizaciones_repository as repo

class EjecucionActiva(Exception):
    pass

def obtener_config():
    return repo.obtener_config()

def guardar_config(body):
    if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', body.hour):
        raise ValueError('Hora invalida')
    if body.mode == 'importar' and os.getenv('CANVIA_AUTOMATIONS_ALLOW_IMPORT', '0') != '1':
        raise ValueError('Importacion real deshabilitada; habilitar CANVIA_AUTOMATIONS_ALLOW_IMPORT=1')
    if body.mode not in ('validar', 'importar'):
        raise ValueError('Modo invalido')
    return repo.guardar_config(body.enabled, body.hour, body.mode)

def historial():
    return repo.historial()

def ejecutar(body):
    if body.mode == 'importar' and os.getenv('CANVIA_AUTOMATIONS_ALLOW_IMPORT', '0') != '1':
        raise ValueError('Importacion real deshabilitada; habilitar CANVIA_AUTOMATIONS_ALLOW_IMPORT=1')
    if body.mode not in ('validar', 'importar'):
        raise ValueError('Modo invalido')
    try:
        if not all(re.fullmatch(r'\d{2}-\d{2}-\d{4}', x) for x in (body.desde, body.hasta)) or datetime.strptime(body.desde, '%d-%m-%Y') >= datetime.strptime(body.hasta, '%d-%m-%Y'):
            raise ValueError()
    except ValueError:
        raise ValueError('Rango invalido') from None
    try:
        return {'id': repo.encolar(body.desde, body.hasta, body.mode), 'estado': 'PENDIENTE'}
    except sqlite3.IntegrityError as exc:
        raise EjecucionActiva('Existe una ejecucion activa') from exc




def coherencia_cache():
    """Diagnóstico de solo lectura de la RAM de esta instancia, sin rutas ni secretos."""
    from app.core.cache import dashboard_cache
    from app.core.cache_coherence import status
    estado = status()
    return {
        "pid": os.getpid(),
        "registro_id": estado["registro_id"],
        "identidad_configurada": bool(os.getenv("CANVIA_CACHE_REGISTRY_ID", "").strip()),
        "generaciones": estado["generaciones"],
        "marcadores_pendientes": len(estado["marcadores_pendientes"]),
        "cache_habilitada": dashboard_cache.enabled,
        "modulos": {m: dashboard_cache.stats_for_namespace(m) for m in sorted(dashboard_cache.modules)},
    }



def estado_worker():
    from app.automations import supervisor
    return supervisor.status()


def solicitar_accion_sesion(accion):
    from app.automations import runtime, supervisor
    if accion == "login" and runtime.ui_enabled() and supervisor.enabled():
        if runtime.status()["worker"] != "ACTIVO":
            supervisor.ensure_worker()
    return repo.solicitar_accion_sesion(accion)

