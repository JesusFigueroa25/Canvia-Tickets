"""Pruebas aisladas de matrices mensuales. No requiere SQL Server ni modifica datos.

Ejecutar desde la raíz del backend:
  py -m unittest discover -s test -p "test_report_times_matrices_completas.py" -v
"""
import unittest
from datetime import date
from unittest.mock import patch

from sqlalchemy import String, Float, Column, DateTime
from sqlalchemy.orm import declarative_base
from sqlalchemy.dialects import mssql

from app.repositories import tickets_report_times_repository as repo
from app.services import tickets_report_times_service as service
from app.schemas.tickets_report_times_schema import (
    TicketsReportTimesDashboardFilters,
    TicketsReportTimesResolverMatrizOut,
    TicketsReportTimesProjectMatrizOut,
)


FILTROS = TicketsReportTimesDashboardFilters(
    desde=date(2026, 1, 1),
    hasta=date(2026, 12, 31),
    grupo_resolutor="BASE DE DATOS Y EBS",
    todos_proyectos=True,
    proyectos=[],
)

FILAS = [
    {"anio": 2026, "mes": 1, "resolutor": "Especialista 1",
     "tickets": 1, "acciones": 2, "horas_totales": 1.25,
     "segundos_totales": 4500},
    {"anio": 2026, "mes": 12, "resolutor": "Especialista 2",
     "tickets": 1, "acciones": 1, "horas_totales": 2.0,
     "segundos_totales": 7200},
]
RESUMEN = {"tickets_distintos": 2, "acciones": 3, "horas_totales": 3.25,
           "segundos_totales": 11700, "proyectos_distintos": 2,
           "resolutores_distintos": 2}


class _Resultado:
    def __init__(self, filas=(), total=0):
        self.filas = list(filas)
        self.total = total
    def mappings(self):
        return self
    def all(self):
        return self.filas
    def scalar_one(self):
        return self.total


class _DB:
    def __init__(self, filas, total=173):
        self.filas = filas
        self.total = total
        self.sql = []
    def execute(self, stmt):
        sql = str(stmt.compile(dialect=mssql.dialect(),
                               compile_kwargs={"literal_binds": True})).upper()
        self.sql.append(sql)
        if 'COUNT(' in sql and 'FROM (' in sql:
            return _Resultado(total=self.total)
        return _Resultado(self.filas)


def _modelo_sql():
    Base = declarative_base()
    class Tiempo(Base):
        __tablename__ = 'tickets_report_times'
        Ticket_ID = Column(String(100), primary_key=True)
        Ticket_type = Column(String(100))
        Proyecto = Column(String(255))
        Nombre_Resolutor = Column(String(255))
        Grupo_Resolutor = Column(String(255))
        Categorizacion_Nivel_3 = Column(String(255))
        Action_Start_Date = Column(DateTime)
        Segundos = Column(Float)
        Horas = Column(Float)
    return Tiempo


class MatricesMensualesTest(unittest.TestCase):
    def test_matriz_resolutor_sin_offset_limit_ni_filtro_por_tipo(self):
        db = _DB(FILAS)
        with patch.object(repo, 'TicketReportTime', _modelo_sql()):
            respuesta = repo.obtener_matriz(db, FILTROS, 'resolutor')
        self.assertEqual(respuesta['total'], 2)
        self.assertEqual(len(db.sql), 1)
        consulta = db.sql[0]
        self.assertIn('ACTION_START_DATE', consulta)
        self.assertIn('ELABORACION INFORME MENSUAL', consulta)
        self.assertNotIn('OFFSET', consulta)
        self.assertNotIn('FETCH NEXT', consulta)
        self.assertNotIn('ROW_NUMBER()', consulta)
        self.assertNotIn('TICKET_TYPE =', consulta)
        self.assertNotIn('PROYECTO IN', consulta)

    def test_matriz_proyecto_completa_y_con_resolutores_distintos(self):
        filas = [{**FILAS[0], 'proyecto': 'PROYECTO 1',
                  'resolutores_distintos': 2}]
        db = _DB(filas)
        with patch.object(repo, 'TicketReportTime', _modelo_sql()):
            respuesta = repo.obtener_matriz(db, FILTROS, 'proyecto')
        self.assertEqual(respuesta['total'], 1)
        self.assertIn('RESOLUTORES_DISTINTOS', db.sql[0])
        self.assertNotIn('OFFSET', db.sql[0])
        self.assertNotIn('ROW_NUMBER()', db.sql[0])

    def test_consulta_paginada_anterior_sigue_con_limite_y_conteo(self):
        db = _DB(FILAS, total=165)
        with patch.object(repo, 'TicketReportTime', _modelo_sql()):
            respuesta = repo.obtener_tabla(db, FILTROS, 'resolutor', 1, 100)
        self.assertEqual(respuesta['total'], 165)
        self.assertEqual(len(db.sql), 2)
        self.assertTrue('TOP 100' in db.sql[1] or 'ROW_NUMBER()' in db.sql[1]
                        or 'OFFSET' in db.sql[1])

    def test_servicio_convierte_periodo_y_horas_sin_redondear_segundos(self):
        with patch.object(service.repository, 'obtener_matriz',
                          return_value={'items': FILAS, 'total': 2}), \
             patch.object(service, '_resumen', return_value=RESUMEN):
            respuesta = service.obtener_matriz_resolutores(object(), FILTROS)
        self.assertEqual(respuesta['total'], 2)
        self.assertEqual({r['periodo'] for r in respuesta['items']},
                         {'2026-01', '2026-12'})
        self.assertEqual(sum(r['segundos_totales'] for r in respuesta['items']), 11700)
        TicketsReportTimesResolverMatrizOut.model_validate(respuesta)

    def test_servicio_proyectos_y_contrato_pydantic(self):
        proyecto = [{**FILAS[0], 'proyecto': 'PROYECTO 1',
                     'resolutores_distintos': 2}]
        with patch.object(service.repository, 'obtener_matriz',
                          return_value={'items': proyecto, 'total': 1}), \
             patch.object(service, '_resumen', return_value=RESUMEN):
            respuesta = service.obtener_matriz_proyectos(object(), FILTROS)
        self.assertEqual(respuesta['items'][0]['resolutores_distintos'], 2)
        self.assertNotIn('pagina', respuesta)
        self.assertNotIn('tamano', respuesta)
        TicketsReportTimesProjectMatrizOut.model_validate(respuesta)

    def test_matriz_respeta_periodo_filtro(self):
        db = _DB(FILAS)
        filtros = FILTROS.model_copy(update={'periodo': '2026-09'})
        with patch.object(repo, 'TicketReportTime', _modelo_sql()):
            repo.obtener_matriz(db, filtros, 'resolutor')
        self.assertIn('ACTION_START_DATE', db.sql[0])
        self.assertIn('2026-09-01', db.sql[0])
        self.assertIn('2026-10-01', db.sql[0])


if __name__ == '__main__':
    unittest.main()
