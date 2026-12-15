from app.core.grupos_resolutores import grupos_resolutores
from app.repositories.resolutor_dashboard_repository import (
    normalizar_resolutor,
    obtener_nombres_resolutores as _nombres_resolutores,
    consultar_rendimiento_resolutores,
)
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import (Date, Integer, case, cast, delete, func,insert,select,)
from sqlalchemy.orm import Session
from app.models.requirement_consolidated_model import (RequirementConsolidated,stg_requirement_consolidated_table,)
from app.schemas.consolidated_import_schema import RequirementConsolidatedDashboardFilters
from app.models.tickets_manual_updates import TicketsManualUpdate

# UTILIDAD
def _dataframe_a_registros(df: pd.DataFrame):
    df_sql = df.copy()
    df_sql = df_sql.astype(object).where(pd.notna(df_sql), None)
    return df_sql.to_dict(orient="records")

# STAGING
def limpiar_staging(db: Session):
    db.execute(delete(stg_requirement_consolidated_table))

def cargar_staging(db: Session,df: pd.DataFrame):
    columnas_staging = [
        columna.name
        for columna
        in stg_requirement_consolidated_table.columns
    ]

    faltantes = [
        columna
        for columna in columnas_staging
        if columna not in df.columns
    ]

    if faltantes:
        raise ValueError(f"Faltan columnas para staging: {faltantes}")

    df_staging = df[columnas_staging].copy()
    registros = _dataframe_a_registros(df_staging)

    if registros:
        tamano_lote = 500

        for inicio in range(0,len(registros),tamano_lote):
            lote = registros[inicio:inicio + tamano_lote]
            db.execute(insert(stg_requirement_consolidated_table),lote)

    return len(registros)

# CONSULTAS
def obtener_staging(db: Session):
    consulta = select(stg_requirement_consolidated_table)
    return pd.read_sql(consulta,db.connection())

def obtener_oficial(db: Session):
    columnas = [
        RequirementConsolidated.__table__.c[columna.name]
        for columna in stg_requirement_consolidated_table.columns
    ]
    consulta = (
        select(*columnas)
        .select_from(
            RequirementConsolidated.__table__.join(
                stg_requirement_consolidated_table,
                RequirementConsolidated.Ticket_ID == stg_requirement_consolidated_table.c.Ticket_ID
            )
        )
    )
    return pd.read_sql(consulta,db.connection())

# INSERT
def insertar_nuevos(db: Session,df: pd.DataFrame):
    if df.empty:
        return 0
    registros = _dataframe_a_registros(df)
    db.execute(insert(RequirementConsolidated.__table__), registros)
    return len(registros)

# UPDATE
def actualizar_modificados(db: Session,df: pd.DataFrame):
    if df.empty:
        return 0
    registros = _dataframe_a_registros(df)
    db.bulk_update_mappings(RequirementConsolidated, registros)
    return len(registros)

def contar_total(db: Session):
    return db.query(func.count()).select_from(RequirementConsolidated).scalar() or 0

#-------------------------------------------------------------

#Metodos globales

# Normalizar proyecto de SQL Server
def normalizar_proyecto(modelo=RequirementConsolidated):
    return func.coalesce(
        func.nullif(
            func.trim(modelo.Proyecto),
            ""
        ),
        "Sin especificar"
    )


# Normalizar lista de proyectos excluidos
def normalizar_proyectos_excluidos(proyectos):
    if not proyectos:
        return []

    if isinstance(proyectos, str):
        proyectos = [proyectos]

    resultado = []
    vistos = set()

    for valor in proyectos:
        if not isinstance(valor, str):
            continue

        nombre = valor.strip()

        if not nombre:
            continue

        clave = nombre.casefold()

        if clave not in vistos:
            resultado.append(nombre)
            vistos.add(clave)

    return resultado


# Aplicar filtros del dashboard
def aplicar_filtros_dashboard(
    consulta,
    filtros: RequirementConsolidatedDashboardFilters
):
    # Fecha desde
    if filtros.desde:
        consulta = consulta.where(
            RequirementConsolidated.Fecha_Apertura >= filtros.desde
        )

    # Fecha hasta
    if filtros.hasta:
        consulta = consulta.where(
            RequirementConsolidated.Fecha_Apertura <
            filtros.hasta + timedelta(days=1)
        )

    # Prioridad
    if filtros.prioridad:
        consulta = consulta.where(
            RequirementConsolidated.Prioridad == filtros.prioridad
        )

    # Motivo de estado
    if filtros.motivo_estado:
        consulta = consulta.where(
            RequirementConsolidated.Motivo_Estado == filtros.motivo_estado
        )

    # Motivo de resolución
    if filtros.motivo_resolucion:
        consulta = consulta.where(
            RequirementConsolidated.Motivo_Resolucion ==
            filtros.motivo_resolucion
        )

    # Grupo resolutor
    grupos = grupos_resolutores(filtros.grupo_resolutor)
    if grupos:
        consulta = consulta.where(
            func.trim(RequirementConsolidated.Grupo_Resolutor).in_(grupos)
        )

    # Proyecto individual
    if filtros.proyecto is not None and filtros.proyecto.strip():
        consulta = consulta.where(
            normalizar_proyecto() == filtros.proyecto.strip()
        )

    # NUEVO: Proyectos excluidos
    excluidos = normalizar_proyectos_excluidos(
        filtros.proyectos_excluidos
    )

    if excluidos:
        consulta = consulta.where(
            normalizar_proyecto().notin_(excluidos)
        )

    # Filtro dinámico por mes
    if filtros.periodo:
        inicio_mes, fin_mes = obtener_rango_periodo(
            filtros.periodo
        )

        consulta = consulta.where(
            RequirementConsolidated.Fecha_Apertura >= inicio_mes,
            RequirementConsolidated.Fecha_Apertura < fin_mes
        )

    # Filtro dinámico por varios tipos
    tipos = normalizar_tipos_requerimiento(
        filtros.tipo_requerimiento
    )

    if tipos:
        consulta = consulta.where(
            func.lower(
                normalizar_tipo_requerimiento()
            ).in_(tipos)
        )
        

    # FILTRO DINAMICO POR TICKET ID
    if filtros.ticket_id and filtros.ticket_id.strip():

        consulta = consulta.where(
            RequirementConsolidated.Ticket_ID ==
            filtros.ticket_id.strip()
        )


    # PRD 06 - filtro dinámico por resolutor, consistente con Incidentes Consolidados.
    if filtros.nombre_resolutor and filtros.nombre_resolutor.strip():
        consulta = consulta.where(
            normalizar_resolutor(RequirementConsolidated.Nombre_Resolutor) == filtros.nombre_resolutor.strip()
        )

    return consulta


