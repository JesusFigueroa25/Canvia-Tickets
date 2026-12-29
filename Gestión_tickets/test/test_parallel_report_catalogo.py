"""Padrón descargable: datos sintéticos, catálogo real, sin conexión a SQL."""
from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_parallel_temporal_v2 import fila
from app.services.tickets_parallel_catalog import cargar_catalogo_vigentes
from app.services.tickets_parallel_temporal import construir_snapshot_temporal, INCIDENT
from app.services.tickets_parallel_report import construir_reporte
from app.schemas.tickets_manual_updates_schema import TicketsParallelReportOut


class ReporteCatalogo(unittest.TestCase):
    def setUp(self):
        self.catalogo = cargar_catalogo_vigentes()
        self.especialistas = {i.usuario_id for i in self.catalogo.identidades_activas.values()} - {1, 18}
        self.desde, self.hasta = date(2026, 11, 30), date(2026, 12, 1)
        self.filas = [
            fila(1, "100-A", "2026-11-30 23:50:00", "2026-12-01 00:10:00",
                 nombre="Luis Valderrama Santos", proyecto="P1"),
            fila(2, "300-B", "2026-11-30 23:55:00", "2026-12-01 00:05:00",
                 nombre="Luis Benito Valderrama Santos", tipo=INCIDENT, proyecto="P2"),
            fila(3, "100-C", "2026-12-01 08:00:00", "2026-12-01 09:00:00"),
            fila(4, "100-X", "2026-12-01 08:00:00", "2026-12-01 09:00:00",
                 nombre="Nicole Kraenau Rodriguez"),
            fila(5, "300-X", "2026-12-01 08:00:00", "2026-12-01 09:00:00",
                 nombre="Nicole Kraenau Rodriguez", tipo=INCIDENT),
        ]
        self.snapshot = self.crear_snapshot(self.filas)

    def crear_snapshot(self, filas):
        return construir_snapshot_temporal(filas, self.desde, self.hasta, self.catalogo)

    def reporte(self, incluir=False, vista=None, **kw):
        if vista is None:
            vista = self.snapshot.vista()
        return TicketsParallelReportOut(**construir_reporte(
            vista, self.catalogo, incluir_resolutores_sin_paralelismo=incluir, **kw))

    def mismos_totales(self, normal, completo):
        for k in ("total_general", "total_rango", "totales_periodos", "semanas", "periodos"):
            self.assertEqual(getattr(normal, k), getattr(completo, k), k)
        por_id = {f.usuario_id: f for f in completo.items}
        for f in normal.items:
            self.assertEqual(f, por_id[f.usuario_id])

    def test_catalogo_actual_y_alias(self):
        completo = self.reporte(True, tamano=100)
        ids = [f.usuario_id for f in completo.items]
        self.assertEqual(set(ids), self.especialistas)
        self.assertEqual(len(ids), len(self.especialistas))
        # El catálogo actual contiene 26 especialistas. La cobertura se
        # deriva dinámicamente para no fijar una lista de personas en el test.
        self.assertEqual(completo.total, len(self.especialistas))
        self.assertNotIn(1, ids)
        self.assertNotIn(18, ids)
        self.assertNotIn(5, ids)
        luis = next(f for f in completo.items if f.usuario_id == 6)
        self.assertEqual(luis.resolutor, "Luis Benito Valderrama Santos")
        self.assertEqual(luis.total.segundos_totales, 600)
        self.assertEqual(luis.total.tickets_paralelos, 2)

    def test_default_igual_y_totales_mensuales(self):
        normal = self.reporte(tamano=100)
        implicito = TicketsParallelReportOut(**construir_reporte(
            self.snapshot.vista(), self.catalogo, tamano=100))
        self.assertEqual(normal, implicito)
        self.assertEqual(normal.total, 1)
        completo = self.reporte(True, tamano=100)
        self.mismos_totales(normal, completo)
        self.assertEqual([p.periodo for p in completo.periodos], ["2026-11", "2026-12"])
        for f in completo.items:
            self.assertEqual([c.metricas.segundos_totales for c in f.celdas],
                             [300, 300] if f.usuario_id == 6 else [0, 0])
        hitalo = next(f for f in completo.items if f.usuario_id == 9)
        self.assertEqual(hitalo.total.tickets_evaluados, 1)
        self.assertEqual(hitalo.total.tickets_paralelos, 0)

    def test_semanal_dias_fuera_rango_y_ceros(self):
        kw = dict(modo="semanal", semana=self.desde, tamano=100)
        normal, completo = self.reporte(**kw), self.reporte(True, **kw)
        self.mismos_totales(normal, completo)
        self.assertEqual([p.en_rango for p in completo.periodos], [True, True] + [False] * 5)
        for f in completo.items:
            self.assertEqual([c.metricas.segundos_totales for c in f.celdas],
                             [300, 300] + [0] * 5 if f.usuario_id == 6 else [0] * 7)

    def test_vista_sin_acciones_ni_cruces(self):
        v = self.crear_snapshot([]).vista()
        for modo in ("mensual", "semanal"):
            normal = self.reporte(vista=v, modo=modo, tamano=100)
            completo = self.reporte(True, vista=v, modo=modo, tamano=100)
            self.assertEqual(normal.total, 0)
            self.assertEqual(completo.total, len(self.especialistas))
            self.mismos_totales(normal, completo)
            self.assertTrue(all(f.total.segundos_totales == 0 and
                                f.total.tickets_paralelos == 0 for f in completo.items))

    def test_filtros_de_tiempo_no_reducen_padron(self):
        for v in (self.snapshot.vista(tipos=[INCIDENT]), self.snapshot.vista(proyectos=["P1"]),
                  self.snapshot.vista(proyectos=["SIN DATOS"])):
            normal = self.reporte(vista=v, tamano=100)
            completo = self.reporte(True, vista=v, tamano=100)
            self.assertEqual(completo.total, len(self.especialistas))
            self.mismos_totales(normal, completo)

    def test_busqueda_incluye_especialistas_sin_cruces_y_alias(self):
        for busqueda, esperado in (("Castillo Berru", [9]), ("Luis Valderrama", [6]),
                                   ("Nicole", []), ("Walter", []), ("Úrsula", [])):
            with self.subTest(busqueda=busqueda):
                r = self.reporte(True, busqueda=busqueda, tamano=100)
                self.assertEqual([f.usuario_id for f in r.items], esperado)
                self.mismos_totales(self.reporte(busqueda=busqueda, tamano=100), r)

    def test_orden_y_paginacion_sin_duplicados(self):
        kw = dict(orden="resolutor", direccion="asc")
        todos = self.reporte(True, tamano=100, **kw)
        paginados = []
        for pagina in range(1, (todos.total + 4) // 5 + 1):
            p = self.reporte(True, pagina=pagina, tamano=5, **kw)
            self.assertEqual(p.total, todos.total)
            self.assertEqual(p.total_general, todos.total_general)
            paginados.extend(p.items)
        self.assertEqual(paginados, todos.items)

    def test_walter_y_ursula_con_cruces_reales_se_conservan(self):
        nombres = {i.usuario_id: i.nombre_catalogo for i in self.catalogo.identidades_activas.values()}
        filas = list(self.filas)
        for uid in (1, 18):
            for j in range(2):
                filas.append(fila(100 + uid * 2 + j, f"100-{uid}-{j}",
                                  "2026-12-01 10:00:00", "2026-12-01 10:01:00",
                                  nombre=nombres[uid]))
        v = self.crear_snapshot(filas).vista()
        normal, completo = self.reporte(vista=v, tamano=100), self.reporte(True, vista=v, tamano=100)
        self.mismos_totales(normal, completo)
        self.assertEqual({f.usuario_id for f in completo.items}, self.especialistas | {1, 18})
        self.assertEqual(completo.total_general.segundos_totales, 720)


if __name__ == "__main__":
    unittest.main(verbosity=2)
