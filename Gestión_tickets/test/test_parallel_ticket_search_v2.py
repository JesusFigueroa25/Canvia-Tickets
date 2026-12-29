"""Contrato HTTP y regresión del filtro de Ticket ID, sin consultas a SQL Server."""
from datetime import date, datetime
from pathlib import Path
from types import MappingProxyType
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.controllers import tickets_manual_updates_controller as controller
from app.services import tickets_manual_updates_service as service
from app.services import tickets_parallel_api_adapter as adapter
from app.services.tickets_parallel_catalog import CatalogoVigentes, IdentidadResolutor
from app.services.tickets_parallel_engine import ownership_name_key
from app.services.tickets_parallel_temporal import construir_snapshot_temporal, INCIDENT, REQUEST, TASK

BASE = "/tickets-manual-updates"
URL = BASE + "/paralelos-tickets"
FILTROS = {"desde": "2026-11-01", "hasta": "2026-11-30",
           "grupo_resolutor": "BASE DE DATOS Y EBS", "todos_proyectos": "true"}


def accion(i, ticket, tipo, nombre, inicio="09:00:00", fin="10:00:00"):
    return {"Report_Time_ID": i, "Ticket_ID": ticket, "Ticket_type": tipo,
            "Nombre_Resolutor": nombre, "Grupo_Resolutor": FILTROS["grupo_resolutor"],
            "Action_Start_Date": datetime.fromisoformat("2026-11-15T" + inicio),
            "Action_End_Date": datetime.fromisoformat("2026-11-15T" + fin),
            "Proyecto": "P1", "Prioridad": "3-Medium", "Estado": "Closed",
            "Motivo": "Realizada", "Descripcion": f"Acción {i}"}