# Normalizar lista de tipos seleccionados
def normalizar_tipos_requerimiento(tipos_requerimiento):
    if tipos_requerimiento is None:
        return []

    if isinstance(tipos_requerimiento, str):
        tipos_requerimiento = [tipos_requerimiento]

    resultado = []
    vistos = set()

    for valor in tipos_requerimiento:
        if not isinstance(valor, str):
            continue

        limpio = valor.strip()

        if not limpio:
            continue

        clave = limpio.lower()

        if clave not in vistos:
            resultado.append(clave)
            vistos.add(clave)

    return resultado


# Normalizar tipo de requerimiento de SQL Server
def normalizar_tipo_requerimiento():
    return func.coalesce(
        func.nullif(
            func.trim(
                RequirementConsolidated.Categorizacion_Nivel_3
            ),
            ""
        ),
        "Sin especificar"
    )


# Obtener inicio y fin del mes seleccionado
def obtener_rango_periodo(periodo: str):
    inicio = date.fromisoformat(f"{periodo}-01")

    if inicio.month == 12:
        fin = date(inicio.year + 1, 1, 1)
    else:
        fin = date(inicio.year, inicio.month + 1, 1)

    return inicio, fin



def obtener_kpis(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters
):
    proyecto_col = func.nullif(
        func.trim(RequirementConsolidated.Proyecto),
        ""
    )

    consulta = (
        select(
            func.count().label("total_tickets"),

            func.count(
                func.distinct(proyecto_col)
            ).label("total_proyectos"),

            func.sum(
                case(
                    (
                        RequirementConsolidated.Prioridad.in_(
                            ["1-Critical"]
                        ),
                        1
                    ),
                    else_=0
                )
            ).label("alta_criticidad")
        )
        .select_from(RequirementConsolidated)
    )

    consulta = aplicar_filtros_dashboard(
        consulta,
        filtros
    )

    return db.execute(consulta).mappings().one()



def obtener_opciones_filtros(db: Session):
    consulta_fechas = select(
        func.min(RequirementConsolidated.Fecha_Apertura).label("fecha_min"),
        func.max(RequirementConsolidated.Fecha_Apertura).label("fecha_max"),
    )

    fechas = db.execute(consulta_fechas).mappings().one()

    def obtener_opciones(columna):
        valor = func.trim(columna)

        consulta = (
            select(valor)
            .where(columna.isnot(None),valor != "")
            .distinct()
            .order_by(valor)
        )

        return db.execute(consulta).scalars().all()

    return {
        "fecha_min": fechas["fecha_min"],
        "fecha_max": fechas["fecha_max"],
        "prioridades": obtener_opciones(RequirementConsolidated.Prioridad),
        "motivos_estado": obtener_opciones(RequirementConsolidated.Motivo_Estado),
        "motivos_resolucion": obtener_opciones(RequirementConsolidated.Motivo_Resolucion),
        "grupos_resolutores": obtener_opciones(RequirementConsolidated.Grupo_Resolutor),
        "proyectos": obtener_opciones(RequirementConsolidated.Proyecto),
        "nombres_resolutores": obtener_nombres_resolutores(db),
    }    
    
    
    
#-------------------------------------------------------------

#Volumen Mensual de Requerimientos
def obtener_volumen_mensual(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters
):
    anio = func.year(
        RequirementConsolidated.Fecha_Apertura
    )

    mes = func.month(
        RequirementConsolidated.Fecha_Apertura
    )

    consulta = (
        select(
            anio.label("anio"),
            mes.label("mes"),
            func.count().label("tickets")
        )
        .select_from(RequirementConsolidated)
        .where(
            RequirementConsolidated.Fecha_Apertura.isnot(None)
        )
        .group_by(anio, mes)
        .order_by(anio, mes)
    )

    consulta = aplicar_filtros_dashboard(
        consulta,
        filtros
    )

    return db.execute(consulta).all()



# Explorador por Proyectos
def obtener_proyectos(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters
):
    proyecto_col = normalizar_proyecto()

    consulta_base = (
        select(
            proyecto_col.label("proyecto")
        )
        .select_from(RequirementConsolidated)
    )

    consulta_base = aplicar_filtros_dashboard(
        consulta_base,
        filtros
    )

    datos = consulta_base.subquery()

    consulta = (
        select(
            datos.c.proyecto,
            func.count().label("cantidad")
        )
        .select_from(datos)
        .group_by(datos.c.proyecto)
        .order_by(
            func.count().desc(),
            datos.c.proyecto.asc()
        )
    )

    return db.execute(consulta).mappings().all()


