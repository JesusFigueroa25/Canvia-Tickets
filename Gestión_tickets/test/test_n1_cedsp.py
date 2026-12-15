"""Pruebas sintéticas sin acceso a la base productiva.

SQLite reproduce las operaciones relacionales; las collations se emulan.
La compilación MSSQL no reemplaza la ejecución real de validar_n1_cedsp.sql.
Ejecutar desde Gestión_tickets: python -m pytest test/test_n1_cedsp.py -q
"""
from datetime import date, datetime
from decimal import Decimal
import unicodedata

import pytest
from pydantic import ValidationError
from sqlalchemy import (Column, DateTime, Integer, MetaData, Numeric, String,
                        Table, create_engine, event, select)
from sqlalchemy.dialects import mssql
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.core.n1_cedsp_catalog import CATALOGO, SAP, BD_EBS, TORRE_N1
from app.repositories import n1_cedsp_repository as repo
from app.schemas.n1_cedsp_schema import N1CedspFiltros
from app.services import n1_cedsp_service as service


def _normalizar(v):
    return ''.join(c for c in unicodedata.normalize('NFD', v.casefold())
                   if unicodedata.category(c) != 'Mn')


def _cmp(a, b):
    return (a > b) - (a < b)


@pytest.fixture
def db(monkeypatch):
    engine = create_engine('sqlite://', poolclass=StaticPool,
                           connect_args={'check_same_thread': False})

    @event.listens_for(engine, 'connect')
    def collations(conn, _):
        conn.create_collation('Latin1_General_100_CI_AI',
                              lambda a, b: _cmp(_normalizar(a), _normalizar(b)))
        conn.create_collation('Latin1_General_100_BIN2', _cmp)

    cols = [Column('Report_Time_ID', Integer, primary_key=True),
            Column('Ticket_ID', String(20)), Column('Fecha_Creacion', DateTime),
            Column('Action_Start_Date', DateTime), Column('Action_End_Date', DateTime),
            Column('Segundos', Numeric(18, 2)), Column('Minutos', Numeric(18, 2)),
            Column('Horas', Numeric(18, 4))]
    cols += [Column(c, String) for c in (
        'Ticket_type', 'Proyecto', 'Grupo_Resolutor', 'Nombre_Resolutor', 'Autor_created',
        'Categorizacion_Nivel_1', 'Categorizacion_Nivel_2', 'Categorizacion_Nivel_3',
        'Prioridad', 'Descripcion', 'Estado', 'Motivo')]
    t = Table('tickets_report_times', MetaData(), *cols)
    t.metadata.create_all(engine)
    monkeypatch.setattr(repo, 'M', t.c)

    def row(id_, ticket, nombre, when, segundos, horas, proyecto='P1', grupo=TORRE_N1, autor='Coordinadora'):
        dt = datetime.fromisoformat(when)
        return dict(Report_Time_ID=id_, Ticket_ID=ticket, Nombre_Resolutor=nombre,
                    Fecha_Creacion=datetime(2025, 12, 1), Action_Start_Date=dt,
                    Action_End_Date=dt, Segundos=segundos, Horas=horas, Minutos=None,
                    Proyecto=proyecto, Grupo_Resolutor=grupo, Autor_created=autor,
                    Ticket_type='Task Ticket', Descripcion='Prueba')

    a = CATALOGO[0].nombre
    b = CATALOGO[10].nombre
    with engine.begin() as conn:
        conn.execute(t.insert(), [
            row(1, '100-001', a, '2026-01-02 08:00:00', 5, 0, grupo='CECOM'),
            row(2, '100-001', a.upper(), '2026-01-02 08:00:00', 3600, 1),
            row(3, '100-001', a, '2026-03-31 23:59:59', 10, 0),
            row(4, '100-001', '  NEMBERK JESUS JARA FIGUEROA  ', '2026-03-31 23:59:59', 20, 0),
            row(5, '100-002', b, '2026-03-03 09:00:00', None, Decimal('0.5000'), None),
            row(6, '100-003', b, '2026-03-03 10:00:00', 0, 1, '   '),
            row(7, '100-004', 'Persona externa', '2026-03-04 10:00:00', 9999, 2, autor=a),
            row(8, '100-005', a, '2026-04-01 00:00:00', 90*3600, 90, 'P2'),
        ])
    with Session(engine) as session:
        yield session
    engine.dispose()


def filtros(**kw):
    return N1CedspFiltros(desde=date(2026, 1, 1), hasta=date(2026, 3, 31), **kw)


