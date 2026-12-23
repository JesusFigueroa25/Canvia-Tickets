"""Pruebas locales: SQLite temporal, sin ServiceAide ni escrituras SQL Server."""
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.automations import audit, runtime, store, engine


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {
            "CANVIA_AUTOMATIONS_DB": folder.name + "/automation.sqlite3",
            "CANVIA_AUTOMATIONS_ALLOW_IMPORT": "1",
            "CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS": "1",
        })
        env.start()
        self.addCleanup(env.stop)
        store.init()
        runtime.init()

    def test_no_worker(self):
        self.assertEqual(runtime.status()["worker"], "NO_INICIADO")
        with self.assertRaises(runtime.CommandConflict):
            runtime.request("login")

    def test_verified_session_and_permission(self):
        with runtime.Publisher(True) as worker:
            worker.publish("ACCESO_VERIFICADO", verified=True)
            state = runtime.status()
            self.assertEqual(state["sesion"], "ACCESO_VERIFICADO")
            self.assertTrue(state["importacion_habilitada"])
            self.assertIsNotNone(state["ultima_verificacion"])
        self.assertEqual(runtime.status()["worker"], "NO_DISPONIBLE")
        self.assertFalse(runtime.status()["importacion_habilitada"])

    def test_stale_heartbeat_never_reports_connected(self):
        with runtime.Publisher(True) as worker:
            worker.publish("ACCESO_VERIFICADO", verified=True)
            with store.db() as c:
                c.execute("UPDATE automation_worker_v1 SET heartbeat=?", ((datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat(),))
            s = runtime.status()
            self.assertEqual(s["worker"], "NO_DISPONIBLE")
            self.assertEqual(s["sesion"], "NO_VERIFICADA")
            self.assertFalse(s["acciones_habilitadas"])

    def test_old_verification_distinct_from_dead_worker(self):
        with runtime.Publisher(True) as worker:
            worker.publish("ACCESO_VERIFICADO", verified=True)
            with store.db() as c:
                c.execute("UPDATE automation_worker_v1 SET verified=?", ((datetime.now(timezone.utc)-timedelta(minutes=6)).isoformat(),))
            self.assertEqual(runtime.status()["sesion"], "VERIFICACION_VENCIDA")
            self.assertEqual(runtime.status()["worker"], "ACTIVO")

    def test_command_blocks_job_claim_and_new_requests(self):
        with runtime.Publisher(True) as worker:
            worker.publish("AUTENTICACION_REQUERIDA")
            ident = runtime.request("login")["id"]
            with self.assertRaises(runtime.CommandConflict):
                runtime.request("verificar")
            with self.assertRaises(sqlite3.IntegrityError):
                store.enqueue("20-12-2026","21-12-2026","validar")
            command = runtime.claim_command(worker.instance)
            self.assertEqual(command["request_id"], ident)
            self.assertEqual(runtime.status()["comando"]["estado"], "EN_CURSO")
            self.assertIsNone(runtime.claim_command(worker.instance))
            runtime.finish_command(command, True)
            self.assertEqual(runtime.status()["comando"]["estado"], "COMPLETADO")
            store.enqueue("20-12-2026","21-12-2026","validar")
            self.assertIsNotNone(store.claim())

    def test_pending_job_login_without_duplicate(self):
        store.enqueue("20-12-2026","21-12-2026","validar")
        with runtime.Publisher(False) as worker:
            worker.publish("AUTENTICACION_REQUERIDA")
            runtime.request("login")
            command = runtime.claim_command(worker.instance)
            self.assertIsNone(store.claim())
            runtime.finish_command(command, True)
            self.assertIsNotNone(store.claim())
            self.assertFalse(runtime.status()["importacion_habilitada"])

    def test_no_commands_during_import(self):
        store.enqueue("20-12-2026","21-12-2026","importar")
        job = store.claim()
        store.state(job["id"], "IMPORTANDO")
        with runtime.Publisher(True) as worker:
            worker.publish("ACCESO_VERIFICADO", verified=True)
            for action in runtime.COMMANDS:
                with self.assertRaises(runtime.CommandConflict):
                    runtime.request(action)

    def test_logout_rejected_pending_auth_and_conflict_no_login(self):
        store.enqueue("20-12-2026","21-12-2026","validar")
        job = store.claim()
        store.state(job["id"], "AUTENTICACION_REQUERIDA")
        with runtime.Publisher(True) as worker:
            worker.publish("CONFLICTO_LICENCIA")
            for action in ("logout", "login"):
                with self.assertRaises(runtime.CommandConflict):
                    runtime.request(action)

    def test_commands_disabled_without_opt_in(self):
        with runtime.Publisher(True) as worker, patch.dict(os.environ, {"CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS":"0"}):
            worker.publish("ACCESO_VERIFICADO", verified=True)
            self.assertFalse(runtime.status()["acciones_habilitadas"])
            with self.assertRaises(PermissionError):
                runtime.request("logout")

    def test_worker_must_also_enable_commands(self):
        with patch.dict(os.environ, {"CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS":"0"}):
            with runtime.Publisher(True) as worker:
                worker.publish("AUTENTICACION_REQUERIDA")
                with patch.dict(os.environ, {"CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS":"1"}):
                    self.assertFalse(runtime.status()["acciones_habilitadas"])
                    with self.assertRaises(runtime.CommandConflict):
                        runtime.request("login")

    def test_no_auto_replay_on_worker_restart(self):
        with runtime.Publisher(True) as worker:
            worker.publish("AUTENTICACION_REQUERIDA")
            runtime.request("login")
            runtime.claim_command(worker.instance)
        with runtime.Publisher(True) as second:
            self.assertIsNone(runtime.claim_command(second.instance))
            with store.db() as c:
                self.assertEqual(c.execute("SELECT state FROM automation_session_command_v1").fetchone()[0], "REVISION_REQUERIDA")

    def test_history_preserves_audit_and_no_secrets(self):
        store.enqueue("20-12-2026","21-12-2026","importar")
        run = store.claim()
        reports = [
            {"tipo":"proceso","estado":"IMPORTADO","resultado":{"nuevos":0,"sin_cambios":474},
             "auditoria":{"id":51,"estado":"CONFIRMADO_SQL","verificado_en":"2026-12-22T22:00:00+00:00","secret":"omit"}},
            {"tipo":"manual","estado":"IMPORTADO","resultado":{"nuevos":0},
             "auditoria":{"id":52,"estado":"NO_VERIFICADO"}},
        ]
        engine.execute(run, lambda *_:{"estado":"COMPLETADO"},lambda _:{"proceso":474,"manual":158},
                       lambda _:{"estado":"COMPLETADO","reportes":reports}, True)
        result = json.loads(store.history()[0]["result"])
        self.assertEqual(result["importacion"][0]["auditoria"]["id"],51)
        self.assertNotIn("secret",result["importacion"][0]["auditoria"])
        self.assertEqual(result["importacion"][1]["auditoria"]["estado"],"NO_VERIFICADO")

    def test_worker_lock(self):
        with runtime.exclusive_worker():
            with self.assertRaises(SystemExit):
                with runtime.exclusive_worker():
                    self.fail("Segundo worker activo")


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.create = Mock(return_value=self.db)
        self.detalle = dict(auditoria_id=51, filas_excel=474, filas_staging=474,
                            nuevos=0, modificados=1, sin_cambios=473, filas_rechazadas=0)
        self.row = SimpleNamespace(Eir_ID=51,Eir_Tipo="tickets_report_times",Eir_Nombre_Archivo="proceso.xlsx",
                                   Eir_Estado="SUCCESS",Eir_SQLServer_Status="SUCCESS",Eir_Fecha_Fin=datetime.now(),
                                   Eir_Filas_Excel=474,Eir_Filas_Aceptadas=474,Eir_Tickets_Nuevos=0,
                                   Eir_Tickets_Modificados=1,Eir_Tickets_Sin_Cambios=473,Eir_Filas_Rechazadas=0)
        self.get = Mock(return_value=self.row)

    def verify(self):
        return audit.verify(self.create,self.get,"tickets_report_times","proceso.xlsx",self.detalle)

    def test_independent_audit_verified(self):
        self.assertEqual(self.verify()["estado"],"CONFIRMADO_SQL")
        self.get.assert_called_once_with(self.db,51)
        self.db.close.assert_called_once()
        self.db.commit.assert_not_called()

    def test_mismatch_not_confirmed(self):
        for field,value in [("Eir_SQLServer_Status","ERROR"),("Eir_ID",52),("Eir_Tickets_Modificados",0),("Eir_Tipo","tickets_manual_updates"),("Eir_Nombre_Archivo","otro.xlsx")]:
            previous = getattr(self.row,field)
            setattr(self.row,field,value)
            self.assertEqual(self.verify()["estado"],"NO_COINCIDE")
            setattr(self.row,field,previous)

    def test_legacy_missing_id_no_query(self):
        self.detalle.pop("auditoria_id")
        self.assertEqual(self.verify()["estado"],"NO_VERIFICADO")
        self.create.assert_not_called()

    def test_read_failure_preserves_id_and_does_not_write(self):
        self.get.side_effect = RuntimeError("simulado")
        self.assertEqual(self.verify(),{"estado":"NO_VERIFICADO","id":51})
        self.db.close.assert_called_once()
        self.db.commit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
