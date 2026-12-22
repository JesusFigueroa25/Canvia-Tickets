"""Pruebas offline del filtro de vigencia. No accede a SQL Server ni modifica datos.

Desde la raiz de Gestion_tickets:
  py Validar-Catalogo-Paralelos.py
  python Validar-Catalogo-Paralelos.py
"""
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json
import unittest

from app.services.tickets_parallel_active import filtrar_snapshot_vigentes
from app.services.tickets_parallel_catalog import cargar_catalogo_vigentes, CATALOGO_PATH
from app.services.tickets_parallel_engine import ParallelSnapshot


LUIS = "Luis Valderrama Santos"
NICOLE = "Nicole Kraenau Rodriguez"
TIPO = "Service Request"


def fecha(hora):
    return datetime.fromisoformat("2026-11-04T" + hora)


def crear_snapshot():
    padres = []
    intervalos = []
    evidencias = []
    for id_, actor, inicio, fin in [
        ("100-111111", LUIS, "10:00:00", "11:00:00"),
        ("100-222222", LUIS, "10:20:00", "10:50:00"),
        ("100-333333", NICOLE, "11:00:00", "12:00:00"),
        ("100-444444", NICOLE, "11:20:00", "11:40:00"),
        ("100-555555", LUIS, "13:00:00", "14:00:00"),  # Evaluado sin paralelo.
    ]:
        padre = dict(Ticket_Padre=id_, Tipo_Padre=TIPO, Fuente_Metadatos="Consolidado",
                     Resolutor_Padre=actor, Proyecto="LA POSITIVA", Prioridad="3-Medium",
                     ALP="103855", Motivo="Resolved", Descripcion="Prueba")
        row = dict(Ticket_Padre=id_, Tipo_Padre=TIPO, Resolutor=actor,
                   Inicio=fecha(inicio), Fin=fecha(fin))
        padres.append(padre)
        intervalos.append(row)
        evidencias.append({**row, 'Report_Time_ID': int(id_.split('-')[1]),
                           'Tipo_Origen': TIPO, 'Ticket_Origen': id_})
    return ParallelSnapshot(date(2026, 11, 1), date(2026, 11, 30), padres, intervalos, evidencias)


def filtros():
    return SimpleNamespace(proyectos=[], todos_proyectos=True, ticket_type=None,
                           prioridad=None, motivo=None)