def test_catalogo_y_validacion():
    assert len(CATALOGO) == 11
    assert len({p.nombre for p in CATALOGO}) == 11
    assert sum(p.torre_operativa == SAP for p in CATALOGO) == 6
    assert sum(p.torre_operativa == BD_EBS for p in CATALOGO) == 5
    assert N1CedspFiltros(grupo_resolutor=(SAP, SAP)).grupo_resolutor == (SAP,)
    for kwargs in [dict(grupo_resolutor=()), dict(grupo_resolutor=('N1 Cross Platforms & Infra',)),
                   dict(desde=date(2026, 2, 1), hasta=date(2026, 1, 1)),
                   dict(hasta=date.max), dict(proyectos=(' ',)),
                   dict(todos_proyectos=True, proyectos=('P1',))]:
        with pytest.raises(ValidationError):
            N1CedspFiltros(**kwargs)


def test_kpis_y_mes_sin_actividad(db):
    k = service.obtener_kpis(db, filtros())
    assert (k.total_tickets, k.total_intervenciones, k.total_resolutores) == (3, 6, 2)
    assert k.segundos_totales == 5435
    assert k.horas_totales == pytest.approx(5435/3600)
    assert k.meses_con_actividad == 2
    assert k.tickets_acumulados_mes == 4
    assert k.promedio_tickets == 2
    assert k.promedio_horas == pytest.approx(5435/3600/2)
    m = service.obtener_volumen_mensual(db, filtros())
    assert [p.periodo for p in m] == ['2026-01', '2026-02', '2026-03']
    assert [p.tickets for p in m] == [1, 0, 3]
    assert sum(p.segundos_totales for p in m) == k.segundos_totales


def test_grupos_operativos_y_proyecto(db):
    sap = service.obtener_kpis(db, filtros(grupo_resolutor=(SAP,)))
    bd = service.obtener_kpis(db, filtros(grupo_resolutor=(BD_EBS,)))
    assert (sap.total_tickets, sap.segundos_totales) == (1, 3615)
    assert (bd.total_tickets, bd.segundos_totales) == (3, 1820)
    assert service.obtener_kpis(db, filtros(proyectos=('Sin especificar',))).total_tickets == 2
    assert service.obtener_kpis(db, filtros(proyectos=('P1',))).total_tickets == 1
    assert service.obtener_kpis(db, filtros(todos_proyectos=True)).total_tickets == 3


def test_matrices_completas_y_distinct_independiente(db):
    r = service.obtener_matriz(db, filtros(), 'resolutor')
    p = service.obtener_matriz(db, filtros(), 'proyecto')
    assert r.total == 11 and p.total == 2
    assert all(len(f.mensual) == 3 for f in r.filas + p.filas)
    assert r.tickets_acumulados_celdas == 5
    assert r.tickets_acumulados_mes == 4
    assert r.resumen.tickets_distintos == p.resumen.tickets_distintos == 3
    assert sum(f.total.tickets_distintos for f in r.filas) == 4
    assert sum(f.total.segundos_totales for f in r.filas) == 5435
    assert sum(f.total.segundos_totales for f in p.filas) == 5435
    assert len([f for f in r.filas if f.total.acciones == 0]) == 9
    assert {f.nombre for f in p.filas} == {'P1', 'Sin especificar'}


def test_explorador_paginado_y_trazabilidad(db):
    e = service.obtener_explorador(db, filtros(), pagina=1, tamano=2)
    assert e.total == 6 and e.total_paginas == 3 and len(e.items) == 2
    assert e.resumen.tickets_distintos == 3
    assert [i.Report_Time_ID for i in e.items] == [4, 3]
    e2 = service.obtener_explorador(db, filtros(), pagina=2, tamano=2)
    assert not {i.Report_Time_ID for i in e.items} & {i.Report_Time_ID for i in e2.items}
    r = service.obtener_explorador(db, filtros(), resolutor_id=1, periodo='2026-01', buscar_ticket='100-001')
    assert r.total == 2 and r.resumen.tickets_distintos == 1
    corto = next(i for i in r.items if i.Report_Time_ID == 1)
    assert corto.Horas_Originales == 0 and corto.Horas == pytest.approx(5/3600)
    assert corto.grupo_resolutor_original == 'CECOM' and corto.torre_operativa == SAP
    assert corto.Autor_created == 'Coordinadora'
    assert service.obtener_explorador(db, filtros(), buscar_ticket='%').total == 0
    assert service.obtener_explorador(db, filtros(), pagina=99).items == []
    with pytest.raises(service.FiltrosInvalidos):
        service.obtener_explorador(db, filtros(grupo_resolutor=(SAP,)), resolutor_id=11)


