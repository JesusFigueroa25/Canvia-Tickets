"""Cache de Horas: pruebas aisladas, sin escritura de BD ni ETL."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pydantic import BaseModel
from app.core.cache import DashboardCache
from app.core.cache_dependencies import invalidate_sources_after_commit
from app.core.resolutor_horas_cache_namespaces import HORAS_POR_MODULO, NAMESPACES_HORAS
from app.services import consolidated_dashboard_cache as servicio


class Filtros(BaseModel):
    grupo_resolutor: str | list[str] | None = None
    nombre_resolutor: str | None = None
    ticket_id: str | None = None


class TestCacheResolutorHoras(unittest.TestCase):
    def setUp(self):
        self.horas = HORAS_POR_MODULO["requirement_consolidated"]
        self.cache = DashboardCache(enabled=True, modules=NAMESPACES_HORAS | {"requirement_consolidated"})
        self.db = SimpleNamespace(info={"consolidated_cache_scope":"test", "phase13_cache_scope":"test"},
                                  get_bind=lambda: "test-bind", new=[], dirty=[], deleted=[],
                                  in_transaction=lambda: False)
        self.filtros = Filtros(grupo_resolutor="GRUPO A")
        self.settings = SimpleNamespace(
            CANVIA_CACHE_CONSOLIDATED_LOCAL_COHERENCE=True,
            CANVIA_CONSOLIDATED_SHARED_CACHE=False,
            CANVIA_CACHE_PHASE13_LOCAL_COHERENCE=True,
            CANVIA_PHASE13_SHARED_CACHE=False,
            CANVIA_CACHE_PHASE14_LOCAL_COHERENCE=True,
            CANVIA_CACHE_SQL_DETECTION=True,
        )
        patcher = patch.object(servicio, "settings", self.settings)
        patcher.start()
        self.addCleanup(patcher.stop)

    def leer(self, ns, loader, filtros=None, params=None):
        return servicio.cached_consolidated_read(
            self.db, ns, "resolutores_agregado", filtros or self.filtros,
            params or {}, loader, cache=self.cache)

    def test_separacion_e_invalidacion_rt(self):
        self.assertEqual(self.leer("requirement_consolidated", lambda: 10), 10)
        self.assertEqual(self.leer(self.horas, lambda: 123, params={"metrica":"horas"}), 123)
        self.assertEqual(self.leer(self.horas, lambda: 456, params={"metrica":"horas"}), 123)
        invalidate_sources_after_commit("tickets_report_times", cache=self.cache)
        self.assertEqual(self.leer(self.horas, lambda: 456, params={"metrica":"horas"}), 456)
        self.assertEqual(self.leer("requirement_consolidated", lambda: 99), 10)

    def test_importacion_modulo_invalida_sus_horas(self):
        self.assertEqual(self.leer(self.horas, lambda: 123), 123)
        invalidate_sources_after_commit("requirement_consolidated", cache=self.cache)
        self.assertEqual(self.leer(self.horas, lambda: 456), 456)

    def test_coherencia_rt_desactivada_bypass_solo_horas(self):
        self.settings.CANVIA_CACHE_SQL_DETECTION = False
        self.assertEqual(self.leer(self.horas, lambda: 1), 1)
        self.assertEqual(self.leer(self.horas, lambda: 2), 2)
        self.assertEqual(self.leer("requirement_consolidated", lambda: 10), 10)
        self.assertEqual(self.leer("requirement_consolidated", lambda: 20), 10)

    def test_aislamiento_grupos_y_modulos(self):
        self.assertEqual(self.leer(self.horas, lambda: 1), 1)
        self.assertEqual(self.leer(self.horas, lambda: 9, Filtros(grupo_resolutor="GRUPO B")), 9)
        self.assertEqual(self.leer(HORAS_POR_MODULO["incident_sla"], lambda: 5), 5)
        self.assertEqual(self.leer(self.horas, lambda: 2), 1)

    def test_namespace_no_habilitado_bypass(self):
        self.cache.modules = frozenset({"requirement_consolidated"})
        self.assertEqual(self.leer(self.horas, lambda: 1), 1)
        self.assertEqual(self.leer(self.horas, lambda: 2), 2)


if __name__ == "__main__":
    unittest.main()
