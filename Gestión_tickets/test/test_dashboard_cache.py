import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
from time import monotonic, sleep
from datetime import date
from decimal import Decimal

from app.core.cache import DashboardCache
from app.core.cache_keys import build_cache_key
from app.core.cache_dependencies import invalidate_sources_after_commit


def key(n=1, *, namespace='tickets_manual_updates', scope='authorized-test', bind='db1', **kwargs):
    return build_cache_key(namespace=namespace, operation='snapshot', bind=bind, scope=scope,
                           version='1', filters={'n': n, **kwargs})


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.c = DashboardCache(enabled=True, modules={'tickets_manual_updates', 'other'},
                                ttl=10, max_per_module=2, max_entries=3, clock=lambda: self.now)

    def test_hit_and_copy(self):
        k = key()
        data = {'rows': [1, 2]}
        self.c.get_or_load(k, lambda: data)['rows'].append(3)
        self.c.get_or_load(k, lambda: self.fail('HIT'))['rows'].append(4)
        self.assertEqual(self.c.get_or_load(k, lambda: self.fail('HIT')), {'rows': [1, 2]})
        self.assertEqual(self.c.stats()['HIT'], 2)

    def test_empty_and_none(self):
        for n, value in enumerate(([], {}, None, 0, False)):
            self.assertEqual(self.c.get_or_load(key(n), lambda: value), value)
            self.assertEqual(self.c.get_or_load(key(n), lambda: self.fail('HIT')), value)

    def test_scope_and_db_isolation(self):
        for i, k in enumerate([key(), key(scope='other'), key(bind='db2')]):
            self.assertEqual(self.c.get_or_load(k, lambda: i), i)
        self.assertEqual(self.c.stats()['MISS'], 3)

    def test_bypass(self):
        for k in [None, key(scope=None), key(namespace='disabled')]:
            self.assertEqual(self.c.get_or_load(k, lambda: 1), 1)
            self.assertEqual(self.c.get_or_load(k, lambda: 2), 2)
        self.assertEqual(self.c.stats()['entries'], 0)
        self.c.enabled = False
        self.c.get_or_load(key(), lambda: 1)
        self.assertEqual(self.c.stats()['entries'], 0)

    def test_ttl_absolute(self):
        self.c.get_or_load(key(), lambda: 1)
        self.now = 9.9
        self.assertEqual(self.c.get_or_load(key(), lambda: 2), 1)
        self.now = 10
        self.assertEqual(self.c.get_or_load(key(), lambda: 3), 3)
        self.assertEqual(self.c.stats()['EXPIRED'], 1)

    def test_ttl_after_load(self):
        def loader():
            self.now = 50
            return 1
        self.c.get_or_load(key(), loader)
        self.now = 59
        self.assertEqual(self.c.get_or_load(key(), lambda: 2), 1)
        self.now = 60
        self.assertEqual(self.c.get_or_load(key(), lambda: 2), 2)

    def test_lru_module(self):
        for n in [1, 2, 1, 3]:
            self.c.get_or_load(key(n), lambda: n)
        self.assertEqual(self.c.get_or_load(key(1), lambda: self.fail('HIT')), 1)
        self.assertEqual(self.c.get_or_load(key(2), lambda: 22), 22)
        self.assertEqual(self.c.stats()['entries'], 2)

    def test_global_entries(self):
        for n, m in [(1, 'other'), (2, 'other'), (1, 'tickets_manual_updates'), (2, 'tickets_manual_updates')]:
            self.c.get_or_load(key(n, namespace=m), lambda: n)
        self.assertEqual(self.c.stats()['entries'], 3)
        self.assertEqual(self.c.stats()['EVICTED'], 1)

    def test_weight_and_unsupported(self):
        c = DashboardCache(enabled=True, modules={'tickets_manual_updates'}, max_bytes=4096, max_bytes_per_module=4096)
        for n in range(6):
            c.get_or_load(key(n), lambda: 'x'*1000)
        self.assertLessEqual(c.stats()['estimated_bytes'], 4096)
        self.assertGreater(c.stats()['EVICTED'], 0)
        huge = 'x'*5000
        self.assertEqual(c.get_or_load(key(99), lambda: huge), huge)
        obj = object()
        self.assertIs(c.get_or_load(key(100), lambda: obj), obj)
        self.assertEqual(c.stats()['SKIPPED'], 2)

    def test_keys_preserve_semantics(self):
        def k(filters, version='1', source_versions=None):
            return build_cache_key(namespace='m', operation='a', bind='db', scope='s', version=version,
                                   filters=filters, source_versions=source_versions)
        self.assertEqual(k({'a':1,'b':2}), k({'b':2,'a':1}))
        self.assertNotEqual(k({'a':[1,2]}), k({'a':[2,1]}))
        self.assertNotEqual(k({'a':True}), k({'a':1}))
        self.assertNotEqual(k({'a':None}), k({}))
        self.assertNotEqual(k({'a':'A'}), k({'a':'a'}))
        self.assertNotEqual(k({'a':date(2026,1,1)}), k({'a':'2026-01-01'}))
        self.assertNotEqual(k({},'1'), k({},'2'))
        self.assertNotEqual(k({},source_versions={'a':1}), k({},source_versions={'a':2}))
        self.c.get_or_load(key(d=Decimal('1.20')), lambda: 1)
        self.assertEqual(self.c.get_or_load(key(d=Decimal('1.20')), lambda: 2), 1)

    def test_failures_not_cached(self):
        def fail():
            raise RuntimeError('fixture')
        with self.assertRaises(RuntimeError): self.c.get_or_load(key(), fail)
        self.assertEqual(self.c.stats()['inflight_keys'], 0)
        self.assertEqual(self.c.get_or_load(key(), lambda: 7), 7)

    def wait_stat(self, name, count):
        deadline = monotonic() + 3
        while monotonic() < deadline:
            if self.c.stats().get(name, 0) >= count: return
            sleep(.005)
        self.fail('No se observo '+name)

    def test_single_flight(self):
        started, release = Event(), Event()
        def loader():
            started.set()
            if not release.wait(3): raise TimeoutError()
            return [1]
        with ThreadPoolExecutor(max_workers=3) as pool:
            f1 = pool.submit(self.c.get_or_load, key(), loader)
            self.assertTrue(started.wait(3))
            f2 = pool.submit(self.c.get_or_load, key(), lambda: self.fail('duplicado'))
            try: self.wait_stat('WAIT', 1)
            finally: release.set()
            self.assertEqual(f1.result(3), [1])
            self.assertEqual(f2.result(3), [1])
        self.assertEqual(self.c.stats()['MISS'], 1)

    def test_distinct_keys_parallel(self):
        started, release = Event(), Event()
        def loader():
            started.set()
            if not release.wait(3): raise TimeoutError()
            return 1
        with ThreadPoolExecutor(max_workers=2) as pool:
            f = pool.submit(self.c.get_or_load, key(1), loader)
            self.assertTrue(started.wait(3))
            try: self.assertEqual(pool.submit(self.c.get_or_load, key(2), lambda: 2).result(2), 2)
            finally: release.set()
            self.assertEqual(f.result(3), 1)

    def test_inflight_invalidation(self):
        started, release = Event(), Event()
        def loader():
            started.set()
            if not release.wait(3): raise TimeoutError()
            return 'old'
        with ThreadPoolExecutor(max_workers=2) as pool:
            old = pool.submit(self.c.get_or_load, key(), loader)
            self.assertTrue(started.wait(3))
            try:
                invalidate_sources_after_commit('tickets_report_times', cache=self.c)
                self.assertEqual(pool.submit(self.c.get_or_load, key(), lambda: 'new').result(2), 'new')
            finally: release.set()
            self.assertEqual(old.result(3), 'old')
        self.assertEqual(self.c.get_or_load(key(), lambda: self.fail('HIT')), 'new')
        self.assertEqual(self.c.stats()['DISCARDED'], 1)

    def test_dependency_invalidation(self):
        for source in ['tickets_report_times','incident_consolidated','requirement_consolidated','task_consolidated']:
            self.c.get_or_load(key(), lambda: 1)
            self.c.get_or_load(key(namespace='other'), lambda: 2)
            invalidate_sources_after_commit(source, cache=self.c)
            self.assertEqual(self.c.stats()['entries'], 1)
            self.assertEqual(self.c.get_or_load(key(namespace='other'), lambda: self.fail('HIT')), 2)
        invalidate_sources_after_commit('unknown', cache=self.c)
        self.assertEqual(self.c.stats()['entries'], 0)

    def test_concurrent_error_releases_waiters(self):
        started, release = Event(), Event()
        def fail():
            started.set()
            if not release.wait(3): raise TimeoutError()
            raise RuntimeError('fixture')
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(self.c.get_or_load, key(), fail)
            self.assertTrue(started.wait(3))
            b = pool.submit(self.c.get_or_load, key(), lambda: self.fail('duplicado'))
            try: self.wait_stat('WAIT', 1)
            finally: release.set()
            for f in (a,b):
                with self.assertRaises(RuntimeError): f.result(3)
        self.assertEqual(self.c.get_or_load(key(), lambda: 1), 1)

    def test_inflight_limit(self):
        c = DashboardCache(enabled=True, modules={'tickets_manual_updates'}, max_inflight=1)
        started, release, second = Event(), Event(), Event()
        def loader():
            started.set()
            if not release.wait(3): raise TimeoutError()
            return 1
        def loader2():
            second.set()
            return 2
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(c.get_or_load, key(1), loader)
            self.assertTrue(started.wait(3))
            b = pool.submit(c.get_or_load, key(2), loader2)
            try:
                deadline = monotonic()+2
                while c.stats()['inflight_keys'] != 2 and monotonic()<deadline: sleep(.005)
                self.assertEqual(c.stats()['inflight_keys'], 2)
                self.assertFalse(second.is_set())
            finally: release.set()
            self.assertEqual(a.result(3), 1)
            self.assertEqual(b.result(3), 2)


if __name__ == '__main__':
    unittest.main()
