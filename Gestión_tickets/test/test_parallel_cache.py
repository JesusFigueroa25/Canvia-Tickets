import unittest
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import patch
from app.core.cache import DashboardCache
from app.core.cache_dependencies import invalidate_sources_safely_after_commit
from app.services.tickets_parallel_engine import ParallelSnapshot
from app.services.tickets_parallel_cache import get_parallel_snapshot, snapshot_to_data, snapshot_from_data, settings

START = date(2026, 11, 1)
END = date(2026, 11, 30)
GROUP = "BASE DE DATOS Y EBS"


def fixture():
    parents = [dict(Ticket_Padre=i, Tipo_Padre=t, Proyecto=p, Prioridad="1-Critical",
                    Motivo="OK", Fuente_Metadatos="Consolidado", Resolutor_Padre="R", ALP=None, Descripcion=i)
               for i,t,p in [("I1","Incident","A"),("R1","Service Request","B")]]
    rows = [dict(Ticket_Padre=p["Ticket_Padre"], Tipo_Padre=p["Tipo_Padre"], Resolutor="R",
                 Inicio=datetime(2026,11,1,10+i), Fin=datetime(2026,11,1,12+i))
            for i,p in enumerate(parents)]
    refs = [dict(row, Report_Time_ID=i+1, Ticket_Origen=row["Ticket_Padre"], Tipo_Origen=row["Tipo_Padre"],
                 Resolutor_Original="R", Inicio_Original=row["Inicio"], Fin_Original=row["Fin"])
            for i,row in enumerate(rows)]
    return ParallelSnapshot(START,END,parents,rows,refs)


class ParallelCacheTests(unittest.TestCase):
    def setUp(self):
        self.cache=DashboardCache(enabled=True, modules={"tickets_manual_updates"})
        self.db=SimpleNamespace(info={"parallel_cache_scope":"user-a"}, get_bind=lambda:"db1")
        self.patch=patch.object(settings,"CANVIA_CACHE_PARALLEL_LOCAL_COHERENCE",True)
        self.patch.start(); self.addCleanup(self.patch.stop)

    def read(self, loader=fixture, grupo=GROUP):
        return get_parallel_snapshot(self.db,START,END,grupo,loader,cache=self.cache)

    def test_roundtrip_all_views(self):
        a=fixture(); b=snapshot_from_data(snapshot_to_data(a))
        for f in [SimpleNamespace(proyectos=[],todos_proyectos=False,ticket_type=None,prioridad=None,motivo=None),
                  SimpleNamespace(proyectos=["A"],todos_proyectos=False,ticket_type="Incident",prioridad="1-Critical",motivo="OK")]:
            x,y=a.eligible(f),b.eligible(f)
            self.assertEqual(x,y); self.assertEqual(a.options(),b.options())
            for name in ["kpis","monthly","grouped"]:
                self.assertEqual(getattr(a,name)(x),getattr(b,name)(y))
            self.assertEqual(a.grouped(x,True),b.grouped(y,True))
            self.assertEqual(a.tickets(x,1,10),b.tickets(y,1,10))
            self.assertEqual(a.detail(x,"I1","Incident","R"),b.detail(y,"I1","Incident","R"))
            self.assertEqual(a.detail(x,"I1","Incident","R",originals={}),b.detail(y,"I1","Incident","R",originals={}))

    def test_hit_no_recompute_and_copy(self):
        a=self.read(); a.parents.clear(); a.relations.clear(); a.explorer.clear()
        b=self.read(lambda:self.fail("HIT recalculated"))
        self.assertEqual(len(b.parents),2); self.assertEqual(len(b.relations),2)
        b.originals.clear(); self.assertEqual(len(self.read().originals),2)
        self.assertEqual(self.cache.stats()["HIT"],2)

    def test_scope_db_group_isolation(self):
        self.read(); self.db.info["parallel_cache_scope"]="user-b"; self.read()
        self.db.get_bind=lambda:"db2"; self.read(); self.read(grupo="other")
        self.assertEqual(self.cache.stats()["MISS"],4)

    def test_no_coherence_bypasses(self):
        with patch.object(settings,"CANVIA_CACHE_PARALLEL_LOCAL_COHERENCE",False):
            self.read(); self.read()
        self.assertEqual(self.cache.stats()["entries"],0)

    def test_no_scope_bypasses(self):
        self.db.info={}
        with patch.dict("os.environ",{"CANVIA_PARALLEL_SHARED_CACHE":"0"}): self.read(); self.read()
        self.assertEqual(self.cache.stats()["entries"],0)

    def test_legacy_shared_explicit_opt_in(self):
        self.db.info={}
        with patch.dict("os.environ",{"CANVIA_PARALLEL_SHARED_CACHE":"1"}):
            self.read(); self.read(lambda:self.fail("HIT recalculated"))
        self.assertEqual(self.cache.stats()["HIT"],1)

    def test_four_sources_invalidate(self):
        for source in ["tickets_report_times","incident_consolidated","requirement_consolidated","task_consolidated"]:
            self.read(); invalidate_sources_safely_after_commit(source,cache=self.cache)
            self.assertEqual(self.cache.stats()["entries"],0)
        self.assertEqual(self.cache.stats()["MISS"],4)

    def test_invalidation_failure_disables_cache(self):
        self.read()
        with patch.object(self.cache,"invalidate",side_effect=RuntimeError("synthetic")):
            with self.assertLogs("app.core.cache_dependencies",level="ERROR"):
                invalidate_sources_safely_after_commit("task_consolidated",cache=self.cache)
        self.assertFalse(self.cache.enabled)
        self.read()

    def test_disabled_or_over_budget(self):
        self.cache.enabled=False; self.read(); self.assertEqual(self.cache.stats()["entries"],0)
        self.cache=DashboardCache(enabled=True, modules={"tickets_manual_updates"},max_bytes=1024)
        self.assertEqual(len(self.read().parents),2); self.assertEqual(self.cache.stats()["entries"],0)
        self.assertEqual(self.cache.stats()["SKIPPED"],1)

if __name__ == "__main__": unittest.main()

