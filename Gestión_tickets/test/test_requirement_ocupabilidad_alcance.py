"""Pruebas aisladas sobre las funciones reales. SQL y caché simulados."""
import ast
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
POSITIVA = "103855 LA POSITIVA PROY CLOUD GEST TI"
ESSALUD = "106010 ESSALUD PROY CL GEST SISTEMAS"
PAMS = ("todos", "con_pam", "sin_pam")
TIPOS = ["Checklist Diario", "Checklist Diario de BD", "Accesos", "Jobs",
         "Consultas", "Validacion", "Backup", "Restore"]


def cargar(path, funcs, const=(), extra=None):
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in funcs:
            node.decorator_list = []
            nodes.append(node)
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in const for t in node.targets):
            nodes.append(node)
    g = dict(extra or {})
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), g)
    assert all(f in g for f in funcs)
    return g


class Filtros(SimpleNamespace):
    def model_copy(self, update):
        return Filtros(**{**vars(self), **update})


def row(p, clase, pam, tipo, tickets, horas, mes=1, estado="candidatos"):
    return dict(proyecto=p, tipo_cliente=clase, tipo_pam=pam, tipo_vpn=None,
                tipo_motor=None, tipo=tipo, tipo_clave=tipo.lower(), anio=2026,
                mes=mes, tickets=tickets, horas=D(str(horas)), estado_textual=estado,
                tickets_originales=tickets if estado == "candidatos" else 100)


