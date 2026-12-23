"""Verifica auditoría SQL Server por ID exacto en una sesión independiente."""
from datetime import datetime, timezone


def verify(crear_sesion, obtener, tipo, archivo, detalle):
    result = {"estado": "NO_VERIFICADO"}
    ident = detalle.get("auditoria_id") if isinstance(detalle, dict) else None
    if type(ident) is not int or ident <= 0:
        return result
    result["id"] = ident
    fields = {
        "Eir_Filas_Excel": "filas_excel",
        "Eir_Filas_Aceptadas": "filas_staging",
        "Eir_Tickets_Nuevos": "nuevos",
        "Eir_Tickets_Modificados": "modificados",
        "Eir_Tickets_Sin_Cambios": "sin_cambios",
        "Eir_Filas_Rechazadas": "filas_rechazadas",
    }
    db = None
    try:
        db = crear_sesion()
        row = obtener(db, ident)
        matches = (
            row is not None
            and row.Eir_ID == ident
            and row.Eir_Tipo == tipo
            and row.Eir_Nombre_Archivo == archivo
            and row.Eir_Estado == "SUCCESS"
            and row.Eir_SQLServer_Status == "SUCCESS"
            and row.Eir_Fecha_Fin is not None
            and all(type(detalle.get(key)) is int and getattr(row, col) == detalle[key]
                    for col, key in fields.items())
        )
        result["estado"] = "CONFIRMADO_SQL" if matches else "NO_COINCIDE"
        result["verificado_en"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    except Exception:
        # El importador ya pudo haber confirmado. No cambiar el resultado del commit,
        # no reintentar escritura y no exponer la excepción SQL.
        pass
    finally:
        if db is not None:
            try:
                db.close()
            except Exception:
                pass
    return result
