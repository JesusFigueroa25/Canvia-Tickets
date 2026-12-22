"""Pruebas sin Jaspersoft ni SQL Server. SQLite temporal y commits simulados."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.core import cache_coherence as coherence
from app.core.cache import DashboardCache
from app.core.cache_keys import build_cache_key
from app.automations import engine, store
from app.services import automatizaciones_service


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {
            "CANVIA_AUTOMATIONS_DB": str(self.root / "automations.sqlite3"),
            "CANVIA_AUTOMATIONS_ALLOW_IMPORT": "0",
            "CANVIA_CACHE_REGISTRY_ID": "",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.data = self.root / "datos.txt"
        self.data.write_text("anterior", encoding="utf-8")
        self.cache = DashboardCache(
            enabled=True,
            modules={"tickets_ocupabilidad", "tickets_manual_updates",
                     "n1_cedsp", "incident_consolidated", "requirement_manual_updates"},
            coherence_key=coherence.coherent_cache_key,
        )

    def read(self, module="tickets_ocupabilidad", loader=None):
        key = build_cache_key(namespace=module, operation="kpis", bind="db",
                              scope="test", version="1", filters={})
        return self.cache.get_or_load(key, loader or self.data.read_text)

    def external_writer(self, source, crash=False):
        script = """
import os, sys
from pathlib import Path
from app.core.cache_coherence import commit_with_cache_coherence
class DB:
    def commit(self):
        Path(sys.argv[1]).write_text("nuevo", encoding="utf-8")
        if sys.argv[3] == "1":
            os._exit(17)
