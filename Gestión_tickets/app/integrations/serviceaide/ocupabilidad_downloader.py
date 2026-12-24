"""Fase 1: acceso y consulta de estado de Ocupabilidad."""

import sys
import os
import time
import re
import json
import base64
import zipfile
from pathlib import Path
from urllib.parse import urljoin, parse_qs
from datetime import datetime, timezone, timedelta
from urllib.parse import quote

from urllib.parse import urlparse, urlencode


BASE_URL = "https://csm3.serviceaide.com"

SSO = (
    BASE_URL
    + "/NimsoftServiceDesk/servicedesk/sso/canvia.com"
)

ADVANCED_REPORTING = (
    BASE_URL
    + "/#REPORTS-SERVICE-DESK-Advanced-Reporting"
)

JASPER_SEARCH = (
    BASE_URL
    + "/reportservice/flow.html"
    "?_flowId=searchFlow&mode=search&searchText=Ocupabilidad"
)

REPORT_NAMES = (
    "Ocupabilidad - En Proceso",
    "Ocupabilidad - Tiempo Manual",
)

REPORT_RESOURCE = "/shared/adhoc/Ocupabilidad___En_Proceso"

REPORT_URL = (
    BASE_URL
    + "/reportservice/flow.html?"
    + urlencode({
        "_flowId": "adhocFlow",
        "ParentFolderUri": "/shared/adhoc",
        "resource": REPORT_RESOURCE,
    })
)

STATE_URL = BASE_URL + "/reportservice/adhoc/table.html"

AUTH_TIMEOUT = 300
JASPER_TIMEOUT = 90
REPORT_TIMEOUT = 90
CLIENT_KEY_TIMEOUT = 90

# Directorio de almacenamiento de reportes Excel
EXCELS_DIR = Path(__file__).resolve().parent.parent / "excels"


def wait_for_condition(context, condition, timeout, *, check_session=False):
    """Espera manteniendo activos los eventos de Playwright."""

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:

        if check_session:
            require_report_session(context)
        result = condition()

        if result:
            return result

        pages = [
            page for page in context.pages
            if not page.is_closed()
        ]

        if not pages:
            raise RuntimeError("Navegador cerrado.")

        pages[0].wait_for_timeout(1000)

    return None


def find_authenticated_page(context):
    """Detecta el acceso a ServiceAide."""

    for page in context.pages:

        if page.is_closed():
            continue

        parsed = urlparse(page.url)

        if (
            parsed.hostname == "csm3.serviceaide.com"
            and parsed.fragment.startswith("WORKSPACES-")
        ):
            return page

    return None


def find_jasper_page(context):
    """Detecta la pestana de Jaspersoft."""

    for page in context.pages:

        if page.is_closed():
            continue

        parsed = urlparse(page.url)

        if (
            parsed.hostname == "csm3.serviceaide.com"
            and parsed.path.startswith("/reportservice/")
        ):
            return page

    return None


def detect_reports(page, error_type):
    """Verifica los nombres exactos de las vistas."""

    seen = {
        name: False
        for name in REPORT_NAMES
    }

    for frame in page.frames:

        for name in REPORT_NAMES:

            if seen[name]:
                continue

            try:

                locator = frame.get_by_text(
                    name,
                    exact=True
                )

                if locator.count() > 0:
                    seen[name] = True

            except error_type:
                continue

    return seen


def extract_client_key(page, error_type):
    """Obtiene el clientKey de la vista ad hoc."""

    for frame in page.frames:

        try:

            parsed = urlparse(frame.url)

            if parsed.hostname != "csm3.serviceaide.com":
                continue

            if not parsed.path.startswith("/reportservice/"):
                continue

            # Metodo 1: variable JavaScript de Jaspersoft.
            value = frame.evaluate(
                """
                () => {
                    if (typeof clientKey !== "undefined") {
                        return String(clientKey);
                    }

                    return null;
                }
                """
            )

            if value and re.fullmatch(r"\d+", value):
                return value

            # Metodo 2: campo HTML clientKey.
            locator = frame.locator(
                '[name="clientKey"]'
            )

            if locator.count() > 0:

                value = locator.first.get_attribute(
                    "value",
                    timeout=2000
                )

                if value and re.fullmatch(r"\d+", value):
                    return value

            # Metodo 3: contenido HTML de la vista.
            html = frame.content()

            match = re.search(
                r"""(?:var\s+)?clientKey\s*=\s*["'](\d+)["']""",
                html
            )

            if match:
                return match.group(1)

        except error_type:
            continue

    return None


class SessionAccessError(RuntimeError):
    def __init__(self, estado):
        self.estado = estado
        super().__init__(estado)


def require_report_session(context):
    state = login_state(context)
    if state and state[0] in ("LOGOUT", "LOGIN_LOCAL"):
        raise SessionAccessError("AUTENTICACION_REQUERIDA")

def check_access_response(response):
    status = response.status
    if status == 401:
        raise SessionAccessError("AUTENTICACION_REQUERIDA")
    if status == 403:
        raise SessionAccessError("ACCESO_DENEGADO")
    if 300 <= status < 400:
        target = urljoin(BASE_URL, response.headers.get("location", ""))
        route = safe_route(target)
        if route in ("ServiceAide/login-local", "ServiceAide/login", "ServiceAide/SSO-inicio", "CANVIA/logout") or (route or "").startswith("Microsoft/"):
            raise SessionAccessError("AUTENTICACION_REQUERIDA")
        raise SessionAccessError("NO_CONFIRMADA")


def get_report_state(context, client_key):
    """Consulta loadState con la sesion autenticada."""

    response = context.request.get(
        STATE_URL,
        params={
            "action": "loadState",
            "clientKey": client_key,
        },
        headers={
            "Accept": "application/json, text/javascript, */*",
            "X-Requested-With": "XMLHttpRequest",
        },
        timeout=60000,
        max_redirects=0
    )

    try:

        check_access_response(response)
        print(f"Codigo HTTP: {response.status}")

        content_type = response.headers.get(
            "content-type",
            ""
        )

        is_json = "json" in content_type.lower()

        print(
            "Tipo de respuesta: "
            + ("JSON" if is_json else "No JSON")
        )

        if response.status != 200:

            print("ERROR: loadState no respondio correctamente.")
            return None

        if not is_json:

            print("ERROR: La respuesta no es JSON.")
            return None

        try:
            data = response.json()

        except ValueError:

            print("ERROR: JSON no valido.")
            return None

        if not isinstance(data, dict):

            print("ERROR: Estructura JSON inesperada.")
            return None

        return data

    finally:
        response.dispose()


