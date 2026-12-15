"""Validación GET local, sin modificar SQL Server. Ejecutar con backend iniciado.
py test/Validar-N1-Explorador-Agrupado.py [--base http://127.0.0.1:8080]
"""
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

    def check(condition, message):
        if not condition:
            raise AssertionError(message)
        print('PASS:', message)

    first = get('-agrupados', pagina=1, tamano=25)
    rows = first['items'][:]
    for page in range(2, first['total_paginas'] + 1):
        rows.extend(get('-agrupados', pagina=page, tamano=25)['items'])
    summary = first['resumen']
    check(len(rows) == len({r['Ticket_ID'] for r in rows}) == first['total'] == summary['tickets_distintos'], 'Paginación por Ticket_ID sin duplicados')
    check(sum(r['acciones'] for r in rows) == summary['acciones'], 'Acciones de todos los tickets = resumen')
    check(math.isclose(sum(r['segundos_totales'] for r in rows), summary['segundos_totales'], abs_tol=0.001), 'Segundos de todos los tickets = resumen')
    legacy = get('', pagina=1, tamano=1)
    check(legacy['resumen'] == summary, 'Resumen idéntico al explorador anterior')
    print('Resultado real:', summary)
    sample = '100-376215'
    selected = get('-agrupados', buscar_ticket=sample, tamano=1)
    check(selected['total'] == 1 and selected['items'][0]['Ticket_ID'] == sample, 'Ticket de referencia localizado')
    ticket = selected['items'][0]
    detail = get('/detalle', ticket_id=sample, pagina=1, tamano=1)
    actions = detail['items'][:]
    for page in range(2, detail['total_paginas'] + 1):
        actions.extend(get('/detalle', ticket_id=sample, pagina=page, tamano=1)['items'])
    check(all(x['Ticket_ID'] == sample for x in actions), 'Detalle por ID exacto')
    check(len(actions) == len({x['Report_Time_ID'] for x in actions}) == ticket['acciones'], 'Todas las acciones del ticket, sin duplicados')
    check(math.isclose(sum(x['Segundos'] for x in actions), ticket['segundos_totales'], abs_tol=0.001), 'Acumulado del detalle coincide con fila agrupada')
    check(detail['resumen']['segundos_totales'] == ticket['segundos_totales'], 'Resumen detalle coincide con agrupado')
    print('Ticket de referencia:', ticket)
    if (summary['tickets_distintos'], summary['acciones'], summary['segundos_totales']) != (102, 142, 694397):
        print('AVISO: la línea base de noviembre cambió desde la validación histórica (102, 142, 694397).')
    if (ticket['acciones'], ticket['segundos_totales']) != (3, 7034):
        print('AVISO: la línea base del ticket cambió desde la validación histórica (3, 7034).')
    print('Validación de consistencia completada.')


if __name__ == '__main__':
    main()
