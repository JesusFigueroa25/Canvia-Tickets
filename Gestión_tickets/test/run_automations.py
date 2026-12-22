import argparse, threading, queue, os, sqlite3
from dotenv import load_dotenv

def main():
    p=argparse.ArgumentParser(); p.add_argument('--permitir-importacion',action='store_true'); args=p.parse_args()
    load_dotenv(".env.cache.local")
    if args.permitir_importacion and os.getenv("CANVIA_AUTOMATIONS_ALLOW_IMPORT", "0") != "1":
        p.error("Configura CANVIA_AUTOMATIONS_ALLOW_IMPORT=1 en .env.cache.local")
    from app.automations import store,engine
    from app.integrations.serviceaide.ocupabilidad_downloader import sesion_interactiva,descargar_ambos,logout_automatico,EXCELS_DIR,login_state,evidencia_logout
    from app.services.ocupabilidad_importacion_service import importar_descarga
    from app.core.cache_coherence import status
    if not os.getenv("CANVIA_CACHE_REGISTRY_ID", "").strip():
        p.error("Configura CANVIA_CACHE_REGISTRY_ID antes de iniciar el worker (ver fase 5.2)")
    try:
        estado_cache = status()
    except (OSError, RuntimeError, sqlite3.Error):
        p.error("Registro de coherencia incorrecto o no disponible; no se inicia Chromium")
    print("[CACHE] Registro compartido:", estado_cache["registro_id"])
    store.init()
    # OS lock is released on process termination; no second worker on this host.
    import msvcrt
    lock=store.path().with_suffix('.lock').open('a+b'); lock.write(b'0'); lock.flush(); lock.seek(0)
    try: msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError: raise SystemExit('Ya existe un worker activo')
    store.recover(); commands=queue.Queue()
    def console():
        while True:
            try: commands.put(input('Comando (login / salir): ').strip().lower())
            except EOFError: return
    with sesion_interactiva(incluir_reautenticacion=True) as (ctx,csrf,Error,summary,reauth,evidence):
        threading.Thread(target=console,daemon=True).start()
        if summary.get('estado') in ('AUTENTICADA','REUTILIZADA'): store.resume()
        while True:
            try: cmd=commands.get_nowait()
            except queue.Empty: cmd=None
            if cmd=='login':
                if summary.get('estado')=='CONFLICTO_LICENCIA': print('Revisar licencia antes de reiniciar'); continue
                if not store.waiting_auth() and login_state(ctx) and login_state(ctx)[0]=='OK':
                    print('Sesion activa; no se inicia otro login'); continue
                summary=reauth()
                if summary.get('estado') in ('AUTENTICADA','REUTILIZADA'): store.resume()
            if cmd=='salir':
                observed = login_state(ctx)
                if observed and observed[0] == 'LOGOUT':
                    print('Salida observada; liberacion de licencia no verificada.')
                    break
                if evidencia_logout(ctx,evidence) in ('POST_CONFIRMADO','SALIDA_LOCAL_OBSERVADA') or logout_automatico(ctx,evidence,Error) in ('POST_CONFIRMADO','SALIDA_LOCAL_OBSERVADA'): break
                print('Logout no confirmado. Realiza logout oficial y vuelve a escribir salir.')
            engine.schedule(); run=store.claim()
            if run:
                engine.execute(run,lambda d,h: descargar_ambos(ctx,csrf,Error,d,h,EXCELS_DIR),engine.validate,importar_descarga,args.permitir_importacion)
            pages=[p for p in ctx.pages if not p.is_closed()]
            if not pages: raise RuntimeError('Navegador cerrado')
            pages[0].wait_for_timeout(1000)
    lock.close()
if __name__=='__main__': main()


