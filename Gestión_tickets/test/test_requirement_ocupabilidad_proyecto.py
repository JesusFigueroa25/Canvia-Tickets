"""Regresión aislada: ejecuta las funciones Python reales desde el código fuente.

No importa la aplicación completa (SQLAlchemy, ETL, entorno SQL Server, etc.).
La base SQL y la caché se simulan. No consulta ni escribe datos reales.
Ejecutar desde Gestión_tickets:
    py -m unittest test.test_requirement_ocupabilidad_proyecto -v
"""
import ast
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
SERVICE = ROOT / "app/services/requirement_consolidated_service.py"
CONTROLLER = ROOT / "app/controllers/requirement_consolidated_controller.py"
FRONT = ROOT.parent / "fronted-tickets/src/app/components"
POSITIVA = "103855 LA POSITIVA PROY CLOUD GEST TI"
ESSALUD = "106010 ESSALUD PROY CL GEST SISTEMAS"
TOPS = ("todos", "con_pam", "sin_pam")
CATEGORIAS = ("Checklist Diario", "Checklist Diario de BD", "Alta Baja Accesos de Usuarios en BD",
              "Monitoreo de Jobs", "Consulta de Usuario en BD", "Validacion de Servicios BD")
D = Decimal


def cargar_funciones(path, funciones, constantes=(), namespace=None):
    """Ejecutar los nodos originales, sin inicializar imports ni rutas externas."""
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in funciones:
            node.decorator_list = []
            nodes.append(node)
        elif isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id in constantes for t in node.targets
        ):
            nodes.append(node)
    found = {node.name for node in nodes if isinstance(node, ast.FunctionDef)}
    if found != set(funciones):
        raise AssertionError(f"Funciones no encontradas en {path}: {set(funciones) - found}")
    mod = ast.Module(body=nodes, type_ignores=[])
    g = dict(namespace or {})
    exec(compile(mod, str(path), "exec"), g)
    return g


def fila(proyecto, cliente, pam, horas, tipo="Checklist Diario", tickets=1, mes=1):
    return dict(proyecto=proyecto, tipo_cliente=cliente, tipo_pam=pam,
                tipo_vpn=None, tipo_motor=None, tipo=tipo, tipo_clave=tipo.lower(),
                horas=D(str(horas)), tickets=tickets, anio=2026, mes=mes,
                estado_textual="candidatos", tickets_originales=tickets)


def datos_sinteticos():
    # La Positiva: importes agregados de la captura, distribuidos artificialmente.
    # ESSALUD y los demás importes son fixtures, NO datos reales ni resultados SQL.
    datos = [
        fila(POSITIVA, "Excluido", "Con PAM", "1000", CATEGORIAS[0], 500),
        fila(POSITIVA, "Excluido", "Con PAM", "414.24", CATEGORIAS[1], 241, 2),
        fila(POSITIVA, "Excluido", "Con PAM", "1332.03", CATEGORIAS[2], 695),
        fila(POSITIVA, "Excluido", "Con PAM", "471.49", CATEGORIAS[3], 240),
        fila(POSITIVA, "Excluido", "Con PAM", "299.25", CATEGORIAS[4], 173),
        fila(POSITIVA, "Excluido", "Con PAM", "56.82", CATEGORIAS[5], 33),
        fila(ESSALUD, "Admitido", "Sin PAM", "90", CATEGORIAS[0]),
        fila(ESSALUD, "Admitido", "Sin PAM", "20", CATEGORIAS[1], mes=2),
        fila("SIN ALCANCE", "Sin Alcance", "Sin PAM", "500"),
        fila("SIN CATALOGO", None, None, "800"),
        fila("SIN HORAS", "Admitido", "Con PAM", "0"),
    ]
    # Seis admitidos con horas por cada PAM, para que el Top 5 sea real.
    for pam in ("Con PAM", "Sin PAM"):
        for i in range(1, 7):
            datos.append(fila(f"{pam} / {i}", "Admitido", pam, 100 * i))
    return datos


def filtro(proyecto=None, tipos=()):
    return SimpleNamespace(proyecto=proyecto, tipo_requerimiento=list(tipos))


