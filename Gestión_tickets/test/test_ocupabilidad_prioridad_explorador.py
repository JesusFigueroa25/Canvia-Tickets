"""Contratos y reglas locales; no ejecuta T-SQL contra SQL Server."""
from datetime import date, datetime
from decimal import Decimal
import re
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.dialects import mssql
from pydantic import ValidationError

from app.controllers import tickets_report_times_controller as controller
from app.repositories import tickets_ocupabilidad_sql as sql
from app.repositories import tickets_ocupabilidad_explorador_sql as explorer
from app.schemas.tickets_report_times_schema import TicketsOcupabilidadFiltros
from app.services import tickets_report_times_service as service


def test_prioridad_opcional_y_normalizada():
    assert TicketsOcupabilidadFiltros().prioridad is None
    assert TicketsOcupabilidadFiltros(prioridad='  ').prioridad is None
    assert TicketsOcupabilidadFiltros(prioridad=' 2-High ').prioridad == '2-High'
    with pytest.raises(ValidationError):
        TicketsOcupabilidadFiltros(prioridad='x'*31)


@pytest.mark.parametrize('tipo', ['resumen','volumen','dimension','opciones'])
def test_prioridad_despues_de_conciliar(tipo):
    q = sql.construir_consulta(tipo, con_prioridad=True, con_proyectos=True, dimension='resolutor')
    assert q.startswith(sql._preparar())
    assert ':prioridad' not in sql._preparar()
    assert q.index('LEFT JOIN #cv_oc_decision m ON e.Fuente') > q.index('INTO #cv_oc_base')
    assert 'm.IdCandidato END' in q
    assert 'INNER JOIN Personal p' in q
    assert set(text(q).compile(dialect=mssql.dialect()).params) == {'grupo','grupo_n1','desde','hasta_exclusiva','ventana','proyectos','prioridad'}


def test_prioridad_heredada_sin_reintroducir_y_manual_autonomo(monkeypatch):
    # Ejecuta el CTE posterior a la conciliación en SQLite, no el motor T-SQL.
    monkeypatch.setattr(sql,'PERSONAL_ACTIVO',(('Especialista A',()),))
    cte = sql._base_personal(incluir_prioridad=True)
    cte = re.sub(r"N(?=')", '', cte).replace('nvarchar(301)','TEXT').replace('#cv_oc_base','efectiva').replace('#cv_oc_decision','decision').replace('dbo.tickets_report_times','report_times')
    cte = cte.replace('COLLATE Latin1_General_100_CI_AI','COLLATE NOCASE').replace('COLLATE DATABASE_DEFAULT','COLLATE NOCASE')
    with sqlite3.connect(':memory:') as db:
        db.executescript('''CREATE TABLE efectiva(Fuente TEXT,Evento_ID INT,Ticket_ID TEXT,Resolutor TEXT,Proyecto TEXT,Dia TEXT,Segundos INT);
CREATE TABLE decision(Actualizacion_ID INT,IdCandidato INT);
CREATE TABLE report_times(Report_Time_ID INT PRIMARY KEY,Prioridad TEXT);
INSERT INTO report_times VALUES(1,'2-High'),(2,'1-Critical'),(3,NULL);
INSERT INTO decision VALUES(1,2),(4,NULL);
INSERT INTO efectiva VALUES('REPORT_TIMES',1,'300-1','Especialista A','P','2026-12-01',3600),('MANUAL_UPDATES',1,'300-2','Especialista A','P','2026-12-01',7200),('MANUAL_UPDATES',4,'300-4','Especialista A','P','2026-12-01',600),('REPORT_TIMES',3,'300-3','Especialista A','P','2026-12-01',300);''')
        rows = db.execute(cte+' SELECT Prioridad,SUM(Segundos),COUNT(*) FROM Base GROUP BY Prioridad ORDER BY Prioridad').fetchall()
        assert rows == [('1-Critical',7200,1),('2-High',3600,1),('Sin especificar',900,2)]
        assert sum(r[1] for r in rows)==11700


@pytest.mark.parametrize('tipo', ['tickets','intervenciones','prioridades'])
def test_explorador_fuente_unica_padron_y_parametros(tipo):
    q = explorer.construir_consulta_explorador(tipo, con_proyectos=True, con_prioridad=True, con_busqueda=tipo=='tickets')
    assert 'tickets_manual_updates' not in q and '#cv_oc_' not in q
    assert 'INNER JOIN Personal p' in q and 'b.PrimeraBD < r.Action_Start_Date' in q
    assert 'r.Action_Start_Date >= :desde' in q and 'r.Action_Start_Date < :hasta_exclusiva' in q
    assert 'r.Prioridad' in q and 'COALESCE(r.Segundos,r.Horas*3600)' in q
    expected={'grupo','grupo_n1','desde','hasta_exclusiva','prioridad','proyectos'}
    if tipo=='tickets':
        expected |= {'offset','tamano','buscar_ticket'}
        assert 'GROUP BY Ticket_ID' in q and 'OFFSET :offset ROWS' in q
        assert 'Action_Start_Date DESC, Report_Time_ID DESC' in q
    elif tipo=='intervenciones':
        expected.add('ticket_id')
        assert all('r.'+c in q for c in explorer.DETALLE)
    assert set(text(q).compile(dialect=mssql.dialect()).params)==expected


class FakeResult:
    def mappings(self): return self
    def all(self): return []


class FakeDB:
    def execute(self, query, params=None):
        if params is not None: self.query,self.params=query,params
        return FakeResult()


