"""Prueba de los 12 endpoints reales con dependencias/servicios simulados."""
import unittest
from importlib import import_module
from unittest.mock import patch
from contextlib import ExitStack
from types import SimpleNamespace
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.services.resolutor_dashboard_service import construir_rendimiento_resolutores, construir_tickets_por_resolutor
from app.services.resolutor_horas_service import construir_rendimiento_horas

MODULOS = (
    "incident_consolidated", "requirement_consolidated", "task_consolidated",
    "change_consolidated", "incident_sla", "requirement_sla",
)
TICKETS = construir_rendimiento_resolutores([], pagina=1, tamano=5)
HORAS = construir_rendimiento_horas({"filas": [], "asignados": []}, None, 1, 5, catalogo=[])


class TestSwaggerResolutores(unittest.TestCase):
    def test_12_rutas_y_contrato(self):
        app = FastAPI()
        with ExitStack() as stack:
            for modulo in MODULOS:
                ctrl = import_module(f"app.controllers.{modulo}_controller")
                servicio = import_module(f"app.services.{modulo}_service")
                app.include_router(ctrl.router)
                app.dependency_overrides[ctrl.get_sqlserver_db] = lambda: None
                app.dependency_overrides[ctrl._obtener_filtros_dashboard] = lambda: SimpleNamespace(
                    desde=None, hasta=None, nombre_resolutor=None)
                def tabla(*a, **kw):
                    return HORAS if kw.get("metrica")=="horas" else TICKETS
                def top(*a, **kw):
                    if kw.get("metrica")=="horas":
                        return {k:v for k,v in HORAS.items() if k not in ("pagina","tamano","total_paginas")} | {"limite":5}
                    return construir_tickets_por_resolutor(TICKETS, 5)
                stack.enter_context(patch.object(servicio,"obtener_rendimiento_resolutores",side_effect=tabla))
                stack.enter_context(patch.object(servicio,"obtener_tickets_por_resolutor",side_effect=top))
            with TestClient(app) as client:
                docs = client.get("/openapi.json").json()
                for modulo in MODULOS:
                    for endpoint in ("rendimiento-resolutores","tickets-por-resolutor"):
                        path = "/" + modulo.replace("_","-") + "/" + endpoint
                        with self.subTest(path=path):
                            parametros = docs["paths"][path]["get"]["parameters"]
                            metrica = next(p for p in parametros if p["name"]=="metrica")
                            self.assertEqual(metrica["schema"]["default"], "tickets")
                            self.assertEqual(set(metrica["schema"]["enum"]), {"tickets","horas"})
                            legacy = client.get(path)
                            self.assertEqual(legacy.status_code, 200)
                            self.assertNotIn("metrica", legacy.json())
                            self.assertEqual(client.get(path+"?metrica=tickets").json(),legacy.json())
                            horas = client.get(path+"?metrica=horas")
                            self.assertEqual(horas.status_code, 200)
                            self.assertEqual(horas.json()["metrica"], "horas")
                            self.assertEqual(horas.json()["total_general_segundos"], 0)
                            self.assertEqual(client.get(path+"?metrica=no").status_code,422)


if __name__ == "__main__":
    unittest.main()
