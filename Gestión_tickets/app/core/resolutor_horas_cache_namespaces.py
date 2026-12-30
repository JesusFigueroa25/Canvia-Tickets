"""Namespaces exclusivos; no ampliar dependencias de las consultas Tickets."""
from types import MappingProxyType

HORAS_POR_MODULO = MappingProxyType({
    modulo: modulo + "_resolutores_horas"
    for modulo in (
        "incident_consolidated", "requirement_consolidated", "task_consolidated",
        "change_consolidated", "incident_sla", "requirement_sla",
    )
})
MODULO_POR_HORAS = MappingProxyType({v: k for k, v in HORAS_POR_MODULO.items()})
NAMESPACES_HORAS = frozenset(MODULO_POR_HORAS)
