"""Pruebas sin escritura ni conexión a SQL Server para Report Times.

Ejecutar desde la raíz de Gestión_tickets:
    python -m unittest discover -s test -p test_report_times_periodo_intervencion.py -v
"""
from datetime import date
import unittest

from sqlalchemy import select
from sqlalchemy.dialects import mssql

from app.models.tickets_report_times_model import TicketReportTime
from app.repositories import tickets_report_times_repository as repo
from app.schemas.tickets_report_times_schema import TicketsReportTimesDashboardFilters


def sql_literal(stmt):
    return str(stmt.compile(dialect=mssql.dialect(), compile_kwargs={"literal_binds": True}))


class _Resultado:
    def mappings(self):
        return self

    def scalars(self):
        return self

    def scalar_one(self):
        return 0

    def one(self):
        return {"fecha_min": None, "fecha_max": None}

    def all(self):
        return []


class _DBEspia:
    def __init__(self):
        self.consultas = []

    def execute(self, stmt):
        self.consultas.append(sql_literal(stmt))
        return _Resultado()


class ReportTimesPeriodoIntervencionTest(unittest.TestCase):
    def test_fechas_y_periodo_usan_inicio_intervencion(self):
        filtros = TicketsReportTimesDashboardFilters(
            desde=date(2026, 10, 1), hasta=date(2026, 11, 30),
            periodo="2026-10", todos_proyectos=True,
        )
        sql = sql_literal(repo._aplicar_filtros(
            select(TicketReportTime.Ticket_ID), filtros,
            aplicar_proyectos=True,
        ))
        self.assertNotIn("Fecha_Creacion", sql)
        self.assertIn("Action_Start_Date", sql)
        self.assertIn("2026-10-01", sql)
        self.assertIn("2026-11-01", sql)  # Límite superior exclusivo del mes.
        self.assertIn("Elaboracion Informe Mensual", sql)

    def test_preserva_tipo_sin_restringir_a_solo_requerimientos(self):
        filtros = TicketsReportTimesDashboardFilters(todos_proyectos=True)
        sql = sql_literal(repo._aplicar_filtros(
            select(TicketReportTime.Ticket_ID), filtros,
            aplicar_proyectos=True,
        ))
        self.assertNotIn("Ticket_type", sql)

    def test_cuatro_proyectos_predeterminados(self):
        self.assertEqual(repo.PROYECTOS_PREDETERMINADOS, (
            "104842 KOMATSU PROY CLOUD DTA CENT",
            "105811 ASOCIACION DE AFP PROY CLOUD HOST",
            "103532 SAN MIGUEL FRUIT PROY CLOUD IAAS",
            "103948 EUROMOTORS PROY CLOUD OUTSOUR",
        ))
        sql = sql_literal(repo._aplicar_filtros(
            select(TicketReportTime.Ticket_ID),
            TicketsReportTimesDashboardFilters(), aplicar_proyectos=True,
        ))
        for proyecto in repo.PROYECTOS_PREDETERMINADOS:
            self.assertIn(proyecto, sql)
        sql_todos = sql_literal(repo._aplicar_filtros(
            select(TicketReportTime.Ticket_ID),
            TicketsReportTimesDashboardFilters(todos_proyectos=True),
            aplicar_proyectos=True,
        ))
        for proyecto in repo.PROYECTOS_PREDETERMINADOS:
            self.assertNotIn(proyecto, sql_todos)

    def test_serie_mensual_no_limita_mes_seleccionado(self):
        db = _DBEspia()
        repo.obtener_volumen_mensual(
            db, TicketsReportTimesDashboardFilters(periodo="2026-10", todos_proyectos=True)
        )
        self.assertTrue(db.consultas)
        self.assertTrue(all("Fecha_Creacion" not in sql for sql in db.consultas))
        self.assertTrue(any("Action_Start_Date" in sql for sql in db.consultas))
        self.assertFalse(any("2026-10-01" in sql for sql in db.consultas))

    def test_todas_las_agregaciones_usan_inicio_intervencion(self):
        filtros = TicketsReportTimesDashboardFilters(
            desde=date(2026, 10, 1), hasta=date(2026, 12, 31),
            todos_proyectos=True,
        )
        casos = [
            lambda db: repo.obtener_opciones_filtros(db),
            lambda db: repo.obtener_kpis(db, filtros),
            lambda db: repo.obtener_volumen_mensual(db, filtros),
            lambda db: repo.obtener_resumen(db, filtros),
            lambda db: repo.obtener_tabla(db, filtros, 'resolutor', 1, 25),
            lambda db: repo.obtener_tabla(db, filtros, 'proyecto', 1, 25),
            lambda db: repo.obtener_grafico(db, filtros, 'resolutor', 10),
            lambda db: repo.obtener_grafico(db, filtros, 'proyecto', 10),
        ]
        for funcion in casos:
            with self.subTest(funcion=funcion):
                db = _DBEspia()
                funcion(db)
                self.assertTrue(db.consultas)
                self.assertTrue(all("Fecha_Creacion" not in sql for sql in db.consultas))
                self.assertTrue(any("Action_Start_Date" in sql for sql in db.consultas))


if __name__ == "__main__":
    unittest.main()
