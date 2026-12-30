"""Pruebas unitarias sin conexión SQL Server (datos sintéticos)."""
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch
from pydantic import BaseModel, TypeAdapter
from app.services.resolutor_horas_identity import Identidades, clave
from app.services import resolutor_horas_service as svc
from app.schemas.resolutor_dashboard_schema import (
    ResolverRendimientoHorasOut, ResolverRendimientoOut,
    ResolverTopHorasOut, ResolverTicketsPorResolutorOut,
)
from app.services.resolutor_dashboard_service import construir_rendimiento_resolutores


def fila(autor, seg, mes=5, nombres=None, apellidos=None):
    return {"nombre_resolutor": autor, "anio": 2026, "mes": mes,
            "segundos": Decimal(str(seg)) if seg is not None else None,
            "nombres": nombres, "apellidos": apellidos}


class TestIdentidad(unittest.TestCase):
    def test_espacio_tilde_invisible_orden(self):
        self.assertEqual(clave("López Pérez,\u200cJUÁN "), clave("Juan Lopez Perez"))
        self.assertNotEqual(clave("Juan Peña"), clave("Juan Pena"))
        self.assertNotEqual(clave("Juan Juan Pérez"), clave("Juan Pérez"))

    def test_no_aproxima_ni_omite_apellidos(self):
        self.assertNotEqual(clave("Juan Pérez Soto"), clave("Juan Pérez"))
        self.assertNotEqual(clave("Joanthan Pérez"), clave("Jonathan Pérez"))

    def test_catalogo_solo_evidencia(self):
        m = Identidades([fila("Juan Segundo Perez", 120)], ["Perez,Juan"], [
            {"usuario_id": 1, "nombre_catalogo": "Juan Perez", "estado": "I",
             "aliases_report_times": ["Juan Segundo Perez"]},
            {"usuario_id": 2, "nombre_catalogo": "Jefatura sin acciones", "estado": "A"},
        ])
        self.assertEqual(m.seleccionar_autor("Perez,Juan")[0], "Juan Segundo Perez")
        self.assertEqual([v["nombre_resolutor"] for v in m.opciones()], ["Juan Segundo Perez"])
        self.assertEqual(m.opciones()[0]["nombre_resolutor_asignado"], "Perez,Juan")

    def test_ambiguo_no_fusiona(self):
        m = Identidades([fila("Juan Perez", 1), fila("Juan Pérez", 2)], ["Perez,Juan"], [])
        self.assertEqual(m.seleccionar_autor("Perez,Juan")[1], "ambigua")
        self.assertEqual(m.seleccionar_autor("Juan Pérez"), ("Juan Pérez", "exacta", ["Juan Pérez"]))

    def test_ambiguedad_asignados_no_elige_arbitrario(self):
        m = Identidades([fila("Adrián Antonio Pérez", 120)],
                        ["Pérez,Adrian Antonio", "Pérez,Adrián Antonio"], [])
        self.assertEqual(m.opciones()[0]["estado_asignado"], "ambigua")
        self.assertIsNone(m.opciones()[0]["nombre_resolutor_asignado"])
        self.assertEqual(len(m.opciones()[0]["candidatos_asignados"]), 2)
        self.assertEqual(m.seleccionar_autor("Pérez,Adrian Antonio")[0], "Adrián Antonio Pérez")

    def test_componentes_conflictivos_no_traducen(self):
        m = Identidades([fila("Juan Perez", 1, nombres="Pedro", apellidos="Perez")],
                        ["Perez,Juan"], [])
        self.assertEqual(m.seleccionar_autor("Perez,Juan")[1], "ambigua")
        self.assertEqual(m.seleccionar_autor("Juan Perez")[1], "exacta")

    def test_autor_sin_asignacion_no_excluido(self):
        m = Identidades([fila("Especialista Externo", 600)], [], [])
        self.assertEqual(m.seleccionar_autor("Especialista Externo")[0], "Especialista Externo")
        self.assertEqual(m.opciones()[0]["estado_asignado"], "sin_correspondencia")

    def test_no_candidato_no_todos(self):
        m = Identidades([fila("Juan Pérez Soto", 1)], ["Pérez,Juan"], [])
        self.assertEqual(m.seleccionar_autor("Pérez,Juan"), (None, "sin_correspondencia", []))

    def test_catalogo_ids_conflictivos(self):
        personas = [{"usuario_id": i, "nombre_catalogo": "Juan Pérez"} for i in (1, 2)]
        m = Identidades([fila("Juan Perez", 1)], ["Pérez,Juan"], personas)
        self.assertEqual(m.seleccionar_autor("Pérez,Juan")[1], "ambigua")


