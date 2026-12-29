"""Contratos PRD16: FastAPI + servicio + SQL generado. No requiere consultar SQL Server.
Ejecutar desde Gestión_tickets: python -m unittest discover -s test -p test_ocupabilidad_filtros_prd16.py -v
"""
import unittest
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch, Mock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.dialects import mssql

from app.controllers import tickets_report_times_controller as controller
from app.services import tickets_report_times_service as service
from app.repositories import tickets_ocupabilidad_sql as motor
from app.repositories import tickets_ocupabilidad_explorador_sql as explorer
from app.repositories import tickets_ocupabilidad_drilldown_sql as drill
from app.schemas.tickets_report_times_schema import TicketsOcupabilidadFiltros

BASE = '/tickets-report-times/ocupabilidad/'
DAY = date(2026, 12, 28)
NOW = datetime(2026, 12, 28, 10)
GLOBAL = [('desde', '2026-12-01'), ('hasta', '2026-12-28'), ('estados', 'Closed'), ('estados', 'Resolved')]
AGG = ['kpis-ocupabilidad','volumen-mensual','ocupabilidad-resolutores','ocupabilidad-proyectos',
       'ocupabilidad-resolutores-grafico','ocupabilidad-proyectos-grafico']

class DB:
    def execute(self, stmt, params=None):
        if params is not None:
            self.stmt, self.params = stmt, params
        return self
    def mappings(self): return self
    def all(self): return []