class OcupabilidadProyectoTest(unittest.TestCase):
    def setUp(self):
        self.filas = datos_sinteticos()
        self.g = cargar_funciones(
            SERVICE,
            ("_ocup_decimal", "_ocup_num", "_ocup_ratio", "_ocup_tipo_clave",
             "_ocup_totales", "_ocup_orden", "_ocup_tipos_visibles", "obtener_horas_clientes_tipos",
             "obtener_volumen_mensual_tipos", "obtener_horas_por_tipo"),
            ("_OCUP_CERO", "_OCUP_HORAS_FTE", "_OCUP_SALARIO", "_OCUP_TOP_TIPOS",
             "_OCUP_CHECKLIST_NOMBRE", "_OCUP_CHECKLIST_ALIAS", "_OCUP_CHECKLIST_CLAVES"),
            {"Decimal": D, "defaultdict": defaultdict, "Session": object,
             "RequirementConsolidatedDashboardFilters": object},
        )
        self.g["_ocup_base"] = self.base
        self.g["requirement_consolidated_repository"] = SimpleNamespace(
            obtener_horas_torre_dba=lambda *_: D("52990.84")
        )

    def base(self, db, filtros, pam):
        # Mock del filtro de proyecto/PAM/categoría que aplica el repositorio real.
        alias = self.g["_ocup_tipo_clave"]
        tipos = {alias(t) for t in filtros.tipo_requerimiento}
        proyecto = (filtros.proyecto or "").strip()
        filas = [
            f for f in self.filas
            if (not proyecto or f["proyecto"].casefold() == proyecto.casefold())
            and (pam == "todos" or f["tipo_pam"] == {"con_pam": "Con PAM", "sin_pam": "Sin PAM"}[pam])
            and (not tipos or alias(f["tipo_clave"]) in tipos)
        ]
        nombres = {alias(t): "Checklist Diario" if alias(t) == "checklist diario" else t
                   for t in CATEGORIAS if not tipos or alias(t) in tipos}
        return dict(meses=11, periodos=[f"2026-{i:02d}" for i in range(1, 12)],
                    fecha_desde="2026-01-01", fecha_hasta="2026-11-30"), filas, nombres

    def consultar(self, proyecto, pam, tipos=(), limite=5):
        f = filtro(proyecto, tipos)
        c = self.g["obtener_horas_clientes_tipos"](None, f, pam, limite)
        h = self.g["obtener_horas_por_tipo"](None, f, pam)
        v = self.g["obtener_volumen_mensual_tipos"](None, f, pam)
        self.assertEqual(c["total_horas_categorias"], h["total_horas"])
        self.assertEqual(v["resumen"]["total_horas"], h["total_horas"])
        self.assertEqual(v["resumen"]["total_tickets"], h["total_tickets"])
        self.assertEqual(c["filtro_pam"], pam)
        self.assertEqual(c["total_proyectos_mostrados"], len(c["items"]))
        self.assertAlmostEqual(sum(i["total_horas"] for i in c["items"]),
                               c["resumen"]["total_horas"], places=4)
        self.assertAlmostEqual(sum(i["total_horas"] for i in c["total_considerado"]),
                               c["resumen"]["total_horas"], places=4)
        return c, h, v

    def individual(self, proyecto, pam, clase, horas, pam_catalogo):
        c, h, v = self.consultar(proyecto, pam)
        r = c["resumen"]
        self.assertEqual(r["total_horas"], horas)
        self.assertEqual(h["total_horas"], horas)
        if horas:
            self.assertEqual((c["total_proyectos_elegibles"], len(c["items"])), (1, 1))
            self.assertEqual(c["items"][0]["proyecto"], proyecto)
            self.assertEqual(c["items"][0]["tipo_cliente"], clase)
            self.assertEqual(c["items"][0]["tipo_pam"], pam_catalogo)
            self.assertEqual(r["porcentaje_cobertura"], 100)
            self.assertEqual(c["items"][0]["porcentaje_bloque"], 100)
            self.assertEqual(r["porcentaje_horas_pam"], 100 if pam_catalogo == "Con PAM" else 0)
            self.assertAlmostEqual(r["promedio_horas_mes"], horas / 11, places=4)
            self.assertAlmostEqual(r["fte"], horas / 11 / 189, places=4)
            self.assertEqual(r["costo_anual"], round(horas / 11 / 189 * 3500 * 12, 2))
        else:
            self.assertEqual(c["items"], [])
            self.assertEqual(c["total_proyectos_elegibles"], 0)
            self.assertEqual(r["costo_anual"], 0)
            self.assertEqual(r["fte"], 0)
            self.assertEqual(r["promedio_horas_mes"], 0)
            self.assertEqual(r["porcentaje_cobertura"], 0)
        return c, h, v

    def test_positiva_todos(self):
        c, h, v = self.individual(POSITIVA, "todos", "Excluido", 3573.83, "Con PAM")
        self.assertEqual(v["resumen"]["total_tickets"], 1882)
        self.assertEqual(c["resumen"]["promedio_horas_mes"], 324.8936)
        self.assertEqual(c["resumen"]["fte"], 1.719)
        self.assertEqual(c["resumen"]["costo_anual"], 72198.59)

    def test_positiva_con_pam(self):
        self.individual(POSITIVA, "con_pam", "Excluido", 3573.83, "Con PAM")

    def test_positiva_sin_pam(self):
        self.individual(POSITIVA, "sin_pam", "Excluido", 0, "Con PAM")

    def test_essalud_todos(self):
        self.individual(ESSALUD, "todos", "Admitido", 110, "Sin PAM")

    def test_essalud_con_pam(self):
        self.individual(ESSALUD, "con_pam", "Admitido", 0, "Sin PAM")

    def test_essalud_sin_pam(self):
        self.individual(ESSALUD, "sin_pam", "Admitido", 110, "Sin PAM")

    def general(self, pam, esperados, horas):
        c, _, _ = self.consultar(None, pam)
        self.assertEqual(c["total_proyectos_elegibles"], esperados)
        self.assertEqual(len(c["items"]), 5)
        self.assertEqual(c["resumen"]["total_horas"], horas)
        self.assertTrue(all(i["tipo_cliente"] == "Admitido" for i in c["items"]))
        self.assertEqual([i["total_horas"] for i in c["items"]],
                         sorted((i["total_horas"] for i in c["items"]), reverse=True))
        self.assertNotIn(POSITIVA, [i["proyecto"] for i in c["items"]])
        self.assertNotIn(ESSALUD, [i["proyecto"] for i in c["items"]])
        if pam != "todos":
            self.assertTrue(all(i["tipo_pam"] == {"con_pam": "Con PAM", "sin_pam": "Sin PAM"}[pam]
                                for i in c["items"]))

    def test_general_todos(self):
        self.general("todos", 13, 2600)

    def test_general_con_pam(self):
        self.general("con_pam", 6, 2000)

    def test_general_sin_pam(self):
        self.general("sin_pam", 7, 2000)

    def test_sin_alcance_y_sin_catalogo(self):
        self.individual("SIN ALCANCE", "sin_pam", "Sin Alcance", 500, "Sin PAM")
        c, h, _ = self.consultar("SIN CATALOGO", "todos")
        self.assertEqual(c["items"], [])
        self.assertEqual(c["resumen"]["total_horas"], 0)
        self.assertEqual(h["total_horas"], 800)

    def test_categorias_y_alias_checklist(self):
        for alias in CATEGORIAS[:2]:
            with self.subTest(alias=alias):
                c, _, _ = self.consultar(POSITIVA, "con_pam", (alias,))
                self.assertEqual(c["tipos"], ["Checklist Diario"])
                self.assertEqual(c["resumen"]["total_horas"], 1414.24)
        c, _, _ = self.consultar(POSITIVA, "todos", (CATEGORIAS[5],))
        self.assertEqual(c["resumen"]["total_horas"], 56.82)

    def test_sin_horas_inexistente_y_filtro_blanco(self):
        self.individual("SIN HORAS", "todos", "Admitido", 0, "Con PAM")
        self.individual("NO EXISTE", "todos", "", 0, "")
        self.assertEqual(self.consultar("   ", "todos"), self.consultar(None, "todos"))


