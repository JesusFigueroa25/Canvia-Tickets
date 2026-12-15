"""Pruebas de regresión sin SQL Server, importaciones ni llamadas a OpenAI."""
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.dialects import mssql
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.controllers import (
    incident_consolidated_controller as ic,
    requirement_consolidated_controller as rc,
    task_consolidated_controller as tc,
)
from app.core.cache import DashboardCache, dashboard_cache
from app.core.cache_dependencies import invalidate_sources_safely_after_commit
from app.core.config import settings
from app.database.sqlserver import get_sqlserver_db
from app.models.incident_consolidated_model import IncidentConsolidated
from app.models.requirement_consolidated_model import RequirementConsolidated
from app.models.task_consolidated_model import TaskConsolidated
from app.repositories import (
    incident_consolidated_repository as ir,
    requirement_consolidated_repository as rr,
    task_consolidated_repository as tr,
    incident_consolidated_ai_repository as ia,
)
from app.schemas.consolidated_import_schema import (
    IncidentConsolidatedDashboardFilters as IF,
    RequirementConsolidatedDashboardFilters as RF,
)
from app.schemas.task_consolidated_schema import TaskConsolidatedDashboardFilters as TF
from app.schemas.incident_consolidated_ai_schema import DiagnosticoTendenciasIAIn
from app.schemas.incident_report_ai_schema import SolicitudR01
from app.services import requirement_consolidated_service as rs
from app.services.consolidated_dashboard_cache import cached_consolidated_read

A = 'BASE DE DATOS Y EBS'
B = 'N1 Cross Enterprise Data & SAP Platforms'
C = 'OTRA TORRE'
CASOS = [(IF, ir, IncidentConsolidated, ic, 'incident_consolidated'),
         (RF, rr, RequirementConsolidated, rc, 'requirement_consolidated'),
         (TF, tr, TaskConsolidated, tc, 'task_consolidated')]

@pytest.fixture
def engine():
    eng = create_engine('sqlite://', poolclass=StaticPool,
                        connect_args={'check_same_thread': False})
    @event.listens_for(eng, 'connect')
    def funciones(conn, _):
        conn.create_function('year', 1, lambda v: int(v[:4]) if v else None)
        conn.create_function('month', 1, lambda v: int(v[5:7]) if v else None)
    filas = [('1', A, 'P1', 'Ana', '1-Critical', '2026-11-02', 'DBA'),
             ('2', B, 'P2', 'Ana', '3-Medium', '2026-11-16', 'N1'),
             ('3', C, 'P1', 'Ana', '3-Medium', '2026-11-18', 'OTRO'),
             ('4', None, 'P3', 'Ana', '3-Medium', '2026-11-19', 'OTRO'),
             ('5', B, 'P2', 'Ana', '3-Medium', '2026-10-25', 'N1'),
             ('6', ' '+A+' ', 'P2', 'Ana', '3-Medium', '2026-11-20', 'DBA')]
    with eng.begin() as conn:
        for _, _, modelo, _, _ in CASOS:
            tabla = modelo.__tablename__
            conn.exec_driver_sql(f'CREATE TABLE {tabla} (Ticket_ID TEXT PRIMARY KEY, Grupo_Resolutor TEXT, Proyecto TEXT, Nombre_Resolutor TEXT, Prioridad TEXT, Fecha_Apertura TEXT, Categorizacion_Nivel_3 TEXT)')
            conn.exec_driver_sql(f'INSERT INTO {tabla} VALUES (?,?,?,?,?,?,?)', filas)
    yield eng
    eng.dispose()

@pytest.mark.parametrize('schema,repo,modelo,controller,namespace', CASOS)
def test_normalizacion(schema, repo, modelo, controller, namespace):
    assert schema(grupo_resolutor=A).model_dump() == schema(grupo_resolutor=[A, ' '+A+' ']).model_dump()
    assert schema(grupo_resolutor=[B, A, B]).model_dump() == schema(grupo_resolutor=[A, B]).model_dump()
    assert schema(grupo_resolutor=[]).grupo_resolutor is None
    assert schema(grupo_resolutor=[' ']).grupo_resolutor is None
    assert schema(grupo_resolutor='GRUPO, CON COMA').grupo_resolutor == 'GRUPO, CON COMA'
    with pytest.raises(ValidationError):
        schema(grupo_resolutor=[A]*201)

@pytest.mark.parametrize('schema,repo,modelo,controller,namespace', CASOS)
def test_union_sql_y_filtros(engine, schema, repo, modelo, controller, namespace):
    def ids(grupo=None, **extra):
        f = schema(grupo_resolutor=grupo, desde=date(2026,11,1), hasta=date(2026,11,30), **extra)
        q = repo.aplicar_filtros_dashboard(select(modelo.Ticket_ID), f)
        with Session(engine) as db:
            return set(db.scalars(q))
    assert ids() == {'1','2','3','4','6'}
    assert ids(A) == {'1','6'}
    assert ids(B) == {'2'}
    assert ids([A,B,B]) == ids(A) | ids(B)
    assert ids([A,B], proyecto='P2') == {'2','6'}
    assert ids([A,B], prioridad='1-Critical') == {'1'}
    assert ids('INEXISTENTE') == set()
    q = repo.aplicar_filtros_dashboard(select(modelo.Ticket_ID), schema(grupo_resolutor=[A,B]))
    sql = q.compile(dialect=mssql.dialect(), compile_kwargs={'render_postcompile': True})
    assert ' IN (' in str(sql) and {A,B}.issubset(set(sql.params.values()))

