"""Pruebas unitarias y de contrato; no requieren consultas a SQL Server.

Ejecutar en el entorno del backend: python -m pytest test/test_tickets_ocupabilidad.py -q
La conciliación de datos y ejecución T-SQL se validan por separado.
"""
from datetime import date
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.dialects import mssql

from app.controllers import tickets_report_times_controller as controller
from app.repositories import tickets_ocupabilidad_sql as sql
from app.schemas.tickets_report_times_schema import (
    TicketsOcupabilidadFiltros, TicketsOcupabilidadTablaOut,
    TicketsOcupabilidadKPIOut, TicketsOcupabilidadGraficoOut,
)
from app.services import tickets_report_times_service as service


def filtros(**kwargs):
    return TicketsOcupabilidadFiltros(**kwargs)


def fila(nombre, periodo, segundos):
    return {"nombre": nombre, "periodo": periodo, "segundos": Decimal(str(segundos))}


def test_rango_inclusivo_y_periodo():
    f = filtros(desde=date(2026, 10, 15), hasta=date(2026, 11, 29), periodo="2026-11")
    assert sql.limites(f) == (date(2026, 11, 1), date(2026, 11, 30))
    assert sql.limites(f, aplicar_periodo=False) == (date(2026, 10, 15), date(2026, 11, 30))


def test_semana_cruza_mes_respeta_filtro_global():
    f = filtros(periodo="2026-11")
    assert sql.limites(f, semana_desde=date(2026, 11, 30)) == (date(2026, 11, 30), date(2026, 12, 1))


@pytest.mark.parametrize("kwargs", [
    {"desde": date(2026, 12, 1), "hasta": date(2026, 11, 1)},
    {"periodo": "2026-13"}, {"grupo_resolutor": "OTRO GRUPO"},
    {"proyectos": ["x" * 201]}, {"hasta": date(2100, 1, 1)},
])
def test_filtros_invalidos(kwargs):
    with pytest.raises(ValidationError):
        filtros(**kwargs)


def test_proyectos_sin_predeterminados():
    assert filtros().proyectos == []
    assert filtros(proyectos=[" A ", "A", "", "B"]).proyectos == ["A", "B"]


def test_sql_parametrizado_y_base_comun():
    for tipo in ("opciones", "resumen", "volumen", "dimension"):
        consulta = sql.construir_consulta(tipo, con_proyectos=True, dimension="resolutor")
        compiled = text(consulta).compile(dialect=mssql.dialect())
        assert set(compiled.params) == {"desde", "hasta_exclusiva", "grupo", "grupo_n1", "ventana", "proyectos"}
        assert "Elaboracion Informe Mensual" not in consulta
        assert "Nombre_Resolutor" in consulta and "work_by_first_name" in consulta
        assert "PENDIENTE" not in consulta and "NOT EXISTS (SELECT 1 FROM #cv_oc_decision" in consulta
        assert "COUNT(DISTINCT Ticket_ID)" in consulta or tipo in ("opciones", "dimension")
        assert "DATEDIFF_BIG" in consulta
        assert "task_consolidated" not in consulta and "MAXRECURSION" not in consulta
    with pytest.raises(ValueError):
        sql.construir_consulta("dimension", dimension="x; DROP TABLE y")


def test_kpis_distintos_globales_y_promedios(monkeypatch):
    filas = [
        {"es_total": 1, "tickets": 3, "resolutores": 2, "segundos": Decimal("10800")},
        {"es_total": 0, "anio": 2026, "mes": 10, "tickets": 2, "segundos": Decimal("3600")},
        {"es_total": 0, "anio": 2026, "mes": 11, "tickets": 2, "segundos": Decimal("7200")},
    ]
    monkeypatch.setattr(service.repository, "obtener_kpis_ocupabilidad", lambda *_: filas)
    r = TicketsOcupabilidadKPIOut.model_validate(service.obtener_kpis_ocupabilidad(None, filtros()))
    assert r.total_tickets == 3  # no sumar tickets distintos de cada mes
    assert r.horas_totales == 3
    assert r.promedio_horas == 1.5 and r.promedio_tickets == 2
    assert r.total_resolutores == 2 and r.meses_con_datos == 2
    assert "conciliacion" not in r.model_dump()


