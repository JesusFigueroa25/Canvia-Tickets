from app.core.grupos_resolutores import grupos_resolutores
from app.services.consolidated_dashboard_cache import cached_consolidated_read
from app.core.cache_dependencies import invalidate_sources_safely_after_commit
from app.core.cache_coherence import commit_with_cache_coherence
from app.services.resolutor_dashboard_service import (construir_rendimiento_resolutores, construir_tickets_por_resolutor,)
from datetime import datetime
from sqlalchemy.orm import Session
from app.database.sqlserver import SQLServerSessionLocal, verificar_conexion_sqlserver
from app.etl.requirement_consolidated_etl import procesar_requirement_consolidated
from app.etl.change_detector import detectar_cambios
from app.repositories import (requirement_consolidated_repository,import_run_repository,)
from app.schemas.consolidated_import_schema import RequirementConsolidatedDashboardFilters
from datetime import date as _date, timedelta as _timedelta
from calendar import monthrange as _monthrange
from collections import defaultdict
from decimal import Decimal

def importar(db: Session,archivo,nombre_archivo=None):
    fecha_inicio = datetime.now()
    
    # 1. Validar conexión a SQL Server
    try:
        verificar_conexion_sqlserver(db)
    except Exception:
        db.rollback()
        raise ConnectionError(
            "No hay conexión con SQL Server. Verifique que esté conectado a la red de Canvia."
        ) from error
        
    try:
        # 2. Crear auditoría
        import_run = import_run_repository.crear(
            db=db,
            tipo="requirement_consolidated",
            nombre_archivo=nombre_archivo,
            fecha_inicio=fecha_inicio,
            sqlite_status="NO_APLICA",
            sqlserver_status="PROCESSING"
        )

        # 3. Ejecutar ETL
        archivo.seek(0)
        df, filas_excel, duplicados = procesar_requirement_consolidated(archivo)
        filas_procesadas = len(df)
        
        tickets_revisar = ["100-233513", "100-233514"]
        print("TICKETS DESPUÉS DEL ETL:")
        print(
            df.loc[
                df["Ticket_ID"].isin(tickets_revisar),
                ["Ticket_ID", "Fecha_Apertura", "Proyecto"]
            ].to_string(index=False)
        )

        # 4. STAGING - SQL SERVER
        requirement_consolidated_repository.limpiar_staging(db)
        filas_staging = requirement_consolidated_repository.cargar_staging(db,df)
        db.flush()

        # 5. COMPARACIÓN - SQL SERVER
        df_staging = requirement_consolidated_repository.obtener_staging(db)
        print("TICKETS EN STAGING:")
        print(
            df_staging.loc[
                df_staging["Ticket_ID"].isin(tickets_revisar),
                ["Ticket_ID", "Proyecto"]
            ].to_string(index=False)
        )
        
        df_oficial = requirement_consolidated_repository.obtener_oficial(db)
        resultado = detectar_cambios(df_staging,df_oficial)

        df_new = resultado["NEW"]
        print("TICKETS CLASIFICADOS COMO NUEVOS:")

        print(
            df_new.loc[
                df_new["Ticket_ID"].isin(tickets_revisar),
                ["Ticket_ID", "Proyecto"]
            ].to_string(index=False)
        )
        df_changed = resultado["CHANGED"]
        df_same = resultado["SAME"]

        #  6. INSERT - SQL SERVER
        nuevos = requirement_consolidated_repository.insertar_nuevos(db,df_new)
        
        # 7. UPDATE - SQL SERVER
        modificados = requirement_consolidated_repository.actualizar_modificados(db,df_changed)
        sin_cambios = len(df_same)

        # 8. COMPLETAR AUDITORÍA
        fecha_fin = datetime.now()

        import_run_repository.completar(
            db=db,
            import_run=import_run,
            fecha_fin=fecha_fin,
            filas_excel=filas_excel,
            filas_aceptadas=filas_staging,
            filas_rechazadas=max(filas_excel - filas_staging,0),
            nuevos=nuevos,
            modificados=modificados,
            sin_cambios=sin_cambios,
            sqlite_status="NO_APLICA",
            sqlserver_status="SUCCESS"
        )

        from sqlalchemy import select, text

        tabla = (
            requirement_consolidated_repository
            .RequirementConsolidated
            .__table__
        )

        print("TABLA ORM:", tabla.fullname)

        print(
            "CONEXIÓN SQL:",
            db.execute(
                text("SELECT @@SERVERNAME AS servidor, DB_NAME() AS bd")
            ).mappings().first()
        )

        print(
            "TICKETS GUARDADOS:",
            db.execute(
                select(tabla.c.Ticket_ID).where(
                    tabla.c.Ticket_ID.in_(tickets_revisar)
                )
            ).scalars().all()
        )

        # 9. CONFIRMAR TRANSACCIÓN
        commit_with_cache_coherence(db, "requirement_consolidated")
        invalidate_sources_safely_after_commit("requirement_consolidated")

    except Exception as error:

        db.rollback()

        try:
            import_run_error = import_run_repository.crear(
                db=db,
                tipo="requirement_consolidated",
                nombre_archivo=nombre_archivo,
                fecha_inicio=fecha_inicio,
                sqlite_status="NO_APLICA",
                sqlserver_status="ERROR"
            )

            import_run_repository.marcar_error(
                db=db,
                import_run=import_run_error,
                fecha_fin=datetime.now(),
                error=error,
                sqlite_status="NO_APLICA",
                sqlserver_status="ERROR"
            )

            db.commit()

        except Exception:
            db.rollback()

        raise

    return {
        "tipo": "requirement_consolidated",
        "tabla_staging": "stg_requirement_consolidated",
        "tabla_destino": "requirement_consolidated",
        "filas_excel": filas_excel,
        "filas_procesadas": filas_procesadas,
        "filas_staging": filas_staging,
        "duplicados": duplicados,
        "nuevos": nuevos,
        "modificados": modificados,
        "sin_cambios": sin_cambios,
        "mensaje": "Archivo procesado y cambios clasificados"
    }
    
def obtener_opciones_filtros(db: Session):
    resultado = requirement_consolidated_repository.obtener_opciones_filtros(db)

    fecha_min = resultado["fecha_min"]
    fecha_max = resultado["fecha_max"]

    return {
        "fecha_min": fecha_min.date() if fecha_min else None,
        "fecha_max": fecha_max.date() if fecha_max else None,
        "prioridades": resultado["prioridades"],
        "motivos_estado": resultado["motivos_estado"],
        "motivos_resolucion": resultado["motivos_resolucion"],
        "grupos_resolutores": resultado["grupos_resolutores"],
        "proyectos": resultado["proyectos"],
        "nombres_resolutores": resultado["nombres_resolutores"],
    }    