class CacheYFrontendTest(unittest.TestCase):
    def test_cache_versionada_tres_endpoints(self):
        # Simulación de la caché a partir de sus argumentos públicos.
        # NO ejecuta la implementación real de consolidated_dashboard_cache.
        storage = {}
        llamadas = []

        def key(modulo, operacion, filtros, extra):
            return modulo, operacion, filtros.proyecto, tuple(sorted(extra.items()))

        def cache(db, modulo, operacion, filtros, extra, loader):
            k = key(modulo, operacion, filtros, extra)
            if k not in storage:
                storage[k] = loader()
            return storage[k]

        def cargar(*args):
            llamadas.append(args)
            return {"resumen": {"total_horas": 3573.83}}

        g = cargar_funciones(
            CONTROLLER,
            ("obtener_horas_clientes_tipos", "obtener_horas_por_tipo", "obtener_volumen_mensual_tipos"),
            namespace={"Session": object, "RequirementConsolidatedDashboardFilters": object,
                       "Literal": __import__("typing").Literal,
                       "Query": lambda *a, **kw: None, "Depends": lambda *a, **kw: None,
                       "_obtener_filtros_dashboard": None, "get_sqlserver_db": None,
                       "_validar_filtros_ocupabilidad": lambda f: None,
                       "cached_consolidated_read": cache,
                       "requirement_consolidated_service": SimpleNamespace(
                           obtener_horas_clientes_tipos=cargar, obtener_horas_por_tipo=cargar,
                           obtener_volumen_mensual_tipos=cargar)},
        )
        f = filtro(POSITIVA)
        modulo = "requirement_ocupabilidad"
        operacion = "obtener_horas_clientes_tipos"
        old = key(modulo, operacion, f, {"filtro_pam": "todos", "limite": 5, "version_criterio_cliente": 2})
        storage[old] = {"resumen": {"total_horas": 0}}
        # Las tres rutas cambian de alcance; ninguna reutiliza cifras restringidas.
        for nombre in ("obtener_horas_por_tipo", "obtener_volumen_mensual_tipos"):
            k = key(modulo, nombre, f, {"filtro_pam": "todos"})
            storage[k] = {"sin_cambios": nombre}
            self.assertEqual(g[nombre]("todos", f, None)["resumen"]["total_horas"], 3573.83)

        primera = g[operacion]("todos", 5, f, None)
        self.assertEqual(primera["resumen"]["total_horas"], 3573.83)
        self.assertEqual(g[operacion]("todos", 5, f, None), primera)
        self.assertEqual(len(llamadas), 3)
        self.assertEqual(storage[old]["resumen"]["total_horas"], 0)
        self.assertIn(key(modulo, operacion, f, {"filtro_pam": "todos", "limite": 5,
                                                 "version_criterio_cliente": 2, "version_alcance_tipos": 1}), storage)
        g[operacion]("con_pam", 5, f, None)
        g[operacion]("todos", 5, filtro(ESSALUD), None)
        g[operacion]("todos", 3, f, None)
        self.assertEqual(len(llamadas), 6)

    def test_frontend_bindings_y_tabla_horizontal(self):
        parent = (FRONT / "pages/requirement-consolidated/requirement-consolidated.html").read_text(encoding="utf-8")
        child = FRONT / "charts/Consolidated/Category/requirement-client-hours-table"
        ts = (child / "requirement-client-hours-table.ts").read_text(encoding="utf-8")
        html = (child / "requirement-client-hours-table.html").read_text(encoding="utf-8")
        self.assertIn('[proyectoSeleccionado]="proyectoSeleccionado"', parent)
        self.assertIn('@Input() proyectoSeleccionado: string | null = null', ts)
        self.assertIn("get modoIndividual(): boolean", ts)
        self.assertIn("Análisis individual:", parent)
        self.assertIn("Análisis individual:", html)
        self.assertIn("Top 5 de proyectos admitidos", html)
        self.assertIn("item.tipo_cliente", html)
        self.assertIn('*ngFor="let item of d.items"', html)
        self.assertEqual(html.count('*ngFor="let tipo of d.tipos"'), 3)
        self.assertIn("No hay horas consideradas para el proyecto seleccionado", html)
        self.assertIn("[class.pam-row]", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
