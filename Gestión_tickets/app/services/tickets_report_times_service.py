from __future__ import annotations
from app.services.consolidated_dashboard_cache import cached_consolidated_read
from app.core.cache_dependencies import invalidate_sources_safely_after_commit
from app.core.cache_coherence import commit_with_cache_coherence
from decimal import Decimal
from app.schemas.tickets_report_times_schema import TicketsReportTimesDashboardFilters
import logging
from datetime import datetime
from uuid import uuid4
from sqlalchemy.orm import Session
from app.database.sqlserver import verificar_conexion_sqlserver
from app.etl.tickets_report_times_etl import procesar_tickets_report_times
from app.repositories import import_run_repository
from app.repositories import tickets_report_times_repository as repository

logger = logging.getLogger(__name__)


def importar(db: Session, archivo, nombre_archivo: str | None = None):
    inicio = datetime.now()
    lote_id = uuid4()

    try:
        verificar_conexion_sqlserver(db)
    except Exception as exc:
        db.rollback()
        raise ConnectionError("No hay conexión con SQL Server") from exc

    try:
        df, filas_excel, tickets_distintos = procesar_tickets_report_times(archivo)
        repository.bloquear_importacion(db)

        auditoria = import_run_repository.crear(
            db=db,
            tipo="tickets_report_times",
            nombre_archivo=nombre_archivo,
            fecha_inicio=inicio,
            sqlite_status="NO_APLICA",
            sqlserver_status="PROCESSING",
        )

        filas_staging = repository.cargar_staging(db, df, lote_id)
        db.flush()
        if filas_staging != len(df):
            raise RuntimeError("La cantidad cargada al staging no coincide")

        clasificacion = repository.clasificar_cambios(db, lote_id)
        if sum(clasificacion.values()) != filas_staging:
            raise RuntimeError("La clasificación de acciones no cuadra")

        repository.sincronizar_lote(db, lote_id, clasificacion)
        repository.limpiar_staging_lote(db, lote_id)
        total_acciones = repository.contar_total_acciones(db)

        import_run_repository.completar(
            db=db,
            import_run=auditoria,
            fecha_fin=datetime.now(),
            filas_excel=filas_excel,
            filas_aceptadas=filas_staging,
            filas_rechazadas=0,
            nuevos=clasificacion["nuevos"],
            modificados=clasificacion["modificados"],
            sin_cambios=clasificacion["sin_cambios"],
            sqlite_status="NO_APLICA",
            sqlserver_status="SUCCESS",
        )
        auditoria_id = int(auditoria.Eir_ID)
        hay_cambios = bool(clasificacion["nuevos"] or clasificacion["modificados"])
        commit_with_cache_coherence(db, "tickets_report_times", changed=hay_cambios)
        invalidate_sources_safely_after_commit("tickets_report_times", changed=hay_cambios)

        logger.info(
            "Importación de tiempos completada: lote=%s nuevos=%d "
            "modificados=%d sin_cambios=%d",
            lote_id, clasificacion["nuevos"],
            clasificacion["modificados"], clasificacion["sin_cambios"],
        )
        return {
            "tipo": "tickets_report_times",
            "tabla_staging": "stg_tickets_report_times",
            "tabla_destino": "tickets_report_times",
            "lote_id": str(lote_id),
            "auditoria_id": auditoria_id,
            "filas_excel": filas_excel,
            "filas_procesadas": len(df),
            "filas_staging": filas_staging,
            "filas_rechazadas": 0,
            "nuevos": clasificacion["nuevos"],
            "modificados": clasificacion["modificados"],
            "sin_cambios": clasificacion["sin_cambios"],
            "tickets_distintos": tickets_distintos,
            "total_acciones": total_acciones,
            "mensaje": "Reporte de tiempos importado correctamente",
        }

    except Exception as exc:
        db.rollback()
        logger.exception("Error importando tiempos: lote=%s", lote_id)
        try:
            auditoria_error = import_run_repository.crear(
                db=db,
                tipo="tickets_report_times",
                nombre_archivo=nombre_archivo,
                fecha_inicio=inicio,
                sqlite_status="NO_APLICA",
                sqlserver_status="ERROR",
            )
            import_run_repository.marcar_error(
                db=db, import_run=auditoria_error,
                fecha_fin=datetime.now(), error=exc,
                sqlite_status="NO_APLICA", sqlserver_status="ERROR",
            )
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("No se pudo auditar la importación fallida")
        raise