@pytest.mark.parametrize('schema,repo,modelo,controller,namespace', CASOS)
def test_http_real_kpis_y_volumen(engine, monkeypatch, schema, repo, modelo, controller, namespace):
    monkeypatch.setattr(dashboard_cache, 'enabled', False)
    app = FastAPI()
    app.include_router(controller.router)
    def db_local():
        with Session(engine) as db:
            yield db
    app.dependency_overrides[get_sqlserver_db] = db_local
    with TestClient(app) as client:
        base = controller.router.prefix
        fechas = [('desde','2026-11-01'),('hasta','2026-11-30')]
        def get(endpoint, grupos):
            resp = client.get(base+endpoint, params=fechas+[('grupo_resolutor', g) for g in grupos])
            assert resp.status_code == 200, resp.text
            return resp.json()
        assert get('/kpis',[])['total_tickets'] == 5
        assert get('/kpis',[A])['total_tickets'] == 2
        assert get('/kpis',[B])['total_tickets'] == 1
        doble = get('/kpis',[A,B])
        assert doble['total_tickets'] == 3 and doble['total_proyectos'] == 2
        assert doble['alta_criticidad'] == 1
        assert doble == get('/kpis',[B,A,A])
        assert get('/kpis',['INEXISTENTE'])['total_tickets'] == 0
        assert sum(v['tickets'] for v in get('/volumen-mensual',[A,B])) == 3
        assert sum(v['cantidad'] for v in get('/proyectos',[A,B])) == 3
        assert client.get(base+'/kpis', params=[('grupo_resolutor',A)]*201).status_code == 422

@pytest.mark.parametrize('schema,repo,modelo,controller,namespace', CASOS)
def test_cache_normalizada_e_invalidacion(monkeypatch, schema, repo, modelo, controller, namespace):
    for key in ('CANVIA_CACHE_CONSOLIDATED_LOCAL_COHERENCE','CANVIA_CACHE_PHASE13_LOCAL_COHERENCE'):
        monkeypatch.setattr(settings,key,True)
    db = SimpleNamespace(info={'consolidated_cache_scope':'test','phase13_cache_scope':'test'},
                         get_bind=lambda:'db', new=[], dirty=[], deleted=[], in_transaction=lambda:False)
    cache = DashboardCache(enabled=True, modules={namespace}, max_entries=20)
    load = Mock(return_value={'total':1})
    def leer(g):
        return cached_consolidated_read(db,namespace,'kpis',schema(grupo_resolutor=g),{},load,cache=cache)
    leer([A,B]);leer([B,A,B]);assert load.call_count==1
    leer(A);leer([A]);assert load.call_count==2
    leer(None);leer([]);assert load.call_count==3
    invalidate_sources_safely_after_commit(namespace,cache=cache)
    leer([B,A]);assert load.call_count==4


def test_ia_mismo_universo(engine):
    f = IF(grupo_resolutor=[B,A],desde=date(2026,11,1),hasta=date(2026,11,30))
    q = ia._consulta_filtrada([IncidentConsolidated.Ticket_ID], f)
    with Session(engine) as db:
        assert set(db.scalars(q)) == {'1','2','6'}
    copia = ia._filtros_meses(f,date(2026,11,1),date(2026,12,1))
    assert copia.grupo_resolutor == f.grupo_resolutor
    assert DiagnosticoTendenciasIAIn(filtros={'grupo_resolutor':[B,A]}).filtros.grupo_resolutor == [A,B]
    solicitud = SolicitudR01(reporte='R01', filtros={'grupo_resolutor':[B,A]},
                            datos={'volumen':[], 'disponibilidad':{'fecha_min':None,'fecha_max':None}})
    assert solicitud.filtros.grupo_resolutor == [A,B]


def test_ocupabilidad_top_dba(engine):
    f=RF(grupo_resolutor=[B,A], desde=date(2026,11,1), hasta=date(2026,11,30))
    with Session(engine) as db:
        general = rr.obtener_tipos(db,f)
        assert {r['tipo_requerimiento'] for r in general} == {'DBA','N1'}
        elegido = rs._ocup_resolver_filtros_tipos(db,f)
        assert elegido.tipo_requerimiento == ['DBA']
        assert elegido.grupo_resolutor == f.grupo_resolutor
        fuera = rs._ocup_resolver_filtros_tipos(db,RF(grupo_resolutor=[B,C]))
        assert fuera.tipo_requerimiento == []
