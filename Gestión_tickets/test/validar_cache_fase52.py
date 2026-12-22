"""Diagnóstico de solo lectura. Nunca ejecuta POST ni inicia Chromium.
Necesita httpx para usar las rutas FastAPI locales con la caché deshabilitada.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from dotenv import load_dotenv

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--fase',choices=['registro','antes','despues'],default='registro')
    p.add_argument('--desde',default='2026-12-20')
    p.add_argument('--hasta',default='2026-12-21')
    p.add_argument('--baseline',default='cache_fase52_baseline.json')
    a=p.parse_args()
    load_dotenv('.env.cache.local')
    # Ref local sin caché, no altera la instancia Uvicorn.
    os.environ['CANVIA_CACHE_ENABLED']='0'
    from app.core.cache_coherence import status
    local=status()
    def get(route):
        with urlopen('http://127.0.0.1:8080'+route,timeout=180) as r:
            return json.loads(r.read())
    def metadata():
        data=get('/automatizaciones/coherencia-cache')
        if data['registro_id']!=local['registro_id'] or not data['identidad_configurada'] or not os.getenv('CANVIA_CACHE_REGISTRY_ID'):
            raise RuntimeError('API y registro local no confirmados: verificar identidad configurada')
        if data['marcadores_pendientes'] or not data['cache_habilitada']:
            raise RuntimeError('API con marcadores pendientes o cache deshabilitada')
        return data
    start=metadata()
    print('Registro confirmado:',start['registro_id'],'PID:',start['pid'])
    print('Fuentes:',len(start['generaciones']),'Marcadores:',start['marcadores_pendientes'])
    if a.fase=='registro': return
    from datetime import date
    if date.fromisoformat(a.desde)>date.fromisoformat(a.hasta): p.error('Rango invalido')
    from app.core.cache import dashboard_cache
    from app.core.config import settings
    from app.main import app
    from fastapi.testclient import TestClient
    assert not dashboard_cache.enabled
    client=TestClient(app)
    query={'desde':a.desde,'hasta':a.hasta,'grupo_resolutor':'BASE DE DATOS Y EBS','todos_proyectos':'true'}
    dateq={'desde':a.desde,'hasta':a.hasta}
    routes=[
        ('tickets_ocupabilidad','/tickets-report-times/ocupabilidad/kpis-ocupabilidad',query,True),
        ('tickets_report_times','/tickets-report-times/kpis',query,True),
        ('tickets_manual_updates','/tickets-manual-updates/kpis',query,True),
        ('n1_cedsp','/n1-cedsp/kpis',dateq,True),
        ('change_consolidated','/change-consolidated/horas-mensuales',query,True),
        ('requirement_manual_updates','/requirement-consolidated/actualizaciones-manuales',query,True),
        ('requirement_ocupabilidad','/requirement-consolidated/volumen-mensual-tipos',query,settings.CANVIA_CACHE_PROJECT_CATALOG_LOCAL_COHERENCE),
        ('incident_consolidated','/incident-consolidated/kpis',query,True),
    ]
    baseline=Path(a.baseline)
    prev=json.loads(baseline.read_text(encoding='utf-8')) if a.fase=='despues' else None
    if prev:
        if (prev['pid'],prev['registro_id'],prev['desde'],prev['hasta'])!=(start['pid'],start['registro_id'],a.desde,a.hasta):
            p.error('PID, registro o rango cambió. No se puede comparar la misma cache.')
        for source in ('tickets_report_times','tickets_manual_updates'):
            if start['generaciones'][source]==prev['generaciones'][source]:
                p.error('No se observó cambio de generación '+source)
    results={}
    failed=False
    for module,path,params,expected_cache in routes:
        route=path+'?'+urlencode(params)
        try:
            before=metadata()['modulos'][module]
            first=get(route)
            mid=metadata()['modulos'][module]
            second=get(route)
            after=metadata()['modulos'][module]
            direct=client.get(route);direct.raise_for_status()
            first_hash,second_hash,ref=map(digest,(first,second,direct.json()))
            matches=first_hash==second_hash==ref
            hit=after.get('HIT',0)-mid.get('HIT',0)
            miss=mid.get('MISS',0)-before.get('MISS',0)
            # Con otros clientes concurrentes los contadores no prueban exclusividad.
            ok=matches and (hit>0 if expected_cache else True)
            if prev and expected_cache and module!='incident_consolidated': ok=ok and miss>0
            # Control no dependiente: debe conservar la entrada si no fue desalojada.
            if prev and module=='incident_consolidated': ok=ok and mid.get('HIT',0)>before.get('HIT',0)
            results[module]={'igual_sql':matches,'hit_segundo':hit,'miss_primero':miss,'digest':ref,'ok':ok}
            print(module, 'OK' if ok else 'REVISAR', 'igual SQL:',matches,'MISS primero:',miss,'HIT segundo:',hit)
            failed |= not ok
        except Exception as e:
            print(module, 'ERROR:',type(e).__name__)
            failed=True
    end=metadata()
    if any(start[k]!=end[k] for k in ('pid','registro_id','generaciones')):
        raise RuntimeError('El servidor o los datos cambiaron durante la medición. Repetir en reposo.')
    if a.fase=='antes' and not failed:
        baseline.write_text(json.dumps({**{k:start[k] for k in ('pid','registro_id','generaciones')},'desde':a.desde,'hasta':a.hasta,'resultados':results},indent=2),encoding='utf-8')
        print('Baseline guardada:',baseline)
    if failed: raise SystemExit(1)
    print('VALIDACION CORRECTA')

if __name__=='__main__': main()
