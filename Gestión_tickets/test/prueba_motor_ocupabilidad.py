import argparse
import json
from queue import Queue, Empty
from threading import Thread
from pathlib import Path
from app.integrations.serviceaide.ocupabilidad_downloader import parsear_rango, sesion_interactiva, descargar_ambos, find_authenticated_page, login_state, run_report, EXCELS_DIR, logout_page, wait_for_condition, SessionAccessError, session_cookies_absent, logout_automatico

from datetime import datetime

def leer(context, mensaje):
    cola = Queue()
    def entrada():
        try:
            cola.put(input(mensaje))
        except (EOFError, KeyboardInterrupt):
            cola.put(None)
    Thread(target=entrada, daemon=True).start()
    while True:
        try:
            return cola.get_nowait()
        except Empty:
            paginas = [p for p in context.pages if not p.is_closed()]
            if not paginas:
                raise RuntimeError("Navegador cerrado")
            paginas[0].wait_for_timeout(250)


def verificar(context, csrf, error_type):
    if session_cookies_absent(context):
        return "AUTENTICACION_REQUERIDA"
    estado = login_state(context)
    if not estado or estado[0] != "OK":
        return "AUTENTICACION_REQUERIDA" if estado and estado[0] in ("LOGIN_LOCAL", "LOGOUT") else "NO_CONFIRMADA"
    try:
        codigo = run_report(context, estado[1], csrf, error_type)
        if codigo == 0 and find_authenticated_page(context):
            return "VALIDADA"
    except SessionAccessError as exc:
        return exc.estado
    except (error_type, RuntimeError, OSError):
        pass
    estado = login_state(context)
    return "AUTENTICACION_REQUERIDA" if estado and estado[0] in ("LOGIN_LOCAL", "LOGOUT") else "NO_CONFIRMADA"


def confirmar_logout(context, logout_evidence):
    pagina = find_authenticated_page(context)
    if pagina:
        pagina.bring_to_front()
    print("Cierra sesion desde el menu oficial de ServiceAide.")
    print("No cierres Chromium. Si no tienes acceso, revisa el estado antes de continuar.")
    respuesta = leer(context, "Confirmas logout manual o ausencia de acceso [s/N]: ")
    if not respuesta or respuesta.strip().lower() != "s":
        return False
    print("Esperando redireccion de logout (maximo 30 segundos)...")
    def comprobar():
        if not session_cookies_absent(context):
            return None
        salida = logout_page(context)
        login = any(not p.is_closed() and p.url.startswith("https://csm3.serviceaide.com/") and p.url.endswith("#login") for p in context.pages)
        if logout_evidence.get("success") and (salida or login):
            return "POST_CONFIRMADO"
        if salida or login:
            return "SALIDA_LOCAL_OBSERVADA"
        return None
    confirmado = wait_for_condition(context, comprobar, 30)
    if not confirmado:
        print("Logout no observado; navegador permanece abierto.")
        return False
    print("Cookies de sesion ausentes; evidencia:", confirmado)
    print("Liberacion remota de licencia no verificada.")
    return True


def limpiar_perfil(context, csrf, error_type):
    # Solo el contexto dedicado; no borrar archivos ni perfiles externos.
    try:
        paginas = [p for p in context.pages if not p.is_closed()]
        if not paginas:
            return False
        # Evitar que las paginas de informes sigan enviando solicitudes.
        for pagina in paginas:
            pagina.goto("about:blank", wait_until="domcontentloaded", timeout=15000)
        cdp = context.new_cdp_session(paginas[0])
        try:
            cdp.send("Network.clearBrowserCache")
            context.clear_cookies()
        finally:
            cdp.detach()
        csrf.clear()
        if context.cookies():
            print("Limpieza de cookies no confirmada.")
            return False
        print("Cookies y cache HTTP del perfil dedicado eliminadas.")
        return True
    except (error_type, RuntimeError, OSError) as exc:
        print("Limpieza no completada:", type(exc).__name__)
        return False


