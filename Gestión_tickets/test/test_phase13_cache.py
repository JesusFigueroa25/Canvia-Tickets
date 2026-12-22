"""Pruebas locales Fase 1.3: motor real, schemas reales y repositorios simulados."""
import ast
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from app.core.cache import DashboardCache
from app.core.cache_dependencies import invalidate_sources_after_commit
from app.core.cache_keys import build_cache_key
from app.core.config import settings
from app.schemas.sla_import_schema import IncidentSLADashboardFilters, RequirementSLADashboardFilters
from app.schemas.task_consolidated_schema import TaskConsolidatedDashboardFilters
from app.schemas.change_consolidated_schema import ChangeConsolidatedDashboardFilters
from app.services.consolidated_dashboard_cache import cached_consolidated_read

I,R,T,C='incident_sla','requirement_sla','task_consolidated','change_consolidated'
P,IC,RC='tickets_manual_updates','incident_consolidated','requirement_consolidated'
MODULES={I,R,T,C,P,IC,RC}
SCHEMAS={I:IncidentSLADashboardFilters,R:RequirementSLADashboardFilters,T:TaskConsolidatedDashboardFilters,C:ChangeConsolidatedDashboardFilters}
APP=Path(__file__).resolve().parents[1]/'app'

class Phase13CacheTests(TestCase):
    def setUp(self):
        self.cache=DashboardCache(enabled=True,modules=MODULES,max_entries=220,max_per_namespace={m:32 for m in MODULES-{P}})
        self.db=SimpleNamespace(info={'phase13_cache_scope':'a'},get_bind=lambda:'db1',new=[],dirty=[],deleted=[],in_transaction=lambda:False)
        self.loader=Mock(side_effect=lambda: {'items':[1,2],'horas':Decimal('1.25')})
        for n,v in [('CANVIA_CACHE_PHASE13_LOCAL_COHERENCE',True),('CANVIA_PHASE13_SHARED_CACHE',False),('CANVIA_CACHE_CONSOLIDATED_LOCAL_COHERENCE',True),('CANVIA_CONSOLIDATED_SHARED_CACHE',False)]:
            p=patch.object(settings,n,v);p.start();self.addCleanup(p.stop)

    def filters(self,m):
        return SCHEMAS[m](desde=date(2026,11,1),hasta=date(2026,11,30))

    def read(self,m=I,op='kpis',f=None,p=None):
        return cached_consolidated_read(self.db,m,op,self.filters(m) if f is None else f,p or {},self.loader,cache=self.cache)

    def test_four_modules_hits_and_detached_dtos(self):
        for m in SCHEMAS:
            self.read(m)['items'].append(3)
            self.assertEqual(self.read(m),{'items':[1,2],'horas':Decimal('1.25')})
        self.assertEqual(self.loader.call_count,4)
        self.assertEqual(self.cache.stats()['HIT'],4)

    def test_independent_scope_and_coherence(self):
        self.db.info={'consolidated_cache_scope':'a'};self.read();self.read()
        self.db.info={'phase13_cache_scope':'a'}
        with patch.object(settings,'CANVIA_CACHE_PHASE13_LOCAL_COHERENCE',False):self.read();self.read()
        self.assertEqual(self.cache.stats()['entries'],0)
        self.read();self.read();self.assertEqual(self.loader.call_count,5)

    def test_shared_scope_requires_explicit_optin(self):
        self.db.info={}
        with patch.object(settings,'CANVIA_CONSOLIDATED_SHARED_CACHE',True):self.read();self.read()
        self.assertEqual(self.cache.stats()['entries'],0)
        with patch.object(settings,'CANVIA_PHASE13_SHARED_CACHE',True):self.read();self.read()
        self.assertEqual(self.loader.call_count,3)

    def test_filter_isolation(self):
        self.read(R)
        for k,v in [('condicion_dia','Fin Sem.'),('sla_solucion_condicion','No cumplido'),('categoria','X'),('tipo_requerimiento',['A','B']),('tipo_requerimiento',['B','A']),('proyectos_excluidos',['P']),('nombre_resolutor','R')]:
            self.read(R,f=self.filters(R).model_copy(update={k:v}))
        self.assertEqual(self.loader.call_count,8)

    def test_parameter_isolation(self):
        for p in [{'ranking_desde':1,'ranking_hasta':5},{'ranking_desde':6,'ranking_hasta':10}]:
            self.read(R,'tendencia-requerimientos',p=p);self.read(R,'tendencia-requerimientos',p=p)
        for p in [{'limite':None},{'limite':10}]:self.read(R,'cumplimiento-sla-tipo',p=p)
        for p in [{'incluir_solo_validacion':True},{'incluir_solo_validacion':False}]:
            self.read(C,'horas-mensuales',p=p);self.read(C,'horas-mensuales',p=p)
        self.assertEqual(self.loader.call_count,6)

    def test_bypass_ticket_id_and_open_transaction(self):
        for m in SCHEMAS:self.read(m,f=self.filters(m).model_copy(update={'ticket_id':'X'}))
        self.db.in_transaction=lambda:True;self.read();self.read()
        self.assertEqual(self.cache.stats()['entries'],0);self.assertEqual(self.loader.call_count,6)

    def test_scope_and_bind_isolation(self):
        self.read();self.db.info['phase13_cache_scope']='b';self.read()
        self.db.get_bind=lambda:'db2';self.read();self.read();self.assertEqual(self.loader.call_count,3)

    def test_dependencies_matrix(self):
        expected={'tickets_report_times':{P,C,'tickets_report_times','tickets_ocupabilidad','requirement_ocupabilidad','n1_cedsp'},T:{P,T,C,'daily_report','home'},C:{C},I:{I,'home'},R:{R,'home'},IC:{P,IC,'daily_report','home'},RC:{P,RC,'requirement_ocupabilidad','requirement_manual_updates','daily_report','home','requirement_categorization_audit'}}
        for source,invalidated in expected.items():
            with self.subTest(source=source):
                self.cache.invalidate()
                keys={m:build_cache_key(namespace=m,operation='test',scope='a',bind='db1',version='v',filters={}) for m in MODULES}
                for k in keys.values():self.cache.get_or_load(k,lambda:1)
                self.assertEqual(invalidate_sources_after_commit(source,cache=self.cache),invalidated)
                for m,k in keys.items():self.assertEqual(self.cache.get_or_load(k,lambda:2),2 if m in invalidated else 1)

    def test_module_quota(self):
        for m in SCHEMAS:
            for i in range(35):self.read(m,str(i))
        for i in range(7):
            k=build_cache_key(namespace=P,operation=str(i),scope='a',bind='db1',version='v',filters={})
            self.cache.get_or_load(k,lambda:1)
        self.assertEqual(self.cache.stats()['entries'],4*32+5)

    def test_controller_coverage(self):
        controls={'/tickets','/actividades-bd','/horas-por-cambio'}
        resolver={'/rendimiento-resolutores','/tickets-por-resolutor'}
        counts={I:11,R:20,T:10,C:13}
        for m in SCHEMAS:
            tree=ast.parse((APP/'controllers'/f'{m}_controller.py').read_text(encoding='utf-8-sig'));cached=0
            for n in tree.body:
                if not isinstance(n,ast.FunctionDef):continue
                for d in n.decorator_list:
                    if not isinstance(d,ast.Call) or ast.unparse(d.func)!='router.get':continue
                    route=d.args[0].value;body=ast.unparse(n.body[-1])
                    if route in controls:self.assertNotIn('cached_consolidated_read',body);self.assertNotIn('cache_dashboard=True',body)
                    elif route in resolver:self.assertIn('cache_dashboard=True',body);cached+=1
                    else:self.assertIn('cached_consolidated_read',body);cached+=1
            self.assertEqual(cached,counts[m])

    def test_import_hook_only_after_success_commit(self):
        for m in SCHEMAS:
            tree=ast.parse((APP/'services'/f'{m}_service.py').read_text(encoding='utf-8-sig'))
            n=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='importar')
            hooks=[x for x in ast.walk(n) if isinstance(x,ast.Call) and ast.unparse(x.func)=='invalidate_sources_safely_after_commit']
            self.assertEqual(len(hooks),1);self.assertEqual(hooks[0].args[0].value,m)
            commits=sorted(x.lineno for x in ast.walk(n) if isinstance(x,ast.Call) and ast.unparse(x.func)=='commit_with_cache_coherence' and x.args[1].value==m)
            self.assertEqual(len(commits),1);self.assertEqual(hooks[0].lineno,commits[0]+1)

    def test_resolver_pair_shares_aggregate(self):
        # Ejecuta las funciones reales aisladas con repositorio y constructor simulados.
        for m in SCHEMAS:
            tree=ast.parse((APP/'services'/f'{m}_service.py').read_text(encoding='utf-8-sig'))
            funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('obtener_rendimiento_resolutores','obtener_tickets_por_resolutor')]
            rows=Mock(return_value=[{'nombre_resolutor':'R','anio':2026,'mes':11,'tickets':7}])
            ns={'Session':object,SCHEMAS[m].__name__:SCHEMAS[m],f'{m}_repository':SimpleNamespace(obtener_rendimiento_resolutores=rows),'cached_consolidated_read':lambda *a:cached_consolidated_read(*a,cache=self.cache),'construir_rendimiento_resolutores':lambda filas,**p:{'filas':filas,**p},'construir_tickets_por_resolutor':lambda rendimiento,**p:{**rendimiento,**p}}
            exec(compile(ast.Module(body=funcs,type_ignores=[]),'<service>','exec'),ns)
            f=self.filters(m);a=ns['obtener_rendimiento_resolutores'](self.db,f,cache_dashboard=True);b=ns['obtener_tickets_por_resolutor'](self.db,f,cache_dashboard=True)
            self.assertEqual(a['filas'],b['filas']);rows.assert_called_once()
            ns['obtener_tickets_por_resolutor'](self.db,f);self.assertEqual(rows.call_count,2)

