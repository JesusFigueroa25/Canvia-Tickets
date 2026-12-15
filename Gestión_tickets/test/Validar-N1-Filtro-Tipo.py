"""Validación GET de solo lectura del filtro local, con backend iniciado."""
import argparse
import json
import math
from urllib.parse import urlencode
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='http://127.0.0.1:8080')
    args = parser.parse_args()
    base = args.base.rstrip('/') + '/n1-cedsp/explorador-tickets'
    scope = dict(desde='2026-11-01', hasta='2026-11-30', resolutor_id=11,
                 periodo='2026-11', todos_proyectos='true')

    def get(path, **kwargs):
        with urlopen(base + path + '?' + urlencode({**scope, **kwargs}), timeout=120) as response:
            return json.load(response)

    for tipo, esperado in [('', (102, 142, 694397)), ('Service Request', (30, 67, 215595)), ('Task Ticket', (72, 75, 478802))]:
        params = {'tipo_ticket': tipo} if tipo else {}
        data = get('-agrupados', **params, pagina=1, tamano=25)
        summary = data['resumen']
        rows = data['items'][:]
        for pagina in range(2, data['total_paginas'] + 1):
            rows.extend(get('-agrupados', **params, pagina=pagina, tamano=25)['items'])
        assert len(rows) == len({r['Ticket_ID'] for r in rows}) == data['total'] == summary['tickets_distintos']
        assert sum(r['acciones'] for r in rows) == summary['acciones']
        assert math.isclose(sum(r['segundos_totales'] for r in rows), summary['segundos_totales'], abs_tol=0.001)
        if tipo:
            assert all((r['Ticket_type'] or '').strip().casefold() == tipo.casefold() for r in rows)
        actual = (summary['tickets_distintos'], summary['acciones'], summary['segundos_totales'])
        print('PASS:', tipo or 'Todos', actual)
        if actual != esperado:
            print('AVISO: línea base histórica distinta:', esperado)
        if tipo == 'Service Request':
            ticket = next((r for r in rows if r['Ticket_ID'] == '100-376215'), None)
            if ticket:
                d = get('/detalle', ticket_id=ticket['Ticket_ID'], **params, tamano=1)
                assert d['total'] == ticket['acciones']
                assert math.isclose(d['resumen']['segundos_totales'], ticket['segundos_totales'], abs_tol=0.001)
                print('PASS: resumen del segundo modal coincide con ticket agrupado')
    print('Validación del filtro local completada.')


if __name__ == '__main__':
    main()
