from . import store, report_integrity
from datetime import datetime
import sqlite3
import os

def scheduled_window(t=None):
    """Periodo calendario de la ejecución en Lima; ambos extremos son fechas."""
    t = datetime.now(store.TZ) if t is None else t
    if t.tzinfo is None or t.utcoffset() is None:
        t = t.replace(tzinfo=store.TZ)
    else:
        t = t.astimezone(store.TZ)
    return t, t.replace(day=1).strftime('%d-%m-%Y'), t.strftime('%d-%m-%Y')


def schedule(t=None, *, scheduled_download=None):
    """Encola ejecuciones programadas sin duplicar una misma programación."""

    if not callable(scheduled_download):
        return None

    local, desde, hasta = scheduled_window(t)
    cfg = store.config()

    if not cfg['enabled'] or local.strftime('%H:%M') < cfg['hour']:
        return None

    multiple_daily = (
        os.getenv(
            "CANVIA_AUTOMATIONS_ALLOW_MULTIPLE_DAILY", "0"
        ).strip() == "1"
    )

    schedule_key = local.date().isoformat()

    if multiple_daily:
        schedule_key = (
            f"{schedule_key}|{cfg['hour']}|{cfg['mode']}"
        )

    try:
        return store.enqueue(
            desde,
            hasta,
            cfg['mode'],
            schedule_key
        )
    except sqlite3.IntegrityError:
        return None


def prepare_scheduled_session(open_existing, verify, session_state):
    """Comprueba el perfil sin iniciar un nuevo desafío de autenticación.

    None autoriza la descarga; cualquier resultado detiene el flujo antes del ETL.
    La sesión pendiente se reanuda por los mecanismos existentes del worker.
    """
    open_existing()
    if verify():
        return None
    state = session_state()
    if state in ('AUTENTICACION_REQUERIDA', 'SESION_CERRADA', 'SESION_EXPIRADA'):
        return {'estado': 'AUTENTICACION_REQUERIDA', 'reportes': []}
    return {'estado': 'ERROR', 'reportes': [], 'motivo': state}


def execute(run,download,validate,importer,allow_import=False, *, scheduled_download=None):
    id=run['id']
    scheduled = run.get('schedule_key') is not None
    try:
        if scheduled:
            if not callable(scheduled_download):
                store.state(id, 'REVISION_REQUERIDA', {'error': 'TRANSPORTE_PROGRAMADO_NO_DISPONIBLE'})
                return
            download = scheduled_download
        result=download(run['desde'],run['hasta'])
        if result['estado']!='COMPLETADO':
            auth=result.get('estado') in ('AUTENTICACION_REQUERIDA','SESION_EXPIRADA') or any(r.get('estado') in ('AUTENTICACION_REQUERIDA','SESION_EXPIRADA') for r in result.get('reportes',[]))
            store.state(id,'AUTENTICACION_REQUERIDA' if auth else 'ERROR',{'descarga':result['estado'],'reportes':[{ 'tipo':r.get('tipo'),'estado':r.get('estado'),'codigo':r.get('codigo')} for r in result.get('reportes',[])]}); return
        store.state(id,'VALIDANDO')
        counts = report_integrity.validate_scheduled(run, result) if scheduled else validate(result)
        if run['mode']=='validar': store.state(id,'COMPLETADO',counts); return
        if run['mode'] != 'importar' or not allow_import: store.state(id,'IMPORTACION_BLOQUEADA',counts); return
        if scheduled:
            report_integrity.verify_unchanged(result, counts)
        store.state(id,'IMPORTANDO'); imported=importer(result)
        reportes = []
        for reporte in imported['reportes']:
            item = {'tipo': reporte['tipo'], 'estado': reporte['estado']}
            detalle = reporte.get('resultado')
            if isinstance(detalle, dict):
                for campo in ('filas_excel', 'filas_procesadas', 'filas_staging',
                              'nuevos', 'modificados', 'sin_cambios', 'filas_rechazadas',
                              'tickets_distintos'):
                    if isinstance(detalle.get(campo), int) and (not scheduled or type(detalle[campo]) is int):
                        item[campo] = detalle[campo]
            auditoria = reporte.get('auditoria')
            if isinstance(auditoria, dict):
                estado = auditoria.get('estado')
                if estado in ('CONFIRMADO_SQL', 'NO_VERIFICADO', 'NO_COINCIDE'):
                    item['auditoria'] = {'estado': estado}
                    ident = auditoria.get('id')
                    if type(ident) is int and ident > 0:
                        item['auditoria']['id'] = ident
                    elif estado == 'CONFIRMADO_SQL':
                        item['auditoria']['estado'] = 'NO_VERIFICADO'
                    if isinstance(auditoria.get('verificado_en'), str):
                        item['auditoria']['verificado_en'] = auditoria['verificado_en']
            reportes.append(item)
        status = imported['estado']
        detail = {'validacion':counts,'importacion':reportes}
        if scheduled and status == 'COMPLETADO' and not report_integrity.import_confirmed(reportes, counts):
            status = 'REVISION_REQUERIDA'
            detail['error'] = 'IMPORTACION_NO_RECONCILIADA'
        store.state(id, status, detail)
    except report_integrity.IntegrityError as exc:
        store.state(id,'REVISION_REQUERIDA',{'error':str(exc)})
    except Exception as exc:
        store.state(id,'REVISION_REQUERIDA',{'error':type(exc).__name__})

def validate(result):
    from app.services.ocupabilidad_importacion_service import _archivos_descargados
    from app.etl.tickets_report_times_etl import procesar_tickets_report_times
    from app.etl.tickets_manual_updates_etl import procesar_tickets_manual_updates
    paths=_archivos_descargados(result); counts={}
    for kind,parser in [('proceso',procesar_tickets_report_times),('manual',procesar_tickets_manual_updates)]:
        with paths[kind].open('rb') as f: _,n,_=parser(f)
        counts[kind]=n
    return counts

