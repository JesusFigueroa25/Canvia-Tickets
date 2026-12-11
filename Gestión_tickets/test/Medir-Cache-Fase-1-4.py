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
SPECS = {'tickets_report_times': [('/filters', {}, True), ('/kpis', {}, True), ('/volumen-mensual', {}, True), ('/tiempos-resolutores', {'pagina': 1, 'tamano': 25}, True), ('/tiempos-proyectos', {'pagina': 1, 'tamano': 25}, True), ('/tiempos-resolutores-grafico', {'limite': 10}, True), ('/tiempos-proyectos-grafico', {'limite': 10}, True)], 'tickets_ocupabilidad': [('/ocupabilidad/filters-ocupabilidad', {}, True), ('/ocupabilidad/kpis-ocupabilidad', {}, True), ('/ocupabilidad/volumen-mensual', {}, True), ('/ocupabilidad/ocupabilidad-resolutores', {'granularidad': 'mensual', 'pagina': 1, 'tamano': 25}, True), ('/ocupabilidad/ocupabilidad-proyectos', {'granularidad': 'mensual', 'pagina': 1, 'tamano': 25}, True), ('/ocupabilidad/ocupabilidad-resolutores-grafico', {}, True), ('/ocupabilidad/ocupabilidad-proyectos-grafico', {}, True)], 'requirement_ocupabilidad': [('/volumen-mensual-tipos', {}, True), ('/horas-por-tipo', {}, True), ('/horas-clientes-tipos', {'limite': 5}, True)], 'requirement_manual_updates': [('/actualizaciones-manuales', {'pagina': 1, 'tamano': 25, 'limite_grafico': 10}, True)]}
ROUTES = {m: [(r,p) for r,p,cache in spec if cache] for m,spec in SPECS.items()}
CONTROLS = {m: [(r,p) for r,p,cache in spec if not cache] for m,spec in SPECS.items()}
PREFIXES = {'tickets_report_times':'tickets-report-times','tickets_ocupabilidad':'tickets-report-times','requirement_ocupabilidad':'requirement-consolidated','requirement_manual_updates':'requirement-consolidated'}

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
    p.add_argument('--todos-proyectos', action='store_true')
    p.add_argument('--pam', choices=['todos','con_pam','sin_pam'], default='todos')
    p.add_argument('--granularidad', choices=['mensual','semanal'], default='mensual')
    p.add_argument('--semana-desde', type=date.fromisoformat)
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
    if a.semana_desde and (a.module != 'tickets_ocupabilidad' or a.granularidad != 'semanal' or a.semana_desde.weekday() != 0):
        p.error('Semana explicita: lunes y modulo tickets_ocupabilidad en granularidad semanal')
    if a.module != 'tickets_ocupabilidad' and a.granularidad != 'mensual':
        p.error('Granularidad solo para tickets_ocupabilidad')
    routes=ROUTES[a.module]+(CONTROLS[a.module] if a.include_control else [])
    if a.module == 'tickets_ocupabilidad':
        routes=[(r, {**params, 'granularidad':a.granularidad, **({'semana_desde':a.semana_desde.isoformat()} if a.semana_desde else {})}) if r.endswith(('/ocupabilidad-resolutores','/ocupabilidad-proyectos')) else (r,params) for r,params in routes]
    filters={'desde':a.desde.isoformat(),'hasta':a.hasta.isoformat(),'grupo_resolutor':a.grupo}
    if a.module in ('tickets_report_times','tickets_ocupabilidad'):
        filters['todos_proyectos'] = str(a.todos_proyectos).lower()
    if a.module == 'requirement_ocupabilidad':
        filters['filtro_pam'] = a.pam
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
            params={'grupo_resolutor':a.grupo} if route in ('/filters','/ocupabilidad/filters-ocupabilidad') else {**filters,**extra}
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
        if route not in {r for r,_ in CONTROLS[a.module]}:before_total+=sum(old_times)/(a.rounds-1);after_total+=sum(times)/(a.rounds-1)
    if before and all_comparable and before_total:
        print(f'Total promedio por ronda (candidatos a cache): {before_total:.4f}s -> {after_total:.4f}s | mejora={100*(1-after_total/before_total):.1f}%')
    if a.rounds<21:print('p95 no informado: se requieren al menos 20 muestras calientes por endpoint.')
    return int(failed)

if __name__=='__main__':raise SystemExit(main())
