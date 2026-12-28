"""Fase 2.3: matriz, totales, columnas y contratos; sin SQL."""
import sys
from pathlib import Path
from datetime import date, timedelta
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_parallel_temporal_v2 import fila, JULIO
from app.services.tickets_parallel_catalog import cargar_catalogo_vigentes
from app.services.tickets_parallel_temporal import construir_snapshot_temporal, INCIDENT, TASK
from app.services.tickets_parallel_report import construir_reporte
from app.schemas.tickets_manual_updates_schema import TicketsParallelReportOut


def fixture():
    catalogo = cargar_catalogo_vigentes()
    # Dos especialistas comparten los IDs A y B. A tiene repetición legítima.
    registros = [
        fila(1, "100-A", "2026-11-30T23:40:00", "2026-12-01T00:20:00", proyecto="123 P1"),
        fila(2, "100-A", "2026-11-30T23:50:00", "2026-12-01T00:10:00", proyecto="123 P1"),
        fila(3, "300-B", "2026-11-30T23:50:00", "2026-12-01T00:10:00", tipo=INCIDENT, proyecto="P2"),
        fila(4, "500-C", "2026-11-30T23:55:00", "2026-12-01T00:05:00", tipo=TASK, proyecto="P2"),
        fila(5, "100-A", "2026-11-30T23:40:00", "2026-12-01T00:20:00", nombre=JULIO),
        fila(6, "300-B", "2026-11-30T23:50:00", "2026-12-01T00:10:00", nombre=JULIO, tipo=INCIDENT),
        fila(7, "100-D", "2026-12-01T00:20:00", "2026-12-01T00:30:00"),
        fila(8, "500-X", "2026-11-30T23:50:00", "2026-12-01T00:10:00", nombre="Nicole Kraenau Rodriguez", tipo=TASK),
    ]
    return catalogo, registros


class ReporteV2(unittest.TestCase):
    def setUp(self):
        self.catalogo, self.registros = fixture()
        self.s = construir_snapshot_temporal(self.registros, date(2026,11,30), date(2026,12,1), self.catalogo)

    def reporte(self, **kwargs):
        v = kwargs.pop("v", self.s.vista())
        return TicketsParallelReportOut(**construir_reporte(v, self.catalogo, **kwargs))

    def test_mensual_recalcula_identidad_y_union(self):
        r = self.reporte()
        self.assertEqual([p.periodo for p in r.periodos],["2026-11","2026-12"])
        self.assertEqual([c.metricas.tickets_paralelos for c in r.totales_periodos],[5,5])
        self.assertEqual([c.metricas.segundos_totales for c in r.totales_periodos],[1200,1200])
        self.assertEqual((r.total_general.tickets_paralelos,r.total_general.segundos_totales,r.total),(5,2400,2))
        self.assertEqual(r.total_rango,r.total_general)
        self.assertEqual(r.total_general.max_simultaneos,3)

    def test_semanal_siete_dias_fuera_rango(self):
        r=self.reporte(modo="semanal",semana=date(2026,11,30))
        self.assertEqual([p.dia_semana for p in r.periodos],list(range(1,8)))
        self.assertEqual([p.en_rango for p in r.periodos],[True,True,False,False,False,False,False])
        self.assertEqual([p.metricas.segundos_totales for p in r.totales_periodos],[1200,1200,0,0,0,0,0])
        self.assertEqual(r.total_general.tickets_paralelos,5)
        self.assertEqual(r.periodos[2].desde,None)

    def test_domingo_lunes_total_rango_no_suma(self):
        # Mover todos los eventos un día atrás para atravesar domingo/lunes.
        for f in self.registros:
            for k in ("Action_Start_Date","Action_End_Date"):
                f[k]-=timedelta(days=1)
        s=construir_snapshot_temporal(self.registros,date(2026,11,29),date(2026,11,30),self.catalogo)
        r=self.reporte(v=s.vista(),modo="semanal",semana=date(2026,11,23))
        self.assertEqual([w.metricas.tickets_paralelos for w in r.semanas],[5,5])
        self.assertEqual([w.metricas.segundos_totales for w in r.semanas],[1200,1200])
        self.assertEqual(r.total_general.segundos_totales,1200)
        self.assertEqual(r.total_rango.segundos_totales,2400)
        self.assertEqual(r.total_rango.tickets_paralelos,5)
        self.assertEqual([p.en_rango for p in r.periodos],[False]*6+[True])
        self.assertEqual(self.reporte(v=s.vista(),modo="semanal").semana,date(2026,11,30))

    def test_paginacion_y_orden_totales_constantes(self):
        a=self.reporte(tamano=1,pagina=1)
        b=self.reporte(tamano=1,pagina=2)
        c=self.reporte(tamano=1,pagina=3)
        self.assertEqual([a.items[0].usuario_id,b.items[0].usuario_id],[9,11])
        for r in (a,b,c):
            self.assertEqual(r.total,2)
            self.assertEqual(r.total_general,a.total_general)
            self.assertEqual(r.totales_periodos,a.totales_periodos)
        self.assertEqual(c.items,[])
        self.assertEqual(self.reporte(orden="tickets",direccion="asc").items[0].usuario_id,11)
        self.assertEqual(self.reporte(orden="resolutor",direccion="asc").items[0].usuario_id,9)

    def test_busqueda_alias_totales_filtrados(self):
        r=self.reporte(busqueda="Castillo Berru")
        self.assertEqual((r.total,r.total_general.tickets_paralelos,r.total_general.segundos_totales),(1,3,1200))
        r=self.reporte(busqueda="Nicole")
        self.assertEqual((r.total,r.total_general.tickets_paralelos),(0,0))

    def test_filtros_tipo_y_proyecto(self):
        r=self.reporte(v=self.s.vista(tipos=[INCIDENT]))
        self.assertEqual(r.total_general.tickets_paralelos,0)
        r=self.reporte(v=self.s.vista(proyectos=["123 P1"]))
        self.assertEqual((r.total_general.tickets_paralelos,r.total_general.segundos_totales),(1,1200))
        self.assertEqual(r.total_general.tareas_paralelas,0)

    def test_totales_por_tipo_y_resolutor(self):
        r=self.reporte()
        m=r.total_general
        self.assertEqual((m.incidentes_paralelos,m.requerimientos_paralelos,m.tareas_paralelas),(2,2,1))
        self.assertEqual(sum(f.total.tickets_paralelos for f in r.items),m.tickets_paralelos)
        self.assertEqual(sum(f.total.segundos_totales for f in r.items),m.segundos_totales)
        self.assertEqual(sum(c.metricas.segundos_totales for c in r.items[0].celdas),r.items[0].total.segundos_totales)

    def test_parametros_invalidos_y_vacio(self):
        for kw in (dict(modo="diario"),dict(modo="mensual",semana=date(2026,11,30)),
                   dict(modo="semanal",semana=date(2026,12,1)),
                   dict(modo="semanal",semana=date(2026,11,23)),dict(tamano=101),
                   dict(orden="xyz")):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                self.reporte(**kw)
        self.assertEqual(self.reporte(v=None).items,[])
        self.assertEqual(self.reporte(v=None).total_general.segundos_totales,0)

    def test_snapshot_no_mutado(self):
        antes=self.s.vista().metricas()
        self.reporte(busqueda="Hitalo",modo="semanal")
        self.reporte(v=self.s.vista(tipos=[TASK]))
        self.assertEqual(self.s.vista().metricas(),antes)


if __name__=="__main__":
    unittest.main(verbosity=2)
