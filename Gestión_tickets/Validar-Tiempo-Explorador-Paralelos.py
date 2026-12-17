"""Pruebas de solo lectura del algoritmo; ejecutar en la raíz Gestión_tickets."""
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from pathlib import Path

from app.services.tickets_parallel_engine import Relation
from app.services.tickets_parallel_duration import segundos_coincidencia_ticket

RES = 'Juan Diego Carrion Garcia'
TICKET = ('100-360413', 'Service Request')

def dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def snapshot(relaciones):
    return SimpleNamespace(relations={(*TICKET, RES): relaciones})


def cruce(otro, ini, fin):
    return Relation(('100-' + str(otro), 'Service Request'), dt(ini), dt(fin))

class TestTiempoUnicoExplorador(unittest.TestCase):
    def test_caso_juan_sql_81514_segundos(self):
        base = [
            ('360529', '2026-10-26 15:26:20', '2026-10-26 18:40:30'),
            ('360973', '2026-10-27 10:55:35', '2026-10-27 14:18:23'),
            ('361119', '2026-10-27 14:39:52', '2026-10-27 17:50:31'),
            ('361280', '2026-10-27 18:12:28', '2026-10-27 21:14:34'),
            ('361636', '2026-10-28 12:02:18', '2026-10-28 15:14:27'),
            ('361764', '2026-10-28 15:14:58', '2026-10-28 18:19:17'),
            ('361917', '2026-10-28 18:19:57', '2026-10-28 21:52:20'),
        ]
        self.assertEqual(segundos_coincidencia_ticket(
            snapshot([cruce(*r) for r in base]), *TICKET, RES), 81514)

    def test_cruces_parcialmente_superpuestos_no_duplican(self):
        r = [cruce('1', '2026-01-01 10:00:00', '2026-01-01 10:30:00'),
             cruce('2', '2026-01-01 10:15:00', '2026-01-01 10:45:00')]
        self.assertEqual(segundos_coincidencia_ticket(snapshot(r), *TICKET, RES), 2700)

    def test_intersecciones_contenidas_no_suman_doble(self):
        r = [cruce('1', '2026-01-01 10:00:00', '2026-01-01 11:00:00'),
             cruce('2', '2026-01-01 10:05:00', '2026-01-01 10:15:00')]
        self.assertEqual(segundos_coincidencia_ticket(snapshot(r), *TICKET, RES), 3600)

    def test_duplicados_exactos_y_reordenados(self):
        r = [cruce('1', '2026-01-01 10:00:00', '2026-01-01 10:30:00')]*3
        self.assertEqual(segundos_coincidencia_ticket(snapshot(r), *TICKET, RES), 1800)

    def test_contiguos_forman_periodo_continuo(self):
        r = [cruce('1', '2026-01-01 10:00:00', '2026-01-01 10:30:00'),
             cruce('2', '2026-01-01 10:30:00', '2026-01-01 11:00:00')]
        self.assertEqual(segundos_coincidencia_ticket(snapshot(r), *TICKET, RES), 3600)

    def test_disjuntos_no_incluyen_horas_intermedias(self):
        r = [cruce('1', '2026-01-01 10:00:00', '2026-01-01 10:05:00'),
             cruce('2', '2026-01-02 10:00:00', '2026-01-02 10:05:00')]
        self.assertEqual(segundos_coincidencia_ticket(snapshot(r), *TICKET, RES), 600)

    def test_sin_relaciones(self):
        self.assertEqual(segundos_coincidencia_ticket(snapshot([]), *TICKET, RES), 0)

    def test_no_incluye_otro_resolutor(self):
        r = [cruce('1', '2026-01-01 10:00:00', '2026-01-01 11:00:00')]
        self.assertEqual(segundos_coincidencia_ticket(snapshot(r), *TICKET, 'Otra persona'), 0)

    def test_no_incluye_otro_ticket(self):
        r = [cruce('1', '2026-01-01 10:00:00', '2026-01-01 11:00:00')]
        self.assertEqual(segundos_coincidencia_ticket(snapshot(r), '100-OTRO', 'Service Request', RES), 0)

    def test_caso_noviembre_2026(self):
        rel = [cruce('365009', '2026-11-04 15:16:46', '2026-11-04 18:40:11')]
        self.assertEqual(segundos_coincidencia_ticket(snapshot(rel), *TICKET, RES), 12205)

    def test_intervalo_invalido_se_ignora(self):
        rel = [cruce('1', '2026-01-01 10:05:00', '2026-01-01 10:00:00')]
        self.assertEqual(segundos_coincidencia_ticket(snapshot(rel), *TICKET, RES), 0)

    def test_no_modifica_relaciones_de_snapshot(self):
        r = [cruce('1', '2026-01-01 10:00:00', '2026-01-01 11:00:00')]
        s = snapshot(r)
        antes = list(s.relations[(*TICKET, RES)])
        segundos_coincidencia_ticket(s, *TICKET, RES)
        self.assertEqual(s.relations[(*TICKET, RES)], antes)

    def test_cambios_servicio_usan_pagina_y_detalle(self):
        codigo = Path('app/services/tickets_manual_updates_service.py').read_text(encoding='utf-8')
        self.assertIn('"items": [', codigo)
        self.assertIn('for fila in respuesta["items"]', codigo)
        self.assertIn('"segundos_coincidencia_total": segundos_coincidencia_ticket(', codigo)
        self.assertIn('"ticket": {', codigo)

if __name__ == '__main__':
    unittest.main(verbosity=2)
