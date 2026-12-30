"""Validación HTTP de solo lectura para los tres endpoints de ocupabilidad.

Ejecutar con el backend iniciado, desde Gestión_tickets:
    py test/validar_ocupabilidad_proyecto_http.py --desde 2026-01-01 --hasta 2026-11-30

Pueden repetirse --tipo para reproducir las categorías explícitas de la UI.
Sin --tipo valida Top 5 visual y totales globales; con --tipo comprueba
que la selección se aplica a todo el cálculo.
"""
import argparse
from datetime import date
from decimal import Decimal
import json
import os
import sys
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

POSITIVA = "103855 LA POSITIVA PROY CLOUD GEST TI"
ESSALUD = "106010 ESSALUD PROY CL GEST SISTEMAS"
MODOS_PAM = ("todos", "con_pam", "sin_pam")
D = Decimal


def decimal(v):
    return D(str(v))


def comprobar(condicion, mensaje):
    if not condicion:
        raise AssertionError(mensaje)


def cerca(a, b, tolerancia="0.0002", mensaje="Valores no coinciden"):
    if abs(decimal(a) - decimal(b)) > D(tolerancia):
        raise AssertionError(f"{mensaje}: {a} != {b}")


def sin_horas(c):
    comprobar(not c["items"] and c["total_proyectos_elegibles"] == 0,
              "Debe estar vacío para un PAM incompatible")
    for k in ("total_horas", "promedio_horas_mes", "fte", "costo_anual",
              "porcentaje_cobertura", "promedio_horas_pam_mes", "porcentaje_horas_pam"):
        cerca(c["resumen"][k], 0, mensaje=f"{k} debe ser 0")


def leer(base, endpoint, query, timeout):
    url = f"{base.rstrip('/')}/{endpoint}?{urlencode(query)}"
    headers = {"Accept": "application/json"}
    token = os.getenv("CANVIA_API_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    t0 = perf_counter()
    try:
        with urlopen(Request(url, headers=headers), timeout=timeout) as response:
            datos = json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"{endpoint}: HTTP {exc.code}") from exc
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"{endpoint}: no se pudo conectar o se agotó el tiempo: {exc}") from exc
    print(f"    GET {endpoint}: {perf_counter() - t0:.2f}s", flush=True)
    return datos


