"""Reanudacion programada: un unico SSO, sin capturar contrasenas ni MFA."""
from datetime import datetime, timedelta
from . import store

POLL_SECONDS = 15
WAIT_MINUTES = 30
EXPIRED = frozenset(("AUTENTICACION_REQUERIDA", "SESION_CERRADA", "SESION_EXPIRADA"))
DENIED = frozenset(("CONFLICTO_LICENCIA", "ACCESO_DENEGADO"))


def tick(*, open_existing, session_state, verify, verification_state, start_sso, publish, clock=None):
    """Un paso del worker principal. verify() solo prueba acceso, no reautentica."""
    pending = store.scheduled_waiting_auth()
    if pending is None:
        return
    run_id = pending["id"]
    now = clock or datetime.now(store.TZ)

    def review(reason):
        store.state(run_id, "REVISION_REQUERIDA", {"error": reason})

    if pending["resumed"]:
        review("AUTENTICACION_REQUERIDA_TRAS_REANUDACION")
        return
    if pending["started"]:
        started = datetime.fromisoformat(pending["started"])
        if now >= started + timedelta(minutes=WAIT_MINUTES):
            review("PLAZO_AUTENTICACION_PROGRAMADA_AGOTADO")
            return

    open_existing()
    state = session_state()
    if state in DENIED:
        review(state)
        return
    # None indica pagina de tickets visible, no acceso acreditado.
    if state is None:
        if verify():
            store.resume_scheduled_once(run_id)
            return
        state = verification_state()
        if state in DENIED:
            review(state)
            return
        # verify puede observar expiracion aun con URL de tickets.
        if state not in EXPIRED:
            if not pending["started"]:
                review("ESTADO_AUTENTICACION_NO_CONFIRMADO")
            return
    if pending["started"]:
        # No volver a navegar al SSO mientras el operador completa MFA.
        return
    if state not in EXPIRED:
        review("ESTADO_AUTENTICACION_NO_CONFIRMADO")
        return
    if not store.reserve_scheduled_auth(run_id):
        return
    publish("AUTENTICANDO", busy="AUTENTICANDO")
    try:
        outcome = start_sso()
        state = outcome.get("estado")
        if state == "REUTILIZADA":
            # Confirmar usando el verificador del worker antes de reanudar.
            if verify():
                store.resume_scheduled_once(run_id)
                return
        elif state in DENIED:
            review(state)
            return
        elif state not in ("AUTENTICACION_REQUERIDA", "AUTENTICADA"):
            review("INICIO_SSO_NO_CONFIRMADO")
            return
        publish("AUTENTICACION_REQUERIDA")
    finally:
        publish()
