"""Verificaciones estructurales del lote; la paridad SQL real se mide por HTTP."""
import re
from app.repositories.tickets_parallel_sql import SQL_BASE, TEMP_TABLES, profiled_sql_base


def test_parent_catalog_once_and_narrow_mapping():
    for table in ('task_consolidated', 'incident_consolidated', 'requirement_consolidated'):
        assert SQL_BASE.count('dbo.' + table) == 1
    mapping = SQL_BASE.split('-- ETAPA 4.')[1].split('-- ETAPA 5.')[0]
    assert 'SELECT DISTINCT Ticket_Padre' in mapping
    assert 'SELECT\n    b.*' not in mapping
    assert 'LEFT JOIN #canvia_pa_CatalogoPadres c' in mapping
    assert 'CREATE UNIQUE CLUSTERED INDEX IX_CatalogoPadres' in mapping
    assert 'AND da.Ticket_Origen IS NULL' in mapping
    assert 'AND c.Requerimiento_ID IS NULL' in mapping
    assert 'AND c.Incidente_ID IS NULL' in mapping


def test_fallback_keeps_latest_and_no_lob_in_sort():
    metadata = SQL_BASE.split('-- ETAPA 5.')[1].split('-- ETAPA 6.')[0]
    ranking = metadata.split('WITH UltimoDirecto AS (')[1].split('SELECT Ticket_Padre, Tipo_Padre, Report_Time_ID\nINTO')[0]
    assert 'ORDER BY Fin_Original DESC, Inicio_Original DESC, Report_Time_ID DESC' in ranking
    assert 'PARTITION BY Ticket_Padre, Tipo_Padre' in ranking
    assert 'Descripcion' not in ranking
    assert "Fuente_Clasificacion = N'Report Times (respaldo)'" in ranking
    assert 'WHERE rn = 1' in metadata
    assert 'ON u.Report_Time_ID = r.Report_Time_ID' in metadata
    assert 'ELSE u.Descripcion_Origen' in metadata
    assert 'Proyecto COLLATE Latin1_General_100_BIN2' in metadata
    assert 'CREATE UNIQUE INDEX IX_Padres' in metadata


def test_temp_cleanup_and_profile_contract():
    created = re.findall(r'\bINTO\s+(#canvia_pa_\w+)', SQL_BASE)
    assert len(created) == len(set(created)) == len(TEMP_TABLES)
    assert tuple(created) == TEMP_TABLES
    assert [SQL_BASE.count(p) for p in (':desde', ':hasta_exclusiva', ':grupo')] == [1,1,1]
    assert re.findall(r'INSERT INTO @CanviaProfile VALUES \((\d),', profiled_sql_base()) == list('1234567')
    assert 'dbo.' not in SQL_BASE.split('-- ETAPA 5.')[1]
