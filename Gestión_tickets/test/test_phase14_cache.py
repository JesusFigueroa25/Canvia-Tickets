"""Fase 1.4: motor y schemas reales; repositorios simulados, sin SQL remoto."""
import ast
from pathlib import Path
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from collections import defaultdict
import unicodedata
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from app.core.cache import DashboardCache
from app.core.cache_dependencies import invalidate_sources_after_commit
from app.core.cache_keys import build_cache_key
from app.core.config import settings
from app.schemas.tickets_report_times_schema import TicketsOcupabilidadFiltros, TicketsReportTimesDashboardFilters
from app.schemas.consolidated_import_schema import RequirementConsolidatedDashboardFilters
from app.services.consolidated_dashboard_cache import cached_consolidated_read

RT, OC, DBA, M = 'tickets_report_times', 'tickets_ocupabilidad', 'requirement_ocupabilidad', 'requirement_manual_updates'
MODULES={RT,OC,DBA,M,'incident_consolidated','requirement_consolidated','tickets_manual_updates','change_consolidated','task_consolidated','incident_sla','requirement_sla','n1_cedsp'}
APP=Path(__file__).resolve().parents[1]/'app'

class Phase14Tests(TestCase):
    def setUp(self):
        self.cache=DashboardCache(enabled=True,modules=MODULES,max_entries=340,max_per_namespace={m:32 for m in MODULES-{'tickets_manual_updates'}})
        self.db=SimpleNamespace(info={'phase14_cache_scope':'a'},get_bind=lambda:'db1',new=[],dirty=[],deleted=[],in_transaction=lambda:False)
        self.f=TicketsOcupabilidadFiltros(desde=date(2026,11,1),hasta=date(2026,11,30))
        self.loader=Mock(side_effect=lambda: {'items':[1],'horas':Decimal('1.25')})
        for n,v in [('CANVIA_CACHE_PHASE14_LOCAL_COHERENCE',True),('CANVIA_PHASE14_SHARED_CACHE',False),('CANVIA_CACHE_PROJECT_CATALOG_LOCAL_COHERENCE',True),('CANVIA_PHASE13_SHARED_CACHE',True),('CANVIA_CONSOLIDATED_SHARED_CACHE',True)]:
            p=patch.object(settings,n,v);p.start();self.addCleanup(p.stop)

    def read(self,m=OC,op='fixture',f=None,p=None):
        return cached_consolidated_read(self.db,m,op,self.f if f is None else f,p or {},self.loader,cache=self.cache)

    def test_namespace_and_copy(self):
        for m in (RT,OC,DBA,M):
            self.read(m)['items'].append(2)
            self.assertEqual(self.read(m)['items'],[1])
        self.assertEqual(self.loader.call_count,4)

    def test_no_scope_or_coherence(self):
        self.db.info={'phase13_cache_scope':'a','consolidated_cache_scope':'a'}
        self.read();self.read();self.assertEqual(self.cache.stats()['entries'],0)
        with patch.object(settings,'CANVIA_PHASE14_SHARED_CACHE',True):
            self.read();self.read();self.assertEqual(self.loader.call_count,3)
            with patch.object(settings,'CANVIA_CACHE_PHASE14_LOCAL_COHERENCE',False):
                self.read();self.assertEqual(self.loader.call_count,4)

    def test_catalog_guard(self):
        with patch.object(settings,'CANVIA_CACHE_PROJECT_CATALOG_LOCAL_COHERENCE',False):
            self.read(DBA);self.read(DBA);self.assertEqual(self.cache.stats()['entries'],0)
            self.read(OC);self.read(OC)
        self.read(DBA);self.read(DBA);self.assertEqual(self.loader.call_count,4)

    def test_scope_bind(self):
        self.read();self.db.info['phase14_cache_scope']='b';self.read();self.db.get_bind=lambda:'db2';self.read();self.read()
        self.assertEqual(self.loader.call_count,3)

    def test_filters_and_params(self):
        for f in (self.f,self.f.model_copy(update={'periodo':'2026-11'}),self.f.model_copy(update={'proyectos':['A','B']}),self.f.model_copy(update={'proyectos':['B','A']}),self.f.model_copy(update={'todos_proyectos':True})):
            self.read(f=f);self.read(f=f)
        for pam in ('todos','con_pam','sin_pam'):
            self.read(DBA,p={'filtro_pam':pam});self.read(DBA,p={'filtro_pam':pam})
        self.assertEqual(self.loader.call_count,8)

    def test_report_filter_group_and_limit(self):
        for group in (None,'BASE DE DATOS Y EBS','OTRO'):
            self.read(RT,'filtros',p={'grupo_resolutor':group});self.read(RT,'filtros',p={'grupo_resolutor':group})
        f=TicketsReportTimesDashboardFilters(desde=self.f.desde,hasta=self.f.hasta)
        for limit in (5,10):self.read(RT,'grafico',f,{'limite':limit})
        self.assertEqual(self.loader.call_count,5)

    def test_high_cardinality_bypass(self):
        f=RequirementConsolidatedDashboardFilters(ticket_id='100-1')
        self.read(DBA,f=f);self.read(M,p={'resolutor':'X'});self.read(M,p={'pagina':2})
        self.db.in_transaction=lambda:True;self.read();self.assertEqual(self.cache.stats()['entries'],0)

    def test_matrix(self):
        expected={RT:{RT,OC,DBA,'tickets_manual_updates','change_consolidated','n1_cedsp'},'tickets_manual_updates':{OC,M},'requirement_consolidated':{DBA,M,'tickets_manual_updates','requirement_consolidated','daily_report','home','requirement_categorization_audit'},'project_catalog':{DBA},'task_consolidated':{'task_consolidated','change_consolidated','tickets_manual_updates','daily_report','home'}}
        for source,targets in expected.items():
            self.cache.invalidate()
            keys={m:build_cache_key(namespace=m,operation='t',bind='db',scope='a',version='1',filters={}) for m in MODULES}
            for k in keys.values():self.cache.get_or_load(k,lambda:1)
            self.assertEqual(invalidate_sources_after_commit(source,cache=self.cache),targets)
            for m,k in keys.items():self.assertEqual(self.cache.get_or_load(k,lambda:2),2 if m in targets else 1)

    def test_import_hooks(self):
        for m in (RT,'tickets_manual_updates','requirement_consolidated'):
            tree=ast.parse((APP/'services'/f'{m}_service.py').read_text(encoding='utf-8-sig'))
            fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='importar')
            hooks=[n for n in ast.walk(fn) if isinstance(n,ast.Call) and ast.unparse(n.func)=='invalidate_sources_safely_after_commit']
            commits=sorted(n.lineno for n in ast.walk(fn) if isinstance(n,ast.Call) and ast.unparse(n.func)=='commit_with_cache_coherence' and n.args[1].value==m)
            self.assertEqual(len(hooks),1);self.assertEqual(hooks[0].args[0].value,m);self.assertEqual(hooks[0].lineno,commits[0]+1)

    def test_controller_routes(self):
        counts=0
        for m in ('tickets_report_times','requirement_consolidated'):
            t=ast.parse((APP/'controllers'/f'{m}_controller.py').read_text(encoding='utf-8-sig'))
            for n in t.body:
                if not isinstance(n,ast.FunctionDef):continue
                d=next((d for d in n.decorator_list if isinstance(d,ast.Call) and ast.unparse(d.func)=='router.get'),None)
                if not d:continue
                route=d.args[0].value
                if m=='requirement_consolidated' and route not in ('/actualizaciones-manuales','/volumen-mensual-tipos','/horas-por-tipo','/horas-clientes-tipos'):continue
                body=ast.unparse(n.body[-1])
                if m=='tickets_report_times' and route in ('/ocupabilidad/filters-ocupabilidad','/ocupabilidad/tickets','/ocupabilidad/tickets/{ticket_id}/intervenciones','/ocupabilidad/drilldown-resolutor'):
                    self.assertNotIn('cached_consolidated_read',body);self.assertNotIn('cache_dashboard=True',body);continue
                self.assertTrue('cached_consolidated_read' in body or 'cache_dashboard=True' in body);counts+=1
        self.assertEqual(counts,20)

    def service(self):
        # Execute real functions in isolation (only SQL/DB dependencies are mocked).
        t=ast.parse((APP/'services'/'tickets_report_times_service.py').read_text(encoding='utf-8-sig'))
        rows=[{'nombre':'R1','periodo':'2026-11','segundos':Decimal('3600')},{'nombre':'R2','periodo':'2026-11','segundos':Decimal('1800')}]
        repo=SimpleNamespace(obtener_dimension_ocupabilidad=Mock(side_effect=lambda db,f,dim,gran='mensual',week=None:[{'nombre':'R1','periodo':week.isoformat(),'segundos':Decimal('3600')}] if gran=='semanal' else [dict(r) for r in rows]),obtener_opciones_ocupabilidad=Mock(return_value=[{'fecha_min':date(2026,11,1),'fecha_max':date(2026,11,30)}]))
        def limits(f,*,aplicar_periodo=True):return f.desde,f.hasta+timedelta(days=1)
        ns={'Session':object,'TicketsOcupabilidadFiltros':TicketsOcupabilidadFiltros,'date':date,'timedelta':timedelta,'Decimal':Decimal,'ROUND_HALF_UP':ROUND_HALF_UP,'defaultdict':defaultdict,'unicodedata':unicodedata,'repository':repo,'limites_ocupabilidad':limits,'cached_consolidated_read':lambda *a:cached_consolidated_read(*a,cache=self.cache)}
        functions=[n for n in t.body if isinstance(n,ast.FunctionDef) and (n.name.startswith('_ocup_') or n.name in ('_periodo','_cargar_dimension_ocupabilidad','_dimension_ocupabilidad','obtener_tabla_ocupabilidad','obtener_grafico_ocupabilidad'))]
        exec(compile(ast.Module(body=functions,type_ignores=[]),'<service>','exec'),ns)
        return ns,repo

    def test_dimension_shared_table_chart_search_pagination(self):
        ns,repo=self.service();table=ns['obtener_tabla_ocupabilidad'];graph=ns['obtener_grafico_ocupabilidad']
        before=table(self.db,self.f,'resolutor','mensual',None,1,1)
        after=table(self.db,self.f,'resolutor','mensual',None,1,1,cache_dashboard=True)
        self.assertEqual(before,after)
        self.assertEqual(graph(self.db,self.f,'resolutor',1,cache_dashboard=True)['series'][0]['nombre'],'R1')
        self.assertEqual(table(self.db,self.f,'resolutor','mensual',None,2,1,cache_dashboard=True)['items'][0]['nombre'],'R2')
        self.assertEqual(table(self.db,self.f,'resolutor','mensual',None,1,1,'R2',cache_dashboard=True)['items'][0]['nombre'],'R2')
        self.assertEqual(repo.obtener_dimension_ocupabilidad.call_count,2)
        graph(self.db,self.f,'proyecto',cache_dashboard=True);self.assertEqual(repo.obtener_dimension_ocupabilidad.call_count,3)

    def test_implicit_week_cached_and_distinct(self):
        ns,repo=self.service();table=ns['obtener_tabla_ocupabilidad']
        a=table(self.db,self.f,'resolutor','semanal',None,1,25,cache_dashboard=True)
        b=table(self.db,self.f,'resolutor','semanal',None,1,25,cache_dashboard=True)
        self.assertEqual(a,b);self.assertEqual(a['semana_desde'],date(2026,11,30));repo.obtener_opciones_ocupabilidad.assert_called_once();repo.obtener_dimension_ocupabilidad.assert_called_once()
        table(self.db,self.f,'resolutor','semanal',date(2026,11,2),1,25,cache_dashboard=True)
        self.assertEqual(repo.obtener_dimension_ocupabilidad.call_count,2)
        table(self.db,self.f,'resolutor','mensual',None,1,25,cache_dashboard=True)
        self.assertEqual(repo.obtener_dimension_ocupabilidad.call_count,3)

