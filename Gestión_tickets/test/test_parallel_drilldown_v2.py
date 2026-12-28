"""Fase 2.3: drilldown, evidencias y metadatos del rango original."""
import sys
from pathlib import Path
from datetime import date
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_parallel_report_v2 import fixture
from test_parallel_temporal_v2 import fila
from app.services.tickets_parallel_temporal import construir_snapshot_temporal
from app.services import tickets_parallel_drilldown as d, tickets_parallel_api_adapter as a
from app.services.tickets_parallel_report import metricas
from app.schemas.tickets_manual_updates_schema import (
    TicketsParallelDetailContextOut, TicketsParallelDetailOut, TicketsParallelDrilldownOut)


class DrilldownV2(unittest.TestCase):
    def setUp(self):
        self.catalogo,self.registros=fixture()
        self.registros.extend([
            fila(9,"100-A","2026-12-01T08:00:00","2026-12-01T09:00:00",proyecto="123 NUEVO"),
            fila(10,"100-A","2026-11-30T12:00:00","2026-11-30T13:00:00",proyecto="123 ANTIGUO"),
        ])
        self.s=construir_snapshot_temporal(self.registros,date(2026,11,30),date(2026,12,1),self.catalogo)
        self.v=d.vista_celda(self.s.vista(),9,date(2026,11,30),date(2026,11,30))
        self.evidencias={r["Report_Time_ID"]: dict(
            Tipo_Origen=r["Ticket_type"], Resolutor_Original=r["Nombre_Resolutor"],
            Grupo_Resolutor=r["Grupo_Resolutor"], Estado_Origen=r["Estado"], Motivo_Origen=r["Motivo"],
            Descripcion_Origen=r["Descripcion"]) for r in self.registros}

    def test_drilldown_concilia_celda(self):
        f,total=d.pagina_tickets(self.v,self.catalogo)
        self.assertEqual((total,len(f)),(3,3))
        self.assertEqual(metricas(self.v)["segundos_totales"],600)
        self.assertGreater(sum(x["segundos_coincidencia_total"] for _,x in f),600)
        items=d.completar_pagina(self.v,f,self.evidencias)
        out=TicketsParallelDrilldownOut(usuario_id=9,resolutor="Hitalo Castillo Berrú",
            desde=date(2026,11,30),hasta=date(2026,12,1),periodo_desde=date(2026,11,30),
            periodo_hasta=date(2026,11,30),metricas=metricas(self.v),
            items=items,total=total,pagina=1,tamano=25)
        self.assertEqual(len(out.items),3)
        self.assertTrue(all(i.usuario_id==9 for i in out.items))

    def test_metadata_global_y_descripcion_en_pagina(self):
        f,_=d.pagina_tickets(self.v,self.catalogo,ticket_busqueda="100-A")
        refs=d.referencias_pagina(self.v,f)
        self.assertEqual(set(refs),{9})
        item=d.completar_pagina(self.v,f,self.evidencias)[0]
        self.assertEqual((item["proyecto"],item["descripcion"]),("123 NUEVO","Accion 9"))
        self.assertEqual(item["acciones_originales"],3)

    def test_busqueda_paginacion_no_altera_metricas(self):
        f,n=d.pagina_tickets(self.v,self.catalogo,tamano=1,pagina=2)
        self.assertEqual((len(f),n),(1,3))
        f,n=d.pagina_tickets(self.v,self.catalogo,ticket_busqueda="500-c")
        self.assertEqual((len(f),n),(1,1))
        self.assertEqual(metricas(self.v)["tickets_paralelos"],3)
        self.assertEqual(metricas(self.v)["segundos_totales"],600)

    def test_intervenciones_originales_y_repetidas(self):
        k=(9,"100-A")
        refs=d.referencias_intervenciones(self.v,k)
        self.assertEqual(set(refs),{1,2,3,4,9,10})
        x=TicketsParallelDetailContextOut(**d.detalle_intervenciones(self.v,k,self.evidencias))
        self.assertEqual({r.report_time_id for r in x.acciones_originales},{1,2,10})
        byid={r.report_time_id:r for r in x.acciones_originales}
        self.assertEqual(byid[1].segundos_originales,2400)
        self.assertEqual(byid[1].segundos_en_periodo,1200)
        self.assertEqual(byid[1].segundos_coincidencia,600)
        self.assertEqual(byid[10].segundos_coincidencia,0)
        self.assertEqual(x.ticket.segundos_coincidencia_total,600)
        self.assertEqual(len(x.coincidencias),2)
        for c in x.coincidencias:
            self.assertEqual({e.rol for e in c.evidencia},{"Seleccionado","Relacionado"})
            self.assertLessEqual(c.fin_paralelo,self.v.ventana[1])

    def test_tipo_proyecto_respetados(self):
        v=d.vista_celda(self.s.vista(proyectos=["123 NUEVO"]),9,date(2026,11,30),date(2026,11,30))
        f,n=d.pagina_tickets(v,self.catalogo)
        self.assertEqual(n,1)
        self.assertEqual(f[0][1]["otros_tickets_paralelos"],2)
        self.assertEqual(metricas(v)["segundos_totales"],600)

    def test_periodos_invalidos(self):
        for ini,fin in [(date(2026,11,29),date(2026,11,30)),(date(2026,12,1),date(2026,11,30))]:
            with self.assertRaises(ValueError):
                d.vista_celda(self.s.vista(),9,ini,fin)

    def test_sin_coincidencias(self):
        v=d.vista_celda(self.s.vista(),12,date(2026,11,30),date(2026,11,30))
        self.assertEqual(d.pagina_tickets(v,self.catalogo),([],0))
        self.assertEqual(metricas(v)["segundos_totales"],0)

    def test_contrato_detalle_anterior_sin_contexto(self):
        raw=a.detalle(self.v,(9,"100-A"),self.evidencias)
        self.assertEqual(TicketsParallelDetailContextOut(**raw).model_dump(exclude_unset=True),
                         TicketsParallelDetailOut(**raw).model_dump())

if __name__=="__main__":
    unittest.main(verbosity=2)
