"""Validación HTTP de N1 CEDSP. Solo GET; no modifica SQL ni invalida caché.
Ejecutar con el backend local iniciado. Python 3.10+, sin dependencias externas.
"""
import argparse
import hashlib
import json
import math
import os
import sys
from datetime import date, datetime
from pathlib import Path
from time import perf_counter
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SAP = 'APLICACIONES SAP'
BD = 'BASE DE DATOS Y EBS'
TOWER = 'N1 Cross Enterprise Data & SAP Platforms'
ENDPOINTS = ('filters', 'kpis', 'volumen-mensual', 'tiempos-resolutores-matriz',
             'tiempos-proyectos-matriz', 'explorador-tickets')
BASELINE = dict(total_tickets=8390, total_intervenciones=9811,
                segundos_totales=37935321, total_resolutores=11, total_proyectos=60,
                meses_con_actividad=12, tickets_acumulados_mes=8424,
                promedio_tickets=702, horas_totales=37935321/3600,
                promedio_horas=37935321/3600/12)

def close(a,b):
    return math.isclose(a,b,rel_tol=0,abs_tol=1e-5)

def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                          separators=(',', ':')).encode()).hexdigest()

def months(a,b):
    return [f'{i//12:04d}-{i%12+1:02d}' for i in range(a.year*12+a.month-1,b.year*12+b.month)]