def test_explorador_parametros_busqueda_literal_y_rango():
    db=FakeDB()
    f=TicketsOcupabilidadFiltros(desde=date(2026,12,1),hasta=date(2026,12,13),prioridad="2-High",proyectos=['P'])
    explorer.consultar_explorador(db,f,'tickets',pagina=2,tamano=10,buscar_ticket="%'_")
    assert db.params['offset']==10 and db.params['hasta_exclusiva']==date(2026,12,14)
    assert db.params['buscar_ticket']=="%'_" and "%'_" not in str(db.query)
    assert db.params['prioridad']=='2-High' and db.params['proyectos']==['P']


def test_rango_vacio_no_consulta():
    f=TicketsOcupabilidadFiltros(desde=date(2026,12,1),hasta=date(2026,12,13),periodo='2026-11')
    assert explorer.consultar_explorador(None,f,'tickets')==[]


@pytest.fixture
def client():
    app=FastAPI();app.include_router(controller.router)
    app.dependency_overrides[controller.get_sqlserver_db]=lambda:None
    return TestClient(app)


BASE='/tickets-report-times/ocupabilidad/'
NOW=datetime(2026,12,1,12)
META=dict(Ticket_ID='300-1', Ticket_type='Incident',Fecha_Creacion=NOW, Prioridad='2-High', Estado='Closed')


def test_http_nueve_rutas_y_validaciones(client):
    paths=client.get('/openapi.json').json()['paths']
    assert len([p for p in paths if p.startswith(BASE)])==9
    assert '/tickets-report-times/volumen-mensual' in paths
    assert client.get(BASE+'tickets?tamano=101').status_code==422
    assert client.get(BASE+'tickets?prioridad='+('x'*31)).status_code==422
    assert client.get(BASE+'tickets/'+('x'*21)+'/intervenciones').status_code==422


def test_http_catalogo_union_sin_duplicar_proyectos(client,monkeypatch):
    monkeypatch.setattr(service.repository,'obtener_opciones_ocupabilidad',lambda *_:[dict(proyecto='P',fecha_min=NOW.date(),fecha_max=NOW.date(),prioridad=p) for p in ['2-High','3-Medium']])
    monkeypatch.setattr(service.repository,'obtener_prioridades_explorador_ocupabilidad',lambda *_:[{'prioridad':'1-Critical'}])
    r=client.get(BASE+'filters-ocupabilidad').json()
    assert r['proyectos']==['P'] and r['prioridades']==['1-Critical','2-High','3-Medium']


def test_http_lista_y_detalle_concilian(client,monkeypatch):
    def lista(db,f,pagina,tamano,buscar):
        assert f.prioridad=='2-High' and f.proyectos==['P'] and buscar=='300-1'
        return [dict(META,Report_Time_ID_Representante=2,Total_Intervenciones=2,Total_Resolutores=2,Segundos_Totales=Decimal('4466'),Primera_Accion=NOW,Ultimo_Inicio=NOW,resumen_tickets=1,resumen_intervenciones=2,resumen_resolutores=2,resumen_segundos=4466)]
    def detalle(db,f,ticket):
        assert ticket=='300-1' and f.prioridad=='2-High' and f.proyectos==['P']
        return [dict(META,Report_Time_ID=i,Action_Start_Date=NOW,Action_End_Date=None,Segundos=s,Minutos=None,Horas=h,Segundos_Calculo=s,ResolutorCanonico=n) for i,s,h,n in [(1,75,.02,'A'),(2,4391,1.22,'B')]]
    monkeypatch.setattr(service.repository,'obtener_tickets_ocupabilidad',lista)
    monkeypatch.setattr(service.repository,'obtener_intervenciones_ocupabilidad',detalle)
    qs='?prioridad=2-High&proyectos=P'
    a=client.get(BASE+'tickets'+qs+'&buscar_ticket=300-1');b=client.get(BASE+'tickets/300-1/intervenciones'+qs)
    assert a.status_code==b.status_code==200,(a.text,b.text)
    a,b=a.json(),b.json()
    assert a['total']==1 and len(a['items'])==1 and len(b['items'])==2
    assert a['resumen']==b['resumen']
    assert a['items'][0]['Horas_Totales']==1.24 and a['items'][0]['Segundos_Totales']==4466


def test_pagina_fuera_de_rango_conserva_resumen(monkeypatch):
    monkeypatch.setattr(service.repository,'obtener_tickets_ocupabilidad',lambda *_:[dict(Ticket_ID=None,resumen_tickets=1,resumen_intervenciones=2,resumen_resolutores=2,resumen_segundos=4466)])
    r=service.obtener_tickets_ocupabilidad(None,TicketsOcupabilidadFiltros(),2,25)
    assert r['items']==[] and r['total']==1 and r['total_paginas']==1


def test_filtro_analitico_no_usa_cache_no_verificada(client,monkeypatch):
    def prohibido(*args,**kwargs): pytest.fail('No debe usar caché con prioridad hasta validar sus claves')
    monkeypatch.setattr(controller,'cached_consolidated_read',prohibido)
    monkeypatch.setattr(service,'cached_consolidated_read',prohibido)
    def filas(db,f,*args):
        assert f.prioridad=='2-High'
        return []
    for n in ['obtener_kpis_ocupabilidad','obtener_volumen_mensual_ocupabilidad','obtener_dimension_ocupabilidad']:
        monkeypatch.setattr(service.repository,n,filas)
    for ruta in ['kpis-ocupabilidad','volumen-mensual','ocupabilidad-resolutores','ocupabilidad-proyectos','ocupabilidad-resolutores-grafico','ocupabilidad-proyectos-grafico']:
        r=client.get(BASE+ruta+'?prioridad=2-High&desde=2026-12-01&hasta=2026-12-13')
        assert r.status_code==200,(ruta,r.text)