def inspect_report_state(data, manual=False):
    """Inspecciona metadatos sin mostrar datos de tickets."""

    expected_filters = {
        "filter_2": False,
        ("filter_3" if manual else "filter_4"): False,
    }

    expected_fields = {
        ("work_time_spent" if manual else "act_name"): False,
        ("Date_Work_Created" if manual else "ActionEndDate"): False,
    }

    expected_operators = {
        "betweenDates": False,
    }

    metadata = {}

    def inspect_value(value):

        if isinstance(value, dict):

            for key, item in value.items():

                if key in expected_filters:
                    expected_filters[key] = True

                if key in expected_fields:
                    expected_fields[key] = True

                if key in (
                    "maxDataRowsCount",
                    "hitMaxRows",
                ):

                    if isinstance(item, (int, bool)):
                        metadata[key] = item

                inspect_value(item)

        elif isinstance(value, list):

            for item in value:
                inspect_value(item)

        elif isinstance(value, str):

            for filter_name in expected_filters:

                if value == filter_name:
                    expected_filters[filter_name] = True

            for field_name in expected_fields:

                if field_name.lower() in value.lower():
                    expected_fields[field_name] = True

            for operator in expected_operators:

                if value == operator:
                    expected_operators[operator] = True

    inspect_value(data)

    print("\nESTRUCTURA DE LOADSTATE")

    print(
        "Cantidad de claves principales: "
        f"{len(data)}"
    )

    print("\nFILTROS ESPERADOS")

    for name, found in expected_filters.items():

        status = "DETECTADO" if found else "NO DETECTADO"
        print(f"{name}: {status}")

    print("\nCAMPOS ESPERADOS")

    for name, found in expected_fields.items():

        status = "DETECTADO" if found else "NO DETECTADO"
        print(f"{name}: {status}")

    print("\nOPERADORES ESPERADOS")

    for name, found in expected_operators.items():

        status = "DETECTADO" if found else "NO DETECTADO"
        print(f"{name}: {status}")

    print("\nMETADATOS DE LA VISTA")

    for name in (
        "maxDataRowsCount",
        "hitMaxRows",
    ):

        print(
            f"{name}: "
            f"{metadata.get(name, 'NO DISPONIBLE')}"
        )

    return (
        all(expected_filters.values())
        and all(expected_fields.values())
        and all(expected_operators.values())
    )


def apply_date_filters_once(context, client_key, page, data, csrf, manual=False, outcome=None, values=None):
    """Aplica filtros temporales y verifica el estado del servidor."""
    filters = data.get("existingFilters", [])
    if not isinstance(filters, list) or len(filters) != 2:
        print("ERROR: Conjunto de filtros inesperado; no se modifica.")
        return False
    by_id = {f.get("id"): f for f in filters if isinstance(f, dict)}
    date_id = "filter_3" if manual else "filter_4"
    date_field = "Date_Work_Created" if manual else "ActionEndDate"
    field = "dbo_VAPP_WORK_LOG.work_time_spent" if manual else "dbo_VAPP_HISTORY_ACTSTATASSIGN.act_name"
    operator = "notEqual" if manual else "equals"
    action = by_id.get("filter_2", {})
    dates = by_id.get(date_id, {})
    expected_value = ["~NULL~"] if manual else ["Accept Assignment"]
    if (action.get("name") != field or action.get("operatorName") != operator
            or action.get("value") != expected_value
            or dates.get("name") != date_field
            or dates.get("operatorName") != "betweenDates"):
        print("ERROR: Los filtros no coinciden con la vista validada.")
        if manual:
            print("Revisar representacion del filtro NULL en loadState (sin datos sensibles).")
        return False
    if values is None:
        print("ERROR: Debes indicar un rango de fechas.")
        return False
    print("Desde:", values[0])
    print("Hasta:", values[1])
    def literal(value, kind):
        return {"value": quote(value, safe=""), "type": "literal", "dataType": kind}
    def make_filter(fid, operator, name, operands):
        return {"filterId": fid, "filterExpression": [{"type": "operator",
                "name": operator, "operands": [{"type": "variable", "name": name}, *operands]}]}
    payload = [make_filter("filter_2", operator, field,
                           [literal(expected_value[0], "Integer" if manual else "String")]),
               make_filter(date_id, "betweenDates", date_field,
                           [literal(v, "Timestamp") for v in values])]
    if not csrf.get("value"):
        print("ERROR: No se detecto el encabezado CSRF de una solicitud normal de Jaspersoft.")
        print("No se envio el POST.")
        return False
    diagnostic("[FILTROS] POST applyAdhocFiltersAndExpression")
    diagnostic("[PAYLOAD] " + json.dumps(payload, ensure_ascii=True))
    diagnostic("[PAYLOAD] Campos: complexFilterExpression, adhocFilters, clientKey (omitido)")
    diagnostic("[PAYLOAD] Expresion: " + ("VACIA" if manual else "A and B"))
    diagnostic("[HTTP] CSRF presente; valor omitido; formulario URL encoded")
    def show_dates(label, obj):
        vals = obj.get("value")
        safe = vals if isinstance(vals, list) and len(vals) == 2 and all(isinstance(v, str) and re.fullmatch(r"[0-9 :T.%-]{1,40}", v) for v in vals) else "FORMATO_NO_RECONOCIDO"
        diagnostic(f"[FILTROS] {label}: {safe}")
    show_dates("Anteriores", dates)
    response = context.request.post(STATE_URL,
        params={"action": "applyAdhocFiltersAndExpression"},
        form={"complexFilterExpression": "" if manual else "A and B", "adhocFilters": json.dumps(payload), "clientKey": client_key},
        headers={"Accept": "application/json, text/javascript, */*", "X-Requested-With": "XMLHttpRequest",
                 "Origin": BASE_URL, "Referer": page.url, "Owasp_csrftoken": csrf["value"]},
        timeout=60000, max_redirects=0)
    post_ok = False
    try:
        check_access_response(response)
        if outcome is not None:
            outcome["status"] = response.status
        diagnostic(f"[HTTP] Aplicacion: {response.status}")
        mime = response.headers.get("content-type", "").split(";")[0].strip().lower()
        diagnostic("[RESPUESTA] Tipo: " + (mime if mime in ("application/json", "text/html", "text/plain", "application/xml", "text/xml") else "OTRO"))
        body = response.body()
        diagnostic(f"[RESPUESTA] Bytes: {len(body)}")
        # Clasificacion por patrones fijos; no imprimir cuerpo ni excepciones remotas.
        text = body.decode("utf-8", errors="replace").lower()
        patterns = {"csrf": "CSRF", "jsonparseexception": "JSON_PARSE", "jsonmappingexception": "JSON_MAPPING", "parseexception": "PARSE", "illegalargumentexception": "ARGUMENTO_INVALIDO", "nullpointerexception": "NULL_POINTER", "accessdenied": "ACCESO_DENEGADO", "invalid date": "FECHA_INVALIDA", "session expired": "SESION_EXPIRADA"}
        found = [label for pattern, label in patterns.items() if pattern in text]
        if "SESION_EXPIRADA" in found:
            raise SessionAccessError("SESION_EXPIRADA")
        diagnostic("[RESPUESTA] Indicadores: " + (", ".join(found) if found else "NO_CLASIFICADO"))
        if response.status == 200 and "json" in mime:
            try:
                response.json()
                post_ok = True
            except ValueError:
                diagnostic("[RESPUESTA] JSON invalido")
    finally:
        response.dispose()
    if outcome is not None and outcome.get("status") in (401, 403):
        print("ERROR: Acceso denegado; operacion detenida.")
        return False
    diagnostic("[VERIFICACION] Consultando loadState tras POST")
    updated = get_report_state(context, client_key)
    if not updated:
        return False
    if outcome is not None:
        outcome["state"] = updated
    actual = {f.get("id"): f for f in updated.get("existingFilters", []) if isinstance(f, dict)}
    show_dates("Obtenidas", actual.get(date_id, {}))
    ok = ((post_ok or (outcome is not None and outcome.get("status") in (500, 502, 503, 504)))
          and actual.get(date_id, {}).get("value") == values
          and actual.get(date_id, {}).get("name") == date_field
          and actual.get("filter_2", {}).get("name") == field
          and actual.get("filter_2", {}).get("value") == expected_value
          and actual.get(date_id, {}).get("operatorName") == "betweenDates"
          and actual.get("filter_2", {}).get("operatorName") == operator)
    if outcome is not None:
        outcome["unchanged"] = updated.get("existingFilters") == filters
    print("Fechas verificadas en loadState:", "SI" if ok else "NO")
    return ok