class PRD16(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(controller.router)
        app.dependency_overrides[controller.get_sqlserver_db] = lambda: None
        self.client = TestClient(app)

    def test_schema_canonical_and_limits(self):
        a = TicketsOcupabilidadFiltros(estados=[' Resolved ', 'Closed', 'CLOSED', ' '])
        b = TicketsOcupabilidadFiltros(estados=['closed', 'resolved'])
        self.assertEqual(a.model_dump(), b.model_dump())
        self.assertNotEqual(a.model_dump(), TicketsOcupabilidadFiltros().model_dump())
        self.assertNotEqual(a.model_dump(), TicketsOcupabilidadFiltros(estados=['resolved']).model_dump())
        self.assertEqual(TicketsOcupabilidadFiltros(estados=[' ']).estados, [])
        for invalid in (['x'*51], ['Closed']*101, [None]):
            with self.assertRaises(ValidationError): TicketsOcupabilidadFiltros(estados=invalid)

    def test_sql_effective_state_after_motor(self):
        for kind in ('opciones','catalogo','resumen','volumen','dimension'):
            q = motor.construir_consulta(kind, con_estados=True, con_proyectos=True,
                                        con_prioridad=True, dimension='resolutor')
            self.assertTrue(q.startswith(motor._preparar()))
            self.assertNotIn(':estados', motor._preparar())
            self.assertIn('COALESCE(r.Estado, mu.Estado)', q)
            self.assertIn('e.Evento_ID=mu.Actualizacion_ID', q)
            self.assertGreater(q.index('IN :estados'), q.index('INTO #cv_oc_base'))
            self.assertEqual(set(text(q).compile(dialect=mssql.dialect()).params),
                             {'grupo','grupo_n1','desde','hasta_exclusiva','ventana','estados','proyectos','prioridad'})
        q = motor.construir_consulta('resumen')
        self.assertNotIn('mu.Estado', q)
        self.assertNotIn(':estados', q)

    def test_sql_explorer_and_drilldown(self):
        for kind in ('tickets','intervenciones'):
            q = explorer.construir_consulta_explorador(kind, con_estados=True,
                    con_resolutor=True, con_tipo_ticket=True, con_busqueda=kind=='tickets')
            self.assertNotIn('tickets_manual_updates', q)
            self.assertIn('EXISTS (SELECT 1 FROM Personal pa', q)
            self.assertIn(':buscar_resolutor', q)
            self.assertIn('IN :estados', q)
            self.assertIn('= :tipo_ticket', q)
            self.assertIn('Latin1_General_100_CI_AI', q)
            if kind == 'tickets':
                self.assertLess(q.index('IN :estados'), q.index('Ordenadas AS'))
                self.assertLess(q.index('Resumen AS'), q.index('OFFSET'))
            else:
                self.assertIn('r.Ticket_ID = :ticket_id', q)
        q = drill.construir_consulta(con_estados=True)
        self.assertIn('b.Estado AS Estado', q)
        self.assertLess(q.index('IN :estados'), q.index('INTO #cv_dd_eventos'))
        self.assertLess(q.index('INTO #cv_dd_eventos'), q.index('Filtrada AS'))

    def test_bind_parameters_and_omissions(self):
        f = TicketsOcupabilidadFiltros(estados=['Closed','Resolved'], desde=DAY, hasta=DAY)
        db = DB()
        explorer.consultar_explorador(db,f,'tickets',pagina=2,tamano=10,buscar_ticket='100-',
                                      buscar_resolutor="Némb%_'",tipo_ticket='Task Ticket')
        self.assertEqual(db.params['estados'], ['closed','resolved'])
        self.assertEqual(db.params['buscar_resolutor'], "Némb%_'")
        self.assertNotIn("Némb%_'", str(db.stmt))
        self.assertEqual(db.params['offset'], 10)
        self.assertEqual(db.params['hasta_exclusiva'], date(2026,12,29))
        self.assertTrue(db.stmt._bindparams['estados'].expanding)
        explorer.consultar_explorador(db,f,'intervenciones',ticket_id='100-1',
                                      buscar_resolutor=' \u200b ',tipo_ticket=' Todos ')
        self.assertNotIn('buscar_resolutor', db.params)
        self.assertNotIn('tipo_ticket', db.params)
        self.assertEqual(db.params['ticket_id'],'100-1')
        drill.consultar_drilldown(db,f,'Christian Casas Tasayco',DAY,DAY)
        self.assertTrue(db.stmt._bindparams['estados'].expanding)
        self.assertNotIn('buscar_resolutor',db.params)
        motor.consultar(db,f,'resumen')
        self.assertTrue(db.stmt._bindparams['estados'].expanding)

    def test_http_all_ten_and_cache_bypass(self):
        seen = []
        def rows(db, filtros, *a, **kw):
            seen.append(filtros.estados)
            return []
        def catalog(*_):
            return [dict(proyecto='P', fecha_min=DAY, fecha_max=DAY, prioridad='3-Medium',estado='Closed')]
        def originals(*_):
            return [dict(prioridad='3-Medium',estado='closed',tipo_ticket='Incident'),
                    dict(estado='Active',tipo_ticket='Task Ticket')]
        with patch.object(service.repository,'obtener_opciones_ocupabilidad',catalog),              patch.object(service.repository,'obtener_prioridades_explorador_ocupabilidad',originals),              patch.object(service.repository,'obtener_kpis_ocupabilidad',rows),              patch.object(service.repository,'obtener_volumen_mensual_ocupabilidad',rows),              patch.object(service.repository,'obtener_dimension_ocupabilidad',rows),              patch.object(service.repository,'obtener_tickets_ocupabilidad',rows),              patch.object(service.repository,'obtener_intervenciones_ocupabilidad',rows),              patch.object(service.repository,'obtener_drilldown_ocupabilidad',rows),              patch.object(controller,'cached_consolidated_read',side_effect=AssertionError('cache de Estado no verificada')),              patch.object(service,'cached_consolidated_read',side_effect=AssertionError('cache de Estado no verificada')):
            r = self.client.get(BASE+'filters-ocupabilidad')
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()['estados'],['Active','Closed'])
            self.assertEqual(r.json()['tipos_ticket'],['Incident','Task Ticket'])
            self.assertEqual(r.json()['proyectos'],['P'])
            for route in AGG+['tickets','tickets/100-1/intervenciones','drilldown-resolutor']:
                params = GLOBAL.copy()
                if route=='drilldown-resolutor':
                    params += [('resolutor','Christian Casas Tasayco'),('dia',str(DAY)),('semana_desde',str(DAY))]
                r = self.client.get(BASE+route,params=params)
                self.assertEqual(r.status_code,200,(route,r.text))
            self.assertEqual(seen,[['closed','resolved']]*9)
        paths = self.client.get('/openapi.json').json()['paths']
        self.assertEqual(len([p for p in paths if p.startswith(BASE)]),10)
        for route in AGG+['drilldown-resolutor']:
            names = {x['name'] for x in paths[BASE+route]['get']['parameters']}
            self.assertIn('estados',names)
            self.assertNotIn('buscar_resolutor',names)
            self.assertNotIn('tipo_ticket',names)

    def test_cache_legacy_only(self):
        legacy_cache = Mock(side_effect=lambda db, module, op, filtros, params, loader: loader())
        with patch.object(controller, 'cached_consolidated_read', legacy_cache), \
             patch.object(service, 'cached_consolidated_read', legacy_cache), \
             patch.object(service.repository, 'obtener_kpis_ocupabilidad', return_value=[]), \
             patch.object(service.repository, 'obtener_dimension_ocupabilidad', return_value=[]):
            for route in ('kpis-ocupabilidad','ocupabilidad-resolutores'):
                a = self.client.get(BASE+route, params=GLOBAL[:2])
                self.assertEqual(a.status_code, 200, a.text)
                b = self.client.get(BASE+route, params=GLOBAL)
                self.assertEqual(b.status_code, 200, b.text)
                self.assertEqual(a.json(),b.json())
        self.assertEqual(legacy_cache.call_count,2)
        self.assertTrue(all(not c.args[3].estados for c in legacy_cache.call_args_list))

    def test_http_validation(self):
        for params in [[('estados','x'*51)],[('estados','Closed')]*101,
                       [('buscar_resolutor','x'*302)],[('tipo_ticket','x'*51)],[('tamano','101')]]:
            r=self.client.get(BASE+'tickets',params=params)
            self.assertEqual(r.status_code,422,r.text)

    def test_http_local_filters_list_and_detail(self):
        common=dict(Ticket_ID='100-1',Ticket_type='Service Request',Fecha_Creacion=NOW,Estado='Closed')
        def lista(db,f,pagina,tamano,buscar,**kw):
            self.assertEqual(kw,dict(buscar_resolutor='Nember',tipo_ticket='Service Request'))
            self.assertEqual(f.estados,['closed','resolved'])
            return [dict(common,Nombre_Resolutor='Nemberk Jesús Jara Figueroa',Report_Time_ID_Representante=7,
                         Total_Intervenciones=1,Total_Resolutores=1,Segundos_Totales=Decimal(2073),
                         Primera_Accion=NOW,Ultimo_Inicio=NOW,resumen_tickets=1,resumen_intervenciones=1,
                         resumen_resolutores=1,resumen_segundos=2073)]
        def detalle(db,f,ticket,**kw):
            self.assertEqual(kw,dict(buscar_resolutor='Nember',tipo_ticket='Service Request'))
            self.assertEqual(ticket,'100-1')
            return [dict(common,Report_Time_ID=7,Action_Start_Date=NOW,Horas=.58,Segundos_Calculo=2073,
                         ResolutorCanonico='Nemberk Jesús Jara Figueroa')]
        params=GLOBAL+[('buscar_resolutor','Nember'),('tipo_ticket','Service Request')]
        with patch.object(service.repository,'obtener_tickets_ocupabilidad',lista),              patch.object(service.repository,'obtener_intervenciones_ocupabilidad',detalle):
            a=self.client.get(BASE+'tickets',params=params)
            b=self.client.get(BASE+'tickets/100-1/intervenciones',params=params)
            self.assertEqual(a.status_code,200,a.text)
            self.assertEqual(b.status_code,200,b.text)
            self.assertEqual(a.json()['resumen'],b.json()['resumen'])
            self.assertEqual(a.json()['items'][0]['Segundos_Totales'],2073)

if __name__=='__main__':
    unittest.main()
