"""Validación exclusiva de exportaciones programadas; no modifica los ETL."""
from datetime import datetime
import hashlib
from zipfile import ZipFile
import os

MAX_BYTES = 50 * 1024 * 1024  # Mismo límite del downloader.
MAX_EXPANDED_BYTES = 512 * 1024 * 1024
KINDS = ("proceso", "manual")
DATE_FIELDS = {"proceso": "Action_End_Date", "manual": "Date_Work_Created"}


class IntegrityError(ValueError):
    """Solo códigos fijos: nunca registrar valores de tickets ni rutas."""


def _range(run, result):
    try:
        end = datetime.strptime(run["hasta"], "%d-%m-%Y")
        start = datetime.strptime(run["desde"], "%d-%m-%Y")

        schedule_key = run["schedule_key"]

        if not isinstance(schedule_key, str):
            raise ValueError

        parts = schedule_key.split("|")

        if len(parts) not in (1, 3):
            raise ValueError

        if len(parts) == 3:
            hour = datetime.strptime(parts[1], "%H:%M")

            if hour.strftime("%H:%M") != parts[1]:
                raise ValueError

            if parts[2] not in ("validar", "importar"):
                raise ValueError

            if parts[2] != run["mode"]:
                raise ValueError

        if (
            start != end.replace(day=1)
            or parts[0] != end.date().isoformat()
        ):
            raise ValueError

        end = end.replace(hour=23, minute=59, second=59)

        if (result.get("desde"), result.get("hasta")) != tuple(
            d.strftime("%d-%m-%Y %H:%M:%S")
            for d in (start, end)
        ):
            raise ValueError

    except (KeyError, TypeError, ValueError):
        raise IntegrityError(
            "RANGO_PROGRAMADO_NO_COINCIDE"
        ) from None

    return start, end


def _paths(result):
    from app.services.ocupabilidad_importacion_service import _archivos_descargados
    try:
        paths = _archivos_descargados(result)
        if any(p.is_symlink() or getattr(os.path, "isjunction", lambda _: False)(p)
               for p in paths.values()):
            raise ValueError
        if paths["proceso"].samefile(paths["manual"]):
            raise ValueError
    except (ValueError, TypeError, OSError):
        raise IntegrityError("ARCHIVOS_PROGRAMADOS_INVALIDOS") from None
    return paths


def _fingerprint(path, expected_bytes):
    if type(expected_bytes) is not int or not 0 < expected_bytes <= MAX_BYTES:
        raise IntegrityError("TAMANO_XLSX_INVALIDO")
    try:
        digest = hashlib.sha256()
        total = 0
        with path.open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                total += len(chunk)
                if total > expected_bytes:
                    raise IntegrityError("TAMANO_XLSX_NO_COINCIDE")
                digest.update(chunk)
        if total != expected_bytes:
            raise IntegrityError("TAMANO_XLSX_NO_COINCIDE")
        return digest.hexdigest()
    except OSError:
        raise IntegrityError("XLSX_NO_DISPONIBLE") from None


def _validate_container(path):
    # pandas puede renombrar automáticamente cabeceras duplicadas; comprobar
    # las cabeceras originales antes de llamar a cualquiera de los ETL.
    from openpyxl import load_workbook
    try:
        with ZipFile(path) as archive:
            members = archive.infolist()
            names = {m.filename for m in members}
            if (len(names) != len(members)
                    or not {"[Content_Types].xml", "xl/workbook.xml"}.issubset(names)
                    or sum(m.file_size for m in members) > MAX_EXPANDED_BYTES
                    or archive.testzip() is not None):
                raise ValueError
        with path.open("rb") as file:
            book = load_workbook(file, read_only=True, data_only=True)
            try:
                sheet = book.worksheets[0]
                sheet.reset_dimensions()
                header = next(sheet.iter_rows(values_only=True), ())
                labels = [str(c).strip() for c in header if c is not None and str(c).strip()]
                if not labels or len(labels) != len(set(labels)):
                    raise ValueError
            finally:
                book.close()
    except Exception:
        raise IntegrityError("ESTRUCTURA_XLSX_INVALIDA") from None


def validate_scheduled(run, result):
    """Retorna conteos de acciones y evidencia local; no certifica cobertura remota."""
    from app.etl.tickets_report_times_etl import procesar_tickets_report_times
    from app.etl.tickets_manual_updates_etl import procesar_tickets_manual_updates
    start, end = _range(run, result)
    paths = _paths(result)
    reports = {r["tipo"]: r for r in result["reportes"]}
    counts = {}
    evidence = {}
    parsers = {"proceso": procesar_tickets_report_times,
               "manual": procesar_tickets_manual_updates}
    for kind in KINDS:
        path = paths[kind]
        size = reports[kind].get("bytes")
        before = _fingerprint(path, size)
        _validate_container(path)
        try:
            with path.open("rb") as file:
                frame, rows, _ = parsers[kind](file)
            if type(rows) is not int or rows <= 0 or rows != len(frame):
                raise IntegrityError("CONTEO_ETL_INVALIDO")
            dates = frame[DATE_FIELDS[kind]]
            if dates.isna().any():
                raise IntegrityError("FECHA_OPERATIVA_AUSENTE")
            # Los ETL interpretan fechas del export como fechas locales sin zona.
            for value in dates:
                if (not isinstance(value, datetime) or value.tzinfo is not None
                        or not start <= value <= end):
                    raise IntegrityError("FECHA_OPERATIVA_FUERA_DE_RANGO")
            # El ETL debe asignar una identidad por ocurrencia, no por ticket.
            keys = frame["Evento_Clave"]
            if keys.isna().any() or not keys.is_unique:
                raise IntegrityError("IDENTIDAD_DE_ACCION_INVALIDA")
        except IntegrityError:
            raise
        except Exception:
            raise IntegrityError("ETL_XLSX_INVALIDO") from None
        if _fingerprint(path, size) != before:
            raise IntegrityError("XLSX_MODIFICADO")
        counts[kind] = rows
        evidence[kind] = {"bytes": size, "sha256": before, "filas": rows}
        del frame, dates, keys
    counts["integridad"] = {
        "estado": "VALIDACION_LOCAL_OK",
        "cobertura_origen": "NO_VERIFICADA",
        "reportes": evidence,
    }
    return counts


def verify_unchanged(result, counts):
    """Recomprueba los dos archivos inmediatamente antes de entrar a importación."""
    paths = _paths(result)
    for kind in KINDS:
        evidence = counts["integridad"]["reportes"][kind]
        if _fingerprint(paths[kind], evidence["bytes"]) != evidence["sha256"]:
            raise IntegrityError("XLSX_MODIFICADO")


def import_confirmed(reports, counts):
    """No declarar éxito programado sin reconciliar filas y auditoría independiente."""
    if not isinstance(reports, list) or len(reports) != 2:
        return False
    by_kind = {r.get("tipo"): r for r in reports}
    if set(by_kind) != set(KINDS):
        return False
    for kind in KINDS:
        row = by_kind[kind]
        expected = counts[kind]
        if row.get("estado") != "IMPORTADO":
            return False
        if any(type(row.get(k)) is not int or row[k] != expected
               for k in ("filas_excel", "filas_staging")):
            return False
        if type(row.get("filas_rechazadas")) is not int or row["filas_rechazadas"] != 0:
            return False
        audit = row.get("auditoria", {})
        if audit.get("estado") != "CONFIRMADO_SQL" or type(audit.get("id")) is not int or audit["id"] <= 0:
            return False
    return True
