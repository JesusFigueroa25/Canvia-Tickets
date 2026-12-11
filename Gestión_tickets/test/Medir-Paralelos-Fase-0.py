"""Línea base HTTP local de Tickets Paralelos. Solo GET; guarda tiempos y hashes, nunca tickets ni tokens."""
import argparse
from datetime import date, datetime
from getpass import getpass
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.parse import urlencode, quote, urlsplit
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from urllib.error import HTTPError, URLError


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def stamp():
    return datetime.now().astimezone().isoformat(timespec='milliseconds')


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def shift_month(d, months):
    n = d.year * 12 + d.month - 1 + months
    return date(n // 12, n % 12 + 1, 1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--desde', required=True, type=date.fromisoformat)
    p.add_argument('--hasta', required=True, type=date.fromisoformat)
    p.add_argument('--desde-intermedio', type=date.fromisoformat)
    p.add_argument('--desde-corto', type=date.fromisoformat)
    p.add_argument('--grupo', default='BASE DE DATOS Y EBS')
    p.add_argument('--base-url', default='http://127.0.0.1:8080')
    p.add_argument('--rounds', type=int, default=2)
    p.add_argument('--timeout', type=int, default=180)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--compare', type=Path)
    p.add_argument('--ask-token', action='store_true')
    a = p.parse_args()
    mid = a.desde_intermedio or shift_month(a.hasta, -6)
    short = a.desde_corto or shift_month(a.hasta, -1)
    if not a.desde <= mid <= short <= a.hasta or a.hasta == date.max or a.rounds < 2 or a.timeout <= 0:
        p.error('Rangos ordenados, al menos 2 rondas y timeout positivo requeridos.')
    parsed = urlsplit(a.base_url)
    if parsed.scheme not in ('http', 'https') or parsed.hostname not in ('localhost', '127.0.0.1', '::1') or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('', '/'):
        p.error('Solo se admite un backend local o túnel local autorizado.')
    if a.output.exists() or (a.compare and a.output.resolve() == a.compare.resolve()):
        p.error('Utilice una ruta de salida nueva.')
    scenarios = [('anual', a.desde), ('intermedio', mid), ('anual_retorno_1', a.desde), ('corto', short), ('anual_retorno_2', a.desde)]
    config = {'grupo': a.grupo, 'hasta': a.hasta.isoformat(), 'rounds': a.rounds, 'scenarios': [[label, d.isoformat()] for label,d in scenarios]}
    before = None
    if a.compare:
        before = json.loads(a.compare.read_text(encoding='utf-8'))
        if before.get('config') != config:
            p.error('Configuración de comparación diferente.')
    headers = {'Accept': 'application/json'}
    if a.ask_token:
        token = getpass('JWT (no se guarda): ').strip()
        if token:
            headers['Authorization'] = 'Bearer ' + token
    opener = build_opener(NoRedirect())
    prefix = a.base_url.rstrip('/') + '/tickets-manual-updates'
    routes = [('/filters', {}), ('/kpis', {}), ('/resumen-ejecutivo-mensual', {}), ('/paralelos-resolutores', {}), ('/paralelos-proyectos', {}), ('/paralelos-tickets', {'pagina': 1, 'tamano': 100})]
    report = {'config': config, 'started': stamp(), 'scenarios': {}}
    failed = False
    for label, desde in scenarios:
        params = {'desde': desde.isoformat(), 'hasta': a.hasta.isoformat(), 'grupo_resolutor': a.grupo, 'todos_proyectos': 'true'}
        result = {'started': stamp(), 'results': {}, 'detail_skipped': False}
        report['scenarios'][label] = result
        selected = None
        print(f'\n=== {label}: {desde} a {a.hasta} ===', flush=True)
        def request(name, path, extra):
            start = perf_counter(); status = None; started = stamp()
            try:
                with opener.open(Request(prefix + path + '?' + urlencode({**params, **extra}), headers=headers), timeout=a.timeout) as response:
                    status = response.status; body = json.load(response)
                sample = {'status': status, 'seconds': round(perf_counter()-start, 6), 'sha256': fingerprint(body)}
            except (HTTPError, URLError, TimeoutError, ValueError, OSError) as exc:
                body = None
                sample = {'status': getattr(exc, 'code', status), 'seconds': round(perf_counter()-start, 6), 'error': type(exc).__name__}
            sample.update(started=started, ended=stamp())
            result['results'].setdefault(name, []).append(sample)
            print(f'{name:40s} HTTP={sample["status"]} {sample["seconds"]:9.4f}s', flush=True)
            return body
        for i in range(a.rounds):
            print(f'--- Ronda {i+1}/{a.rounds} ---', flush=True)
            for path, extra in routes:
                body = request(path, path, extra)
                if i == 0 and path == '/paralelos-tickets' and isinstance(body, dict) and body.get('items'):
                    item = body['items'][0]
                    if all(item.get(k) for k in ('ticket_id', 'ticket_type', 'resolutor')):
                        selected = (item['ticket_id'], item['ticket_type'], item['resolutor'])
            if selected:
                ticket, tipo, actor = selected
                request('/paralelos-tickets/{id}/detalle', '/paralelos-tickets/' + quote(ticket, safe='') + '/detalle', {'tipo_ticket': tipo, 'resolutor': actor})
            else:
                result['detail_skipped'] = True
        result['ended'] = stamp()
        for name, samples in result['results'].items():
            good = [s for s in samples if s['status'] == 200 and 'sha256' in s]
            ok = len(good) == a.rounds and len({s['sha256'] for s in good}) == 1
            failed |= not ok
            warm = [s['seconds'] for s in samples[1:] if s['status']==200 and 'sha256' in s]
            print(f'{name}: primera={samples[0]["seconds"]:.4f}s | mediana posteriores={median(warm):.4f}s | estable={ok}' if warm else f'{name}: sin muestra posterior válida')
        if result['detail_skipped']:
            print('Detalle sin muestra: pendiente de validación.')
        if before:
            old = before['scenarios'][label]
            for name in sorted(set(old['results']) | set(result['results'])):
                x = old['results'].get(name, []); y = result['results'].get(name, [])
                ok = (len(x) == len(y) == a.rounds and all(s['status']==200 and s.get('sha256') for s in x+y) and len({s['sha256'] for s in x+y}) == 1)
                failed |= not ok
                print(f'PARIDAD {name}: {"OK" if ok else "REVISAR"}')
            failed |= old['detail_skipped'] or result['detail_skipped']
    report['ended'] = stamp()
    with a.output.open('x', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print('Reporte:', a.output)
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
