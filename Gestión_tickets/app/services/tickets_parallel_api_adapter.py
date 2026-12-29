"""Proyección del motor temporal V2 a los contratos HTTP existentes.

No consulta SQL ni recalcula relaciones. Las claves (usuario_id, Ticket_ID)
se mantienen hasta la última proyección, incluidas las agrupaciones.
"""
from collections import defaultdict
from dataclasses import asdict
from app.services.tickets_parallel_engine import normalize_alp, _search_key
from app.services.tickets_parallel_periods import periodos_mensuales, segundos
from app.services.tickets_parallel_temporal import (
    INCIDENT, REQUEST, TASK, TIPOS_V2, VistaTemporal, _max_simultaneos,
)

FUENTE = "Report Times"


def vista_filtrada(snapshot, filtros):
    tipos = [filtros.ticket_type] if filtros.ticket_type else list(TIPOS_V2)
    if not filtros.incluir_tareas:
        tipos = [t for t in tipos if t != TASK]
    return snapshot.vista(
        tipos=tipos,
        proyectos=None if filtros.todos_proyectos else filtros.proyectos,
        prioridad=filtros.prioridad, motivo=filtros.motivo,
    )


def opciones(snapshot):
    metadatos = [a.metadatos for a in snapshot.atenciones.values()] if snapshot else []
    def valores(campo):
        return sorted({getattr(m, campo) for m in metadatos if getattr(m, campo)},
                      key=lambda v: (v.casefold(), v))
    return dict(prioridades=valores("prioridad"), motivos=valores("motivo"),
                proyectos=valores("proyecto"), tipos_ticket=list(TIPOS_V2))


def kpis(vista):
    if vista is None:
        return dict(total_tickets_paralelos=0, total_resolutores=0, total_proyectos=0)
    m = vista.metricas()
    proyectos = {vista.snapshot.atenciones[k].metadatos.proyecto for k in vista.paralelos}
    return dict(total_tickets_paralelos=m.tickets_paralelos,
                total_resolutores=m.resolutores_con_paralelismo,
                total_proyectos=len(proyectos - {None, ""}),
                **asdict(m), horas_simultaneidad=m.horas_simultaneidad,
                porcentaje_paralelismo=m.porcentaje_paralelismo)


def mensual(vista):
    if vista is None:
        return []
    out = []
    for mes, ventana in periodos_mensuales(vista.ventana):
        v = vista.periodo(ventana)
        e, p = v.conteos_tipo(paralelos=False), v.conteos_tipo()
        m = v.metricas()
        out.append(dict(periodo=mes, incidentes_evaluados=e[INCIDENT],
                        incidentes_paralelos=p[INCIDENT], requerimientos_evaluados=e[REQUEST],
                        requerimientos_paralelos=p[REQUEST], tareas_evaluadas=e[TASK],
                        tareas_paralelas=p[TASK], total_evaluados=m.tickets_evaluados,
                        total_paralelos=m.tickets_paralelos, segundos_totales=m.segundos_totales,
                        horas_simultaneidad=m.horas_simultaneidad))
    return out


def agrupados(vista, *, por_proyecto=False):
    if vista is None:
        return []
    out = []
    for mes, ventana in periodos_mensuales(vista.ventana):
        v = vista.periodo(ventana)
        grupos = defaultdict(list)
        for k in v.paralelos:
            a = v.snapshot.atenciones[k]
            etiqueta = (a.metadatos.proyecto or "Sin especificar") if por_proyecto else a.resolutor
            grupos[etiqueta].append(k)
        for etiqueta, claves in grupos.items():
            tipos = [v.snapshot.atenciones[k].tipo for k in claves]
            fila = dict(periodo=mes, incidentes_paralelos=tipos.count(INCIDENT),
                        requerimientos_paralelos=tipos.count(REQUEST), tareas_paralelas=tipos.count(TASK),
                        total_paralelos=len(claves))
            if por_proyecto:
                fila.update(proyecto=etiqueta, alp=normalize_alp(None, etiqueta))
            else:
                fila["resolutor"] = etiqueta
            out.append(fila)
    campo = "proyecto" if por_proyecto else "resolutor"
    return sorted(out, key=lambda x: (x[campo], x["periodo"]))


def ticket(vista, clave):
    a = vista.snapshot.atenciones[clave]
    m = a.metadatos
    cruces = vista.cruces_por_ticket[clave]
    otros = {k for c in cruces for k in c.claves if k != clave}
    return dict(ticket_id=clave[1], ticket_type=a.tipo, resolutor=a.resolutor,
                usuario_id=clave[0], resolutor_padre=None, origen_atencion="Directa",
                cantidad_tareas_paralelas=None, proyecto=m.proyecto,
                alp=normalize_alp(None, m.proyecto), prioridad=m.prioridad, motivo=m.motivo,
                descripcion=m.descripcion, fuente_metadatos=FUENTE,
                otros_tickets_paralelos=len(otros), maximo_tickets_simultaneos=_max_simultaneos(cruces),
                coincidencias=len(cruces), primera_coincidencia=min(c.inicio for c in cruces),
                ultima_coincidencia=max(c.fin for c in cruces),
                segundos_coincidencia_total=vista.segundos_ticket(clave))


