"""Regresión HTTP GET, noviembre 2026. No importa archivos ni modifica SQL."""
import argparse
import json
import os
from datetime import date, timedelta
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

SEMANAS = [(8,3745),(156,101300),(180,168880),(130,39858),(80,41955),(13,5198)]
LUNES = ["2026-10-26","2026-11-02","2026-11-09","2026-11-16","2026-11-23","2026-11-30"]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url",default="http://127.0.0.1:8080")
    args=p.parse_args()
    base=args.base_url.rstrip("/")
    if not base.endswith("/tickets-manual-updates"):
        base+="/tickets-manual-updates"
    filtros=dict(desde="2026-11-01",hasta="2026-11-30",
                 grupo_resolutor="BASE DE DATOS Y EBS",todos_proyectos="true")
    headers={"Accept":"application/json"}
    token=os.environ.get("CANVIA_API_TOKEN")
    if token:
        headers["Authorization"]="Bearer "+token
    checks=[]
    def get(ruta,esperado=200,**params):
        req=Request(base+"/"+ruta+"?"+urlencode({**filtros,**params},doseq=True),headers=headers)
        try:
            with urlopen(req,timeout=120) as r:
                if r.status!=esperado:
                    raise RuntimeError(f"{ruta}: HTTP {r.status}, esperado {esperado}")
                return json.load(r)
        except HTTPError as e:
            if e.code==esperado:
                return None
            raise RuntimeError(f"{ruta}: HTTP {e.code}, esperado {esperado}") from None
        except URLError as e:
            raise RuntimeError(f"No se pudo consultar {base}. Verifique FastAPI y el puerto: {e.reason}") from None

    def check(label,actual,esperado):
        ok=actual==esperado
        checks.append(ok)
        print(f"{'OK' if ok else 'ERROR'} {label}: {actual!r}"+("" if ok else f" != {esperado!r}"))

    def par(m):
        return m["tickets_paralelos"],m["segundos_totales"]

    def suma(ms):
        return (sum(m["tickets_paralelos"] for m in ms),sum(m["segundos_totales"] for m in ms))

    def conciliacion(r,etiqueta):
        m=r["total_general"]
        check(etiqueta+" filas/total",suma([f["total"] for f in r["items"]]),par(m))
        check(etiqueta+" segundos columnas",sum(c["metricas"]["segundos_totales"] for c in r["totales_periodos"]),m["segundos_totales"])
        check(etiqueta+" tipos",m["incidentes_paralelos"]+m["requerimientos_paralelos"]+m["tareas_paralelas"],m["tickets_paralelos"])
        check(etiqueta+" orden columnas",all([c["periodo"] for c in f["celdas"]]==[p["periodo"] for p in r["periodos"]] for f in r["items"]),True)
        check(etiqueta+" horas por fila",all(sum(c["metricas"]["segundos_totales"] for c in f["celdas"])==f["total"]["segundos_totales"] for f in r["items"]),True)

    rep="paralelos-resolutores-reporte"
    drill="paralelos-resolutores-drilldown"
    m=get(rep,vista="mensual",tamano=100)
    total=m["total_general"]
    check("Mensual rango",(m["desde"],m["hasta"]),("2026-11-01","2026-11-30"))
    check("Mensual columnas",[p["periodo"] for p in m["periodos"]],["2026-11"])
    check("Mensual total",par(total),(558,360936))
    check("Mensual tipos",(total["incidentes_paralelos"],total["requerimientos_paralelos"],total["tareas_paralelas"]),(227,229,102))
    check("Mensual evaluados",total["tickets_evaluados"],2502)
    check("Mensual resolutores",(m["total"],total["resolutores_evaluados"],total["resolutores_con_paralelismo"]),(22,26,22))
    check("Mensual total rango",m["total_rango"],total)
    check("Mensual periodos y máximo",(total["periodos_unicos"],total["max_simultaneos"]),(343,4))
    conciliacion(m,"Mensual")
    mp=get(rep,vista="mensual",tamano=5,pagina=1)
    check("Paginación primera página",len(mp["items"]),5)
    check("Paginación total y celdas",(mp["total"],mp["total_general"],mp["totales_periodos"]),(m["total"],total,m["totales_periodos"]))
    mp2=get(rep,vista="mensual",tamano=5,pagina=2)
    check("Páginas distintas",not ({f["usuario_id"] for f in mp["items"]}&{f["usuario_id"] for f in mp2["items"]}),True)
    buscar=get(rep,vista="mensual",resolutor_busqueda="Hitalo Castillo Berru",tamano=100)
    check("Buscador alias",(buscar["total"],par(buscar["total_general"])),(1,(25,14627)))
    check("Buscador inactivo",get(rep,resolutor_busqueda="Nicole")["total"],0)
    for params,esperado in [
        (dict(ticket_type="Incident"),(113,44647)),
        (dict(ticket_type="Service Request"),(135,148090)),
        (dict(ticket_type="Task Ticket"),(23,3408)),
        (dict(incluir_tareas="false"),(385,263010)),
        (dict(prioridad="3-Medium"),(347,327067)),
        (dict(todos_proyectos="false",proyectos=["103855 LA POSITIVA PROY CLOUD GEST TI"]),(257,238907)),
    ]:
        check("Filtro "+str(params),par(get(rep,vista="mensual",**params)["total_general"]),esperado)

    diario_n=diario_s=0
    r_hitalo=None
    for lunes, esperado in zip(LUNES,SEMANAS):
        r=get(rep,vista="semanal",semana=lunes,tamano=100)
        check("Semana "+lunes,par(r["total_general"]),esperado)
        check("Semana "+lunes+" columnas ISO",[p["dia_semana"] for p in r["periodos"]],list(range(1,8)))
        check("Semana "+lunes+" días",[p["periodo"] for p in r["periodos"]],
              [(date.fromisoformat(lunes)+timedelta(days=i)).isoformat() for i in range(7)])
        check("Semana "+lunes+" días habilitados",[p["en_rango"] for p in r["periodos"]],
              ["2026-11-01"<=p["periodo"]<="2026-11-30" for p in r["periodos"]])
        check("Semana "+lunes+" rango total",par(r["total_rango"]),(558,360936))
        check("Semana "+lunes+" selector",[par(x["metricas"]) for x in r["semanas"]],SEMANAS)
        conciliacion(r,"Semana "+lunes)
        check("Semana "+lunes+" fuera del rango",all(par(c["metricas"])==(0,0) for p,c in zip(r["periodos"],r["totales_periodos"]) if not p["en_rango"]),True)
        n,s=suma([c["metricas"] for c in r["totales_periodos"]])
        diario_n+=n; diario_s+=s
        if lunes=="2026-11-16":
            r_hitalo=next(f for f in r["items"] if f["usuario_id"]==9)
    check("Conciliación semanas",suma([dict(tickets_paralelos=n,segundos_totales=s) for n,s in SEMANAS]),(567,360936))
    check("Conciliación días",(diario_n,diario_s),(599,360936))
    check("Hitalo semana",par(r_hitalo["total"]),(12,1928))
    check("Hitalo día 19",par(next(c["metricas"] for c in r_hitalo["celdas"] if c["periodo"]=="2026-11-19")),(4,1533))
    check("Semana por defecto",get(rep,vista="semanal")["semana"],"2026-11-30")

    for ini,fin,esperado in [("2026-11-16","2026-11-22",(12,1928)),("2026-11-19","2026-11-19",(4,1533)),("2026-11-01","2026-11-30",(25,14627))]:
        params=dict(usuario_id=9,periodo_desde=ini,periodo_hasta=fin)
        r=get(drill,tamano=100,**params)
        check("Drilldown Hitalo "+ini+"/"+fin,par(r["metricas"]),esperado)
        check("Drilldown identidades "+ini,len({(f["usuario_id"],f["ticket_id"]) for f in r["items"]}),esperado[0])
        check("Drilldown página "+ini,get(drill,tamano=1,**params)["metricas"],r["metricas"])
        q=get(drill,ticket_busqueda="NO-EXISTE",**params)
        check("Búsqueda conserva métricas "+ini,(q["total"],q["metricas"]),(0,r["metricas"]))

    for uid,ticket,otro,tipo,fecha,secs in [
        (9,"100-370856","500-100937","Service Request","2026-11-18",39),
        (11,"100-374386","300-355072","Service Request","2026-11-25",29),
        (60,"100-365009","500-99083","Service Request","2026-11-04",12205),
    ]:
        r=get(drill,usuario_id=uid,periodo_desde=fecha,periodo_hasta=fecha,tamano=100)
        encontrados=[f for f in r["items"] if f["ticket_id"]==ticket]
        check("Ticket en celda "+ticket,len(encontrados),1)
        if not encontrados: continue
        ruta="paralelos-tickets/"+quote(ticket,safe="")+"/detalle"
        d=get(ruta,resolutor=r["resolutor"],tipo_ticket=tipo,periodo_desde=fecha,periodo_hasta=fecha)
        cruces=[c for c in d["coincidencias"] if c["ticket_relacionado"]==otro]
        check("Cruce "+ticket+"/"+otro,sum(c["segundos_paralelo"] for c in cruces),secs)
        check("Evidencias "+ticket,all({e["rol"] for e in c["evidencia"]}=={"Seleccionado","Relacionado"} for c in cruces),True)
        check("Acciones originales "+ticket,len(d["acciones_originales"]),encontrados[0]["acciones_originales"])
        check("Acciones únicas por ID "+ticket,len({a["report_time_id"] for a in d["acciones_originales"]}),len(d["acciones_originales"]))
        check("Tiempo ticket "+ticket,d["ticket"]["segundos_coincidencia_total"],encontrados[0]["segundos_coincidencia_total"])
        check("Descripción estable "+ticket,d["ticket"]["descripcion"],encontrados[0]["descripcion"])
        viejo=get(ruta,resolutor=r["resolutor"],tipo_ticket=tipo)
        check("Detalle anterior sin campos de celda "+ticket,not any(k in viejo for k in ("periodo_desde","periodo_hasta","acciones_originales")),True)

    for ruta,estado,params in [
        (rep,422,dict(vista="semanal",semana="2026-11-17")),
        (rep,422,dict(vista="mensual",semana="2026-11-16")),
        (rep,422,dict(vista="semanal",semana="2026-12-07")),
        (drill,422,dict(usuario_id=9,periodo_desde="2026-10-31",periodo_hasta="2026-11-01")),
        (drill,404,dict(usuario_id=5,periodo_desde="2026-11-01",periodo_hasta="2026-11-30")),
        ("paralelos-tickets/100-370856/detalle",422,dict(resolutor="Hitalo Castillo Berrú",tipo_ticket="Service Request",periodo_desde="2026-11-18")),
    ]:
        get(ruta,esperado=estado,**params)
        check("HTTP esperado "+ruta+" "+str(params),estado,estado)
    print(f"Validaciones reporte/drilldown: {sum(checks)} OK, {len(checks)-sum(checks)} diferencias.")
    return 0 if all(checks) else 1

if __name__=="__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"ERROR: {exc}")
        raise SystemExit(1)
