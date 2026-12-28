"""Fase 2.4: caché real de CANVIA + SQLite temporal + auditoría SQL simulada.

No conecta al SQL Server ni modifica el catálogo, el registro SQLite real o ETL.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from threading import Event
from time import monotonic, sleep
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.cache import DashboardCache
from app.core import cache_coherence as local, cache_sql_coherence as sql
from app.core.cache_dependencies import SOURCE_DEPENDENCIES, invalidate_sources_safely_after_commit
from app.core.cache_keys import build_cache_key
from app.core.config import settings
from app.services import tickets_parallel_cache_v2 as v2
from app.services.tickets_parallel_catalog import cargar_catalogo_vigentes
from app.services.tickets_parallel_temporal import construir_snapshot_temporal
from app.services.tickets_parallel_report import construir_reporte
from app.services import tickets_parallel_api_adapter as adapter
from app.schemas.tickets_manual_updates_schema import TicketsParallelFilters
from test_parallel_report_v2 import fixture
from test_parallel_temporal_v2 import fila

DESDE, HASTA = date(2026,11,30), date(2026,12,1)
GRUPO = "BASE DE DATOS Y EBS"


class Bind:
    def __init__(self):
        self.connections = 0
    @contextmanager
    def connect(self):
        self.connections += 1
        yield object()


class Session:
    def __init__(self, bind, scope="test-authorized"):
        self.bind = bind
        self.info = {"parallel_cache_scope": scope}
        self.new = self.dirty = self.deleted = ()
        self.active = False
        self.commits = 0
    def in_transaction(self):
        return self.active
    def get_bind(self):
        return self.bind
    def commit(self):
        self.commits += 1


class CacheV2(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "windows.sqlite"
        self.time = 100.0
        self.audit = {"tickets_report_times": (100,10), "tickets_manual_updates": (90,9)}
        self.audit_available = True
        self.audit_reads = 0
        self.bind = Bind()
        self.db = Session(self.bind)
        self.catalogo, self.rows = fixture()
        self.loads = 0
        self.enter(patch.dict(os.environ, {"CANVIA_CACHE_REGISTRY_ID": "", "CANVIA_PARALLEL_SHARED_CACHE": "0"}))
        self.enter(patch.object(settings, "CANVIA_CACHE_PARALLEL_LOCAL_COHERENCE", True))
        self.enter(patch.object(settings, "CANVIA_CACHE_SQL_DETECTION", True))
        self.enter(patch.object(local.store, "path", lambda: self.path))
        self.observer = self.make_observer()
        self.enter(patch.object(sql, "observer", self.observer))
        self.cache = self.make_cache()

    def enter(self, patcher):
        result = patcher.start()
        self.addCleanup(patcher.stop)
        return result

    def make_observer(self):
        def read(bind):
            self.audit_reads += 1
            if not self.audit_available:
                raise OSError("Simulated unavailable audit")
            return [(s, *v) for s,v in self.audit.items()]
        return sql.SQLAuditObserver(read, interval=2, clock=lambda: self.time)

    def make_cache(self, **kwargs):
        return DashboardCache(enabled=True,
            modules={v2.NAMESPACE, "tickets_manual_updates", "tickets_ocupabilidad", "incident_consolidated"},
            ttl=1800, clock=lambda: self.time,
            coherence_key=local.coherent_cache_key,
            prepare_coherence=sql.prepare_sql_coherence, **kwargs)

    def build(self, desde=DESDE, hasta=HASTA, catalogo=None):
        self.loads += 1
        return construir_snapshot_temporal(self.rows, desde, hasta, catalogo or self.catalogo)

    def get(self, *, db=None, cache=None, desde=DESDE, hasta=HASTA, grupo=GRUPO, catalogo=None, loader=None):
        c = catalogo or self.catalogo
        return v2.get_parallel_snapshot_v2(
            db if db is not None else Session(self.bind), desde, hasta, grupo, c,
            loader or (lambda: self.build(desde,hasta,c)), cache=self.cache if cache is None else cache,
        )

    def add_action(self):
        self.rows.append(fila(999,"500-NUEVO","2026-11-30T23:56:00","2026-12-01T00:04:00",
                              tipo="Task Ticket"))
        ident,count = self.audit["tickets_report_times"]
        self.audit["tickets_report_times"] = (ident+1,count+1)

    def test_dto_roundtrip_inmutable_y_evidencias(self):
        first = self.get()
        reconstructed = self.get()
        self.assertEqual(first,reconstructed)
        self.assertEqual(first.vista().metricas(),reconstructed.vista().metricas())
        self.assertEqual(self.loads,1)
        self.assertEqual(self.cache.stats_for_namespace(v2.NAMESPACE)["HIT"],1)
        self.assertEqual(reconstructed.atenciones[(9,"100-A")].metadatos.report_time_id,1)
        self.assertEqual(len(reconstructed.atenciones[(9,"100-A")].acciones),2)
        with self.assertRaises(TypeError):
            reconstructed.atenciones[(9,"100-A")] = None

    def test_filtros_reporte_semanal_mensual_y_drilldown_comparten_snapshot(self):
        for kwargs in ({},{"ticket_type":"Incident"},{"incluir_tareas":False},{"prioridad":"3-Medium"},
                       {"proyectos":["123 P1"]}):
            v = adapter.vista_filtrada(self.get(),TicketsParallelFilters(**kwargs))
            fresh = adapter.vista_filtrada(construir_snapshot_temporal(self.rows,DESDE,HASTA,self.catalogo),
                                           TicketsParallelFilters(**kwargs))
            self.assertEqual(v.metricas(), fresh.metricas())
        hit = self.get()
        direct = construir_snapshot_temporal(self.rows,DESDE,HASTA,self.catalogo)
        for modo in ("mensual","semanal"):
            for pagina in (1,2):
                self.assertEqual(construir_reporte(hit.vista(),self.catalogo,modo,pagina=pagina,tamano=1),
                                 construir_reporte(direct.vista(),self.catalogo,modo,pagina=pagina,tamano=1))
        from app.services.tickets_parallel_drilldown import vista_celda
        self.assertEqual(vista_celda(hit.vista(),9,DESDE,DESDE).metricas(),
                         vista_celda(direct.vista(),9,DESDE,DESDE).metricas())
        self.assertEqual(self.loads,1)

    def test_rango_grupo_scope_bind_y_catalogo_separados(self):
        self.get()
        self.get(desde=date(2026,11,29))
        self.get(grupo="OTRO")
        self.get(db=Session(self.bind,"otro-ambito"))
        self.get(db=Session(Bind()))
        self.get(catalogo=replace(self.catalogo,huella="otra-huella"))
        self.assertEqual(self.loads,6)

    def test_catalogo_real_cambiado_excluye_sin_reinicio(self):
        import json
        p = Path(self.tmp.name)/"catalogo.json"
        from app.services.tickets_parallel_catalog import CATALOGO_PATH
        contenido = json.loads(CATALOGO_PATH.read_text(encoding="utf-8-sig"))
        p.write_text(json.dumps(contenido),encoding="utf-8")
        antes = self.get(catalogo=cargar_catalogo_vigentes(p))
        next(x for x in contenido["usuarios"] if x["usuario_id"]==9)["estado"]="I"
        p.write_text(json.dumps(contenido),encoding="utf-8")
        despues = self.get(catalogo=cargar_catalogo_vigentes(p))
        self.assertGreater(antes.vista().metricas().tickets_paralelos,despues.vista().metricas().tickets_paralelos)
        self.assertEqual(self.loads,2)

    def test_dependencia_exclusiva_y_sin_cambios(self):
        self.assertEqual({s for s,deps in SOURCE_DEPENDENCIES.items() if v2.NAMESPACE in deps},
                         {"tickets_report_times"})
        self.assertEqual(sql.relevant_sources(v2.NAMESPACE),frozenset({"tickets_report_times"}))
        self.get()
        before = local.status()["generaciones"]
        local.commit_with_cache_coherence(self.db,"tickets_report_times",changed=False)
        invalidate_sources_safely_after_commit("tickets_report_times",cache=self.cache,changed=False)
        self.audit["tickets_manual_updates"]=(91,10)
        local.commit_with_cache_coherence(self.db,"tickets_manual_updates")
        invalidate_sources_safely_after_commit("tickets_manual_updates",cache=self.cache)
        self.time+=3
        self.assertEqual(before["tickets_report_times"],local.status()["generaciones"]["tickets_report_times"])
        self.get()
        for source in ("incident_consolidated","requirement_consolidated","task_consolidated"):
            local.commit_with_cache_coherence(self.db,source)
            invalidate_sources_safely_after_commit(source,cache=self.cache)
            self.get()
        self.assertEqual(self.loads,1)

    def test_commit_local_invalida_solo_dependencias(self):
        self.get()
        key = build_cache_key(namespace="incident_consolidated",operation="test",bind=self.bind,
                              scope="test",version="old",filters={})
        self.cache.get_or_load(key,lambda: 7)
        self.add_action()
        local.commit_with_cache_coherence(self.db,"tickets_report_times")
        namespaces = invalidate_sources_safely_after_commit("tickets_report_times",cache=self.cache)
        self.assertIn(v2.NAMESPACE,namespaces)
        self.assertEqual(self.cache.stats_for_namespace(v2.NAMESPACE)["entries"],0)
        self.assertEqual(self.cache.stats_for_namespace("incident_consolidated")["entries"],1)
        self.assertIn((9,"500-NUEVO"),self.get().atenciones)
        self.assertEqual(self.loads,2)

    def test_dos_hosts_detectan_sql_sin_compartir_sqlite(self):
        linux_path = Path(self.tmp.name)/"linux.sqlite"
        linux_cache, linux_observer = self.make_cache(), self.make_observer()
        self.get()
        win_epochs = local.status()["generaciones"]
        with patch.object(local.store,"path",lambda: linux_path), patch.object(sql,"observer",linux_observer):
            self.get(cache=linux_cache)
            linux_epochs = local.status()["generaciones"]
        self.assertNotEqual(win_epochs,linux_epochs)
        self.add_action()
        local.commit_with_cache_coherence(self.db,"tickets_report_times")
        invalidate_sources_safely_after_commit("tickets_report_times",cache=self.cache)
        self.time+=3
        with patch.object(local.store,"path",lambda: linux_path), patch.object(sql,"observer",linux_observer):
            result = self.get(cache=linux_cache)
            self.assertIn((9,"500-NUEVO"),result.atenciones)
            self.assertEqual(local.status()["generaciones"],linux_epochs)
            self.get(cache=linux_cache)
        self.assertEqual(self.loads,3)
        self.assertEqual(linux_cache.stats_for_namespace(v2.NAMESPACE)["OBSOLETE_GENERATION"],1)

    def test_modificacion_remota_y_sin_cambios_no_confunde_generacion(self):
        # Una modificación de la misma acción puede cambiar métricas sin
        # aumentar el número de registros en Report Times.
        self.get()
        anterior = self.get().vista().metricas()
        self.rows[2] = {**self.rows[2], "Action_End_Date": datetime(2026,12,1,0,15)}
        self.audit["tickets_report_times"] = (101,11)
        self.time += 3
        actual = self.get().vista().metricas()
        self.assertNotEqual(anterior.segundos_totales,actual.segundos_totales)
        self.assertEqual(anterior.acciones_originales,actual.acciones_originales)
        self.assertEqual(self.loads,2)
        self.time += 3  # otra revisión de auditoría sin importaciones útiles
        self.get()
        self.assertEqual(self.loads,2)

    def test_error_de_carga_no_guarda_y_reintenta(self):
        def error():
            raise RuntimeError("simulated loader failure")
        with self.assertRaises(RuntimeError):
            self.get(loader=error)
        self.assertEqual(self.cache.stats_for_namespace(v2.NAMESPACE)["entries"],0)
        self.get()
        self.get()
        self.assertEqual(self.loads,1)

    def test_auditoria_no_disponible_bypass_y_recuperacion(self):
        self.get()
        self.audit_available=False
        self.time+=3
        self.get()
        self.get()
        self.assertEqual(self.loads,3)
        self.assertEqual(self.cache.stats_for_namespace(v2.NAMESPACE)["entries"],0)
        self.audit_available=True
        self.time+=3
        self.get()
        self.get()
        self.assertEqual(self.loads,4)

    def test_commit_incierto_no_publica_cache(self):
        self.get()
        with patch.object(self.db,"commit",side_effect=RuntimeError("simulated failed commit")):
            with self.assertRaises(RuntimeError):
                local.commit_with_cache_coherence(self.db,"tickets_report_times")
        self.assertTrue(local.status()["marcadores_pendientes"])
        self.get()
        self.get()
        self.assertEqual(self.loads,3)
        self.assertEqual(self.cache.stats_for_namespace(v2.NAMESPACE)["entries"],0)

    def test_bypass_autorizacion_transaccion_o_deteccion_desactivada(self):
        for db in (Session(self.bind,None), Session(self.bind," ")):
            self.get(db=db)
        self.db.active=True
        self.get(db=self.db)
        self.db.active=False
        self.db.dirty=(object(),)
        self.get(db=self.db)
        self.db.dirty=()
        with patch.object(settings,"CANVIA_CACHE_SQL_DETECTION",False):
            self.get()
        with patch.object(settings,"CANVIA_CACHE_PARALLEL_LOCAL_COHERENCE",False):
            self.get()
        self.assertEqual(self.loads,6)
        self.assertEqual(self.cache.stats_for_namespace(v2.NAMESPACE)["entries"],0)

    def test_lecturas_auxiliares_no_abren_transaccion_del_snapshot(self):
        with patch.dict(os.environ, {"CANVIA_PARALLEL_SHARED_CACHE": "1"}):
            # Ámbito particular: no separar su conexión.
            with v2.lectura_previa_paralelos(self.db,cache=self.cache) as conn:
                self.assertIs(conn,self.db)
            shared = Session(self.bind,None)
            with v2.lectura_previa_paralelos(shared,cache=self.cache) as conn:
                self.assertIsNot(conn,shared)
            self.assertEqual(self.bind.connections,1)
            self.assertFalse(shared.in_transaction())
            self.get(db=shared)
            self.get(db=shared)
            self.assertEqual(self.loads,1)
            shared.active=True
            with v2.lectura_previa_paralelos(shared,cache=self.cache) as conn:
                self.assertIs(conn,shared)
            self.assertEqual(self.bind.connections,1)

    def test_ttl_y_presupuesto_sin_cambios_en_configuracion(self):
        self.get()
        self.time+=1801
        self.get()
        self.assertEqual(self.loads,2)
        small=self.make_cache(max_bytes=1024,max_bytes_per_module=1024)
        self.get(cache=small)
        self.get(cache=small)
        self.assertEqual(small.stats_for_namespace(v2.NAMESPACE)["SKIPPED"],2)
        self.assertEqual(self.loads,4)

    def test_single_flight(self):
        started,released=Event(),Event()
        def slow():
            started.set()
            if not released.wait(5):
                raise TimeoutError
            return self.build()
        with ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(self.get,loader=slow)
            self.assertTrue(started.wait(5))
            b=pool.submit(self.get)
            try:
                end=monotonic()+5
                while not self.cache.stats_for_namespace(v2.NAMESPACE).get("WAIT") and monotonic()<end:
                    sleep(.01)
                self.assertEqual(self.cache.stats_for_namespace(v2.NAMESPACE).get("WAIT"),1)
            finally:
                released.set()
            self.assertEqual(a.result(5),b.result(5))
        self.assertEqual(self.loads,1)

    def test_importacion_durante_carga_no_republica_generacion_vieja(self):
        started,released=Event(),Event()
        antigua=self.build()
        def slow():
            started.set()
            if not released.wait(5):
                raise TimeoutError
            return antigua
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(self.get,loader=slow)
            self.assertTrue(started.wait(5))
            try:
                self.add_action()
                local.commit_with_cache_coherence(self.db,"tickets_report_times")
                invalidate_sources_safely_after_commit("tickets_report_times",cache=self.cache)
                self.time+=3
            finally:
                released.set()
            self.assertEqual(future.result(5),antigua)
        self.assertEqual(self.cache.stats_for_namespace(v2.NAMESPACE)["entries"],0)
        self.assertIn((9,"500-NUEVO"),self.get().atenciones)
        self.assertGreaterEqual(self.cache.stats_for_namespace(v2.NAMESPACE)["DISCARDED"],1)

    def test_v1_mismo_rango_no_colisiona(self):
        key=build_cache_key(namespace="tickets_manual_updates",operation="snapshot",version="parallel-bytes-v2",
            bind=self.bind,scope="test-authorized",filters={"desde":DESDE,"hasta":HASTA,"grupo":GRUPO})
        self.cache.get_or_load(key,lambda: {"legacy":True})
        self.assertEqual(self.get().vista().metricas().tickets_paralelos,5)
        self.assertEqual(self.cache.get_or_load(key,lambda: None),{"legacy":True})


if __name__=="__main__":
    unittest.main(verbosity=2)