class AlcanceTest(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for p, clase, pam, factor in [(POSITIVA, "Excluido", "Con PAM", 1),
                                        (ESSALUD, "Admitido", "Sin PAM", 2),
                                        ("Sin alcance", "Sin Alcance", "Sin PAM", 1)]:
            for i, t in enumerate(TIPOS):
                # Backup/Restore tienen pocas aperturas pero mucha HH y se abren en febrero.
                self.rows.append(row(p, clase, pam, t, [80, 20, 60, 50, 40, 30, 2, 1][i],
                                      [10, 5, 20, 30, 40, 50, 100, 200][i]*factor,
                                      2 if i >= 6 else 1))
            # Auditoría excluida y una acción de un ticket previo: no incrementar tickets.
            self.rows.append(row(p, clase, pam, "No incluido", 0, 0, estado="revision"))
            self.rows.append(row(p, clase, pam, "Restore", 0, D("0.1234")*factor, 2))
        for pam in ("Con PAM", "Sin PAM"):
            for i in range(6):
                self.rows.append(row(f"{pam}/{i}", "Admitido", pam, "Backup", 1, 100+i*100))
        self.rows.append(row("Sin catalogo", None, None, "Backup", 1, 999))
        self.calls = []
        repo = SimpleNamespace(obtener_rango_ocupabilidad=lambda *_: ("2026-01-01","2026-03-31"),
                               obtener_datos_ocupabilidad=self.repo,
                               obtener_horas_torre_dba=lambda *_: D("10000"))
        self.g = cargar(ROOT/"app/services/requirement_consolidated_service.py",
            ("_ocup_decimal","_ocup_num","_ocup_ratio","_ocup_tipo_clave","_ocup_filtros_tipos",
             "_ocup_resolver_filtros_tipos","_ocup_base","_ocup_totales","_ocup_orden","_ocup_tipos_visibles",
             "obtener_volumen_mensual_tipos","obtener_horas_por_tipo","obtener_horas_clientes_tipos"),
            ("_OCUP_CERO","_OCUP_HORAS_FTE","_OCUP_SALARIO","_OCUP_TOP_TIPOS","_OCUP_CHECKLIST_NOMBRE",
             "_OCUP_CHECKLIST_ALIAS","_OCUP_CHECKLIST_CLAVES"),
            {"Decimal":D,"defaultdict":defaultdict,"Session":object,"RequirementConsolidatedDashboardFilters":object,
             "requirement_consolidated_repository":repo,"_periodos_grafico":lambda *_:["2026-01","2026-02","2026-03"]})

    def repo(self, db, f, desde, hasta, pam):
        self.calls.append((f.proyecto, list(f.tipo_requerimiento), pam))
        return [r for r in self.rows if (not f.proyecto or f.proyecto==r["proyecto"])
                and (not f.tipo_requerimiento or r["tipo"].casefold() in {t.casefold() for t in f.tipo_requerimiento})
                and (pam=="todos" or r["tipo_pam"]=={"con_pam":"Con PAM","sin_pam":"Sin PAM"}[pam])]

    def consultar(self, p=None, pam="todos", tipos=()):
        f=Filtros(proyecto=p,tipo_requerimiento=list(tipos))
        before=len(self.calls)
        v=self.g["obtener_volumen_mensual_tipos"](None,f,pam)
        h=self.g["obtener_horas_por_tipo"](None,f,pam)
        c=self.g["obtener_horas_clientes_tipos"](None,f,pam,5)
        self.assertEqual(len(self.calls)-before,3) # una consulta por endpoint
        self.assertEqual(f.tipo_requerimiento,list(tipos)) # no mutar filtros
        self.assertEqual(v["resumen"]["total_tickets"],h["total_tickets"])
        self.assertEqual(v["resumen"]["total_horas"],h["total_horas"])
        self.assertEqual(h["total_horas"],c["total_horas_categorias"])
        self.assertEqual(sum(x["tickets"] for x in v["totales_mensuales"]),h["total_tickets"])
        self.assertAlmostEqual(sum(x["horas"] for x in v["totales_mensuales"]),h["total_horas"],places=3)
        visibles={x["tipo_requerimiento"] for x in v["tipos"]}
        self.assertEqual(visibles,{x["tipo_requerimiento"] for x in h["items"]})
        self.assertEqual(visibles,set(c["tipos"][:len(visibles)]))
        if not tipos: self.assertLessEqual(len(visibles),5)
        else: self.assertEqual(len(c["tipos"]),len(visibles))
        r=c["resumen"]
        self.assertAlmostEqual(r["total_horas"],sum(x["total_horas"] for x in c["total_considerado"]),places=3)
        for x in c["items"]:
            self.assertAlmostEqual(x["total_horas"],sum(y["total_horas"] for y in x["tipos"]),places=3)
        self.assertAlmostEqual(r["promedio_horas_mes"],r["total_horas"]/3,places=4)
        self.assertAlmostEqual(r["fte"],r["total_horas"]/3/189,places=4)
        self.assertAlmostEqual(r["costo_anual"],r["total_horas"]/3/189*3500*12,places=2)
        self.assertEqual(h["total_horas_dba"],10000)
        return v,h,c

    def test_matriz_proyectos_y_pam(self):
        for p in (None,POSITIVA,ESSALUD):
            for pam in PAMS:
                with self.subTest(proyecto=p,pam=pam):
                    v,h,c=self.consultar(p,pam)
                    # independiente del Top: suma de todos los hechos elegibles V3 simulados
                    filas=self.repo(None,Filtros(proyecto=p,tipo_requerimiento=[]),None,None,pam)
                    self.assertEqual(h["total_tickets"],sum(x["tickets"] for x in filas))
                    self.assertAlmostEqual(h["total_horas"],float(sum(x["horas"] for x in filas)),places=4)
                    if p:
                        self.assertEqual(len(c["items"]),int(h["total_horas"]>0))
                        self.assertEqual(c["resumen"]["total_horas"],h["total_horas"])
                        if c["items"]:
                            self.assertEqual(c["items"][0]["tipo_cliente"],"Excluido" if p==POSITIVA else "Admitido")
                            self.assertIn("Otros tipos",c["tipos"])
                    else:
                        self.assertEqual(len(c["items"]),5)
                        self.assertTrue(all(i["tipo_cliente"]=="Admitido" for i in c["items"]))
                        self.assertEqual(c["items"],sorted(c["items"],key=lambda i:(-i["total_horas"],i["proyecto"].casefold())))
    def test_top5_y_residual_positiva(self):
        v,h,c=self.consultar(POSITIVA)
        self.assertEqual([x["tipo_requerimiento"] for x in v["tipos"]],
                         ["Checklist Diario","Accesos","Jobs","Consultas","Validacion"])
        self.assertEqual(h["total_tickets"],283)
        self.assertEqual(h["total_horas"],455.1234)
        self.assertEqual(v["resumen"]["mes_top_horas"]["periodo"],"2026-02")
        self.assertEqual(v["resumen"]["mes_top_horas"]["horas"],300.1234)
        self.assertEqual(c["total_considerado"][-1]["total_horas"],300.1234)
        self.assertEqual(h["promedio_tickets_mes"],94.3333)
        self.assertEqual(h["porcentaje_horas_dba"],4.5512)
        self.assertEqual(v["resumen"]["mes_top_tickets"]["tickets"],280)
        self.assertEqual(sum(t["total_tickets"] for t in v["tipos"]),280)
    def test_seleccion_explicita_alias_y_sin_tope(self):
        for pam in PAMS:
            for p in (None,POSITIVA,ESSALUD):
                with self.subTest(proyecto=p,pam=pam):
                    v,h,c=self.consultar(p,pam,TIPOS)
                    self.assertEqual(len(v["tipos"]),7)
                    self.assertNotIn("Otros tipos",c["tipos"])
                    self.assertEqual(h["total_horas"],sum(x["total_horas"] for x in v["tipos"]))
        for nombre in TIPOS[:2]:
            v,h,c=self.consultar(POSITIVA,"con_pam",[nombre])
            self.assertEqual(h["total_tickets"],100)
            self.assertEqual(h["total_horas"],15)
            self.assertEqual(c["tipos"],["Checklist Diario"])
            self.assertEqual(set(self.calls[-1][1]),set(TIPOS[:2]))
    def test_sin_alcance_sin_catalogo_y_pam_incompatible(self):
        self.assertEqual(self.consultar("Sin alcance","sin_pam")[2]["items"][0]["tipo_cliente"],"Sin Alcance")
        self.assertEqual(self.consultar("Sin catalogo")[2]["items"],[])
        v,h,c=self.consultar(POSITIVA,"sin_pam")
        self.assertEqual((h["total_tickets"],h["total_horas"],c["resumen"]["costo_anual"]),(0,0,0))
        self.assertEqual(v["tipos"],[])

    def test_top_mes_tickets_incluye_ocultos(self):
        # Un mes puede superar el máximo visible, gracias a tipos no visibles.
        self.rows = [row(POSITIVA,"Excluido","Con PAM",f"Tipo {i}",10,1,1 if i==0 else 2)
                     for i in range(5)]
        self.rows += [row(POSITIVA,"Excluido","Con PAM",f"Oculto {i}",9,1,1)
                      for i in range(6)]
        v,_,_=self.consultar(POSITIVA)
        self.assertEqual(v["resumen"]["mes_top_tickets"]["periodo"],"2026-01")
        self.assertEqual(v["resumen"]["mes_top_tickets"]["tickets"],64)


class IntegracionEstaticaTest(unittest.TestCase):
    def test_cache_versionada_en_tres_rutas(self):
        tree=ast.parse((ROOT/"app/controllers/requirement_consolidated_controller.py").read_text())
        versionadas=[]
        for node in tree.body:
            if isinstance(node,ast.FunctionDef) and any(isinstance(x,ast.Constant) and x.value=="version_alcance_tipos" for x in ast.walk(node)):
                versionadas.append(node.name)
        self.assertEqual(set(versionadas),{"obtener_volumen_mensual_tipos","obtener_horas_por_tipo","obtener_horas_clientes_tipos"})

    def test_cache_antigua_no_se_reutiliza(self):
        from typing import Literal
        cache = {}
        llamadas = []
        ops = ("obtener_volumen_mensual_tipos","obtener_horas_por_tipo","obtener_horas_clientes_tipos")
        def key(modulo, op, filtros, extra):
            return modulo, op, filtros.proyecto, tuple(sorted(extra.items()))
        def cached(db, modulo, op, filtros, extra, loader):
            k=key(modulo,op,filtros,extra)
            if k not in cache: cache[k]=loader()
            return cache[k]
        def nueva(*args):
            llamadas.append(args)
            return {"total":100}
        f=Filtros(proyecto=POSITIVA,tipo_requerimiento=[])
        g=cargar(ROOT/"app/controllers/requirement_consolidated_controller.py",ops,extra={
            "Session":object,"RequirementConsolidatedDashboardFilters":object,"Literal":Literal,
            "Query":lambda *a,**kw:None,"Depends":lambda *a,**kw:None,
            "_obtener_filtros_dashboard":None,"get_sqlserver_db":None,
            "_validar_filtros_ocupabilidad":lambda f:None,"cached_consolidated_read":cached,
            "requirement_consolidated_service":SimpleNamespace(**{op:nueva for op in ops})})
        for op in ops:
            extra={"filtro_pam":"todos"}
            args=("todos",f,None)
            if op==ops[-1]:
                extra.update(limite=5,version_criterio_cliente=2)
                args=("todos",5,f,None)
            old=key("requirement_ocupabilidad",op,f,extra)
            cache[old]={"total":0}
            self.assertEqual(g[op](*args),{"total":100})
            self.assertEqual(g[op](*args),{"total":100})
            self.assertEqual(cache[old],{"total":0})
        self.assertEqual(len(llamadas),3)

    def test_frontend_proyeccion_y_etiquetas(self):
        p=ROOT.parent/"fronted-tickets/src/app/components/pages/requirement-consolidated"
        ts=(p/"requirement-consolidated.ts").read_text()
        html=(p/"requirement-consolidated.html").read_text()
        self.assertIn("this.horasPorTipoVisible = this.proyectarHorasVisibles(datos)",ts)
        self.assertEqual(html.count("Total de categorías analizadas:"),3)
        self.assertIn('[datos]="horasPorTipoVisible"',html)
        self.assertIn('[datos]="ocupabilidadMensual"',html)
        self.assertIn('[proyectoSeleccionado]="proyectoSeleccionado"',html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