#KPIs
def obtener_kpis(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters
):
    resultado = requirement_consolidated_repository.obtener_kpis(
        db,
        filtros
    )

    total_tickets = resultado["total_tickets"] or 0
    total_proyectos = resultado["total_proyectos"] or 0
    alta_criticidad = resultado["alta_criticidad"] or 0

    porcentaje = (
        round(alta_criticidad * 100 / total_tickets, 2)
        if total_tickets
        else 0.0
    )

    return {
        "total_tickets": total_tickets,
        "total_proyectos": total_proyectos,
        "alta_criticidad": alta_criticidad,
        "porcentaje_alta_criticidad": porcentaje
    }


#Volumen Mensual de Requerimientos
def obtener_volumen_mensual(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters
):
    # 1. Obtener volumen mensual con todos los filtros aplicados
    resultados = (
        requirement_consolidated_repository.obtener_volumen_mensual(
            db,
            filtros
        )
    )

    meses = {
        1: "ENE",
        2: "FEB",
        3: "MAR",
        4: "ABR",
        5: "MAY",
        6: "JUN",
        7: "JUL",
        8: "AGO",
        9: "SEP",
        10: "OCT",
        11: "NOV",
        12: "DIC"
    }

    # 2. Obtener los períodos disponibles sin el filtro de tipo
    if filtros.tipo_requerimiento:

        filtros_periodos = filtros.model_copy(
            update={
                "tipo_requerimiento": []
            }
        )

        periodos_disponibles = (
            requirement_consolidated_repository.obtener_volumen_mensual(
                db,
                filtros_periodos
            )
        )

    else:
        periodos_disponibles = resultados

    # 3. Crear diccionario con los conteos filtrados
    conteos = {
        (row.anio, row.mes): row.tickets
        for row in resultados
    }

    # 4. Completar los períodos sin tickets con cero
    return [
        {
            "anio": row.anio,
            "mes": row.mes,
            "periodo": f"{meses[row.mes]}-{str(row.anio)[-2:]}",
            "tickets": conteos.get(
                (row.anio, row.mes),
                0
            )
        }
        for row in periodos_disponibles
    ]


#Explorador por Proyectos
def obtener_proyectos(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters
):
    resultados = requirement_consolidated_repository.obtener_proyectos(
        db,
        filtros
    )

    return [
        {
            "proyecto": row["proyecto"],
            "cantidad": row["cantidad"]
        }
        for row in resultados
    ]


#Distribución por Tipo de Requerimiento
def obtener_tipos(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters,
    limite: int = 10
):
    resultados = requirement_consolidated_repository.obtener_tipos(
        db,
        filtros,
        limite=limite
    )

    return [
        {
            "tipo_requerimiento": row["tipo_requerimiento"],
            "cantidad": row["cantidad"]
        }
        for row in resultados
    ]


#Distribución por Prioridad
def obtener_prioridades(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters
):
    resultados = requirement_consolidated_repository.obtener_prioridades(
        db,
        filtros
    )

    return [
        {
            "prioridad": row["prioridad"],
            "cantidad": row["cantidad"]
        }
        for row in resultados
    ]
   

#Top 10: Tickets por Proyecto y Mes
def obtener_top_proyectos(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters
):
    resultados = (
        requirement_consolidated_repository.obtener_top_proyectos_mensual(
            db,
            filtros
        )
    )

    if not resultados:
        return {
            "periodos": [],
            "proyectos": []
        }

    meses = {
        1: "ENE",
        2: "FEB",
        3: "MAR",
        4: "ABR",
        5: "MAY",
        6: "JUN",
        7: "JUL",
        8: "AGO",
        9: "SEP",
        10: "OCT",
        11: "NOV",
        12: "DIC"
    }

    def indice(anio, mes):
        return anio * 12 + mes - 1

    indices = [
        indice(row["anio"], row["mes"])
        for row in resultados
    ]

    # Si se seleccionó un mes, mostrar solo ese mes
    if filtros.periodo:
        anio_sel, mes_sel = map(int, filtros.periodo.split("-"))
        inicio = indice(anio_sel, mes_sel)
        fin = inicio

    else:
        # Conservar la lógica anterior sin período
        fin = (
            indice(filtros.hasta.year, filtros.hasta.month)
            if filtros.hasta
            else max(indices)
        )

        inicio = (
            indice(filtros.desde.year, filtros.desde.month)
            if filtros.desde
            else (
                min(indices)
                if filtros.hasta
                else fin - 3
            )
        )

    if inicio > fin:
        return {
            "periodos": [],
            "proyectos": []
        }

    periodos = []

    for valor in range(inicio, fin + 1):
        anio, mes_indice = divmod(valor, 12)
        mes = mes_indice + 1

        periodos.append({
            "anio": anio,
            "mes": mes,
            "periodo": f"{meses[mes]}-{str(anio)[-2:]}"
        })

    proyectos = {}

    for row in resultados:
        clave_mes = indice(
            row["anio"],
            row["mes"]
        )

        if not inicio <= clave_mes <= fin:
            continue

        nombre_proyecto = row["proyecto"]

        if nombre_proyecto not in proyectos:
            proyectos[nombre_proyecto] = {
                "total_tickets": 0,
                "conteos": {}
            }

        proyectos[nombre_proyecto]["total_tickets"] += (
            row["tickets"]
        )

        proyectos[nombre_proyecto]["conteos"][clave_mes] = (
            row["tickets"]
        )

    ranking = sorted(
        proyectos.items(),
        key=lambda item: (
            -item[1]["total_tickets"],
            item[0]
        )
    )[:10]

    return {
        "periodos": periodos,

        "proyectos": [
            {
                "proyecto": nombre_proyecto,

                "total_tickets": datos["total_tickets"],

                "mensual": [
                    {
                        "periodo": mes_item["periodo"],

                        "tickets": datos["conteos"].get(
                            indice(
                                mes_item["anio"],
                                mes_item["mes"]
                            ),
                            0
                        )
                    }
                    for mes_item in periodos
                ]
            }

            for nombre_proyecto, datos in ranking
        ]
    }


