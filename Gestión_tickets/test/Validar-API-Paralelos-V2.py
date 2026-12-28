"""Validación GET de Fase 2.2 contra noviembre de 2026 (sin escrituras)."""
import argparse
import json
import os
from urllib.error import HTTPError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

BASELINE = dict(acciones_originales=3246, tickets_evaluados=2502,
                total_tickets_paralelos=558, tickets_paralelos=558,
                total_resolutores=22, resolutores_evaluados=26,
                resolutores_con_paralelismo=22, periodos_unicos=343,
                segundos_minimo=3, segundos_maximo=59087,
                segundos_totales=360936, max_simultaneos=4,
                horas_simultaneidad=100.26, coincidencias=408)
TIPOS = {"Incident": (935,227), "Service Request": (1156,229), "Task Ticket": (411,102)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:8080")
    args = p.parse_args()
    base = args.base_url.rstrip("/")
    if not base.endswith("/tickets-manual-updates"):
        base += "/tickets-manual-updates"
    filtros = dict(desde="2026-11-01", hasta="2026-11-30",
                   grupo_resolutor="BASE DE DATOS Y EBS", todos_proyectos="true")
    token = os.environ.get("CANVIA_API_TOKEN")
    headers = {"Accept":"application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    resultados = []
    def get(ruta, esperado=200, **params):
        req = Request(base + "/" + ruta + "?" + urlencode({**filtros, **params}, doseq=True), headers=headers)
        try:
            with urlopen(req, timeout=120) as resp:
                if resp.status != esperado:
                    raise RuntimeError(f"{ruta}: HTTP {resp.status}, esperado {esperado}")
                return json.load(resp)
        except HTTPError as e:
            if e.code == esperado:
                return None
            raise RuntimeError(f"{ruta}: HTTP {e.code}, esperado {esperado}") from None
    def check(label, actual, esperado):
        ok = actual == esperado
        resultados.append(ok)
        print(f"{'OK' if ok else 'ERROR'} {label}: {actual!r}" + ("" if ok else f" != {esperado!r}"))
    def paginar(ruta, **params):
        pagina = 1
        items = []
        while True:
            r = get(ruta, pagina=pagina, tamano=100, **params)
            items.extend(r["items"])
            if len(items) >= r["total"] or not r["items"]:
                check(ruta+" paginación", len(items), r["total"])
                return items
            pagina += 1
    options = get("filters")
    check("Tipos disponibles", sorted(options["tipos_ticket"]), sorted(TIPOS))
    k = get("kpis")
    for clave, esperado in BASELINE.items():
        check("KPI "+clave, k.get(clave), esperado)
    m = get("resumen-ejecutivo-mensual")
    check("Meses", [r["periodo"] for r in m], ["2026-11"])
    if m:
        for prefijo, tipo in [("incidentes","Incident"),("requerimientos","Service Request"),("tareas","Task Ticket")]:
            sufijo = "paralelas" if prefijo=="tareas" else "paralelos"
            evaluados = "evaluadas" if prefijo=="tareas" else "evaluados"
            check(tipo+" mensual", (m[0][prefijo+"_"+evaluados],m[0][prefijo+"_"+sufijo]),TIPOS[tipo])
        check("Mes segundos", m[0]["segundos_totales"],360936)
        check("Mes total",m[0]["total_paralelos"],558)
    for ruta in ("paralelos-resolutores","paralelos-proyectos"):
        ranking = get(ruta)
        check(ruta+" total",sum(r["total_paralelos"] for r in ranking),558)
        check(ruta+" tipos",all(r["total_paralelos"]==r["incidentes_paralelos"]+r["requerimientos_paralelos"]+r["tareas_paralelas"] for r in ranking),True)
        check(ruta+" contrato paginado",paginar(ruta),ranking)
    filas = paginar("paralelos-tickets")
    check("Explorador identidades distintas",len({(r["usuario_id"],r["ticket_id"]) for r in filas}),558)
    check("Explorador tareas",sum(r["ticket_type"]=="Task Ticket" for r in filas),102)
    check("Explorador cruces dirigidos",sum(r["coincidencias"] for r in filas),816)
    check("Explorador Nicole",get("paralelos-tickets",resolutor_busqueda="Nicole")["total"],0)
    duraciones = paginar("paralelos-resolutores-duracion")
    check("Duraciones resolutores",len(duraciones),22)
    check("Duraciones segundos",sum(r["segundos_totales"] for r in duraciones),360936)
    check("Duraciones cruces",sum(r["coincidencias"] for r in duraciones),408)
    check("Duraciones periodos",sum(r["periodos_unicos"] for r in duraciones),343)
    for uid,ticket,otro,tipo,seconds in [
        (9,"100-370856","500-100937","Service Request",39),
        (11,"100-374386","300-355072","Service Request",29),
        (60,"100-365009","500-99083","Service Request",12205),
    ]:
        encontrados=[r for r in filas if r["usuario_id"]==uid and r["ticket_id"]==ticket]
        check(f"Ticket {ticket} encontrado",len(encontrados),1)
        if not encontrados:
            continue
        r=encontrados[0]
        d=get("paralelos-tickets/"+quote(ticket,safe="")+"/detalle",resolutor=r["resolutor"],tipo_ticket=tipo)
        check(f"{ticket} tiempo detalle",d["ticket"]["segundos_coincidencia_total"],r["segundos_coincidencia_total"])
        c=[c for c in d["coincidencias"] if c["ticket_relacionado"]==otro]
        check(f"{ticket}/{otro}",sum(x["segundos_paralelo"] for x in c),seconds)
        check(f"{ticket} evidencias ambos lados",all({e["rol"] for e in x["evidencia"]}=={"Seleccionado","Relacionado"} for x in c),True)
    for params, esperado in [
        ({"ticket_type":"Incident"},(935,113,44647)),
        ({"ticket_type":"Service Request"},(1156,135,148090)),
        ({"ticket_type":"Task Ticket"},(411,23,3408)),
        ({"incluir_tareas":"false"},(2091,385,263010)),
        ({"prioridad":"3-Medium"},(1590,347,327067)),
    ]:
        r=get("kpis",**params)
        check(str(params),(r["tickets_evaluados"],r["total_tickets_paralelos"],r["segundos_totales"]),esperado)
    get("kpis",esperado=422,ticket_type="Task Ticket",incluir_tareas="false")
    check("Filtro contradictorio HTTP",422,422)
    get("paralelos-tickets/NO-EXISTE/detalle",esperado=404,resolutor="Hitalo Castillo Berrú",tipo_ticket="Incident")
    check("Ticket inexistente HTTP",404,404)
    print(f"Validaciones: {sum(resultados)} OK, {len(resultados)-sum(resultados)} diferencias.")
    return 0 if all(resultados) else 1


if __name__ == "__main__":
    raise SystemExit(main())