def test_fechas_dinamicas_y_rango_vacio(db):
    f = service.obtener_filtros(db, N1CedspFiltros())
    assert f.fecha_min == date(2026, 1, 2) and f.desde_predeterminado == date(2026, 1, 1)
    assert f.hasta_predeterminado == date(2026, 4, 1)
    assert len(f.resolutores) == 11 and set(f.proyectos) == {'P1', 'P2', 'Sin especificar'}
    k = service.obtener_kpis(db, N1CedspFiltros())
    assert k.segundos_totales == 5435 + 90*3600
    vacio = N1CedspFiltros(desde=date(2027, 1, 1), hasta=date(2027, 2, 28))
    assert service.obtener_kpis(db, vacio).promedio_tickets == 0
    r = service.obtener_matriz(db, vacio, 'resolutor')
    assert r.total == 11 and all(f.total.acciones == 0 for f in r.filas)
    assert service.obtener_matriz(db, vacio, 'proyecto').total == 0
    with pytest.raises(service.FiltrosInvalidos):
        service.obtener_kpis(db, N1CedspFiltros(desde=date(2000, 1, 1), hasta=date(2026, 1, 1)))


def test_compilacion_mssql():
    b = repo._base(filtros(proyectos=('P1',)), detalle=True, buscar_ticket='100-%')
    sql = str(select(b.c.Ticket_ID).compile(dialect=mssql.dialect()))
    assert 'dbo.tickets_report_times' in sql
    assert 'Latin1_General_100_CI_AI' in sql
    assert 'DATEPART' in sql.upper()
    assert 'COALESCE' in sql.upper()
    assert 'ESCAPE' in sql.upper()
    assert 'incident_consolidated' not in sql


def test_contratos_http(db):
    # Usa la configuración local únicamente para importar el controlador.
    # La dependencia de DB se sustituye por la sesión sintética; sin acceso real.
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.controllers import n1_cedsp_controller as ctl
    app = FastAPI()
    app.include_router(ctl.router)
    app.dependency_overrides[ctl.get_sqlserver_db] = lambda: db
    with TestClient(app) as client:
        base = '/n1-cedsp'
        qs = {'desde': '2026-01-01', 'hasta': '2026-03-31'}
        for path in ['/filters', '/kpis', '/volumen-mensual', '/tiempos-resolutores-matriz',
                     '/tiempos-proyectos-matriz', '/explorador-tickets']:
            response = client.get(base + path, params=qs)
            assert response.status_code == 200, response.text
        assert client.get(base + '/kpis', params={**qs, 'grupo_resolutor': [SAP, BD_EBS]}).json()['total_tickets'] == 3
        assert client.get(base + '/kpis', params={**qs, 'grupo_resolutor': SAP}).json()['total_tickets'] == 1
        assert client.get(base + '/kpis', params={'desde': '2026-03-01', 'hasta': '2026-01-01'}).status_code == 422
        assert client.get(base + '/kpis', params={'grupo_resolutor': TORRE_N1}).status_code == 422
        assert client.get(base + '/explorador-tickets', params={'tamano': 101}).status_code == 422
        assert client.get(base + '/explorador-tickets', params={'periodo': '0000-01'}).status_code == 422




def test_explorador_agrupado_antes_de_paginar(db):
    e = service.obtener_explorador_agrupado(db, filtros(), pagina=1, tamano=1)
    assert (e.total, e.total_paginas, e.resumen.acciones) == (3, 3, 6)
    t = e.items[0]
    assert (t.Ticket_ID, t.acciones, t.segundos_totales) == ('100-001', 4, 3635)
    assert t.horas_totales == pytest.approx(3635/3600)
    assert t.resolutor == 'Varios resolutores'
    assert t.primer_inicio == datetime(2026, 1, 2, 8)
    assert t.ultimo_fin == datetime(2026, 3, 31, 23, 59, 59)
    otros = [service.obtener_explorador_agrupado(db, filtros(), pagina=p, tamano=1).items[0] for p in (2,3)]
    assert len({x.Ticket_ID for x in [t,*otros]}) == 3
    assert sum(x.segundos_totales for x in [t,*otros]) == e.resumen.segundos_totales == 5435
    assert sum(x.acciones for x in [t,*otros]) == 6
    assert service.obtener_explorador_agrupado(db, filtros(), pagina=99).items == []
    assert service.obtener_explorador_agrupado(db, filtros(), buscar_ticket='%').total == 0