def validar_comun(v, h, c, pam, tipos=()):
    rv, rc = v["resumen"], c["resumen"]
    comprobar(c["filtro_pam"] == pam, "El endpoint de clientes devolvió otro PAM")
    comprobar(rv["total_tickets"] == h["total_tickets"], "Tickets distintos entre endpoints")
    cerca(rv["total_horas"], h["total_horas"], mensaje="Horas volumen vs horas-por-tipo")
    cerca(h["total_horas"], c["total_horas_categorias"], mensaje="Horas por tipo vs categorías de clientes")
    comprobar(v["periodos"] == h["periodos"] == c["periodos"], "Períodos diferentes")
    comprobar(v["meses"] == h["meses"] == c["meses"], "Distinto denominador mensual")
    visibles = [x["tipo_requerimiento"] for x in v["tipos"]]
    comprobar(set(visibles) == {x["tipo_requerimiento"] for x in h["items"]},
              "Categorías visibles diferentes entre volumen y horas")
    comprobar(visibles == c["tipos"][:len(visibles)], "Categorías visibles diferentes en clientes")
    comprobar(len(c["tipos"]) in (len(visibles), len(visibles) + 1), "Columna residual incorrecta")
    if len(c["tipos"]) > len(visibles):
        comprobar(c["tipos"][-1].startswith("Otros tipos"), "Falta Otros tipos")
    tickets_visibles = sum(x["total_tickets"] for x in v["tipos"])
    horas_visibles = sum(decimal(x["total_horas"]) for x in v["tipos"])
    comprobar(tickets_visibles <= rv["total_tickets"], "Tickets visibles superan total analizado")
    comprobar(horas_visibles <= decimal(rv["total_horas"]) + D("0.001"),
              "Horas visibles superan total analizado")
    comprobar(sum(x["tickets"] for x in v["totales_mensuales"]) == rv["total_tickets"],
              "Totales mensuales no concilian con KPI global")
    cerca(sum(decimal(x["horas"]) for x in v["totales_mensuales"]),rv["total_horas"],
          str(D("0.0001")*(len(v["totales_mensuales"])+1)), "Horas mensuales globales")
    if tipos:
        comprobar(len(c["tipos"]) == len(visibles), "No debe haber residual con selección explícita")
        comprobar(tickets_visibles == rv["total_tickets"], "Selección explícita no concilia tickets")
        cerca(horas_visibles,rv["total_horas"],str(D("0.0001")*(len(visibles)+1)), "Selección explícita no concilia HH")
    else:
        comprobar(len(visibles)<=5, "Top visual supera 5")
        comprobar(all(v["tipos"][i]["total_tickets"]>=v["tipos"][i+1]["total_tickets"]
                      for i in range(len(visibles)-1)), "Top visual sin ordenar por tickets")
        if tickets_visibles < rv["total_tickets"] or horas_visibles + D("0.001") < decimal(rv["total_horas"]):
            comprobar(len(c["tipos"]) == len(visibles)+1, "Falta columna residual")
    items = c["items"]
    comprobar(len(items) == c["total_proyectos_mostrados"], "Cantidad de filas inconsistente")
    comprobar(c["total_proyectos_mostrados"] <= c["total_proyectos_elegibles"],
              "Más proyectos mostrados que elegibles")
    comprobar(len({x["proyecto"] for x in items}) == len(items), "Proyectos duplicados")
    cerca(sum(decimal(x["total_horas"]) for x in items), rc["total_horas"],
          str(D("0.0001") * (len(items) + 1)), "Suma de horas por proyecto")
    cerca(sum(decimal(x["total_horas"]) for x in c["total_considerado"]), rc["total_horas"],
          str(D("0.0001") * (len(c["total_considerado"]) + 1)), "Suma de categorías consideradas")
    for item in items:
        comprobar({x["tipo_requerimiento"] for x in item["tipos"]} == set(c["tipos"]),
                  "Columnas de las categorías incompletas")
        cerca(sum(decimal(x["total_horas"]) for x in item["tipos"]), item["total_horas"],
              str(D("0.0001")*(len(item["tipos"])+1)), "Conciliación columnas por cliente")
        if pam != "todos":
            comprobar(item["tipo_pam"] == {"con_pam": "Con PAM", "sin_pam": "Sin PAM"}[pam],
                      "Fila incompatible con el filtro PAM")
    total = decimal(rc["total_horas"])
    total_cat = decimal(c["total_horas_categorias"])
    meses, horas_fte = c["meses"], rc["horas_por_fte"]
    promedio = total / meses if meses else D(0)
    fte = promedio / horas_fte if horas_fte else D(0)
    cerca(rc["promedio_horas_mes"], promedio, mensaje="Fórmula HH/mes")
    cerca(rc["fte"], fte, mensaje="Fórmula FTE")
    # Redondeo del servicio: el costo se calcula ANTES de redondear FTE.
    cerca(rc["costo_anual"], fte * decimal(rc["salario_mensual"]) * 12,
          "0.02", "Fórmula costo anual")
    cerca(rc["porcentaje_cobertura"], total * 100 / total_cat if total_cat else 0,
          "0.05", "Cobertura")
    comprobar(total <= decimal(c["total_horas_elegibles"]) + D("0.0002"),
              "El bloque supera las horas elegibles")


def validar_individual(v, c, proyecto, clase, pam_catalogo, pam):
    if pam not in ("todos", pam_catalogo):
        comprobar(v["resumen"]["total_tickets"] == 0, "Tickets con PAM incompatible")
        cerca(v["resumen"]["total_horas"], 0, mensaje="Horas con PAM incompatible")
        sin_horas(c)
        return
    horas = decimal(v["resumen"]["total_horas"])
    cerca(c["resumen"]["total_horas"], horas, mensaje="Las horas individuales deben cubrir todo el proyecto")
    if horas > 0:
        comprobar(len(c["items"]) == 1 and c["total_proyectos_elegibles"] == 1,
                  "Debe existir exactamente una fila elegible individual")
        item = c["items"][0]
        comprobar(item["proyecto"] == proyecto, "Proyecto distinto del seleccionado")
        comprobar(item["tipo_cliente"] == clase, "Se alteró la clasificación esperada del catálogo")
        comprobar(item["tipo_pam"] == {"con_pam": "Con PAM", "sin_pam": "Sin PAM"}[pam_catalogo],
                  "El PAM no coincide con el catálogo esperado")
        cerca(item["porcentaje_bloque"], 100, mensaje="El único proyecto debe representar el 100%")
        cerca(c["resumen"]["porcentaje_cobertura"], 100, mensaje="Cobertura individual")
    else:
        sin_horas(c)
        comprobar(False, "El proyecto no tiene horas en el rango y PAM compatible: "
                         "elige un período con actividad para probar la corrección")


