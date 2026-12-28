"""Operaciones puras sobre intervalos [inicio, fin), en segundos registrados.

No ajusta a jornadas laborales ni infiere tiempos pendientes. La precisión
de origen es datetime2(0); todos los límites se mantienen como datetime.
"""
from datetime import date, datetime, time, timedelta
from typing import Iterable, Iterator

Intervalo = tuple[datetime, datetime]


def unir_intervalos(intervalos: Iterable[Intervalo]) -> list[Intervalo]:
    """Une intervalos superpuestos o contiguos, sin rellenar huecos."""
    resultado: list[Intervalo] = []
    for inicio, fin in sorted(intervalos):
        if inicio >= fin:
            continue
        if resultado and inicio <= resultado[-1][1]:
            anterior, ultimo = resultado[-1]
            resultado[-1] = (anterior, max(ultimo, fin))
        else:
            resultado.append((inicio, fin))
    return resultado


def recortar(intervalo: Intervalo, ventana: Intervalo) -> Intervalo | None:
    inicio = max(intervalo[0], ventana[0])
    fin = min(intervalo[1], ventana[1])
    return (inicio, fin) if inicio < fin else None


def segundos(intervalo: Intervalo) -> int:
    return int((intervalo[1] - intervalo[0]).total_seconds())


def rango_fechas(desde: date, hasta: date) -> Intervalo:
    """El límite hasta del dashboard es inclusivo."""
    if desde > hasta or hasta == date.max:
        raise ValueError("Rango de fechas inválido.")
    return datetime.combine(desde, time.min), datetime.combine(hasta + timedelta(days=1), time.min)


def periodos_diarios(ventana: Intervalo) -> Iterator[tuple[date, Intervalo]]:
    """Días civiles que intersectan el rango, incluyendo días sin datos."""
    dia = ventana[0].date()
    while datetime.combine(dia, time.min) < ventana[1]:
        inicio = datetime.combine(dia, time.min)
        # También protege el límite de datetime.max.
        fin = min(inicio + timedelta(days=1), ventana[1]) if dia < date.max else ventana[1]
        parte = recortar((inicio, fin), ventana)
        if parte:
            yield dia, parte
        if dia == date.max:
            break
        dia += timedelta(days=1)


def periodos_semanales(ventana: Intervalo) -> Iterator[tuple[date, Intervalo]]:
    """Semanas lunes-domingo, recortadas según los filtros globales."""
    dia = ventana[0].date()
    lunes = dia - timedelta(days=dia.weekday())
    while datetime.combine(lunes, time.min) < ventana[1]:
        inicio = datetime.combine(lunes, time.min)
        fin = (datetime.combine(lunes + timedelta(days=7), time.min)
               if lunes <= date.max - timedelta(days=7) else ventana[1])
        parte = recortar((inicio, fin), ventana)
        if parte:
            yield lunes, parte
        if lunes > date.max - timedelta(days=7):
            break
        lunes += timedelta(days=7)


def periodos_mensuales(ventana: Intervalo) -> Iterator[tuple[str, Intervalo]]:
    """Meses civiles, recortados según los filtros globales."""
    inicio = ventana[0].replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    while inicio < ventana[1]:
        if (inicio.year, inicio.month) == (9999, 12):
            fin = ventana[1]
        else:
            year, month = (inicio.year + 1, 1) if inicio.month == 12 else (inicio.year, inicio.month + 1)
            fin = datetime(year, month, 1)
        parte = recortar((inicio, fin), ventana)
        if parte:
            yield inicio.strftime("%Y-%m"), parte
        inicio = fin