#Distribución por Tipo de Requerimiento
def obtener_tipos(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters,
    limite: int = 10,
    *,
    solo_dba: bool = False
):
    tipo = normalizar_tipo_requerimiento()

    consulta_base = (
        select(
            tipo.label("tipo")
        )
        .select_from(RequirementConsolidated)
    )

    consulta_base = aplicar_filtros_dashboard(
        consulta_base,
        filtros
    )

    # El ranking interno de Ocupabilidad conserva su alcance DBA.
    if solo_dba:
        consulta_base = consulta_base.where(
            func.trim(RequirementConsolidated.Grupo_Resolutor) == _OCUPABILIDAD_GRUPO
        )

    datos = consulta_base.subquery()

    tipo_normalizado = func.lower(
        datos.c.tipo
    )

    consulta = (
        select(
            func.min(
                datos.c.tipo
            ).label("tipo_requerimiento"),

            func.count().label("cantidad")
        )
        .select_from(datos)
        .group_by(tipo_normalizado)
        .order_by(
            func.count().desc(),
            func.min(datos.c.tipo).asc()
        )
        .limit(limite)
    )

    return db.execute(consulta).mappings().all()


# Distribución por Prioridad
def obtener_prioridades(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters
):
    prioridad_col = func.coalesce(
        func.nullif(
            func.trim(RequirementConsolidated.Prioridad),
            ""
        ),
        "Sin especificar"
    )

    consulta_base = (
        select(
            prioridad_col.label("prioridad")
        )
        .select_from(RequirementConsolidated)
    )

    consulta_base = aplicar_filtros_dashboard(
        consulta_base,
        filtros
    )

    datos = consulta_base.subquery()

    consulta = (
        select(
            datos.c.prioridad,
            func.count().label("cantidad")
        )
        .select_from(datos)
        .group_by(datos.c.prioridad)
        .order_by(
            func.count().desc(),
            datos.c.prioridad.asc()
        )
    )

    return db.execute(consulta).mappings().all()



# Top 10: Tickets por Proyecto y Mes
def obtener_top_proyectos_mensual(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters
):
    anio = func.year(
        RequirementConsolidated.Fecha_Apertura
    )

    mes = func.month(
        RequirementConsolidated.Fecha_Apertura
    )

    proyecto_col = normalizar_proyecto()

    consulta_base = (
        select(
            proyecto_col.label("proyecto"),
            anio.label("anio"),
            mes.label("mes")
        )
        .select_from(RequirementConsolidated)
        .where(
            RequirementConsolidated.Fecha_Apertura.isnot(None)
        )
    )

    consulta_base = aplicar_filtros_dashboard(
        consulta_base,
        filtros
    )

    datos = consulta_base.subquery()

    consulta = (
        select(
            datos.c.proyecto,
            datos.c.anio,
            datos.c.mes,
            func.count().label("tickets")
        )
        .select_from(datos)
        .group_by(
            datos.c.proyecto,
            datos.c.anio,
            datos.c.mes
        )
        .order_by(
            datos.c.anio,
            datos.c.mes,
            datos.c.proyecto
        )
    )

    return db.execute(consulta).mappings().all()



# N.º de Requerimientos por Prioridad
def obtener_prioridad_mensual(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters
):
    anio = func.year(
        RequirementConsolidated.Fecha_Apertura
    )

    mes = func.month(
        RequirementConsolidated.Fecha_Apertura
    )

    prioridad_col = func.coalesce(
        func.nullif(
            func.trim(RequirementConsolidated.Prioridad),
            ""
        ),
        "Sin especificar"
    )

    consulta_base = (
        select(
            anio.label("anio"),
            mes.label("mes"),
            prioridad_col.label("prioridad")
        )
        .select_from(RequirementConsolidated)
        .where(
            RequirementConsolidated.Fecha_Apertura.isnot(None)
        )
    )

    consulta_base = aplicar_filtros_dashboard(
        consulta_base,
        filtros
    )

    datos = consulta_base.subquery()

    consulta = (
        select(
            datos.c.anio,
            datos.c.mes,
            datos.c.prioridad,
            func.count().label("cantidad")
        )
        .select_from(datos)
        .group_by(
            datos.c.anio,
            datos.c.mes,
            datos.c.prioridad
        )
        .order_by(
            datos.c.anio,
            datos.c.mes
        )
    )

    return db.execute(consulta).mappings().all()


# TABLA PAGINADA - DETALLE DE TICKETS REQUERIMIENTOS CONSOLIDADOS

def obtener_tickets(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters,
    pagina: int = 1,
    tamano: int = 10
):

    # 1. CONTAR LOS TICKETS QUE CUMPLEN LOS FILTROS
    consulta_total = (
        select(func.count())
        .select_from(RequirementConsolidated)
    )

    consulta_total = aplicar_filtros_dashboard(
        consulta_total,
        filtros
    )

    total = db.execute(
        consulta_total
    ).scalar_one()

    # 2. CALCULAR DESPLAZAMIENTO
    inicio = (pagina - 1) * tamano

    # 3. OBTENER TODAS LAS COLUMNAS DEL MODELO
    consulta = (
        select(*RequirementConsolidated.__table__.columns)
        .select_from(RequirementConsolidated)
    )

    # 4. APLICAR LOS FILTROS DEL DASHBOARD
    consulta = aplicar_filtros_dashboard(
        consulta,
        filtros
    )

    # 5. ORDENAR Y PAGINAR DESDE SQL SERVER
    consulta = (
        consulta
        .order_by(
            RequirementConsolidated.Fecha_Apertura.desc(),
            RequirementConsolidated.Ticket_ID.desc()
        )
        .offset(inicio)
        .limit(tamano)
    )

    # 6. OBTENER SOLO LOS REGISTROS DE LA PAGINA
    resultados = db.execute(
        consulta
    ).mappings().all()

    tickets = [
        dict(row)
        for row in resultados
    ]

    return {
        "tickets": tickets,
        "total": total
    }



# INDICADORES PRODUCTIVIDAD - REQUERIMIENTOS CONSOLIDADOS