def _horas(valor) -> float:
    return float(Decimal(str(valor or 0)).quantize(Decimal("0.01")))


def _segundos(valor) -> float:
    return float(
        Decimal(str(valor or 0)).quantize(Decimal("0.01"))
    )

def _periodo(anio: int, mes: int) -> str:
    return f"{int(anio):04d}-{int(mes):02d}"


def obtener_opciones_filtros(db: Session, grupo_resolutor: str | None = "BASE DE DATOS Y EBS"):
    return repository.obtener_opciones_filtros(db, grupo_resolutor)

def obtener_kpis(
    db: Session,
    filtros: TicketsReportTimesDashboardFilters
):
    datos = repository.obtener_kpis(db, filtros)

    total_tickets = int(datos["total_tickets"] or 0)
    total_proyectos = int(datos["total_proyectos"] or 0)
    total_resolutores = int(datos["total_resolutores"] or 0)

    horas = Decimal(str(datos["horas_totales"] or 0))
    segundos = Decimal(str(datos["segundos_totales"] or 0))

    meses = int(datos["meses_con_datos"] or 0)
    tickets_mensuales = int(
        datos["tickets_mensuales_acumulados"] or 0
    )

    promedio_horas = 0.0
    promedio_segundos = 0.0
    promedio_tickets = 0.0

    if meses > 0:
        promedio_horas = _horas(
            horas / Decimal(meses)
        )

        promedio_segundos = _segundos(
            segundos / Decimal(meses)
        )

        promedio_tickets = float(
            (
                Decimal(tickets_mensuales)
                / Decimal(meses)
            ).quantize(Decimal("0.01"))
        )

    criticos = int(datos["alta_criticidad"] or 0)

    porcentaje_criticos = (
        round(100 * criticos / total_tickets, 2)
        if total_tickets > 0
        else 0.0
    )

    return {
        "total_tickets": total_tickets,
        "total_proyectos": total_proyectos,
        "horas_totales": _horas(horas),
        "segundos_totales": _segundos(segundos),
        "total_resolutores": total_resolutores,
        "promedio_horas": promedio_horas,
        "promedio_segundos": promedio_segundos,
        "promedio_tickets": promedio_tickets,
        "alta_criticidad": criticos,
        "porcentaje_alta_criticidad": porcentaje_criticos,
    }


def obtener_volumen_mensual(
    db: Session,
    filtros: TicketsReportTimesDashboardFilters
):
    return [
        {
            "anio": int(r["anio"]),
            "mes": int(r["mes"]),
            "periodo": _periodo(r["anio"], r["mes"]),
            "tickets": int(r["tickets"]),
            "acciones": int(r["acciones"]),
            "horas_totales": _horas(r["horas_totales"]),
            "segundos_totales": _segundos(r["segundos_totales"]),
        }
        for r in repository.obtener_volumen_mensual(db, filtros)
    ]


def _resumen(
    db: Session,
    filtros: TicketsReportTimesDashboardFilters
) -> dict:

    r = repository.obtener_resumen(db, filtros)

    return {
        "tickets_distintos": int(r["tickets_distintos"] or 0),
        "acciones": int(r["acciones"] or 0),
        "horas_totales": _horas(r["horas_totales"]),
        "segundos_totales": _segundos(r["segundos_totales"]),
        "proyectos_distintos": int(r["proyectos_distintos"] or 0),
        "resolutores_distintos": int(r["resolutores_distintos"] or 0),
    }

