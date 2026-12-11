"""Validación final GET local; sin escrituras, sin guardar tickets ni tokens."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.parse import urlencode, quote
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError
from getpass import getpass
from threading import Barrier


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fingerprint(body):
    return sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline', type=Path, default=Path('Paralelos-SQL-Final.json'))
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--port', type=int, default=8080)
    p.add_argument('--timeout', type=int, default=180)
    p.add_argument('--ask-token', action='store_true')
    a = p.parse_args()
    if not 1 <= a.port <= 65535 or a.timeout <= 0 or a.output.exists() or a.output.resolve() == a.baseline.resolve():
        p.error('Puerto, timeout o ruta de salida inválidos; use una salida nueva.')
    baseline = json.loads(a.baseline.read_text(encoding='utf-8'))
    config = baseline['config']
    start = dict(config['scenarios'])['anual']
    params = {'desde': start, 'hasta': config['hasta'], 'grupo_resolutor': config['grupo'], 'todos_proyectos': 'true'}
    routes = [('/filters', {}), ('/kpis', {}), ('/resumen-ejecutivo-mensual', {}), ('/paralelos-resolutores', {}), ('/paralelos-proyectos', {}), ('/paralelos-tickets', {'pagina': 1, 'tamano': 100})]
    detail_name = '/paralelos-tickets/{id}/detalle'
    expected = {}
    for name in [r[0] for r in routes] + [detail_name]:
        samples = baseline['scenarios']['anual']['results'][name]
        if len(samples) != config['rounds'] or not samples or not all(s.get('status') == 200 and s.get('sha256') for s in samples) or len({s['sha256'] for s in samples}) != 1:
            p.error('Línea base anual inválida para ' + name)
        expected[name] = samples[0]['sha256']
    headers = {'Accept': 'application/json'}
    if a.ask_token:
        token = getpass('JWT (no se guarda): ').strip()
        if token:
            headers['Authorization'] = 'Bearer ' + token
    base = f'http://127.0.0.1:{a.port}'
    prefix = '/tickets-manual-updates'
    def request(path, query, expected_hash=None):
        t = perf_counter(); status = None; body = None
        try:
            opener = build_opener(ProxyHandler({}), NoRedirect())
            with opener.open(Request(base + path + ('?' + urlencode(query) if query else ''), headers=headers), timeout=a.timeout) as r:
                status = r.status; body = json.load(r)
            sample = {'status': status, 'sha256': fingerprint(body)}
        except (HTTPError, URLError, TimeoutError, ValueError, OSError) as e:
            sample = {'status': getattr(e, 'code', status), 'error': type(e).__name__}
        sample['seconds'] = round(perf_counter() - t, 6)
        sample['ok'] = sample.get('status') == 200 and bool(sample.get('sha256')) and (expected_hash is None or sample.get('sha256') == expected_hash)
        return sample, body
    report = {'filters': params, 'batches': [], 'regression': {}}
    selected = None
    def parallel_batch(label):
        barrier = Barrier(len(routes))
        def work(route):
            name, extra = route
            barrier.wait(timeout=15)
            sample, body = request(prefix + name, {**params, **extra}, expected[name])
            return name, sample, body
        t = perf_counter()
        with ThreadPoolExecutor(max_workers=len(routes)) as pool:
            results = list(pool.map(work, routes))
        elapsed = round(perf_counter() - t, 6)
        batch = {'label': label, 'wall_seconds': elapsed, 'results': {}}
        ticket = None
        for name, sample, body in results:
            batch['results'][name] = sample
            print(f'{label:12s} {name:30s} HTTP={sample["status"]} {sample["seconds"]:.4f}s {"OK" if sample["ok"] else "REVISAR"}', flush=True)
            if name == '/paralelos-tickets' and isinstance(body, dict) and body.get('items'):
                item = body['items'][0]
                if all(item.get(k) for k in ('ticket_id','ticket_type','resolutor')):
                    ticket = (item['ticket_id'], item['ticket_type'], item['resolutor'])
        report['batches'].append(batch)
        print(f'{label}: tiempo concurrente total {elapsed:.4f}s', flush=True)
        return ticket
    selected = parallel_batch('frio')
    parallel_batch('caliente_1')
    parallel_batch('caliente_2')
    # Los tres detalles son posteriores a las tandas concurrentes (caché caliente).
    for batch in report['batches']:
        if not selected:
            batch['detail'] = {'ok': False, 'error': 'sin_ticket'}
            continue
        ticket, tipo, actor = selected
        sample, _ = request(prefix + '/paralelos-tickets/' + quote(str(ticket), safe='') + '/detalle', {**params, 'tipo_ticket': tipo, 'resolutor': actor}, expected[detail_name])
        batch['detail'] = sample
        print(f'DETALLE posterior {batch["label"]}: HTTP={sample["status"]} {sample["seconds"]:.4f}s {"OK" if sample["ok"] else "REVISAR"}', flush=True)
    # Controles representativos de otros namespaces, no una auditoría de toda la API.
    for path in ('/home/resumen','/incident-consolidated/filters','/requirement-consolidated/filters'):
        samples = [request(path, {})[0] for _ in range(2)]
        stable = all(s['ok'] for s in samples) and len({s.get('sha256') for s in samples}) == 1
        report['regression'][path] = {'samples': samples, 'stable': stable}
        print(f'REGRESION {path}: {"OK" if stable else "REVISAR"}', flush=True)
    all_samples = [s for b in report['batches'] for s in list(b['results'].values()) + [b['detail']]]
    report['parallel_ok'] = all(s['ok'] for s in all_samples)
    report['regression_ok'] = all(r['stable'] for r in report['regression'].values())
    report['warm_median_seconds'] = round(median(s['seconds'] for b in report['batches'][1:] for s in b['results'].values()), 6)
    report['ok'] = report['parallel_ok'] and report['regression_ok']
    with a.output.open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f'PARALELOS: {sum(s["ok"] for s in all_samples)}/{len(all_samples)} | REGRESION: {report["regression_ok"]} | reporte: {a.output}', flush=True)
    return int(not report['ok'])


if __name__ == '__main__':
    raise SystemExit(main())