#N.º de Requerimientos por Prioridad
def obtener_prioridad_mensual(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters
):
    resultados = (
        requirement_consolidated_repository.obtener_prioridad_mensual(
            db,
            filtros
        )
    )

    meses = {
        1: "ENE",
        2: "FEB",
        3: "MAR",
        4: "ABR",
        5: "MAY",
        6: "JUN",
        7: "JUL",
        8: "AGO",
        9: "SEP",
        10: "OCT",
        11: "NOV",
        12: "DIC"
    }

    prioridades = [
        "1-Critical",
        "2-High",
        "3-Medium",
        "4-Low"
    ]

    resumen = {}

    for row in resultados:

        if row["anio"] is None or row["mes"] is None:
            continue

        clave = (
            row["anio"],
            row["mes"]
        )

        if clave not in resumen:
            resumen[clave] = {
                "anio": row["anio"],
                "mes": row["mes"],

                "periodo": (
                    f"{meses[row['mes']]}-"
                    f"{str(row['anio'])[-2:]}"
                ),

                "total_tickets": 0,
                "conteos": {}
            }

        cantidad = row["cantidad"] or 0
        categoria = row["prioridad"]

        resumen[clave]["total_tickets"] += cantidad

        resumen[clave]["conteos"][categoria] = (
            resumen[clave]["conteos"].get(categoria, 0)
            + cantidad
        )

    respuesta = []

    for clave in sorted(resumen):

        item = resumen[clave]
        total = item["total_tickets"]
        conteos = item["conteos"]

        categorias = prioridades + sorted(
            p for p in conteos
            if p not in prioridades
        )

        respuesta.append({
            "anio": item["anio"],
            "mes": item["mes"],
            "periodo": item["periodo"],
            "total_tickets": total,

            "prioridades": [
                {
                    "prioridad": p,
                    "cantidad": conteos.get(p, 0),

                    "porcentaje": (
                        round(
                            conteos.get(p, 0) * 100 / total,
                            2
                        )
                        if total
                        else 0.0
                    )
                }
                for p in categorias
            ]
        })

    return respuesta


# TABLA PAGINADA - DETALLE DE TICKETS REQUERIMIENTOS CONSOLIDADOS
def obtener_tickets(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters,
    pagina: int = 1,
    tamano: int = 10
):

    resultado = (
        requirement_consolidated_repository.obtener_tickets(
            db,
            filtros,
            pagina=pagina,
            tamano=tamano
        )
    )

    total = resultado["total"]

    total_paginas = (
        total + tamano - 1
    ) // tamano

    return {
        "tickets": resultado["tickets"],
        "total": total,
        "pagina": pagina,
        "tamano": tamano,
        "total_paginas": total_paginas
    }


# INDICADORES PRODUCTIVIDAD - REQUERIMIENTOS CONSOLIDADOS
def _rango_productividad(filtros, minimo, maximo):
    """Rango compartido por proyectos; respeta fechas y mes seleccionados."""
    if minimo is None or maximo is None:
        return None, None

    inicio_mes = fin_mes = None
    if filtros.periodo:
        inicio_mes = _date.fromisoformat(f"{filtros.periodo}-01")
        fin_mes = _date(inicio_mes.year, inicio_mes.month,
                        _monthrange(inicio_mes.year, inicio_mes.month)[1])

    desde = filtros.desde or inicio_mes or minimo
    hasta = filtros.hasta or fin_mes or maximo
    if inicio_mes:
        desde = max(desde, inicio_mes)
        hasta = min(hasta, fin_mes)
    return (desde, hasta) if desde <= hasta else (None, None)


def _clave_granularidad(fecha, granularidad):
    if granularidad == "dia":
        return fecha.isoformat()
    if granularidad == "semana":
        return (fecha - _timedelta(days=fecha.weekday())).isoformat()
    return fecha.strftime("%Y-%m")


def _periodos_grafico(inicio, fin, granularidad):
    if inicio is None or fin is None:
        return []
    if granularidad == "dia":
        actual = inicio
        paso = _timedelta(days=1)
    elif granularidad == "semana":
        actual = inicio - _timedelta(days=inicio.weekday())
        paso = _timedelta(days=7)
    else:
        actual = inicio.replace(day=1)
        paso = None
    resultado = []
    while actual <= fin:
        resultado.append(_clave_granularidad(actual, granularidad))
        if granularidad == "mes":
            actual = _date(actual.year + (actual.month == 12),
                           actual.month % 12 + 1, 1)
        else:
            actual += paso
    return resultado


