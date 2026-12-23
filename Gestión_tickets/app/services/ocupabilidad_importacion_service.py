"""Importa los reportes de una descarga completa usando los ETL existentes."""
from pathlib import Path
import logging
 
logger = logging.getLogger(__name__)


def _archivos_descargados(descarga):
    if not isinstance(descarga, dict) or descarga.get("estado") != "COMPLETADO":
        raise ValueError("La descarga de ambos reportes no esta completa.")
    reportes = descarga.get("reportes")
    if not isinstance(reportes, list) or len(reportes) != 2:
        raise ValueError("Se requieren exactamente dos reportes.")
    archivos = {}
    for reporte in reportes:
        if not isinstance(reporte, dict):
            raise ValueError("Resultado de descarga invalido.")
        tipo = reporte.get("tipo")
        if tipo not in ("proceso", "manual") or tipo in archivos:
            raise ValueError("Tipos de reporte ausentes o duplicados.")
        if reporte.get("estado") != "DESCARGADO" or not reporte.get("archivo"):
            raise ValueError("Un reporte no fue descargado.")
        ruta = Path(reporte["archivo"])
        if ruta.suffix.lower() != ".xlsx" or not ruta.is_file() or ruta.stat().st_size == 0:
            raise ValueError("Uno de los archivos Excel no existe o esta vacio.")
        archivos[tipo] = ruta
    if archivos["proceso"].resolve() == archivos["manual"].resolve():
        raise ValueError("Los reportes deben ser archivos diferentes.")
    return archivos


def _importar_descarga(descarga, crear_sesion, importar_proceso, importar_manual, verificar=None):
    resultado = {"estado": "ERROR", "reportes": [
        {"tipo": "proceso", "estado": "PENDIENTE"},
        {"tipo": "manual", "estado": "PENDIENTE"},
    ]}
    try:
        archivos = _archivos_descargados(descarga)
    except (ValueError, TypeError, OSError) as exc:
        resultado["mensaje"] = str(exc) if isinstance(exc, ValueError) else "No se pudieron revisar los archivos."
        return resultado

    for item, importar in zip(resultado["reportes"], (importar_proceso, importar_manual)):
        ruta = archivos[item["tipo"]]
        db = None
        try:
            with ruta.open("rb") as archivo:
                db = crear_sesion()
                detalle = importar(db=db, archivo=archivo, nombre_archivo=ruta.name)
            item.update(estado="IMPORTADO", resultado=detalle)
        except Exception:
            # Los servicios controlan sus commits. Un error puede ocurrir despues
            # de confirmar: no asumir rollback ni reintentar automaticamente.
            logger.exception("Error durante importacion de %s", item["tipo"])
            item.update(estado="ERROR_ESTADO_INCIERTO", mensaje="Revisa la auditoria de importacion antes de reintentar.")
            resultado["estado"] = "PARCIAL" if any(r["estado"] == "IMPORTADO" for r in resultado["reportes"]) else "ERROR"
            break
        finally:
            if db is not None:
                try:
                    db.close()
                except Exception:
                    logger.exception("No se pudo cerrar la sesion SQL de %s", item["tipo"])
        if verificar is not None and item["estado"] == "IMPORTADO":
            try:
                item["auditoria"] = verificar(item["tipo"], ruta.name, detalle)
            except Exception:
                logger.warning("No se pudo verificar auditoria SQL de %s", item["tipo"])
                item["auditoria"] = {"estado": "NO_VERIFICADO"}
    else:
        resultado["estado"] = "COMPLETADO"
    return resultado


def importar_descarga(descarga):
    """Importa secuencialmente; no garantiza atomicidad entre los dos ETL."""
    from app.database.sqlserver import SQLServerSessionLocal
    from app.services.tickets_report_times_service import importar as importar_proceso
    from app.services.tickets_manual_updates_service import importar as importar_manual
    from app.repositories.import_run_repository import obtener_por_id
    from app.automations.audit import verify
    def verificar(tipo, archivo, detalle):
        fuente = {"proceso": "tickets_report_times", "manual": "tickets_manual_updates"}[tipo]
        return verify(SQLServerSessionLocal, obtener_por_id, fuente, archivo, detalle)
    return _importar_descarga(descarga, SQLServerSessionLocal, importar_proceso, importar_manual, verificar)

