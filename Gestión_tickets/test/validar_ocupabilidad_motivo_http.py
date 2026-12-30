"""Validación de solo lectura contra el backend local y SQL Server.
py test/validar_ocupabilidad_motivo_http.py --desde 2026-12-01 --hasta 2026-12-30
CANVIA_TOKEN opcional; no se imprime.
"""
import argparse
import json
import os
from math import isclose
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

PREFIX = '/tickets-report-times/ocupabilidad/'


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def eq(a,b):
    return isclose(float(a), float(b), abs_tol=0.0001, rel_tol=0)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url', default='http://127.0.0.1:8080')
    p.add_argument('--desde', default='2026-12-01')
    p.add_argument('--hasta', default='2026-12-30')
    p.add_argument('--buscar-resolutor', default='Nember')
    p.add_argument('--motivo', action='append', default=[], help='Repetir exactamente dos motivos presentes en el rango si se desea fijar la muestra.')
    p.add_argument('--timeout', type=float, default=180)
    args = p.parse_args()
    headers = {}
    if os.getenv('CANVIA_TOKEN'):
        headers['Authorization'] = 'Bearer '+os.environ['CANVIA_TOKEN']

    def get(route, params=(), expected=200):
        req = Request(args.url.rstrip('/') + PREFIX + route + '?' + urlencode(params), headers=headers)
        try:
            with urlopen(req, timeout=args.timeout) as res:
                status, data = res.status, json.load(res)
        except HTTPError as exc:
            status, data = exc.code, None
        check(status == expected, f'{route}: HTTP {status}, esperado {expected}')
        return data

    def query(criteria, page=1, size=100):
        return get('tickets', criteria+[('pagina',page),('tamano',size)])

    def pages(criteria, size, baseline):
        out, seen = [], set()
        for page in range(1, (baseline['total']+size-1)//size+1):
            result = query(criteria, page, size)
            check(result['resumen']==baseline['resumen'], 'Resumen cambia con paginación')
            check(result['total']==baseline['total'], 'Total cambia con paginación')
            for row in result['items']:
                check(row['Ticket_ID'] not in seen, 'Ticket duplicado entre páginas')
                seen.add(row['Ticket_ID'])
                out.append(row)
        check(len(out)==baseline['total'], 'Faltan tickets de la unión')
        check(eq(sum(r['Segundos_Totales'] for r in out),baseline['resumen']['segundos_totales']), 'Suma de segundos de tickets')
        check(sum(r['Total_Intervenciones'] for r in out)==baseline['resumen']['intervenciones'], 'Suma de acciones')
        return out

    catalog = get('filters-ocupabilidad')
    choices = catalog['motivos_ticket']
    check(len(choices)>=2 and len(choices)==len(set(choices)), 'Catálogo sin dos motivos distintos o duplicado')
    check(all(m and m==m.strip(' ') for m in choices), 'Catálogo con valores vacíos/sin normalizar')
    base = [('desde',args.desde),('hasta',args.hasta),('todos_proyectos','true')]
    if args.buscar_resolutor:
        base.append(('buscar_resolutor',args.buscar_resolutor))
    before = query(base)
    check(before['total']>0, 'Rango/resolutor sin resultados: ajustar parámetros')
    check(before['total']==before['resumen']['tickets_distintos'], 'Total original')
    # Usar el valor canónico devuelto por el catálogo para no probar dos variantes
    # equivalentes bajo la colación CI_AS de SQL Server.
    canonical = {m.lower(): m for m in choices}
    sample = list(dict.fromkeys(canonical[r['Motivo'].lower()] for r in before['items']
                               if r.get('Motivo') and r['Motivo'].lower() in canonical))
    if args.motivo:
        check(len(args.motivo)==2 and len(set(args.motivo))==2 and set(args.motivo)<=set(choices), 'Indicar dos motivos distintos del catálogo')
    candidates = args.motivo or list(dict.fromkeys(sample+choices))
    selected = []
    individual = []
    for motivo in candidates:
        r = query(base+[('motivos',motivo)])
        if r['total']>0:
            selected.append(motivo)
            individual.append(r)
        if len(selected)==2:
            break
    check(len(selected)==2, 'No hay dos motivos con datos: ampliar fechas o cambiar resolutor')
    a,b = individual
    criteria = base+[('motivos',m) for m in selected]
    union = query(criteria)
    s = union['resumen']
    check(eq(s['segundos_totales'],a['resumen']['segundos_totales']+b['resumen']['segundos_totales']), 'La unión debe sumar segundos de acciones disjuntas')
    check(s['intervenciones']==a['resumen']['intervenciones']+b['resumen']['intervenciones'], 'La unión debe sumar intervenciones disjuntas')
    check(max(a['total'],b['total'])<=union['total']<=min(before['total'],a['total']+b['total']), 'Conteo distinto de tickets de unión')
    check(query(criteria+[('motivos', selected[0])])['resumen']==s, 'Motivo repetido altera resumen')
    rows=pages(criteria,100,union)
    check([r['Ticket_ID'] for r in pages(criteria,10,union)]==[r['Ticket_ID'] for r in rows], 'Orden o resultados cambian según tamaño')
    beyond=query(criteria,union['total_paginas']+1,100)
    check(not beyond['items'] and beyond['resumen']==s,'Página fuera de rango pierde resumen')
    item=rows[0]
    ticket=item['Ticket_ID']
    route='tickets/'+quote(ticket,safe='')+'/intervenciones'
    detail=get(route,criteria)
    check(detail['resumen']['intervenciones']==item['Total_Intervenciones']==len(detail['items']), 'Detalle vs lista: acciones')
    check(eq(detail['resumen']['segundos_totales'],item['Segundos_Totales']), 'Detalle vs lista: tiempo')
    check(detail['resumen']['resolutores_distintos']==item['Total_Resolutores'],'Detalle vs lista: resolutores')
    check(all(r['Motivo'].lower() in {m.lower() for m in selected} for r in detail['items']),'Detalle contiene motivos no seleccionados')
    # Combinar estado, tipo, proyecto, prioridad, periodo, resolutor e ID con los motivos.
    action=detail['items'][0]
    combo=criteria+[('estados',action['Estado']),('tipo_ticket',action['Ticket_type'])]
    if action.get('Proyecto'):
        combo=[p for p in combo if p[0]!='todos_proyectos']+[('proyectos',action['Proyecto']),('todos_proyectos','false')]
    if action.get('Prioridad'):
        combo.append(('prioridad',action['Prioridad']))
    combo.append(('periodo',action['Action_Start_Date'][:7]))
    filtered=query(combo+[('buscar_ticket',ticket)])
    chosen=next((r for r in filtered['items'] if r['Ticket_ID']==ticket),None)
    check(chosen is not None,'Filtros combinados perdieron la acción de control')
    filtered_detail=get(route,combo)
    check(eq(chosen['Segundos_Totales'],filtered_detail['resumen']['segundos_totales']),'Detalle combinado: segundos')
    check(chosen['Total_Intervenciones']==len(filtered_detail['items']),'Detalle combinado: acciones')
    missing=base+[('motivos','__CANVIA_MOTIVO_INEXISTENTE__')]
    check(query(missing)['total']==0 and not get(route,missing)['items'],'Motivo inexistente')
    check(query(base)['resumen']==before['resumen'],'Limpiar Motivo no restableció el resumen; verificar datos estables')
    for bad in ([('motivos','x'*251)],[('motivos','x')]*101):
        get('tickets',bad,422)
        get(route,bad,422)
    print(f'OK catálogo ({len(choices)} motivos); unión ({union["total"]} tickets, {s["intervenciones"]} acciones); paginación, detalle, filtros combinados y limpieza.')
    print('VALIDACIÓN HTTP MOTIVO: OK (requiere datos estables durante la prueba).')


if __name__=='__main__':
    main()
