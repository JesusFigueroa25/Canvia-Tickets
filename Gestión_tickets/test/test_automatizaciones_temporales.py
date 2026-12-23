import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

from app.automations import engine
from app.automations import temporary_exports as tmp
from app.integrations.serviceaide import ocupabilidad_downloader as downloader


class TemporalTests(unittest.TestCase):
    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory()
        self.addCleanup(self.workspace.cleanup)
        self.base = Path(self.workspace.name) / "excels"
        self.base.mkdir()
        self.manual = self.base / "manual_preexistente.xlsx"
        self.manual.write_bytes(b"conservar")

    def test_cleanup_on_success_and_exception(self):
        for fail in (False, True):
            try:
                with tmp.temporary_exports(self.base, 10) as folder:
                    (folder / "proceso.xlsx").write_bytes(b"test")
                    (folder / "manual.xlsx").write_bytes(b"test")
                    if fail:
                        raise RuntimeError("simulado")
            except RuntimeError:
                self.assertTrue(fail)
            self.assertFalse(folder.exists())
            self.assertTrue(self.manual.exists())

    def test_recovers_interrupted_runs_only(self):
        root = self.base / ".automation_tmp"
        root.mkdir()
        orphan = root / "run-8-abcdefgh"
        orphan.mkdir()
        (orphan / "proceso.xlsx").write_bytes(b"test")
        other = root / "no-es-de-worker"
        other.mkdir()
        tmp.recover_temporary_exports(self.base)
        self.assertFalse(orphan.exists())
        self.assertTrue(other.exists())
        self.assertTrue(self.manual.exists())

    def test_cleanup_error_preserves_success_and_retries(self):
        with patch.object(tmp.shutil, "rmtree", side_effect=PermissionError("simulado")):
            with tmp.temporary_exports(self.base, 10) as folder:
                (folder / "manual.xlsx").write_bytes(b"test")
        self.assertTrue(folder.exists())
        tmp.recover_temporary_exports(self.base)
        self.assertFalse(folder.exists())

    def test_engine_lifecycle_all_outcomes(self):
        for mode, download_state, validation_fail, import_state in [
            ("importar", "COMPLETADO", False, "COMPLETADO"),
            ("importar", "COMPLETADO", False, "PARCIAL"),
            ("importar", "COMPLETADO", True, None),
            ("importar", "PARCIAL", False, None),
            ("importar", "AUTENTICACION_REQUERIDA", False, None),
            ("validar", "COMPLETADO", False, None),
        ]:
            with self.subTest(mode=mode, download=download_state, validation_fail=validation_fail, import_state=import_state):
                with tmp.temporary_exports(self.base, 1) as folder:
                    paths = [folder / "proceso.xlsx", folder / "manual.xlsx"]
                    def download(*_):
                        paths[0].write_bytes(b"a")
                        if download_state == "COMPLETADO":
                            paths[1].write_bytes(b"b")
                        return {"estado": download_state, "reportes": []}
                    def validate(_):
                        self.assertTrue(all(p.exists() for p in paths))
                        if validation_fail:
                            raise ValueError("simulado")
                        return {"proceso": 1, "manual": 1}
                    def importer(_):
                        self.assertTrue(all(p.exists() for p in paths))
                        return {"estado": import_state, "reportes": [{"tipo":"proceso", "estado":"IMPORTADO","auditoria":{"id":99,"estado":"CONFIRMADO_SQL"}}]}
                    with patch.object(engine.store, "state") as state:
                        importer_mock = Mock(side_effect=importer)
                        engine.execute({"id":1,"desde":"20-12-2026","hasta":"21-12-2026","mode":mode},download,validate,importer_mock,True)
                        expected = ("REVISION_REQUERIDA" if validation_fail else
                                    "AUTENTICACION_REQUERIDA" if download_state == "AUTENTICACION_REQUERIDA" else
                                    "ERROR" if download_state == "PARCIAL" else
                                    import_state or "COMPLETADO")
                        self.assertEqual(state.call_args.args[1], expected)
                        self.assertEqual(importer_mock.call_count, int(import_state is not None))
                        if import_state:
                            self.assertEqual(state.call_args.args[2]["importacion"][0]["auditoria"]["id"],99)
                self.assertFalse(folder.exists())
                self.assertTrue(self.manual.exists())

    def test_real_downloader_respects_output_dir(self):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as workbook:
            workbook.writestr("[Content_Types].xml", "<Types/>")
            workbook.writestr("xl/workbook.xml", "<workbook/>")
        generator = Mock(status=200, headers={"content-type":"application/json"})
        generator.json.return_value = {"status":"OK", "data":"/reportservice/flow.html?_flowId=viewReportFlow&output=xlsxNoPag&ParentFolderUri=%2Ftemp&reportUnit=%2Ftemp%2Ftest"}
        response = Mock(status=200, headers={"content-type":"application/xlsx"})
        response.body.return_value = raw.getvalue()
        context = Mock()
        context.request.get.side_effect = [generator,response]
        with tmp.temporary_exports(self.base, 1) as folder:
            with patch.object(downloader, "EXCELS_DIR", self.base):
                path = downloader.download_report(context, "test", Mock(url=downloader.BASE_URL), output_dir=folder)
            self.assertEqual(path.parent, folder)
            self.assertTrue(path.is_file())
            self.assertEqual(list(self.base.glob("*.xlsx")), [self.manual])
        self.assertFalse(path.exists())
