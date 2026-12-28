"""Pruebas de adaptadores y contratos V2, sin abrir SQL Server."""
import sys
from pathlib import Path
from datetime import date
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_parallel_temporal_v2 import fila, HITALO, JULIO
from app.services.tickets_parallel_catalog import cargar_catalogo_vigentes
from app.services.tickets_parallel_temporal import construir_snapshot_temporal, INCIDENT, REQUEST, TASK
from app.services import tickets_parallel_api_adapter as a
from app.schemas.tickets_manual_updates_schema import (
    TicketsParallelFilters, TicketsParallelKPIOut, TicketsParallelMonthlyItem,
    TicketsParallelResolverItem, TicketsParallelProjectItem, TicketsParallelTicketItem,
    TicketsParallelDetailOut, TicketsParallelResolverDurationItem, TicketsParallelFiltersOut,
)


class ApiV2(unittest.TestCase):
    def setUp(self):
        self.catalogo = cargar_catalogo_vigentes()
        self.filas = [
            fila(1, "100-A", "2026-11-30T23:40:00", "2026-12-01T00:20:00", proyecto="123 P1"),
            fila(2, "100-A", "2026-11-30T23:50:00", "2026-12-01T00:10:00", proyecto="123 P1"),
            fila(3, "300-B", "2026-11-30T23:50:00", "2026-12-01T00:10:00", tipo=INCIDENT, proyecto="P2"),
            fila(4, "500-C", "2026-11-30T23:55:00", "2026-12-01T00:05:00", tipo=TASK, proyecto="P2"),
            fila(5, "100-A", "2026-11-30T23:40:00", "2026-12-01T00:20:00", nombre=JULIO),
            fila(6, "300-B", "2026-11-30T23:50:00", "2026-12-01T00:10:00", nombre=JULIO, tipo=INCIDENT),
            fila(7, "100-D", "2026-12-01T00:20:00", "2026-12-01T00:30:00"),
            fila(8, "500-X", "2026-11-30T23:50:00", "2026-12-01T00:10:00", nombre="Nicole Kraenau Rodriguez", tipo=TASK),
        ]
        self.s = construir_snapshot_temporal(self.filas, date(2026,11,30), date(2026,12,1), self.catalogo)
        self.v = self.vista()

    def vista(self, **kwargs):
        return a.vista_filtrada(self.s, TicketsParallelFilters(**kwargs))

    def evidencia(self):
        return {r["Report_Time_ID"]: dict(
            Tipo_Origen=r["Ticket_type"], Resolutor_Original=r["Nombre_Resolutor"],
            Grupo_Resolutor=r["Grupo_Resolutor"], Estado_Origen=r["Estado"], Motivo_Origen=r["Motivo"],
            Descripcion_Origen=r["Descripcion"]) for r in self.filas}

    def test_kpi_union_por_persona(self):
        k = TicketsParallelKPIOut(**a.kpis(self.v))
        self.assertEqual((k.total_tickets_paralelos,k.total_resolutores,k.segundos_totales,k.coincidencias), (5,2,2400,4))
        self.assertEqual(k.max_simultaneos, 3)
        self.assertEqual(k.periodos_unicos,2)

    def test_mensual_recalcula_tickets(self):
        m = [TicketsParallelMonthlyItem(**x) for x in a.mensual(self.v)]
        self.assertEqual([x.total_paralelos for x in m], [5,5])
        self.assertEqual(sum(x.segundos_totales for x in m),2400)
        self.assertEqual([x.tareas_paralelas for x in m],[1,1])

    def test_rankings_conciliados(self):
        for campo, modelo in [(False,TicketsParallelResolverItem),(True,TicketsParallelProjectItem)]:
            filas=[modelo(**x) for x in a.agrupados(self.v,por_proyecto=campo)]
            self.assertEqual(sum(x.total_paralelos for x in filas),10)
            self.assertTrue(all(x.total_paralelos==x.incidentes_paralelos+x.requerimientos_paralelos+x.tareas_paralelas for x in filas))

    def test_tipo_global_y_local(self):
        self.assertEqual(a.kpis(self.vista(ticket_type=TASK))["total_tickets_paralelos"],0)
        self.assertEqual(a.kpis(self.vista(incluir_tareas=False))["total_tickets_paralelos"],4)
        r=a.claves_explorador(self.v,self.catalogo,TASK,"Hitalo")
        self.assertEqual(len(r),1)
        self.assertEqual(r[0][1]["otros_tickets_paralelos"],2)

    def test_proyecto_seleccionado_conserva_pares(self):
        v=self.vista(proyectos=["123 P1"])
        self.assertEqual(len(v.paralelos),1)
        self.assertEqual(a.kpis(v)["segundos_totales"],1200)
        self.assertEqual(a.ticket(v,(9,"100-A"))["otros_tickets_paralelos"],2)

    def test_busqueda_alias_y_explorador(self):
        r=a.claves_explorador(self.v,self.catalogo,resolutor_busqueda="Hitalo Castillo Berru")
        self.assertEqual(len(r),3)
        self.assertEqual(len(a.claves_explorador(self.v,self.catalogo,resolutor_busqueda="Nicole")),0)
        for _, f in r:
            t=TicketsParallelTicketItem(**f)
            self.assertIsNone(t.resolutor_padre)
            self.assertEqual(t.fuente_metadatos,"Report Times")
        self.assertEqual(sum(f["coincidencias"] for _, f in a.claves_explorador(self.v,self.catalogo)),8)

    def test_detalle_evidencias_y_alias_compatibilidad(self):
        clave=(9,"500-C")
        ref=a.referencias_detalle(self.v,clave)
        self.assertEqual(set(ref),{1,2,3,4})
        d=TicketsParallelDetailOut(**a.detalle(self.v,clave,self.evidencia()))
        self.assertEqual(d.ticket.segundos_coincidencia_total,600)
        self.assertEqual(len(d.coincidencias),2)
        for c in d.coincidencias:
            self.assertEqual({e.rol for e in c.evidencia},{"Seleccionado","Relacionado"})
            self.assertTrue(all(e.ticket_padre==e.ticket_origen for e in c.evidencia))

    def test_duracion_rango_periodo_unico(self):
        r=[TicketsParallelResolverDurationItem(**x) for x in a.duraciones(self.v)]
        self.assertEqual(sum(x.segundos_totales for x in r),2400)
        self.assertEqual(sum(x.coincidencias for x in r),4)
        self.assertEqual(a.duraciones(self.v,600,600),[])
        self.assertEqual(len(a.duraciones(self.v,1200,1200)),2)
        with self.assertRaises(ValueError):
            a.duraciones(self.v,2,1)

    def test_opciones_y_vacio(self):
        o=TicketsParallelFiltersOut(grupos_resolutores=[],**a.opciones(self.s))
        self.assertEqual(set(o.tipos_ticket),{TASK,REQUEST,INCIDENT})
        self.assertEqual(TicketsParallelKPIOut(**a.kpis(None)).segundos_totales,0)
        self.assertEqual(a.mensual(None),[])
        self.assertEqual(a.agrupados(None),[])
        self.assertEqual(a.duraciones(None),[])


if __name__ == "__main__":
    unittest.main(verbosity=2)