def test_kpis_vacios(monkeypatch):
    monkeypatch.setattr(service.repository, "obtener_kpis_ocupabilidad", lambda *_: [])
    r = service.obtener_kpis_ocupabilidad(None, filtros())
    assert r["total_tickets"] == r["horas_totales"] == r["promedio_tickets"] == 0
    assert r["meses_con_datos"] == 0


def test_matriz_pagina_entidades_y_totales_no_solo_pagina(monkeypatch):
    datos = [fila("Ana", "2026-10", 3600), fila("Ana", "2026-11", 7200), fila("Bruno", "2026-11", 1800)]
    monkeypatch.setattr(service.repository, "obtener_dimension_ocupabilidad", lambda *_: datos)
    f = filtros(desde=date(2026, 10, 1), hasta=date(2026, 12, 31))
    r = TicketsOcupabilidadTablaOut.model_validate(service.obtener_tabla_ocupabilidad(None, f, "resolutor", "mensual", None, 1, 1))
    assert r.columnas == ["2026-10", "2026-11", "2026-12"]
    assert len(r.items) == 1 and r.items[0].nombre == "Ana"
    assert r.items[0].valores == {"2026-10": 1, "2026-11": 2, "2026-12": 0}
    assert r.horas_total_filtrado == 3.5 and r.total_entidades == r.total_paginas == 2
    assert r.totales_columnas == {"2026-10": 1, "2026-11": 2.5, "2026-12": 0}
    r2 = service.obtener_tabla_ocupabilidad(None, f, "resolutor", "mensual", None, 2, 1)
    assert r2["items"][0]["nombre"] == "Bruno" and r2["horas_total_filtrado"] == 3.5


def test_buscador_insensible_a_tildes_y_pagina(monkeypatch):
    datos = [fila("José Pérez", "2026-11", 3600), fila("Ana", "2026-11", 7200)]
    monkeypatch.setattr(service.repository, "obtener_dimension_ocupabilidad", lambda *_: datos)
    r = service.obtener_tabla_ocupabilidad(None, filtros(periodo="2026-11"), "resolutor", "mensual", None, 1, 25, "jose")
    assert r["total_entidades"] == 1 and r["items"][0]["nombre"] == "José Pérez"
    assert r["horas_total_filtrado"] == 1


def test_semana_siete_columnas(monkeypatch):
    datos = [fila("Ana", "2026-11-23", 3600), fila("Ana", "2026-11-29", 1800)]
    monkeypatch.setattr(service.repository, "obtener_dimension_ocupabilidad", lambda *_: datos)
    r = service.obtener_tabla_ocupabilidad(None, filtros(), "resolutor", "semanal", date(2026, 11, 23), 1, 25)
    assert len(r["columnas"]) == 7 and r["columnas"][-1] == "2026-11-29"
    assert r["items"][0]["valores"]["2026-11-24"] == 0 and r["horas_total_filtrado"] == 1.5


def test_semana_por_defecto_ultima_con_datos(monkeypatch):
    monkeypatch.setattr(service.repository, "obtener_opciones_ocupabilidad", lambda *_: [{"fecha_min": date(2026, 11, 1), "fecha_max": date(2026, 11, 29)}])
    monkeypatch.setattr(service.repository, "obtener_dimension_ocupabilidad", lambda *_: [])
    r = service.obtener_tabla_ocupabilidad(None, filtros(), "proyecto", "semanal", None, 1, 25)
    assert r["semana_desde"] == date(2026, 11, 23)


def test_grafico_completo_y_limite_opcional(monkeypatch):
    datos = [fila("A", "2026-11", 3600), fila("B", "2026-11", 7200)]
    monkeypatch.setattr(service.repository, "obtener_dimension_ocupabilidad", lambda *_: datos)
    r = TicketsOcupabilidadGraficoOut.model_validate(service.obtener_grafico_ocupabilidad(None, filtros(), "proyecto"))
    assert len(r.series) == 2 and r.series[0].nombre == "B"
    assert r.horas_total_filtrado == 3
    r2 = service.obtener_grafico_ocupabilidad(None, filtros(), "proyecto", 1)
    assert len(r2["series"]) == 1 and r2["total_entidades"] == 2


