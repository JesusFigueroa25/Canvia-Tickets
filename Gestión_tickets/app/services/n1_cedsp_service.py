"""Reglas de negocio, calendario completo y contratos de N1 CEDSP."""
from datetime import date
from decimal import Decimal
from app.core.n1_cedsp_catalog import CATALOGO, POR_ID, TORRES, TORRE_N1, especialistas
from app.repositories import n1_cedsp_repository as repo
from app.schemas.n1_cedsp_schema import (
    N1CedspEspecialista, N1CedspExploradorOut, N1CedspFiltersOut,
    N1CedspFiltros, N1CedspIntervencion, N1CedspKPIOut, N1CedspMatrizFila,
    N1CedspMatrizOut, N1CedspResumen, N1CedspVolumenItem,
    N1CedspTicketAgrupado, N1CedspExploradorAgrupadoOut, N1CedspDetalleTicketOut,
)

# Límite defensivo para no construir matrices arbitrariamente grandes.
MAX_MESES = 120


class FiltrosInvalidos(ValueError):
    pass


def _periodos(desde, hasta):
    if desde is None or hasta is None:
        return []
    a = desde.year * 12 + desde.month - 1
    b = hasta.year * 12 + hasta.month - 1
    if b < a or b - a + 1 > MAX_MESES:
        raise FiltrosInvalidos(f'El rango debe contener entre 1 y {MAX_MESES} meses')
    return [f'{i // 12:04d}-{i % 12 + 1:02d}' for i in range(a, b + 1)]


def _resolver_fechas(db, filtros, rango=None):
    if filtros.desde is not None and filtros.hasta is not None:
        _periodos(filtros.desde, filtros.hasta)
        return filtros
    primero, ultimo = rango if rango is not None else repo.rango_historico(db)
    desde_default = primero.date().replace(day=1) if primero is not None else None
    hasta_default = ultimo.date() if ultimo is not None else None
    desde = filtros.desde or desde_default or filtros.hasta
    hasta = filtros.hasta or hasta_default or filtros.desde
    # Una fecha explícita fuera de la cobertura no se amplía al histórico.
    if desde is not None and hasta is not None and desde > hasta:
        if filtros.desde is not None:
            hasta = desde
        else:
            desde = hasta
    if hasta == date.max:
        raise FiltrosInvalidos('Hasta debe permitir calcular el día siguiente')
    _periodos(desde, hasta)
    return filtros.model_copy(update={'desde': desde, 'hasta': hasta})


def _decimal(v):
    return Decimal(str(v or 0))


def _segundos(raw):
    return _decimal(raw.get('segundos', 0))


def _resumen(raw):
    segundos = _segundos(raw)
    return N1CedspResumen(tickets_distintos=raw.get('tickets', 0),
                          acciones=raw.get('acciones', 0),
                          segundos_totales=float(segundos),
                          horas_totales=float(segundos / 3600),
                          resolutores_distintos=raw.get('resolutores', 0),
                          proyectos_distintos=raw.get('proyectos', 0))


def _periodo(raw):
    return f"{int(raw['anio']):04d}-{int(raw['mes']):02d}"


def _punto(periodo, raw):
    anio, mes = map(int, periodo.split('-'))
    r = _resumen(raw)
    return N1CedspVolumenItem(anio=anio, mes=mes, periodo=periodo,
                              tickets=r.tickets_distintos, acciones=r.acciones,
                              horas_totales=r.horas_totales, segundos_totales=r.segundos_totales,
                              resolutores_distintos=r.resolutores_distintos,
                              proyectos_distintos=r.proyectos_distintos)


def _serie(periodos, raw):
    por_mes = {_periodo(r): r for r in raw}
    return [_punto(p, por_mes.get(p, {})) for p in periodos]


def obtener_filtros(db, filtros):
    rango = repo.rango_historico(db)
    f = _resolver_fechas(db, filtros, rango)
    primero, ultimo = rango
    return N1CedspFiltersOut(
        torre_n1=TORRE_N1, grupos_resolutores=list(TORRES),
        grupos_predeterminados=list(TORRES),
        resolutores=[N1CedspEspecialista.model_validate(p) for p in especialistas(f.grupo_resolutor)],
        proyectos=repo.opciones_proyectos(db, f),
        fecha_min=primero.date() if primero is not None else None,
        fecha_max=ultimo.date() if ultimo is not None else None,
        desde_predeterminado=primero.date().replace(day=1) if primero is not None else None,
        hasta_predeterminado=ultimo.date() if ultimo is not None else None,
        desde=f.desde, hasta=f.hasta,
    )


