"""Motor y DTOs reales; funciones de controladores ejecutadas con servicios simulados.
Sin conexión SQL Server, sin MiniLM ni LLM.
"""
import ast
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from typing import Any, Callable, TypeVar
from fastapi import HTTPException, Query, Depends, Path as APIPath
from pydantic import BaseModel, Field
from app.core.cache import DashboardCache
from app.core.cache_dependencies import SOURCE_DEPENDENCIES, invalidate_sources_after_commit
from app.core.cache_keys import build_cache_key
from app.core.config import settings
from app.schemas.requirement_categorization_audit_schema import AuditDashboardFilters, AuditGroupMonthlyStatsOut
from app.services.consolidated_dashboard_cache import cached_consolidated_read

D,H,A='daily_report','home','requirement_categorization_audit'
APP=Path(__file__).resolve().parents[1]/'app'
ALL=set().union(*SOURCE_DEPENDENCIES.values())

class Phase15Tests(TestCase):
    def setUp(self):
        self.cache=DashboardCache(enabled=True,modules=ALL,max_entries=440,max_per_namespace={m:32 for m in ALL})
        self.db=SimpleNamespace(info={'phase15_cache_scope':'a'},get_bind=lambda:'db',new=[],dirty=[],deleted=[],in_transaction=lambda:False)
        self.load=Mock(side_effect=lambda:{'items':[1]})
        for n,v in [('CANVIA_CACHE_PHASE15_LOCAL_COHERENCE',True),('CANVIA_PHASE15_SHARED_CACHE',False),('CANVIA_CACHE_AUDIT_LOCAL_COHERENCE',True)]:
            p=patch.object(settings,n,v);p.start();self.addCleanup(p.stop)

    def read(self,m=D,op='summary',f=None,p=None,loader=None):
        return cached_consolidated_read(self.db,m,op,f,p or {},loader or self.load,cache=self.cache)

    def test_namespace_copy(self):
        for m in (D,H,A):
            self.read(m)['items'].append(2)
            self.assertEqual(self.read(m),{'items':[1]})
        self.assertEqual(self.load.call_count,3)
        self.assertEqual(self.cache.stats()['HIT'],3)

    def test_no_scope_and_coherence(self):
        self.db.info={'phase14_cache_scope':'a'};self.read();self.read()
        self.db.info={'phase15_cache_scope':'a'}
        with patch.object(settings,'CANVIA_CACHE_PHASE15_LOCAL_COHERENCE',False):self.read();self.read()
        self.assertEqual(self.cache.stats()['entries'],0)

    def test_explicit_shared_scope(self):
        self.db.info={}
        with patch.object(settings,'CANVIA_PHASE14_SHARED_CACHE',True):self.read();self.read()
        self.assertEqual(self.cache.stats()['entries'],0)
        with patch.object(settings,'CANVIA_PHASE15_SHARED_CACHE',True):self.read();self.read()
        self.assertEqual(self.load.call_count,3)

    def test_audit_guard(self):
        with patch.object(settings,'CANVIA_CACHE_AUDIT_LOCAL_COHERENCE',False):
            self.read(A);self.read(A);self.read(D);self.read(D)
        self.assertEqual(self.cache.stats()['entries'],1)
        self.assertEqual(self.load.call_count,3)

    def test_audit_group_and_filters(self):
        f=AuditDashboardFilters(grupo_resolutor='DBA',desde=date(2026,1,1),hasta=date(2026,12,31))
        for group_id,filters in [(1,f),(2,f),(1,f.model_copy(update={'mes':'2026-11'})),(1,f.model_copy(update={'resultado':'CORRECT'})),(1,f.model_copy(update={'nombre_resolutor':'A'})),(1,f.model_copy(update={'proyecto':'P'})),(1,f.model_copy(update={'motivo_resolucion':'Atribuible a Cliente'})),(1,f.model_copy(update={'grupo_resolutor':'OTHER'}))]:
            self.read(A,f=filters,p={'group_id':group_id});self.read(A,f=filters,p={'group_id':group_id})
        self.assertEqual(self.load.call_count,8)

    def test_high_cardinality_and_transaction_bypass(self):
        self.read(A,f=AuditDashboardFilters(ticket_id='100-1'));self.read(A,f=AuditDashboardFilters(ticket_id='100-1'))
        self.db.in_transaction=lambda:True;self.read(H);self.read(H)
        self.db.in_transaction=lambda:False;self.db.dirty=[object()];self.read(D)
        self.assertEqual(self.cache.stats()['entries'],0)

    def test_home_date_and_scope(self):
        for day in (date(2026,11,30),date(2026,12,1)):
            self.read(H,p={'fecha_servidor':day});self.read(H,p={'fecha_servidor':day})
        self.db.info={'phase15_cache_scope':'b'};self.read(H,p={'fecha_servidor':day})
        self.db.get_bind=lambda:'db2';self.read(H,p={'fecha_servidor':day})
        self.assertEqual(self.load.call_count,4)

    def test_dependencies(self):
        expected={'incident_consolidated':{'incident_consolidated','tickets_manual_updates',D,H},'requirement_consolidated':{'requirement_consolidated','tickets_manual_updates','requirement_ocupabilidad','requirement_manual_updates',D,H,A},'task_consolidated':{'task_consolidated','tickets_manual_updates','change_consolidated',D,H},'incident_sla':{'incident_sla',H},'requirement_sla':{'requirement_sla',H},A:{A}}
        for source,targets in expected.items():
            self.cache.invalidate()
            keys={m:build_cache_key(namespace=m,operation='x',scope='a',bind='db',version='1',filters={}) for m in ALL}
            for key in keys.values():self.cache.get_or_load(key,lambda:1)
            self.assertEqual(invalidate_sources_after_commit(source,cache=self.cache),targets)
            for m,key in keys.items():self.assertEqual(self.cache.get_or_load(key,lambda:2),2 if m in targets else 1)

    def test_audit_commit_hooks(self):
        for file,count in [('requirement_categorization_audit_service.py',2),('categorization/audit_runner.py',5)]:
            tree=ast.parse((APP/'services'/file).read_text(encoding='utf-8-sig'))
            calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)]
            commits={n.lineno for n in calls if ast.unparse(n.func)=='commit_with_cache_coherence' and n.args[1].value==A}
            hooks=[n for n in calls if ast.unparse(n.func)=='invalidate_sources_safely_after_commit']
            self.assertEqual(len(commits),count);self.assertEqual(len(hooks),count)
            self.assertEqual({n.lineno-1 for n in hooks},commits)
            self.assertTrue(all(n.args[0].value==A for n in hooks))

    def namespace(self):
        return {'date':date,'Session':object,'Depends':Depends,'Query':Query,'Path':APIPath,'HTTPException':HTTPException,'BaseModel':BaseModel,'Field':Field,'get_sqlserver_db':lambda:None,'_obtener_filtros_dashboard':lambda:None,'cached_consolidated_read':lambda *args:cached_consolidated_read(*args,cache=self.cache),'AuditDashboardFilters':AuditDashboardFilters,'Any':Any,'Callable':Callable,'T':TypeVar('T')}

    def functions(self,file,names,ns,classes=()):
        tree=ast.parse((APP/'controllers'/file).read_text(encoding='utf-8-sig'))
        nodes=[]
        for n in tree.body:
            if isinstance(n,ast.ClassDef) and n.name in classes:nodes.append(n)
            if isinstance(n,ast.FunctionDef) and n.name in names:
                n.decorator_list=[];nodes.append(n)
        exec(compile(ast.Module(body=nodes,type_ignores=[]),file,'exec'),ns)
        return ns

    def test_daily_shared_summary(self):
        ns=self.namespace();service=SimpleNamespace(obtener_resumen=Mock(side_effect=lambda *a,**kw:{'kpis':{'total_tickets':3},'diario':[{'total_tickets':3}]}));ns['daily_report_service']=service
        self.functions('daily_report_controller.py',{'_consultar_resumen','obtener_resumen','obtener_kpis','obtener_diario'},ns,{'DailyReportDashboardFilters'})
        f=ns['DailyReportDashboardFilters'](desde=date(2026,11,1),hasta=date(2026,11,30))
        self.assertEqual(ns['obtener_resumen'](f,self.db)['kpis'],ns['obtener_kpis'](f,self.db))
        self.assertEqual(ns['obtener_diario'](f,self.db),[{'total_tickets':3}]);service.obtener_resumen.assert_called_once()
        ns['obtener_kpis'](f.model_copy(update={'proyecto':'P'}),self.db);self.assertEqual(service.obtener_resumen.call_count,2)

    def test_audit_dto_and_http_error(self):
        ns=self.namespace();ns['_ejecutar_operacion']=lambda fn,*a,**kw:fn(*a,**kw)
        model=AuditGroupMonthlyStatsOut(group_id=1,grupo_resolutor='DBA',audit_year=2026,total=0,items=[])
        service=SimpleNamespace(obtener_estadisticas_mensuales_grupo=Mock(return_value=model));ns['servicio']=service
        self.functions('requirement_categorization_audit_controller.py',{'obtener_estadisticas_mensuales_agrupadas'},ns)
        fn=ns['obtener_estadisticas_mensuales_agrupadas'];f=AuditDashboardFilters()
        self.assertEqual(fn(1,f,self.db),model.model_dump(mode='python'));self.assertEqual(fn(1,f,self.db),model.model_dump(mode='python'));service.obtener_estadisticas_mensuales_grupo.assert_called_once()
        service.obtener_estadisticas_mensuales_grupo.side_effect=HTTPException(status_code=404,detail='not found')
        for _ in range(2):
            with self.assertRaises(HTTPException):fn(2,f,self.db)
        self.assertEqual(service.obtener_estadisticas_mensuales_grupo.call_count,3)
        self.assertEqual(self.cache.stats()['entries'],1)

    def test_controller_coverage(self):
        expected={'daily_report_controller.py':{'/filters','/resumen','/kpis','/diario','/proyectos','/top-proyectos'},'home_controller.py':{'/resumen'},'requirement_categorization_audit_controller.py':{'/groups/{group_id}/summary','/groups/{group_id}/resolvers','/groups/{group_id}/monthly-stats','/groups/{group_id}/resolution-reasons'}}
        for file,routes in expected.items():
            tree=ast.parse((APP/'controllers'/file).read_text(encoding='utf-8-sig'));actual=set()
            for n in tree.body:
                if not isinstance(n,ast.FunctionDef):continue
                if 'cached_consolidated_read' not in ast.unparse(n) and '_consultar_resumen(' not in ast.unparse(n):continue
                for d in n.decorator_list:
                    self.assertEqual(ast.unparse(d.func),'router.get');actual.add(d.args[0].value)
            self.assertEqual(actual,routes)

