"""Pruebas sin SQL Server real, con una auditoría transaccional SQLite simulada.

Dos motores RAM, dos registros locales independientes y una única fuente
de auditoría compartida. El SQL de selección se ejecuta también en SQLite
para validar filtros (no prueba el driver ni el plan de SQL Server).
"""
import os
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app.core import cache_coherence as co
from app.core import cache_sql_coherence as remote
from app.core.cache import DashboardCache
from app.core.cache_keys import build_cache_key
from app.core.config import settings

RT = "tickets_report_times"
MU = "tickets_manual_updates"
OC = "tickets_ocupabilidad"
INC = "incident_consolidated"
N1 = "n1_cedsp"
MODULES = {RT, MU, OC, INC, N1, "requirement_manual_updates"}


class TestSQLCoherence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.audit = self.root / "shared-db.sqlite"
        with closing(sqlite3.connect(self.audit)) as c, c:
            c.execute("""CREATE TABLE import_run (
                Eir_ID INTEGER PRIMARY KEY, Eir_Tipo TEXT, Eir_Estado TEXT,
                Eir_SQLServer_Status TEXT, Eir_Fecha_Fin TEXT,
                Eir_Tickets_Nuevos INTEGER, Eir_Tickets_Modificados INTEGER)""")
        self.now = 0
        self.calls = 0
        self.data = 120
        self.bind = object()
        self.env = patch.dict(os.environ, {"CANVIA_CACHE_REGISTRY_ID": ""})
        self.env.start()
        self.addCleanup(self.env.stop)
        feature = patch.object(settings, "CANVIA_CACHE_SQL_DETECTION", True)
        feature.start()
        self.addCleanup(feature.stop)
        self.windows = self.instance()
        self.linux = self.instance()

    def query(self, bind):
        self.calls += 1
        with closing(sqlite3.connect(self.audit)) as c:
            return c.execute(remote.AUDIT_QUERY).fetchall()

    def instance(self, reader=None):
        obs = remote.SQLAuditObserver(reader or self.query, interval=2, clock=lambda: self.now)
        cache = DashboardCache(enabled=True, modules=MODULES, clock=lambda: self.now,
                               coherence_key=co.coherent_cache_key,
                               prepare_coherence=remote.prepare_sql_coherence)
        return obs, cache

    def get(self, instance, namespace=OC, *, host="windows", loader=None, bind=None):
        obs, cache = instance
        with patch.object(remote, "observer", obs), patch.dict(os.environ, {
            "CANVIA_AUTOMATIONS_DB": str(self.root / (host + ".sqlite"))
        }):
            key = build_cache_key(namespace=namespace, operation="k", scope="test",
                                  bind=bind or self.bind, version="1", filters={})
            return cache.get_or_load(key, loader or (lambda: self.data))

    def add(self, ident, source=RT, *, new=1, changed=0, state="SUCCESS",
            sql="SUCCESS", end="2026-12-24", commit=True):
        c = sqlite3.connect(self.audit)
        c.execute("INSERT INTO import_run VALUES (?,?,?,?,?,?,?)",
                  (ident, source, state, sql, end, new, changed))
        if commit:
            c.commit()
            c.close()
        else:
            return c

    def test_windows_to_linux_and_reverse(self):
        self.assertEqual(self.get(self.windows), 120)
        self.assertEqual(self.get(self.linux, host="linux"), 120)
        self.add(1)
        self.data = 128
        self.now = 2
        self.assertEqual(self.get(self.windows), 128)
        self.assertEqual(self.get(self.linux, host="linux"), 128)
        self.add(2, MU)
        self.data = 135
        self.now = 4
        self.assertEqual(self.get(self.linux, host="linux"), 135)
        self.assertEqual(self.get(self.windows), 135)
        with patch.dict(os.environ, {"CANVIA_AUTOMATIONS_DB": str(self.root / "windows.sqlite")}):
            a = co.status()["registro_id"]
        with patch.dict(os.environ, {"CANVIA_AUTOMATIONS_DB": str(self.root / "linux.sqlite")}):
            self.assertNotEqual(a, co.status()["registro_id"])

    def test_selective_and_no_change(self):
        for ns in (OC, INC, N1, RT):
            self.get(self.windows, ns)
        self.add(1, new=0, changed=0)
        self.now = 2
        self.data = 999
        self.assertEqual(self.get(self.windows), 120)
        self.add(2, new=0, changed=1)
        self.now = 4
        self.assertEqual(self.get(self.windows, OC), 999)
        self.assertEqual(self.get(self.windows, N1), 999)
        self.assertEqual(self.get(self.windows, RT), 999)
        self.assertEqual(self.get(self.windows, INC), 120)
        self.assertEqual(self.windows[1].stats()["OBSOLETE_GENERATION"], 3)

    def test_manual_does_not_invalidate_report_times_or_n1(self):
        for ns in (OC, RT, N1, "requirement_manual_updates", MU):
            self.get(self.windows, ns)
        self.add(1, MU)
        self.now = 2
        self.data = 130
        for ns in (OC, MU, "requirement_manual_updates"):
            self.assertEqual(self.get(self.windows, ns), 130)
        for ns in (RT, N1):
            self.assertEqual(self.get(self.windows, ns), 120)

    def test_failed_processing_and_unconfirmed_ignored(self):
        self.get(self.windows)
        self.add(1, state="ERROR")
        self.add(2, state="PROCESSING")
        self.add(3, sql="ERROR")
        self.add(4, end=None)
        self.data = 999
        self.now = 2
        self.assertEqual(self.get(self.windows), 120)

    def test_uncommitted_audit_not_visible(self):
        self.get(self.windows)
        c = self.add(1, commit=False)
        try:
            self.now = 2
            self.data = 130
            self.assertEqual(self.get(self.windows), 120)
            c.commit()
        finally:
            c.close()
        self.now = 4
        self.assertEqual(self.get(self.windows), 130)

    def test_count_detects_late_lower_id(self):
        self.add(8)
        self.get(self.windows)
        self.add(3)
        self.now = 2
        self.data = 130
        self.assertEqual(self.get(self.windows), 130)

    def test_one_poll_per_interval(self):
        for _ in range(10):
            self.get(self.windows)
        self.assertEqual(self.calls, 1)
        self.now = 2
        self.get(self.windows)
        self.assertEqual(self.calls, 2)

    def test_expired_version_is_not_used_after_slow_query(self):
        def slow(bind):
            self.now += 3
            return []
        instance = self.instance(slow)
        self.assertEqual(self.get(instance), 120)
        self.assertEqual(instance[1].stats()["entries"], 0)

    def test_query_failure_bypasses_and_recovers(self):
        bad = False
        def reader(bind):
            if bad:
                raise RuntimeError("offline")
            return self.query(bind)
        instance = self.instance(reader)
        self.get(instance)
        bad = True
        self.now = 2
        self.data = 128
        self.assertEqual(self.get(instance), 128)
        self.assertEqual(instance[1].stats()["entries"], 0)
        bad = False
        self.now = 4
        self.assertEqual(self.get(instance), 128)
        self.assertEqual(instance[1].stats()["entries"], 1)

    def test_old_loader_cannot_publish_after_generation_changes(self):
        def slow():
            value = self.data
            self.add(1)
            self.data = 140
            self.now = 2
            return value
        self.assertEqual(self.get(self.windows, loader=slow), 120)
        self.assertEqual(self.windows[1].stats()["DISCARDED"], 1)
        self.assertEqual(self.get(self.windows), 140)

    def test_local_marker_preserves_bypass(self):
        self.get(self.windows)
        with patch.dict(os.environ, {"CANVIA_AUTOMATIONS_DB": str(self.root / "windows.sqlite")}):
            token = co._begin(RT)
            try:
                self.data = 150
                self.assertEqual(self.get(self.windows), 150)
                self.assertEqual(self.windows[1].stats()["entries"], 0)
            finally:
                co._finish(token)

    def test_disabled_does_not_query_sql(self):
        with patch.object(settings, "CANVIA_CACHE_SQL_DETECTION", False):
            self.assertEqual(self.get(self.windows), 120)
            self.assertEqual(self.calls, 0)

    def test_concurrent_refresh_is_single_flight(self):
        enter = threading.Event()
        release = threading.Event()
        count = []
        def reader(bind):
            count.append(1)
            enter.set()
            if not release.wait(3):
                raise TimeoutError()
            return []
        obs = remote.SQLAuditObserver(reader, interval=2, clock=lambda: self.now)
        a = threading.Thread(target=obs.refresh, args=(self.bind,))
        b = threading.Thread(target=obs.refresh, args=(self.bind,))
        a.start()
        self.assertTrue(enter.wait(1))
        b.start()
        release.set()
        a.join(3)
        b.join(3)
        self.assertFalse(a.is_alive() or b.is_alive())
        self.assertEqual(count, [1])
        self.assertIsNotNone(obs.versions(self.bind, {RT}))

    def test_sql_poll_does_not_hold_dashboard_lock(self):
        entered = threading.Event()
        release = threading.Event()
        def reader(bind):
            entered.set()
            if not release.wait(3):
                raise TimeoutError()
            return []
        instance = self.instance(reader)
        errors = []
        def run():
            try:
                self.get(instance)
            except BaseException as exc:
                errors.append(exc)
        a = threading.Thread(target=run)
        a.start()
        self.assertTrue(entered.wait(1))
        done = threading.Event()
        def invalidate():
            instance[1].invalidate()
            done.set()
        b = threading.Thread(target=invalidate)
        b.start()
        try:
            self.assertTrue(done.wait(1))
        finally:
            release.set()
            a.join(3)
            b.join(3)
        self.assertFalse(errors)

    def test_noop_same_host_keeps_local_cache_and_generation(self):
        from types import SimpleNamespace
        from app.core.cache_dependencies import invalidate_sources_safely_after_commit
        self.get(self.windows)
        commits = []
        with patch.dict(os.environ, {"CANVIA_AUTOMATIONS_DB": str(self.root / "windows.sqlite")}):
            before = co.status()
            co.commit_with_cache_coherence(SimpleNamespace(commit=lambda: commits.append(1)), RT, changed=False)
            self.assertEqual(co.status(), before)
            self.assertEqual(invalidate_sources_safely_after_commit(RT, cache=self.windows[1], changed=False), frozenset())
        self.assertEqual(commits, [1])
        self.assertEqual(self.get(self.windows, loader=lambda: self.fail("no-op should hit")), 120)

    def test_noop_validates_registry_and_does_not_clear_pending_marker(self):
        from types import SimpleNamespace
        with patch.dict(os.environ, {"CANVIA_AUTOMATIONS_DB": str(self.root / "windows.sqlite")}):
            token = co._begin(RT)
            before = co.status()
            co.commit_with_cache_coherence(SimpleNamespace(commit=lambda: None), RT, changed=False)
            self.assertEqual(co.status(), before)
            with patch.dict(os.environ, {"CANVIA_CACHE_REGISTRY_ID": "invalid"}):
                with self.assertRaises(RuntimeError):
                    co.commit_with_cache_coherence(SimpleNamespace(commit=lambda: self.fail("blocked")), RT, changed=False)
            co._finish(token)

    def test_production_reader_restores_timeout_and_requests_committed_rows(self):
        from types import SimpleNamespace, ModuleType
        from unittest.mock import MagicMock, Mock
        import sys
        driver = SimpleNamespace(timeout=0)
        conn = MagicMock()
        conn.__enter__.return_value = conn
        conn.execution_options.return_value = conn
        conn.connection.driver_connection = driver
        bind = Mock()
        bind.connect.return_value = conn
        def execute(statement):
            self.assertEqual(driver.timeout, 3)
            self.assertEqual(statement, remote.AUDIT_QUERY)
            return SimpleNamespace(all=lambda: [(RT, 5, 1)])
        conn.execute.side_effect = execute
        sqlalchemy = ModuleType("sqlalchemy")
        sqlalchemy.text = lambda value: value
        db = ModuleType("app.database.sqlserver")
        db.sqlserver_engine = bind
        with patch.dict(sys.modules, {"sqlalchemy": sqlalchemy, "app.database.sqlserver": db}):
            self.assertEqual(remote._read_audit(bind), [(RT, 5, 1)])
            self.assertEqual(driver.timeout, 0)
            conn.execution_options.assert_called_with(isolation_level="READ COMMITTED")
            conn.execute.side_effect = RuntimeError("simulated SQL")
            with self.assertRaises(RuntimeError):
                remote._read_audit(bind)
            self.assertEqual(driver.timeout, 0)
            with self.assertRaises(RuntimeError):
                remote._read_audit(object())

    def test_other_bind_cannot_use_observation(self):
        obs, _ = self.windows
        obs.refresh(self.bind)
        self.assertIsNone(obs.versions(object(), {RT}))


if __name__ == "__main__":
    unittest.main()