def test_volumen_historico_ignora_periodo_y_rellena_meses(monkeypatch):
    monkeypatch.setattr(service.repository, "obtener_volumen_mensual_ocupabilidad", lambda *_: [
        {"anio": 2026, "mes": 10, "tickets": 1, "acciones": 1, "segundos": 3600},
    ])
    r = service.obtener_volumen_mensual_ocupabilidad(None, filtros(desde=date(2026, 10, 1), hasta=date(2026, 11, 30), periodo="2026-11"))
    assert [v["periodo"] for v in r] == ["2026-10", "2026-11"]
    assert r[0]["horas_totales"] == 1 and r[1]["horas_totales"] == 0


def test_interseccion_vacia_sin_sql():
    class DB:
        def execute(self, *_):
            pytest.fail("No debe consultar SQL si el rango es vacío")
    f = filtros(desde=date(2026, 10, 1), hasta=date(2026, 10, 31), periodo="2026-11")
    assert sql.consultar(DB(), f, "resumen") == []


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(controller.router)
    app.dependency_overrides[controller.get_sqlserver_db] = lambda: None
    return TestClient(app)


def test_rutas_nuevas_y_anteriores(client):
    rutas = client.get("/openapi.json").json()["paths"]
    base = "/tickets-report-times"
    assert base + "/volumen-mensual" in rutas
    assert base + "/import" in rutas
    assert len([p for p in rutas if p.startswith(base + "/ocupabilidad/")]) == 7
    assert len(rutas) == 15


def test_http_validacion(client):
    base = "/tickets-report-times/ocupabilidad"
    assert client.get(base + "/ocupabilidad-resolutores?granularidad=semanal&semana_desde=2026-11-24").status_code == 422
    assert client.get(base + "/kpis-ocupabilidad?desde=2026-12-01&hasta=2026-11-01").status_code == 422
    assert client.get(base + "/ocupabilidad-proyectos?tamano=101").status_code == 422
    assert client.get(base + "/kpis-ocupabilidad?grupo_resolutor=OTRO").status_code == 422


def test_http_contratos_siete_endpoints(client, monkeypatch):
    # Repositorio simulado: se ejercita controller, service y serialización Pydantic.
    repo = service.repository
    monkeypatch.setattr(repo, "obtener_opciones_ocupabilidad", lambda *_: [{"proyecto": "P", "fecha_min": date(2026, 11, 1), "fecha_max": date(2026, 11, 30)}])
    monkeypatch.setattr(repo, "obtener_kpis_ocupabilidad", lambda *_: [])
    monkeypatch.setattr(repo, "obtener_volumen_mensual_ocupabilidad", lambda *_: [])
    monkeypatch.setattr(repo, "obtener_dimension_ocupabilidad", lambda *_: [fila("Ejemplo", "2026-11", 3600)])
    for ruta in ("filters-ocupabilidad", "kpis-ocupabilidad", "volumen-mensual", "ocupabilidad-resolutores", "ocupabilidad-proyectos", "ocupabilidad-resolutores-grafico", "ocupabilidad-proyectos-grafico"):
        r = client.get("/tickets-report-times/ocupabilidad/" + ruta)
        assert r.status_code == 200, (ruta, r.text)


def test_repositorio_envia_proyectos_como_parametros():
    class Result:
        def mappings(self):
            return self
        def all(self):
            return []
    class DB:
        def execute(self, query, params=None):
            if params is not None:
                self.query, self.params = query, params
            return Result()
    db = DB()
    proyecto = "P' OR 1=1 --"
    sql.consultar(db, filtros(proyectos=[proyecto]), "volumen")
    assert db.params["proyectos"] == [proyecto]
    assert proyecto not in str(db.query)
    assert "Proyecto IN" in str(db.query)
    sql.consultar(db, filtros(proyectos=[proyecto], todos_proyectos=True), "volumen")
    assert "proyectos" not in db.params and "Proyecto IN" not in str(db.query)
