"""Pruebas aisladas: SQLite temporal y transportes simulados, sin red ni SQL Server."""
import os
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from app.automations import engine, store


class ProgramacionMensualTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = patch.dict(os.environ, {'CANVIA_AUTOMATIONS_DB': self.tmp.name + '/runs.sqlite3'})
        env.start()
        self.addCleanup(env.stop)
        store.init()
        store.configure(True, '09:00', 'validar')
        self.now = datetime(2026, 12, 24, 9, 0, tzinfo=store.TZ)
        self.manual = Mock(return_value={'estado': 'COMPLETADO'})
        self.chromium = Mock(return_value={'estado': 'COMPLETADO'})
        self.validate = Mock(return_value={'proceso': 10, 'manual': 12})
        self.importer = Mock()

    def schedule(self, t=None):
        return engine.schedule(t or self.now, scheduled_download=self.chromium)

    def test_disabled(self):
        store.configure(False, '09:00', 'validar')
        self.assertIsNone(self.schedule())
        self.assertEqual(store.history(), [])

    def test_before_hour(self):
        self.assertIsNone(self.schedule(self.now.replace(hour=8, minute=59)))
        self.assertEqual(store.history(), [])

    def test_exact_hour_and_month_range(self):
        self.assertIsNotNone(self.schedule())
        run = store.history()[0]
        self.assertEqual((run['desde'], run['hasta'], run['schedule_key']),
                         ('01-12-2026', '24-12-2026', '2026-12-24'))
        self.chromium.assert_not_called()

    def test_first_day_after_year_rollover(self):
        self.schedule(datetime(2027, 1, 1, 9, tzinfo=store.TZ))
        run = store.history()[0]
        self.assertEqual((run['desde'], run['hasta']), ('01-01-2027', '01-01-2027'))

    def test_leap_month(self):
        _, start, end = engine.scheduled_window(datetime(2028, 2, 29, 9, tzinfo=store.TZ))
        self.assertEqual((start, end), ('01-02-2028', '29-02-2028'))

    def test_utc_conversion(self):
        t = datetime(2026, 12, 25, 2, 0, tzinfo=timezone.utc)
        self.schedule(t)
        self.assertEqual(store.history()[0]['schedule_key'], '2026-12-24')

    def test_naive_time_interpreted_as_lima(self):
        self.schedule(datetime(2026, 12, 24, 9))
        self.assertEqual(store.history()[0]['hasta'], '24-12-2026')

    def test_daily_key_persists_after_completion_and_reinit(self):
        run_id = self.schedule()
        store.claim()
        store.state(run_id, 'COMPLETADO')
        store.init()
        self.assertIsNone(self.schedule(self.now.replace(hour=18)))
        self.assertEqual(len(store.history()), 1)
        self.assertIsNotNone(self.schedule(self.now.replace(day=25)))
        self.assertEqual(len(store.history()), 2)

    def test_active_manual_run_retries_later(self):
        run_id = store.enqueue('01-12-2026', '02-12-2026', 'validar')
        self.assertIsNone(self.schedule())
        store.claim()
        store.state(run_id, 'COMPLETADO')
        self.assertIsNotNone(self.schedule(self.now.replace(hour=10)))

    def test_mode_preserved(self):
        store.configure(True, '09:00', 'importar')
        self.schedule()
        self.assertEqual(store.history()[0]['mode'], 'importar')

    def test_worker_without_scheduled_transport_cannot_enqueue(self):
        self.assertIsNone(engine.schedule(self.now))
        self.assertEqual(store.history(), [])

    def test_manual_execution_preserved(self):
        store.enqueue('01-12-2026', '02-12-2026', 'validar')
        run = store.claim()
        engine.execute(run, self.manual, self.validate, self.importer, scheduled_download=self.chromium)
        self.manual.assert_called_once_with('01-12-2026', '02-12-2026')
        self.chromium.assert_not_called()
        self.importer.assert_not_called()
        self.assertEqual(store.history()[0]['state'], 'COMPLETADO')

    def test_old_scheduled_run_cannot_use_manual_transport(self):
        self.schedule()
        run = store.claim()
        engine.execute(run, self.manual, self.validate, self.importer)
        self.manual.assert_not_called()
        self.validate.assert_not_called()
        self.assertEqual(store.history()[0]['state'], 'REVISION_REQUERIDA')

    @patch("app.automations.report_integrity.validate_scheduled", return_value={"proceso":10,"manual":12})
    def test_scheduled_run_uses_scheduled_chromium_route(self, integrity):
        self.schedule()
        run = store.claim()
        engine.execute(run, self.manual, self.validate, self.importer, scheduled_download=self.chromium)
        integrity.assert_called_once()
        self.validate.assert_not_called()
        self.chromium.assert_called_once_with('01-12-2026', '24-12-2026')
        self.manual.assert_not_called()
        self.importer.assert_not_called()
        self.assertEqual(store.history()[0]['state'], 'COMPLETADO')

    @patch("app.automations.report_integrity.validate_scheduled", return_value={"proceso":10,"manual":12})
    def test_scheduled_import_guard_still_blocks(self, integrity):
        store.configure(True, '09:00', 'importar')
        self.schedule()
        engine.execute(store.claim(), self.manual, self.validate, self.importer,
                       scheduled_download=self.chromium)
        self.importer.assert_not_called()
        self.assertEqual(store.history()[0]['state'], 'IMPORTACION_BLOQUEADA')


if __name__ == '__main__':
    unittest.main()