def validar_general(c):
    items = c["items"]
    comprobar(len(items) == min(5, c["total_proyectos_elegibles"]), "No se respetó el Top 5")
    comprobar(all(x["tipo_cliente"] == "Admitido" for x in items), "El ranking contiene un cliente no admitido")
    comprobar(all(x["proyecto"] != POSITIVA for x in items), "La Positiva no debe aparecer en el ranking general")
    comprobar(all(items[i]["total_horas"] >= items[i + 1]["total_horas"]
                  for i in range(len(items) - 1)), "Ranking no ordenado por horas")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", default="http://localhost:8080/requirement-consolidated")
    p.add_argument("--desde", type=date.fromisoformat, default=date(2026, 1, 1))
    p.add_argument("--hasta", type=date.fromisoformat, default=date(2026, 11, 30))
    p.add_argument("--grupo", default="BASE DE DATOS Y EBS")
    p.add_argument("--tipo", action="append", default=[], help="Categoría explícita; repetir por cada tipo")
    p.add_argument("--caso", choices=("positiva", "essalud", "general", "todos"), default="todos")
    p.add_argument("--essalud-pam", choices=("con_pam", "sin_pam"), default="sin_pam",
                   help="Verificar contra el catálogo actual antes de ejecutar")
    p.add_argument("--timeout", type=int, default=120)
    args = p.parse_args()
    if args.hasta < args.desde:
        p.error("La fecha hasta debe ser >= desde")

    casos = [
        ("positiva", POSITIVA, "Excluido", "con_pam"),
        ("essalud", ESSALUD, "Admitido", args.essalud_pam),
        ("general", None, None, None),
    ]
    errores, ok = [], 0
    for nombre, proyecto, clase, pam_catalogo in casos:
        if args.caso not in ("todos", nombre):
            continue
        for pam in MODOS_PAM:
            print(f"\n[{nombre.upper()} / {pam}] {args.desde} a {args.hasta}", flush=True)
            q = [("desde", str(args.desde)), ("hasta", str(args.hasta)),
                 ("grupo_resolutor", args.grupo), ("filtro_pam", pam)]
            if proyecto:
                q.append(("proyecto", proyecto))
            q.extend(("tipo_requerimiento", t) for t in args.tipo)
            try:
                v = leer(args.base, "volumen-mensual-tipos", q, args.timeout)
                h = leer(args.base, "horas-por-tipo", q, args.timeout)
                cq = q + [("limite", 5)]
                c = leer(args.base, "horas-clientes-tipos", cq, args.timeout)
                validar_comun(v, h, c, pam, args.tipo)
                if proyecto:
                    validar_individual(v, c, proyecto, clase, pam_catalogo, pam)
                else:
                    validar_general(c)
                # Repetir una combinación para comprobar que la nueva respuesta
                # sigue siendo correcta con el mismo filtro (sin limpiar caché).
                if nombre == "positiva" and pam == "todos":
                    c2 = leer(args.base, "horas-clientes-tipos", cq, args.timeout)
                    comprobar(c2 == c, "La repetición del endpoint devolvió otro resultado")
                r = c["resumen"]
                print(f"    OK: tickets={v['resumen']['total_tickets']} | "
                      f"HH categorías={h['total_horas']} | HH visibles={sum(x['total_horas'] for x in h['items']):.2f} | filas={len(c['items'])} | "
                      f"elegibles={c['total_proyectos_elegibles']} | "
                      f"HH/mes={r['promedio_horas_mes']} | FTE={r['fte']} | costo={r['costo_anual']}", flush=True)
                ok += 1
            except (AssertionError, RuntimeError, KeyError, ValueError, TimeoutError) as e:
                errores.append((nombre, pam, str(e)))
                print(f"    FALLÓ: {e}", flush=True)
    print(f"\nResultado: {ok} aprobados, {len(errores)} fallidos")
    for nombre, pam, mensaje in errores:
        print(f"  {nombre}/{pam}: {mensaje}")
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