commit_with_cache_coherence(DB(), sys.argv[2])
"""
        return subprocess.run([sys.executable, "-c", script, str(self.data),
                               source, str(int(crash))],
                              capture_output=True, text=True, timeout=20)

    def test_commit_en_otro_proceso_actualiza_lectura(self):
        self.assertEqual(self.read(), "anterior")
        self.assertEqual(self.read(), "anterior")
        self.assertEqual(self.cache.stats()["HIT"], 1)
        writer = self.external_writer("tickets_report_times")
        self.assertEqual(writer.returncode, 0, writer.stderr)
        self.assertEqual(self.read(), "nuevo")
        self.assertEqual(self.read(), "nuevo")
        self.assertEqual(self.cache.stats()["HIT"], 2)
        self.assertFalse(coherence.status()["marcadores_pendientes"])

    def test_manual_invalida_namespace_propio_y_ocupabilidad(self):
        self.assertEqual(self.read("tickets_manual_updates"), "anterior")
        self.assertEqual(self.read("requirement_manual_updates"), "anterior")
        self.assertEqual(self.read(), "anterior")
        writer = self.external_writer("tickets_manual_updates")
        self.assertEqual(writer.returncode, 0, writer.stderr)
        for module in ("tickets_manual_updates", "requirement_manual_updates", "tickets_ocupabilidad"):
            self.assertEqual(self.read(module), "nuevo")

    def test_modulo_no_dependiente_conserva_cache(self):
        self.assertEqual(self.read("incident_consolidated"), "anterior")
        writer = self.external_writer("tickets_report_times")
        self.assertEqual(writer.returncode, 0, writer.stderr)
        self.assertEqual(self.read("incident_consolidated"), "anterior")
        self.assertEqual(self.cache.stats()["HIT"], 1)

    def test_marcador_activo_bypass_y_lecturas_no_cacheadas(self):
        self.assertEqual(self.read(), "anterior")
        token = coherence._begin("tickets_report_times")
        self.data.write_text("nuevo")
        self.assertEqual(self.read(), "nuevo")
        self.data.write_text("otro")
        self.assertEqual(self.read(), "otro")
        coherence._finish(token)
        self.assertEqual(self.read(), "otro")
        self.assertEqual(self.cache.stats()["BYPASS"], 2)

    def test_caida_despues_de_commit_mantiene_bypass(self):
        self.assertEqual(self.read(), "anterior")
        writer = self.external_writer("tickets_report_times", crash=True)
        self.assertEqual(writer.returncode, 17, writer.stderr)
        self.assertEqual(self.read(), "nuevo")
        markers = coherence.status()["marcadores_pendientes"]
        self.assertEqual(len(markers), 1)
        self.data.write_text("posterior")
        self.assertEqual(self.read(), "posterior")
        coherence._finish(markers[0]["id"])
        self.assertEqual(self.read(), "posterior")

    def test_error_antes_commit_impide_escritura(self):
        db = SimpleNamespace(commit=lambda: self.fail("No debe ejecutar commit"))
        with patch.object(coherence, "_begin", side_effect=sqlite_error()):
            with self.assertRaises(OSError):
                coherence.commit_with_cache_coherence(db, "tickets_report_times")

    def test_fallo_sqlite_despues_commit_no_reporta_error_sql(self):
        self.assertEqual(self.read(), "anterior")
        db = SimpleNamespace(commit=lambda: self.data.write_text("nuevo"))
        with patch.object(coherence, "_finish", side_effect=OSError("fallo simulado")):
            coherence.commit_with_cache_coherence(db, "tickets_report_times")
        self.assertEqual(self.read(), "nuevo")
        self.assertEqual(len(coherence.status()["marcadores_pendientes"]), 1)

    def test_commit_incierto_mantiene_marcador(self):
        self.assertEqual(self.read(), "anterior")
        def fail():
            self.data.write_text("nuevo")
            raise RuntimeError("confirmacion no recibida")
        with self.assertRaises(RuntimeError):
            coherence.commit_with_cache_coherence(
                SimpleNamespace(commit=fail), "tickets_report_times"
            )
        self.assertEqual(self.read(), "nuevo")
        self.assertEqual(len(coherence.status()["marcadores_pendientes"]), 1)

    def test_fallo_lectura_sqlite_no_usa_cache_anterior(self):
        self.assertEqual(self.read(), "anterior")
        self.data.write_text("nuevo")
        with patch.object(coherence, "_snapshot", side_effect=OSError("fallo simulado")):
            self.assertEqual(self.read(), "nuevo")

    def test_marcadores_concurrentes_misma_fuente(self):
        one = coherence._begin("tickets_report_times")
        two = coherence._begin("tickets_report_times")
        coherence._finish(one)
        self.data.write_text("uno")
        self.assertEqual(self.read(), "uno")
        self.data.write_text("dos")
        self.assertEqual(self.read(), "dos")
        coherence._finish(two)
        self.assertEqual(self.read(), "dos")
        self.assertFalse(coherence.status()["marcadores_pendientes"])

    def test_lectura_en_vuelo_no_contamina_nueva_generacion(self):
        started, release = threading.Event(), threading.Event()
        results = []
        def slow():
            old = self.data.read_text()
            started.set()
            if not release.wait(10):
                raise RuntimeError("timeout")
            return old
        thread = threading.Thread(target=lambda: results.append(self.read(loader=slow)))
        thread.start()
        try:
            self.assertTrue(started.wait(5))
            writer = self.external_writer("tickets_report_times")
            self.assertEqual(writer.returncode, 0, writer.stderr)
            self.assertEqual(self.read(), "nuevo")
        finally:
            release.set()
            thread.join(10)
        self.assertEqual(results, ["anterior"])
        self.assertEqual(self.read(), "nuevo")

    def test_importacion_api_bloqueada_por_defecto(self):
        body = SimpleNamespace(mode="importar", desde="20-12-2026", hasta="21-12-2026")
        with self.assertRaises(ValueError):
            automatizaciones_service.ejecutar(body)
        with self.assertRaises(ValueError):
            automatizaciones_service.guardar_config(SimpleNamespace(mode="importar", enabled=False, hour="08:00"))

    def test_importacion_api_opt_in_y_worker_requiere_permiso(self):
        body = SimpleNamespace(mode="importar", desde="20-12-2026", hasta="21-12-2026")
        with patch.dict(os.environ, {"CANVIA_AUTOMATIONS_ALLOW_IMPORT": "1"}):
            run_id = automatizaciones_service.ejecutar(body)["id"]
        run = store.claim()
        self.assertEqual(run["id"], run_id)
        def download(*_):
            return {"estado": "COMPLETADO"}
        def validate(_):
            return {"proceso": 474, "manual": 158}
        def importer(_):
            self.fail("No debe importar")
        engine.execute(run, download, validate, importer, False)
        self.assertEqual(store.history()[0]["state"], "IMPORTACION_BLOQUEADA")

    def test_historial_importacion_parcial_con_conteos(self):
        store.init()
        store.enqueue("20-12-2026", "21-12-2026", "importar")
        run = store.claim()
        result = {
            "estado": "PARCIAL",
            "reportes": [
                {"tipo": "proceso", "estado": "IMPORTADO", "resultado": {"nuevos": 4, "sin_cambios": 470, "mensaje": "no publicar"}},
                {"tipo": "manual", "estado": "ERROR_ESTADO_INCIERTO"}
            ],
        }
        engine.execute(run, lambda *_: {"estado": "COMPLETADO"},
                       lambda _: {"proceso": 474, "manual": 158},
                       lambda _: result, True)
        import json
        row = store.history()[0]
        self.assertEqual(row["state"], "PARCIAL")
        saved = json.loads(row["result"])
        self.assertEqual(saved["importacion"][0]["nuevos"], 4)
        self.assertNotIn("mensaje", saved["importacion"][0])
        self.assertEqual(saved["importacion"][1]["estado"], "ERROR_ESTADO_INCIERTO")


def sqlite_error():
    return OSError("No se pudo registrar marcador")


if __name__ == "__main__":
    unittest.main()

