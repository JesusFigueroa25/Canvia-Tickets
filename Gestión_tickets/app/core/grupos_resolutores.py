"""Normalización exclusiva de los filtros de los tres consolidados.

Un único grupo conserva la representación histórica str; varios usan una lista
ordenada. No se cambia la collation ni se divide por comas.
"""
from typing import Annotated
from pydantic import AfterValidator

MAX_GRUPOS_RESOLUTORES = 200


def grupos_resolutores(valor: str | list[str] | None) -> tuple[str, ...]:
    if valor is None:
        return ()
    valores = [valor] if isinstance(valor, str) else valor
    if len(valores) > MAX_GRUPOS_RESOLUTORES:
        raise ValueError(f"Se permiten hasta {MAX_GRUPOS_RESOLUTORES} grupos resolutores")
    return tuple(sorted({v.strip() for v in valores if v.strip()}))


def _canonico(valor: str | list[str] | None) -> str | list[str] | None:
    grupos = grupos_resolutores(valor)
    if not grupos:
        return None
    if len(grupos) == 1:
        return grupos[0]
    return list(grupos)


GrupoResolutorFiltro = Annotated[str | list[str] | None, AfterValidator(_canonico)]