def _item_mensual(r, dimension: str) -> dict:
    """Un único contrato de conversión para las tablas y las matrices completas."""
    item = {
        "anio": int(r["anio"]),
        "mes": int(r["mes"]),
        "periodo": _periodo(r["anio"], r["mes"]),
        dimension: r[dimension],
        "tickets": int(r["tickets"]),
        "acciones": int(r["acciones"]),
        "horas_totales": _horas(r["horas_totales"]),
        "segundos_totales": _segundos(r["segundos_totales"]),
    }
    if dimension == "proyecto":
        item["resolutores_distintos"] = int(r["resolutores_distintos"] or 0)
    return item


def _tabla(
    db: Session,
    filtros: TicketsReportTimesDashboardFilters,
    dimension: str,
    pagina: int,
    tamano: int
):
    datos = repository.obtener_tabla(
        db, filtros, dimension, pagina, tamano
    )
    items = [_item_mensual(r, dimension) for r in datos["items"]]
    total = datos["total"]

    return {
        "resumen": _resumen(db, filtros),
        "items": items,
        "total": total,
        "pagina": pagina,
        "tamano": tamano,
        "total_paginas": (total + tamano - 1) // tamano,
    }


def obtener_tiempos_resolutores(db: Session, filtros: TicketsReportTimesDashboardFilters,
                                 pagina: int = 1, tamano: int = 25):
    return _tabla(db, filtros, "resolutor", pagina, tamano)


def obtener_tiempos_proyectos(db: Session, filtros: TicketsReportTimesDashboardFilters,
                               pagina: int = 1, tamano: int = 25):
    return _tabla(db, filtros, "proyecto", pagina, tamano)


def _matriz_completa(db: Session, filtros: TicketsReportTimesDashboardFilters, dimension: str):
    datos = repository.obtener_matriz(db, filtros, dimension)
    return {
        "resumen": _resumen(db, filtros),
        "items": [_item_mensual(r, dimension) for r in datos["items"]],
        "total": datos["total"],
    }


def obtener_matriz_resolutores(db: Session, filtros: TicketsReportTimesDashboardFilters):
    return _matriz_completa(db, filtros, "resolutor")


def obtener_matriz_proyectos(db: Session, filtros: TicketsReportTimesDashboardFilters):
    return _matriz_completa(db, filtros, "proyecto")


def _grafico(
    db: Session,
    filtros: TicketsReportTimesDashboardFilters,
    dimension: str,
    limite: int
):
    datos = repository.obtener_grafico(
        db, filtros, dimension, limite
    )

    mapa_horas = {
        (r["nombre"], _periodo(r["anio"], r["mes"])):
            _horas(r["horas"])
        for r in datos["mensual"]
    }

    mapa_segundos = {
        (r["nombre"], _periodo(r["anio"], r["mes"])):
            _segundos(r["segundos"])
        for r in datos["mensual"]
    }

    return {
        "periodos": datos["periodos"],
        "series": [
            {
                "nombre": r["nombre"],
                "horas_totales": _horas(r["horas_totales"]),
                "segundos_totales": _segundos(
                    r["segundos_totales"]
                ),
                "mensual": [
                    {
                        "periodo": p,
                        "horas": mapa_horas.get(
                            (r["nombre"], p), 0.0
                        ),
                        "segundos": mapa_segundos.get(
                            (r["nombre"], p), 0.0
                        ),
                    }
                    for p in datos["periodos"]
                ],
            }
            for r in datos["ranking"]
        ],
        "limite": limite,
    }


def obtener_tiempos_resolutores_grafico(db: Session, filtros: TicketsReportTimesDashboardFilters,
                                         limite: int = 10):
    return _grafico(db, filtros, "resolutor", limite)


def obtener_tiempos_proyectos_grafico(db: Session, filtros: TicketsReportTimesDashboardFilters,
                                       limite: int = 10):
    return _grafico(db, filtros, "proyecto", limite)


