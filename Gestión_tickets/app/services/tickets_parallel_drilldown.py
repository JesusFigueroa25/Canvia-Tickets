"""Proyecciones por celda y trazabilidad de acciones originales (V2)."""
from app.services import tickets_parallel_api_adapter as adapter
from app.services.tickets_parallel_engine import _search_key
from app.services.tickets_parallel_periods import rango_fechas, recortar, segundos, unir_intervalos
from app.services.tickets_parallel_report import metricas, fechas


def vista_celda(vista, usuario_id, periodo_desde, periodo_hasta):
    """Recortar una vista global. No reconstruir ni elegir otros metadatos."""
    ventana = rango_fechas(periodo_desde, periodo_hasta)
    if vista is None:
        return None
    if ventana[0] < vista.ventana[0] or ventana[1] > vista.ventana[1]:
        raise ValueError("El periodo debe estar dentro del rango global.")
    return vista.periodo(ventana, usuario_id=usuario_id)


def pagina_tickets(vista, catalogo, pagina=1, tamano=25, ticket_busqueda=None, orden="tiempo"):
    if pagina < 1 or not 1 <= tamano <= 100:
        raise ValueError("Paginación inválida.")
    if orden not in ("tiempo", "ticket", "coincidencias"):
        raise ValueError("Orden inválido.")
    filas = adapter.claves_explorador(vista, catalogo)
    q = _search_key(ticket_busqueda)
    filas = [(k, {**f, "estado": vista.snapshot.atenciones[k].metadatos.estado,
                  "acciones_originales": len(vista.acciones_ticket(k))})
             for k, f in filas if not q or q in _search_key(k[1])]
    if orden == "tiempo":
        filas.sort(key=lambda par: (-par[1]["segundos_coincidencia_total"], par[0][1]))
    elif orden == "ticket":
        filas.sort(key=lambda par: par[0][1])
    else:
        filas.sort(key=lambda par: (-par[1]["coincidencias"], par[0][1]))
    # El buscador de ticket es solo presentación. Las métricas de celda
    # conservan la cantidad original y la unión de segundos no se altera.
    inicio = (pagina-1)*tamano
    return filas[inicio:inicio+tamano], len(filas)


def referencias_pagina(vista, filas):
    return {vista.snapshot.atenciones[k].metadatos.report_time_id:
            vista.snapshot.atenciones[k].metadatos for k, _ in filas}


def completar_pagina(vista, filas, evidencias):
    return [{**f, "descripcion": evidencias[vista.snapshot.atenciones[k].metadatos.report_time_id]["Descripcion_Origen"]}
            for k, f in filas]


def referencias_intervenciones(vista, clave):
    refs = adapter.referencias_detalle(vista, clave)
    # Incluir acciones del ticket que intersectan la celda, aunque no
    # generen coincidencia. Las evidencias de los pares permanecen intactas.
    refs.update({a.report_time_id: a for a in vista.acciones_ticket(clave)})
    return refs


def detalle_intervenciones(vista, clave, evidencias):
    out = adapter.detalle(vista, clave, evidencias)
    cruces = vista.cruces_por_ticket[clave]
    acciones = []
    for a in vista.acciones_ticket(clave):
        parte = recortar(a.intervalo, vista.ventana)
        intervalos = [corte for c in cruces if (corte := recortar(c.intervalo, parte))]
        e = evidencias[a.report_time_id]
        acciones.append(dict(
            report_time_id=a.report_time_id, ticket_id=clave[1], ticket_type=a.tipo,
            usuario_id=clave[0], resolutor_original=e["Resolutor_Original"],
            grupo_resolutor=a.grupo, inicio_original=a.inicio_original,
            fin_original=a.fin_original, inicio_periodo=parte[0], fin_periodo=parte[1],
            segundos_originales=segundos((a.inicio_original,a.fin_original)),
            segundos_en_periodo=segundos(parte),
            segundos_coincidencia=sum(segundos(i) for i in unir_intervalos(intervalos)),
            estado=a.estado, motivo=a.motivo, proyecto=a.proyecto, prioridad=a.prioridad,
            descripcion=e["Descripcion_Origen"],
        ))
    desde, hasta = fechas(vista.ventana)
    out.update(periodo_desde=desde, periodo_hasta=hasta, acciones_originales=acciones)
    return out
