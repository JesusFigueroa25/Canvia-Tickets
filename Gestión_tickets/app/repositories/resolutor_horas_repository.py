"""Consultas de solo lectura para las horas del resolutor.

La consulta histórica de Tickets vive en sus repositorios originales.
Aquí se conserva el universo de cada módulo, excepto apertura/creación y
asignado. El vínculo EXISTS nunca multiplica acciones de Report Times.
"""
from datetime import date, timedelta
from importlib import import_module

from sqlalchemy import cast, func, select
from sqlalchemy.dialects.mssql import VARBINARY
from app.models.tickets_report_times_model import TicketReportTime as RT
from app.repositories.resolutor_dashboard_repository import normalizar_resolutor

# (modelo, columna de asignado, tipo RT, grupos múltiples, helper período)
MODULOS = {
    "incident_consolidated": ("IncidentConsolidated", "Nombre_Resolutor", "Incident", True, "obtener_rango_periodo"),
    "requirement_consolidated": ("RequirementConsolidated", "Nombre_Resolutor", "Service Request", True, "obtener_rango_periodo"),
    "task_consolidated": ("TaskConsolidated", "Nombre_Resolutor", "Task Ticket", True, "obtener_rango_periodo"),
    "change_consolidated": ("ChangeConsolidated", "Nombre_Resolutor", "Change Request", False, "_rango_periodo"),
    "incident_sla": ("IncidentSLA", "Usuario_Resolutor", "Incident", False, "obtener_rango_periodo"),
    "requirement_sla": ("RequirementSLA", "Usuario_Resolutor", "Service Request", False, "obtener_rango_periodo"),
}


def filtros_sin_asignado(filtros):
    return filtros.model_copy(update={"nombre_resolutor": None})


def _universo(filtros):
    return filtros.model_copy(update={"desde": None, "hasta": None, "periodo": None, "nombre_resolutor": None})


def construir_consultas_horas(modulo: str, filtros):
    """Dos consultas agregadas (no N+1). Las opciones no dependen de página/Top."""
    clase, atributo, tipo, multiple, periodo_helper = MODULOS[modulo]
    repo = import_module(f"app.repositories.{modulo}_repository")
    modelo = getattr(repo, clase)
    aplicar = repo.aplicar_filtros_dashboard
    universo = _universo(filtros)

    # El ID y los demás filtros se mantienen aun cuando el ticket es antiguo.
    ids = aplicar(
        select(modelo.Ticket_ID).select_from(modelo), universo
    ).subquery("tickets_elegibles")

    nombre = normalizar_resolutor(RT.Nombre_Resolutor)
    # Conservar variantes binarias en RT para evitar que una colación
    # case/accent-insensitive o una comparación de espacios fusione autores.
    componentes = (RT.Resolutor_Nombre, RT.Resolutor_Apellido)
    anio, mes = func.year(RT.Action_Start_Date), func.month(RT.Action_Start_Date)
    acciones = (
        select(nombre.label("nombre_resolutor"),
               componentes[0].label("nombres"), componentes[1].label("apellidos"),
               anio.label("anio"), mes.label("mes"),
               RT.Segundos.label("segundos"))
        .select_from(RT)
        .where(func.trim(RT.Ticket_type) == tipo,
               RT.Action_Start_Date.isnot(None),
               RT.Segundos >= 0,
               select(1).select_from(ids).where(ids.c.Ticket_ID == RT.Ticket_ID).exists())
    )
    if filtros.desde:
        acciones = acciones.where(RT.Action_Start_Date >= filtros.desde)
    if filtros.hasta and filtros.hasta != date.max:
        acciones = acciones.where(RT.Action_Start_Date < filtros.hasta + timedelta(days=1))
    if filtros.periodo:
        inicio, fin = getattr(repo, periodo_helper)(filtros.periodo)
        acciones = acciones.where(RT.Action_Start_Date >= inicio, RT.Action_Start_Date < fin)

    # El grupo del ticket ya está en el universo. Doble filtro en la acción,
    # con la misma selección existente (múltiple solo donde ya está soportada).
    if multiple:
        grupos = repo.grupos_resolutores(filtros.grupo_resolutor)
        if grupos:
            acciones = acciones.where(func.trim(RT.Grupo_Resolutor).in_(grupos))
    elif filtros.grupo_resolutor:
        grupo = filtros.grupo_resolutor
        if modulo == "change_consolidated":
            grupo = grupo.strip()
        if grupo:
            acciones = acciones.where(func.trim(RT.Grupo_Resolutor) == grupo)

    # Subconsulta: evita repetir expresiones con parámetros en GROUP BY, que
    # pyodbc/SQL Server pueden tratar como expresiones distintas.
    a = acciones.subquery("acciones_elegibles").c
    acciones = select(
        a.nombre_resolutor, a.nombres, a.apellidos, a.anio, a.mes,
        func.sum(a.segundos).label("segundos"),
    ).group_by(
        a.nombre_resolutor, cast(a.nombre_resolutor, VARBINARY(None)),
        a.nombres, cast(a.nombres, VARBINARY(None)),
        a.apellidos, cast(a.apellidos, VARBINARY(None)),
        a.anio, a.mes,
    )
    # Nombres asignados bajo los demás filtros, sin fecha del ticket.
    # La representación histórica usa la colación del origen, igual que la
    # agrupación Tickets y su filtro de igualdad; no crear otra regla Tickets.
    col = normalizar_resolutor(getattr(modelo, atributo))
    asignados_base = aplicar(
        select(col.label("nombre")).select_from(modelo), universo
    ).subquery("asignados_base")
    n = asignados_base.c.nombre
    variantes = select(n).group_by(n, cast(n, VARBINARY(None))).subquery("variantes_asignadas")
    n = variantes.c.nombre
    ranking = select(
        n, func.row_number().over(
            partition_by=n, order_by=(cast(n, VARBINARY(None)), func.datalength(n))
        ).label("rn")
    ).subquery("asignados_representantes")
    asignados = select(ranking.c.nombre).where(ranking.c.rn == 1)
    return acciones, asignados


def obtener_agregado_horas(db, modulo: str, filtros):
    acciones, asignados = construir_consultas_horas(modulo, filtros)
    return {
        "filas": [dict(r) for r in db.execute(acciones).mappings().all()],
        "asignados": list(db.execute(asignados).scalars().all()),
    }