def obtener_productividad_proyectos(db: Session, filtros: RequirementConsolidatedDashboardFilters, limite_grafico: int = 10):
    proyecto = normalizar_proyecto()
    resolutor = func.nullif(func.trim(RequirementConsolidated.Nombre_Resolutor), "")
    consulta_base = select(
        RequirementConsolidated.Ticket_ID.label("ticket_id"),
        proyecto.label("proyecto"),
        resolutor.label("resolutor"),
        cast(RequirementConsolidated.Fecha_Apertura, Date).label("fecha"),
    ).select_from(RequirementConsolidated)
    datos = aplicar_filtros_dashboard(consulta_base, filtros).subquery()

    consulta_resumen = (
        select(
            datos.c.proyecto,
            func.count(func.distinct(datos.c.ticket_id)).label("total_tickets"),
            func.count(func.distinct(datos.c.resolutor)).label("resolutores_distintos"),
        )
        .group_by(datos.c.proyecto)
        .order_by(func.count(func.distinct(datos.c.ticket_id)).desc(), datos.c.proyecto)
    )
    proyectos = [dict(fila) for fila in db.execute(consulta_resumen).mappings().all()]
    rango = db.execute(select(func.min(datos.c.fecha), func.max(datos.c.fecha))).one()

    seleccionados = [fila["proyecto"] for fila in proyectos[:limite_grafico]]
    diarios = []
    if seleccionados:
        consulta_diaria = (
            select(
                datos.c.proyecto,
                datos.c.fecha,
                func.count(func.distinct(datos.c.ticket_id)).label("tickets"),
            )
            .where(datos.c.proyecto.in_(seleccionados))
            .group_by(datos.c.proyecto, datos.c.fecha)
            .order_by(datos.c.fecha, datos.c.proyecto)
        )
        diarios = [dict(fila) for fila in db.execute(consulta_diaria).mappings().all()]

    return {
        "proyectos": proyectos,
        "diarios": diarios,
        "fecha_min": rango[0],
        "fecha_max": rango[1],
    }


def obtener_dotacion_resolutores(db: Session, filtros: RequirementConsolidatedDashboardFilters):
    modelo = RequirementConsolidated
    resolutor = func.nullif(func.trim(modelo.Nombre_Resolutor), "")
    base = select(
        modelo.Ticket_ID.label("ticket_id"),
        normalizar_proyecto().label("proyecto"),
        resolutor.label("resolutor"),
        func.year(modelo.Fecha_Apertura).label("anio"),
        func.month(modelo.Fecha_Apertura).label("mes"),
    ).select_from(modelo)
    datos = aplicar_filtros_dashboard(base, filtros).subquery()

    consulta = (
        select(
            datos.c.anio,
            datos.c.mes,
            datos.c.proyecto,
            datos.c.resolutor,
            func.count(func.distinct(datos.c.ticket_id)).label("tickets"),
        )
        .group_by(datos.c.anio, datos.c.mes, datos.c.proyecto, datos.c.resolutor)
        .order_by(datos.c.anio, datos.c.mes, datos.c.proyecto, datos.c.resolutor)
    )
    return [dict(fila) for fila in db.execute(consulta).mappings().all()]


# ===============================================================
# ALCANCE 3 - ATENCIÓN PARALELA (SOLO CONSOLIDADOS)
# ===============================================================
def obtener_atencion_paralela(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters,
    fecha_inicio=None,
    fecha_fin_exclusiva=None,
    resolutor: str | None = None,
):
    """Obtiene intervalos válidos que intersectan el período solicitado.

    Las fechas y ticket_id no se aplican como filtros de apertura:
    necesitamos incluir tickets abiertos antes del período y otros
    tickets del mismo resolutor para comprobar coincidencias.
    """
    modelo = RequirementConsolidated
    resolutor_limpio = func.nullif(func.trim(modelo.Nombre_Resolutor), "")
    proyecto_limpio = normalizar_proyecto()

    consulta = select(
        modelo.Ticket_ID.label("ticket_id"),
        proyecto_limpio.label("proyecto"),
        resolutor_limpio.label("resolutor"),
        modelo.Fecha_Apertura.label("fecha_apertura"),
        modelo.Fecha_Resolucion.label("fecha_resolucion"),
    ).select_from(modelo)

    filtros_sin_fechas = filtros.model_copy(update={
        "desde": None,
        "hasta": None,
        "periodo": None,
        "ticket_id": None,
    })
    consulta = aplicar_filtros_dashboard(consulta, filtros_sin_fechas)
    consulta = consulta.where(
        resolutor_limpio.isnot(None),
        modelo.Fecha_Resolucion.isnot(None),
        modelo.Fecha_Resolucion > modelo.Fecha_Apertura,
    )

    if fecha_inicio is not None:
        consulta = consulta.where(modelo.Fecha_Resolucion > fecha_inicio)
    if fecha_fin_exclusiva is not None:
        consulta = consulta.where(modelo.Fecha_Apertura < fecha_fin_exclusiva)
    if resolutor and resolutor.strip():
        consulta = consulta.where(
            func.lower(resolutor_limpio) == resolutor.strip().lower()
        )

    consulta = consulta.order_by(
        resolutor_limpio, modelo.Fecha_Apertura, modelo.Ticket_ID
    )
    return db.execute(consulta).mappings().all()



# ============================================================
# ALCANCE 4 - ACTUALIZACIONES MANUALES
# ============================================================



