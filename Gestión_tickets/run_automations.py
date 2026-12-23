"""Worker único de automatizaciones. Ejecutar como usuario dedicado, no como root."""
import argparse
import os
from pathlib import Path
import queue
import signal
import sqlite3
import threading
from contextlib import ExitStack
from playwright.sync_api import Error
from dotenv import load_dotenv


def main():
    p = argparse.ArgumentParser()
    group = p.add_mutually_exclusive_group()
    group.add_argument("--permitir-importacion", action="store_true", help="Compatibilidad: requiere el permiso de entorno.")
    group.add_argument("--solo-validar", action="store_true", help="Bloquea las importaciones aunque el entorno las permita.")
    args = p.parse_args()
    load_dotenv(Path(__file__).resolve().parent / ".env.cache.local")
    from app.automations import store, engine, runtime
    from app.automations.temporary_exports import recover_temporary_exports, temporary_exports
    from app.integrations.serviceaide.ocupabilidad_downloader import (
        sesion_interactiva, descargar_ambos, logout_automatico, EXCELS_DIR,
        login_state, evidencia_logout, verify_connection, session_cookies_absent, SessionAccessError,
    )
    from app.services.ocupabilidad_importacion_service import importar_descarga
    from app.core.cache_coherence import status
    if args.permitir_importacion and not runtime.import_enabled():
        p.error("Configura CANVIA_AUTOMATIONS_ALLOW_IMPORT=1")
    allow_import = runtime.import_enabled() and not args.solo_validar
    fast_verify = os.getenv("CANVIA_AUTOMATIONS_FAST_VERIFY", "1") == "1"
    print("[WORKER] Verificacion de acceso:", "CATALOGO" if fast_verify else "PROFUNDA", flush=True)
    if not os.getenv("CANVIA_CACHE_REGISTRY_ID", "").strip():
        p.error("Configura CANVIA_CACHE_REGISTRY_ID antes de iniciar el worker (ver fase 5.2)")
    try:
        estado_cache = status()
    except (OSError, RuntimeError, sqlite3.Error):
        p.error("Registro de coherencia incorrecto o no disponible; no se inicia Chromium")
    print("[CACHE] Registro compartido:", estado_cache["registro_id"])
    print("[WORKER] Importacion SQL:", "HABILITADA" if allow_import else "BLOQUEADA")
    store.init()
    commands = queue.Queue()
    stopping = threading.Event()

    def console():
        while True:
            try:
                commands.put(input("Comando (login / verificar / logout / salir): ").strip().lower())
            except EOFError:
                return

    def request_stop(*_):
        stopping.set()

    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, request_stop)

    with runtime.exclusive_worker(), runtime.Publisher(allow_import) as publisher:
        store.recover()
        recover_temporary_exports(EXCELS_DIR)
        with ExitStack() as browser:
            ctx = None
            csrf, summary, evidence = {}, {}, {}
            reauth = None
            closed_state = "AUTENTICACION_REQUERIDA"

            def open_browser(iniciar_login=False):
                nonlocal ctx, csrf, summary, reauth, evidence
                ctx, csrf, _, summary, reauth, evidence = browser.enter_context(
                    sesion_interactiva(incluir_reautenticacion=True, iniciar_login=iniciar_login,
                                       verificacion_rapida=fast_verify))

            def close_browser():
                nonlocal ctx, csrf, summary, reauth, evidence, closed_state
                # Cerrar el contexto persistente cierra todas sus ventanas.
                ctx.close()
                browser.close()
                ctx = reauth = None
                csrf, summary, evidence = {}, {}, {}
                closed_state = "SESION_CERRADA"
                print("[NAVEGADOR] Chromium cerrado; worker activo.", flush=True)

            # El worker administrado no abre el navegador sin una acción del operador.
            if not runtime.ui_enabled():
                open_browser(iniciar_login=True)
            if os.getenv("CANVIA_AUTOMATIONS_MANAGED") != "1":
                threading.Thread(target=console, daemon=True).start()

            def local_state():
                if ctx is None:
                    return closed_state
                observed = login_state(ctx)
                if observed and observed[0] == "LOGOUT":
                    return "SESION_CERRADA"
                if summary.get("estado") == "CONFLICTO_LICENCIA":
                    return "CONFLICTO_LICENCIA"
                if observed and observed[0] == "LOGIN_LOCAL":
                    return "AUTENTICACION_REQUERIDA"
                if session_cookies_absent(ctx):
                    return "AUTENTICACION_REQUERIDA"
                if observed and observed[0] == "OK":
                    return None  # URL y cookies no prueban vigencia remota.
                return "NO_VERIFICADA"

            def verify():
                local = local_state()
                if local is not None:
                    publisher.publish(local)
                    return False
                publisher.publish("ACCESO_OBSERVADO", busy="VERIFICANDO")
                try:
                    observed = login_state(ctx)
                    ok = observed is not None and observed[0] == "OK" and verify_connection(ctx, observed[1], csrf, Error, fast=fast_verify)
                    publisher.publish("ACCESO_VERIFICADO" if ok else "NO_VERIFICADA", verified=ok)
                    if ok:
                        store.resume()
                    return ok
                except SessionAccessError as exc:
                    state = exc.estado if exc.estado in ("AUTENTICACION_REQUERIDA","ACCESO_DENEGADO") else "NO_VERIFICADA"
                    publisher.publish(state)
                    return False
                except (Error, OSError, RuntimeError, ValueError):
                    publisher.publish("NO_VERIFICADA")
                    return False

            def authenticate():
                nonlocal summary
                local = local_state()
                if local in ("CONFLICTO_LICENCIA", None):
                    print("[SESION] Revisar conflicto o verificar la sesion existente antes de otro login.")
                    return False
                publisher.publish("AUTENTICANDO", busy="AUTENTICANDO")
                try:
                    if ctx is None:
                        # Accion explicita de login: el contexto ya autentica una vez.
                        # Evitar repetir la navegacion del perfil y perder tiempo.
                        open_browser(iniciar_login=True)
                    else:
                        summary = reauth()
                except (Error, OSError, RuntimeError, ValueError):
                    publisher.publish("NO_VERIFICADA")
                    return False
                if summary.get("estado") == "REUTILIZADA":
                    publisher.publish("ACCESO_VERIFICADO", verified=True)
                    store.resume()
                    return True
                if summary.get("estado") == "AUTENTICADA":
                    return verify()
                publisher.publish(local_state() or "NO_VERIFICADA")
                return False

            def logout():
                if ctx is None:
                    return closed_state == "SESION_CERRADA"
                publisher.publish("CERRANDO_SESION", busy="CERRANDO_SESION")
                confirmed = evidencia_logout(ctx, evidence) or logout_automatico(ctx, evidence, Error)
                if confirmed not in ("POST_CONFIRMADO", "SALIDA_LOCAL_OBSERVADA"):
                    publisher.publish(local_state() or "NO_VERIFICADA")
                    print("[LOGOUT] No confirmado; navegador permanece abierto.")
                    return False
                # No limpiar cookies antes del logout observado.
                try:
                    ctx.clear_cookies()
                    page = next(p for p in ctx.pages if not p.is_closed())
                    cdp = ctx.new_cdp_session(page)
                    try:
                        cdp.send("Network.clearBrowserCache")
                    finally:
                        cdp.detach()
                    csrf.clear()
                    close_browser()
                    publisher.publish("SESION_CERRADA")
                    print("[LOGOUT] Cookies y cache HTTP limpiadas. Licencia remota no verificada.")
                    return True
                except (Error, OSError, RuntimeError, StopIteration):
                    publisher.publish("NO_VERIFICADA")
                    print("[LOGOUT] Salida observada; limpieza o cierre local no confirmado.")
                    return False

            if summary.get("estado") == "REUTILIZADA":
                publisher.publish("ACCESO_VERIFICADO", verified=True)
                store.resume()
            elif summary.get("estado") == "AUTENTICADA":
                verify()
            else:
                publisher.publish(local_state() or "NO_VERIFICADA")

            def download(desde, hasta, output_dir):
                if ctx is None:
                    publisher.publish("AUTENTICACION_REQUERIDA", busy="EJECUTANDO")
                    return {"estado": "AUTENTICACION_REQUERIDA", "reportes": []}
                result = descargar_ambos(ctx, csrf, Error, desde, hasta, output_dir)
                auth = result.get("estado") in ("AUTENTICACION_REQUERIDA","SESION_EXPIRADA") or any(r.get("estado") in ("AUTENTICACION_REQUERIDA","SESION_EXPIRADA") for r in result.get("reportes", []))
                if auth:
                    publisher.publish("AUTENTICACION_REQUERIDA", busy="EJECUTANDO")
                elif result.get("estado") == "COMPLETADO":
                    publisher.publish("ACCESO_VERIFICADO", busy="EJECUTANDO", verified=True)
                else:
                    publisher.publish("NO_VERIFICADA", busy="EJECUTANDO")
                return result

            while True:
                pages = [page for page in ctx.pages if not page.is_closed()] if ctx is not None else []
                if ctx is not None and not pages:
                    raise RuntimeError("Navegador cerrado; licencia remota desconocida")
                local = local_state()
                if local is not None and local != publisher.session:
                    publisher.publish(local)
                # Cierre explícito: no terminar por un logout fallido. SIGTERM se atiende
                # entre operaciones; un cierre forzado sigue sin acreditar logout remoto.
                try:
                    cmd = commands.get_nowait()
                except queue.Empty:
                    cmd = None
                command = runtime.claim_command(publisher.instance) if publisher.allow_actions else None
                if command:
                    cmd = command["action"]
                elif stopping.is_set():
                    cmd = "salir"
                if cmd in ("login", "verificar", "logout", "salir"):
                    success = False
                    try:
                        if cmd == "login":
                            success = authenticate()
                        elif cmd == "verificar":
                            success = verify()
                        elif cmd in ("logout", "salir"):
                            if store.waiting_auth() and cmd == "salir":
                                print("[WORKER] Solicitud pendiente de autenticacion; se conserva en historial.")
                            success = logout()
                            if cmd == "salir" and (ctx is None or success or local_state() == "SESION_CERRADA"):
                                break
                            if cmd == "salir":
                                stopping.clear()
                    finally:
                        runtime.finish_command(command, success)
                # No crear nuevas solicitudes después de un intento de parada fallido
                # antes de devolver el control al operador.
                if cmd == "salir":
                    pages = [page for page in ctx.pages if not page.is_closed()] if ctx is not None else []
                    if pages:
                        pages[0].wait_for_timeout(1000)
                    else:
                        stopping.wait(1)
                    continue
                engine.schedule()
                run = store.claim()
                if run:
                    publisher.publish(busy="EJECUTANDO")
                    try:
                        recover_temporary_exports(EXCELS_DIR)
                        # Creacion dentro de execute: si falla, engine registra el error.
                        # La carpeta vive hasta que termina la importacion y su auditoria.
                        with ExitStack() as exports:
                            def download_temporal(desde, hasta):
                                folder = exports.enter_context(temporary_exports(EXCELS_DIR, run["id"]))
                                return download(desde, hasta, folder)
                            engine.execute(run, download_temporal, engine.validate, importar_descarga, allow_import)
                    finally:
                        publisher.publish()
                pages = [page for page in ctx.pages if not page.is_closed()] if ctx is not None else []
                if ctx is not None and not pages:
                    raise RuntimeError("Navegador cerrado; licencia remota desconocida")
                if pages:
                    pages[0].wait_for_timeout(1000)
                else:
                    stopping.wait(1)


if __name__ == "__main__":
    main()

