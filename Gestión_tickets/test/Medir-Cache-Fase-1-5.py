"""Benchmark GET local, sin guardar contenido de tickets ni JWT."""
import argparse
import json
from datetime import date
from getpass import getpass
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

# Contratos de los controladores vigentes.
SPECS = {'daily_report': [('/filters', {}, True), ('/resumen', {}, True), ('/kpis', {}, True), ('/diario', {}, True), ('/proyectos', {}, True), ('/top-proyectos', {}, True)], 'home': [('/resumen', {}, True)], 'requirement_categorization_audit': [('/groups/{group_id}/summary', {}, True), ('/groups/{group_id}/resolvers', {}, True), ('/groups/{group_id}/monthly-stats', {}, True), ('/groups/{group_id}/resolution-reasons', {}, True), ('/groups/{group_id}/runs', {}, False), ('/groups/{group_id}/filter-options', {}, False), ('/groups/{group_id}/tickets', {'page': 1, 'page_size': 25}, False)]}
ROUTES = {m: [(r,p) for r,p,cache in spec if cache] for m,spec in SPECS.items()}
CONTROLS = {m: [(r,p) for r,p,cache in spec if not cache] for m,spec in SPECS.items()}
PREFIXES = {'daily_report': 'daily-report', 'home': 'home', 'requirement_categorization_audit': 'requirement-categorization-audit'}

