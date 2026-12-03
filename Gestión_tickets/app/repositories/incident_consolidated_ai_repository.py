"""Consultas de solo lectura para IA de Incidentes Consolidados.

Reutiliza aplicar_filtros_dashboard y la clave primaria Ticket_ID del repositorio
actual. Las agrupaciones se calculan en SQL Server, nunca por el modelo LLM.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import case, cast, func, select
from sqlalchemy.dialects.mssql import VARBINARY
from sqlalchemy.orm import Session

from app.models.incident_consolidated_model import IncidentConsolidated as Ticket
from app.repositories import incident_consolidated_repository as base
from app.schemas.consolidated_import_schema import IncidentConsolidatedDashboardFilters


def _descripcion():
    # Misma clave de agrupacion que el Explorador por Descripciones x Mes.
    # Las variantes Unicode se mantienen diferenciadas en los desgloses IA.
    return base.descripcion_exacta_ia(Ticket)


def _prioridad():
    return func.coalesce(func.nullif(func.trim(Ticket.Prioridad), ""), "Sin especificar")


def _consulta_filtrada(columnas, filtros: IncidentConsolidatedDashboardFilters):
    consulta = select(*columnas).select_from(Ticket)
    consulta = base.aplicar_filtros_dashboard(consulta, filtros)
    if filtros.descripcion and filtros.descripcion.strip():
        # Misma clave exacta BIN2 para conteos y desgloses del ranking.
        consulta = consulta.where(
            base.descripcion_clave_binaria(Ticket)
            == base.descripcion_clave_literal(filtros.descripcion.strip())
        )
    return consulta


def _filtros_meses(
    filtros: IncidentConsolidatedDashboardFilters, inicio: date, fin_exclusivo: date
) -> IncidentConsolidatedDashboardFilters:
    """Solo el recorte temporal cambia; el resto de filtros se conserva."""
    return filtros.model_copy(update={
        "desde": inicio,
        "hasta": fin_exclusivo - timedelta(days=1),
        "periodo": None,
    })


def ultima_fecha_registrada(
    db: Session, filtros: IncidentConsolidatedDashboardFilters
) -> date | None:
    """Última apertura según todos los filtros vigentes (para elegir mes objetivo)."""
    consulta = _consulta_filtrada([func.max(Ticket.Fecha_Apertura)], filtros)
    valor = db.execute(consulta).scalar_one_or_none()
    if isinstance(valor, datetime):
        return valor.date()
    return valor


def totales_comparacion(
    db: Session,
    filtros: IncidentConsolidatedDashboardFilters,
    inicio_anterior: date,
    inicio_actual: date,
    fin_actual: date,
) -> dict:
    alcance = _filtros_meses(filtros, inicio_anterior, fin_actual)
    actual = func.sum(case((Ticket.Fecha_Apertura >= inicio_actual, 1), else_=0))
    anterior = func.sum(case((Ticket.Fecha_Apertura < inicio_actual, 1), else_=0))
    consulta = _consulta_filtrada([
        func.coalesce(anterior, 0).label("anterior"),
        func.coalesce(actual, 0).label("actual"),
        func.max(Ticket.Fecha_Apertura).label("fecha_ultima"),
    ], alcance)
    fila = dict(db.execute(consulta).mappings().one())
    fecha = fila.get("fecha_ultima")
    fila["fecha_ultima"] = fecha.date() if isinstance(fecha, datetime) else fecha
    return fila


def comparar_dimensiones(
    db: Session,
    filtros: IncidentConsolidatedDashboardFilters,
    inicio_anterior: date,
    inicio_actual: date,
    fin_actual: date,
    dimensiones: tuple[str, ...],
    limite: int | None = None,
) -> list[dict]:
    """Agrupa TODO el universo de dos meses por dimensión o intersección.

    La diferencia de cada agrupación se calcula con dos SUM(CASE...) sobre
    los mismos Ticket_ID; los valores no proceden de Tops del dashboard.
    """
    disponibles = {
        "proyecto": base.normalizar_proyecto(),
        "descripcion": _descripcion(),
        "tipo_incidente": base.normalizar_tipo_incidente(),
        "prioridad": _prioridad(),
    }
    if not dimensiones or any(d not in disponibles for d in dimensiones):
        raise ValueError("DIMENSIONES_IA_INVALIDAS")

    columnas = [disponibles[d].label(d) for d in dimensiones]
    columnas.append(Ticket.Fecha_Apertura.label("fecha"))
    alcance = _filtros_meses(filtros, inicio_anterior, fin_actual)
    datos = _consulta_filtrada(columnas, alcance).subquery()
    grupos = [getattr(datos.c, d) for d in dimensiones]
    anterior = func.sum(case((datos.c.fecha < inicio_actual, 1), else_=0))
    actual = func.sum(case((datos.c.fecha >= inicio_actual, 1), else_=0))
    diferencia = actual - anterior
    consulta = (
        select(*grupos, anterior.label("anterior"), actual.label("actual"),
               diferencia.label("delta"))
        .select_from(datos)
        .group_by(*grupos)
        .order_by(diferencia.desc(), actual.desc(), *grupos)
    )
    if limite is not None:
        consulta = consulta.limit(max(1, min(limite, 100)))
    return [dict(fila) for fila in db.execute(consulta).mappings().all()]


def total_incidentes(
    db: Session, filtros: IncidentConsolidatedDashboardFilters
) -> int:
    consulta = _consulta_filtrada([func.count(Ticket.Ticket_ID)], filtros)
    return int(db.execute(consulta).scalar_one() or 0)


def alertas_mas_frecuentes(
    db: Session,
    filtros: IncidentConsolidatedDashboardFilters,
    limite: int = 10,
    buscar: str | None = None,
) -> list[dict]:
    """Fuente unica del Top: exactamente el mismo explorador del dashboard.

    No se reimplementa una segunda consulta con posibles diferencias de
    orden, colacion, corte temporal o normalizacion de descripciones.
    """
    respuesta = base.obtener_explorador_descripciones(
        db, filtros, pagina=1, tamano=max(1, min(limite, 10)), buscar=buscar
    )
    return [
        {"descripcion": fila["descripcion"], "tickets": int(fila["total_tickets"])}
        for fila in respuesta["descripciones"]
    ]


def desgloses_alertas(
    db: Session,
    filtros: IncidentConsolidatedDashboardFilters,
    descripciones: list[str],
    dimension: str,
) -> list[dict]:
    """Desglose por proyecto/tipo/prioridad de las alertas elegidas, sin N+1."""
    if not descripciones:
        return []
    disponibles = {
        "proyecto": base.normalizar_proyecto(),
        "tipo_incidente": base.normalizar_tipo_incidente(),
        "prioridad": _prioridad(),
    }
    if dimension not in disponibles:
        raise ValueError("DIMENSION_ALERTA_INVALIDA")
    datos = _consulta_filtrada([
        _descripcion().label("descripcion"),
        disponibles[dimension].label("categoria"),
    ], filtros).subquery()
    cantidad = func.count()
    clave = cast(datos.c.descripcion, VARBINARY(2000))
    consulta = (
        select(func.min(datos.c.descripcion).label("descripcion"),
               datos.c.categoria, cantidad.label("tickets"))
        .select_from(datos)
        .where(clave.in_([base.descripcion_clave_literal(d) for d in descripciones]))
        .group_by(clave, datos.c.categoria)
        .order_by(clave, cantidad.desc(), datos.c.categoria.asc())
    )
    return [dict(fila) for fila in db.execute(consulta).mappings().all()]



def evolucion_mensual(
    db: Session, filtros: IncidentConsolidatedDashboardFilters,
    inicio: date, fin_exclusivo: date,
) -> list[dict]:
    """Serie mensual completa del universo filtrado, sin estimaciones de IA."""
    alcance = _filtros_meses(filtros, inicio, fin_exclusivo)
    anio, mes = func.year(Ticket.Fecha_Apertura), func.month(Ticket.Fecha_Apertura)
    consulta = _consulta_filtrada([
        anio.label("anio"), mes.label("mes"),
        func.count(Ticket.Ticket_ID).label("tickets"),
    ], alcance).group_by(anio, mes).order_by(anio, mes)
    return [dict(fila) for fila in db.execute(consulta).mappings().all()]


# FASE 2B: detalles de cada proyecto SIN recortar por el top global.
def cruces_principales_por_proyecto(
    db: Session,
    filtros: IncidentConsolidatedDashboardFilters,
    inicio_anterior: date,
    inicio_actual: date,
    fin_actual: date,
    proyectos: list[str],
    dimension: str,
    limite_por_proyecto: int = 3,
) -> list[dict]:
    """Top positivo por proyecto en SQL Server usando ROW_NUMBER PARTITION BY.

    El TOP global 50 puede omitir alertas de proyectos más pequeños; esta consulta
    compara el universo completo de cada proyecto y limita después de agrupar.
    """
    if not proyectos:
        return []
    columnas = {
        "tipo_incidente": base.normalizar_tipo_incidente(),
        "descripcion": _descripcion(),
    }
    if dimension not in columnas:
        raise ValueError("DIMENSION_CRUCE_IA_INVALIDA")
    limite_por_proyecto = max(1, min(limite_por_proyecto, 10))
    # Conserva los filtros y excluye cualquier proyecto no incluido en el Top seleccionado.
    alcance = _filtros_meses(filtros, inicio_anterior, fin_actual)
    proyecto_col = base.normalizar_proyecto()
    origen = _consulta_filtrada([
        proyecto_col.label("proyecto"),
        columnas[dimension].label("categoria"),
        Ticket.Fecha_Apertura.label("fecha"),
    ], alcance).where(proyecto_col.in_(proyectos)).subquery()
    prev = func.sum(case((origen.c.fecha < inicio_actual, 1), else_=0))
    hoy = func.sum(case((origen.c.fecha >= inicio_actual, 1), else_=0))
    agregados = (
        select(origen.c.proyecto, origen.c.categoria,
               prev.label("anterior"), hoy.label("actual"),
               (hoy-prev).label("delta"))
        .group_by(origen.c.proyecto, origen.c.categoria)
        .subquery()
    )
    ordenados = select(
        agregados.c.proyecto, agregados.c.categoria,
        agregados.c.anterior, agregados.c.actual, agregados.c.delta,
        func.row_number().over(
            partition_by=agregados.c.proyecto,
            order_by=(agregados.c.delta.desc(), agregados.c.actual.desc(),
                      agregados.c.categoria.asc()),
        ).label("posicion"),
    ).where(agregados.c.delta > 0).subquery()
    consulta = (
        select(ordenados.c.proyecto, ordenados.c.categoria,
               ordenados.c.anterior, ordenados.c.actual, ordenados.c.delta)
        .where(ordenados.c.posicion <= limite_por_proyecto)
        .order_by(ordenados.c.proyecto, ordenados.c.delta.desc(),
                  ordenados.c.actual.desc(), ordenados.c.categoria)
    )
    return [dict(fila) for fila in db.execute(consulta).mappings().all()]


def muestras_documentales_proyectos(
    db: Session,
    filtros: IncidentConsolidatedDashboardFilters,
    inicio_anterior: date,
    inicio_actual: date,
    fin_actual: date,
    proyectos: list[str],
    limite_por_mes: int = 120,
) -> list[dict]:
    """Muestra reciente por proyecto y mes, EN UNA SOLA consulta de lectura.

    Los textos recortados solo se procesan localmente; jamás llegan al proveedor LLM.
    """
    if not proyectos:
        return []
    limite_por_mes = max(1, min(limite_por_mes, 300))
    alcance = _filtros_meses(filtros, inicio_anterior, fin_actual)
    proy = base.normalizar_proyecto()
    mes = case((Ticket.Fecha_Apertura < inicio_actual, "anterior"), else_="actual")
    fila = _consulta_filtrada([
        proy.label("proyecto"), mes.label("mes"),
        func.substring(Ticket.Detalle, 1, 600).label("detalle"),
        func.substring(Ticket.Causa, 1, 600).label("causa"),
        func.substring(Ticket.Solucion, 1, 600).label("solucion"),
        func.row_number().over(
            partition_by=(proy, mes),
            order_by=(Ticket.Fecha_Apertura.desc(), Ticket.Ticket_ID.desc()),
        ).label("posicion"),
    ], alcance).where(proy.in_(proyectos)).subquery()
    consulta = (select(fila.c.proyecto, fila.c.mes, fila.c.detalle, fila.c.causa, fila.c.solucion)
                .where(fila.c.posicion <= limite_por_mes)
                .order_by(fila.c.proyecto, fila.c.mes, fila.c.posicion))
    return [dict(fila) for fila in db.execute(consulta).mappings().all()]