class BusquedaTicketHTTP(unittest.TestCase):
    def setUp(self):
        nombres = ("Ana Perez", "Luis Rey")
        identidades = {ownership_name_key(n): IdentidadResolutor(i, n)
                      for i, n in enumerate(nombres, 1)}
        self.catalogo = CatalogoVigentes(frozenset(identidades), 2, 2, 0, 1,
                                         "prueba", MappingProxyType(identidades))
        filas = [
            accion(1, "100-001", REQUEST, nombres[0]),
            accion(2, "300-002", INCIDENT, nombres[0], "09:20:00", "10:30:00"),
            accion(3, "500-003", TASK, nombres[0], "09:30:00", "09:45:00"),
            accion(4, "100-ABC", REQUEST, nombres[0], "09:40:00", "10:10:00"),
            accion(5, "100-ABC", REQUEST, nombres[1]),
            accion(6, "300-009", INCIDENT, nombres[1], "09:10:00", "09:55:00"),
            accion(7, "100-SOLO", REQUEST, nombres[0], "15:00:00", "16:00:00"),
        ]
        self.snapshot = construir_snapshot_temporal(filas, date(2026, 11, 1),
                                                    date(2026, 11, 30), self.catalogo)
        app = FastAPI()
        app.include_router(controller.router)
        app.dependency_overrides[controller.get_sqlserver_db] = lambda: object()
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        for nombre, valor in (
            ("cargar_catalogo_vigentes", self.catalogo),
            ("_snapshot", self.snapshot),
        ):
            p = patch.object(service, nombre, return_value=valor)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(service, "_cargar_evidencias", side_effect=lambda db, f, refs, cat:
                         {ident: {"Descripcion_Origen": a.descripcion} for ident, a in refs.items()})
        p.start()
        self.addCleanup(p.stop)

    def get(self, **args):
        r = self.client.get(URL, params={**FILTROS, **args})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_swagger_openapi_parametro(self):
        self.assertEqual(self.client.get("/docs").status_code, 200)
        spec = self.client.get("/openapi.json").json()
        params = spec["paths"][URL]["get"]["parameters"]
        parametro = next(p for p in params if p["name"] == "ticket_busqueda")
        self.assertFalse(parametro["required"])
        esquema = parametro["schema"]
        variantes = esquema.get("anyOf", [esquema])
        self.assertTrue(any(v.get("maxLength") == 20 for v in variantes), esquema)
        self.assertNotIn("ticket_busqueda", [p["name"] for p in
                         spec["paths"][BASE + "/kpis"]["get"]["parameters"]])
        r = self.client.get(URL, params={**FILTROS, "ticket_busqueda": "X" * 21})
        self.assertEqual(r.status_code, 422)

    def test_fuera_de_primera_pagina_y_limpiar(self):
        original = self.get(tamano=100)
        primera = self.get(tamano=1)
        self.assertEqual(original["total"], 6)
        candidato = next(f for f in reversed(original["items"])
                         if f["ticket_id"] != primera["items"][0]["ticket_id"])
        resultado = self.get(ticket_busqueda=candidato["ticket_id"], tamano=1)
        esperados = [f for f in original["items"] if f["ticket_id"] == candidato["ticket_id"]]
        self.assertEqual(resultado["total"], len(esperados))
        self.assertEqual(resultado["items"], esperados[:1])
        self.assertEqual(self.get(ticket_busqueda="", tamano=1), primera)
        self.assertEqual(self.get(ticket_busqueda="   ", tamano=1), primera)

    def test_parcial_total_y_paginacion(self):
        todas = self.get(tamano=100)
        esperadas = [f for f in todas["items"] if "100-" in f["ticket_id"]]
        self.assertGreater(len(esperadas), 1)
        for i, fila in enumerate(esperadas, 1):
            r = self.get(ticket_busqueda="100-", pagina=i, tamano=1)
            self.assertEqual(r["items"], [fila])
            self.assertEqual(r["total"], len(esperadas))
            self.assertEqual(r["pagina"], i)
        self.assertEqual(self.get(ticket_busqueda="100-", pagina=99, tamano=1)["total"], len(esperadas))

    def test_filtros_combinados_y_misma_atencion(self):
        original = self.get(tamano=100)
        r = self.get(ticket_busqueda="  abc  ", tipo_ticket_local=REQUEST, resolutor_busqueda="Ana")
        esperado = [f for f in original["items"]
                    if f["ticket_id"] == "100-ABC" and f["resolutor"] == "Ana Perez"]
        self.assertEqual(r["total"], 1)
        # Compara la fila completa: duraciones únicas, pares, máximo y metadatos.
        self.assertEqual(r["items"], esperado)
        self.assertGreater(r["items"][0]["otros_tickets_paralelos"], 0)
        self.assertEqual(self.get(ticket_busqueda="ABC")["total"], 2)
        self.assertEqual(self.get(ticket_busqueda="ABC", tipo_ticket_local=INCIDENT)["total"], 0)
        self.assertEqual(self.get(ticket_busqueda="ABC", resolutor_busqueda="Luis")["total"], 1)

    def test_sin_resultados_y_no_incluye_ticket_sin_cruces(self):
        for q in ("INEXISTENTE", "100-SOLO", "%"):
            r = self.get(ticket_busqueda=q)
            self.assertEqual((r["items"], r["total"]), ([], 0))

    def test_inmutabilidad_indicadores_y_filtro_global(self):
        def kpis():
            r = self.client.get(BASE + "/kpis", params=FILTROS)
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()
        antes = kpis()
        vista = adapter.vista_filtrada(self.snapshot, service.TicketsParallelFilters(**FILTROS))
        cruces = self.snapshot.cruces
        self.get(ticket_busqueda="ABC")
        self.assertEqual(antes, kpis())
        self.assertEqual(cruces, self.snapshot.cruces)
        self.assertEqual(antes["segundos_totales"], vista.metricas().segundos_totales)
        # El filtro global de tipo y el local mantienen sus semánticas distintas.
        sin_tareas = self.get(incluir_tareas="false", tamano=100)
        self.assertNotIn("500-003", [x["ticket_id"] for x in sin_tareas["items"]])
        self.assertEqual(self.get(incluir_tareas="false", ticket_busqueda="500-003")["total"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
