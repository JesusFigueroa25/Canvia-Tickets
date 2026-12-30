"""Prueba HTTP de solo lectura contra backend local. No reejecuta S01–S06."""
import argparse
import json
import math
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

MODULOS = (
    "incident-consolidated", "requirement-consolidated", "task-consolidated",
    "change-consolidated", "incident-sla", "requirement-sla",
)
MULTIPLES = set(MODULOS[:3])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://localhost:8080")
    p.add_argument("--modulo", choices=["todos", *MODULOS], default="todos")
    p.add_argument("--desde")
    p.add_argument("--hasta")
    p.add_argument("--grupo", action="append", default=[])
    p.add_argument("--resolutor", help="Nombre del autor RT o asignado (exacto/confirmado)")
    p.add_argument("--timeout", type=float, default=90)
    args = p.parse_args()
    modulos = MODULOS if args.modulo == "todos" else [args.modulo]
    if len(args.grupo) > 1 and any(m not in MULTIPLES for m in modulos):
        p.error("Grupos múltiples solo para Incidentes, Requerimientos y Tareas Consolidados.")
    if bool(args.desde) != bool(args.hasta):
        p.error("Proporcionar ambas fechas o ninguna.")
    failures = []
    for mod in modulos:
        fechas = ("2026-05-01","2026-05-31") if mod.endswith("-sla") else ("2026-10-01","2026-10-31")
        filtros = {"desde":args.desde or fechas[0], "hasta":args.hasta or fechas[1]}
        if args.grupo:
            filtros["grupo_resolutor"] = args.grupo
        print("\n===", mod, filtros, "===")
        def get(endpoint, **kwargs):
            url = args.base.rstrip("/") + "/" + mod + "/" + endpoint + "?" + urlencode({**filtros, **kwargs}, doseq=True)
            t = time.perf_counter()
            with urlopen(Request(url, headers={"Accept":"application/json"}), timeout=args.timeout) as res:
                data = json.load(res)
            print(endpoint, kwargs, f"{time.perf_counter()-t:.3f}s")
            return data
        try:
            tabla = get("rendimiento-resolutores", pagina=1, tamano=5)
            explicito = get("rendimiento-resolutores", pagina=1, tamano=5, metrica="tickets")
            assert tabla == explicito, "Tickets omitido/explicito difieren"
            top = get("tickets-por-resolutor", tamano=5, metrica="tickets")
            assert tabla["total_general"] == top["total_general"], "Tickets: diferencia tabla vs top"
            h = get("rendimiento-resolutores", pagina=1, tamano=5, metrica="horas")
            g = get("tickets-por-resolutor", tamano=5, metrica="horas")
            assert h["metrica"] == g["metrica"] == "horas"
            assert h["total_general"] == 0 and g["total_general"] == 0
            assert math.isclose(h["total_general_segundos"], g["total_general_segundos"], abs_tol=.01)
            assert math.isclose(h["total_general_segundos"], sum(x["segundos"] for x in h["totales_mensuales"]), abs_tol=.01)
            assert math.isclose(h["total_general_horas"], h["total_general_segundos"]/3600, abs_tol=1e-7)
            assert h["resolutores"] == g["resolutores"]
            assert h["opciones_resolutores"] == g["opciones_resolutores"]
            assert len(h["opciones_resolutores"]) == h["total_resolutores"]
            assert len(h["resolutores"]) <= 5
            assert all(x["total_tickets"] == 0 for x in h["resolutores"])
            assert all(h["resolutores"][i]["total_segundos"] >= h["resolutores"][i+1]["total_segundos"] for i in range(len(h["resolutores"])-1))
            if h["opciones_resolutores"]:
                sel = args.resolutor or next(iter(h["opciones_resolutores"]))
                r = get("rendimiento-resolutores", metrica="horas", nombre_resolutor=sel)
                assert r["estado_resolutor"] in ("exacta","unica","sin_correspondencia","ambigua")
                assert len(r["resolutores"]) <= 1
                assert r["opciones_resolutores"] == h["opciones_resolutores"]
                if r["estado_resolutor"] in ("exacta","unica"):
                    assert r["resolutores"][0]["nombre_resolutor"] == r["resolutor_horas"]
                else:
                    assert r["total_general_segundos"] == 0
                # Invocar el valor histórico de una correspondencia única.
                option = next((v for v in h["identidades_resolutores"] if v["estado_asignado"]=="unica" and v["nombre_resolutor_asignado"]), None)
                if option:
                    r = get("rendimiento-resolutores", metrica="horas", nombre_resolutor=option["nombre_resolutor_asignado"])
                    if r["estado_resolutor"] in ("exacta","unica"):
                        assert r["resolutor_horas"] == option["nombre_resolutor"], "Traducción distinta"
                    else:
                        print("REVISAR equivalencia de selección:", r["estado_resolutor"])
            else:
                print("Sin autores elegibles para el rango/filtros; no se prueba selección.")
            try:
                get("rendimiento-resolutores", metrica="invalida")
                raise AssertionError("Se esperaba HTTP 422")
            except HTTPError as error:
                assert error.code == 422, error.code
            print(f"OK | Tickets={tabla['total_general']} | HH={h['total_general_horas']:.2f} | autores={h['total_resolutores']}")
        except Exception as e:
            failures.append(mod)
            print(f"ERROR {mod}: {type(e).__name__}: {e}")
    print("\nResultado:",len(modulos)-len(failures),"aprobados,",len(failures),"fallidos")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
