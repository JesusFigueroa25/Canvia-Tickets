"""Consultas SQLAlchemy de solo lectura sobre el modelo existente.

Las agregaciones se ejecutan en SQL Server. No se une con consolidados ni se
cargan todas las intervenciones en memoria. Se conserva la collation de la BD
para agrupar proyectos (como SQL 12); se usa un representante determinista.
"""
from datetime import datetime, time, timedelta
from sqlalchemy import Numeric, case, cast, extract, func, literal, select, Unicode
from sqlalchemy.orm import Session
from app.core.n1_cedsp_catalog import COLLATION_NOMBRE, TORRES, especialistas
from app.models.tickets_report_times_model import TicketReportTime
from app.schemas.n1_cedsp_schema import N1CedspFiltros

M = TicketReportTime.__table__.c


def _nombre():
    return func.ltrim(func.rtrim(M.Nombre_Resolutor)).collate(COLLATION_NOMBRE)


def _proyecto():
    return func.coalesce(func.nullif(func.ltrim(func.rtrim(M.Proyecto)),
                                     literal('', type_=Unicode())),
                         literal('Sin especificar', type_=Unicode()))


def _segundos():
    # Mantener decimales del respaldo Horas * 3600 (hasta 4 posiciones).
    return cast(func.coalesce(M.Segundos, M.Horas * 3600, 0), Numeric(28, 4))


def _condiciones(filtros: N1CedspFiltros, *, incluir_proyectos=True):
    nombres = [p.nombre for p in especialistas(filtros.grupo_resolutor)]
    condiciones = [_nombre().in_(nombres)]
    if filtros.desde is not None:
        condiciones.append(M.Action_Start_Date >= datetime.combine(filtros.desde, time.min))
    if filtros.hasta is not None:
        condiciones.append(M.Action_Start_Date < datetime.combine(filtros.hasta + timedelta(days=1), time.min))
    if incluir_proyectos and filtros.proyectos:
        condiciones.append(_proyecto().in_(filtros.proyectos))
    return condiciones


def _base(filtros: N1CedspFiltros, *, resolutor_id=None, buscar_ticket='',
          periodo=None, detalle=False, incluir_proyectos=True, ticket_id=None, tipo_ticket=None):
    miembros = especialistas(filtros.grupo_resolutor)
    # CASE devuelve ID canónico: las distintas grafías no multiplican personas.
    rid = case(*[(_nombre() == p.nombre, p.id) for p in miembros])
    proyecto = _proyecto()
    columnas = [M.Report_Time_ID, M.Ticket_ID, rid.label('resolutor_id'),
                proyecto.label('proyecto'), _segundos().label('segundos'),
                extract('year', M.Action_Start_Date).label('anio'),
                extract('month', M.Action_Start_Date).label('mes')]
    if detalle:
        columnas += [M.Ticket_type, M.Fecha_Creacion, M.Proyecto.label('proyecto_original'),
                     M.Grupo_Resolutor, M.Nombre_Resolutor, M.Autor_created,
                     M.Categorizacion_Nivel_1, M.Categorizacion_Nivel_2,
                     M.Categorizacion_Nivel_3, M.Prioridad, M.Descripcion, M.Estado,
                     M.Motivo, M.Action_Start_Date, M.Action_End_Date,
                     M.Segundos.label('segundos_originales'),
                     M.Minutos.label('minutos_originales'), M.Horas.label('horas_originales')]
    condiciones = _condiciones(filtros, incluir_proyectos=incluir_proyectos)
    if resolutor_id is not None:
        # No ampliar el alcance incluso si el resolutor es de otra torre.
        condiciones.append(rid == resolutor_id)
    if tipo_ticket:
        condiciones.append(func.ltrim(func.rtrim(M.Ticket_type)) == tipo_ticket)
    if ticket_id is not None:
        condiciones.append(M.Ticket_ID == ticket_id)
    if buscar_ticket:
        condiciones.append(M.Ticket_ID.contains(buscar_ticket, autoescape=True))
    if periodo:
        anio, mes = map(int, periodo.split('-'))
        inicio = datetime(anio, mes, 1)
        condiciones.append(M.Action_Start_Date >= inicio)
        if (anio, mes) != (9999, 12):
            siguiente = datetime(anio + (mes == 12), 1 if mes == 12 else mes + 1, 1)
            condiciones.append(M.Action_Start_Date < siguiente)
    return select(*columnas).where(*condiciones).subquery('n1_base')


