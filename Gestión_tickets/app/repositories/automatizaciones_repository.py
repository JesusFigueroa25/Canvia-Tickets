from app.automations import store

def obtener_config():
    store.init()
    return store.config()

def guardar_config(enabled, hour, mode):
    store.init()
    store.configure(enabled, hour, mode)
    return store.config()

def historial():
    store.init()
    return store.history()

def encolar(desde, hasta, mode):
    store.init()
    return store.enqueue(desde, hasta, mode)



def estado_worker():
    from app.automations import runtime
    return runtime.status()


def solicitar_accion_sesion(accion):
    from app.automations import runtime
    return runtime.request(accion)