def wait_view_quiet(page, timeout=90000):
    """Espera una ventana estable de 3 segundos, con plazo total acotado."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

    pending = set()
    last = [time.monotonic()]
    deadline = last[0] + timeout / 1000

    def relevant(request):
        parsed = urlparse(request.url)
        return (parsed.hostname == "csm3.serviceaide.com"
                and parsed.path.startswith("/reportservice/")
                and request.resource_type in ("xhr", "fetch", "document"))

    def started(request):
        if relevant(request):
            pending.add(request)
            last[0] = time.monotonic()

    def finished(request):
        if relevant(request):
            pending.discard(request)
            last[0] = time.monotonic()

    page.on("request", started)
    page.on("requestfinished", finished)
    page.on("requestfailed", finished)
    try:
        diagnostic(f"[VISTA] Esperando estabilidad; maximo {timeout / 1000:g}s")
        try:
            page.wait_for_load_state("load", timeout=timeout)
        except PlaywrightTimeoutError:
            diagnostic("[VISTA] Timeout durante carga del documento")
            return False

        while time.monotonic() < deadline:
            require_report_session(page.context)
            if not pending and time.monotonic() - last[0] >= 3:
                diagnostic("[VISTA] Ventana de estabilidad observada: 3 segundos")
                return True
            page.wait_for_timeout(250)

        diagnostic(f"[VISTA] Tiempo de espera agotado; solicitudes observadas pendientes: {len(pending)}")
        return False
    finally:
        page.remove_listener("request", started)
        page.remove_listener("requestfinished", finished)
        page.remove_listener("requestfailed", finished)


def parsear_rango(desde, hasta, *, hasta_inclusivo=False):
    """Manual: medianoche original. Programado: fin de día con precisión de segundos."""
    formato = r"\d{2}-\d{2}-\d{4}"
    if not re.fullmatch(formato, desde) or not re.fullmatch(formato, hasta):
        raise ValueError("Formato invalido. Usa DD-MM-AAAA.")
    try:
        inicio = datetime.strptime(desde, "%d-%m-%Y")
        fin = datetime.strptime(hasta, "%d-%m-%Y")
    except ValueError as exc:
        raise ValueError("La fecha indicada no existe.") from exc
    if inicio > fin or (inicio == fin and not hasta_inclusivo):
        raise ValueError("La fecha desde debe ser anterior a la fecha hasta.")
    if hasta_inclusivo:
        fin = fin.replace(hour=23, minute=59, second=59)
    return [d.strftime("%d-%m-%Y %H:%M:%S") for d in (inicio, fin)]


def apply_date_filters(context, client_key, page, data, csrf, manual=False, values=None):
    if values is None:
        print("ERROR: Rango no especificado; filtros no aplicados.")
        return False
    previous_filters = None
    for attempt in range(1, 4):
        diagnostic(f"[FILTROS] Intento {attempt}/3")
        if not wait_view_quiet(page):
            return False
        data = get_report_state(context, client_key)
        if data is None:
            return False
        if previous_filters is not None and data.get("existingFilters") != previous_filters:
            diagnostic("[FILTROS] Estado cambio durante espera; detener y revisar")
            return False
        previous_filters = data.get("existingFilters")
        outcome = {}
        if apply_date_filters_once(context, client_key, page, data, csrf, manual, outcome, values):
            return True
        if (outcome.get("status") not in (500, 502, 503, 504)
                or not outcome.get("unchanged") or attempt == 3):
            diagnostic("[FILTROS] Sin reintento: estado no confirmado, error no recuperable o limite alcanzado")
            return False
        delay = 3000 * attempt
        diagnostic(f"[FILTROS] Error transitorio posible; espera {delay // 1000}s")
        page.wait_for_timeout(delay)
    return False


def download_report(context, client_key, page, manual=False, *, output_dir):
    """Exporta exclusivamente la vista temporal de la sesion actual."""
    generator = BASE_URL + "/reportservice/reportGenerator.html"
    response = context.request.get(generator, params={
        "action": "displayTempReportUnit", "clientKey": client_key,
        "exportFormat": "xlsxNoPag"}, headers={
        "Accept": "application/json, text/javascript, */*",
        "X-Requested-With": "XMLHttpRequest", "Referer": page.url},
        timeout=120000, max_redirects=0)
    try:
        check_access_response(response)
        print("HTTP generacion:", response.status)
        if response.status != 200 or "json" not in response.headers.get("content-type", "").lower():
            print("ERROR: Generacion no confirmada.")
            return None
        result = response.json()
        if not isinstance(result, dict) or result.get("status") != "OK" or not isinstance(result.get("data"), str):
            print("ERROR: No se recibio una ruta temporal valida.")
            return None
        target = urljoin(generator, result["data"])
    finally:
        response.dispose()
    parsed = urlparse(target)
    query = parse_qs(parsed.query)
    if (parsed.scheme != "https" or parsed.netloc != "csm3.serviceaide.com"
            or parsed.path != "/reportservice/flow.html"
            or query.get("_flowId") != ["viewReportFlow"]
            or query.get("output") != ["xlsxNoPag"]
            or query.get("ParentFolderUri") != ["/temp"]
            or len(query.get("reportUnit", [])) != 1
            or not query["reportUnit"][0].startswith("/temp/")):
        print("ERROR: Ruta de exportacion inesperada.")
        return None
    response = context.request.get(target, headers={"Referer": page.url},
                                   timeout=180000, max_redirects=0)
    try:
        check_access_response(response)
        print("HTTP descarga:", response.status)
        if response.status != 200:
            return None
        mime = response.headers.get("content-type", "").split(";")[0].strip().lower()
        print("Tipo de archivo:", mime if mime in ("application/xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/octet-stream") else "Inesperado")
        if mime not in ("application/xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/octet-stream"):
            return None
        body = response.body()
        if not body or len(body) > 50 * 1024 * 1024:
            print("ERROR: Archivo vacio o superior a 50 MiB.")
            return None
    finally:
        response.dispose()
    from io import BytesIO
    try:
        with zipfile.ZipFile(BytesIO(body)) as workbook:
            if not {"[Content_Types].xml", "xl/workbook.xml"}.issubset(workbook.namelist()) or workbook.testzip() is not None:
                print("ERROR: Estructura XLSX invalida.")
                return None
    except (zipfile.BadZipFile, RuntimeError):
        print("ERROR: El contenido no es un XLSX valido.")
        return None
    folder = Path(output_dir) if output_dir is not None else EXCELS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    date = datetime.now(timezone(timedelta(hours=-5))).strftime("%d-%m-%Y")
    prefix = "manual" if manual else "proceso"
    # Escritura exclusiva: no sobrescribir exportaciones anteriores.
    for attempt in range(1, 10000):
        path = folder / f"{prefix}_{date}_{attempt}.xlsx"
        try:
            with path.open("xb") as output:
                try:
                    output.write(body)
                except OSError:
                    output.close()
                    path.unlink(missing_ok=True)
                    raise
            break
        except FileExistsError:
            continue
    else:
        print("ERROR: No se encontro un nombre disponible.")
        return None
    print("Archivo:", path)
    print("Bytes:", len(body))
    print("Integridad ZIP/XLSX: OK")
    print("Columnas, fechas y totalidad de filas: PENDIENTE")
    return path


# La verificacion del catalogo no abre el editor adhoc ni genera clientKey.
# Los timeouts son independientes de la descarga profunda.
QUICK_NAV_TIMEOUT = 20000
QUICK_POPUP_TIMEOUT = 25
QUICK_CATALOG_TIMEOUT = 15


def _catalog_session_check(context):
    require_report_session(context)
    if find_authenticated_page(context) is None:
        raise SessionAccessError("NO_CONFIRMADA")
    # ITSMSESSION es la cookie de sesion observada durante el login/logout.
    # No basta JSESSIONID, que puede pertenecer a una sesion anonima de Jasper.
    if not any(c.get("name") == "ITSMSESSION" and c.get("value")
               and (c.get("domain", "").lstrip(".") == "serviceaide.com"
                    or c.get("domain", "").lstrip(".").endswith(".serviceaide.com"))
               for c in context.cookies()):
        raise SessionAccessError("AUTENTICACION_REQUERIDA")


def _catalog_document_check(page):
    parsed = urlparse(page.url)
    if parsed.scheme != "https" or parsed.hostname != "csm3.serviceaide.com":
        route = safe_route(page.url)
        if (route or "").startswith("Microsoft/") or route == "CANVIA/logout":
            raise SessionAccessError("AUTENTICACION_REQUERIDA")
        raise SessionAccessError("NO_CONFIRMADA")
    if (parsed.fragment == "login" or "login" in parsed.path.lower()
            or any("login" in item.lower() for item in parse_qs(parsed.query).get("_flowId", []))):
        raise SessionAccessError("AUTENTICACION_REQUERIDA")
    if parsed.path != "/reportservice/flow.html":
        raise SessionAccessError("NO_CONFIRMADA")


def _visible_catalog_reports(page, error_type):
    # Exigir evidencia positiva de ambos nombres en el documento del catalogo;
    # una respuesta HTTP 200 o una cookie no constituyen prueba suficiente.
    found = set()
    for frame in page.frames:
        for name in REPORT_NAMES:
            if name in found:
                continue
            try:
                locator = frame.get_by_text(name, exact=True)
                for i in range(locator.count()):
                    if locator.nth(i).is_visible():
                        found.add(name)
                        break
            except error_type:
                continue
    return len(found) == len(REPORT_NAMES)


def verify_catalog_access(context, authenticated_page, error_type):
    """Verifica acceso al catalogo, sin afirmar que los filtros/exportacion funcionan.

    Usa exclusivamente la navegacion y los nombres de vistas ya conocidos.
    No inicia SSO adicional ni prueba endpoints privados nuevos.
    """
    started = time.perf_counter()
    outcome = "NO_CONFIRMADA"
    try:
        _catalog_session_check(context)
        jasper_page = find_jasper_page(context)
        stage = time.perf_counter()
        if not jasper_page:
            # La SPA abre Jasper desde Informes avanzados.
            authenticated_page.goto(ADVANCED_REPORTING, wait_until="domcontentloaded",
                                    timeout=QUICK_NAV_TIMEOUT)
            jasper_page = wait_for_condition(
                context, lambda: find_jasper_page(context), QUICK_POPUP_TIMEOUT,
                check_session=True)
        diagnostic(f"[PERF] Acceso inicial Jasper: {time.perf_counter()-stage:.3f}s")
        if jasper_page is None:
            return False
        stage = time.perf_counter()
        # Siempre consultar la busqueda: no reutilizar el DOM del editor anterior.
        response = jasper_page.goto(JASPER_SEARCH, wait_until="domcontentloaded",
                                   timeout=QUICK_NAV_TIMEOUT)
        if response is None:
            return False
        check_access_response(response)
        _catalog_session_check(context)
        _catalog_document_check(jasper_page)
        if response.status != 200:
            return False
        diagnostic(f"[PERF] Documento catalogo Jasper: {time.perf_counter()-stage:.3f}s")
        stage = time.perf_counter()

        def ready():
            _catalog_session_check(context)
            _catalog_document_check(jasper_page)
            return _visible_catalog_reports(jasper_page, error_type)

        if not wait_for_condition(context, ready, QUICK_CATALOG_TIMEOUT, check_session=True):
            return False
        diagnostic(f"[PERF] Deteccion de ambos reportes: {time.perf_counter()-stage:.3f}s")
        outcome = "ACCESO_VERIFICADO"
        return True
    except SessionAccessError as exc:
        outcome = exc.estado
        raise
    finally:
        diagnostic(f"[PERF] Verificacion catalogo: {time.perf_counter()-started:.3f}s; estado={outcome}")


def verify_connection(context, authenticated_page, csrf, error_type, *, fast=True):
    """Selector explicito para conservar la verificacion profunda de diagnostico."""
    if fast:
        return verify_catalog_access(context, authenticated_page, error_type)
    return run_report(context, authenticated_page, csrf, error_type) == 0


def run_report(context, authenticated_page, csrf, Error, apply=False, download=False, manual=False, values=None, *, output_dir=None, files=None):
    report_name = REPORT_NAMES[1 if manual else 0]
    report_url = REPORT_URL if not manual else BASE_URL + "/reportservice/flow.html?" + urlencode({"_flowId": "adhocFlow", "ParentFolderUri": "/shared/adhoc", "resource": "/shared/adhoc/Ocupabilidad___Tiempo_Manual"})
    print("\n[3/9] Abriendo informes avanzados...")

    jasper_page = find_jasper_page(context)
    if not jasper_page:
        authenticated_page.wait_for_timeout(3000)
        authenticated_page.goto(ADVANCED_REPORTING, wait_until="domcontentloaded", timeout=60000)
        jasper_page = wait_for_condition(context, lambda: find_jasper_page(context), JASPER_TIMEOUT, check_session=True)

    if not jasper_page:

        print("ERROR: Jaspersoft no detectado.")
        return 3

    print("OK: Jaspersoft detectado.")

    print("\n[4/9] Buscando reportes de Ocupabilidad...")

    jasper_page.bring_to_front()

    jasper_page.goto(
        JASPER_SEARCH,
        wait_until="domcontentloaded",
        timeout=60000
    )

    def both_reports_found():

        seen = detect_reports(
            jasper_page,
            Error
        )

        return seen if all(seen.values()) else None

    results = wait_for_condition(
        context,
        both_reports_found,
        REPORT_TIMEOUT, check_session=True
    )

    if not results:

        print("ERROR: No se detectaron ambas vistas.")
        return 4

    for name in REPORT_NAMES:
        print(f"{name}: ENCONTRADO")

    print(f"\n[5/9] Abriendo {report_name}...")

    csrf.clear()
    jasper_page.goto(
        report_url,
        wait_until="domcontentloaded",
        timeout=60000
    )

    print("\n[6/9] Esperando inicializacion de la vista...")

    client_key = wait_for_condition(
        context,
        lambda: extract_client_key(
            jasper_page,
            Error
        ),
        CLIENT_KEY_TIMEOUT, check_session=True
    )

    if not client_key:

        print("ERROR: clientKey no detectado.")
        return 5

    print("OK: clientKey dinamico detectado.")
    print("Identificador omitido por seguridad.")

    if not wait_view_quiet(jasper_page):
        return 6

    print("\n[7/9] Consultando estado del reporte...")

    data = get_report_state(
        context,
        client_key
    )

    if data is None:

        print("ERROR: No se obtuvo el estado.")
        return 6

    print("OK: Estado JSON recibido.")

    print("\n[8/9] Inspeccionando filtros y metadatos...")

    filters_found = inspect_report_state(data, manual)

    print("\n[9/9] Aplicando filtros..." if apply else "\n[9/9] Solo lectura.")
    applied = apply and filters_found and apply_date_filters(context, client_key, jasper_page, data, csrf, manual, values)

    downloaded = False
    if download and applied:
        print("\n[EXPORTACION] Generando y descargando Excel...")
        downloaded = download_report(context, client_key, jasper_page, manual, output_dir=output_dir)
        if downloaded and files is not None:
            files.append(downloaded)
    elif download:
        print("Exportacion cancelada: filtros no verificados.")

    print("\n" + "=" * 65)
    print("RESULTADO FINAL")
    print("=" * 65)

    print("Autenticacion: EXITOSA")
    print("Acceso a Jaspersoft: EXITOSO")
    print(f"Apertura de {report_name}: EXITOSA")
    print("Deteccion de clientKey: EXITOSA")
    print("Consulta loadState: EXITOSA")

    if filters_found:

        print("Deteccion de filtros: EXITOSA")

    else:

        print("Deteccion de filtros: PARCIAL")
        print("Se requiere revisar su estructura.")

    print("Filtros verificados: " + ("SI" if applied else "NO" if apply else "NO SOLICITADO"))
    print("Archivos descargados: " + ("SI" if downloaded else "NO"))
    print("Importaciones realizadas: NO")

    if download and not downloaded:
        return 8
    return 0 if (applied if apply else filters_found) else 7


SESSION_COOKIE_NAMES = {"ITSMSESSION", "ISUSERLOGGEDIN", "JSESSIONID", "JASPER_JSESSIONID", "CSRF-TOKEN"}


def session_cookies_absent(context):
    return not any(c["name"] in SESSION_COOKIE_NAMES and
                   (c["domain"].lstrip(".") == "serviceaide.com" or
                    c["domain"].lstrip(".").endswith(".serviceaide.com"))
                   for c in context.cookies())


def logout_response_success(data):
    for _ in range(6):
        if isinstance(data, str):
            data = json.loads(data)
        elif isinstance(data, dict) and "d" in data:
            data = data["d"]
        elif isinstance(data, dict) and "JSONData" in data:
            data = data["JSONData"]
        else:
            break
    return (isinstance(data, dict) and data.get("status") == "success"
            and data.get("redirectUrl") == "https://serviceaidecanvia.azurewebsites.net/logout.jsp")


def logout_page(context):
    return next((p for p in context.pages if not p.is_closed() and safe_route(p.url) == "CANVIA/logout"), None)


def evidencia_logout(context, logout_evidence):
    """No confundir el cierre local con la confirmacion del servidor."""
    if not session_cookies_absent(context):
        return None
    salida = logout_page(context)
    login = any(not p.is_closed() and safe_route(p.url) == "ServiceAide/login-local"
                for p in context.pages)
    if logout_evidence.get("success") and (salida or login):
        return "POST_CONFIRMADO"
    if salida or login:
        return "SALIDA_LOCAL_OBSERVADA"
    return None


LOGOUT_URL = BASE_URL + "/NimsoftServiceDesk/servicedesk/odata/logout?$format=json"
LOGOUT_REDIRECT = "https://serviceaidecanvia.azurewebsites.net/logout.jsp"


def logout_automatico(context, logout_evidence, error_type):
    """POST unico con cookies del contexto y encabezados observados en esta sesion."""
    try:
        previo = evidencia_logout(context, logout_evidence)
        if previo:
            return previo
        page = find_authenticated_page(context)
        if page is None:
            diagnostic("[LOGOUT] Centro de tickets no disponible; realizar logout oficial")
            return None
        captured = dict(logout_evidence.get("headers", {}))
        # No inventar tokens ni reutilizar valores de otra sesion.
        if not captured.get("workspacekey") or not any(captured.get(k) for k in ("csrf-token", "x-csrf-token", "csrftoken", "owasp_csrftoken")):
            diagnostic("[LOGOUT] Encabezados de sesion insuficientes; verificar sesion o realizar logout oficial")
            return None
        logout_evidence.pop("success", None)
        headers = {"Accept": "application/json, text/javascript, */*",
                   "X-Requested-With": "XMLHttpRequest", "Origin": BASE_URL,
                   "Referer": BASE_URL + "/", **captured}
        diagnostic("[LOGOUT] Ejecutando POST directo; valores de sesion omitidos")
        response = context.request.post(LOGOUT_URL, headers=headers,
                                        data=b"", timeout=30000, max_redirects=0)
        try:
            diagnostic(f"[HTTP] POST ServiceAide/logout: {response.status}")
            if response.status != 200 or not logout_response_success(response.json()):
                diagnostic("[LOGOUT] Respuesta no confirmada; sin reintento")
                return None
            logout_evidence["success"] = True
            logout_evidence.pop("headers", None)
            diagnostic("[LOGOUT] POST HTTP 200; status success confirmado")
        finally:
            response.dispose()
        # Detener paginas antiguas antes de navegar a la salida conocida.
        for other in list(context.pages):
            if other != page and not other.is_closed():
                other.goto("about:blank", wait_until="domcontentloaded", timeout=15000)
        page.goto(LOGOUT_REDIRECT, wait_until="domcontentloaded", timeout=30000)
        return wait_for_condition(context, lambda: evidencia_logout(context, logout_evidence) == "POST_CONFIRMADO" and "POST_CONFIRMADO", 30)
    except (error_type, RuntimeError, OSError, ValueError):
        diagnostic("[LOGOUT] Cierre automatico no confirmado; sin reintento; realizar logout oficial")
        return None


def login_state(context):
    if logout_page(context):
        return ("LOGOUT", logout_page(context))
    for page in context.pages:
        if not page.is_closed():
            parsed = urlparse(page.url)
            if parsed.hostname == "csm3.serviceaide.com" and parsed.fragment == "login":
                return ("LOGIN_LOCAL", page)
    page = find_authenticated_page(context)
    return ("OK", page) if page else None


def diagnostic(message):
    stamp = datetime.now(timezone(timedelta(hours=-5))).isoformat(timespec="seconds")
    print(f"[{stamp}] {message}", flush=True)


def safe_route(url):
    p = urlparse(url)
    if p.hostname == "login.microsoftonline.com":
        for name in ("GetCredentialType", "BeginAuth", "EndAuth", "ProcessAuth", "login", "saml2"):
            if p.path.rstrip("/").endswith("/" + name):
                return "Microsoft/" + name
        return "Microsoft/otro"
    if p.hostname == "csm3.serviceaide.com":
        if p.scheme == "https" and p.path == "/NimsoftServiceDesk/servicedesk/odata/logout":
            return "ServiceAide/logout"
        if "/sso/response/" in p.path:
            return "ServiceAide/SSO-respuesta"
        if p.path == urlparse(SSO).path:
            return "ServiceAide/SSO-inicio"
        if p.path.startswith("/reportservice/"):
            action = parse_qs(p.query).get("action", [""])[0]
            if action in ("loadState", "applyAdhocFiltersAndExpression", "queryExecutions", "displayTempReportUnit", "getFieldValues", "getMaxMinValues"):
                return "Jaspersoft/" + action
            return "Jaspersoft"
        if p.path.rstrip("/").lower().endswith("/login"):
            return "ServiceAide/login"
        if p.fragment == "login":
            return "ServiceAide/login-local"
        if p.fragment.startswith("WORKSPACES-"):
            return "ServiceAide/workspace"
        return "ServiceAide/otro"
    if p.hostname == "serviceaidecanvia.azurewebsites.net" and p.path == "/logout.jsp":
        return "CANVIA/logout"
    return None


def inspect_login_response(data, summary):
    # Procesar solo campos permitidos; nunca imprimir el cuerpo.
    try:
        for _ in range(6):
            if isinstance(data, str):
                data = json.loads(data)
            elif isinstance(data, dict) and "d" in data:
                data = data["d"]
            elif isinstance(data, dict) and "JSONData" in data:
                data = data["JSONData"]
            else:
                break
        if not isinstance(data, dict):
            diagnostic("[SERVICEAIDE] Formato interno no reconocido")
            return
        status = data.get("status")
        if isinstance(status, str) and re.fullmatch(r"ESDUSRLIC[0-9]{3}", status):
            summary["codigo"] = status
            diagnostic("[SERVICEAIDE] Codigo de licencia observado: " + status)
        else:
            diagnostic("[SERVICEAIDE] Codigo de licencia reconocido: no observado")
        sessions = data.get("session")
        if isinstance(sessions, dict):
            desktop = mobile = 0
            for group in sessions.values():
                if not isinstance(group, dict):
                    continue
                for key, item in group.items():
                    if key == "mobileSessions" and isinstance(item, list):
                        mobile += len(item)
                    elif isinstance(item, dict) and "sessionid" in item:
                        desktop += 1
            summary["escritorio"] = desktop
            summary["movil"] = mobile
            diagnostic(f"[SERVICEAIDE] Sesiones informadas: escritorio={desktop}; movil={mobile}. Vigencia remota no verificada.")
        summary["lectura"] = "OK"
    except Exception as exc:
        summary["lectura"] = "ERROR"
        msg = str(exc).lower()
        reason = "no clasificado"
        for pattern, label in (("no resource with given identifier", "recurso ya no disponible"), ("no data found", "cuerpo no disponible"), ("target closed", "navegador cerrado"), ("target page", "pagina o contexto cerrado"), ("protocol error", "error de protocolo")):
            if pattern in msg:
                reason = label
                break
        diagnostic(f"[SERVICEAIDE] Lectura fallida: {type(exc).__name__}; {reason}")



from contextlib import contextmanager

@contextmanager
def sesion_interactiva(*, permitir_login=True, incluir_reautenticacion=False, iniciar_login=True, verificacion_rapida=False, on_browser_state=None):
    from playwright.sync_api import sync_playwright, Error
    with sync_playwright() as playwright:
        configured = os.environ.get("CANVIA_SERVICEAIDE_PROFILE")
        if configured:
            profile = Path(configured).expanduser().resolve()
        elif os.name == "nt" and os.environ.get("LOCALAPPDATA"):
            profile = Path(os.environ["LOCALAPPDATA"]) / "CANVIA" / "ServiceAideProfile"
        else:
            profile = Path.home() / ".canvia" / "ServiceAideProfile"
        if os.name != "nt" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            raise RuntimeError("Se requiere una sesion grafica autorizada para Microsoft SSO y MFA.")
        profile.mkdir(parents=True, exist_ok=True)
        context = playwright.chromium.launch_persistent_context(
            str(profile), headless=False, accept_downloads=True,
            args=["--disable-save-password-bubble"],
        )
        csrf = {}
        summary = {}
        logout_evidence = {}
        attempt = 0
        authenticated_page = None

        def observe_request(request):
            parsed = urlparse(request.url)
            if (parsed.scheme == "https" and parsed.hostname == "csm3.serviceaide.com"
                    and parsed.path.startswith("/NimsoftServiceDesk/servicedesk/")
                    and request.resource_type in ("xhr", "fetch")
                    and safe_route(request.url) not in ("ServiceAide/login", "ServiceAide/logout")):
                allowed = ("workspacekey", "csrf-token", "x-csrf-token", "csrftoken", "owasp_csrftoken")
                headers = request.headers
                observed = {k: headers[k] for k in allowed if headers.get(k)}
                if observed and not logout_evidence.get("success"):
                    logout_evidence.setdefault("headers", {}).update(observed)
            if parsed.scheme == "https" and parsed.hostname == "csm3.serviceaide.com" and parsed.path.startswith("/reportservice/"):
                token = request.headers.get("owasp_csrftoken")
                if token:
                    csrf["value"] = token

        def observe_response(response):
            route = safe_route(response.url)
            kind = response.request.resource_type
            if route and (kind == "document" or route.startswith("Microsoft/") or route in ("ServiceAide/login", "ServiceAide/logout") or response.status >= 400 or route.startswith("Jaspersoft/")):
                diagnostic(f"[HTTP] {response.request.method} {route} {kind}: {response.status}")
            if route and route.startswith("Jaspersoft") and response.request.method == "DELETE" and response.status == 403:
                diagnostic("[DIAGNOSTICO] DELETE 403; CSRF presente=" + str(bool(response.request.headers.get("owasp_csrftoken"))) + "; causa no confirmada; sin reintento")
            if route == "ServiceAide/login" and kind in ("xhr", "fetch"):
                summary["http_login"] = response.status

        def observe_finished(request):
            if safe_route(request.url) != "ServiceAide/logout" or request.method != "POST":
                return
            try:
                response = request.response()
                if response and response.status == 200 and logout_response_success(response.json()):
                    logout_evidence["success"] = True
                    logout_evidence.pop("headers", None)
                    csrf.clear()
                    diagnostic("[LOGOUT] POST HTTP 200; status success confirmado")
                else:
                    diagnostic("[LOGOUT] Respuesta de negocio no confirmada")
            except (Error, ValueError, RuntimeError):
                diagnostic("[LOGOUT] Cuerpo no recuperado; verificar salida y cookies")

        def attach_login_diagnostics(page):
            cdp = context.new_cdp_session(page)
            pending = set()
            try:
                cdp.send("Network.enable", {"maxTotalBufferSize": 16777216,
                    "maxResourceBufferSize": 2097152, "enableDurableMessages": True})
                diagnostic("[CDP] Network activo; almacenamiento durable solicitado")
            except Error:
                cdp.send("Network.enable", {"maxTotalBufferSize": 16777216,
                    "maxResourceBufferSize": 2097152})
                diagnostic("[CDP] Network activo; modo compatible sin almacenamiento durable")

            def received(event):
                response = event.get("response", {})
                if (safe_route(response.get("url", "")) == "ServiceAide/login"
                        and event.get("type") in ("XHR", "Fetch")):
                    pending.add(event["requestId"])
                    summary["http_login"] = response.get("status")
                    diagnostic("[CDP] Respuesta login detectada")

            def finished(event):
                rid = event.get("requestId")
                if rid not in pending:
                    return
                pending.discard(rid)
                try:
                    body = cdp.send("Network.getResponseBody", {"requestId": rid})
                    raw = body["body"]
                    if body.get("base64Encoded"):
                        raw = base64.b64decode(raw).decode("utf-8")
                    inspect_login_response(json.loads(raw), summary)
                except Exception as exc:
                    summary["lectura"] = "ERROR"
                    diagnostic(f"[CDP] Lectura fallida: {type(exc).__name__}; cuerpo no recuperado")

            def failed(event):
                rid = event.get("requestId")
                if rid in pending:
                    pending.discard(rid)
                    summary["lectura"] = "ERROR"
                    diagnostic("[CDP] Solicitud login interrumpida")

            cdp.on("Network.responseReceived", received)
            cdp.on("Network.loadingFinished", finished)
            cdp.on("Network.loadingFailed", failed)

        def observe_failure(request):
            route = safe_route(request.url)
            if route:
                failure = request.failure or ""
                code = failure if re.fullmatch(r"net::ERR_[A-Z0-9_]+", failure) else "NO_CLASIFICADO"
                diagnostic(f"[RED] Solicitud fallida: {route} ({request.resource_type}); {code}")

        def observe_page(page):
            diagnostic("[NAVEGADOR] Pestana abierta")
            page.on("close", lambda: diagnostic("[NAVEGADOR] Pestana cerrada; no confirma logout remoto"))
            def navigation(frame):
                if frame == page.main_frame:
                    route = safe_route(frame.url)
                    if route:
                        diagnostic("[NAVEGACION] " + route)
            page.on("framenavigated", navigation)

        diagnostic("[NAVEGADOR] Perfil dedicado abierto")

        def register_events():
            context.on("close", lambda: diagnostic("[CONTEXTO] Cerrado localmente"))
            context.on("page", observe_page)
            context.on("requestfailed", observe_failure)
            context.on("request", observe_request)
            context.on("response", observe_response)
            context.on("requestfinished", observe_finished)
        def notify_browser(phase):
            if on_browser_state is not None:
                on_browser_state(phase)

        def authenticate(autorizar_login=True, iniciar_solo=False):
            nonlocal authenticated_page, attempt
            notify_browser("PREPARING")
            summary.clear()
            logout_evidence.clear()
            csrf.clear()
            authenticated_page = None
            page = context.new_page()
            for old in list(context.pages):
                if old != page:
                    old.close()
            attach_login_diagnostics(page)
            diagnostic("[SESION] Comprobando acceso con perfil existente")
            profile_started = time.perf_counter()
            page.goto(BASE_URL + "/#WORKSPACES-SERVICE-DESK-Ticket-Center",
                      wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)
            result = wait_for_condition(context, lambda: login_state(context), 20)
            diagnostic(f"[PERF] Comprobacion perfil: {time.perf_counter()-profile_started:.3f}s")
            # La URL sola no acredita una sesion: comprobar informes sin modificar filtros.
            expired_remote = False
            if result and result[0] == "OK":
                try:
                    ok = verify_connection(context, result[1], csrf, Error, fast=verificacion_rapida)
                except SessionAccessError as exc:
                    summary["estado"] = exc.estado
                    if iniciar_solo and exc.estado in ("AUTENTICACION_REQUERIDA", "SESION_EXPIRADA"):
                        expired_remote = True
                        ok = False
                    else:
                        return
                if ok:
                    summary["estado"] = "REUTILIZADA"
                    diagnostic("[SESION] REUTILIZADA; catalogo confirmado" if verificacion_rapida else
                               "[SESION] REUTILIZADA; loadState y filtros confirmados")
                    return
                if not expired_remote:
                    summary["estado"] = "NO_CONFIRMADA"
                    diagnostic("[SESION] Acceso a informes no confirmado; no se reautentica automaticamente")
                    return
            if iniciar_solo and summary.get("codigo") == "ESDUSRLIC002":
                summary["estado"] = "CONFLICTO_LICENCIA"
                return
            if not permitir_login or not autorizar_login:
                summary["estado"] = "AUTENTICACION_REQUERIDA" if result and result[0] == "LOGIN_LOCAL" else "NO_CONFIRMADA"
                return
            if not expired_remote and (not result or result[0] not in ("LOGIN_LOCAL", "LOGOUT")):
                summary["estado"] = "NO_CONFIRMADA"
                diagnostic("[SESION] Estado ambiguo; detener sin nuevo login")
                return
            print("Autenticate manualmente mediante Microsoft y Authenticator. No guardes la contrasena.")
            attempt += 1
            sso_started = time.perf_counter()
            page.goto(SSO, wait_until="domcontentloaded", timeout=60000)
            notify_browser("SSO")
            if iniciar_solo:
                summary["estado"] = ("CONFLICTO_LICENCIA" if summary.get("codigo") == "ESDUSRLIC002"
                                     else "AUTENTICACION_REQUERIDA")
                return
            result = wait_for_condition(context, lambda: login_state(context), AUTH_TIMEOUT)
            if result and result[0] == "LOGIN_LOCAL":
                # Confirmar que no sea una transicion breve de la SPA.
                result[1].wait_for_timeout(5000)
                result = login_state(context)
                if result is None:
                    result = wait_for_condition(context, lambda: login_state(context), AUTH_TIMEOUT)
            diagnostic(f"[PERF] SSO (incluye tiempo manual MFA): {time.perf_counter()-sso_started:.3f}s")
            if summary.get("codigo") == "ESDUSRLIC002":
                summary["estado"] = "CONFLICTO_LICENCIA"
                diagnostic("[SESION] Posible conflicto de licencia; detener sin reintentos")
                return
            summary["estado"] = "AUTENTICADA" if result and result[0] == "OK" else "AUTENTICACION_REQUERIDA"
            if result and result[0] == "OK":
                authenticated_page = result[1]
                diagnostic("[SESION] Centro de tickets detectado; acceso observado, vigencia futura desconocida")
            elif result and result[0] == "LOGIN_LOCAL":
                diagnostic("[SESION] LOGIN_LOCAL; autenticacion no confirmada")
                print("AVISO: ServiceAide redirigio a /#login. SSO no completado.")
                print("No ingreses credenciales en ese formulario. Revise el estado de la sesion antes de reintentar.")
            else:
                print("AVISO: Autenticacion no confirmada dentro del plazo.")
            diagnostic(f"[RESUMEN] intento={attempt}; estado={result[0] if result else 'NO_CONFIRMADO'}; HTTP_login={summary.get('http_login', 'NO_OBSERVADO')}; lectura={summary.get('lectura', 'NO_OBSERVADA')}; codigo={summary.get('codigo', 'NO_OBSERVADO')}; escritorio={summary.get('escritorio', 'NO_OBSERVADO')}; movil={summary.get('movil', 'NO_OBSERVADO')}")

        try:
            register_events()
            notify_browser("PREPARING")
            if on_browser_state is not None:
                context.on("close", lambda: notify_browser("CLOSED"))
            def reautenticar(*, iniciar_solo=False):
                if not permitir_login:
                    return {"estado": "AUTENTICACION_BLOQUEADA"}
                try:
                    authenticate(iniciar_solo=iniciar_solo)
                except (Error, RuntimeError, OSError) as exc:
                    summary["estado"] = getattr(exc, "estado", "NO_CONFIRMADA")
                    diagnostic("[SESION] Reautenticacion no confirmada: " + type(exc).__name__)
                finally:
                    if not iniciar_solo or summary.get("estado") != "AUTENTICACION_REQUERIDA":
                        notify_browser("PREPARING")
                        notify_browser("READY")
                return dict(summary)
            # Limpiar solo cache HTTP antes de cualquier navegacion de autenticacion.
            startup_page = context.new_page()
            startup_cdp = context.new_cdp_session(startup_page)
            try:
                startup_cdp.send("Network.clearBrowserCache")
                diagnostic("[CACHE] Limpieza preventiva HTTP completada; cookies conservadas")
            except Error:
                diagnostic("[CACHE] Limpieza preventiva no confirmada")
            finally:
                startup_cdp.detach()
            if permitir_login and iniciar_login:
                reautenticar()
            else:
                authenticate(autorizar_login=False)
                notify_browser("READY")
            if incluir_reautenticacion:
                yield context, csrf, Error, summary, reautenticar, logout_evidence
            else:
                yield context, csrf, Error, dict(summary)
        finally:
            try:
                notify_browser("CLOSED")
            finally:
                try:
                    context.close()
                except Error:
                    diagnostic("[CONTEXTO] Cierre no confirmado; navegador posiblemente cerrado")



def descargar_ambos(context, csrf, error_type, desde, hasta, output_dir, *, hasta_inclusivo=False):
    rango = parsear_rango(desde, hasta, hasta_inclusivo=hasta_inclusivo)
    dias = (datetime.strptime(hasta, "%d-%m-%Y") - datetime.strptime(desde, "%d-%m-%Y")).days
    resultado = {"desde": rango[0], "hasta": rango[1], "dias": dias,
                 "advertencia": "Rango superior a 30 dias" if dias > 30 else None,
                 "estado": "ERROR", "reportes": []}
    for manual in (False, True):
        item = {"tipo": "manual" if manual else "proceso", "estado": "PENDIENTE", "archivo": None}
        resultado["reportes"].append(item)
    for manual, item in zip((False, True), resultado["reportes"]):
        archivos = []
        try:
            estado = login_state(context)
            page = estado[1] if estado and estado[0] == "OK" else None
            if page is None:
                item.update(estado="AUTENTICACION_REQUERIDA")
                break
            codigo = run_report(context, page, csrf, error_type, apply=True, download=True,
                                manual=manual, values=rango, output_dir=output_dir, files=archivos)
            require_report_session(context)
            if codigo != 0 or len(archivos) != 1:
                item.update(estado="ERROR", codigo=codigo)
                break
            item.update(estado="DESCARGADO", archivo=str(archivos[0]), bytes=archivos[0].stat().st_size)
        except SessionAccessError as exc:
            item.update(estado=exc.estado)
            break
        except (error_type, OSError, RuntimeError, ValueError) as exc:
            estado = login_state(context)
            item.update(estado="AUTENTICACION_REQUERIDA" if estado and estado[0] in ("LOGOUT", "LOGIN_LOCAL") else "ERROR", error=type(exc).__name__)
            break
    exitos = sum(i["estado"] == "DESCARGADO" for i in resultado["reportes"])
    resultado["estado"] = "COMPLETADO" if exitos == 2 else "PARCIAL" if exitos else resultado["reportes"][0]["estado"]
    return resultado


