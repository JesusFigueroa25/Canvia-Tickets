"""Pruebas sin SQL Server: motor real, filtros Pydantic reales, carga sintética."""
from datetime import date
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import Mock, patch

from app.core.cache import DashboardCache
from app.core.cache_dependencies import invalidate_sources_safely_after_commit
from app.core.cache_keys import build_cache_key
from app.core.config import settings
from app.schemas.consolidated_import_schema import (
    IncidentConsolidatedDashboardFilters, RequirementConsolidatedDashboardFilters,
)
from app.services.consolidated_dashboard_cache import cached_consolidated_read

I = 'incident_consolidated'
R = 'requirement_consolidated'
P = 'tickets_manual_updates'

class ConsolidatedCacheTests(TestCase):
    def setUp(self):
        self.cache = DashboardCache(enabled=True, modules={I,R,P}, max_entries=80,
                                    max_per_namespace={I:32,R:32})
        self.db = SimpleNamespace(info={'consolidated_cache_scope':'a'}, get_bind=lambda:'db1',
                                  new=[], dirty=[], deleted=[], in_transaction=lambda:False)
        self.f = IncidentConsolidatedDashboardFilters(desde=date(2026,11,1),hasta=date(2026,11,30))
        self.r = RequirementConsolidatedDashboardFilters(desde=date(2026,11,1),hasta=date(2026,11,30))
        self.loader = Mock(return_value={'items':[1,2], 'fecha':date(2026,11,1)})
        for name,value in [('CANVIA_CACHE_CONSOLIDATED_LOCAL_COHERENCE',True),('CANVIA_CONSOLIDATED_SHARED_CACHE',False)]:
            p=patch.object(settings,name,value);p.start();self.addCleanup(p.stop)

    def read(self, module=I, op='kpis', filters=None, params=None, loader=None):
        return cached_consolidated_read(self.db,module,op,filters if filters is not None else (self.f if module==I else self.r),
                                        params or {},loader or self.loader,cache=self.cache)

    def test_hit_copy_no_reexecution(self):
        a=self.read();a['items'].append(3)
        self.assertEqual(self.read()['items'],[1,2]);self.loader.assert_called_once()

    def test_distinct_operation_module_filter_and_params(self):
        self.read();self.read(R);self.read(op='tipos');self.read(params={'limite':5});self.read(params={'limite':10})
        self.read(filters=self.f.model_copy(update={'prioridad':'1-Critical'}))
        self.read(filters=self.f.model_copy(update={'tipo_incidente':['A','B']}))
        self.read(filters=self.f.model_copy(update={'tipo_incidente':['B','A']}))
        self.assertEqual(self.loader.call_count,8)

    def test_scope_and_bind(self):
        self.read();self.db.info['consolidated_cache_scope']='b';self.read()
        self.db.get_bind=lambda:'db2';self.read();self.assertEqual(self.loader.call_count,3)

    def test_no_scope_and_parallel_scope_not_reused(self):
        self.db.info={'parallel_cache_scope':'a'};self.read();self.read()
        self.assertEqual(self.cache.stats()['entries'],0)
        self.assertEqual(self.loader.call_count,2)

    def test_explicit_shared_scope(self):
        self.db.info={}
        with patch.object(settings,'CANVIA_CONSOLIDATED_SHARED_CACHE',True):
            self.read();self.read()
        self.loader.assert_called_once()

    def test_disabled_or_no_coherence(self):
        with patch.object(settings,'CANVIA_CACHE_CONSOLIDATED_LOCAL_COHERENCE',False):self.read();self.read()
        self.cache.enabled=False;self.read();self.read()
        self.assertEqual(self.loader.call_count,4);self.assertEqual(self.cache.stats()['entries'],0)

    def test_bypass_transactions_and_pending_writes(self):
        self.db.in_transaction=lambda:True;self.read();self.read()
        self.db.in_transaction=lambda:False;self.db.dirty=[object()];self.read();self.read()
        self.assertEqual(self.cache.stats()['entries'],0);self.assertEqual(self.loader.call_count,4)

    def test_high_cardinality_bypasses(self):
        for key in ('ticket_id','detalle_id','descripcion'):
            self.read(filters=self.f.model_copy(update={key:'X'}))
        for params in ({'pagina':2},{'buscar':'X'},{'resolutor':'X'}): self.read(params=params)
        self.assertEqual(self.cache.stats()['entries'],0);self.assertEqual(self.loader.call_count,6)

    def test_sources_invalidate_only_dependents(self):
        def parallel():
            k=build_cache_key(namespace=P,operation='snapshot',bind='db1',scope='a',version='v',filters={})
            return self.cache.get_or_load(k,lambda:1)
        self.read();self.read(R);parallel()
        invalidate_sources_safely_after_commit(I,cache=self.cache)
        self.assertEqual(self.cache.stats()['entries'],1);self.read(R);self.assertEqual(self.loader.call_count,2)
        self.read();parallel();invalidate_sources_safely_after_commit(R,cache=self.cache)
        self.assertEqual(self.cache.stats()['entries'],1);self.read();self.assertEqual(self.loader.call_count,3)
        self.read(R);parallel();invalidate_sources_safely_after_commit('tickets_report_times',cache=self.cache)
        self.assertEqual(self.cache.stats()['entries'],2)

    def test_module_quota_preserves_parallel_limit(self):
        for i in range(20): self.read(op=str(i))
        for i in range(7):
            key=build_cache_key(namespace=P,operation=str(i),bind='db1',scope='a',version='v',filters={})
            self.cache.get_or_load(key,lambda:1)
        self.assertEqual(self.cache.stats()['entries'],25)

    def test_resolver_aggregate_is_shared(self):
        a=self.read(op='resolutores_agregado');b=self.read(op='resolutores_agregado')
        self.assertEqual(a,b);self.loader.assert_called_once()

    def test_errors_are_not_cached(self):
        fail=Mock(side_effect=RuntimeError('synthetic'))
        for _ in range(2):
            with self.assertRaises(RuntimeError):self.read(loader=fail)
        self.assertEqual(fail.call_count,2);self.assertEqual(self.cache.stats()['entries'],0)

    def test_empty_results_and_filter_options(self):
        load=Mock(return_value=[])
        for _ in range(2):
            self.assertEqual(cached_consolidated_read(self.db,I,'filters',None,{},load,cache=self.cache),[])
        load.assert_called_once()

if __name__=='__main__':main()
