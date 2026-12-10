"""Benchmark HTTP de solo lectura. Guarda tiempos y huellas, nunca tickets ni JWT."""
import argparse
from datetime import date
from getpass import getpass
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.parse import urlencode, quote, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


def fingerprint(body):
    return sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--desde', required=True, type=date.fromisoformat)
    p.add_argument('--hasta', required=True, type=date.fromisoformat)
    p.add_argument('--grupo', default='BASE DE DATOS Y EBS')
    p.add_argument('--base-url', default='http://127.0.0.1:8080')
    p.add_argument('--rounds', type=int, default=3)
    p.add_argument('--timeout', type=int, default=180)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--compare', type=Path)
    p.add_argument('--ask-token', action='store_true')
    a = p.parse_args()
    if a.desde > a.hasta or a.hasta == date.max or a.rounds < 2 or a.timeout <= 0:
        p.error('Rango invalido, minimo 2 rondas y timeout positivo.')
    parsed=urlsplit(a.base_url)
    if parsed.scheme not in ('http','https') or parsed.hostname not in ('localhost','127.0.0.1','::1') or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('','/'):
        p.error('Este benchmark solo acepta un backend local o un tunel local autorizado.')
    if a.output.exists() or (a.compare and a.output.resolve()==a.compare.resolve()):
        p.error('Use una nueva ruta de salida para conservar mediciones previas.')
    headers={'Accept':'application/json'}
    if a.ask_token:
        token=getpass('JWT (no se guarda): ').strip()
        if token: headers['Authorization']='Bearer '+token
    params={'desde':a.desde.isoformat(),'hasta':a.hasta.isoformat(),'grupo_resolutor':a.grupo}
    prefix=a.base_url.rstrip('/')+'/tickets-manual-updates'
    report={'filters':params,'rounds':a.rounds,'results':{},'detail_skipped':False}
    routes=[('/filters',{}),('/kpis',{}),('/resumen-ejecutivo-mensual',{}),('/paralelos-resolutores',{'pagina':1,'tamano':10}),('/paralelos-proyectos',{'pagina':1,'tamano':10}),('/paralelos-tickets',{'pagina':1,'tamano':25})]
    selected=None
    def request(label,path,extra):
        begin=perf_counter(); status=None
        try:
            with urlopen(Request(prefix+path+'?'+urlencode({**params,**extra}),headers=headers),timeout=a.timeout) as response:
                status=response.status; body=json.load(response)
            sample={'status':status,'seconds':round(perf_counter()-begin,6),'sha256':fingerprint(body)}
        except (HTTPError,URLError,TimeoutError,ValueError,OSError) as error:
            sample={'status':getattr(error,'code',status),'seconds':round(perf_counter()-begin,6),'error':type(error).__name__}; body=None
        report['results'].setdefault(label,[]).append(sample)
        print(f'{label:34s} HTTP={sample["status"]} {sample["seconds"]:9.4f}s {sample.get("error", "")}',flush=True)
        return body
    for i in range(a.rounds):
        print(f'--- Ronda {i+1}/{a.rounds} ---',flush=True)
        for path,extra in routes:
            result=request(path,path,extra)
            if i==0 and path=='/paralelos-tickets' and isinstance(result,dict) and result.get('items'):
                item=result['items'][0]
                if all(item.get(k) for k in ('ticket_id','ticket_type','resolutor')):
                    selected=(item['ticket_id'],item['ticket_type'],item['resolutor'])
        if selected:
            ticket,tipo,resolutor=selected
            request('/paralelos-tickets/{ticket_id}/detalle','/paralelos-tickets/'+quote(ticket,safe='')+'/detalle',{'tipo_ticket':tipo,'resolutor':resolutor})
        else: report['detail_skipped']=True
    for route,samples in report['results'].items():
        good=[s for s in samples if s['status']==200 and 'sha256' in s]
        print(f'{route}: mediana={median(s["seconds"] for s in good):.4f}s' if good else f'{route}: sin respuesta valida')
    a.output.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print('Reporte guardado:',a.output)
    failed=any('sha256' not in s or s['status']!=200 for ss in report['results'].values() for s in ss)
    if a.compare:
        before=json.loads(a.compare.read_text(encoding='utf-8'))
        if before['filters']!=params or before['rounds']!=a.rounds:
            print('Comparacion no valida: filtros o rondas diferentes.'); return 2
        print('--- Comparacion (mediana de rondas 2 en adelante) ---')
        for route in sorted(set(before['results'])|set(report['results'])):
            old=before['results'].get(route,[]); new=report['results'].get(route,[])
            hashes=lambda rows:{s.get('sha256') for s in rows if s.get('status')==200 and s.get('sha256')}
            ok=bool(old and new and len(old)==a.rounds and len(new)==a.rounds and all(s.get('status')==200 and s.get('sha256') for s in old+new) and len(hashes(old))==1 and hashes(old)==hashes(new))
            failed|=not ok
            if ok:
                x=median(s['seconds'] for s in old[1:]); y=median(s['seconds'] for s in new[1:]); gain=100*(x-y)/x if x else 0
                print(f'{route}: PARIDAD OK | {x:.4f}s -> {y:.4f}s | mejora={gain:.1f}%')
            else: print(f'{route}: REVISAR PARIDAD O ESTADO HTTP')
        if before.get('detail_skipped') or report['detail_skipped']:
            print('Detalle sin muestra en al menos una corrida: no validado.')
            failed=True
    return int(failed)

if __name__=='__main__':
    raise SystemExit(main())
