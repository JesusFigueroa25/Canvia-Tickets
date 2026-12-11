"""Diagnóstico opt-in de Tickets Paralelos. No modifica los contratos HTTP."""
from logging import getLogger
from os import getenv

logger = getLogger("uvicorn.error.canvia.parallel_profile")


def enabled() -> bool:
    return getenv("CANVIA_PARALLEL_PROFILE", "0") == "1"
