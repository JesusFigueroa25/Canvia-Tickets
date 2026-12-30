"""Construir tabla y gráfico desde el mismo agregado base de Horas."""
from collections import defaultdict
from decimal import Decimal
from app.services.resolutor_dashboard_service import MESES
from app.core.resolutor_horas_cache_namespaces import HORAS_POR_MODULO
from app.services.resolutor_horas_identity import Identidades, cargar_catalogo, nombre_visible

CERO = Decimal(0)
SEGUNDOS_HORA = Decimal(3600)
VERSION = "horas_v1_identidad_s06"


def _medida(segundos):
    return {"tickets": 0, "segundos": float(segundos), "horas": float(segundos / SEGUNDOS_HORA)}


def construir_rendimiento_horas(agregado, seleccionado, pagina=1, tamano=20, catalogo=None):
    filas = agregado["filas"]
    mapa = Identidades(filas, agregado["asignados"], catalogo if catalogo is not None else cargar_catalogo())
    autor, estado, candidatos = mapa.seleccionar_autor(seleccionado)
    opciones = mapa.opciones()
    mensual = defaultdict(lambda: defaultdict(Decimal))
    for row in filas:
        nombre = nombre_visible(row["nombre_resolutor"])
        if estado != "todos" and nombre != autor:
            continue
        seg = Decimal(str(row["segundos"])) if row["segundos"] is not None else None
        if seg is None or not seg.is_finite() or seg < 0:
            continue
        mensual[nombre][int(row["anio"]), int(row["mes"])] += seg
    periodos_claves = sorted({p for meses in mensual.values() for p in meses})
    periodos = [{"anio": y, "mes": m, "periodo": f"{MESES[m]}-{y%100:02d}"} for y, m in periodos_claves]
    totales_mes = {p: sum((v.get(p, CERO) for v in mensual.values()), CERO) for p in periodos_claves}
    general = sum(totales_mes.values(), CERO)
    total_por_autor = {nombre: sum(v.values(), CERO) for nombre, v in mensual.items()}
    ranking = sorted(total_por_autor, key=lambda a: (-total_por_autor[a], a))
    inicio = (pagina - 1) * tamano
    por_nombre = {o["nombre_resolutor"]: o for o in opciones}
    return {
        "metrica": "horas", "periodos": periodos,
        "resolutores": [{
            "nombre_resolutor": nombre, "total_tickets": 0,
            "total_segundos": float(total_por_autor[nombre]),
            "total_horas": float(total_por_autor[nombre] / SEGUNDOS_HORA),
            "mensual": [{"periodo": p["periodo"], **_medida(mensual[nombre].get(clave, CERO))}
                        for p, clave in zip(periodos, periodos_claves)],
            "identidad": por_nombre[nombre],
        } for nombre in ranking[inicio:inicio + tamano]],
        "totales_mensuales": [{"periodo": p["periodo"], **_medida(totales_mes[clave])}
                            for p, clave in zip(periodos, periodos_claves)],
        "total_general": 0, "total_general_segundos": float(general),
        "total_general_horas": float(general / SEGUNDOS_HORA),
        "total_resolutores": len(ranking), "pagina": pagina, "tamano": tamano,
        "total_paginas": (len(ranking) + tamano - 1) // tamano,
        "opciones_resolutores": [o["nombre_resolutor"] for o in opciones],
        "identidades_resolutores": opciones,
        "estado_resolutor": estado, "resolutor_horas": autor,
        "candidatos_resolutor": candidatos,
    }


def obtener_rendimiento_horas(db, modulo, filtros, pagina=1, tamano=20, *, cache_dashboard=False):
    from app.repositories.resolutor_horas_repository import filtros_sin_asignado, obtener_agregado_horas
    base = filtros_sin_asignado(filtros)
    loader = lambda: obtener_agregado_horas(db, modulo, base)
    if cache_dashboard:
        from app.services.consolidated_dashboard_cache import cached_consolidated_read
        agregado = cached_consolidated_read(
            db, HORAS_POR_MODULO[modulo], "resolutores_agregado", base,
            {"metrica": "horas", "version": VERSION}, loader,
        )
    else:
        agregado = loader()
    return construir_rendimiento_horas(agregado, filtros.nombre_resolutor, pagina, tamano)


def obtener_top_horas(db, modulo, filtros, limite=5, *, cache_dashboard=False):
    tabla = obtener_rendimiento_horas(db, modulo, filtros, 1, limite, cache_dashboard=cache_dashboard)
    return {k: v for k, v in tabla.items() if k not in ("pagina", "tamano", "total_paginas")} | {"limite": limite}


def validar_filtros_horas(filtros):
    """Validaciones nuevas solo para Horas. Tickets conserva su contrato."""
    from fastapi import HTTPException
    if filtros.desde and filtros.hasta and filtros.desde > filtros.hasta:
        raise HTTPException(status_code=422, detail="La fecha Desde no puede superar Hasta.")
    if filtros.nombre_resolutor and len(filtros.nombre_resolutor) > 300:
        raise HTTPException(status_code=422, detail="El resolutor supera 300 caracteres.")