def fingerprint(body):
    return sha256(json.dumps(body,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def p95(values):
    return sorted(values)[ceil(.95*len(values))-1]

def valid(s):
    return s.get('status')==200 and bool(s.get('sha256'))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--module', choices=ROUTES, required=True)
    p.add_argument('--desde', type=date.fromisoformat, required=True)
    p.add_argument('--hasta', type=date.fromisoformat, required=True)
    p.add_argument('--grupo', default='BASE DE DATOS Y EBS')
    p.add_argument('--base-url', default='http://127.0.0.1:8080')
    p.add_argument('--rounds', type=int, default=6)
    p.add_argument('--timeout', type=int, default=300)
    p.add_argument('--group-id', type=int, help='ID existente de agrupacion de auditoria')
    p.add_argument('--proyecto')
    p.add_argument('--mes', help='Filtro de auditoria YYYY-MM')
    p.add_argument('--resultado', choices=['CORRECT','INCORRECT'])
    p.add_argument('--motivo-resolucion', choices=['Atribuible a Cliente','Atribuible a Canvia'])
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--compare', type=Path)
    p.add_argument('--include-control', action='store_true', help='Incluye los endpoints de detalle sin cache')
    p.add_argument('--ask-token', action='store_true')
    a=p.parse_args()
    if a.desde>a.hasta or a.hasta==date.max or a.rounds<2 or a.timeout<=0: p.error('Rango, rondas o timeout invalidos')
    u=urlsplit(a.base_url)
    if u.scheme not in ('http','https') or u.hostname not in ('127.0.0.1','localhost','::1') or u.username or u.password or u.query or u.fragment or u.path not in ('','/'):
        p.error('Solo backend local o tunel local autorizado')
    if a.output.exists():p.error('La salida ya existe; elija otra ruta')
    is_audit=a.module=='requirement_categorization_audit'
    if is_audit and (a.group_id is None or a.group_id<1):p.error('Indique --group-id de una agrupacion existente')
    if not is_audit and any(v is not None for v in (a.group_id,a.mes,a.resultado,a.motivo_resolucion)):p.error('Filtros exclusivos de auditoria')
    if a.mes:
        try: date.fromisoformat(a.mes+'-01')
        except ValueError: p.error('Mes invalido: YYYY-MM')
    if a.module=='home' and a.proyecto is not None:p.error('Home no admite filtro proyecto')
    routes=ROUTES[a.module]+(CONTROLS[a.module] if a.include_control else [])
    # Las rutas de grupo no se adivinan; la medicion no crea ejecuciones.
    if is_audit:routes=[(r.format(group_id=a.group_id),extra) for r,extra in routes]
    filters={'desde':a.desde.isoformat(),'hasta':a.hasta.isoformat(),'grupo_resolutor':a.grupo}
    if a.proyecto is not None:filters['proyecto']=a.proyecto
    if is_audit:
        for key in ('mes','resultado','motivo_resolucion'):
            if getattr(a,key) is not None:filters[key]=getattr(a,key)
    if a.module=='home':filters={}
    control_routes={r.format(group_id=a.group_id) for r,_ in CONTROLS[a.module]}
    meta={'module':a.module,'filters':filters,'rounds':a.rounds,'routes':dict(routes)}
    before=None
    if a.compare:
        before=json.loads(a.compare.read_text(encoding='utf-8'))
        if before.get('meta')!=meta:p.error('Comparacion invalida: modulo, filtros, rutas o rondas diferentes')
    headers={'Accept':'application/json'}
    if a.ask_token:
        token=getpass('JWT (no se guarda): ').strip()
        if token:headers['Authorization']='Bearer '+token
    results={r:[] for r,_ in routes}
    prefix=a.base_url.rstrip('/')+'/'+PREFIXES[a.module]
    for i in range(a.rounds):
        print(f'--- Ronda {i+1}/{a.rounds} ---',flush=True)
        for route,extra in routes:
            if route=='/filters' or route.endswith('/filter-options') or a.module=='home':params={}
            elif route.endswith('/runs'):params={'grupo_resolutor':a.grupo}
            else:params={**filters,**extra}
            req=Request(prefix+route+('?' + urlencode(params,doseq=True) if params else ''),headers=headers)
            start=perf_counter();status=None
            try:
                with urlopen(req,timeout=a.timeout) as response:
                    status=response.status; body=json.load(response)
                sample={'status':status,'seconds':round(perf_counter()-start,6),'sha256':fingerprint(body)}
            except (HTTPError,URLError,TimeoutError,ValueError,OSError) as e:
                sample={'status':getattr(e,'code',status),'seconds':round(perf_counter()-start,6),'error':type(e).__name__}
            results[route].append(sample)
            print(f'{route:32s} HTTP={sample["status"]} {sample["seconds"]:9.4f}s {sample.get("error","")}',flush=True)
    report={'meta':meta,'results':results}
    with a.output.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
    print('Reporte guardado:',a.output)
    failed=False; before_total=after_total=0.0; all_comparable=True
    print('--- Resumen: excluye primera ronda por calentamiento ---')
    for route,samples in results.items():
        ok=all(valid(s) for s in samples) and len({s['sha256'] for s in samples if valid(s)})==1
        if not ok:
            failed=True;all_comparable=False;print(route+': REVISAR HTTP o variacion entre rondas | hashes='+str(len({x.get('sha256') for x in samples if valid(x)})));continue
        times=[s['seconds'] for s in samples[1:]];new=median(times)
        pct=f' | p95={p95(times):.4f}s' if len(times)>=20 else ''
        if before is None:print(f'{route}: mediana={new:.4f}s | primera={samples[0]["seconds"]:.4f}s'+pct);continue
        old=before['results'].get(route,[])
        parity=len(old)==a.rounds and all(valid(s) for s in old) and {s['sha256'] for s in old}=={s['sha256'] for s in samples}
        if not parity:
            failed=True;all_comparable=False;print(route+': REVISAR PARIDAD | versiones antes='+str(len({x.get('sha256') for x in old if valid(x)}))+' | versiones despues='+str(len({x.get('sha256') for x in samples if valid(x)})));continue
        old_times=[s['seconds'] for s in old[1:]];prev=median(old_times)
        gain=100*(1-new/prev) if prev else 0
        print(f'{route}: PARIDAD OK | {prev:.4f}s -> {new:.4f}s | mejora={gain:.1f}%'+(f' | p95 {p95(old_times):.4f}s -> {p95(times):.4f}s' if len(times)>=20 else ''))
        if route not in control_routes:before_total+=sum(old_times)/(a.rounds-1);after_total+=sum(times)/(a.rounds-1)
    if before and all_comparable and before_total:
        print(f'Total promedio por ronda (candidatos a cache): {before_total:.4f}s -> {after_total:.4f}s | mejora={100*(1-after_total/before_total):.1f}%')
    if a.rounds<21:print('p95 no informado: se requieren al menos 20 muestras calientes por endpoint.')
    return int(failed)

if __name__=='__main__':raise SystemExit(main())