class Validator:
    def __init__(self,args):
        self.args=args; self.results=[]; self.requests=[]; self.baseline={}
    def check(self,name,ok,detail=''):
        status='PASS' if ok else 'FAIL'
        self.results.append(dict(name=name,status=status,detail=detail))
        print(f'[{status}] {name}' + (f' | {detail}' if detail else ''),flush=True)
    def get(self,endpoint,params=None,expected=200,label=None):
        url=self.args.base.rstrip('/')+'/'+endpoint
        if params: url+='?'+urlencode(params,doseq=True)
        headers={'Accept':'application/json'}
        if os.getenv('CANVIA_TEST_TOKEN'): headers['Authorization']='Bearer '+os.environ['CANVIA_TEST_TOKEN']
        start=perf_counter()
        try:
            with urlopen(Request(url,headers=headers),timeout=self.args.timeout) as r:
                status=r.status; data=json.load(r)
        except HTTPError as e:
            status=e.code; data=None; e.close()
        ms=round((perf_counter()-start)*1000,2)
        self.requests.append(dict(endpoint=endpoint,scenario=label or endpoint,status=status,ms=ms,
                                  sha256=digest(data) if data is not None else None))
        self.check(f'HTTP {label or endpoint}',status==expected,f'{status} ({ms:.2f} ms), esperado {expected}')
        if status!=expected: raise RuntimeError(f'HTTP inesperado en {label or endpoint}')
        return data
    def summary(self,name,r,k):
        pairs={'tickets_distintos':'total_tickets','acciones':'total_intervenciones',
               'segundos_totales':'segundos_totales','horas_totales':'horas_totales',
               'proyectos_distintos':'total_proyectos','resolutores_distintos':'total_resolutores'}
        self.check(name, all(close(r[a],k[b]) for a,b in pairs.items()))
    def volume(self,name,v,k,periods):
        self.check(name+' calendario',[x['periodo'] for x in v]==periods)
        self.check(name+' segundos',close(sum(x['segundos_totales'] for x in v),k['segundos_totales']))
        self.check(name+' intervenciones',sum(x['acciones'] for x in v)==k['total_intervenciones'])
        self.check(name+' tickets mensuales',sum(x['tickets'] for x in v)==k['tickets_acumulados_mes'])
        self.check(name+' conversion horas',all(close(x['horas_totales'],x['segundos_totales']/3600) for x in v))
    def matrix(self,m,k,v,dimension,periods):
        self.check(dimension+' dimension y filas',m['dimension']==dimension and m['periodos']==periods and m['total']==len(m['filas']) and len({r['clave'] for r in m['filas']})==m['total'])
        self.summary(dimension+' resumen global',m['resumen'],k)
        self.check(dimension+' totales mensuales iguales al volumen',m['totales_mensuales']==v)
        self.check(dimension+' calendario y acumulado de cada fila',all([c['periodo'] for c in r['mensual']]==periods and r['tickets_acumulados_mes']==sum(c['tickets'] for c in r['mensual']) and r['total']['tickets_distintos']<=r['tickets_acumulados_mes'] and close(r['total']['segundos_totales'],sum(c['segundos_totales'] for c in r['mensual'])) and r['total']['acciones']==sum(c['acciones'] for c in r['mensual']) for r in m['filas']))
        self.check(dimension+' segundos e intervenciones por columna',all(close(sum(r['mensual'][i]['segundos_totales'] for r in m['filas']),p['segundos_totales']) and sum(r['mensual'][i]['acciones'] for r in m['filas'])==p['acciones'] for i,p in enumerate(v)))
        self.check(dimension+' conteos acumulados independientes',m['tickets_acumulados_mes']==k['tickets_acumulados_mes'] and m['tickets_acumulados_celdas']==sum(r['tickets_acumulados_mes'] for r in m['filas']) and m['tickets_acumulados_celdas']>=m['tickets_acumulados_mes']>=k['total_tickets'])
    def page(self,name,e):
        items=e['items']; total=e['total']; size=e['tamano']; page=e['pagina']
        keys=[(r['Action_Start_Date'],r['Report_Time_ID']) for r in items]
        self.check(name+' paginacion',total==e['resumen']['acciones'] and e['total_paginas']==(total+size-1)//size and len(items)==min(size,max(0,total-(page-1)*size)))
        self.check(name+' orden e IDs',keys==sorted(keys,reverse=True) and len({r['Report_Time_ID'] for r in items})==len(items))
        self.check(name+' tiempos y trazabilidad',all(close(r['Segundos'],r['Segundos_Originales'] if r['Segundos_Originales'] is not None else r['Horas_Originales']*3600) and close(r['Minutos'],r['Segundos']/60) and close(r['Horas'],r['Segundos']/3600) and r['Grupo_Resolutor']==r['grupo_resolutor_original'] for r in items))
    def run(self):
        f=self.get('filters',label='filters dinamico')
        self.check('Catalogo oficial',f['torre_n1']==TOWER and set(f['grupos_resolutores'])=={SAP,BD} and set(f['grupos_predeterminados'])=={SAP,BD} and {p['id'] for p in f['resolutores']}==set(range(1,12)) and sum(p['torre_operativa']==SAP for p in f['resolutores'])==6 and sum(p['torre_operativa']==BD for p in f['resolutores'])==5)
        self.check('Fechas dinamicas',f['fecha_min'] is not None and f['fecha_max'] is not None and f['desde_predeterminado']==date.fromisoformat(f['fecha_min']).replace(day=1).isoformat() and f['hasta_predeterminado']==f['fecha_max'])
        q={'desde':self.args.desde,'hasta':self.args.hasta,'todos_proyectos':'true'}
        periods=months(date.fromisoformat(q['desde']),date.fromisoformat(q['hasta']))
        data={}
        for endpoint in ENDPOINTS:
            data[endpoint]=self.get(endpoint,q)
            if endpoint!='explorador-tickets':
                again=self.get(endpoint,q,label=endpoint+' repetido')
                self.check(endpoint+' respuesta identica',digest(data[endpoint])==digest(again))
        f=data['filters']; k=data['kpis']; v=data['volumen-mensual']; r=data['tiempos-resolutores-matriz']; p=data['tiempos-proyectos-matriz']; e=data['explorador-tickets']
        self.check('Fechas explicitas',all(x['desde']==q['desde'] and x['hasta']==q['hasta'] for x in (f,k,r,p)))
        self.check('Filtros vs proyectos de matriz',set(f['proyectos'])=={row['clave'] for row in p['filas']})
        self.check('KPIs formulas',close(k['horas_totales'],k['segundos_totales']/3600) and k['meses_con_actividad']==sum(x['acciones']>0 for x in v) and close(k['promedio_tickets'],k['tickets_acumulados_mes']/max(1,k['meses_con_actividad'])) and close(k['promedio_horas'],k['horas_totales']/max(1,k['meses_con_actividad'])) and close(k['promedio_segundos'],k['segundos_totales']/max(1,k['meses_con_actividad'])))
        self.volume('Volumen',v,k,periods)
        self.matrix(r,k,v,'resolutor',periods); self.matrix(p,k,v,'proyecto',periods)
        self.check('11 filas del catalogo y proyectos distintos',r['total']==11 and {x['resolutor_id'] for x in r['filas']}==set(range(1,12)) and p['total']==k['total_proyectos'])
        self.summary('Explorador resumen global',e['resumen'],k); self.page('Explorador inicial',e)
        if (self.args.desde,self.args.hasta)==('2026-01-01','2026-12-13'):
            self.baseline={field:dict(expected=val,actual=k[field],match=close(val,k[field])) for field,val in BASELINE.items()}
            ok=all(x['match'] for x in self.baseline.values())
            if ok or self.args.estricto: self.check('Linea base SQL historica',ok)
            else:
                print('[WARN] Linea base historica distinta; comprobar si hubo nuevas importaciones.')
                self.results.append(dict(name='Linea base SQL historica',status='WARN',detail='Comparar con SQL actualizado'))
            for key,x in self.baseline.items(): print(f'  {key}: {x["actual"]} (SQL historico: {x["expected"]})')
        # Partición por torre: segundos y acciones aditivos; tickets no necesariamente.
        tower_k=[]
        for tower,ids in ((SAP,set(range(1,7))),(BD,set(range(7,12)))):
            tq={**q,'grupo_resolutor':tower}
            tf=self.get('filters',tq,label='filters '+tower)
            tk=self.get('kpis',tq,label='kpis '+tower)
            tr=self.get('tiempos-resolutores-matriz',tq,label='matriz '+tower)
            self.check(tower+' catalogo y matriz',{x['id'] for x in tf['resolutores']}==ids and {x['resolutor_id'] for x in tr['filas']}==ids and tk['total_resolutores']<=len(ids))
            self.summary(tower+' resumen',tr['resumen'],tk); tower_k.append(tk)
        self.check('Torres particion de acciones y segundos',sum(x['total_intervenciones'] for x in tower_k)==k['total_intervenciones'] and close(sum(x['segundos_totales'] for x in tower_k),k['segundos_totales']) and sum(x['total_resolutores'] for x in tower_k)==k['total_resolutores'])
        multi=self.get('kpis',{**q,'grupo_resolutor':[BD,SAP]},label='dos torres orden invertido')
        self.check('Seleccion multiple de torres',multi==k)
        if p['filas']:
            row=p['filas'][0]; pq={'desde':q['desde'],'hasta':q['hasta'],'proyectos':row['clave']}
            pk=self.get('kpis',pq,label='kpis proyecto individual'); self.summary('Filtro proyecto vs fila',row['total'],pk)
        if e['items']:
            page2=self.get('explorador-tickets',{**q,'pagina':2},label='explorador pagina 2'); self.page('Explorador pagina 2',page2)
            self.check('Paginas sin IDs repetidos y mismo resumen',not ({x['Report_Time_ID'] for x in e['items']}&{x['Report_Time_ID'] for x in page2['items']}) and e['resumen']==page2['resumen'])
            sample=e['items'][0]; rid=sample['resolutor_id']; month=sample['Action_Start_Date'][:7]
            local=self.get('explorador-tickets',{**q,'resolutor_id':rid,'periodo':month},label='explorador resolutor y mes')
            cell=next(c for row in r['filas'] if row['resolutor_id']==rid for c in row['mensual'] if c['periodo']==month)
            self.page('Explorador local',local)
            self.check('Explorador local vs celda',local['resumen']['tickets_distintos']==cell['tickets'] and local['total']==cell['acciones'] and close(local['resumen']['segundos_totales'],cell['segundos_totales']) and all(x['resolutor_id']==rid and x['Action_Start_Date'][:7]==month for x in local['items']))
            search=self.get('explorador-tickets',{**q,'resolutor_id':rid,'periodo':month,'buscar_ticket':sample['Ticket_ID']},label='busqueda ticket')
            self.page('Busqueda ticket',search); self.check('Busqueda devuelve ticket solicitado',search['total']>=1 and all(sample['Ticket_ID'].casefold() in x['Ticket_ID'].casefold() for x in search['items']))
        # Rango vacío garantizado por un proyecto que no figura en catálogo del rango.
        empty='__N1_CEDSP_VALIDACION_SIN_PROYECTO__'
        if empty not in f['proyectos']:
            z=self.get('kpis',{'desde':q['desde'],'hasta':q['hasta'],'proyectos':empty},label='kpis sin resultados')
            self.check('KPIs vacios',all(z[x]==0 for x in BASELINE))
        for endpoint,params,label in [
            ('kpis',{'desde':'2026-12-14','hasta':'2026-01-01'},'rango invertido'),
            ('kpis',{'grupo_resolutor':'NO EXISTE'},'torre invalida'),
            ('kpis',{'todos_proyectos':'true','proyectos':'X'},'proyectos contradictorios'),
            ('kpis',{'desde':'2000-01-01','hasta':'2026-12-13'},'rango mayor a 120 meses'),
            ('explorador-tickets',{'tamano':101},'tamano invalido'),
            ('explorador-tickets',{'periodo':'2026-13'},'periodo invalido'),
            ('explorador-tickets',{'grupo_resolutor':SAP,'resolutor_id':11},'resolutor fuera de torre')]:
            self.get(endpoint,params,expected=422,label=label)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',default='http://127.0.0.1:8080/n1-cedsp')
    parser.add_argument('--desde',default='2026-01-01'); parser.add_argument('--hasta',default='2026-12-13')
    parser.add_argument('--timeout',type=int,default=120)
    parser.add_argument('--estricto',action='store_true',help='Falla si difiere de la linea base SQL historica')
    parser.add_argument('--salida',type=Path,default=Path('N1-CEDSP-Validacion-Endpoints.json'))
    a=parser.parse_args(); v=Validator(a)
    try:
        if date.fromisoformat(a.desde)>date.fromisoformat(a.hasta): raise ValueError('Rango invertido')
        v.run()
    except Exception as exc:
        v.check('Ejecucion interrumpida',False,f'{type(exc).__name__}: {exc}')
    totals={s:sum(x['status']==s for x in v.results) for s in ('PASS','FAIL','WARN')}
    report=dict(fecha=datetime.now().isoformat(),desde=a.desde,hasta=a.hasta,totales=totals,
                pruebas=v.results,solicitudes=v.requests,linea_base=v.baseline)
    a.salida.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print('\nRESUMEN:',totals,'| Solicitudes:',len(v.requests),'| Reporte:',a.salida)
    return int(totals['FAIL']>0)

if __name__=='__main__': sys.exit(main())
