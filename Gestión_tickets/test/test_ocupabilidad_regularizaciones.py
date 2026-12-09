"""Pruebas de construcción SQL; no ejecutan T-SQL ni prueban datos reales."""
from datetime import date
import pytest
from sqlalchemy import text
from sqlalchemy.dialects import mssql
from app.repositories import tickets_ocupabilidad_sql as sql
from app.schemas.tickets_report_times_schema import TicketsOcupabilidadFiltros

@pytest.mark.parametrize("tipo", ["opciones", "resumen", "volumen", "dimension"])
@pytest.mark.parametrize("con_proyectos", [False, True])
def test_compilacion_sql(tipo, con_proyectos):
    query = sql.construir_consulta(tipo, dimension="resolutor", con_proyectos=con_proyectos)
    params = {"grupo", "grupo_n1", "ventana", "desde", "hasta_exclusiva"}
    if con_proyectos:
        params.add("proyectos")
    assert set(text(query).compile(dialect=mssql.dialect()).params) == params
    assert "dbo.task_consolidated" not in query and "MAXRECURSION" not in query
    assert "p.EnPrioridad=1" in query and "NOT EXISTS (SELECT 1 FROM #cv_oc_decision" in query
    assert "PENDIENTE" not in query and "m.work_time_spent_mins > 0" in query
    assert "CAST(a.Inicio AS date) AS Dia" in query
    assert "b.PrimeraBD < r.Action_Start_Date" in query
    assert "b.PrimeraBD < m.Date_Work_Created" in query

@pytest.mark.parametrize("dimension, granularidad", [("foo", "mensual"),("resolutor","foo")])
def test_dimension_invalida(dimension, granularidad):
    with pytest.raises(ValueError):
        sql.construir_consulta("dimension", dimension=dimension, granularidad=granularidad)


def test_rango_semanal():
    f = TicketsOcupabilidadFiltros(periodo="2026-11")
    assert sql.limites(f, semana_desde=date(2026,11,30)) == (date(2026,11,30),date(2026,12,1))


def test_parametros_y_limpieza():
    class Result:
        def mappings(self): return self
        def all(self): return [{"segundos": 3600}]
    class DB:
        def __init__(self): self.calls = []
        def execute(self, query, params=None):
            self.calls.append((query,params)); return Result()
    db = DB(); proyecto = "P' OR 1=1 --"
    assert sql.consultar(db, TicketsOcupabilidadFiltros(proyectos=[proyecto]), "volumen") == [{"segundos": 3600}]
    assert len(db.calls) == 2
    assert proyecto not in str(db.calls[0][0]) and db.calls[0][1]["proyectos"] == [proyecto]
    assert db.calls[0][1]["grupo_n1"] == sql.GRUPO_N1
    assert "SET NOCOUNT OFF" in str(db.calls[1][0])


def test_kpi_sin_conciliacion():
    from app.schemas.tickets_report_times_schema import TicketsOcupabilidadKPIOut
    assert "conciliacion" not in TicketsOcupabilidadKPIOut.model_fields