def claves_explorador(vista, catalogo, tipo_local=None, resolutor_busqueda=None, ticket_busqueda=None):
    """Los filtros del explorador limitan solo las filas, no los extremos del cálculo."""
    if vista is None:
        return []
    busqueda = _search_key(resolutor_busqueda)
    busqueda_ticket = (ticket_busqueda or "").strip().casefold()
    actores = {ident.usuario_id for nombre, ident in catalogo.identidades_activas.items()
               if busqueda in _search_key(nombre)} if busqueda else None
    filas = [(k, ticket(vista, k)) for k in vista.paralelos
             if (not tipo_local or vista.snapshot.atenciones[k].tipo == tipo_local)
             and (actores is None or k[0] in actores)
             and (not busqueda_ticket or busqueda_ticket in k[1].casefold())]
    filas.sort(key=lambda par: (-par[1]["maximo_tickets_simultaneos"],
                               -par[1]["otros_tickets_paralelos"], -par[1]["coincidencias"],
                               par[1]["ticket_id"], par[1]["resolutor"], par[0][0]))
    return filas


def referencias_detalle(vista, clave):
    """Evidencias de ambos lados más metadato de cada ticket, aunque sea otra acción."""
    referencias = {vista.snapshot.atenciones[clave].metadatos.report_time_id:
                   vista.snapshot.atenciones[clave].metadatos}
    for c in vista.cruces_por_ticket[clave]:
        for k in c.claves:
            m = vista.snapshot.atenciones[k].metadatos
            referencias[m.report_time_id] = m
        for a in vista.evidencia_cruce(c):
            referencias[a.report_time_id] = a
    return referencias


def detalle(vista, clave, evidencias):
    seleccionado = ticket(vista, clave)
    seleccionado["descripcion"] = evidencias[vista.snapshot.atenciones[clave].metadatos.report_time_id]["Descripcion_Origen"]
    filas = []
    for c in vista.cruces_por_ticket[clave]:
        otra = next(k for k in c.claves if k != clave)
        a = vista.snapshot.atenciones[otra]
        m = a.metadatos
        evidencia = []
        for accion in vista.evidencia_cruce(c):
            e = evidencias[accion.report_time_id]
            evidencia.append(dict(
                rol="Seleccionado" if accion.clave == clave else "Relacionado",
                # Alias de compatibilidad: NO representa una relación de parentesco.
                ticket_padre=accion.clave[1], ticket_origen=accion.clave[1],
                tipo_origen=e["Tipo_Origen"], report_time_id=accion.report_time_id,
                resolutor_original=e["Resolutor_Original"], grupo_resolutor=e["Grupo_Resolutor"],
                inicio_original=accion.inicio_original, fin_original=accion.fin_original,
                estado_origen=e["Estado_Origen"], motivo_origen=e["Motivo_Origen"],
                descripcion_origen=e["Descripcion_Origen"],
            ))
        evidencia.sort(key=lambda e: (e["rol"], e["inicio_original"], e["report_time_id"]))
        s = segundos(c.intervalo)
        filas.append(dict(
            ticket_relacionado=otra[1], tipo_relacionado=a.tipo,
            resolutor_padre_relacionado=None, proyecto_relacionado=m.proyecto,
            alp_relacionado=normalize_alp(None, m.proyecto), prioridad_relacionada=m.prioridad,
            motivo_relacionado=m.motivo, descripcion_relacionada=evidencias[m.report_time_id]["Descripcion_Origen"],
            fuente_metadatos=FUENTE, resolutor=a.resolutor, inicio_paralelo=c.inicio,
            fin_paralelo=c.fin, segundos_paralelo=s, minutos_paralelo=round(s/60, 2),
            evidencia=evidencia,
        ))
    return dict(ticket=seleccionado, coincidencias=filas)


def duraciones(vista, minimo=None, maximo=None):
    if any(x is not None and (type(x) is not int or x < 0) for x in (minimo, maximo)):
        raise ValueError("Duración inválida.")
    if minimo is not None and maximo is not None and minimo > maximo:
        raise ValueError("El mínimo no puede superar al máximo.")
    if vista is None:
        return []
    por_actor = defaultdict(list)
    for c in vista.cruces:
        por_actor[c.usuario_id].append(c)
    out = []
    for actor, cruces in por_actor.items():
        # Agrupar cruces en periodos máximos continuos. El filtro de duración
        # se aplica al periodo único, nunca a cada pareja por separado.
        periodos = []
        for c in sorted(cruces, key=lambda c: (c.inicio, c.fin)):
            if not periodos or c.inicio > periodos[-1][1]:
                periodos.append([c.inicio, c.fin, [c]])
            else:
                periodos[-1][1] = max(periodos[-1][1], c.fin)
                periodos[-1][2].append(c)
        elegidos = [p for p in periodos
                    if (minimo is None or segundos((p[0],p[1])) >= minimo)
                    and (maximo is None or segundos((p[0],p[1])) <= maximo)]
        if not elegidos:
            continue
        v = VistaTemporal(vista.snapshot, vista.ventana,
                          frozenset(k for k in vista.candidatos if k[0] == actor),
                          tuple(c for p in elegidos for c in p[2]))
        m = v.metricas()
        nombre = vista.snapshot.atenciones[next(iter(v.paralelos))].resolutor
        out.append(dict(resolutor=nombre, usuario_id=actor, tickets_distintos=m.tickets_paralelos,
                        coincidencias=m.coincidencias, periodos_unicos=m.periodos_unicos,
                        segundos_minimo=m.segundos_minimo, segundos_maximo=m.segundos_maximo,
                        segundos_totales=m.segundos_totales,
                        primera_coincidencia=elegidos[0][0], ultima_coincidencia=elegidos[-1][1]))
    return sorted(out, key=lambda f: (-f["segundos_totales"], -f["tickets_distintos"], f["resolutor"].casefold(), f["usuario_id"]))

