"""Motor temporal de Tickets Paralelos v2, independiente de FastAPI y SQL.

Una identidad de atención es (usuario_id, Ticket_ID). Los cruces se calculan
después de consolidar intervalos por identidad. Las acciones originales se
conservan, sin deduplicación por contenido. La selección de metadatos es
determinista y permanece fija al subdividir una consulta.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from heapq import heappop, heappush
from types import MappingProxyType
from typing import Iterable, Mapping
from functools import cached_property
from unicodedata import normalize
from app.services.tickets_parallel_catalog import CatalogoVigentes
from app.services.tickets_parallel_periods import (
    Intervalo, rango_fechas, recortar, segundos, unir_intervalos,
)

INCIDENT = "Incident"
REQUEST = "Service Request"
TASK = "Task Ticket"
TIPOS_V2 = (INCIDENT, REQUEST, TASK)
_TIPOS = {tipo.casefold(): tipo for tipo in TIPOS_V2}
AtencionKey = tuple[int, str]


def _texto(valor: str | None) -> str:
    return normalize("NFC", valor or "").strip().casefold()


@dataclass(frozen=True)
class Accion:
    report_time_id: int
    clave: AtencionKey
    tipo: str
    resolutor_original: str
    grupo: str | None
    inicio_original: datetime
    fin_original: datetime
    inicio: datetime
    fin: datetime
    proyecto: str | None
    prioridad: str | None
    estado: str | None
    motivo: str | None
    descripcion: str | None = None

    @property
    def intervalo(self) -> Intervalo:
        return self.inicio, self.fin

    @property
    def orden_metadatos(self):
        return self.fin_original, self.inicio_original, self.report_time_id


@dataclass(frozen=True)
class Atencion:
    clave: AtencionKey
    resolutor: str
    acciones: tuple[Accion, ...]
    intervalos: tuple[Intervalo, ...]
    metadatos: Accion

    @property
    def tipo(self) -> str:
        return self.metadatos.tipo


@dataclass(frozen=True)
class Cruce:
    usuario_id: int
    ticket_a: str
    ticket_b: str
    inicio: datetime
    fin: datetime

    @property
    def claves(self) -> tuple[AtencionKey, AtencionKey]:
        return (self.usuario_id, self.ticket_a), (self.usuario_id, self.ticket_b)

    @property
    def intervalo(self) -> Intervalo:
        return self.inicio, self.fin


def _detectar_cruces(atenciones: Iterable[Atencion]) -> tuple[Cruce, ...]:
    """Barrido por identidad; solo se comparan intervalos todavía activos."""
    por_actor: dict[int, list[tuple[datetime, datetime, str]]] = defaultdict(list)
    for a in atenciones:
        actor, ticket = a.clave
        por_actor[actor].extend((ini, fin, ticket) for ini, fin in a.intervalos)
    cruces = []
    for actor, intervalos in por_actor.items():
        activos: dict[int, tuple[datetime, str]] = {}
        finales = []
        for idx, (inicio, fin, ticket) in enumerate(sorted(intervalos)):
            while finales and finales[0][0] <= inicio:
                _, vencido = heappop(finales)
                activos.pop(vencido, None)
            for fin_otro, otro in activos.values():
                if ticket == otro:
                    continue
                a, b = sorted((ticket, otro))
                cruces.append(Cruce(actor, a, b, inicio, min(fin, fin_otro)))
            activos[idx] = (fin, ticket)
            heappush(finales, (fin, idx))
    return tuple(sorted(cruces, key=lambda c: (c.usuario_id, c.inicio, c.fin, c.ticket_a, c.ticket_b)))


def _max_simultaneos(cruces: Iterable[Cruce]) -> int:
    """Máximo de tickets activos en el conjunto de pares de UN especialista."""
    eventos: dict[datetime, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for c in cruces:
        for ticket in (c.ticket_a, c.ticket_b):
            eventos[c.inicio][ticket] += 1
            eventos[c.fin][ticket] -= 1
    activos: dict[str, int] = {}
    maximo = 0
    for momento in sorted(eventos):
        for ticket, delta in eventos[momento].items():
            cantidad = activos.get(ticket, 0) + delta
            if cantidad:
                activos[ticket] = cantidad
            else:
                activos.pop(ticket, None)
        maximo = max(maximo, len(activos))
    return maximo


@dataclass(frozen=True)
class Metricas:
    acciones_originales: int
    tickets_evaluados: int
    tickets_paralelos: int
    coincidencias: int
    periodos_unicos: int
    segundos_minimo: int
    segundos_maximo: int
    segundos_totales: int
    max_simultaneos: int
    resolutores_evaluados: int
    resolutores_con_paralelismo: int

    @property
    def horas_simultaneidad(self) -> float:
        return round(self.segundos_totales / 3600, 4)

    @property
    def porcentaje_paralelismo(self) -> float:
        return round(100 * self.tickets_paralelos / self.tickets_evaluados, 2) if self.tickets_evaluados else 0.0


@dataclass(frozen=True)
class SnapshotTemporal:
    ventana: Intervalo
    atenciones: Mapping[AtencionKey, Atencion]
    cruces: tuple[Cruce, ...]

    def vista(
        self, *, tipos: Iterable[str] | None = None,
        proyectos: Iterable[str] | None = None, prioridad: str | None = None,
        motivo: str | None = None, usuario_id: int | None = None,
    ) -> "VistaTemporal":
        """Tipo delimita ambos extremos; los demás filtros solo la selección."""
        tipos_admitidos = set(TIPOS_V2 if tipos is None else tipos)
        if not tipos_admitidos.issubset(TIPOS_V2):
            raise ValueError("Tipo de ticket no admitido.")
        universo = {
            k for k, a in self.atenciones.items() if a.tipo in tipos_admitidos
            and (usuario_id is None or k[0] == usuario_id)
        }
        filtro_proyectos = {_texto(p) for p in (proyectos or ())}
        filtro_proyectos.discard("")
        seleccionados = frozenset(
            k for k in universo
            if (not filtro_proyectos or _texto(self.atenciones[k].metadatos.proyecto) in filtro_proyectos)
            and (not prioridad or _texto(self.atenciones[k].metadatos.prioridad) == _texto(prioridad))
            and (not motivo or _texto(self.atenciones[k].metadatos.motivo) == _texto(motivo))
        )
        cruces = tuple(
            c for c in self.cruces
            if all(k in universo for k in c.claves)
            and any(k in seleccionados for k in c.claves)
        )
        return VistaTemporal(self, self.ventana, seleccionados, cruces)


@dataclass(frozen=True)
class VistaTemporal:
    snapshot: SnapshotTemporal
    ventana: Intervalo
    candidatos: frozenset[AtencionKey]
    cruces: tuple[Cruce, ...]

    def periodo(self, ventana: Intervalo, *, usuario_id: int | None = None) -> "VistaTemporal":
        """Subdivide sin volver a escoger metadatos ni recalcular parejas."""
        parte = recortar(ventana, self.ventana)
        if parte is None:
            raise ValueError("El periodo no intersecta el rango seleccionado.")
        seleccion = frozenset(k for k in self.candidatos if usuario_id is None or k[0] == usuario_id)
        cruces = []
        for c in self.cruces:
            if usuario_id is not None and c.usuario_id != usuario_id:
                continue
            corte = recortar(c.intervalo, parte)
            if corte:
                cruces.append(Cruce(c.usuario_id, c.ticket_a, c.ticket_b, *corte))
        return VistaTemporal(self.snapshot, parte, seleccion, tuple(cruces))

    @cached_property
    def evaluados(self) -> frozenset[AtencionKey]:
        return frozenset(k for k in self.candidatos if any(
            recortar(i, self.ventana) for i in self.snapshot.atenciones[k].intervalos
        ))

    @cached_property
    def paralelos(self) -> frozenset[AtencionKey]:
        return frozenset(k for c in self.cruces for k in c.claves if k in self.candidatos)

    @cached_property
    def cruces_por_ticket(self) -> Mapping[AtencionKey, tuple[Cruce, ...]]:
        indice = defaultdict(list)
        for c in self.cruces:
            for k in c.claves:
                if k in self.candidatos:
                    indice[k].append(c)
        return MappingProxyType({k: tuple(v) for k, v in indice.items()})

    def segundos_ticket(self, clave: AtencionKey) -> int:
        return sum(segundos(i) for i in unir_intervalos(
            c.intervalo for c in self.cruces_por_ticket.get(clave, ())
        ))

    def acciones_ticket(self, clave: AtencionKey) -> tuple[Accion, ...]:
        """Acciones originales del ticket seleccionado que intersectan la celda."""
        if clave not in self.paralelos:
            return ()
        return tuple(a for a in self.snapshot.atenciones[clave].acciones
                     if recortar(a.intervalo, self.ventana))

    def evidencia_cruce(self, cruce: Cruce) -> tuple[Accion, ...]:
        """Todas las acciones originales que respaldan ambos extremos."""
        if cruce not in self.cruces:
            raise ValueError("Cruce fuera de la vista.")
        return tuple(a for k in cruce.claves for a in self.snapshot.atenciones[k].acciones
                     if recortar(a.intervalo, cruce.intervalo))

    def conteos_tipo(self, *, paralelos: bool = True) -> dict[str, int]:
        claves = self.paralelos if paralelos else self.evaluados
        conteo = dict.fromkeys(TIPOS_V2, 0)
        for k in claves:
            conteo[self.snapshot.atenciones[k].tipo] += 1
        return conteo

    def metricas(self) -> Metricas:
        por_actor: dict[int, list[Cruce]] = defaultdict(list)
        for c in self.cruces:
            por_actor[c.usuario_id].append(c)
        duraciones = [segundos(i) for cruces in por_actor.values()
                      for i in unir_intervalos(c.intervalo for c in cruces)]
        acciones = sum(
            1 for k in self.evaluados for a in self.snapshot.atenciones[k].acciones
            if recortar(a.intervalo, self.ventana)
        )
        return Metricas(
            acciones, len(self.evaluados), len(self.paralelos), len(self.cruces),
            len(duraciones), min(duraciones, default=0), max(duraciones, default=0),
            sum(duraciones), max((_max_simultaneos(c) for c in por_actor.values()), default=0),
            len({k[0] for k in self.evaluados}), len({k[0] for k in self.paralelos}),
        )


def construir_snapshot_temporal(
    filas: Iterable[Mapping], desde: date, hasta: date, catalogo: CatalogoVigentes,
) -> SnapshotTemporal:
    ventana = rango_fechas(desde, hasta)
    acciones: dict[AtencionKey, list[Accion]] = defaultdict(list)
    nombres: dict[int, str] = {}
    ids = set()
    for fila in filas:
        tipo = _TIPOS.get(_texto(fila.get("Ticket_type")))
        ticket = fila.get("Ticket_ID")
        inicio = fila.get("Action_Start_Date")
        fin = fila.get("Action_End_Date")
        if not tipo or not isinstance(ticket, str) or not ticket.strip():
            continue
        if not isinstance(inicio, datetime) or not isinstance(fin, datetime):
            continue
        # La fuente usa datetime2(0), sin conversión de zonas ni fracciones.
        if inicio.tzinfo is not None or fin.tzinfo is not None or inicio.microsecond or fin.microsecond:
            raise ValueError("Intervalo fuera de la precisión datetime2(0) esperada.")
        if inicio >= fin:
            continue
        corte = recortar((inicio, fin), ventana)
        if corte is None:
            continue
        nombre_original = fila.get("Nombre_Resolutor")
        identidad = catalogo.identificar(nombre_original)
        if identidad is None:
            continue
        ident = fila.get("Report_Time_ID")
        if type(ident) is not int or ident <= 0 or ident in ids:
            raise ValueError("Report_Time_ID inválido o repetido en la lectura.")
        ids.add(ident)
        clave = identidad.usuario_id, ticket
        nombres[identidad.usuario_id] = identidad.nombre_catalogo
        acciones[clave].append(Accion(
            ident, clave, tipo, nombre_original, fila.get("Grupo_Resolutor"),
            inicio, fin, *corte, fila.get("Proyecto"), fila.get("Prioridad"),
            fila.get("Estado"), fila.get("Motivo"), fila.get("Descripcion"),
        ))
    atenciones = {
        k: Atencion(
            k, nombres[k[0]], tuple(sorted(filas, key=lambda a: (a.inicio_original, a.fin_original, a.report_time_id))),
            tuple(unir_intervalos(a.intervalo for a in filas)),
            max(filas, key=lambda a: a.orden_metadatos),
        )
        for k, filas in acciones.items()
    }
    return SnapshotTemporal(ventana, MappingProxyType(atenciones), _detectar_cruces(atenciones.values()))