# Explorador de acciones de informes mensuales: sin alterar fórmulas del dashboard.
def obtener_explorador_informes(
    db: Session,
    filtros: TicketsReportTimesDashboardFilters,
    resolutor: str | None = None,
    buscar_ticket: str = "",
    pagina: int = 1,
    tamano: int = 25,
):
    datos = repository.obtener_explorador_informes(
        db, filtros, resolutor, buscar_ticket, pagina, tamano
    )
    resumen = datos["resumen"]
    total = int(datos["total"])
    return {
        "resumen": {
            "tickets_distintos": int(resumen["tickets_distintos"] or 0),
            "acciones": int(resumen["acciones"] or 0),
            "horas_totales": _horas(resumen["horas_totales"]),
            "segundos_totales": _segundos(resumen["segundos_totales"]),
            "proyectos_distintos": int(resumen["proyectos_distintos"] or 0),
            "resolutores_distintos": int(resumen["resolutores_distintos"] or 0),
        },
        "items": [
            {
                **ticket,
                "acciones_total": int(ticket["acciones_total"]),
                "segundos_totales": _segundos(ticket["segundos_totales"]),
                "horas_totales": _horas(ticket["horas_totales"]),
                "intervenciones": [
                    {
                        **accion,
                        "Report_Time_ID": int(accion["Report_Time_ID"]),
                        "Segundos": _segundos(accion["Segundos"]),
                        "Minutos": (
                            _segundos(accion["Minutos"])
                            if accion["Minutos"] is not None else None
                        ),
                        "Horas": float(accion["Horas"] or 0),
                    }
                    for accion in ticket["intervenciones"]
                ],
            }
            for ticket in datos["items"]
        ],
        "periodos_disponibles": datos["periodos_disponibles"],
        "resolutores_disponibles": datos["resolutores_disponibles"],
        "total": total,
        "pagina": pagina,
        "tamano": tamano,
        "total_paginas": (total + tamano - 1) // tamano,
    }


# ============================================================================
# Dashboard de ocupabilidad — agregaciones y contratos nuevos.
# ============================================================================
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP
import unicodedata

from app.schemas.tickets_report_times_schema import TicketsOcupabilidadFiltros
from app.repositories.tickets_ocupabilidad_sql import limites as limites_ocupabilidad


def _ocup_decimal(valor) -> Decimal:
    return Decimal(str(valor or 0))


def _ocup_segundos(valor) -> float:
    # Conservar precisión de los segundos para conciliación y formato h/min.
    return float(_ocup_decimal(valor))


