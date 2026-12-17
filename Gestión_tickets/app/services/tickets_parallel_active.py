"""Vista de especialistas vigentes sobre un ParallelSnapshot sin modificar el motor.

El snapshot original contiene los padres, las relaciones y la evidencia ya
validados por el motor estricto. Esta capa filtra identidades de actor (tercer
campo de ActorKey) ANTES de consumir KPIs, mensuales, grupos y explorador.
No cambia relaciones, minutos, propiedad, deteccion ni SQL.
"""
from collections import defaultdict
from logging import getLogger
from functools import lru_cache

from app.services.tickets_parallel_catalog import CatalogoVigentes, cargar_catalogo_vigentes
from app.services.tickets_parallel_engine import ParallelSnapshot

logger = getLogger(__name__)


def filtrar_snapshot_vigentes(
    snapshot: ParallelSnapshot,
    catalogo: CatalogoVigentes | None = None,
) -> ParallelSnapshot:
    """Construye otra vista de la misma clase, sin mutar objetos de la cache.

    Reutiliza los metodos de ParallelSnapshot, pero con indices de actores
    vigentes. Las relaciones entre dos padres siempre usan un mismo actor.
    """
    vigentes = catalogo if catalogo is not None else cargar_catalogo_vigentes()
    # Memoizacion solo durante esta solicitud: NO cachear el estado entre
    # solicitudes, porque el catalogo se puede actualizar independientemente.
    @lru_cache(maxsize=2048)
    def is_active(actor: str) -> bool:
        return vigentes.esta_vigente(actor)

    # Inicializar todos los campos que el motor usa, aun sin datos ni fechas.
    vista = ParallelSnapshot.__new__(ParallelSnapshot)
    vista.months = snapshot.months

    # El universo de evaluados incluye tickets sin coincidencias. Es necesario
    # preservarlo para que el denominador mensual continue siendo correcto.
    vista.evaluated = defaultdict(set, {
        mes: {clave for clave in claves if is_active(clave[2])}
        for mes, claves in snapshot.evaluated.items()
    })
    vista.parallel = defaultdict(set, {
        mes: {clave for clave in claves if is_active(clave[2])}
        for mes, claves in snapshot.parallel.items()
    })
    vista.relations = {
        clave: relaciones
        for clave, relaciones in snapshot.relations.items()
        if is_active(clave[2])
    }
    vista.explorer = {
        clave: fila
        for clave, fila in snapshot.explorer.items()
        if is_active(clave[2])
    }
    vista.originals = defaultdict(list, {
        clave: registros
        for clave, registros in snapshot.originals.items()
        if is_active(clave[2])
    })

    # No perder los padres evaluados pero sin paralelos. Al mismo tiempo,
    # excluir padres historicos asociados unicamente a usuarios inactivos.
    padres_vigentes = {
        clave[:2]
        for claves in vista.evaluated.values()
        for clave in claves
    }
    padres_vigentes.update(clave[:2] for clave in vista.relations)
    vista.parents = {
        clave: padre for clave, padre in snapshot.parents.items()
        if clave in padres_vigentes
    }

    logger.info(
        "[PARALLEL ACTIVE] catalog=%s | usuarios=%d | activos=%d | "
        "padres=%d | relaciones=%d | explorador=%d",
        vigentes.huella, vigentes.total_usuarios, vigentes.total_activos,
        len(vista.parents), len(vista.relations), len(vista.explorer),
    )
    return vista