def obtener_actualizaciones_manuales(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters,
    pagina: int = 1,
    tamano: int = 25,
    limite_grafico: int = 10,
    resolutor: str | None = None
):
    """
    Obtiene el ranking de resolutores asignados a tickets
    presentes en el reporte de modificaciones manuales.

    - Solo Service Request.
    - JOIN por Ticket_ID con requirement_consolidated.
    - Filtros globales sobre requirement_consolidated.
    - Datos de resolutor y grupo desde tickets_manual_updates.
    - Conteos de Ticket_ID distintos.
    - Paginación ejecutada en SQL Server.
    """

    manual = TicketsManualUpdate
    consolidado = RequirementConsolidated

    nombre_original = func.nullif(
        func.trim(manual.Nombre_Resolutor),
        ""
    )

    grupo_original = func.nullif(
        func.trim(manual.Grupo_Resolutor),
        ""
    )

    # --------------------------------------------------------
    # 1. BASE DE TICKETS RELACIONADOS
    # --------------------------------------------------------

    consulta_base = (
        select(
            manual.Ticket_ID.label("ticket_id"),
            nombre_original.label("resolutor_original"),
            grupo_original.label("grupo_original"),
            normalizar_proyecto().label("proyecto")
        )
        .select_from(manual)
        .join(
            consolidado,
            consolidado.Ticket_ID == manual.Ticket_ID
        )
        .where(
            func.lower(
                func.trim(manual.Ticket_type)
            ) == "service request"
        )
    )

    # Reutilizamos todos los filtros del dashboard:
    # fechas, prioridad, motivo_estado, motivo_resolucion,
    # grupo_resolutor, proyecto, período, tipos y exclusiones.
    consulta_base = aplicar_filtros_dashboard(
        consulta_base,
        filtros
    )

    # --------------------------------------------------------
    # 2. FILTRO OPCIONAL POR RESOLUTOR DEL EXCEL
    # --------------------------------------------------------

    if resolutor and resolutor.strip():

        nombre_filtro = resolutor.strip()

        if nombre_filtro.casefold() == "sin especificar":
            consulta_base = consulta_base.where(
                nombre_original.is_(None)
            )
        else:
            consulta_base = consulta_base.where(
                func.lower(nombre_original)
                == nombre_filtro.lower()
            )

    datos = consulta_base.subquery()

    resolutor_normalizado = func.coalesce(
        datos.c.resolutor_original,
        "Sin especificar"
    )

    grupo_normalizado = func.coalesce(
        datos.c.grupo_original,
        "Sin especificar"
    )

    # --------------------------------------------------------
    # 3. RESUMEN GENERAL
    # --------------------------------------------------------

    consulta_resumen = select(

        func.count(
            func.distinct(datos.c.ticket_id)
        ).label("total_tickets"),

        func.count(
            func.distinct(
                func.lower(datos.c.resolutor_original)
            )
        ).label("total_resolutores"),

        func.count(
            func.distinct(
                func.lower(datos.c.grupo_original)
            )
        ).label("total_grupos"),

        func.count(
            func.distinct(datos.c.proyecto)
        ).label("total_proyectos"),

        func.count(
            func.distinct(
                case(
                    (
                        datos.c.resolutor_original.is_(None),
                        datos.c.ticket_id
                    ),
                    else_=None
                )
            )
        ).label("tickets_sin_resolutor")
    )

    resumen = dict(
        db.execute(
            consulta_resumen
        ).mappings().one()
    )

    # --------------------------------------------------------
    # 4. AGRUPAR POR GRUPO Y RESOLUTOR
    # --------------------------------------------------------

    agrupacion = (
        select(
            grupo_normalizado.label("grupo_resolutor"),
            resolutor_normalizado.label("resolutor"),

            func.count(
                func.distinct(datos.c.ticket_id)
            ).label("tickets"),

            func.count(
                func.distinct(datos.c.proyecto)
            ).label("proyectos")
        )
        .group_by(
            datos.c.grupo_original,
            datos.c.resolutor_original
        )
        .subquery()
    )


    # --------------------------------------------------------
    # 5. TOTAL DE FILAS PARA PAGINACIÓN
    # --------------------------------------------------------

    total = int(
        db.execute(
            select(func.count())
            .select_from(agrupacion)
        ).scalar_one()
    )

    # --------------------------------------------------------
    # 6. ORDENAMIENTO COMPARTIDO
    # --------------------------------------------------------

    orden = (
        agrupacion.c.tickets.desc(),
        agrupacion.c.grupo_resolutor.asc(),
        agrupacion.c.resolutor.asc()
    )

    # --------------------------------------------------------
    # 7. GRÁFICO TOP N
    # --------------------------------------------------------

    consulta_grafico = (
        select(agrupacion)
        .order_by(*orden)
        .limit(limite_grafico)
    )

    grafico = [
        dict(fila)
        for fila in db.execute(
            consulta_grafico
        ).mappings().all()
    ]

    # --------------------------------------------------------
    # 8. TABLA PAGINADA
    # --------------------------------------------------------

    desplazamiento = (pagina - 1) * tamano

    consulta_tabla = (
        select(agrupacion)
        .order_by(*orden)
        .offset(desplazamiento)
        .limit(tamano)
    )

    items = [
        dict(fila)
        for fila in db.execute(
            consulta_tabla
        ).mappings().all()
    ]

    # --------------------------------------------------------
    # 9. RESULTADO
    # --------------------------------------------------------

    return {
        "resumen": resumen,
        "grafico": grafico,
        "items": items,
        "total": total
    }



# PRD 06 - resolutores (misma semántica y filtros que los KPIs del módulo).
def obtener_nombres_resolutores(db: Session) -> list[str]:
    return _nombres_resolutores(db, RequirementConsolidated.Nombre_Resolutor)


def obtener_rendimiento_resolutores(db: Session, filtros: RequirementConsolidatedDashboardFilters):
    return consultar_rendimiento_resolutores(
        db,
        filtros,
        modelo=RequirementConsolidated,
        fecha=RequirementConsolidated.Fecha_Apertura,
        resolutor=RequirementConsolidated.Nombre_Resolutor,
        aplicar_filtros=aplicar_filtros_dashboard,
    )

