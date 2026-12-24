"""Excel sintéticos reales, ETL originales, SQLite temporal; sin red ni SQL."""
from datetime import datetime
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from openpyxl import Workbook
from app.automations import engine, report_integrity as integrity, store
from app.etl.tickets_report_times_etl import EXCEL_SQL, procesar_tickets_report_times
from app.etl.tickets_manual_updates_etl import COLUMNAS_EXCEL, procesar_tickets_manual_updates


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict(os.environ, {"CANVIA_AUTOMATIONS_DB": str(self.root / "runs.sqlite"),
                                      "CANVIA_EMAIL_ENABLED": "0"})
        env.start()
        self.addCleanup(env.stop)
        store.init()
        self.run = {"desde":"01-12-2026","hasta":"24-12-2026","schedule_key":"2026-12-24"}
        self.result = {"estado":"COMPLETADO","desde":"01-12-2026 00:00:00",
                       "hasta":"24-12-2026 23:59:59","reportes":[]}
        self.proceso = {
            "ID del ticket":"300-1", "Tipo de ticket":"Incident",
            "Fecha de creación":datetime(2026,11,20), "Action Start Date":datetime(2026,11,30,23),
            "Action End Date":datetime(2026,12,1), "Horas":1,
            "Segundos":3600, "Minutos":60,
        }
        self.manual = {
            "ID del ticket":"300-1", "ticket_type":"Incident",
            "Fecha de creación":datetime(2026,11,20), "Date_Work_Created":datetime(2026,12,24,23,59,59),
            "work_time_spent (mins)":5, "created_by_contact_id":123,
        }
        self.write("proceso", [self.proceso]*2)
        self.write("manual", [self.manual]*2)

    def write(self, kind, rows, headers=None):
        if headers is None:
            headers = list(EXCEL_SQL) if kind == "proceso" else COLUMNAS_EXCEL
        path = self.root / (kind + ".xlsx")
        book = Workbook()
        book.active.append(headers)
        for row in rows:
            book.active.append([row.get(h) for h in headers])
        book.save(path)
        book.close()
        self.result["reportes"] = [r for r in self.result["reportes"] if r["tipo"] != kind]
        self.result["reportes"].append({"tipo":kind,"estado":"DESCARGADO",
                                        "archivo":str(path),"bytes":path.stat().st_size})
        return path

    def validate(self):
        return integrity.validate_scheduled(self.run, self.result)

    def rejected(self, code):
        with self.assertRaisesRegex(integrity.IntegrityError, "^"+code+"$"):
            self.validate()

    def test_both_real_etls_preserve_repeated_actions_and_boundary_dates(self):
        counts = self.validate()
        self.assertEqual((counts["proceso"],counts["manual"]), (2,2))
        self.assertEqual(counts["integridad"]["cobertura_origen"],"NO_VERIFICADA")
        for kind, parser in (("proceso",procesar_tickets_report_times),("manual",procesar_tickets_manual_updates)):
            with (self.root/(kind+".xlsx")).open("rb") as f:
                frame, rows, _ = parser(f)
            self.assertEqual(rows,2)
            self.assertEqual(frame["Ticket_ID"].nunique(),1)
            self.assertEqual(frame["Evento_Clave"].nunique(),2)
            self.assertEqual(len(counts["integridad"]["reportes"][kind]["sha256"]),64)
        integrity.verify_unchanged(self.result,counts)

    def test_outside_range_in_each_report(self):
        for kind, row, key in (("proceso",self.proceso,"Action End Date"),("manual",self.manual,"Date_Work_Created")):
            for value in (datetime(2026,11,30,23,59,59),datetime(2026,12,25)):
                with self.subTest(kind=kind,value=value):
                    previous = row[key]
                    row[key] = value
                    if kind=="proceso":
                        row["Action Start Date"] = datetime(2026,11,30,22)
                    self.write(kind,[row])
                    self.rejected("FECHA_OPERATIVA_FUERA_DE_RANGO")
                    row[key]=previous
                    self.write(kind,[row]*2)

    def test_missing_operational_date(self):
        for kind,row,key in (("manual",self.manual,"Date_Work_Created"),("proceso",self.proceso,"Action End Date")):
            with self.subTest(kind=kind):
                previous=row[key]
                row[key]=None
                self.write(kind,[row])
                self.rejected("FECHA_OPERATIVA_AUSENTE")
                row[key]=previous
                self.write(kind,[row]*2)

    def test_range_metadata_must_match_job(self):
        self.result["hasta"]="24-12-2026 00:00:00"
        self.rejected("RANGO_PROGRAMADO_NO_COINCIDE")

    def test_monthly_job_must_match_key(self):
        self.run["schedule_key"]="2026-12-25"
        self.rejected("RANGO_PROGRAMADO_NO_COINCIDE")

    def test_missing_report(self):
        self.result["reportes"].pop()
        self.rejected("ARCHIVOS_PROGRAMADOS_INVALIDOS")

    def test_wrong_size(self):
        self.result["reportes"][0]["bytes"]+=1
        self.rejected("TAMANO_XLSX_NO_COINCIDE")

    def test_corrupt_xlsx(self):
        item=self.result["reportes"][0]
        path=Path(item["archivo"])
        path.write_bytes(b"not an xlsx")
        item["bytes"]=path.stat().st_size
        self.rejected("ESTRUCTURA_XLSX_INVALIDA")

    def test_duplicate_headers_in_manual(self):
        self.write("manual",[self.manual],COLUMNAS_EXCEL+[COLUMNAS_EXCEL[0]])
        self.rejected("ESTRUCTURA_XLSX_INVALIDA")

    def test_missing_column(self):
        self.write("manual",[self.manual],COLUMNAS_EXCEL[:-1])
        self.rejected("ETL_XLSX_INVALIDO")

    def test_empty_report_rejected_by_original_etl(self):
        self.write("proceso",[])
        self.rejected("ETL_XLSX_INVALIDO")

    def test_hash_detects_same_size_change(self):
        counts=self.validate()
        path=self.root/"manual.xlsx"
        data=bytearray(path.read_bytes())
        data[10]^=1
        path.write_bytes(data)
        with self.assertRaisesRegex(integrity.IntegrityError,"XLSX_MODIFICADO"):
            integrity.verify_unchanged(self.result,counts)

    def execute(self, mode="importar", imports=None, allow=True):
        store.enqueue(self.run["desde"],self.run["hasta"],mode,self.run["schedule_key"])
        importer=Mock(return_value=imports)
        validator=Mock()
        engine.execute(store.claim(),Mock(),validator,importer,allow_import=allow,
                       scheduled_download=Mock(return_value=self.result))
        validator.assert_not_called()
        row=store.history()[0]
        return row["state"],json.loads(row["result"]),importer

    def imported(self):
        return {"estado":"COMPLETADO","reportes":[
            {"tipo":kind,"estado":"IMPORTADO","resultado":{"filas_excel":2,"filas_staging":2,"filas_rechazadas":0},
             "auditoria":{"estado":"CONFIRMADO_SQL","id":i}}
            for i,kind in enumerate(("proceso","manual"),1)]}

    def test_invalid_second_report_prevents_any_import(self):
        self.write("manual",[])
        state,detail,importer=self.execute()
        self.assertEqual(state,"REVISION_REQUERIDA")
        self.assertEqual(detail["error"],"ETL_XLSX_INVALIDO")
        importer.assert_not_called()

    def test_validate_only_never_imports(self):
        state,detail,importer=self.execute("validar")
        self.assertEqual(state,"COMPLETADO")
        self.assertEqual(detail["proceso"],2)
        importer.assert_not_called()

    def test_blocked_by_existing_flag(self):
        state,_,importer=self.execute(allow=False)
        self.assertEqual(state,"IMPORTACION_BLOQUEADA")
        importer.assert_not_called()

    def test_success_requires_both_audits_and_counts(self):
        state,detail,importer=self.execute(imports=self.imported())
        self.assertEqual(state,"COMPLETADO")
        self.assertEqual(detail["validacion"]["manual"],2)
        importer.assert_called_once()

    def test_mismatch_preserves_import_evidence_without_retry(self):
        result=self.imported()
        result["reportes"][1]["resultado"]["filas_staging"]=1
        state,detail,importer=self.execute(imports=result)
        self.assertEqual(state,"REVISION_REQUERIDA")
        self.assertEqual(detail["error"],"IMPORTACION_NO_RECONCILIADA")
        self.assertEqual(detail["importacion"][1]["filas_staging"],1)
        importer.assert_called_once()

    def test_unverified_audit_preserves_import_evidence(self):
        result=self.imported()
        result["reportes"][0]["auditoria"]["estado"]="NO_VERIFICADO"
        state,detail,importer=self.execute(imports=result)
        self.assertEqual(state,"REVISION_REQUERIDA")
        self.assertEqual(detail["importacion"][0]["auditoria"]["estado"],"NO_VERIFICADO")
        importer.assert_called_once()

    def test_partial_import_not_upgraded(self):
        result=self.imported()
        result["estado"]="PARCIAL"
        result["reportes"][1]["estado"]="ERROR_ESTADO_INCIERTO"
        state,_,importer=self.execute(imports=result)
        self.assertEqual(state,"PARCIAL")
        importer.assert_called_once()

    def test_file_changed_before_import_blocks(self):
        original=integrity.validate_scheduled
        def changed(run,result):
            counts=original(run,result)
            file=self.root/"manual.xlsx"
            data=bytearray(file.read_bytes())
            data[10]^=1
            file.write_bytes(data)
            return counts
        with patch.object(integrity,"validate_scheduled",side_effect=changed):
            state,detail,importer=self.execute()
        self.assertEqual(state,"REVISION_REQUERIDA")
        self.assertEqual(detail["error"],"XLSX_MODIFICADO")
        importer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