def obtener_kpis(db, filtros):
    f = _resolver_fechas(db, filtros)
    raw = repo.resumen(db, f)
    mensual = repo.mensual(db, f)
    meses = sum(r['acciones'] > 0 for r in mensual)
    acumulados = sum(r['tickets'] for r in mensual)
    segundos = _segundos(raw)
    r = _resumen(raw)
    return N1CedspKPIOut(
        total_tickets=r.tickets_distintos, segundos_totales=r.segundos_totales,
        horas_totales=r.horas_totales, total_resolutores=r.resolutores_distintos,
        promedio_horas=float(segundos / 3600 / meses) if meses else 0,
        promedio_segundos=float(segundos / meses) if meses else 0,
        promedio_tickets=float(Decimal(acumulados) / meses) if meses else 0,
        total_intervenciones=r.acciones, total_proyectos=r.proyectos_distintos,
        meses_con_actividad=meses, tickets_acumulados_mes=acumulados,
        desde=f.desde, hasta=f.hasta,
    )


def obtener_volumen_mensual(db, filtros):
    f = _resolver_fechas(db, filtros)
    return _serie(_periodos(f.desde, f.hasta), repo.mensual(db, f))


def obtener_matriz(db, filtros, dimension):
    f = _resolver_fechas(db, filtros)
    periodos = _periodos(f.desde, f.hasta)
    raw = repo.matriz(db, f, dimension)
    por_fila = {r['clave']: r for r in raw['filas']}
    celdas = {}
    for celda in raw['celdas']:
        celdas.setdefault(celda['clave'], []).append(celda)
    claves = [p.id for p in especialistas(f.grupo_resolutor)] if dimension == 'resolutor' else list(por_fila)
    filas = []
    for clave in claves:
        p = POR_ID[clave] if dimension == 'resolutor' else None
        mensual = _serie(periodos, celdas.get(clave, []))
        filas.append(N1CedspMatrizFila(
            clave=str(clave), nombre=p.nombre if p else str(clave),
            resolutor_id=p.id if p else None, torre_operativa=p.torre_operativa if p else None,
            cargo=p.cargo if p else None, total=_resumen(por_fila.get(clave, {})),
            tickets_acumulados_mes=sum(c.tickets for c in mensual), mensual=mensual,
        ))
    filas.sort(key=lambda r: (-r.total.segundos_totales, r.nombre.casefold(), r.clave))
    totales = _serie(periodos, raw['mensual'])
    return N1CedspMatrizOut(dimension=dimension, desde=f.desde, hasta=f.hasta,
                            periodos=periodos, resumen=_resumen(raw['resumen']),
                            totales_mensuales=totales,
                            tickets_acumulados_mes=sum(c.tickets for c in totales),
                            tickets_acumulados_celdas=sum(r.tickets_acumulados_mes for r in filas),
                            filas=filas, total=len(filas))


def _filtros_explorador(db, filtros, resolutor_id, periodo):
    f = _resolver_fechas(db, filtros)
    if periodo and int(periodo[:4]) == 0:
        raise FiltrosInvalidos('El año del período no puede ser cero')
    if resolutor_id is not None and resolutor_id not in POR_ID:
        raise FiltrosInvalidos('Resolutor fuera del catálogo N1 CEDSP')
    if resolutor_id is not None and POR_ID[resolutor_id].torre_operativa not in f.grupo_resolutor:
        raise FiltrosInvalidos('Resolutor fuera de las torres seleccionadas')
    return f