# ===============================================================
# OCUPABILIDAD DBA - TICKETS Y HORAS POR TIPO Y PROYECTO
# ===============================================================
from decimal import Decimal
from sqlalchemy import Numeric, literal, Unicode, and_, or_, union_all
from sqlalchemy.dialects.mssql import NVARCHAR
from app.models.tickets_report_times_model import TicketReportTime
from app.models.project_catalog_model import ProjectCatalog

_OCUPABILIDAD_GRUPO = "BASE DE DATOS Y EBS"
_OCUPABILIDAD_SR = "Service Request"


def obtener_rango_ocupabilidad(db: Session, filtros: RequirementConsolidatedDashboardFilters):
    """Rango común inclusive, independiente de las categorías seleccionadas."""
    desde, hasta = filtros.desde, filtros.hasta
    if filtros.periodo:
        inicio, fin = obtener_rango_periodo(filtros.periodo)
        desde = max(desde, inicio) if desde else inicio
        ultimo = fin - timedelta(days=1)
        hasta = min(hasta, ultimo) if hasta else ultimo
    if desde is None or hasta is None:
        r = RequirementConsolidated
        t = TicketReportTime
        rangos = [
            db.execute(select(func.min(cast(r.Fecha_Apertura, Date)),
                              func.max(cast(r.Fecha_Apertura, Date)))
                       .where(func.trim(r.Grupo_Resolutor) == _OCUPABILIDAD_GRUPO)).one(),
            db.execute(select(func.min(cast(t.Action_Start_Date, Date)),
                              func.max(cast(t.Action_Start_Date, Date)))
                       .where(func.trim(t.Grupo_Resolutor) == _OCUPABILIDAD_GRUPO)).one(),
        ]
        minimos = [fila[0] for fila in rangos if fila[0] is not None]
        maximos = [fila[1] for fila in rangos if fila[1] is not None]
        desde = desde or (min(minimos) if minimos else None)
        hasta = hasta or (max(maximos) if maximos else None)
    if desde is None or hasta is None or desde > hasta:
        return None, None
    return desde, hasta