def test_detalle_ticket_mismos_filtros_y_exactitud(db):
    e = service.obtener_explorador_agrupado(db, filtros(), resolutor_id=1, periodo='2026-01', buscar_ticket='100-001')
    assert (e.total,e.items[0].acciones,e.items[0].segundos_totales) == (1,2,3605)
    d = service.obtener_detalle_ticket(db, filtros(), ticket_id='100-001', resolutor_id=1, periodo='2026-01', tamano=1)
    assert (d.total,d.total_paginas,d.resumen.segundos_totales) == (2,2,3605)
    assert d.items[0].Report_Time_ID == 2
    d2 = service.obtener_detalle_ticket(db, filtros(), ticket_id='100-001', resolutor_id=1, periodo='2026-01', pagina=2,tamano=1)
    assert d2.items[0].Segundos == 5 and d2.items[0].Horas_Originales == 0
    assert d2.items[0].grupo_resolutor_original == 'CECOM'
    assert service.obtener_detalle_ticket(db, filtros(), ticket_id='100-00').total == 0
    assert service.obtener_detalle_ticket(db, filtros(), ticket_id='100-001', resolutor_id=11, periodo='2026-01').total == 0
    assert service.obtener_detalle_ticket(db, filtros(proyectos=('Sin especificar',)), ticket_id='100-001').total == 0
    assert service.obtener_detalle_ticket(db, filtros(), ticket_id='100-004').total == 0
    with pytest.raises(service.FiltrosInvalidos):
        service.obtener_detalle_ticket(db, filtros(grupo_resolutor=(SAP,)), ticket_id='100-001', resolutor_id=11)


def test_nuevos_contratos_y_compilacion_mssql(db):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.controllers import n1_cedsp_controller as ctl
    sql = str(repo._consulta_tickets_agrupados(filtros(), pagina=2, tamano=1).compile(dialect=mssql.dialect())).upper()
    assert 'PARTITION BY' in sql and 'ROW_NUMBER' in sql and 'SUM(' in sql
    app = FastAPI(); app.include_router(ctl.router)
    app.dependency_overrides[ctl.get_sqlserver_db] = lambda: db
    qs = {'desde':'2026-01-01','hasta':'2026-03-31'}
    with TestClient(app) as client:
        p = '/n1-cedsp/explorador-tickets'
        assert client.get(p, params=qs).json()['total'] == 6
        g = client.get(p+'-agrupados', params=qs)
        assert g.status_code == 200, g.text
        assert g.json()['total'] == 3
        d = client.get(p+'/detalle', params={**qs,'ticket_id':'100-001'})
        assert d.status_code == 200, d.text
        assert d.json()['total'] == 4
        assert d.json()['resumen']['segundos_totales'] == 3635
        assert client.get(p+'/detalle', params=qs).status_code == 422
        assert client.get(p+'/detalle', params={**qs,'ticket_id':'100-001','tamano':101}).status_code == 422



def test_tipo_ticket_local_antes_de_paginar(db):
    from sqlalchemy import update
    db.execute(update(repo.M.Ticket_ID.table).where(repo.M.Ticket_ID == '100-002').values(Ticket_type='Service Request'))
    e = service.obtener_explorador_agrupado(db, filtros(), tipo_ticket=' Task Ticket ', tamano=1)
    assert e.total == 2 and e.total_paginas == 2
    assert e.resumen.acciones == 5 and e.resumen.segundos_totales == 3635
    assert set(e.tipos_ticket_disponibles) == {'Task Ticket', 'Service Request'}
    assert e.items[0].Ticket_ID == '100-001' and e.items[0].acciones == 4
    s = service.obtener_explorador_agrupado(db, filtros(), tipo_ticket='Service Request', tamano=1)
    assert (s.total, s.resumen.acciones, s.resumen.segundos_totales) == (1, 1, 1800)
    assert service.obtener_explorador_agrupado(db, filtros(), tipo_ticket='Incident').total == 0
    d = service.obtener_detalle_ticket(db, filtros(), ticket_id='100-001', tipo_ticket='Task Ticket')
    assert d.total == 4 and d.resumen.segundos_totales == 3635
    assert service.obtener_detalle_ticket(db, filtros(), ticket_id='100-001', tipo_ticket='Service Request').total == 0
    assert service.obtener_explorador_agrupado(db, filtros(), tipo_ticket='').total == 3
    assert service.obtener_kpis(db, filtros()).total_tickets == 3


def test_tipo_ticket_http(db):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.controllers import n1_cedsp_controller as ctl
    app = FastAPI(); app.include_router(ctl.router)
    app.dependency_overrides[ctl.get_sqlserver_db] = lambda: db
    qs = {'desde':'2026-01-01','hasta':'2026-03-31','tipo_ticket':'Service Request'}
    with TestClient(app) as client:
        p = '/n1-cedsp/explorador-tickets'
        g = client.get(p+'-agrupados', params=qs)
        assert g.status_code == 200 and g.json()['total'] == 0
        assert g.json()['tipos_ticket_disponibles'] == ['Task Ticket']
        d = client.get(p+'/detalle', params={**qs,'ticket_id':'100-001'})
        assert d.status_code == 200 and d.json()['total'] == 0
        assert client.get(p+'-agrupados', params={**qs,'tipo_ticket':'x'*101}).status_code == 422
