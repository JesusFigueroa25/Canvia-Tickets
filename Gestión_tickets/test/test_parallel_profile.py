"""Pruebas locales de instrumentación; no requieren SQL Server."""
import re
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import patch

from app.core.cache import DashboardCache
from app.core.cache_keys import build_cache_key
from app.core.parallel_profile import enabled
from app.repositories.tickets_parallel_sql import SQL_BASE, PROFILE_SELECT, profiled_sql_base
from app.services.tickets_parallel_engine import ParallelSnapshot
from app.services.tickets_parallel_cache import get_parallel_snapshot


def key(namespace, n=1):
    return build_cache_key(namespace=namespace, operation='snapshot', bind='test', scope='test', version='1', filters={'n': n})


def test_sql_instrumentation_preserves_original_batch():
    sql = profiled_sql_base()
    assert re.findall(r'INSERT INTO @CanviaProfile VALUES \((\d),', sql) == list('1234567')
    assert [sql.count(p) for p in (':desde', ':hasta_exclusiva', ':grupo')] == [1,1,1]
    assert 'SELECT etapa AS canvia_profile_stage' not in sql
    assert PROFILE_SELECT.count('SELECT') == 1
    original = re.sub(r'DECLARE @CanviaProfile TABLE[^\n]+\nDECLARE @CanviaStageStart[^\n]+\nDECLARE @CanviaStageEnd[^\n]+\n', '', sql)
    original = re.sub(r'\nSET @CanviaStageEnd = SYSUTCDATETIME\(\);\nINSERT INTO @CanviaProfile VALUES \(\d, DATEDIFF_BIG\(MICROSECOND, @CanviaStageStart, @CanviaStageEnd\)\);\nSET @CanviaStageStart = SYSUTCDATETIME\(\);\n', '', original)
    assert original == SQL_BASE


def test_stats_separate_namespace_and_eviction():
    c = DashboardCache(enabled=True, modules={'tickets_manual_updates', 'home'}, max_per_module=1)
    a = key('tickets_manual_updates'); b = key('home')
    c.get_or_load(a, lambda: {'rows': [1]})
    c.get_or_load(b, lambda: 2)
    c.get_or_load(b, lambda: 3)
    c.get_or_load(a, lambda: 0)['rows'].append(2)
    assert c.get_or_load(a, lambda: 0) == {'rows': [1]}
    c.get_or_load(key('tickets_manual_updates', 2), lambda: 3)
    ns = c.stats_for_namespace('tickets_manual_updates')
    assert ns['MISS'] == 2 and ns['HIT'] == 2 and ns['EVICTED'] == 1 and ns['entries'] == 1
    assert c.stats_for_namespace('home')['HIT'] == 1
    assert c.stats()['estimated_bytes'] == ns['estimated_bytes'] + c.stats_for_namespace('home')['estimated_bytes']


def test_profile_flag_and_copy_isolation(monkeypatch, caplog):
    monkeypatch.setenv('CANVIA_PARALLEL_PROFILE', '1')
    assert enabled()
    c = DashboardCache(enabled=True, modules={'tickets_manual_updates'})
    with caplog.at_level('INFO'):
        c.get_or_load(key('tickets_manual_updates'), lambda: {'items': [1]})
        c.get_or_load(key('tickets_manual_updates'), lambda: 0)['items'].append(2)
        assert c.get_or_load(key('tickets_manual_updates'), lambda: 0) == {'items': [1]}
    assert 'COPY | event=STORE' in caplog.text and 'COPY | event=HIT' in caplog.text
    assert 'ADMISSION' in caplog.text
    monkeypatch.setenv('CANVIA_PARALLEL_PROFILE', '0')
    assert not enabled()
    caplog.clear()
    with caplog.at_level('INFO'):
        c.get_or_load(key('tickets_manual_updates'), lambda: 0)
    assert '[PARALLEL PROFILE]' not in caplog.text


def test_adapter_profile_snapshot_parity(monkeypatch, caplog):
    from app.services import tickets_parallel_cache as adapter
    monkeypatch.setattr(adapter.settings, 'CANVIA_CACHE_PARALLEL_LOCAL_COHERENCE', True)
    db = SimpleNamespace(info={'parallel_cache_scope': 'test'}, get_bind=lambda: 'db')
    d = date(2026, 11, 1); end = date(2026, 11, 30)
    parents = [{'Ticket_Padre': 'A', 'Tipo_Padre': 'Incident', 'Proyecto': 'P', 'Fuente_Metadatos': 'Consolidado'}, {'Ticket_Padre': 'B', 'Tipo_Padre': 'Incident', 'Proyecto': 'P', 'Fuente_Metadatos': 'Consolidado'}]
    rows = [dict(Ticket_Padre=t, Tipo_Padre='Incident', Resolutor='Actor', Inicio=datetime(2026,11,1,9), Fin=datetime(2026,11,1,10), Report_Time_ID=i) for i,t in enumerate(('A','B'),1)]
    expected = ParallelSnapshot(d,end,parents,rows,rows)
    for flag in ('0','1'):
        monkeypatch.setenv('CANVIA_PARALLEL_PROFILE', flag)
        c = DashboardCache(enabled=True, modules={'tickets_manual_updates'})
        with caplog.at_level('INFO'):
            first = get_parallel_snapshot(db,d,end,'G',lambda: ParallelSnapshot(d,end,parents,rows,rows),cache=c)
            first.parents[('A','Incident')]['Proyecto'] = 'changed'
            hit = get_parallel_snapshot(db,d,end,'G',lambda: (_ for _ in ()).throw(AssertionError('unexpected MISS')),cache=c)
        assert hit.parents == expected.parents and hit.relations == expected.relations
        assert hit.monthly(set(hit.parents)) == expected.monthly(set(expected.parents))
        assert hit.tickets(set(hit.parents),1,10) == expected.tickets(set(expected.parents),1,10)
    assert 'STRUCTURE | field=parents' in caplog.text and 'REBUILD' in caplog.text and 'NAMESPACE' in caplog.text
