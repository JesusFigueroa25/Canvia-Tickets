from . import store
from datetime import datetime,timedelta
import sqlite3

def schedule(t=None):
    t=t or datetime.now(store.TZ); cfg=store.config()
    if not cfg['enabled'] or t.strftime('%H:%M')<cfg['hour']: return
    # Previous complete day, including month rollover. One scheduled run per day.
    try: store.enqueue((t-timedelta(days=1)).strftime('%d-%m-%Y'),t.strftime('%d-%m-%Y'),cfg['mode'],t.date().isoformat())
    except sqlite3.IntegrityError: pass

def execute(run,download,validate,importer,allow_import=False):
    id=run['id']
    try:
        result=download(run['desde'],run['hasta'])
        if result['estado']!='COMPLETADO':
            auth=result.get('estado') in ('AUTENTICACION_REQUERIDA','SESION_EXPIRADA') or any(r.get('estado') in ('AUTENTICACION_REQUERIDA','SESION_EXPIRADA') for r in result.get('reportes',[]))
            store.state(id,'AUTENTICACION_REQUERIDA' if auth else 'ERROR',{'descarga':result['estado'],'reportes':[{ 'tipo':r.get('tipo'),'estado':r.get('estado'),'codigo':r.get('codigo')} for r in result.get('reportes',[])]}); return
        store.state(id,'VALIDANDO'); counts=validate(result)
        if run['mode']=='validar': store.state(id,'COMPLETADO',counts); return
        if run['mode'] != 'importar' or not allow_import: store.state(id,'IMPORTACION_BLOQUEADA',counts); return
        store.state(id,'IMPORTANDO'); imported=importer(result)
        reportes = []
        for reporte in imported['reportes']:
            item = {'tipo': reporte['tipo'], 'estado': reporte['estado']}
            detalle = reporte.get('resultado')
            if isinstance(detalle, dict):
                for campo in ('filas_excel', 'filas_procesadas', 'filas_staging',
                              'nuevos', 'modificados', 'sin_cambios', 'filas_rechazadas',
                              'tickets_distintos'):
                    if isinstance(detalle.get(campo), int):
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
        store.state(id,imported['estado'],{'validacion':counts,'importacion':reportes})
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