# Reglas V3: transcripción literal de CANVIA_Filtro_Real_Inclusion_Exclusion_DBA_V3.sql.
# Una regla exige TODOS sus patrones (AND); las reglas de cada clase son OR.
# Validación genérica deshabilitada, igual que @IncluirValidacionGenerica = 0.
_OCUP_V3_REGLAS = {
    'validacion de servicios bd': {
        'I': (
            ('Validación de servicios', ('% valid%', '% servicio%')),
            ('Validación de instancia', ('% valid%', '% instancia%')),
            ('Validación de base de datos', ('% valid%', '% base%', '% dato%')),
            ('Validación de BD', ('% valid%', '% bd %')),
            ('Verificación de servicios', ('% verific%', '% servicio%')),
            ('Validación de disponibilidad', ('% valid%', '% disponibil%')),
            ('Verificación de disponibilidad', ('% verific%', '% disponibil%')),
            ('Estado de servicios', ('% estado%', '% servicio%')),
            ('Servicios activos', ('% servicio%', '% activo%')),
            ('Servicios activas', ('% servicio%', '% activa %')),
            ('Servicios activas plural', ('% servicio%', '% activas %')),
            ('Servicios iniciados', ('% servicio%', '% iniciad%')),
            ('Servicios arriba', ('% servicio%', '% arriba%')),
            ('Servicios operativos', ('% servicio%', '% operativ%')),
            ('Instancia operativa', ('% instancia%', '% operativ%')),
            ('Base de datos disponible', ('% base%', '% dato%', '% disponib%')),
            ('Verificación de conexión', ('% verific%', '% conex%')),
            ('Validación de conectividad', ('% valid%', '% conect%')),
            ('Estado de instancia', ('% estado%', '% instancia%')),
            ('Sincronización de bases de datos', ('% sincroniz%', '% base%', '% dato%')),
            ('Replicación de bases de datos', ('% replic%', '% base%', '% dato%')),
            ('Data Guard', ('% data%', '% guard%')),
            ('Log Shipping', ('% log%', '% shipping%')),
            ('Always On', ('% always on %',)),
            ('AlwaysOn', ('% alwayson %',)),
            ('BD online con jobs activos', ('% bd online %', '% job%', '% activo%')),
            ('BD online con réplicas', ('% bd online %', '% replic%', '% funcion%')),
        ),
        'E': (
            ('Mantenimiento de estadísticas', ('% manten%', '% estadistic%')),
            ('Revisión de estadísticas', ('% revis%', '% estadistic%')),
            ('Ejecución de estadísticas', ('% ejecut%', '% estadistic%')),
            ('Actualización de estadísticas', ('% actualiz%', '% estadistic%')),
            ('Revisión de índices', ('% revis%', '% indice%')),
            ('Tablespace', ('% tablespace%',)),
            ('TBS', ('% tbs %',)),
            ('Datafile', ('% datafile%',)),
            ('ASM', ('% asm %',)),
            ('Espacio en disco', ('% espacio%', '% disco%')),
            ('Low Disk Space', ('% low disk space %',)),
            ('Bloqueos', ('% bloque%',)),
            ('Rendimiento', ('% rendimiento%',)),
            ('Tuning', ('% tuning%',)),
            ('Optimización de consultas', ('% optimiz%', '% consulta%')),
            ('Backup', ('% backup%',)),
            ('Restore', ('% restore%',)),
            ('Recuperación de BD', ('% recuper%', '% bd %')),
            ('Recuperación de base de datos', ('% recuper%', '% base%', '% dato%')),
            ('Instalación', ('% instalaci%',)),
            ('Configuración', ('% configuraci%',)),
            ('Upgrade', ('% upgrade%',)),
            ('Parchado', ('% parch%',)),
            ('Desarrollo', ('% desarroll%',)),
            ('Desarrollo backend', ('% backend%',)),
            ('Desarrollo frontend', ('% frontend%',)),
            ('Desarrollo fronted', ('% fronted%',)),
            ('Desarrollo chatbot', ('% chatbot%',)),
            ('Inteligencia artificial', ('% inteligencia%', '% artificial%')),
            ('IA', ('% ia %',)),
            ('Dashboard', ('% dashboard%',)),
            ('Implementación de métricas', ('% implement%', '% metric%')),
            ('Automatización', ('% automatizaci%',)),
            ('Reunión', ('% reunion%',)),
            ('Coordinación', ('% coordinaci%',)),
            ('Daily de Cloud DBA', ('% daily%', '% cloud%', '% dba %')),
        ),
    },
    'consulta de usuario en bd': {
        'I': (
            ('Consulta de usuario en BD', ('% consulta%', '% usuario%')),
            ('Validación de usuario', ('% valid%', '% usuario%')),
            ('Verificación de existencia de usuario', ('% verific%', '% exist%', '% usuario%')),
            ('Búsqueda de usuario', ('% busc%', '% usuario%')),
            ('Creación de usuario', ('% crea%', '% usuario%')),
            ('Alta de usuario', ('% alta%', '% usuario%')),
            ('Baja de usuario', ('% baja%', '% usuario%')),
            ('Eliminación de usuario', ('% elimin%', '% usuario%')),
            ('Modificación de usuario', ('% modific%', '% usuario%')),
            ('Desbloqueo de usuario', ('% desbloq%', '% usuario%')),
            ('Bloqueo de usuario', ('% bloque%', '% usuario%')),
            ('Cambio de contraseña', ('% cambi%', '% contrase%')),
            ('Reset de contraseña', ('% reset%', '% contrase%')),
            ('Asignación de permisos', ('% asign%', '% permiso%')),
            ('Otorgamiento de permisos', ('% otorg%', '% permiso%')),
            ('Revocación de permisos', ('% revoc%', '% permiso%')),
            ('Asignación de roles', ('% asign%', '% rol%')),
            ('Acceso a BD', ('% acceso%', '% bd %')),
            ('Acceso a base de datos', ('% acceso%', '% base%', '% dato%')),
            ('Habilitación de usuario', ('% habilit%', '% usuario%')),
            ('Validación de privilegios', ('% valid%', '% privilegi%')),
            ('Permisos sobre tablas', ('% permiso%', '% tabla%')),
            ('Permisos sobre esquemas', ('% permiso%', '% esquema%')),
            ('Permisos sobre objetos', ('% permiso%', '% objeto%')),
            ('Existencia de usuario', ('% usuario%', '% exist%')),
        ),
        'E': (
            ('Pase a producción', ('% pase%', '% producci%')),
            ('Deploy', ('% deploy%',)),
            ('Despliegue de aplicaciones', ('% desplieg%', '% aplicaci%')),
            ('Ejecución de scripts de actualización', ('% ejecut%', '% script%', '% actualiz%')),
            ('UPDATE masivo', ('% update%', '% masiv%')),
            ('Ejecución de jobs', ('% ejecut%', '% job%')),
            ('Monitoreo de BD', ('% monitore%', '% bd %')),
            ('Monitoreo de base de datos', ('% monitore%', '% base%', '% dato%')),
            ('Políticas de monitoreo', ('% politic%', '% monitore%')),
            ('Revisión de rendimiento', ('% revis%', '% rendimiento%')),
            ('Incidentes de BD', ('% incident%', '% bd %')),
            ('Incidentes de base de datos', ('% incident%', '% base%', '% dato%')),
            ('Problemas de conectividad', ('% problema%', '% conect%')),
            ('Validación de servicios', ('% valid%', '% servicio%')),
            ('Backup', ('% backup%',)),
            ('Respaldo', ('% respald%',)),
            ('Restore', ('% restore%',)),
            ('Restauración', ('% restaur%',)),
            ('Revisión de tablespaces', ('% revis%', '% tablespace%')),
            ('Revisión de TBS', ('% revis%', '% tbs %')),
            ('Revisión de espacio en disco', ('% revis%', '% espacio%', '% disco%')),
            ('Tareas Qlik', ('% tarea%', '% qlik%')),
            ('Configuración de servidores', ('% configur%', '% servidor%')),
            ('Acceso a Linux', ('% acceso%', '% servidor%', '% linux%')),
            ('Acceso a Windows', ('% acceso%', '% servidor%', '% windows%')),
            ('Validación de acceso PAM', ('% valid%', '% acceso%', '% pam %')),
            ('Reunión de soporte', ('% reunion%', '% soporte%')),
            ('Reunión de coordinación', ('% reunion%', '% coordinaci%')),
        ),
    },
    'checklist diario': {
        'I': (
        ),
        'E': (
            ('Reportes de ocupabilidad', ('% reporte%', '% ocupabilidad%')),
            ('Descarga de archivos para checklist', ('% descarg%', '% archivo%', '% checklist%')),
        ),
    },
    'checklist diario de bd': {
        'I': (
        ),
        'E': (
            ('Reportes de ocupabilidad', ('% reporte%', '% ocupabilidad%')),
            ('Descarga de archivos para checklist', ('% descarg%', '% archivo%', '% checklist%')),
        ),
    },
}

# La misma colación y separadores que el SQL V3 validado.
_OCUP_V3_COLACION = "Latin1_General_100_CI_AI"
_OCUP_V3_SEPARADORES = '.,;:!?()[]{}<>/\\|+-=*&#@$%^~`"\'\t\n\r\xa0¿¡–—…“”‘’'
_OCUP_V3_INCLUIDOS = ("candidatos", "sin_regla")


from sqlalchemy import text, table, column
from datetime import datetime, time
from time import perf_counter
import logging
from app.repositories.requirement_ocupabilidad_sql import SQL_BASE, DROP_TEMP

_OCUP_LOG = logging.getLogger(__name__)

