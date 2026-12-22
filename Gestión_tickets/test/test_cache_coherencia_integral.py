"""Regresión fase 5.2. No utiliza SQL Server ni ServiceAide."""
import os
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app.core import cache_coherence as co
from app.core.cache import DashboardCache
from app.core.cache_keys import build_cache_key
from app.core.cache_dependencies import SOURCE_DEPENDENCIES
from app.services import automatizaciones_service
from app.services.tickets_parallel_cache import get_parallel_snapshot, settings
from datetime import date

class Integral(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'shared.sqlite'
        env=patch.dict(os.environ, {'CANVIA_AUTOMATIONS_DB':str(self.path),'CANVIA_CACHE_REGISTRY_ID':''})
        env.start(); self.addCleanup(env.stop)
        self.mods=set().union(*SOURCE_DEPENDENCIES.values(), SOURCE_DEPENDENCIES.keys())
        self.cache=DashboardCache(enabled=True,modules=self.mods,coherence_key=co.coherent_cache_key)
        self.val=1

    def read(self, m):
        key=build_cache_key(namespace=m,operation='k',scope='a',bind='db',version='1',filters={})
        return self.cache.get_or_load(key,lambda:self.val)

    def test_matrix_all_sources(self):
        for source, targets in SOURCE_DEPENDENCIES.items():
            self.cache.invalidate()
            self.val=1
            for m in self.mods: self.assertEqual(self.read(m),1)
            co.commit_with_cache_coherence(SimpleNamespace(commit=lambda:setattr(self,'val',2)),source)
            for m in self.mods:
                self.assertEqual(self.read(m),2 if m in targets or m==source else 1, (source,m))
        self.assertFalse(co.status()['marcadores_pendientes'])

    def test_migration_keeps_history_epochs_and_markers(self):
        with closing(sqlite3.connect(self.path)) as c, c:
            c.executescript("""CREATE TABLE occupancy_cache_epoch(source TEXT PRIMARY KEY, epoch TEXT NOT NULL);
                INSERT INTO occupancy_cache_epoch VALUES ('tickets_report_times','old'),('tickets_manual_updates','old2');
                CREATE TABLE occupancy_cache_writer(token TEXT PRIMARY KEY, source TEXT NOT NULL, started TEXT NOT NULL);
                INSERT INTO occupancy_cache_writer VALUES ('marker','tickets_report_times','old');
                CREATE TABLE legacy_history(id INTEGER); INSERT INTO legacy_history VALUES (3);""")
        st=co.status()
        self.assertEqual(st['generaciones']['tickets_report_times'],'old')
        self.assertEqual(st['generaciones']['tickets_manual_updates'],'old2')
        self.assertEqual(len(st['generaciones']),len(SOURCE_DEPENDENCIES))
        self.assertEqual(st['marcadores_pendientes'][0]['id'],'marker')
        with closing(sqlite3.connect(self.path)) as c, c:
            self.assertEqual(c.execute('SELECT id FROM legacy_history').fetchone()[0],3)

    def test_wrong_existing_registry_bypass_and_blocks_commit(self):
        self.assertEqual(self.read('tickets_ocupabilidad'),1)
        expected=co.status()['registro_id']
        with patch.dict(os.environ,{'CANVIA_AUTOMATIONS_DB':str(self.path.with_name('other.sqlite'))}):
            self.assertNotEqual(co.status()['registro_id'],expected)
            with patch.dict(os.environ,{'CANVIA_CACHE_REGISTRY_ID':expected}):
                self.val=2
                self.assertEqual(self.read('tickets_ocupabilidad'),2)
                self.assertEqual(self.cache.stats()['entries'],0)
                with self.assertRaises(RuntimeError):
                    co.commit_with_cache_coherence(SimpleNamespace(commit=lambda:self.fail('SQL commit')), 'tickets_report_times')

    def test_wrong_missing_file_blocks_commit(self):
        expected=co.status()['registro_id']
        with patch.dict(os.environ,{'CANVIA_AUTOMATIONS_DB':str(self.path.with_name('missing.sqlite')), 'CANVIA_CACHE_REGISTRY_ID':expected}):
            with self.assertRaises(RuntimeError):
                co.commit_with_cache_coherence(SimpleNamespace(commit=lambda:self.fail('SQL commit')), 'tickets_report_times')

    def test_obsolete_entries_removed_only_affected(self):
        self.read('tickets_ocupabilidad'); self.read('incident_consolidated')
        co.commit_with_cache_coherence(SimpleNamespace(commit=lambda:setattr(self,'val',2)), 'tickets_report_times')
        self.assertEqual(self.read('tickets_ocupabilidad'),2)
        self.assertEqual(self.read('incident_consolidated'),1)
        self.assertEqual(self.cache.stats()['entries'],2)
        self.assertEqual(self.cache.stats()['OBSOLETE_GENERATION'],1)

    def test_incomplete_existing_registry_bypasses_and_blocks_write(self):
        co.status()
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute("DELETE FROM occupancy_cache_epoch WHERE source='tickets_report_times'")
        self.assertEqual(self.read('tickets_ocupabilidad'),1)
        self.assertEqual(self.cache.stats()['entries'],0)
        with self.assertRaises(RuntimeError):
            co.commit_with_cache_coherence(SimpleNamespace(commit=lambda:self.fail('SQL commit')), 'tickets_report_times')

    def test_parallel_refuses_open_transactions_and_dirty_orm(self):
        self.cache.modules=frozenset({'tickets_manual_updates'})
        db=SimpleNamespace(info={'parallel_cache_scope':'a'},get_bind=lambda:'db',in_transaction=lambda:True)
        with patch.object(settings,'CANVIA_CACHE_PARALLEL_LOCAL_COHERENCE',True):
            self.assertIs(get_parallel_snapshot(db,date(2026,1,1),date(2026,1,2),'G',lambda:db,cache=self.cache),db)
            db.in_transaction=lambda:False
            db.dirty=[object()]
            self.assertIs(get_parallel_snapshot(db,date(2026,1,1),date(2026,1,2),'G',lambda:db,cache=self.cache),db)
        self.assertEqual(self.cache.stats()['entries'],0)

    def test_diagnostic_registry_id_matches_local(self):
        info=automatizaciones_service.coherencia_cache()
        self.assertEqual(info['registro_id'],co.status()['registro_id'])
        self.assertEqual(info['pid'],os.getpid())
        self.assertNotIn('sqlite',info)

if __name__=='__main__': unittest.main()

