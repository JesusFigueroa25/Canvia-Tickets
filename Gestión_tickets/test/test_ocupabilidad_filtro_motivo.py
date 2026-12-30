"""Contratos del filtro Motivo del Explorador original (sin conexión SQL).
Desde Gestión_tickets: py -m unittest discover -s test -p test_ocupabilidad_filtro_motivo.py -v
"""
import unittest
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controllers import tickets_report_times_controller as controller
from app.repositories import tickets_ocupabilidad_explorador_sql as explorer
from app.services import tickets_report_times_service as service
from app.schemas.tickets_report_times_schema import TicketsOcupabilidadFiltros

BASE = '/tickets-report-times/ocupabilidad/'
NOW = datetime(2026, 12, 28, 10)
GLOBAL = [('desde', '2026-12-01'), ('hasta', '2026-12-28'), ('estados', 'Closed'),
          ('proyectos', 'P'), ('prioridad', '3-Medium'), ('periodo', '2026-12')]
MOTIVOS = ['Cierre técnico', 'Cierre tecnico', 'Sin especificar']
LOCAL = [('buscar_resolutor', 'Nember'), ('tipo_ticket', 'Incident')] + [('motivos', m) for m in MOTIVOS]


class DB:
    def execute(self, stmt, params):
        self.stmt, self.params = stmt, params
        return self

    def mappings(self):
        return self

    def all(self):
        return []