def menu(context, csrf, error_type, desde, hasta, estado_inicial, reautenticar, logout_evidence, permitir_login=True):
    logout_confirmado = False
    ultima_descarga = None
    importacion_intentada = False
    while True:
        print("\nCANVIA - ADMINISTRADOR DE SESION SERVICEAIDE")
        print("1. Verificar sesion (solo lectura)\n2. Descargar ambos reportes\n3. Mostrar estado local\n4. Cerrar sesion automaticamente (mantener navegador)\n5. Limpiar cookies y cache tras logout\n6. Reautenticar manualmente\n7. Cerrar sesion manualmente (alternativa)\n8. Importar ultima descarga en SQL Server\n0. Cerrar sesion automaticamente, limpiar y salir")
        opcion = leer(context, "Seleccione una opcion: ")
        if opcion is None:
            print("Entrada finalizada; cierre remoto no verificado.")
            return {"estado": "INTERRUMPIDO"}
        opcion = opcion.strip()
        if opcion in ("0", "4", "5", "7"):
            if not session_cookies_absent(context):
                logout_confirmado = False
            if not logout_confirmado:
                if opcion == "7":
                    if not confirmar_logout(context, logout_evidence):
                        continue
                elif opcion == "5":
                    print("Primero confirma el logout mediante la opcion 4 o 7.")
                    continue
                else:
                    evidencia = logout_automatico(context, logout_evidence, error_type)
                    if not evidencia:
                        print("Logout no confirmado; navegador permanece abierto. Usa la opcion 7 si es necesario.")
                        continue
                    print("Cookies de sesion ausentes; evidencia:", evidencia)
                    print("Liberacion remota de licencia no verificada.")
                logout_confirmado = True
                if estado_inicial != "CONFLICTO_LICENCIA":
                    estado_inicial = "CIERRE_CONFIRMADO"
                csrf.clear()
            if opcion in ("4", "7"):
                continue
            if not limpiar_perfil(context, csrf, error_type):
                print("Navegador permanece abierto; puedes repetir la limpieza.")
                continue
            if opcion == "0":
                return {"estado": "COMPLETADO", "sesion": "CIERRE_LOCAL_AUTORIZADO",
                        "logout_remoto": "POST_CONFIRMADO" if logout_evidence.get("success") else "NO_VERIFICADO", "licencia_remota": "NO_VERIFICADA", "cookies_cache": "LIMPIADAS"}
            continue
        if opcion == "8":
            if ultima_descarga is None:
                print("Primero descarga ambos reportes mediante la opcion 2.")
                continue
            if importacion_intentada:
                print("Esta descarga ya tuvo un intento de importacion. Revisa el resultado antes de descargar nuevamente.")
                continue
            importacion_intentada = True
            try:
                from app.services.ocupabilidad_importacion_service import importar_descarga
                resultado_importacion = importar_descarga(ultima_descarga)
            except Exception as exc:
                resultado_importacion = {"estado": "ERROR", "mensaje": "No se pudo iniciar la importacion; revisa la configuracion y la auditoria antes de reintentar.", "error": type(exc).__name__}
            print(json.dumps(resultado_importacion, indent=2, ensure_ascii=False, default=str))
            continue
        if opcion == "3":
            estado = login_state(context)
            print(json.dumps({"estado_local": estado[0] if estado else "NO_CONFIRMADO", "vigencia_remota": "NO_VERIFICADA"}))
            continue
        if opcion == "6":
            if not permitir_login:
                print("Reautenticacion bloqueada por --sin-login.")
                continue
            if estado_inicial == "CONFLICTO_LICENCIA":
                print("Conflicto de licencia: revisar sesiones con administrador antes de otro intento.")
                continue
            if not logout_confirmado:
                estado = verificar(context, csrf, error_type)
                if estado == "VALIDADA":
                    print("Sesion vigente; no se inicia otro login.")
                    continue
                if not confirmar_logout(context, logout_evidence):
                    continue
                logout_confirmado = True
            if not limpiar_perfil(context, csrf, error_type):
                continue
            if (leer(context, "Iniciar SSO manual ahora [s/N]: ") or "").strip().lower() != "s":
                continue
            logout_confirmado = False
            estado_inicial = reautenticar().get("estado", "NO_CONFIRMADA")
            print(json.dumps({"sesion": estado_inicial, "licencia_anterior": "NO_VERIFICADA"}))
            continue
        if opcion not in ("1", "2"):
            continue
        if estado_inicial == "CONFLICTO_LICENCIA":
            print("Conflicto de licencia; operaciones bloqueadas.")
            continue
        if opcion == "2" and estado_inicial not in ("AUTENTICADA", "REUTILIZADA", "VALIDADA"):
            print(f"Operacion bloqueada: {estado_inicial}. No se iniciara otro login.")
            continue
        if opcion == "2":
            d = leer(context, f"Desde DD-MM-AAAA [{desde}]: ")
            h = leer(context, f"Hasta DD-MM-AAAA [{hasta}]: ")
            if d is None or h is None:
                print("Entrada finalizada; cierre remoto no verificado.")
                return {"estado": "INTERRUMPIDO"}
            d, h = d.strip() or desde, h.strip() or hasta
            try:
                parsear_rango(d, h)
            except ValueError as exc:
                print(str(exc))
                continue
            if (datetime.strptime(h, "%d-%m-%Y") - datetime.strptime(d, "%d-%m-%Y")).days > 30:
                print("ADVERTENCIA: rango superior a 30 dias; Jaspersoft puede fallar.")
        estado = verificar(context, csrf, error_type)
        print(json.dumps({"sesion": estado}))
        if estado != "VALIDADA":
            estado_inicial = estado
            print("Operacion detenida; navegador permanece abierto.")
            continue
        estado_inicial = "VALIDADA"
        if opcion == "2":
            ultima_descarga = None
            importacion_intentada = False
            resultado = descargar_ambos(context, csrf, error_type, d, h, EXCELS_DIR)
            if resultado.get("estado") == "COMPLETADO":
                ultima_descarga = resultado
            print(json.dumps(resultado, indent=2, ensure_ascii=False))
            if resultado["estado"] != "COMPLETADO":
                for reporte in resultado["reportes"]:
                    if reporte["estado"] in ("AUTENTICACION_REQUERIDA", "SESION_EXPIRADA", "ACCESO_DENEGADO", "NO_CONFIRMADA"):
                        estado_inicial = reporte["estado"]
                print("Descarga no completada; navegador permanece abierto.")
                continue


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--desde", required=True)
    parser.add_argument("--hasta", required=True)
    parser.add_argument("--solo-sesion", action="store_true")
    parser.add_argument("--sin-login", action="store_true")
    parser.add_argument("--interactivo", action="store_true")
    args = parser.parse_args()
    if args.interactivo and args.solo_sesion:
        parser.error("--interactivo y --solo-sesion son incompatibles")
    try:
        parsear_rango(args.desde, args.hasta)
    except ValueError as exc:
        parser.error(str(exc))
    from datetime import datetime
    if (datetime.strptime(args.hasta, "%d-%m-%Y") - datetime.strptime(args.desde, "%d-%m-%Y")).days > 30:
        print("ADVERTENCIA: rango superior a 30 dias; Jaspersoft puede fallar.")
    with sesion_interactiva(permitir_login=not args.sin_login, incluir_reautenticacion=True) as (context, csrf, error_type, summary, reautenticar, logout_evidence):
        if args.interactivo:
            print(json.dumps({"sesion_inicial": summary.get("estado", "NO_CONFIRMADA")}))
            try:
                resultado = menu(context, csrf, error_type, args.desde, args.hasta, summary.get("estado", "NO_CONFIRMADA"), reautenticar, logout_evidence, not args.sin_login)
            except (error_type, RuntimeError, KeyboardInterrupt) as exc:
                resultado = {"estado": "INTERRUMPIDO", "error": type(exc).__name__}
        elif summary.get("estado") not in ("AUTENTICADA", "REUTILIZADA"):
            resultado = {"estado": summary.get("estado", "NO_CONFIRMADA")}
        elif args.solo_sesion:
            resultado = {"estado": "COMPLETADO", "sesion": summary.get("estado")}
        else:
            resultado = descargar_ambos(context, csrf, error_type, args.desde, args.hasta, Path(__file__).resolve().parent)
        print(json.dumps(resultado, indent=2, ensure_ascii=False))
    raise SystemExit(0 if resultado["estado"] == "COMPLETADO" else 1)