def _intervenciones(filas):
    items = []
    for row in filas:
        p = POR_ID[row['resolutor_id']]
        segundos = _decimal(row['segundos'])
        items.append(N1CedspIntervencion.model_validate({
            **row, 'Proyecto': row['proyecto_original'], 'proyecto_agrupado': row['proyecto'],
            'grupo_resolutor_original': row['Grupo_Resolutor'],
            'resolutor': p.nombre, 'torre_operativa': p.torre_operativa,
            'Segundos': float(segundos), 'Minutos': float(segundos / 60),
            'Horas': float(segundos / 3600),
            'Segundos_Originales': row['segundos_originales'],
            'Minutos_Originales': row['minutos_originales'],
            'Horas_Originales': row['horas_originales'],
        }))
    return items


def obtener_explorador(db, filtros, *, resolutor_id=None, buscar_ticket='',
                         periodo=None, pagina=1, tamano=25):
    f = _filtros_explorador(db, filtros, resolutor_id, periodo)
    raw, filas, periodos, ids = repo.explorar(
        db, f, resolutor_id=resolutor_id, buscar_ticket=buscar_ticket.strip(),
        periodo=periodo, pagina=pagina, tamano=tamano,
    )
    items = _intervenciones(filas)
    total = raw['acciones']
    return N1CedspExploradorOut(resumen=_resumen(raw), items=items, total=total,
                                 pagina=pagina, tamano=tamano,
                                 total_paginas=(total + tamano - 1) // tamano,
                                 periodos_disponibles=[f'{int(a):04d}-{int(m):02d}' for a, m in periodos],
                                 resolutores_disponibles=[N1CedspEspecialista.model_validate(POR_ID[i]) for i in ids])



def obtener_explorador_agrupado(db, filtros, *, resolutor_id=None, buscar_ticket='',
                                 periodo=None, pagina=1, tamano=25, tipo_ticket=None):
    f = _filtros_explorador(db, filtros, resolutor_id, periodo)
    raw, filas, periodos, ids, tipos = repo.explorar_agrupado(
        db, f, resolutor_id=resolutor_id, buscar_ticket=buscar_ticket.strip(),
        periodo=periodo, pagina=pagina, tamano=tamano,
        tipo_ticket=(tipo_ticket or '').strip() or None)
    items = []
    for row in filas:
        segundos = _segundos(row)
        items.append(N1CedspTicketAgrupado(
            Ticket_ID=row['Ticket_ID'], Ticket_type=row['Ticket_type'],
            proyecto_agrupado=(row['proyecto'] if row['proyecto_min'] == row['proyecto_max'] else 'Varios proyectos'),
            resolutor=(POR_ID[row['resolutor_id']].nombre if row['resolutor_min'] == row['resolutor_max'] else 'Varios resolutores'),
            acciones=row['acciones'], primer_inicio=row['primer_inicio'], ultimo_fin=row['ultimo_fin'],
            segundos_totales=float(segundos), horas_totales=float(segundos / 3600),
            Prioridad=row['Prioridad'], Estado=row['Estado']))
    total = raw['tickets']
    return N1CedspExploradorAgrupadoOut(
        resumen=_resumen(raw), items=items, total=total, pagina=pagina, tamano=tamano,
        total_paginas=(total + tamano - 1) // tamano,
        periodos_disponibles=[f'{int(a):04d}-{int(m):02d}' for a, m in periodos],
        resolutores_disponibles=[N1CedspEspecialista.model_validate(POR_ID[i]) for i in ids],
        tipos_ticket_disponibles=tipos)


def obtener_detalle_ticket(db, filtros, *, ticket_id, resolutor_id=None,
                           periodo=None, pagina=1, tamano=25, tipo_ticket=None):
    f = _filtros_explorador(db, filtros, resolutor_id, periodo)
    ticket_id = ticket_id.strip()
    if not ticket_id:
        raise FiltrosInvalidos('Ticket ID requerido')
    raw, filas = repo.detalle_ticket(db, f, ticket_id=ticket_id, resolutor_id=resolutor_id,
                                   periodo=periodo, pagina=pagina, tamano=tamano,
                                   tipo_ticket=(tipo_ticket or '').strip() or None)
    total = raw['acciones']
    return N1CedspDetalleTicketOut(ticket_id=ticket_id, resumen=_resumen(raw),
        items=_intervenciones(filas), total=total, pagina=pagina, tamano=tamano,
        total_paginas=(total + tamano - 1) // tamano)