class FiltroMotivo(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(controller.router)
        app.dependency_overrides[controller.get_sqlserver_db] = lambda: None
        self.client = TestClient(app)

    def test_sql_predicado_compartido_antes_de_agrupar(self):
        for tipo in ('tickets', 'intervenciones'):
            sql = explorer.construir_consulta_explorador(
                tipo, con_estados=True, con_proyectos=True, con_prioridad=True,
                con_resolutor=True, con_tipo_ticket=True, con_busqueda=tipo=='tickets', con_motivos=True)
            self.assertNotIn('tickets_manual_updates', sql.lower())
            self.assertIn("COALESCE(NULLIF(LTRIM(RTRIM(r.Motivo)),N''),N'Sin especificar') COLLATE SQL_Latin1_General_CP1_CI_AS", sql)
            self.assertIn('IN :motivos', sql)
            self.assertIn('IN :estados', sql)
            self.assertIn('= :prioridad', sql)
            self.assertIn('IN :proyectos', sql)
            self.assertIn('= :tipo_ticket', sql)
            self.assertIn(':buscar_resolutor', sql)
            if tipo == 'tickets':
                self.assertLess(sql.index('IN :motivos'), sql.index('Ordenadas AS'))
                self.assertLess(sql.index('IN :motivos'), sql.index('Resumen AS'))
                self.assertLess(sql.index('Resumen AS'), sql.index('OFFSET'))
                self.assertIn(':buscar_ticket', sql)
            else:
                self.assertIn('b.MotivoFiltro AS Motivo', sql)
                self.assertIn('r.Ticket_ID = :ticket_id', sql)
        cat = explorer.construir_consulta_explorador('catalogo', con_motivos=True)
        self.assertIn('(MotivoFiltro)', cat)
        self.assertIn('MotivoFiltro AS motivo', cat)
        self.assertNotIn(':motivos', cat)
        self.assertNotIn(':motivos', explorer.construir_consulta_explorador('tickets'))

    def test_bind_motivos_multiples_y_sin_seleccion(self):
        db = DB()
        f = TicketsOcupabilidadFiltros(desde=date(2026, 12, 1), hasta=date(2026, 12, 28),
                                      estados=['Closed'], proyectos=['P'], prioridad='3-Medium')
        literal = "X%'_; DROP TABLE T"
        for tipo in ('tickets', 'intervenciones'):
            explorer.consultar_explorador(db, f, tipo, pagina=2, tamano=10, ticket_id='300-1',
                                           motivos=[' Cierre técnico ', 'Cierre tecnico', literal, literal, '  ', 'Sin especificar'])
            self.assertEqual(db.params['motivos'], sorted(['Cierre técnico', 'Cierre tecnico', literal, 'Sin especificar']))
            self.assertTrue(db.stmt._bindparams['motivos'].expanding)
            self.assertNotIn(literal, str(db.stmt))
            if tipo == 'tickets':
                self.assertEqual(db.params['offset'], 10)
            else:
                self.assertEqual(db.params['ticket_id'], '300-1')
            explorer.consultar_explorador(db, f, tipo, ticket_id='300-1', motivos=[])
            self.assertNotIn('motivos', db.params)
            self.assertNotIn(':motivos', str(db.stmt))
        explorer.consultar_explorador(db, f, 'catalogo', motivos=MOTIVOS)
        self.assertNotIn('motivos', db.params)

    def test_catalogo_solo_originales(self):
        with patch.object(service.repository, 'obtener_opciones_ocupabilidad',
                          return_value=[dict(proyecto='P', fecha_min=NOW.date(), fecha_max=NOW.date(), motivo='SOLO MOTOR')]), \
             patch.object(service.repository, 'obtener_prioridades_explorador_ocupabilidad',
                          return_value=[dict(motivo=m) for m in MOTIVOS] + [dict(motivo='Cierre técnico'), dict(motivo=None)]):
            res = self.client.get(BASE+'filters-ocupabilidad')
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(set(res.json()['motivos_ticket']), set(MOTIVOS))
        self.assertNotIn('SOLO MOTOR', res.json()['motivos_ticket'])

    def test_http_lista_y_detalle_comparten_filtro_y_resumen(self):
        common = dict(Ticket_ID='300-1', Ticket_type='Incident', Fecha_Creacion=NOW, Estado='Closed',
                      Motivo='Cierre técnico', Nombre_Resolutor='Nemberk Jesús Jara Figueroa')
        def verificar(f, kw):
            self.assertEqual(f.estados, ['closed'])
            self.assertEqual(f.proyectos, ['P'])
            self.assertEqual(f.prioridad, '3-Medium')
            self.assertEqual(f.periodo, '2026-12')
            self.assertEqual(kw, dict(buscar_resolutor='Nember', tipo_ticket='Incident', motivos=MOTIVOS))
        def lista(db, f, pagina, tamano, buscar, **kw):
            verificar(f, kw)
            self.assertEqual((pagina, tamano, buscar), (1, 10, '300-1'))
            return [dict(common, Report_Time_ID_Representante=7, Total_Intervenciones=2, Total_Resolutores=1,
                         Segundos_Totales=Decimal(30), Primera_Accion=NOW, Ultimo_Inicio=NOW,
                         resumen_tickets=1, resumen_intervenciones=2, resumen_resolutores=1, resumen_segundos=30)]
        def detalle(db, f, ticket, **kw):
            verificar(f, kw)
            self.assertEqual(ticket, '300-1')
            return [dict(common, Report_Time_ID=i, Action_Start_Date=NOW, Horas=0,
                         Segundos_Calculo=s, ResolutorCanonico=common['Nombre_Resolutor'], Motivo=m)
                    for i,s,m in [(7,10,'Cierre técnico'),(8,20,'Sin especificar')]]
        # dict(common, Motivo=m) permite sustituir el motivo de la acción.
        with patch.object(service.repository, 'obtener_tickets_ocupabilidad', lista), \
             patch.object(service.repository, 'obtener_intervenciones_ocupabilidad', detalle):
            a = self.client.get(BASE+'tickets', params=GLOBAL+LOCAL+[('tamano',10),('buscar_ticket','300-1')])
            b = self.client.get(BASE+'tickets/300-1/intervenciones', params=GLOBAL+LOCAL)
        self.assertEqual(a.status_code, 200, a.text)
        self.assertEqual(b.status_code, 200, b.text)
        self.assertEqual(a.json()['resumen'], b.json()['resumen'])
        self.assertEqual(a.json()['items'][0]['Segundos_Totales'], 30)
        self.assertEqual({x['Motivo'] for x in b.json()['items']}, {'Cierre técnico','Sin especificar'})

    def test_limites_y_aislamiento_del_contrato(self):
        for route in ('tickets','tickets/300-1/intervenciones'):
            for invalid in ([('motivos', 'x'*251)], [('motivos', 'X')]*101):
                r = self.client.get(BASE+route, params=invalid)
                self.assertEqual(r.status_code, 422, r.text)
        paths = self.client.get('/openapi.json').json()['paths']
        exp = {BASE+'tickets', BASE+'tickets/{ticket_id}/intervenciones'}
        for key, path in paths.items():
            if key.startswith(BASE):
                names = {p['name'] for p in path['get'].get('parameters', [])}
                self.assertEqual('motivos' in names, key in exp)
        for route, name in [('tickets','obtener_tickets_ocupabilidad'),
                            ('tickets/300-1/intervenciones','obtener_intervenciones_ocupabilidad')]:
            with patch.object(service.repository, name, return_value=[]) as mock:
                res = self.client.get(BASE+route)
                self.assertEqual(res.status_code, 200, res.text)
                self.assertNotIn('motivos', mock.call_args.kwargs)
                self.assertEqual(res.json()['resumen']['intervenciones'], 0)


if __name__ == '__main__':
    unittest.main()