def obtener_productividad_proyectos(db: Session, filtros: RequirementConsolidatedDashboardFilters,
                                    granularidad: str = "mes", limite_grafico: int = 10,
                                    pagina: int = 1, tamano: int = 25):
    datos = requirement_consolidated_repository.obtener_productividad_proyectos(
        db, filtros, limite_grafico=limite_grafico
    )
    inicio, fin = _rango_productividad(filtros, datos["fecha_min"], datos["fecha_max"])
    dias = (fin - inicio).days + 1 if inicio and fin else 0
    semanas = len(_periodos_grafico(inicio, fin, "semana"))
    meses = len(_periodos_grafico(inicio, fin, "mes"))

    filas = []
    for item in datos["proyectos"]:
        cantidad = int(item["total_tickets"])
        filas.append({
            "proyecto": item["proyecto"],
            "total_tickets": cantidad,
            "promedio_diario": round(cantidad / dias, 2) if dias else 0.0,
            "promedio_semanal": round(cantidad / semanas, 2) if semanas else 0.0,
            "promedio_mensual": round(cantidad / meses, 2) if meses else 0.0,
            "resolutores_distintos": int(item["resolutores_distintos"]),
        })

    periodos = _periodos_grafico(inicio, fin, granularidad)
    conteos = {}
    for item in datos["diarios"]:
        fecha = item["fecha"]
        clave = (item["proyecto"], _clave_granularidad(fecha, granularidad))
        conteos[clave] = conteos.get(clave, 0) + int(item["tickets"])

    series = [{
        "proyecto": fila["proyecto"],
        "total_tickets": fila["total_tickets"],
        "puntos": [{"periodo": periodo,
                    "tickets": conteos.get((fila["proyecto"], periodo), 0)}
                   for periodo in periodos],
    } for fila in filas[:limite_grafico]]

    total = len(filas)
    return {
        "resumen": {
            "total_tickets": sum(item["total_tickets"] for item in filas),
            "total_proyectos": total,
            "fecha_desde": inicio,
            "fecha_hasta": fin,
            "dias_calendario": dias,
            "semanas_calendario": semanas,
            "meses_calendario": meses,
        },
        "grafico": {"granularidad": granularidad, "periodos": periodos, "proyectos": series},
        "tabla": {"items": filas[(pagina - 1) * tamano:pagina * tamano],
                  "total": total, "pagina": pagina, "tamano": tamano,
                  "total_paginas": (total + tamano - 1) // tamano},
    }


def obtener_dotacion_resolutores(db: Session, filtros: RequirementConsolidatedDashboardFilters,
                                  pagina: int = 1, tamano: int = 25,
                                  limite_grafico: int = 10):
    resultados = requirement_consolidated_repository.obtener_dotacion_resolutores(db, filtros)
    grupos = {}
    nombres_globales = set()
    totales_proyecto = {}
    meses = set()

    for fila in resultados:
        anio, mes = int(fila["anio"]), int(fila["mes"])
        proyecto = fila["proyecto"]
        periodo = f"{anio:04d}-{mes:02d}"
        clave = (periodo, proyecto)
        meses.add(periodo)
        if clave not in grupos:
            grupos[clave] = {"anio": anio, "mes": mes, "periodo": periodo,
                             "proyecto": proyecto, "total_tickets": 0,
                             "resolutores_distintos": 0, "tickets_sin_resolutor": 0,
                             "resolutores": []}
        item = grupos[clave]
        tickets = int(fila["tickets"])
        item["total_tickets"] += tickets
        totales_proyecto[proyecto] = totales_proyecto.get(proyecto, 0) + tickets
        if fila["resolutor"]:
            item["resolutores_distintos"] += 1
            nombres_globales.add(fila["resolutor"].casefold())
            item["resolutores"].append({"nombre": fila["resolutor"], "tickets": tickets})
        else:
            item["tickets_sin_resolutor"] += tickets

    filas = sorted(grupos.values(), key=lambda x: (-x["anio"], -x["mes"],
                                                 -x["total_tickets"], x["proyecto"]))
    for item in filas:
        item["resolutores"].sort(key=lambda x: (-x["tickets"], x["nombre"]))


    # Meses de la matriz según los filtros del dashboard.
    if filtros.periodo:
        periodos = [filtros.periodo]
    else:
        inicio = (
            filtros.desde
            if filtros.desde
            else _date.fromisoformat(min(meses) + "-01")
            if meses else None
        )

        fin = (
            filtros.hasta
            if filtros.hasta
            else _date.fromisoformat(max(meses) + "-01")
            if meses else None
        )

        periodos = (
            _periodos_grafico(inicio, fin, "mes")
            if inicio is not None
            and fin is not None
            and inicio <= fin
            else []
        )


    top_proyectos = [p for p, _ in sorted(totales_proyecto.items(),
                                         key=lambda par: (-par[1], par[0]))[:limite_grafico]]
    mapa = {(i["periodo"], i["proyecto"]): i["resolutores_distintos"] for i in filas}
    series = [{"proyecto": proyecto, "puntos": [
        {"periodo": periodo, "resolutores": mapa.get((periodo, proyecto), 0)}
        for periodo in periodos]}
        for proyecto in top_proyectos]


    total_proyecto_meses = len(filas)
    entidades = {}

    def registrar_resolutor(
        nombre: str,
        periodo: str,
        proyecto: str,
        tickets: int,
        sin_resolutor: bool = False,
    ):
        clave = (
            "__SIN_RESOLUTOR__"
            if sin_resolutor
            else nombre.strip().casefold()
        )

        if clave not in entidades:
            entidades[clave] = {
                "nombre": nombre,
                "sin_resolutor": sin_resolutor,
                "total_tickets": 0,
                "registros": {},
            }

        entidad = entidades[clave]
        entidad["total_tickets"] += tickets

        clave_registro = (periodo, proyecto)

        entidad["registros"][clave_registro] = (
            entidad["registros"].get(clave_registro, 0)
            + tickets
        )

    # Agrupar cada persona independientemente de la cantidad
    # de proyectos y meses en los que haya participado.
    for fila in filas:
        periodo = fila["periodo"]
        proyecto = fila["proyecto"]

        for resolutor in fila["resolutores"]:
            registrar_resolutor(
                nombre=resolutor["nombre"],
                periodo=periodo,
                proyecto=proyecto,
                tickets=int(resolutor["tickets"]),
            )

        if fila["tickets_sin_resolutor"] > 0:
            registrar_resolutor(
                nombre="Sin resolutor",
                periodo=periodo,
                proyecto=proyecto,
                tickets=int(fila["tickets_sin_resolutor"]),
                sin_resolutor=True,
            )

    # Orden global por volumen de tickets.
    ranking = sorted(
        entidades.values(),
        key=lambda entidad: (
            -entidad["total_tickets"],
            entidad["nombre"].casefold(),
        ),
    )

    total_resolutores_tabla = len(ranking)
    desplazamiento = (pagina - 1) * tamano

    resolutores_pagina = ranking[
        desplazamiento:desplazamiento + tamano
    ]

    # Conservamos el schema RequirementDotacionFila:
    # cada registro contiene un proyecto, un mes y
    # únicamente el resolutor de la página correspondiente.
    items_tabla = []

    for entidad in resolutores_pagina:
        sin_resolutor = entidad["sin_resolutor"]

        for (periodo, proyecto), tickets in sorted(
            entidad["registros"].items()
        ):
            anio, mes = map(int, periodo.split("-"))

            items_tabla.append({
                "anio": anio,
                "mes": mes,
                "periodo": periodo,
                "proyecto": proyecto,
                "total_tickets": tickets,
                "resolutores_distintos": (
                    0 if sin_resolutor else 1
                ),
                "tickets_sin_resolutor": (
                    tickets if sin_resolutor else 0
                ),
                "resolutores": (
                    []
                    if sin_resolutor
                    else [{
                        "nombre": entidad["nombre"],
                        "tickets": tickets,
                    }]
                ),
            })

    return {
        "resumen": {
            "total_tickets": sum(
                item["total_tickets"] for item in filas
            ),
            "total_proyectos": len(totales_proyecto),
            "total_resolutores_distintos": len(
                nombres_globales
            ),
            "total_proyecto_meses": total_proyecto_meses,
        },
        "grafico": {
            "periodos": periodos,
            "proyectos": series,
        },
        "tabla": {
            "items": items_tabla,
            "total": total_resolutores_tabla,
            "pagina": pagina,
            "tamano": tamano,
            "total_paginas": (
                total_resolutores_tabla + tamano - 1
            ) // tamano,
        },
    }


# ALCANCE 3 - ATENCIÓN PARALELA (SOLO CONSOLIDADOS)
def _ventana_atencion_paralela(filtros: RequirementConsolidatedDashboardFilters):
    """Intervalo [inicio, fin) combinando Desde/Hasta y período mensual."""
    from datetime import datetime as _datetime, time as _time, timedelta as _td

    inicios = []
    finales = []

    if filtros.desde:
        inicios.append(_datetime.combine(filtros.desde, _time.min))
    if filtros.hasta:
        finales.append(_datetime.combine(filtros.hasta + _td(days=1), _time.min))

    if filtros.periodo:
        inicio_mes = _datetime.strptime(filtros.periodo + "-01", "%Y-%m-%d")
        siguiente_mes = (
            inicio_mes.replace(year=inicio_mes.year + 1, month=1)
            if inicio_mes.month == 12
            else inicio_mes.replace(month=inicio_mes.month + 1)
        )
        inicios.append(inicio_mes)
        finales.append(siguiente_mes)

    inicio = max(inicios) if inicios else None
    fin_exclusivo = min(finales) if finales else None
    return inicio, fin_exclusivo


def obtener_atencion_paralela(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters,
    pagina: int = 1,
    tamano: int = 25,
    limite_grafico: int = 10,
    resolutor: str | None = None,
):
    """Calcula eventos de concurrencia potencial por resolutor.

    La fecha de apertura no representa necesariamente inicio efectivo
    del trabajo y el nombre corresponde al resolutor almacenado.
    """
    from collections import defaultdict
    from heapq import heappop, heappush
    from datetime import timedelta as _td

    inicio, fin_exclusivo = _ventana_atencion_paralela(filtros)
    ticket_objetivo = (filtros.ticket_id or "").strip() or None

    def salida_vacia(tickets_evaluados=0):
        return {
            "resumen": {
                "tickets_evaluados": tickets_evaluados,
                "tickets_con_superposicion": 0,
                "resolutores_con_superposicion": 0,
                "total_eventos": 0,
                "maximo_simultaneos": 0,
                "fecha_desde": inicio.date() if inicio else None,
                "fecha_hasta": (fin_exclusivo - _td(days=1)).date()
                if fin_exclusivo else None,
                "metodologia": "Superposición potencial entre apertura y resolución; no acredita trabajo simultáneo efectivo.",
            },
            "grafico": [],
            "tabla": {"items": [], "total": 0, "pagina": pagina,
                      "tamano": tamano, "total_paginas": 0},
        }

    if inicio is not None and fin_exclusivo is not None and inicio >= fin_exclusivo:
        return salida_vacia()

    filas = requirement_consolidated_repository.obtener_atencion_paralela(
        db, filtros, inicio, fin_exclusivo, resolutor=resolutor
    )
    grupos = defaultdict(list)
    for fila in filas:
        # El repositorio ya excluye resoluciones nulas e intervalos inválidos.
        apertura = max(fila["fecha_apertura"], inicio) if inicio else fila["fecha_apertura"]
        resolucion = min(fila["fecha_resolucion"], fin_exclusivo) if fin_exclusivo else fila["fecha_resolucion"]
        if apertura >= resolucion:
            continue
        nombre = fila["resolutor"].strip()
        grupos[nombre.casefold()].append({
            "ticket_id": fila["ticket_id"],
            "proyecto": fila["proyecto"],
            "resolutor": nombre,
            "fecha_apertura": fila["fecha_apertura"],
            "fecha_resolucion": fila["fecha_resolucion"],
            "inicio": apertura,
            "fin": resolucion,
        })

    evaluados = sum(len(items) for items in grupos.values())
    if ticket_objetivo and not any(
        registro["ticket_id"] == ticket_objetivo
        for items in grupos.values() for registro in items
    ):
        return salida_vacia()

    # Barrido cronológico: O(n log n) por resolutor.
    # No se generan pares cartesianos entre todos los tickets.
    eventos = []
    estadisticas = {}
    global_participantes = set()
    for clave, tickets in grupos.items():
        tickets.sort(key=lambda t: (t["inicio"], t["ticket_id"]))
        vigentes = {}
        heap_finalizaciones = []
        participantes = set()
        eventos_grupo = 0
        max_grupo = 0

        for ticket in tickets:
            apertura = ticket["inicio"]
            while heap_finalizaciones and heap_finalizaciones[0][0] <= apertura:
                _, terminado = heappop(heap_finalizaciones)
                vigentes.pop(terminado, None)

            cantidad = len(vigentes)
            evento_incluido = cantidad > 0 and (
                ticket_objetivo is None
                or ticket_objetivo == ticket["ticket_id"]
                or ticket_objetivo in vigentes
            )
            if evento_incluido:
                eventos_grupo += 1
                concurrencia = cantidad + 1
                max_grupo = max(max_grupo, concurrencia)
                participantes.add(ticket["ticket_id"])
                if ticket_objetivo:
                    participantes.update(vigentes.keys())
                elif cantidad == 1:
                    # Con 2+ vigentes, los anteriores ya fueron marcados.
                    participantes.add(next(iter(vigentes)))

                eventos.append({
                    "ticket_id": ticket["ticket_id"],
                    "proyecto": ticket["proyecto"],
                    "resolutor": ticket["resolutor"],
                    "fecha_apertura": ticket["fecha_apertura"],
                    "fecha_resolucion": ticket["fecha_resolucion"],
                    "inicio_coincidencia": apertura,
                    "fin_coincidencia": min(
                        ticket["fin"], heap_finalizaciones[0][0]
                    ),
                    "tickets_simultaneos": concurrencia,
                    "tickets_coincidentes": [],
                })

            vigentes[ticket["ticket_id"]] = ticket
            heappush(heap_finalizaciones, (ticket["fin"], ticket["ticket_id"]))

        if eventos_grupo:
            estadisticas[clave] = {
                "resolutor": tickets[0]["resolutor"],
                "eventos": eventos_grupo,
                "tickets_con_superposicion": len(participantes),
                "maximo_simultaneos": max_grupo,
            }
            global_participantes.update(participantes)

    eventos.sort(
        key=lambda e: (e["inicio_coincidencia"], e["ticket_id"]),
        reverse=True,
    )
    total = len(eventos)
    pagina_eventos = eventos[(pagina - 1) * tamano:pagina * tamano]

    # Segunda pasada solo para la página visible: completar los IDs
    # coincidentes sin guardar listas masivas en todos los eventos.
    pendientes = defaultdict(dict)
    for evento in pagina_eventos:
        pendientes[evento["resolutor"].casefold()][evento["ticket_id"]] = evento

    for clave, por_id in pendientes.items():
        vigentes = {}
        heap_finalizaciones = []
        for ticket in grupos[clave]:
            apertura = ticket["inicio"]
            while heap_finalizaciones and heap_finalizaciones[0][0] <= apertura:
                _, terminado = heappop(heap_finalizaciones)
                vigentes.pop(terminado, None)

            evento = por_id.get(ticket["ticket_id"])
            if evento is not None:
                evento["tickets_coincidentes"] = sorted(vigentes.keys())

            vigentes[ticket["ticket_id"]] = ticket
            heappush(heap_finalizaciones, (ticket["fin"], ticket["ticket_id"]))

    ranking = sorted(
        estadisticas.values(),
        key=lambda e: (-e["eventos"], -e["maximo_simultaneos"], e["resolutor"]),
    )[:limite_grafico]

    fechas_inicio = [t["inicio"] for items in grupos.values() for t in items]
    fechas_fin = [t["fin"] for items in grupos.values() for t in items]
    return {
        "resumen": {
            "tickets_evaluados": evaluados,
            "tickets_con_superposicion": len(global_participantes),
            "resolutores_con_superposicion": len(estadisticas),
            "total_eventos": total,
            "maximo_simultaneos": max(
                (v["maximo_simultaneos"] for v in estadisticas.values()), default=0
            ),
            "fecha_desde": inicio.date() if inicio else min(fechas_inicio).date() if fechas_inicio else None,
            "fecha_hasta": (fin_exclusivo - _td(days=1)).date() if fin_exclusivo else max(fechas_fin).date() if fechas_fin else None,
            "metodologia": "Superposición potencial entre apertura y resolución; no acredita trabajo simultáneo efectivo.",
        },
        "grafico": ranking,
        "tabla": {
            "items": pagina_eventos, "total": total, "pagina": pagina,
            "tamano": tamano, "total_paginas": (total + tamano - 1) // tamano,
        },
    }


# ALCANCE 4 - ACTUALIZACIONES MANUALES
def obtener_actualizaciones_manuales(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters,
    pagina: int = 1,
    tamano: int = 25,
    limite_grafico: int = 10,
    resolutor: str | None = None
):

    datos = (
        requirement_consolidated_repository
        .obtener_actualizaciones_manuales(
            db=db,
            filtros=filtros,
            pagina=pagina,
            tamano=tamano,
            limite_grafico=limite_grafico,
            resolutor=resolutor
        )
    )

    resumen = datos["resumen"]

    total_tickets = int(
        resumen["total_tickets"] or 0
    )

    def transformar_item(fila):

        cantidad = int(fila["tickets"] or 0)

        porcentaje = (
            round(
                cantidad * 100 / total_tickets,
                2
            )
            if total_tickets
            else 0.0
        )

        return {
            "grupo_resolutor": fila["grupo_resolutor"],
            "resolutor": fila["resolutor"],
            "tickets": cantidad,
            "proyectos": int(fila["proyectos"] or 0),
            "porcentaje": porcentaje
        }

    total_filas = int(datos["total"])

    return {
        "resumen": {
            "total_tickets": total_tickets,
            "total_resolutores": int(
                resumen["total_resolutores"] or 0
            ),
            "total_grupos": int(
                resumen["total_grupos"] or 0
            ),
            "total_proyectos": int(
                resumen["total_proyectos"] or 0
            ),
            "tickets_sin_resolutor": int(
                resumen["tickets_sin_resolutor"] or 0
            )
        },

        "grafico": [
            transformar_item(fila)
            for fila in datos["grafico"]
        ],

        "tabla": {
            "items": [
                transformar_item(fila)
                for fila in datos["items"]
            ],
            "total": total_filas,
            "pagina": pagina,
            "tamano": tamano,
            "total_paginas": (
                total_filas + tamano - 1
            ) // tamano
        }
    }


# PRD 06 - SERVICIO COMPARTIDO DE RESOLUTORES.
def obtener_rendimiento_resolutores(db: Session, filtros: RequirementConsolidatedDashboardFilters, pagina: int=1, tamano: int=20, *, cache_dashboard: bool=False, metrica: str = "tickets") -> dict:
    if metrica == "horas":
        from app.services.resolutor_horas_service import obtener_rendimiento_horas
        return obtener_rendimiento_horas(db, "requirement_consolidated", filtros, pagina, tamano, cache_dashboard=cache_dashboard)
    if metrica != "tickets":
        raise ValueError("Métrica de resolutores inválida")
    if cache_dashboard:
        filas = cached_consolidated_read(
            db, 'requirement_consolidated', 'resolutores_agregado', filtros, {},
            lambda: [dict(row) for row in requirement_consolidated_repository.obtener_rendimiento_resolutores(db, filtros)],
        )
    else:
        filas = requirement_consolidated_repository.obtener_rendimiento_resolutores(db, filtros)
    return construir_rendimiento_resolutores(filas, pagina=pagina, tamano=tamano)


def obtener_tickets_por_resolutor(db: Session, filtros: RequirementConsolidatedDashboardFilters, limite: int=5, *, cache_dashboard: bool=False, metrica: str = "tickets") -> dict:
    if metrica == "horas":
        from app.services.resolutor_horas_service import obtener_top_horas
        return obtener_top_horas(db, "requirement_consolidated", filtros, limite, cache_dashboard=cache_dashboard)
    if metrica != "tickets":
        raise ValueError("Métrica de resolutores inválida")
    rendimiento = obtener_rendimiento_resolutores(db, filtros, pagina=1, tamano=limite, cache_dashboard=cache_dashboard)
    return construir_tickets_por_resolutor(rendimiento, limite=limite)

# OCUPABILIDAD DBA - DISTRIBUCIÓN MENSUAL, HORAS Y ALCANCE
_OCUP_CERO = Decimal(0)
_OCUP_HORAS_FTE = 180
_OCUP_SALARIO = Decimal(3500)
# Costo salarial anual deshabilitado temporalmente por indicación de Walter.
_OCUP_MOSTRAR_COSTO_ANUAL = False

# Cantidad predeterminada de tipos para ocupabilidad.
_OCUP_TOP_TIPOS = 5


def _ocup_decimal(valor):
    return Decimal(str(valor)) if valor is not None else _OCUP_CERO

def _ocup_num(valor):
    # Mantener precisión en todos los cálculos; redondear solo en la salida.
    return round(float(valor), 4)

def _ocup_ratio(numerador, denominador):
    return numerador / denominador if denominador else _OCUP_CERO


# Agrupación analítica, sin cambiar las categorías almacenadas ni las reglas SQL.
_OCUP_CHECKLIST_NOMBRE = "Checklist Diario"
_OCUP_CHECKLIST_ALIAS = ("Checklist Diario", "Checklist Diario de BD")
_OCUP_CHECKLIST_CLAVES = frozenset(nombre.casefold() for nombre in _OCUP_CHECKLIST_ALIAS)


def _ocup_tipo_clave(valor):
    clave = valor.strip().lower()
    return _OCUP_CHECKLIST_NOMBRE.casefold() if clave in _OCUP_CHECKLIST_CLAVES else clave


def _ocup_filtros_tipos(filtros):
    """En ocupabilidad, seleccionar cualquiera de los alias selecciona ambos."""
    tipos = filtros.tipo_requerimiento
    if not any(tipo.strip().casefold() in _OCUP_CHECKLIST_CLAVES for tipo in tipos):
        return filtros
    expandidos = list(dict.fromkeys(
        tipo.strip() for tipo in tipos
        if tipo.strip() and tipo.strip().casefold() not in _OCUP_CHECKLIST_CLAVES
    ))
    expandidos.extend(_OCUP_CHECKLIST_ALIAS)
    return filtros.model_copy(update={"tipo_requerimiento": expandidos})


def _ocup_base(db, filtros, filtro_pam="todos"):

    repo = requirement_consolidated_repository

    # 1. Obtener rango temporal.
    desde, hasta = repo.obtener_rango_ocupabilidad(
        db,
        filtros
    )

    periodos = _periodos_grafico(
        desde,
        hasta,
        "mes"
    )

    rango = {
        "fecha_desde": desde,
        "fecha_hasta": hasta,
        "meses": len(periodos),
        "periodos": periodos,
    }

    # 2. Resolver solo la selección explícita. Vacía = todas las categorías.
    filtros_ocupabilidad = _ocup_resolver_filtros_tipos(
        db,
        filtros
    )

    nombres = {}

    # 3. Una sola consulta de hechos V3 para todo el alcance de cálculo.
    if (
        desde is None
        or hasta is None
    ):
        filas = []
    else:
        filas = repo.obtener_datos_ocupabilidad(
            db,
            filtros_ocupabilidad,
            desde,
            hasta,
            filtro_pam
        )

    # 4. Identificar categorías presentes en los resultados.
    for fila in filas:

        clave = _ocup_tipo_clave(
            fila["tipo_clave"]
        )

        nombre = (
            _OCUP_CHECKLIST_NOMBRE
            if clave == _OCUP_CHECKLIST_NOMBRE.casefold()
            else fila["tipo"]
        )

        if clave not in nombres or nombre < nombres[clave]:
            nombres[clave] = nombre

    # 5. Conservar categorías seleccionadas sin datos.
    # Evitar duplicar los alias de Checklist Diario.
    for tipo in filtros_ocupabilidad.tipo_requerimiento:

        if tipo.strip():

            clave = _ocup_tipo_clave(tipo)

            nombre = (
                _OCUP_CHECKLIST_NOMBRE
                if clave == _OCUP_CHECKLIST_NOMBRE.casefold()
                else tipo.strip()
            )

            nombres.setdefault(
                clave,
                nombre
            )

    return rango, filas, nombres


def _ocup_totales(filas, nombres):
    totales = {clave: {"tickets": 0, "horas": _OCUP_CERO} for clave in nombres}
    for fila in filas:
        item = totales[_ocup_tipo_clave(fila["tipo_clave"])]
        item["tickets"] += int(fila["tickets"] or 0)
        item["horas"] += _ocup_decimal(fila["horas"])
    return totales


def _ocup_orden(nombres, totales):
    return sorted(nombres, key=lambda k: (-totales[k]["tickets"], nombres[k].casefold()))


def _ocup_tipos_visibles(filtros, nombres, totales):
    """Top por aperturas incluidas V3, después de unificar los alias.
    La selección explícita no se recorta; una categoría solo con HH también
    puede aparecer cuando quedan plazas. Las filas de auditoría sin actividad
    no consumen plazas del Top predeterminado.
    """
    orden = _ocup_orden(nombres, totales)
    if any(tipo and tipo.strip() for tipo in filtros.tipo_requerimiento):
        return orden
    return [k for k in orden if totales[k]["tickets"] > 0 or totales[k]["horas"] != 0][:_OCUP_TOP_TIPOS]


def obtener_volumen_mensual_tipos(db: Session, filtros: RequirementConsolidatedDashboardFilters,
                                    filtro_pam: str = "todos"):
    rango, filas, nombres = _ocup_base(db, filtros, filtro_pam)
    meses = rango["meses"]
    totales = _ocup_totales(filas, nombres)
    mensual = defaultdict(lambda: {"tickets": 0, "horas": _OCUP_CERO})
    for fila in filas:
        periodo = f'{fila["anio"]:04d}-{fila["mes"]:02d}'
        clave = _ocup_tipo_clave(fila["tipo_clave"])
        punto = mensual[clave, periodo]
        punto["tickets"] += int(fila["tickets"] or 0)
        punto["horas"] += _ocup_decimal(fila["horas"])

    def punto_out(periodo, punto):
        return {"periodo": periodo, "tickets": punto["tickets"], "horas": _ocup_num(punto["horas"])}

    tipos = [{
        "tipo_requerimiento": nombres[k], "total_tickets": totales[k]["tickets"],
        "total_horas": _ocup_num(totales[k]["horas"]),
        "mensual": [punto_out(p, mensual[k, p]) for p in rango["periodos"]],
    } for k in _ocup_tipos_visibles(filtros, nombres, totales)]
    # El mes top se determina por la métrica global seleccionada, no por un tipo individual.
    puntos = [{"periodo": p,
               "tickets": sum(mensual[k, p]["tickets"] for k in nombres),
               "horas": sum((mensual[k, p]["horas"] for k in nombres), _OCUP_CERO)}
              for p in rango["periodos"]]
    total_tickets = sum(x["tickets"] for x in totales.values())
    total_horas = sum((x["horas"] for x in totales.values()), _OCUP_CERO)

    def top(metrica):
        elegido = max(puntos, key=lambda x: x[metrica], default=None)
        return punto_out(elegido["periodo"], elegido) if elegido and elegido[metrica] > 0 else None

    return {**rango, "tipos": tipos,
            "totales_mensuales": [punto_out(p["periodo"], p) for p in puntos],
            "resumen": {"total_tickets": total_tickets, "total_horas": _ocup_num(total_horas),
                        "promedio_tickets_mes": _ocup_num(_ocup_ratio(Decimal(total_tickets), meses)),
                        "promedio_horas_mes": _ocup_num(_ocup_ratio(total_horas, meses)),
                        "mes_top_tickets": top("tickets"), "mes_top_horas": top("horas")}}


def obtener_horas_por_tipo(db: Session, filtros: RequirementConsolidatedDashboardFilters,
                                    filtro_pam: str = "todos"):
    rango, filas, nombres = _ocup_base(db, filtros, filtro_pam)
    meses = rango["meses"]
    totales = _ocup_totales(filas, nombres)
    repo = requirement_consolidated_repository
    dba = _ocup_decimal(repo.obtener_horas_torre_dba(db, rango["fecha_desde"], rango["fecha_hasta"]))
    auditoria = {k: {"candidatos": 0, "revision": 0, "sin_evidencia": 0, "sin_regla": 0} for k in nombres}
    for fila in filas:
        k = _ocup_tipo_clave(fila["tipo_clave"])
        auditoria[k][fila["estado_textual"]] += int(fila["tickets_originales"] or 0)
    items = [{"tipo_requerimiento": nombres[k], "total_tickets": totales[k]["tickets"],
              "promedio_tickets_mes": _ocup_num(_ocup_ratio(Decimal(totales[k]["tickets"]), meses)),
              "total_horas": _ocup_num(totales[k]["horas"]),
              "promedio_horas_mes": _ocup_num(_ocup_ratio(totales[k]["horas"], meses)),
              "porcentaje_horas_dba": _ocup_num(_ocup_ratio(totales[k]["horas"] * 100, dba)),
              "revision_textual": auditoria[k]}
             for k in sorted(_ocup_tipos_visibles(filtros, nombres, totales),
                             key=lambda k: (-totales[k]["horas"], nombres[k].casefold()))]
    total = sum((x["horas"] for x in totales.values()), _OCUP_CERO)
    total_tickets = sum(x["tickets"] for x in totales.values())
    return {**rango, "items": items, "total_tickets": total_tickets,
            "promedio_tickets_mes": _ocup_num(_ocup_ratio(Decimal(total_tickets), meses)),
            "total_horas": _ocup_num(total),
            "promedio_horas_mes": _ocup_num(_ocup_ratio(total, meses)),
            "total_horas_dba": _ocup_num(dba), "promedio_horas_dba_mes": _ocup_num(_ocup_ratio(dba, meses)),
            "porcentaje_horas_dba": _ocup_num(_ocup_ratio(total * 100, dba))}

def obtener_horas_clientes_tipos(db: Session, filtros: RequirementConsolidatedDashboardFilters,
                                 filtro_pam: str = "todos", limite: int = 5):
    rango, filas, nombres = _ocup_base(db, filtros, filtro_pam)
    meses = rango["meses"]
    totales = _ocup_totales(filas, nombres)
    orden = _ocup_tipos_visibles(filtros, nombres, totales)
    ocultos = [k for k in nombres if k not in orden]
    # La base ya aplica el filtro de proyecto, las categorías y el filtro PAM.
    # Solo el ranking general exige que el cliente esté admitido.
    modo_individual = bool((filtros.proyecto or "").strip())
    proyectos = {}
    for fila in filas:
        tipo_cliente = (fila["tipo_cliente"] or "").strip().casefold()
        if tipo_cliente != "admitido" and not (
            modo_individual and tipo_cliente in ("excluido", "sin alcance")
        ):
            continue
        pam = (fila["tipo_pam"] or "Sin información").strip()
        if filtro_pam == "con_pam" and pam.casefold() != "con pam":
            continue
        if filtro_pam == "sin_pam" and pam.casefold() != "sin pam":
            continue
        proyecto = fila["proyecto"]
        item = proyectos.setdefault(proyecto, {
            "proyecto": proyecto, "tipo_cliente": fila["tipo_cliente"], "tipo_pam": pam,
            "tipo_vpn": fila["tipo_vpn"], "tipo_motor": fila["tipo_motor"],
            "horas": defaultdict(lambda: _OCUP_CERO), "total": _OCUP_CERO,
        })
        h = _ocup_decimal(fila["horas"])
        item["horas"][_ocup_tipo_clave(fila["tipo_clave"])] += h
        item["total"] += h
    elegibles = sorted((p for p in proyectos.values() if p["total"] > 0),
                       key=lambda p: (-p["total"], p["proyecto"].casefold()))
    # La selección explícita no participa del ranking Top N.
    ranking = elegibles if modo_individual else elegibles[:limite]
    total_categorias = sum((x["horas"] for x in totales.values()), _OCUP_CERO)
    total_elegibles = sum((p["total"] for p in elegibles), _OCUP_CERO)
    total = sum((p["total"] for p in ranking), _OCUP_CERO)
    pam = sum((p["total"] for p in ranking if p["tipo_pam"].casefold() == "con pam"), _OCUP_CERO)

    # La columna residual se arma desde las horas originales, no restando
    # importes redondeados. No modifica el ranking ni los totales.
    mostrar_otros = any(totales[k]["tickets"] > 0 or totales[k]["horas"] != 0 for k in ocultos)
    nombre_otros = "Otros tipos"
    while nombre_otros.casefold() in {nombres[k].casefold() for k in orden}:
        nombre_otros += " (no visibles)"

    def tipo_out(nombre, h):
        return {"tipo_requerimiento": nombre, "total_horas": _ocup_num(h),
                "promedio_horas_mes": _ocup_num(_ocup_ratio(h, meses))}

    def columnas(proyectos_bloque):
        columnas_visibles = [
            tipo_out(nombres[k], sum((p["horas"][k] for p in proyectos_bloque), _OCUP_CERO))
            for k in orden
        ]
        if mostrar_otros:
            columnas_visibles.append(tipo_out(
                nombre_otros, sum((p["horas"][k] for p in proyectos_bloque for k in ocultos), _OCUP_CERO)
            ))
        return columnas_visibles

    items = [{**{k: p[k] for k in ("proyecto", "tipo_cliente", "tipo_pam", "tipo_vpn", "tipo_motor")},
              "tipos": columnas([p]),
              "total_horas": _ocup_num(p["total"]),
              "promedio_horas_mes": _ocup_num(_ocup_ratio(p["total"], meses)),
              "porcentaje_bloque": _ocup_num(_ocup_ratio(p["total"] * 100, total))}
             for p in ranking]
    promedio = _ocup_ratio(total, meses)
    fte = _ocup_ratio(promedio, _OCUP_HORAS_FTE)
    return {**rango, "tipos": [nombres[k] for k in orden] + ([nombre_otros] if mostrar_otros else []), "items": items,
            "total_considerado": columnas(ranking),
            "total_proyectos_elegibles": len(elegibles), "total_proyectos_mostrados": len(ranking),
            "total_horas_categorias": _ocup_num(total_categorias), "total_horas_elegibles": _ocup_num(total_elegibles),
            "filtro_pam": filtro_pam,
            "resumen": {"total_horas": _ocup_num(total), "promedio_horas_mes": _ocup_num(promedio),
                        "horas_por_fte": _OCUP_HORAS_FTE, "fte": _ocup_num(fte),
                        "salario_mensual": _ocup_num(_OCUP_SALARIO),
                        
                        "costo_anual": round(float(fte * _OCUP_SALARIO * 12), 2) if _OCUP_MOSTRAR_COSTO_ANUAL else 0.0,
                        "promedio_horas_pam_mes": _ocup_num(_ocup_ratio(pam, meses)),
                        "porcentaje_horas_pam": _ocup_num(_ocup_ratio(pam * 100, total)),
                        "porcentaje_cobertura": _ocup_num(_ocup_ratio(total * 100, total_categorias))}}


def _ocup_resolver_filtros_tipos(
    db: Session,
    filtros: RequirementConsolidatedDashboardFilters,
) -> RequirementConsolidatedDashboardFilters:
    """Sin selección explícita, no restringir la consulta SQL por tipo."""
    tipos = [tipo.strip() for tipo in filtros.tipo_requerimiento if tipo and tipo.strip()]
    return _ocup_filtros_tipos(filtros.model_copy(update={"tipo_requerimiento": tipos}))

