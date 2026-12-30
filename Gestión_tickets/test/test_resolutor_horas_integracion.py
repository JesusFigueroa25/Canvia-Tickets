"""Compilar consultas MSSQL sin conectar, probar dependencias y claves.
Ejecutar en entorno backend con SQLAlchemy y dependencias del proyecto.
"""
import unittest
from datetime import date
from unittest.mock import Mock, patch
from types import SimpleNamespace
from sqlalchemy.dialects import mssql
from app.repositories.resolutor_horas_repository import construir_consultas_horas, MODULOS
from app.schemas.consolidated_import_schema import IncidentConsolidatedDashboardFilters, RequirementConsolidatedDashboardFilters
from app.schemas.task_consolidated_schema import TaskConsolidatedDashboardFilters
from app.schemas.change_consolidated_schema import ChangeConsolidatedDashboardFilters
from app.schemas.sla_import_schema import IncidentSLADashboardFilters, RequirementSLADashboardFilters
from app.core.cache_dependencies import SOURCE_DEPENDENCIES, invalidate_sources_after_commit
from app.core.cache_sql_coherence import relevant_sources
from app.core.resolutor_horas_cache_namespaces import HORAS_POR_MODULO, NAMESPACES_HORAS

SCHEMAS = dict(zip(MODULOS, [
    IncidentConsolidatedDashboardFilters, RequirementConsolidatedDashboardFilters,
    TaskConsolidatedDashboardFilters, ChangeConsolidatedDashboardFilters,
    IncidentSLADashboardFilters, RequirementSLADashboardFilters,
]))


class TestConsultaHoras(unittest.TestCase):
    def test_seis_universos_y_filtros(self):
        for modulo, schema in SCHEMAS.items():
            with self.subTest(modulo=modulo):
                grupo = ["GRUPO A", "GRUPO B"] if MODULOS[modulo][3] else "GRUPO A"
                filtros = schema(desde=date(2026,5,1), hasta=date(2026,5,31),
                                 periodo="2026-05", nombre_resolutor="AUTOR CONTROL",
                                 grupo_resolutor=grupo, ticket_id="100-TEST")
                q, nombres = construir_consultas_horas(modulo, filtros)
                sql = str(q.compile(dialect=mssql.dialect(), compile_kwargs={"literal_binds": True}))
                asignados = str(nombres.compile(dialect=mssql.dialect(), compile_kwargs={"literal_binds": True}))
                self.assertIn("EXISTS", sql)
                self.assertIn("tickets_report_times", sql)
                self.assertIn("Action_Start_Date", sql)
                self.assertIn("Segundos", sql)
                self.assertIn("100-TEST", sql)
                self.assertIn("GRUPO A", sql)
                self.assertNotIn("AUTOR CONTROL", sql)
                self.assertNotIn("AUTOR CONTROL", asignados)
                self.assertNotIn(f"{modulo}.Fecha_Apertura", sql)
                self.assertNotIn(f"{modulo}.Fecha_Creacion", sql)
                self.assertEqual(filtros.nombre_resolutor, "AUTOR CONTROL")
                if MODULOS[modulo][3]:
                    self.assertIn("GRUPO B", sql)
                self.assertIn(modulo, sql)

    def test_vinculo_y_tipos_sin_filtros(self):
        for modulo, schema in SCHEMAS.items():
            with self.subTest(modulo=modulo):
                q, _ = construir_consultas_horas(modulo, schema())
                sql = str(q.compile(dialect=mssql.dialect(), compile_kwargs={"literal_binds": True}))
                self.assertIn(MODULOS[modulo][2], sql)
                self.assertIn("EXISTS", sql)
                self.assertNotIn("BASE DE DATOS Y EBS", sql)
                self.assertNotIn("tickets_manual_updates", sql)


class TestDependenciasHoras(unittest.TestCase):
    def test_rt_invalida_solo_adicion_nuevos_namespaces(self):
        self.assertTrue(NAMESPACES_HORAS <= SOURCE_DEPENDENCIES["tickets_report_times"])
        self.assertNotIn("incident_consolidated", SOURCE_DEPENDENCIES["tickets_report_times"])
        for modulo, namespace in HORAS_POR_MODULO.items():
            self.assertIn(namespace, SOURCE_DEPENDENCIES[modulo])
            self.assertEqual(relevant_sources(namespace), frozenset({"tickets_report_times"}))

    def test_invalidacion_post_commit(self):
        cache = Mock()
        invalidos = invalidate_sources_after_commit("tickets_report_times", cache=cache)
        self.assertTrue(NAMESPACES_HORAS <= invalidos)
        cache.invalidate.assert_called_once_with(invalidos)

    def test_cache_base_sin_resolutor_para_reutilizar_pagina(self):
        from app.services import resolutor_horas_service as servicio
        f = RequirementConsolidatedDashboardFilters(nombre_resolutor="Pérez,Ana")
        base = {"filas": [], "asignados": []}
        with patch("app.services.consolidated_dashboard_cache.cached_consolidated_read", return_value=base) as cached:
            servicio.obtener_rendimiento_horas(None, "requirement_consolidated", f, cache_dashboard=True)
            args = cached.call_args.args
            self.assertEqual(args[1], HORAS_POR_MODULO["requirement_consolidated"])
            self.assertIsNone(args[3].nombre_resolutor)
            self.assertEqual(args[4]["metrica"], "horas")
            self.assertEqual(f.nombre_resolutor, "Pérez,Ana")


if __name__ == "__main__":
    unittest.main()