def _ocup_horas(segundos) -> float:
    return float((_ocup_decimal(segundos) / Decimal(3600)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _ocup_numero(valor) -> float:
    return float(_ocup_decimal(valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _ocup_meses(desde: date | None, hasta: date | None) -> list[str]:
    if desde is None or hasta is None or desde > hasta:
        return []
    inicio = desde.year * 12 + desde.month - 1
    fin = hasta.year * 12 + hasta.month - 1
    return [f"{i // 12:04d}-{i % 12 + 1:02d}" for i in range(inicio, fin + 1)]


def _ocup_lunes(dia: date) -> date:
    return dia - timedelta(days=dia.weekday())


def _ocup_rango_datos(filas):
    fechas_min = [r["fecha_min"] for r in filas if r.get("fecha_min") is not None]
    fechas_max = [r["fecha_max"] for r in filas if r.get("fecha_max") is not None]
    return min(fechas_min, default=None), max(fechas_max, default=None)


def obtener_opciones_ocupabilidad(db: Session):
    filtros = TicketsOcupabilidadFiltros(todos_proyectos=True)
    filas = repository.obtener_opciones_ocupabilidad(db, filtros)
    desde, hasta = _ocup_rango_datos(filas)
    semanas = []
    if desde and hasta:
        lunes = _ocup_lunes(desde)
        while lunes <= hasta:
            domingo = lunes + timedelta(days=6)
            semanas.append({"desde": lunes, "hasta": domingo, "periodos": _ocup_meses(lunes, domingo)})
            lunes += timedelta(days=7)
    # El catálogo contiene tanto prioridades efectivas como originales del explorador.
    # Agrupar variantes de mayúsculas para no ofrecer dos filtros equivalentes en SQL CI.
    originales = repository.obtener_prioridades_explorador_ocupabilidad(db, filtros)
    def catalogo(registros, campo, clave=str.lower):
        valores = {}
        for r in registros:
            valor = r.get(campo)
            if valor:
                valores.setdefault(clave(valor), valor)
        return sorted(valores.values(), key=clave)
    prioridades = catalogo([*filas, *originales], "prioridad", str.casefold)
    return {
        "fecha_min": desde, "fecha_max": hasta,
        "grupos_resolutores": [filtros.grupo_resolutor],
        "proyectos": list(dict.fromkeys(r["proyecto"] for r in filas if r.get("proyecto") is not None)),
        "prioridades": prioridades,
        "estados": catalogo([*filas, *originales], "estado"),
        "tipos_ticket": catalogo(originales, "tipo_ticket"),
        # SQL ya distingue las categorías según la colación de Motivo.
        # No aplicar normalización de resolutores ni agrupar otras categorías.
        "motivos_ticket": sorted({r["motivo"] for r in originales if r.get("motivo")}, key=lambda v: (v.lower(), v)),
        "periodos": _ocup_meses(desde, hasta), "semanas": semanas,
    }


def obtener_kpis_ocupabilidad(db: Session, filtros: TicketsOcupabilidadFiltros):
    filas = repository.obtener_kpis_ocupabilidad(db, filtros)
    global_ = next((r for r in filas if r["es_total"]), {})
    mensual = [r for r in filas if not r["es_total"]]
    meses = len(mensual)
    segundos = _ocup_decimal(global_.get("segundos"))
    promedio_segundos = segundos / Decimal(meses) if meses else Decimal(0)
    promedio_tickets = Decimal(sum(int(r["tickets"]) for r in mensual)) / Decimal(meses) if meses else Decimal(0)
    return {
        "total_tickets": int(global_.get("tickets") or 0),
        "horas_totales": _ocup_horas(segundos), "segundos_totales": _ocup_segundos(segundos),
        "promedio_horas": _ocup_horas(promedio_segundos), "promedio_segundos": _ocup_segundos(promedio_segundos),
        "promedio_tickets": _ocup_numero(promedio_tickets),
        "total_resolutores": int(global_.get("resolutores") or 0),
        "meses_con_datos": meses,
    }


def _ocup_columnas_mensuales(filtros, filas, *, aplicar_periodo=True):
    desde, hasta_excl = limites_ocupabilidad(filtros, aplicar_periodo=aplicar_periodo)
    if desde >= hasta_excl:
        return []
    datos = sorted({_periodo(r["anio"], r["mes"]) if "anio" in r else r["periodo"] for r in filas})
    def mes_fecha(p):
        return date.fromisoformat(p + "-01")
    # Si se solicitó un rango explícito, incluir también meses sin registros.
    explicito = aplicar_periodo and bool(filtros.periodo)
    primero = desde if filtros.desde or explicito else (mes_fecha(datos[0]) if datos else None)
    ultimo = hasta_excl - timedelta(days=1) if filtros.hasta or explicito else (mes_fecha(datos[-1]) if datos else None)
    return _ocup_meses(primero, ultimo)


def obtener_volumen_mensual_ocupabilidad(db: Session, filtros: TicketsOcupabilidadFiltros):
    filas = repository.obtener_volumen_mensual_ocupabilidad(db, filtros)
    columnas = _ocup_columnas_mensuales(filtros, filas, aplicar_periodo=False)
    por_mes = {_periodo(r["anio"], r["mes"]): r for r in filas}
    resultado = []
    for p in columnas:
        r = por_mes.get(p, {})
        anio, mes = map(int, p.split('-'))
        resultado.append({"anio": anio, "mes": mes, "periodo": p,
                          "tickets": int(r.get("tickets") or 0), "acciones": int(r.get("acciones") or 0),
                          "horas_totales": _ocup_horas(r.get("segundos")), "segundos_totales": _ocup_segundos(r.get("segundos"))})
    return resultado


def _ocup_busqueda(valor: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', valor.casefold()) if not unicodedata.combining(c))


def _ocup_matriz(filas, columnas, buscar: str = ""):
    mapa = defaultdict(lambda: defaultdict(Decimal))
    consulta = _ocup_busqueda(buscar.strip())
    validas = set(columnas)
    for r in filas:
        if r["periodo"] in validas and (not consulta or consulta in _ocup_busqueda(r["nombre"])):
            mapa[r["nombre"]][r["periodo"]] += _ocup_decimal(r["segundos"])
    totales = {p: sum((v.get(p, Decimal(0)) for v in mapa.values()), Decimal(0)) for p in columnas}
    return mapa, totales


def _ocup_orden(mapa):
    return sorted(mapa, key=lambda nombre: (-sum(mapa[nombre].values(), Decimal(0)), _ocup_busqueda(nombre), nombre))


def _cargar_dimension_ocupabilidad(db, filtros, dimension, granularidad, semana_desde):
    """Solo agregados de SQL; conserva resolución de semana y columnas originales."""
    if granularidad == "semanal":
        if semana_desde is None:
            _, ultima = _ocup_rango_datos(repository.obtener_opciones_ocupabilidad(db, filtros))
            if ultima is None:
                inicio, fin = limites_ocupabilidad(filtros)
                ultima = fin - timedelta(days=1) if inicio < fin and (filtros.hasta or filtros.periodo) else None
            semana_desde = _ocup_lunes(ultima) if ultima else None
        columnas = [(semana_desde + timedelta(days=i)).isoformat() for i in range(7)] if semana_desde else []
        filas = repository.obtener_dimension_ocupabilidad(db, filtros, dimension, granularidad, semana_desde) if semana_desde else []
    else:
        semana_desde = None
        filas = repository.obtener_dimension_ocupabilidad(db, filtros, dimension, granularidad)
        columnas = _ocup_columnas_mensuales(filtros, filas)
    return semana_desde, columnas, filas


def _dimension_ocupabilidad(db, filtros, dimension, granularidad, semana_desde, *, cache_dashboard=False):
    if not cache_dashboard or getattr(filtros, "prioridad", None) or getattr(filtros, "estados", []):
        return _cargar_dimension_ocupabilidad(db, filtros, dimension, granularidad, semana_desde)
    return cached_consolidated_read(
        db, 'tickets_ocupabilidad', 'dimension_agregada', filtros,
        {'dimension': dimension, 'granularidad': granularidad, 'semana_desde': semana_desde},
        lambda: _cargar_dimension_ocupabilidad(db, filtros, dimension, granularidad, semana_desde),
    )


def obtener_tabla_ocupabilidad(db: Session, filtros: TicketsOcupabilidadFiltros, dimension: str,
                                granularidad: str, semana_desde: date | None, pagina: int,
                                tamano: int, buscar: str = "", *, cache_dashboard: bool = False):
    semana_desde, columnas, filas = _dimension_ocupabilidad(
        db, filtros, dimension, granularidad, semana_desde, cache_dashboard=cache_dashboard)
    mapa, totales = _ocup_matriz(filas, columnas, buscar)
    nombres = _ocup_orden(mapa)
    items = []
    for nombre in nombres[(pagina - 1) * tamano:pagina * tamano]:
        valores = {p: mapa[nombre].get(p, Decimal(0)) for p in columnas}
        total = sum(valores.values(), Decimal(0))
        items.append({"nombre": nombre, "valores": {p: _ocup_horas(v) for p, v in valores.items()},
                      "segundos": {p: _ocup_segundos(v) for p, v in valores.items()},
                      "horas_totales": _ocup_horas(total), "segundos_totales": _ocup_segundos(total)})
    total = sum(totales.values(), Decimal(0))
    return {"granularidad": granularidad, "semana_desde": semana_desde, "columnas": columnas,
            "items": items, "totales_columnas": {p: _ocup_horas(v) for p, v in totales.items()},
            "segundos_columnas": {p: _ocup_segundos(v) for p, v in totales.items()},
            "horas_total_filtrado": _ocup_horas(total), "segundos_total_filtrado": _ocup_segundos(total),
            "total_entidades": len(nombres), "pagina": pagina, "tamano": tamano,
            "total_paginas": (len(nombres) + tamano - 1) // tamano}


def obtener_grafico_ocupabilidad(db: Session, filtros: TicketsOcupabilidadFiltros, dimension: str,
                                  limite: int | None = None, *, cache_dashboard: bool = False):
    _, periodos, filas = _dimension_ocupabilidad(
        db, filtros, dimension, 'mensual', None, cache_dashboard=cache_dashboard)
    mapa, totales = _ocup_matriz(filas, periodos)
    nombres = _ocup_orden(mapa)
    series = []
    for nombre in nombres[:limite] if limite is not None else nombres:
        total = sum(mapa[nombre].values(), Decimal(0))
        series.append({"nombre": nombre, "horas_totales": _ocup_horas(total),
                       "segundos_totales": _ocup_segundos(total), "mensual": [
                           {"periodo": p, "horas": _ocup_horas(mapa[nombre].get(p)), "segundos": _ocup_segundos(mapa[nombre].get(p))}
                           for p in periodos]})
    total = sum(totales.values(), Decimal(0))
    return {"periodos": periodos, "series": series, "limite": limite, "total_entidades": len(nombres),
            "horas_total_filtrado": _ocup_horas(total), "segundos_total_filtrado": _ocup_segundos(total)}




def _resumen_explorador(tickets, intervenciones, resolutores, segundos):
    segundos = _ocup_decimal(segundos)
    return dict(tickets_distintos=int(tickets or 0), intervenciones=int(intervenciones or 0),
                resolutores_distintos=int(resolutores or 0), segundos_totales=_ocup_segundos(segundos),
                minutos_totales=_ocup_numero(segundos / Decimal(60)), horas_totales=_ocup_horas(segundos))


def obtener_tickets_ocupabilidad(db, filtros, pagina, tamano, buscar_ticket='', *, buscar_resolutor='', tipo_ticket=None, motivos=None):
    criterios = {}
    if buscar_resolutor:
        criterios["buscar_resolutor"] = buscar_resolutor
    if tipo_ticket:
        criterios["tipo_ticket"] = tipo_ticket
    if motivos:
        criterios["motivos"] = motivos
    filas = repository.obtener_tickets_ocupabilidad(db, filtros, pagina, tamano, buscar_ticket, **criterios)
    primero = filas[0] if filas else {}
    resumen = _resumen_explorador(primero.get('resumen_tickets'), primero.get('resumen_intervenciones'),
                                primero.get('resumen_resolutores'), primero.get('resumen_segundos'))
    items = []
    for fila in filas:
        if fila.get('Ticket_ID') is None:
            continue
        item = {k: v for k, v in fila.items() if not k.startswith('resumen_')}
        segundos = _ocup_decimal(item['Segundos_Totales'])
        item.update(Segundos_Totales=_ocup_segundos(segundos), Minutos_Totales=_ocup_numero(segundos / Decimal(60)),
                    Horas_Totales=_ocup_horas(segundos))
        items.append(item)
    total = resumen['tickets_distintos']
    return dict(resumen=resumen, items=items, total=total, pagina=pagina, tamano=tamano,
                total_paginas=(total + tamano - 1) // tamano)


def obtener_intervenciones_ocupabilidad(db, filtros, ticket_id, *, buscar_resolutor='', tipo_ticket=None, motivos=None):
    criterios = {}
    if buscar_resolutor:
        criterios["buscar_resolutor"] = buscar_resolutor
    if tipo_ticket:
        criterios["tipo_ticket"] = tipo_ticket
    if motivos:
        criterios["motivos"] = motivos
    filas = repository.obtener_intervenciones_ocupabilidad(db, filtros, ticket_id, **criterios)
    segundos = sum((_ocup_decimal(r['Segundos_Calculo']) for r in filas), Decimal(0))
    resumen = _resumen_explorador(len({r['Ticket_ID'] for r in filas}), len(filas),
                                len({r['ResolutorCanonico'] for r in filas}), segundos)
    return dict(ticket_id=ticket_id, resumen=resumen,
                items=[{k:v for k,v in r.items() if k != 'ResolutorCanonico'} for r in filas])


from app.schemas.tickets_report_times_schema import TicketsOcupabilidadDrilldownAccion


def obtener_drilldown_ocupabilidad(db, filtros, resolutor, dia, semana_desde,
                                   pagina=1, tamano=25, buscar_ticket=''):
    filas = repository.obtener_drilldown_ocupabilidad(
        db, filtros, resolutor, dia, semana_desde, pagina, tamano, buscar_ticket)
    primera = filas[0] if filas else {}
    total = int(primera.get('resumen_tickets') or 0)
    segundos = _ocup_decimal(primera.get('resumen_segundos'))
    segundos_celda = _ocup_decimal(primera.get('segundos_celda'))
    items = {}
    sumas = defaultdict(Decimal)
    identidades = set()
    campos = TicketsOcupabilidadDrilldownAccion.model_fields
    for fila in filas:
        ticket_id = fila.get('ticket_pagina')
        if ticket_id is None:
            continue
        identidad = (fila['Fuente'], fila['Evento_ID'])
        if identidad in identidades or fila['Ticket_ID'] != ticket_id:
            raise RuntimeError('Identidad de intervención duplicada o inconsistente')
        identidades.add(identidad)
        if ticket_id not in items:
            # SQL ordena primero la intervención más reciente de cada ticket.
            items[ticket_id] = dict(
                Ticket_ID=ticket_id, Ticket_type=fila['Ticket_type'],
                Proyecto='Varios proyectos' if fila['proyectos_total'] > 1 else fila['Proyecto'],
                Nombre_Resolutor=fila['Resolutor'], Prioridad=fila['Prioridad'], Estado=fila['Estado'],
                primera_intervencion=fila['primera_intervencion'], ultima_intervencion=fila['ultima_intervencion'],
                acciones_total=int(fila['acciones_total']), segundos_totales=_ocup_decimal(fila['segundos_totales']),
                intervenciones=[])
        accion = {k: fila[k] for k in campos}
        sumas[ticket_id] += _ocup_decimal(accion['Segundos'])
        accion['Segundos'] = _ocup_segundos(accion['Segundos'])
        items[ticket_id]['intervenciones'].append(accion)
    for ticket_id, item in items.items():
        if len(item['intervenciones']) != item['acciones_total'] or sumas[ticket_id] != item['segundos_totales']:
            raise RuntimeError('El detalle efectivo no coincide con la agregación del ticket')
        item['horas_totales'] = _ocup_horas(item['segundos_totales'])
        item['segundos_totales'] = _ocup_segundos(item['segundos_totales'])
    return dict(resolutor=resolutor.strip(), dia=dia, semana_desde=semana_desde,
                segundos_celda=_ocup_segundos(segundos_celda), horas_celda=_ocup_horas(segundos_celda),
                resumen=dict(tickets_distintos=total, intervenciones=int(primera.get('resumen_acciones') or 0),
                             segundos_totales=_ocup_segundos(segundos), horas_totales=_ocup_horas(segundos)),
                items=list(items.values()), total=total, pagina=pagina, tamano=tamano,
                total_paginas=(total + tamano - 1) // tamano)



