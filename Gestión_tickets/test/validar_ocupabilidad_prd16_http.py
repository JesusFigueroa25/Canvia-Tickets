"""Validación real GET de los diez endpoints. No modifica datos ni limpia caché.
Ejecutar con backend local activo. CANVIA_TOKEN opcional (no se imprime).
"""
import argparse
import json
import os
import time
from collections import defaultdict
from math import isclose
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from statistics import median

PREFIX='/tickets-report-times/ocupabilidad/'
AGG=('kpis-ocupabilidad','volumen-mensual','ocupabilidad-resolutores','ocupabilidad-proyectos',
     'ocupabilidad-resolutores-grafico','ocupabilidad-proyectos-grafico')

def check(ok, mensaje):
    if not ok: raise AssertionError(mensaje)

def eq(a,b):
    return isclose(float(a),float(b),rel_tol=0,abs_tol=0.0001)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--url',default='http://127.0.0.1:8080')
    p.add_argument('--desde',default='2026-12-01')
    p.add_argument('--hasta',default='2026-12-28')
    p.add_argument('--dia',default='2026-12-28')
    p.add_argument('--semana',default='2026-12-28')
    p.add_argument('--buscar-resolutor',default='Nember')
    p.add_argument('--timeout',type=float,default=180)
    p.add_argument('--benchmark',action='store_true',help='3 rondas por rango pequeño, mensual, histórico')
    args=p.parse_args()
    headers={'Accept':'application/json'}
    if os.environ.get('CANVIA_TOKEN'):
        headers['Authorization']='Bearer '+os.environ['CANVIA_TOKEN']
    timings=defaultdict(list)
    def get(route,params=(),expected=200,tag=None):
        url=args.url.rstrip('/')+PREFIX+route+('?' + urlencode(params) if params else '')
        t=time.perf_counter()
        try:
            with urlopen(Request(url,headers=headers),timeout=args.timeout) as resp:
                status=resp.status; data=json.load(resp)
        except HTTPError as exc:
            status=exc.code
            data=exc.read(2048).decode(errors='replace')
        ms=(time.perf_counter()-t)*1000
        if tag: timings[tag].append(ms)
        check(status==expected,f'{route} HTTP {status} esperado {expected}: {str(data)[:300]}')
        print(f'OK {status} {route} [{ms:.1f} ms]')
        return data
    base=[('desde',args.desde),('hasta',args.hasta),('todos_proyectos','true')]
    states=[('estados','Closed'),('estados','Resolved')]
    missing=[('estados','__PRD16_NO_EXISTE__')]
    cat=get('filters-ocupabilidad')
    for field in ('estados','tipos_ticket','proyectos','prioridades','periodos','semanas'):
        check(isinstance(cat.get(field),list),f'Catálogo {field} ausente')
    for field in ('estados','tipos_ticket'):
        vals=cat[field]
        check(len(vals)==len(set(v.lower() for v in vals)),f'Duplicados {field}')
    check('Closed' in cat['estados'] and 'Resolved' in cat['estados'],'No están estados de control')
    print('Catálogo histórico:',cat['estados'],cat['tipos_ticket'])
    def seconds(route,obj):
        if route=='volumen-mensual': return sum(r['segundos_totales'] for r in obj)
        if route=='kpis-ocupabilidad': return obj['segundos_totales']
        return obj['segundos_total_filtrado']
    baseline={route:get(route,base) for route in AGG}
    filtered={route:get(route,base+states) for route in AGG}
    for route in AGG:
        a,b=seconds(route,baseline[route]),seconds(route,filtered[route])
        check(b<=a+0.0001,f'{route} filtro aumenta segundos')
        check(eq(seconds(route,get(route,base+missing)),0),f'{route} Estado inexistente no vacío')
        check(eq(seconds(route,get(route,base+[('estados',' resolved '),('estados','CLOSED'),('estados','Closed')])),b),f'{route}: equivalencia de estados')
        check(eq(seconds(route,get(route,base)),a),f'{route}: aislamiento del baseline')
        check(eq(b,seconds('kpis-ocupabilidad',filtered['kpis-ocupabilidad'])),f'{route}: discrepancia de agregados')
    a=get('kpis-ocupabilidad',base+[states[0]])
    b=get('kpis-ocupabilidad',base+[states[1]])
    union=filtered['kpis-ocupabilidad']
    check(eq(a['segundos_totales']+b['segundos_totales'],union['segundos_totales']),'Unión Estado: segundos')
    check(max(a['total_tickets'],b['total_tickets'])<=union['total_tickets']<=a['total_tickets']+b['total_tickets'],'Unión Estado: tickets')
    # Filtros globales combinados con proyecto/prioridad/periodo.
    if cat['proyectos'] and cat['prioridades']:
        extra=[('todos_proyectos','false'),('proyectos',cat['proyectos'][0]),('prioridad',cat['prioridades'][0]),('periodo',args.desde[:7])]
        combo=[v for v in base if v[0]!='todos_proyectos']+states+extra
        k=get('kpis-ocupabilidad',combo)
        for route in AGG[2:]:
            check(eq(seconds(route,get(route,combo)),k['segundos_totales']),f'Combinados {route}')
    # Explorador: buscar antes de paginar, sumar todas las páginas y abrir un ticket.
    local=base+states+[('buscar_resolutor',args.buscar_resolutor)]
    original=get('tickets',base+[('tamano',1)])
    check(original['total']==original['resumen']['tickets_distintos'],'Resumen original')
    first=get('tickets',local+[('tamano',10)])
    check(first['total']>0,'No hay tickets para el resolutor de control; ajustar parámetros')
    for size in (10,100):
        rows=[]; seen=set()
        for page in range(1,(first['total']+size-1)//size+1):
            r=get('tickets',local+[('pagina',page),('tamano',size)])
            check(r['resumen']==first['resumen'],'Totales cambian con página/tamaño')
            for row in r['items']:
                check(row['Ticket_ID'] not in seen,'Ticket duplicado en páginas')
                seen.add(row['Ticket_ID']); rows.append(row)
        check(len(rows)==first['total'],'Faltan tickets filtrados')
        check(eq(sum(x['Segundos_Totales'] for x in rows),first['resumen']['segundos_totales']),'Sumas de páginas')
    item=first['items'][0]
    tipo=item['Ticket_type']
    ticket=item['Ticket_ID']
    criteria=local+[('tipo_ticket',tipo)]
    selected=get('tickets',criteria+[('buscar_ticket',ticket),('tamano',100)])
    row=next(x for x in selected['items'] if x['Ticket_ID']==ticket)
    d=get('tickets/'+quote(ticket,safe='')+'/intervenciones',criteria)
    check(eq(row['Segundos_Totales'],d['resumen']['segundos_totales']),'Detalle original: segundos')
    check(row['Total_Intervenciones']==len(d['items']),'Detalle original: intervenciones')
    check(row['Total_Resolutores']==d['resumen']['resolutores_distintos'],'Detalle original: resolutores')
    check(all(x['Estado'].lower() in ('closed','resolved') and x['Ticket_type'].lower()==tipo.lower() for x in d['items']),'Detalle filtros')
    check(get('tickets',local+[('tipo_ticket','__PRD16_NO_EXISTE__')])['total']==0,'Tipo inexistente')
    check(get('tickets',base+missing)['total']==0,'Estado inexistente')
    check(get('tickets/'+quote(ticket,safe='')+'/intervenciones',base+missing)['items']==[],'Detalle Estado inexistente')
    # Matriz semanal y detalle con exactamente el mismo contexto.
    w=get('ocupabilidad-resolutores',base+states+[('granularidad','semanal'),('semana_desde',args.semana),('tamano',100)])
    row=next((x for x in w['items'] if x['segundos'].get(args.dia,0)>0),None)
    check(row is not None,'No hay celda positiva en día de control')
    q=base+states+[('resolutor',row['nombre']),('dia',args.dia),('semana_desde',args.semana),('tamano',100)]
    drill=get('drilldown-resolutor',q)
    check(eq(row['segundos'][args.dia],drill['segundos_celda']),'Matriz vs drilldown')
    check(eq(sum(x['segundos_totales'] for x in drill['items']),drill['resumen']['segundos_totales']) if drill['total_paginas']<=1 else True,'Drilldown: sumas')
    drill_search=get('drilldown-resolutor',q+[('buscar_ticket','__NO_EXISTE__')])
    check(eq(drill_search['segundos_celda'],drill['segundos_celda']) and drill_search['total']==0,'Drilldown: búsqueda no altera celda')
    for bad in [[('estados','x'*51)],[('estados','Closed')]*101,
                [('buscar_resolutor','x'*302)],[('tipo_ticket','x'*51)],[('tamano','101')]]:
        get('tickets',bad,422)
    print('VALIDACIÓN HTTP DE LOS DIEZ ENDPOINTS: OK (datos estables durante la prueba).')
    if args.benchmark:
        for label,rng in [('dia',[('desde',args.dia),('hasta',args.dia)]),('mes',base[:2]),('historico',[])]:
            for i in range(3):
                for route in ('kpis-ocupabilidad','tickets'):
                    for filtered_ in (False,True):
                        extra=states if filtered_ else []
                        if filtered_ and route=='tickets': extra=extra+[('buscar_resolutor',args.buscar_resolutor),('tipo_ticket','Task Ticket')]
                        key=f'{label}/{route}/{"filtrado" if filtered_ else "baseline"}'
                        get(route,rng+[('todos_proyectos','true')]+extra,tag=key)
        print('BENCHMARK HTTP (primera observación / mediana / máximo; caché no purgada)')
        for name,values in timings.items():
            print(f'{name}: {values[0]:.1f} / {median(values):.1f} / {max(values):.1f} ms')
if __name__=='__main__':
    main()