class TestHoras(unittest.TestCase):
    def setUp(self):
        self.agregado = {
            "filas": [fila("Ana Pérez", 3600), fila("Ana Pérez", "0.25", 6),
                      fila("Bruno Soto", 7200), fila("Bruno Soto", 0, 6),
                      fila("Otra Torre", 1800), fila(None, 60)],
            "asignados": ["Pérez,Ana", "Soto,Bruno"],
        }

    def resultado(self, seleccionado=None, pagina=1, tamano=20):
        return svc.construir_rendimiento_horas(self.agregado, seleccionado, pagina, tamano, catalogo=[])

    def test_total_global_pagina_y_ranking(self):
        r = self.resultado(tamano=1)
        self.assertEqual(r["total_general_segundos"], 12660.25)
        self.assertEqual(r["resolutores"][0]["nombre_resolutor"], "Bruno Soto")
        self.assertEqual(r["total_resolutores"], 4)
        self.assertEqual(r["total_general"], 0)
        self.assertAlmostEqual(sum(i["segundos"] for i in r["totales_mensuales"]), 12660.25)
        p2 = self.resultado(pagina=2, tamano=1)
        self.assertEqual(p2["total_general_segundos"], r["total_general_segundos"])
        self.assertEqual(p2["resolutores"][0]["nombre_resolutor"], "Ana Pérez")

    def test_seleccion_solo_autor_con_opciones_completas(self):
        r = self.resultado("Pérez,Ana")
        self.assertEqual(r["total_general_segundos"], 3600.25)
        self.assertEqual(r["resolutor_horas"], "Ana Pérez")
        self.assertEqual(r["estado_resolutor"], "unica")
        self.assertEqual(len(r["opciones_resolutores"]), 4)
        self.assertEqual(len(r["resolutores"]), 1)
        self.assertIn("Otra Torre", r["opciones_resolutores"])

    def test_sin_correspondencia_vacio(self):
        r = self.resultado("No registrado")
        self.assertEqual(r["estado_resolutor"], "sin_correspondencia")
        self.assertEqual(r["total_general_segundos"], 0)
        self.assertEqual(r["resolutores"], [])
        self.assertEqual(len(r["identidades_resolutores"]), 4)

    def test_autor_nulo_incluido_sin_atribucion(self):
        r = self.resultado("Sin especificar")
        self.assertEqual(r["total_general_segundos"], 60)

    def test_pagina_fuera_rango(self):
        r = self.resultado(pagina=100, tamano=1)
        self.assertEqual(r["resolutores"], [])
        self.assertEqual(r["total_general_segundos"], 12660.25)

    def test_cero_meses_y_precision(self):
        r = self.resultado()
        por = {x["nombre_resolutor"]:x for x in r["resolutores"]}
        self.assertEqual(por["Otra Torre"]["mensual"][1]["segundos"], 0)
        self.assertEqual(por["Ana Pérez"]["total_segundos"], 3600.25)
        self.assertAlmostEqual(por["Ana Pérez"]["total_horas"], 3600.25/3600)

    def test_horas_y_tickets_modelos_distintos(self):
        union = TypeAdapter(ResolverRendimientoHorasOut | ResolverRendimientoOut)
        horas = union.validate_python(self.resultado())
        self.assertIsInstance(horas, ResolverRendimientoHorasOut)
        tickets = construir_rendimiento_resolutores([
            {"nombre_resolutor": "Pérez,Ana", "anio": 2026, "mes": 5, "tickets": 9}
        ])
        legacy = union.validate_python(tickets)
        self.assertIsInstance(legacy, ResolverRendimientoOut)
        self.assertEqual(legacy.model_dump(), tickets)
        self.assertNotIn("metrica", legacy.model_dump())

    def test_top_usa_totales_completos(self):
        with patch.object(svc, "obtener_rendimiento_horas", return_value=self.resultado(tamano=1)):
            r = svc.obtener_top_horas(None, "incident_consolidated", None, 1)
        out = TypeAdapter(ResolverTopHorasOut | ResolverTicketsPorResolutorOut).validate_python(r)
        self.assertIsInstance(out, ResolverTopHorasOut)
        self.assertEqual(out.limite, 1)
        self.assertEqual(out.total_general_segundos, 12660.25)

    def test_ambigua_no_devuelve_todos(self):
        self.agregado["filas"].append(fila("Ana Perez", 100))
        r = self.resultado("Pérez,Ana")
        self.assertEqual(r["estado_resolutor"], "ambigua")
        self.assertEqual(r["total_general_segundos"], 0)
        self.assertEqual(len(r["candidatos_resolutor"]), 2)

    def test_filtro_fecha_invertido(self):
        from datetime import date
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as ctx:
            svc.validar_filtros_horas(SimpleNamespace(desde=date(2026,5,2),hasta=date(2026,5,1),nombre_resolutor=None))
        self.assertEqual(ctx.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