class TestCatalogoParalelos(unittest.TestCase):
    def test_catalogo_real_es_valido_y_con_alias(self):
        catalogo = cargar_catalogo_vigentes()
        self.assertEqual(catalogo.total_usuarios, 48)
        self.assertEqual(catalogo.total_activos, 28)
        self.assertEqual(catalogo.total_inactivos, 20)
        self.assertTrue(catalogo.esta_vigente("Nicky Samuel Salvador Caceres"))
        self.assertTrue(catalogo.esta_vigente("Nemberk Jesús Jara Figueroa"))
        self.assertTrue(catalogo.esta_vigente("Santiago Rabines,Estefany"))
        self.assertFalse(catalogo.esta_vigente(NICOLE))
        self.assertFalse(catalogo.esta_vigente("Especialista desconocido"))

    def test_vista_preserva_motor_y_excluye_inactivos(self):
        original = crear_snapshot()
        vista = filtrar_snapshot_vigentes(original)
        self.assertEqual(original.kpis(original.eligible(filtros()))['total_resolutores'], 2)
        self.assertEqual(vista.kpis(vista.eligible(filtros())), {
            'total_tickets_paralelos': 2,
            'total_resolutores': 1,
            'total_proyectos': 1,
        })
        self.assertEqual(len(vista.explorer), 2)
        self.assertTrue(all(k[2] == LUIS for k in vista.explorer))
        self.assertEqual(len(original.explorer), 4)
        self.assertIsNot(original, vista)
        self.assertIsNot(original.explorer, vista.explorer)
        self.assertIsNot(original.evaluated, vista.evaluated)
        self.assertEqual(len(vista.parents), 3)  # Incluye el evaluado sin coincidencias.

    def test_denominadores_mensuales_y_listados(self):
        vista = filtrar_snapshot_vigentes(crear_snapshot())
        elegibles = vista.eligible(filtros())
        mensual = vista.monthly(elegibles)
        self.assertEqual(mensual[0]['requerimientos_evaluados'], 3)
        self.assertEqual(mensual[0]['requerimientos_paralelos'], 2)
        grupos = vista.grouped(elegibles)
        self.assertEqual(len(grupos), 1)
        self.assertEqual(grupos[0]['resolutor'], LUIS)
        self.assertEqual(grupos[0]['total_paralelos'], 2)
        detalle = vista.tickets(elegibles, 1, 100)
        self.assertEqual(detalle['total'], 2)
        self.assertEqual({t['resolutor'] for t in detalle['items']}, {LUIS})
        self.assertIsNone(vista.detail(elegibles, '100-333333', TIPO, NICOLE))
        self.assertEqual(len(vista.detail(elegibles, '100-111111', TIPO, LUIS, originals={})['coincidencias']), 1)

    def test_catalogo_sin_cache_lee_cambios_de_archivo(self):
        with TemporaryDirectory() as d:
            p = Path(d) / 'cat.json'
            obj = json.loads(CATALOGO_PATH.read_text(encoding='utf-8'))
            p.write_text(json.dumps(obj), encoding='utf-8')
            self.assertFalse(cargar_catalogo_vigentes(p).esta_vigente(NICOLE))
            next(u for u in obj['usuarios'] if u['nombre_catalogo'] == NICOLE)['estado'] = 'A'
            p.write_text(json.dumps(obj), encoding='utf-8')
            self.assertTrue(cargar_catalogo_vigentes(p).esta_vigente(NICOLE))

    def test_alias_ambiguo_rechazado(self):
        with TemporaryDirectory() as d:
            p = Path(d) / 'cat.json'
            obj = json.loads(CATALOGO_PATH.read_text(encoding='utf-8'))
            obj['usuarios'][0]['aliases_report_times'] = [LUIS]
            p.write_text(json.dumps(obj), encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'ambiguos'):
                cargar_catalogo_vigentes(p)

    def test_catalogo_inexistente_falla_cerrado(self):
        with self.assertRaisesRegex(RuntimeError, 'leer'):
            cargar_catalogo_vigentes(Path('/archivo-inexistente-CANVIA.json'))

    def test_campos_sensibles_no_son_aceptados(self):
        with TemporaryDirectory() as d:
            p = Path(d) / 'cat.json'
            obj = json.loads(CATALOGO_PATH.read_text(encoding='utf-8'))
            obj['usuarios'][0]['password'] = 'no-incluir'
            p.write_text(json.dumps(obj), encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'no autorizados'):
                cargar_catalogo_vigentes(p)

    def test_alias_no_cambia_regla_de_propiedad(self):
        # El catálogo permite el nombre operativo, pero el motor mantiene la
        # validación estricta responsable del padre == actor de Report Times.
        padres = [dict(Ticket_Padre='100-101010', Tipo_Padre=TIPO,
                       Fuente_Metadatos='Consolidado',
                       Resolutor_Padre='Luis Benito Valderrama Santos')]
        intervals = [dict(Ticket_Padre='100-101010', Tipo_Padre=TIPO,
                          Resolutor=LUIS, Inicio=fecha('10:00:00'),
                          Fin=fecha('11:00:00'))]
        snap = ParallelSnapshot(date(2026, 11, 1), date(2026, 11, 30), padres, intervals, [])
        self.assertEqual(len(snap.parents), 0)
        self.assertEqual(len(filtrar_snapshot_vigentes(snap).parents), 0)

    def test_no_altera_motor(self):
        original = crear_snapshot()
        prev_rel = original.relations
        vista = filtrar_snapshot_vigentes(original)
        self.assertIs(original.relations, prev_rel)
        self.assertIsNot(vista.relations, prev_rel)
        self.assertEqual(len(original.relations), 4)
        self.assertEqual(len(vista.relations), 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