def rango_historico(db: Session):
    stmt = select(func.min(M.Action_Start_Date), func.max(M.Action_Start_Date)).where(
        *_condiciones(N1CedspFiltros(grupo_resolutor=TORRES)))
    return tuple(db.execute(stmt).one())


def _proyecto_canonico(base):
    # PARTITION BY respeta la collation original; MIN BIN2 elige una etiqueta
    # estable si el mismo proyecto aparece con variantes equivalentes en SQL.
    p = func.min(base.c.proyecto.collate('Latin1_General_100_BIN2')).over(
        partition_by=base.c.proyecto).label('proyecto_canonico')
    return select(*base.c, p).subquery('n1_proyectos')


def opciones_proyectos(db: Session, filtros):
    b = _proyecto_canonico(_base(filtros, incluir_proyectos=False))
    p = b.c.proyecto_canonico
    return list(db.execute(select(p).distinct().order_by(p)).scalars())


def _metricas(b):
    return (func.count(func.distinct(b.c.Ticket_ID)).label('tickets'),
            func.count().label('acciones'),
            func.coalesce(func.sum(b.c.segundos), 0).label('segundos'),
            func.count(func.distinct(b.c.resolutor_id)).label('resolutores'),
            func.count(func.distinct(b.c.proyecto)).label('proyectos'))


def _agregar(db, b, *grupos):
    stmt = select(*grupos, *_metricas(b)).select_from(b)
    if grupos:
        stmt = stmt.group_by(*grupos).order_by(*grupos)
    return [dict(r) for r in db.execute(stmt).mappings()]


def resumen(db, filtros):
    return _agregar(db, _base(filtros))[0]


def mensual(db, filtros):
    b = _base(filtros)
    return _agregar(db, b, b.c.anio, b.c.mes)


def matriz(db, filtros, dimension):
    b = _base(filtros)
    if dimension == 'resolutor':
        clave = b.c.resolutor_id.label('clave')
    elif dimension == 'proyecto':
        b = _proyecto_canonico(b)
        clave = b.c.proyecto_canonico.label('clave')
    else:
        raise ValueError('Dimensión no válida')
    # Los totales por fila y del equipo se calculan con DISTINCT independiente.
    return {
        'resumen': _agregar(db, b)[0],
        'mensual': _agregar(db, b, b.c.anio, b.c.mes),
        'filas': _agregar(db, b, clave),
        'celdas': _agregar(db, b, clave, b.c.anio, b.c.mes),
    }


def explorar(db, filtros, *, resolutor_id=None, buscar_ticket='', periodo=None,
             pagina=1, tamano=25):
    kwargs = dict(resolutor_id=resolutor_id, buscar_ticket=buscar_ticket, periodo=periodo)
    b = _base(filtros, **kwargs)
    total = _agregar(db, b)[0]
    detalles = _base(filtros, detalle=True, **kwargs)
    stmt = (select(*detalles.c).order_by(detalles.c.Action_Start_Date.desc(),
                                        detalles.c.Report_Time_ID.desc())
            .offset((pagina - 1) * tamano).limit(tamano))
    filas = [dict(r) for r in db.execute(stmt).mappings()] if total['acciones'] else []
    # Opciones de navegación no dependen de la búsqueda local de ticket.
    opciones = _base(filtros, resolutor_id=resolutor_id)
    periodos = db.execute(select(opciones.c.anio, opciones.c.mes).distinct().order_by(
        opciones.c.anio, opciones.c.mes)).all()
    ids = list(db.execute(select(opciones.c.resolutor_id).distinct().order_by(
        opciones.c.resolutor_id)).scalars())
    return total, filas, periodos, ids



