"""Métricas de duración de solapamiento para resolutores vigentes.

Lee exclusivamente relaciones verificadas por ParallelSnapshot y filtradas por
el catálogo activo. No consulta SQL, no altera el motor, no suma cruces dobles.

Una coincidencia es una intersección de una pareja NO dirigida de tickets padre
con un intervalo original. Un periodo único une coincidencias que se solapan
o son contiguas; su duración se cuenta una sola vez. El filtro de duración se
aplica a estos periodos únicos, no a la duración de cada pareja individual.
"""
from collections import defaultdict
from datetime import datetime
from typing import Iterable

from app.services.tickets_parallel_engine import ParallelSnapshot, ParentKey

# actor -> [(inicio, fin, par_padres)]
Cruce = tuple[datetime, datetime, tuple[ParentKey, ParentKey]]


def _cruces_unicos(snapshot: ParallelSnapshot, elegibles: set[ParentKey]):
    """No se cuentan dos veces las relaciones simétricas A→B / B→A."""
    por_resolutor: dict[str, list[Cruce]] = defaultdict(list)
    vistos = set()
    for base, relaciones in snapshot.relations.items():
        padre = base[:2]
        if padre not in elegibles:
            continue
        actor = base[2]
        for rel in relaciones:
            if rel.start >= rel.end or padre == rel.other:
                continue
            pareja = tuple(sorted((padre, rel.other)))
            clave = (actor, pareja, rel.start, rel.end)
            if clave in vistos:
                continue
            vistos.add(clave)
            por_resolutor[actor].append((rel.start, rel.end, pareja))
    return por_resolutor


def _periodos_unicos(cruces: Iterable[Cruce]):
    """Unión de intervalos, agregando tickets/coincidencias sin duplicaciones."""
    periodos = []
    for inicio, fin, pareja in sorted(cruces, key=lambda x: (x[0], x[1], x[2])):
        if not periodos or inicio > periodos[-1]['fin']:
            periodos.append({'inicio': inicio, 'fin': fin,
                             'parejas': {(pareja, inicio, fin)},
                             'tickets': set(pareja)})
        else:
            actual = periodos[-1]
            if fin > actual['fin']:
                actual['fin'] = fin
            actual['parejas'].add((pareja, inicio, fin))
            actual['tickets'].update(pareja)
    return periodos


def duracion_por_resolutor(
    snapshot: ParallelSnapshot,
    elegibles: set[ParentKey],
    *,
    minimo_segundos: int | None = None,
    maximo_segundos: int | None = None,
) -> list[dict]:
    """Agrega por actor; se respeta el filtro del padre base del dashboard.

    Cuando solo uno de los dos padres cumple proyecto/prioridad/tipo, el cruce
    cuenta para ese padre (misma semántica del explorador actual). En la cifra
    de tickets solo se incluyen padres elegibles; en la de coincidencias, cada
    pareja e intervalo seleccionados se cuentan una sola vez.
    """
    if minimo_segundos is not None and (type(minimo_segundos) is not int or minimo_segundos < 0):
        raise ValueError('El mínimo de duración no es válido.')
    if maximo_segundos is not None and (type(maximo_segundos) is not int or maximo_segundos < 0):
        raise ValueError('El máximo de duración no es válido.')
    if minimo_segundos is not None and maximo_segundos is not None and minimo_segundos > maximo_segundos:
        raise ValueError('El mínimo de duración no puede superar al máximo.')

    resultado = []
    for actor, cruces in _cruces_unicos(snapshot, elegibles).items():
        periodos = _periodos_unicos(cruces)
        if minimo_segundos is not None or maximo_segundos is not None:
            periodos = [
                p for p in periodos
                if (minimo_segundos is None or int((p['fin']-p['inicio']).total_seconds()) >= minimo_segundos)
                and (maximo_segundos is None or int((p['fin']-p['inicio']).total_seconds()) <= maximo_segundos)
            ]
        if not periodos:
            continue
        duraciones = [int((p['fin']-p['inicio']).total_seconds()) for p in periodos]
        tickets = {p for periodo in periodos for p in periodo['tickets'] if p in elegibles}
        coincidencias = {r for periodo in periodos for r in periodo['parejas']}
        total = sum(duraciones)
        resultado.append({
            'resolutor': actor,
            'tickets_distintos': len(tickets),
            'coincidencias': len(coincidencias),
            'periodos_unicos': len(periodos),
            'segundos_minimo': min(duraciones),
            'segundos_maximo': max(duraciones),
            'segundos_totales': total,
            'primera_coincidencia': min(p['inicio'] for p in periodos),
            'ultima_coincidencia': max(p['fin'] for p in periodos),
        })
    resultado.sort(key=lambda fila: (-fila['segundos_totales'], -fila['tickets_distintos'], fila['resolutor'].casefold()))
    return resultado



def segundos_coincidencia_ticket(
    snapshot: ParallelSnapshot,
    ticket_id: str,
    tipo_ticket: str,
    resolutor: str,
) -> int:
    """Segundos de coincidencia del ticket padre, sin duplicar superposiciones.

    El motor ya validó la cartera propia y generó las relaciones. Solo se
    consideran las relaciones de la identidad exacta (ticket, tipo, resolutor).
    No se resta primera_coincidencia de ultima_coincidencia: esos son extremos
    que pueden abarcar múltiples días sin simultaneidad continua.
    """
    clave = (ticket_id, tipo_ticket, resolutor)
    relaciones = snapshot.relations.get(clave, ())
    intervalos = sorted({(r.start, r.end) for r in relaciones
                         if r.start < r.end and r.other != clave[:2]})

    total = 0
    inicio_actual = fin_actual = None
    for inicio, fin in intervalos:
        if inicio_actual is None:
            inicio_actual, fin_actual = inicio, fin
        elif inicio <= fin_actual:
            if fin > fin_actual:
                fin_actual = fin
        else:
            total += int((fin_actual - inicio_actual).total_seconds())
            inicio_actual, fin_actual = inicio, fin
    if inicio_actual is not None:
        total += int((fin_actual - inicio_actual).total_seconds())
    return total