def _ocup_v3_base_select(filtros, desde, hasta, filtro_pam):
    r = RequirementConsolidated
    p = ProjectCatalog
    fin = hasta + timedelta(days=1)
    h = table("#canvia_ocup_horas", column("ticket_id"))
    sin_fechas = filtros.model_copy(update={"desde": None, "hasta": None, "periodo": None})
    consulta = aplicar_filtros_dashboard(
        select(r.Ticket_ID.label("ticket_id"), r.Fecha_Apertura.label("apertura"),
               normalizar_tipo_requerimiento().label("tipo"),
               normalizar_proyecto().label("proyecto"),
               func.concat(cast(r.Descripcion, NVARCHAR(None)), literal(" ", type_=Unicode()),
                           cast(r.Detalle, NVARCHAR(None)), literal(" ", type_=Unicode()),
                           cast(r.Solucion, NVARCHAR(None))).label("texto"))
        .select_from(r).where(
            func.trim(r.Grupo_Resolutor) == _OCUPABILIDAD_GRUPO,
            or_(and_(r.Fecha_Apertura >= desde, r.Fecha_Apertura < fin),
                select(h.c.ticket_id).where(h.c.ticket_id == r.Ticket_ID).exists()),
        ), sin_fechas,
    )
    if filtro_pam not in ("todos", "con_pam", "sin_pam"):
        raise ValueError("Filtro PAM inválido")
    if filtro_pam != "todos":
        valor = "con pam" if filtro_pam == "con_pam" else "sin pam"
        consulta = consulta.where(select(p.Cliente).where(
            p.Cliente == normalizar_proyecto(),
            func.lower(func.trim(p.TipoPAM)) == valor,
        ).exists())
    return consulta


def obtener_datos_ocupabilidad(db: Session, filtros, desde, hasta, filtro_pam="todos"):
    if desde is None or hasta is None:
        return []
    conn = db.connection()
    inicio = perf_counter()
    consulta = _ocup_v3_base_select(filtros, desde, hasta, filtro_pam)
    compilada = consulta.compile(dialect=conn.dialect, compile_kwargs={"render_postcompile": True})
    parametros_base = tuple(compilada.params[k] for k in compilada.positiontup)
    reglas = []
    for tipo, clases in _OCUP_V3_REGLAS.items():
        for clase, items in clases.items():
            for _, patrones in items:
                reglas.append((tipo, clase, *patrones, *([None] * (3 - len(patrones)))))
    valores = ", ".join("(?, ?, ?, ?, ?)" for _ in reglas)
    parametros = (datetime.combine(desde, time.min),
                  datetime.combine(hasta + timedelta(days=1), time.min),
                  _OCUPABILIDAD_GRUPO, _OCUPABILIDAD_SR, _OCUP_V3_SEPARADORES,
                  *parametros_base, *(v for fila in reglas for v in fila))
    batch = DROP_TEMP + "\n" + SQL_BASE.replace("/*BASE_SELECT*/", str(compilada)).replace(
        "/*REGLAS_VALUES*/", valores) + "\n" + DROP_TEMP
    if len(parametros) > 2100:
        raise ValueError("Demasiados parámetros en la consulta de ocupabilidad.")
    nocount_original = bool(conn.execute(text("SELECT @@OPTIONS & 512")).scalar_one())
    cursor = conn.connection.cursor()
    try:
        cursor.execute(batch, *parametros)
        conjuntos = []
        while True:
            if cursor.description is not None:
                columnas = [c[0] for c in cursor.description]
                conjuntos.append([dict(zip(columnas, fila)) for fila in cursor.fetchall()])
            if not cursor.nextset():
                break
        if len(conjuntos) != 1:
            raise RuntimeError("El batch de ocupabilidad no devolvió el conjunto esperado.")
        resultado = conjuntos[0]
        _OCUP_LOG.info("[OCUP DBA SQL] PAM=%s | filas=%s | total=%.3fs",
                       filtro_pam, len(resultado), perf_counter() - inicio)
        return resultado
    except Exception:
        # Si el batch falla, desechar la conexión para no reutilizar tablas o SET residuales.
        conn.invalidate()
        raise
    finally:
        try:
            cursor.close()
        except Exception:
            if not conn.invalidated:
                conn.invalidate()
        if not conn.invalidated:
            try:
                conn.execute(text("SET NOCOUNT ON" if nocount_original else "SET NOCOUNT OFF")).close()
            except Exception:
                conn.invalidate()
                raise


def obtener_horas_torre_dba(db: Session, desde, hasta):
    """Denominador de toda la torre: todos los tipos, solo filtro temporal."""
    if desde is None or hasta is None:
        return Decimal(0)
    t = TicketReportTime
    return db.execute(select(func.sum(t.Horas)).where(
        func.trim(t.Grupo_Resolutor) == _OCUPABILIDAD_GRUPO,
        t.Action_Start_Date >= desde,
        t.Action_Start_Date < hasta + timedelta(days=1),
    )).scalar_one() or Decimal(0)


def obtener_textos_ocupabilidad(db: Session, filtros, desde, hasta, tipos_reglas):
    """Solo aperturas en el período, para revisión textual no excluyente."""
    if desde is None or hasta is None or not tipos_reglas:
        return []
    r = RequirementConsolidated
    consulta = select(normalizar_tipo_requerimiento().label("tipo"),
                      r.Descripcion.label("descripcion"), r.Detalle.label("detalle"),
                      r.Solucion.label("solucion")).select_from(r).where(
        func.trim(r.Grupo_Resolutor) == _OCUPABILIDAD_GRUPO,
        func.lower(normalizar_tipo_requerimiento()).in_(tipos_reglas),
    )
    filtro = filtros.model_copy(update={"desde": desde, "hasta": hasta, "periodo": None})
    return db.execute(aplicar_filtros_dashboard(consulta, filtro)).mappings().all()