def _consulta_tickets_agrupados(filtros, *, pagina=1, tamano=25, **kwargs):
    # Ventanas sobre TODAS las acciones filtradas, antes de la paginación.
    # ROW_NUMBER elige metadatos de la última acción de manera determinista.
    d = _base(filtros, detalle=True, **kwargs)
    c = d.c
    w = dict(partition_by=c.Ticket_ID)
    t = select(
        c.Ticket_ID, c.Ticket_type, c.Prioridad, c.Estado, c.proyecto,
        c.resolutor_id,
        func.count().over(**w).label('acciones'),
        func.sum(c.segundos).over(**w).label('segundos'),
        func.min(c.Action_Start_Date).over(**w).label('primer_inicio'),
        func.max(c.Action_End_Date).over(**w).label('ultimo_fin'),
        func.min(c.resolutor_id).over(**w).label('resolutor_min'),
        func.max(c.resolutor_id).over(**w).label('resolutor_max'),
        func.min(c.proyecto).over(**w).label('proyecto_min'),
        func.max(c.proyecto).over(**w).label('proyecto_max'),
        func.row_number().over(**w, order_by=(c.Action_Start_Date.desc(), c.Report_Time_ID.desc())).label('rn'),
        c.Action_Start_Date.label('ultima_accion'),
    ).subquery('n1_tickets_agrupados')
    return (select(*t.c).where(t.c.rn == 1)
            .order_by(t.c.ultima_accion.desc(), t.c.Ticket_ID.asc())
            .offset((pagina - 1) * tamano).limit(tamano))


def explorar_agrupado(db, filtros, *, resolutor_id=None, buscar_ticket='', periodo=None,
                      pagina=1, tamano=25, tipo_ticket=None):
    kwargs = dict(resolutor_id=resolutor_id, buscar_ticket=buscar_ticket, periodo=periodo,
                  tipo_ticket=tipo_ticket)
    total = _agregar(db, _base(filtros, **kwargs))[0]
    stmt = _consulta_tickets_agrupados(filtros, pagina=pagina, tamano=tamano, **kwargs)
    filas = [dict(r) for r in db.execute(stmt).mappings()] if total['tickets'] else []
    opciones = _base(filtros, resolutor_id=resolutor_id)
    periodos = db.execute(select(opciones.c.anio, opciones.c.mes).distinct().order_by(
        opciones.c.anio, opciones.c.mes)).all()
    ids = list(db.execute(select(opciones.c.resolutor_id).distinct().order_by(
        opciones.c.resolutor_id)).scalars())
    # Opciones independientes del tipo elegido y de la búsqueda por ID.
    tipos_base = _base(filtros, detalle=True, resolutor_id=resolutor_id, periodo=periodo)
    tipo = func.ltrim(func.rtrim(tipos_base.c.Ticket_type))
    tipos = list(db.execute(select(tipo).where(tipo.isnot(None), tipo != '').distinct().order_by(tipo)).scalars())
    return total, filas, periodos, ids, tipos


def detalle_ticket(db, filtros, *, ticket_id, resolutor_id=None, periodo=None,
                   pagina=1, tamano=25, tipo_ticket=None):
    kwargs = dict(ticket_id=ticket_id, resolutor_id=resolutor_id, periodo=periodo, tipo_ticket=tipo_ticket)
    total = _agregar(db, _base(filtros, **kwargs))[0]
    d = _base(filtros, detalle=True, **kwargs)
    stmt = (select(*d.c).order_by(d.c.Action_Start_Date.desc(), d.c.Report_Time_ID.desc())
            .offset((pagina - 1) * tamano).limit(tamano))
    filas = [dict(r) for r in db.execute(stmt).mappings()] if total['acciones'] else []
    return total, filas
