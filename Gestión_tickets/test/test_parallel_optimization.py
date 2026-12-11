"""Pruebas de compactación y aislamiento; no requieren SQL Server."""
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
import pickle
import pytest
from app.core.cache import DashboardCache, _data_size
from app.services import tickets_parallel_cache as adapter
from app.services.tickets_parallel_engine import ParallelSnapshot
from app.repositories.tickets_parallel_sql import SQL_BASE


def test_codec_roundtrip_types_and_isolation():
    d = datetime(2026, 1, 1, tzinfo=timezone.utc)
    dto = {"rows": {("A", "Incident"): [d, date(2026, 1, 1), time(1), timedelta(seconds=3), Decimal("1.10"), UUID(int=1), {1, 2}, frozenset({3}), None, b"a"]}}
    packed = adapter._pack_data(dto)
    assert type(packed) is bytes
    first = adapter._decode_data(packed)
    assert first == dto
    first["rows"][("A", "Incident")].append("changed")
    assert adapter._decode_data(packed) == dto


def test_restricted_decoder():
    with pytest.raises(pickle.UnpicklingError):
        adapter._decode_data(pickle.dumps(eval))
    with pytest.raises(pickle.UnpicklingError):
        adapter._decode_data(pickle.dumps([1, 2]))


def test_unsupported_dto_keeps_previous_path():
    dto = {"unsupported": object()}
    assert adapter._pack_data(dto) is dto


def test_compaction_and_concurrent_reads(monkeypatch):
    monkeypatch.setattr(adapter.settings, "CANVIA_CACHE_PARALLEL_LOCAL_COHERENCE", True)
    d = date(2026, 1, 1)
    e = date(2026, 1, 31)
    parents = [dict(Ticket_Padre=str(i), Tipo_Padre="Incident", Proyecto="P", Prioridad="P1", Descripcion=f"Ticket {i}", Fuente_Metadatos="Consolidado") for i in range(200)]
    rows = [dict(Ticket_Padre=str(i), Tipo_Padre="Incident", Resolutor="A"+str(i//2), Inicio=datetime(2026,1,1,9), Fin=datetime(2026,1,1,10), Report_Time_ID=i) for i in range(200)]
    def loader():
        return ParallelSnapshot(d,e,parents,rows,rows)
    expected = loader()
    data = adapter.snapshot_to_data(expected)
    packed = adapter._pack_data(data)
    assert type(packed) is bytes
    assert _data_size(packed, 10**8) < _data_size(data, 10**8)
    cache = DashboardCache(enabled=True, modules={adapter.NAMESPACE})
    def get():
        db = SimpleNamespace(info={"parallel_cache_scope": "test"}, get_bind=lambda: "db")
        return adapter.get_parallel_snapshot(db,d,e,"G",loader,cache=cache)
    first = get()
    first.explorer[next(iter(first.explorer))]["proyecto"] = "changed"
    def work(_):
        snap = get()
        assert snap.parents == expected.parents
        assert snap.relations == expected.relations
        assert snap.originals == expected.originals
        assert snap.monthly(set(snap.parents)) == expected.monthly(set(expected.parents))
        assert snap.tickets(set(snap.parents),1,10) == expected.tickets(set(expected.parents),1,10)
        snap.parents[("0","Incident")]["Proyecto"] = "changed"
    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(work, range(12)))
    assert cache.stats()["MISS"] == 1
    cache.invalidate({adapter.NAMESPACE})
    assert get().parents == expected.parents
    assert cache.stats()["MISS"] == 2


def test_sql_interval_projection_and_parameters():
    part = SQL_BASE.split("-- ETAPA 6.")[1].split("-- ETAPA 7.")[0]
    projection = part.split("SELECT",1)[1].split("INTO #canvia_pa_Intervalos",1)[0]
    assert [x.strip() for x in projection.split(",")] == ["m.Report_Time_ID","m.Ticket_Padre","m.Tipo_Padre","m.Resolutor","m.Inicio","m.Fin"]
    assert [SQL_BASE.count(p) for p in (":desde",":hasta_exclusiva",":grupo")] == [1,1,1]
    assert "u.Descripcion_Origen" in SQL_BASE
    assert SQL_BASE.count("OPTION (RECOMPILE)") == 3
