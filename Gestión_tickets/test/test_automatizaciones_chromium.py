"""Regresión de integración programada, sin navegador, red ni SQL Server."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.automations import engine
from app.integrations.serviceaide import ocupabilidad_downloader as d


class ScheduledSessionTests(unittest.TestCase):
    def test_verified_profile(self):
        open_existing, verify, state = Mock(), Mock(return_value=True), Mock()
        self.assertIsNone(engine.prepare_scheduled_session(open_existing, verify, state))
        open_existing.assert_called_once_with()
        verify.assert_called_once_with()
        state.assert_not_called()

    def test_expired_profile_waits_for_operator(self):
        for status in ('AUTENTICACION_REQUERIDA', 'SESION_CERRADA', 'SESION_EXPIRADA'):
            with self.subTest(status=status):
                result = engine.prepare_scheduled_session(Mock(), Mock(return_value=False), Mock(return_value=status))
                self.assertEqual(result, {'estado': 'AUTENTICACION_REQUERIDA', 'reportes': []})

    def test_denied_ambiguous_or_conflict_fail_closed(self):
        for status in ('CONFLICTO_LICENCIA', 'ACCESO_DENEGADO', 'NO_VERIFICADA'):
            with self.subTest(status=status):
                result = engine.prepare_scheduled_session(Mock(), Mock(return_value=False), Mock(return_value=status))
                self.assertEqual(result['estado'], 'ERROR')

    def test_open_failure_does_not_verify(self):
        verify = Mock()
        with self.assertRaises(RuntimeError):
            engine.prepare_scheduled_session(Mock(side_effect=RuntimeError), verify, Mock())
        verify.assert_not_called()


class ScheduledDateTests(unittest.TestCase):
    def test_manual_keeps_original_midnights(self):
        self.assertEqual(d.parsear_rango('01-12-2026', '24-12-2026'),
                         ['01-12-2026 00:00:00', '24-12-2026 00:00:00'])
        with self.assertRaises(ValueError):
            d.parsear_rango('01-12-2026', '01-12-2026')

    def test_scheduled_first_day_and_end_of_day(self):
        self.assertEqual(d.parsear_rango('01-01-2027', '01-01-2027', hasta_inclusivo=True),
                         ['01-01-2027 00:00:00', '01-01-2027 23:59:59'])
        self.assertEqual(d.parsear_rango('01-12-2026', '24-12-2026', hasta_inclusivo=True),
                         ['01-12-2026 00:00:00', '24-12-2026 23:59:59'])

    def test_scheduled_invalid_or_reversed_dates(self):
        for start, end in [('24-12-2026', '01-12-2026'), ('31-02-2026', '01-03-2026'), ('2026-12-01', '24-12-2026')]:
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                d.parsear_rango(start, end, hasta_inclusivo=True)

    def test_both_reports_receive_inclusive_dates(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            def fake_report(*args, **kwargs):
                path = folder / ('manual.xlsx' if kwargs['manual'] else 'proceso.xlsx')
                path.write_bytes(b'mock')
                kwargs['files'].append(path)
                return 0
            with patch.object(d, 'login_state', return_value=('OK', object())), \
                 patch.object(d, 'require_report_session'), \
                 patch.object(d, 'run_report', side_effect=fake_report) as report:
                result = d.descargar_ambos(object(), {}, RuntimeError, '01-01-2027', '01-01-2027', folder, hasta_inclusivo=True)
            self.assertEqual(result['estado'], 'COMPLETADO')
            self.assertEqual(report.call_count, 2)
            self.assertEqual([c.kwargs['manual'] for c in report.call_args_list], [False, True])
            for call in report.call_args_list:
                self.assertEqual(call.kwargs['values'], ['01-01-2027 00:00:00', '01-01-2027 23:59:59'])


if __name__ == '__main__':
    unittest.main()
