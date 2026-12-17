"""Validación HTTP de solo lectura. Ejecutar desde Gestión_tickets.
Usar --referencia solo si el conjunto 01–13/12/2026 no cambió por importaciones.
"""
import argparse
import json
import os
import time
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from decimal import Decimal

p=argparse.ArgumentParser()
p.add_argument('--base-url',default='http://127.0.0.1:8080')
p.add_argument('--desde',default='2026-12-01')
p.add_argument('--hasta',default='2026-12-13')
p.add_argument('--referencia',action='store_true')
p.add_argument('--timeout',type=float,default=90)
p.add_argument('--proyecto',action='append',default=[])
p.add_argument('--periodo',default=None)
a=p.parse_args()
base=a.base_url.rstrip('/')+'/tickets-report-times/ocupabilidad/'
globales={'desde':a.desde,'hasta':a.hasta,'todos_proyectos':str(not a.proyecto).lower()}
if a.proyecto: globales['proyectos']=a.proyecto
if a.periodo: globales['periodo']=a.periodo
if a.referencia and (a.desde!='2026-12-01' or a.hasta!='2026-12-13' or a.proyecto or a.periodo):
    p.error('--referencia exige el rango original, todos los proyectos y ningún mes activo')
headers={'Accept':'application/json'}
if os.getenv('CANVIA_TEST_TOKEN'): headers['Authorization']='Bearer '+os.environ['CANVIA_TEST_TOKEN']
llamadas=[]

def get(path, params=None, status=200):
    url=base+path+('?' + urlencode(params,doseq=True) if params else '')
    start=time.perf_counter()
    try:
        with urlopen(Request(url,headers=headers),timeout=a.timeout) as r:
            code=r.status; result=json.load(r)
    except HTTPError as e:
        code=e.code; result=e.read().decode('utf-8',errors='replace')
    elapsed=time.perf_counter()-start
    llamadas.append((path,code,elapsed))
    print(f'{code} {elapsed:.3f}s {path}',flush=True)
    assert code==status,(path,code,result)
    return result


def sec(x): return Decimal(str(x))
def eq(x,y,desc):
    assert abs(sec(x)-sec(y))<=Decimal('0.01'), (desc,x,y)

opts=get('filters-ocupabilidad')
prioridades=opts['prioridades']; assert len(prioridades)==len(set(prioridades))
print('Catálogo:',prioridades)
all_k=get('kpis-ocupabilidad',globales)
all_e=get('tickets',dict(globales,pagina=1,tamano=25))
print('Analítico:',all_k)
print('Explorador:',all_e['resumen'])
assert len({r['Ticket_ID'] for r in all_e['items']})==len(all_e['items'])
assert all_e['total']==all_e['resumen']['tickets_distintos']
assert all_e['total_paginas']==(all_e['total']+24)//25
if all_e['total']>25:
    second=get('tickets',dict(globales,pagina=2,tamano=25))
    assert not ({r['Ticket_ID'] for r in second['items']} & {r['Ticket_ID'] for r in all_e['items']})
    assert second['resumen']==all_e['resumen']
if all_e['items']:
    row=all_e['items'][0]; tid=row['Ticket_ID']
    detail=get('tickets/'+quote(tid,safe='')+'/intervenciones',globales)
    assert all(r['Ticket_ID']==tid for r in detail['items'])
    assert len({r['Report_Time_ID'] for r in detail['items']})==len(detail['items'])
    assert len(detail['items'])==row['Total_Intervenciones']
    eq(detail['resumen']['segundos_totales'],row['Segundos_Totales'],'listado/detalle')
    eq(sum((sec(r['Segundos_Calculo']) for r in detail['items']),Decimal(0)),row['Segundos_Totales'],'suma acciones')
    searched=get('tickets',dict(globales,buscar_ticket=tid,pagina=1,tamano=100))
    assert any(r['Ticket_ID']==tid for r in searched['items'])
empty=get('tickets',dict(globales,buscar_ticket='__NO_EXISTE__'))
assert empty['total']==0 and empty['items']==[]
get('tickets',dict(globales,tamano=101),422)
get('tickets',dict(globales,prioridad='x'*31),422)

# Reconciliar prioridades sin sumar tickets distintos (pueden repetirse entre categorías).
ks=Decimal(0); es=Decimal(0); eventos=0
reference={'1-Critical':4391,'2-High':750882,'3-Medium':3790587,'4-Low':1402463}
for prioridad in prioridades:
    f=dict(globales,prioridad=prioridad)
    k=get('kpis-ocupabilidad',f); e=get('tickets',dict(f,pagina=1,tamano=25))
    assert all(r['Prioridad'].strip().casefold()==prioridad.strip().casefold() for r in e['items'])
    ks+=sec(k['segundos_totales']); es+=sec(e['resumen']['segundos_totales']); eventos+=e['resumen']['intervenciones']
    for path in ('ocupabilidad-resolutores','ocupabilidad-proyectos','ocupabilidad-resolutores-grafico','ocupabilidad-proyectos-grafico'):
        v=get(path,f)
        eq(v['segundos_total_filtrado'],k['segundos_totales'],path+' '+prioridad)
    vol=get('volumen-mensual',f)
    # El volumen histórico ignora el mes activo; conciliar solo ese mes si aplica.
    eq(sum((sec(r['segundos_totales']) for r in vol if not a.periodo or r['periodo']==a.periodo),Decimal(0)),k['segundos_totales'],'volumen '+prioridad)
    if a.referencia: eq(k['segundos_totales'],reference.get(prioridad,0),'referencia analítica '+prioridad)
    print(f'  {prioridad}: analítico {k["horas_totales"]} h, explorador {e["resumen"]["horas_totales"]} h')
eq(ks,all_k['segundos_totales'],'partición analítica')
eq(es,all_e['resumen']['segundos_totales'],'partición explorador')
assert eventos==all_e['resumen']['intervenciones']
if a.referencia:
    eq(all_k['segundos_totales'],5948323,'SQL A02')
    assert all_k['total_tickets']==1050 and all_k['total_resolutores']==25
    assert all_e['total']==1050 and all_e['resumen']['intervenciones']==1402
    # E02 reportó 1842.4494 h; no publicó los segundos exactos, comparar redondeo.
    eq(all_e['resumen']['horas_totales'],1842.45,'SQL E02')
    example=get('tickets/300-357607/intervenciones',dict(globales,prioridad='1-Critical'))
    assert len(example['items'])==1
    eq(example['resumen']['segundos_totales'],4391,'ticket ejemplo con padrón')
print(f'OK: {len(llamadas)} solicitudes; suma de tiempos HTTP={sum(x[2] for x in llamadas):.2f}s')
