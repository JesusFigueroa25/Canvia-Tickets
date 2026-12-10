"""Agregación SQLAlchemy común para Resolutores, conservando filtros por módulo.

No hace joins: cada Ticket_ID de la tabla de origen contribuye una sola vez,
y se contabiliza en el mes de su fecha de apertura/creación.
"""
from typing import Callable

from sqlalchemy import cast, func, select
from sqlalchemy.dialects.mssql import VARBINARY
from sqlalchemy.orm import Session


def normalizar_resolutor(columna):
    """Unifica nombres nulos y en blanco con el contrato de Incidentes."""
    return func.coalesce(
        func.nullif(func.trim(columna), ""),
        "Sin especificar"
    )


def obtener_nombres_resolutores(db: Session, columna) -> list[str]:
    """Devuelve nombres únicos con representación textual determinista.

    Conserva la agrupación según la colación original de SQL Server.
    Utiliza la representación binaria únicamente para seleccionar
    de manera reproducible una variante dentro de cada grupo.
    """

    base = select(
        normalizar_resolutor(columna).label("nombre_resolutor")
    ).subquery()

    nombre = base.c.nombre_resolutor

    ranking = (
        select(
            nombre,
            func.row_number().over(
                partition_by=nombre,
                order_by=(
                    cast(nombre, VARBINARY(None)).asc(),
                    func.datalength(nombre).asc(),
                ),
            ).label("rn"),
        )
        .subquery()
    )

    consulta = (
        select(ranking.c.nombre_resolutor)
        .where(ranking.c.rn == 1)
        .order_by(ranking.c.nombre_resolutor)
    )

    return list(db.execute(consulta).scalars().all())


def consultar_rendimiento_resolutores(
    db: Session,
    filtros,
    *,
    modelo,
    fecha,
    resolutor,
    aplicar_filtros: Callable,
):
    """Devuelve (nombre, año, mes, tickets) para reconstrucción en Service.

    Usa los filtros existentes del dashboard antes de agrupar para que coincida
    con los demás indicadores y nunca multiplique filas mediante joins.
    """
    anio = func.year(fecha)
    mes = func.month(fecha)
    nombre = normalizar_resolutor(resolutor)

    base = (
        select(
            nombre.label("nombre_resolutor"),
            anio.label("anio"),
            mes.label("mes"),
        )
        .select_from(modelo)
        .where(fecha.isnot(None))
    )

    datos = aplicar_filtros(base, filtros).subquery()

    consulta = (
        select(
            datos.c.nombre_resolutor,
            datos.c.anio,
            datos.c.mes,
            func.count().label("tickets"),
        )
        .select_from(datos)
        .group_by(
            datos.c.nombre_resolutor,
            datos.c.anio,
            datos.c.mes
        )
        .order_by(
            datos.c.anio,
            datos.c.mes,
            datos.c.nombre_resolutor
        )
    )

    return db.execute(consulta).mappings().all()