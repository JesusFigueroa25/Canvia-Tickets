"""Reporte matricial del motor V2. Sin SQL ni cambios al snapshot."""
from datetime import date, timedelta
from dataclasses import asdict
from collections import defaultdict
from app.services.tickets_parallel_engine import _search_key
from app.services.tickets_parallel_periods import (
    periodos_mensuales, periodos_semanales, rango_fechas,
)
from app.services.tickets_parallel_temporal import (
    INCIDENT, REQUEST, TASK, Metricas, VistaTemporal,
)


def metricas(vista):
    m = vista.metricas() if vista is not None else Metricas(*([0]*11))
    tipos = vista.conteos_tipo() if vista is not None else {INCIDENT: 0, REQUEST: 0, TASK: 0}
    return {**asdict(m), "horas_simultaneidad": m.horas_simultaneidad,
            "porcentaje_paralelismo": m.porcentaje_paralelismo,
            "incidentes_paralelos": tipos[INCIDENT],
            "requerimientos_paralelos": tipos[REQUEST], "tareas_paralelas": tipos[TASK]}


def filtrar_resolutores(vista, catalogo, busqueda=None):
    if vista is None or not _search_key(busqueda):
        return vista
    consulta = _search_key(busqueda)
    ids = {i.usuario_id for alias, i in catalogo.identidades_activas.items()
           if consulta in _search_key(alias)}
    return VistaTemporal(vista.snapshot, vista.ventana,
                         frozenset(k for k in vista.candidatos if k[0] in ids),
                         tuple(c for c in vista.cruces if c.usuario_id in ids))


def fechas(ventana):
    return ventana[0].date(), ventana[1].date() - timedelta(days=1)


def _descriptor(clave, ventana, dia=None):
    desde, hasta = fechas(ventana) if ventana else (None, None)
    return {"periodo": clave, "desde": desde, "hasta": hasta,
            "en_rango": ventana is not None, "dia_semana": dia}


def _fila_periodo(clave, metricas_celda):
    return {"periodo": clave, "metricas": metricas_celda}


def _por_resolutor(vista):
    """Construye vistas por ID en una pasada, preservando pares fuera de
    los filtros de presentación y sin recomputar intersecciones."""
    candidatos, cruces = defaultdict(set), defaultdict(list)
    for k in vista.candidatos:
        candidatos[k[0]].add(k)
    for c in vista.cruces:
        cruces[c.usuario_id].append(c)
    return {uid: VistaTemporal(vista.snapshot, vista.ventana,
                               frozenset(candidatos[uid]), tuple(cs))
            for uid, cs in cruces.items()}


def construir_reporte(vista, catalogo, modo="mensual", semana=None,
                      busqueda=None, pagina=1, tamano=25,
                      orden="tickets", direccion="desc"):
    """Semanal = siete días de una semana civil. Mensual = meses del rango.

    El total del rango nunca suma conteos de celdas. La semana visible y
    el rango completo tienen totales separados. Los días fuera del filtro
    son columnas deshabilitadas con métricas cero.
    """
    if modo not in ("semanal", "mensual"):
        raise ValueError("Vista inválida.")
    if semana is not None and (modo != "semanal" or semana.weekday() != 0):
        raise ValueError("Semana debe ser un lunes y requiere vista semanal.")
    if not 1 <= tamano <= 100 or pagina < 1:
        raise ValueError("Paginación inválida.")
    if orden not in ("tickets", "segundos", "resolutor") or direccion not in ("asc", "desc"):
        raise ValueError("Orden inválido.")
    v = filtrar_resolutores(vista, catalogo, busqueda)
    if v is None:
        if semana is not None:
            raise ValueError("Semana fuera del rango.")
        return dict(vista=modo, desde=None, hasta=None, semana=None, semanas=[],
                    periodo_visible_desde=None, periodo_visible_hasta=None,
                    periodos=[], items=[], totales_periodos=[], total_general=metricas(None),
                    total_rango=metricas(None), total=0, pagina=pagina, tamano=tamano)
    desde, hasta = fechas(v.ventana)
    # Las semanas se incluyen en la respuesta semanal como selector y resumen
    # del rango completo, con sus fechas recortadas por los filtros globales.
    semanas = []
    if modo == "semanal":
        ventanas = dict(periodos_semanales(v.ventana))
        if semana is None:
            semana = next(reversed(ventanas))
        if semana not in ventanas:
            raise ValueError("Semana fuera del rango.")
        if semana > date.max - timedelta(days=6):
            raise ValueError("Semana fuera del calendario admitido.")
        for lunes, w in ventanas.items():
            semanas.append({**_descriptor(lunes.isoformat(), w),
                            "lunes": lunes, "metricas": metricas(v.periodo(w))})
        visible = v.periodo(ventanas[semana])
        columnas = []
        for i in range(7):
            dia = semana + timedelta(days=i)
            w = rango_fechas(dia, dia) if desde <= dia <= hasta else None
            columnas.append((_descriptor(dia.isoformat(), w, dia.isoweekday()), w))
    else:
        visible = v
        columnas = [(_descriptor(mes, w), w) for mes, w in periodos_mensuales(v.ventana)]

    # Todos los totales se calculan sobre el conjunto filtrado, antes de paginar.
    total_general = metricas(visible)
    total_rango = total_general if modo == "mensual" else metricas(v)
    totales_periodos = [_fila_periodo(d["periodo"], metricas(visible.periodo(w) if w else None))
                        for d, w in columnas]
    actores = _por_resolutor(visible)
    filas = []
    for uid, actor in actores.items():
        if not actor.paralelos:
            continue
        nombre = actor.snapshot.atenciones[min(actor.paralelos)].resolutor
        filas.append({"usuario_id": uid, "resolutor": nombre, "total": metricas(actor)})
    # Orden estable por nombre/ID como desempate; ordenar antes de paginar.
    filas.sort(key=lambda f: (_search_key(f["resolutor"]), f["usuario_id"]))
    campo = {"tickets": "tickets_paralelos", "segundos": "segundos_totales"}.get(orden)
    if campo:
        filas.sort(key=lambda f: f["total"][campo], reverse=direccion == "desc")
    elif direccion == "desc":
        filas.reverse()
    total = len(filas)
    inicio = (pagina-1)*tamano
    items = filas[inicio:inicio+tamano]
    # Solo proyectar las celdas de las filas solicitadas (PNG puede paginar
    # todas las filas sin que cambien los totales).
    for f in items:
        actor = actores[f["usuario_id"]]
        f["celdas"] = [_fila_periodo(d["periodo"], metricas(actor.periodo(w) if w else None))
                        for d, w in columnas]
    visible_desde, visible_hasta = fechas(visible.ventana)
    return dict(vista=modo, desde=desde, hasta=hasta, semana=semana,
                semanas=semanas, periodo_visible_desde=visible_desde,
                periodo_visible_hasta=visible_hasta,
                periodos=[d for d, _ in columnas], items=items,
                totales_periodos=totales_periodos, total_general=total_general,
                total_rango=total_rango, total=total, pagina=pagina, tamano=tamano)
