"""Pruebas sin base de datos: SQLAlchemy MSSQL, paginación y contrato Pydantic."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import unittest

from sqlalchemy import select
from sqlalchemy.dialects import mssql

from app.models.tickets_report_times_model import TicketReportTime
from app.repositories import tickets_report_times_repository as repository
from app.schemas.tickets_report_times_schema import (
    TicketsReportTimesDashboardFilters, TicketsReportTimesExploradorOut,
)
from app.services import tickets_report_times_service as service


class ResultadoSimulado:
    def __init__(self, value):
        self.value = value

    def mappings(self):
        return self

    def one(self):
        return self.value

    def all(self):
        return self.value


class SesionSimulada:
    def __init__(self):
        instante = datetime(2026, 9, 3, 11, 0, 0)
        self.sentencias = []
        self.valores = [
            {
                'tickets_distintos': 1, 'acciones': 2,
                'horas_totales': Decimal('3.81'),
                'segundos_totales': Decimal('13723'),
                'proyectos_distintos': 1, 'resolutores_distintos': 1,
            },
            [
                {
                    'Report_Time_ID': numero,
                    'Ticket_ID': '100-335743', 'Ticket_type': 'Service Request',
                    'Fecha_Creacion': instante, 'Proyecto': '103948 EUROMOTORS PROY CLOUD OUTSOUR',
                    'Grupo_Resolutor': 'BASE DE DATOS Y EBS', 'Nombre_Resolutor': 'Neil Angelo Osorio Alvarez',
                    'Categorizacion_Nivel_3': 'Elaboracion Informe Mensual',
                    'Prioridad': '4-Low', 'Descripcion': 'Informe mensual', 'Estado': 'Closed',
                    'Motivo': 'Auto Closed after 3 days',
                    'Action_Start_Date': instante, 'Action_End_Date': instante,
                    'Segundos': Decimal('4929'), 'Minutos': Decimal('82.15'),
                    'Horas': Decimal('1.37'),
                } for numero in (286086, 295972)
            ],
            [
                {'anio': 2026, 'mes': 9, 'resolutor': 'Neil Angelo Osorio Alvarez'},
                {'anio': 2026, 'mes': 11, 'resolutor': 'Henry Mendoza Requejo'},
            ],
        ]

    def execute(self, stmt):
        self.sentencias.append(stmt)
        return ResultadoSimulado(self.valores[len(self.sentencias)-1])


def sql(stmt):
    return str(stmt.compile(dialect=mssql.dialect(), compile_kwargs={'literal_binds': True}))


class ExploradorInformesTest(unittest.TestCase):
    def setUp(self):
        self.filtros = TicketsReportTimesDashboardFilters(
            grupo_resolutor='BASE DE DATOS Y EBS',
            periodo='2026-09', todos_proyectos=False,
        )

    def test_filtros_usan_inicio_de_intervencion(self):
        stmt = repository._consulta_explorador(
            select(TicketReportTime.Report_Time_ID), self.filtros,
            'Neil Angelo Osorio Alvarez', '100-335743',
        )
        expresion = sql(stmt)
        self.assertIn('Action_Start_Date', expresion)
        self.assertIn('2026-09-01', expresion)
        self.assertIn('2026-10-01', expresion)
        self.assertIn('Elaboracion Informe Mensual', expresion)
        self.assertIn('BASE DE DATOS Y EBS', expresion)
        self.assertIn('103948 EUROMOTORS PROY CLOUD OUTSOUR', expresion)
        self.assertIn('Neil Angelo Osorio Alvarez', expresion)
        self.assertNotIn('Ticket_type =', expresion)
        self.assertNotIn('Fecha_Creacion', expresion)

    def test_todos_proyectos_no_aplica_lista_predeterminada(self):
        self.filtros.todos_proyectos = True
        expresion = sql(repository._consulta_explorador(
            select(TicketReportTime.Report_Time_ID), self.filtros
        ))
        self.assertNotIn('104842 KOMATSU', expresion)
        self.assertIn('Action_Start_Date', expresion)

    def test_pagina_y_opciones_independientes(self):
        db = SesionSimulada()
        datos = repository.obtener_explorador_informes(
            db, self.filtros, 'Neil Angelo Osorio Alvarez', '', 1, 25
        )
        self.assertEqual(datos['total'], 2)
        self.assertEqual(len(datos['items']), 2)
        self.assertEqual(len({i['Ticket_ID'] for i in datos['items']}), 1)
        self.assertEqual(datos['periodos_disponibles'], ['2026-09', '2026-11'])
        self.assertEqual(datos['resolutores_disponibles'], [
            'Henry Mendoza Requejo', 'Neil Angelo Osorio Alvarez'])
        self.assertEqual(len(db.sentencias), 3)
        # El tercer SELECT carga opciones sin el período local.
        self.assertNotIn('2026-09-01', sql(db.sentencias[2]))
        self.assertIn('2026-09-01', sql(db.sentencias[1]))
        self.assertIn('[Report_Time_ID] DESC', sql(db.sentencias[1]))

    def test_servicio_paginacion_y_contrato(self):
        db = SesionSimulada()
        respuesta = service.obtener_explorador_informes(db, self.filtros, 'Neil Angelo Osorio Alvarez')
        salida = TicketsReportTimesExploradorOut.model_validate(respuesta)
        self.assertEqual(salida.resumen.acciones, 2)
        self.assertEqual(salida.resumen.tickets_distintos, 1)
        self.assertEqual(salida.resumen.horas_totales, 3.81)
        self.assertEqual(salida.resumen.segundos_totales, 13723)
        self.assertEqual(salida.total_paginas, 1)
        self.assertNotEqual(salida.items[0].Report_Time_ID, salida.items[1].Report_Time_ID)

    def test_endpoint_fastapi_con_filtros_y_paginacion(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from app.controllers.tickets_report_times_controller import router
        from app.database.sqlserver import get_sqlserver_db
        app = FastAPI()
        app.include_router(router)
        db = SesionSimulada()
        app.dependency_overrides[get_sqlserver_db] = lambda: db
        respuesta = TestClient(app).get('/tickets-report-times/explorador-informes', params={
            'periodo': '2026-09',
            'resolutor': 'Neil Angelo Osorio Alvarez',
            'grupo_resolutor': 'BASE DE DATOS Y EBS',
            'pagina': 1, 'tamano': 25,
        })
        self.assertEqual(respuesta.status_code, 200, respuesta.text)
        json = respuesta.json()
        self.assertEqual(json['total'], 2)
        self.assertEqual(len(json['items']), 2)
        self.assertEqual(json['resumen']['horas_totales'], 3.81)
        self.assertTrue(json['items'][0]['Action_Start_Date'].startswith('2026-09'))
        no_valido = TestClient(app).get('/tickets-report-times/explorador-informes', params={
            'periodo': '2026-13', 'tamano': 101
        })
        self.assertEqual(no_valido.status_code, 422)

    def test_busqueda_parametrizada_y_fecha_sin_prorrateo(self):
        stmt = repository._consulta_explorador(
            select(TicketReportTime.Horas), self.filtros, buscar_ticket='100-%_'
        )
        compilado = stmt.compile(dialect=mssql.dialect())
        self.assertIn('LIKE', str(compilado))
        self.assertNotIn('DATEDIFF', str(compilado))
        self.assertNotIn('DATEPART', str(compilado))


if __name__ == '__main__':
    unittest.main()
