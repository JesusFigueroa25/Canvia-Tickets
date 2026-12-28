"""Smoke y medición HTTP de cache V2. Exclusivamente GET; no importa datos.

Revisar los logs de FastAPI para confirmar HIT/MISS/BUILD. La primera petición
no es necesariamente fría y la latencia HTTP no demuestra por sí sola un HIT.
"""
import argparse
import json
from datetime import date
from statistics import median
from time import perf_counter
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import os

NOV = ("2026-11-01", "2026-11-30")
REP = "paralelos-resolutores-reporte"
DRILL = "paralelos-resolutores-drilldown"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:8080")
    p.add_argument("--desde", default=NOV[0], type=date.fromisoformat)
    p.add_argument("--hasta", default=NOV[1], type=date.fromisoformat)
    p.add_argument("--repeticiones", default=5, type=int)
    p.add_argument("--sin-baseline", action="store_true",
                   help="No exige los valores históricos de noviembre (para datos actualizados).")
    args = p.parse_args()
    if args.desde > args.hasta or not 2 <= args.repeticiones <= 30:
        p.error("Rango inválido o repeticiones fuera de 2..30")
    base = args.base_url.rstrip("/")
    if not base.endswith("/tickets-manual-updates"):
        base += "/tickets-manual-updates"
    filtros = dict(desde=args.desde.isoformat(), hasta=args.hasta.isoformat(),
                   grupo_resolutor="BASE DE DATOS Y EBS", todos_proyectos="true")
    headers = {"Accept":"application/json"}
    if os.getenv("CANVIA_API_TOKEN"):
        headers["Authorization"]="Bearer "+os.environ["CANVIA_API_TOKEN"]

    def get(ruta, **params):
        req = Request(base+"/"+ruta+"?"+urlencode({**filtros, **params},doseq=True),headers=headers)
        t = perf_counter()
        try:
            with urlopen(req,timeout=120) as r:
                data=json.load(r)
        except HTTPError as exc:
            raise RuntimeError(f"{ruta}: HTTP {exc.code}") from None
        except URLError as exc:
            raise RuntimeError(f"No conecta FastAPI en {base}: {exc.reason}") from None
        return data,perf_counter()-t

    def metrics(m):
        return m["tickets_paralelos"],m["segundos_totales"]

    def check(label, actual, expected):
        if actual != expected:
            raise RuntimeError(f"{label}: {actual!r} != {expected!r}. Si hubo una importación durante la prueba, repita en un intervalo estable.")
        print(f"OK {label}: {actual!r}")

    def measure(label,ruta,**params):
        first,t0=get(ruta,**params)
        timings=[]
        for _ in range(args.repeticiones):
            x,t=get(ruta,**params)
            check_equal = x == first
            if not check_equal:
                raise RuntimeError(f"{label}: respuestas diferentes. Revise si se importaron datos o cambió el catálogo.")
            timings.append(t)
        print(f"{label}: primera={t0:.4f}s | mediana repeticiones={median(timings):.4f}s | "
              f"min={min(timings):.4f}s | max={max(timings):.4f}s")
        return first

    print(f"Rango: {args.desde} a {args.hasta} | GET solamente")
    k=measure("KPIs","kpis")
    esperado=(k["total_tickets_paralelos"],k["segundos_totales"])
    check("KPIs alias",k["tickets_paralelos"],k["total_tickets_paralelos"])
    m=measure("Matriz mensual",REP,vista="mensual",tamano=100)
    check("Matriz vs KPI",metrics(m["total_general"]),esperado)
    check("Tipos",sum(m["total_general"][x] for x in
        ("incidentes_paralelos","requerimientos_paralelos","tareas_paralelas")),esperado[0])
    page,_=get(REP,vista="mensual",tamano=5,pagina=1)
    check("Totales independientemente de paginación",page["total_general"],m["total_general"])
    w=measure("Matriz semanal",REP,vista="semanal",tamano=100)
    check("Total rango semanal vs mensual",metrics(w["total_rango"]),esperado)
    check("Segundos totales de semanas",sum(x["metricas"]["segundos_totales"] for x in w["semanas"]),esperado[1])
    if m["items"]:
        f=m["items"][0]
        periodo=next((c for c in f["celdas"] if c["metricas"]["tickets_paralelos"]>0),None)
        if periodo is not None:
            # El contrato de columnas contiene límites del periodo; recortar los
            # extremos a la ventana global, igual que el frontend.
            col=next(c for c in m["periodos"] if c["periodo"]==periodo["periodo"])
            ini=max(args.desde,date.fromisoformat(col["desde"]))
            fin=min(args.hasta,date.fromisoformat(col["hasta"]))
            d=measure("Drilldown",DRILL,usuario_id=f["usuario_id"],
                      periodo_desde=ini.isoformat(),periodo_hasta=fin.isoformat(),tamano=100)
            check("Celda vs drilldown",metrics(d["metricas"]),metrics(periodo["metricas"]))
    if (args.desde.isoformat(),args.hasta.isoformat())==NOV and not args.sin_baseline:
        check("Noviembre tickets/segundos",esperado,(558,360936))
        check("Noviembre resolutores",k["total_resolutores"],22)
        check("Noviembre evaluados",k["tickets_evaluados"],2502)
        check("Noviembre tipos",tuple(m["total_general"][x] for x in
            ("incidentes_paralelos","requerimientos_paralelos","tareas_paralelas")),(227,229,102))
    else:
        print("Baseline histórico omitido; se comprobó estabilidad y conciliación interna.")
    print("OK respuestas y métricas | Confirmar en logs: module=tickets_parallel_v2, HIT y BUILD.")
    print("No se ejecutaron importaciones ni se comprobó la invalidación entre hosts con esta prueba.")
    return 0


if __name__=="__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print("ERROR:",exc)
        raise SystemExit(1)
