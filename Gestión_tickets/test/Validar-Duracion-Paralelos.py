"""Validación unitaria de duraciones sobre relaciones estrictas ya detectadas.

Ejecutar desde la raíz Gestión_tickets:
    py .\\Validar-Duracion-Paralelos.py
No conecta a SQL Server ni altera datos reales.
"""
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.services.tickets_parallel_duration import duracion_por_resolutor
from app.services.tickets_parallel_engine import Relation
from app.schemas.tickets_manual_updates_schema import TicketsParallelResolverDurationPage


def d(hora: int, minuto: int, segundo: int = 0):
    return datetime(2026, 11, 4, hora, minuto, segundo)


A = ('100-01', 'Service Request')
B = ('100-02', 'Service Request')
C = ('300-03', 'Incident')
D = ('100-04', 'Service Request')
ACTOR = 'Nemberk Jesús Jara Figueroa'
INACTIVO = 'Nicole Kraenau Rodriguez'


class SnapshotSimulado:
    def __init__(self, relaciones):
        self.relations = relaciones


def par(relaciones, uno, otro, inicio, fin, actor=ACTOR):
    relaciones.setdefault((*uno, actor), []).append(Relation(otro, inicio, fin))
    relaciones.setdefault((*otro, actor), []).append(Relation(uno, inicio, fin))


def escenario():
    relaciones = {}
    par(relaciones, A, B, d(10, 0), d(10, 30))
    par(relaciones, A, C, d(10, 20), d(10, 40))
    par(relaciones, B, C, d(10, 25), d(10, 30))
    par(relaciones, A, D, d(11, 0), d(11, 10))
    par(relaciones, A, B, d(15, 0), d(15, 10), INACTIVO)
    return SnapshotSimulado(relaciones)


class TestDuracionesParalelas(unittest.TestCase):
    def test_total_sin_duplicar_relaciones_simetrica(self):
        filas = duracion_por_resolutor(escenario(), {A, B, C, D})
        fila = next(x for x in filas if x['resolutor'] == ACTOR)
        self.assertEqual(fila['coincidencias'], 4)
        self.assertEqual(fila['periodos_unicos'], 2)
        self.assertEqual(fila['segundos_totales'], 40 * 60 + 10 * 60)
        self.assertEqual(fila['segundos_minimo'], 10 * 60)
        self.assertEqual(fila['segundos_maximo'], 40 * 60)
        self.assertEqual(fila['tickets_distintos'], 4)

    def test_ventana_de_un_minuto_a_una_hora(self):
        filas = duracion_por_resolutor(escenario(), {A, B, C, D}, minimo_segundos=60, maximo_segundos=3600)
        n = next(x for x in filas if x['resolutor'] == ACTOR)
        self.assertEqual(n['periodos_unicos'], 2)
        self.assertEqual(n['segundos_totales'], 3000)

    def test_rango_se_aplica_a_periodos_unicos(self):
        filas = duracion_por_resolutor(escenario(), {A, B, C, D}, minimo_segundos=600, maximo_segundos=600)
        n = next(x for x in filas if x['resolutor'] == ACTOR)
        self.assertEqual(n['periodos_unicos'], 1)
        self.assertEqual(n['segundos_totales'], 600)
        self.assertEqual(n['coincidencias'], 1)
        self.assertEqual(n['tickets_distintos'], 2)

    def test_periodos_contiguos_unidos(self):
        rel = {}
        par(rel, A, B, d(10, 0), d(10, 5))
        par(rel, A, C, d(10, 5), d(10, 10))
        n, = duracion_por_resolutor(SnapshotSimulado(rel), {A, B, C})
        self.assertEqual(n['periodos_unicos'], 1)
        self.assertEqual(n['segundos_totales'], 600)
        self.assertEqual(n['coincidencias'], 2)

    def test_periodos_disjuntos_no_se_unen(self):
        rel = {}
        par(rel, A, B, d(10, 0), d(10, 1))
        par(rel, A, C, d(10, 2), d(10, 3))
        n, = duracion_por_resolutor(SnapshotSimulado(rel), {A, B, C})
        self.assertEqual(n['periodos_unicos'], 2)
        self.assertEqual(n['segundos_totales'], 120)

    def test_filtros_de_padre_se_respetan(self):
        filas = duracion_por_resolutor(escenario(), {A})
        self.assertEqual(len(filas), 2)  # Ambos actores en el snapshot crudo de prueba.
        n = next(x for x in filas if x['resolutor'] == ACTOR)
        self.assertEqual(n['tickets_distintos'], 1)
        self.assertEqual(n['coincidencias'], 3)
        self.assertEqual(n['segundos_totales'], 3000)

    def test_snapshot_con_vigentes_no_exhibe_inactivos(self):
        s = escenario()
        s.relations = {key: value for key, value in s.relations.items() if key[2] == ACTOR}
        filas = duracion_por_resolutor(s, {A, B, C, D})
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0]['resolutor'], ACTOR)

    def test_sin_cruces(self):
        self.assertEqual(duracion_por_resolutor(SnapshotSimulado({}), {A}), [])
        self.assertEqual(duracion_por_resolutor(escenario(), set()), [])

    def test_no_mutacion_de_relaciones(self):
        s = escenario()
        anterior = deepcopy(s.relations)
        duracion_por_resolutor(s, {A, B, C, D})
        self.assertEqual(s.relations, anterior)

    def test_validacion_parametros_de_duracion(self):
        for mn, mx in [(90, 30), (-1, 30), (None, -1)]:
            with self.assertRaises(ValueError):
                duracion_por_resolutor(escenario(), {A, B}, minimo_segundos=mn, maximo_segundos=mx)

    def test_modelo_pydantic(self):
        fila = duracion_por_resolutor(escenario(), {A, B, C, D})[0]
        page = TicketsParallelResolverDurationPage(items=[fila], total=1, pagina=1, tamano=25)
        self.assertEqual(page.items[0].segundos_totales, 3000)
        self.assertEqual(page.items[0].periodos_unicos, 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
