"""Pruebas aisladas: sin Chromium, ServiceAide ni SQL Server."""
import asyncio
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.automations import runtime, store, supervisor
from app.services import automatizaciones_service as service


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {
            "CANVIA_AUTOMATIONS_DB": str(Path(folder.name) / "test.sqlite3"),
            "CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS": "1",
            "CANVIA_AUTOMATIONS_AUTOSTART": "1",
            "CANVIA_AUTOMATIONS_ALLOW_IMPORT": "1",
        })
        env.start()
        self.addCleanup(env.stop)
        store.init()
        runtime.init()

    def test_disabled(self):
        """AUTOSTART deshabilitado impide iniciar el worker."""
        for ui_actions in ("0", "1"):
            with self.subTest(ui_actions=ui_actions):
                with patch.dict(os.environ, {
                    "CANVIA_AUTOMATIONS_AUTOSTART": "0",
                    "CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS": ui_actions,
                }):
                    self.assertFalse(supervisor.enabled())
                    self.assertFalse(
                        supervisor.status()["arranque_disponible"]
                    )

                    with patch.object(
                        supervisor, "_startup_started", False
                    ), patch.object(
                        supervisor, "Thread"
                    ) as thread, patch.object(
                        supervisor, "_spawn"
                    ) as spawn:

                        supervisor.start_background()

                        with self.assertRaises(PermissionError):
                            supervisor.ensure_worker()

                        thread.assert_not_called()
                        spawn.assert_not_called()

    def test_autostart_independent_of_ui_actions(self):
        """AUTOSTART funciona independientemente de Angular."""
        for ui_actions in ("0", "1"):
            with self.subTest(ui_actions=ui_actions):
                with patch.dict(os.environ, {
                    "CANVIA_AUTOMATIONS_AUTOSTART": "1",
                    "CANVIA_AUTOMATIONS_UI_SESSION_ACTIONS": ui_actions,
                }):
                    self.assertTrue(supervisor.enabled())
                    self.assertTrue(
                        supervisor.status()["arranque_disponible"]
                    )

                    with patch.object(
                        supervisor, "_startup_started", False
                    ), patch.object(
                        supervisor, "Thread"
                    ) as thread:

                        supervisor.start_background()

                        thread.assert_called_once()
                        thread.return_value.start.assert_called_once()

    def test_autostart_disabled_by_default(self):
        """Sin configuración explícita, el worker no arranca."""
        with patch.dict(os.environ):
            os.environ.pop("CANVIA_AUTOMATIONS_AUTOSTART", None)

            self.assertFalse(supervisor.enabled())
            self.assertFalse(
                supervisor.status()["arranque_disponible"]
            )

    def test_available_without_faking_active(self):
        s = supervisor.status()
        self.assertTrue(s["arranque_disponible"])
        self.assertEqual(s["worker"], "NO_INICIADO")
        self.assertFalse(s["importacion_habilitada"])

    def test_existing_worker_not_duplicated(self):
        with runtime.Publisher(True) as worker, patch.object(supervisor, "_spawn") as spawn:
            worker.publish("AUTENTICACION_REQUERIDA")
            supervisor.ensure_worker()
            self.assertFalse(supervisor.status()["arranque_disponible"])
            spawn.assert_not_called()

    def test_stale_but_locked_worker_not_duplicated(self):
        with runtime.exclusive_worker(), patch.object(supervisor, "_spawn") as spawn:
            with self.assertRaises(runtime.CommandConflict):
                supervisor.ensure_worker()
            spawn.assert_not_called()

    def test_failed_child_does_not_report_active(self):
        child = Mock()
        child.poll.return_value = 1
        with patch.object(supervisor, "_spawn", return_value=child):
            with self.assertRaises(RuntimeError):
                supervisor.ensure_worker()
        self.assertNotEqual(supervisor.status()["worker"], "ACTIVO")

    def test_login_starts_worker_then_enqueues_command(self):
        with runtime.Publisher(True) as worker:
            worker.publish("DETENIDO")
            def start():
                worker.publish("AUTENTICACION_REQUERIDA")
            with patch.object(supervisor, "ensure_worker", side_effect=start) as ensure:
                response = service.solicitar_accion_sesion("login")
            ensure.assert_called_once()
            self.assertEqual(runtime.claim_command(worker.instance)["request_id"], response["id"])

    def test_verify_and_logout_do_not_start_worker(self):
        with patch.object(supervisor, "ensure_worker") as ensure:
            for action in ("logout", "verificar"):
                with self.assertRaises(runtime.CommandConflict):
                    service.solicitar_accion_sesion(action)
            ensure.assert_not_called()

    def test_startup_idempotent(self):
        with patch.object(supervisor, "_startup_started", False), patch.object(supervisor, "Thread") as thread:
            supervisor.start_background()
            supervisor.start_background()
            thread.assert_called_once()
            thread.return_value.start.assert_called_once()

    def test_child_argv_env_and_no_console(self):
        with patch.object(supervisor.subprocess, "Popen") as popen:
            supervisor._spawn()
            args, kwargs = popen.call_args
            self.assertEqual(args[0][0], supervisor.sys.executable)
            self.assertEqual(Path(args[0][1]).name, "run_automations.py")
            self.assertEqual(kwargs["env"]["CANVIA_AUTOMATIONS_MANAGED"], "1")
            self.assertEqual(kwargs["env"]["CANVIA_AUTOMATIONS_DB"], str(store.path()))
            self.assertEqual(kwargs["stdin"], supervisor.subprocess.DEVNULL)
            self.assertFalse(kwargs.get("shell", False))

    def test_real_subprocess_concurrent_start_and_reuse(self):
        # Child process uses the real shared SQLite and OS lock, not Playwright.
        root = store.path().parent
        stop = root / "stop"
        worker_script = root / "run_automations.py"
        worker_script.write_text(
            "from app.automations import runtime, store\n"
            "import time\nfrom pathlib import Path\n"
            "store.init()\n"
            "with runtime.exclusive_worker(), runtime.Publisher(True) as pub:\n"
            "    pub.publish('AUTENTICACION_REQUERIDA')\n"
            "    while not Path('stop').exists(): time.sleep(0.05)\n",
            encoding="utf-8",
        )
        py_path = str(Path(__file__).resolve().parents[1])
        children = []
        launch = supervisor._spawn
        def tracked_spawn():
            child = launch()
            children.append(child)
            return child
        try:
            with patch.object(supervisor, "ROOT", root), patch.dict(os.environ, {"PYTHONPATH": py_path}):
                with patch.object(supervisor, "_spawn", side_effect=tracked_spawn) as spawn:
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        futures = [pool.submit(supervisor.ensure_worker) for _ in range(2)]
                        for future in futures:
                            future.result(timeout=20)
                    self.assertEqual(spawn.call_count, 1)
                    self.assertEqual(runtime.status()["sesion"], "AUTENTICACION_REQUERIDA")
                    supervisor.ensure_worker()
                    self.assertEqual(spawn.call_count, 1)
        finally:
            stop.touch()
            for child in children:
                child.wait(timeout=10)
        self.assertNotEqual(runtime.status()["worker"], "ACTIVO")

    def test_router_included_starts_worker(self):
        from fastapi import FastAPI
        from app.controllers.automatizaciones_controller import router
        app = FastAPI()
        app.include_router(router)
        async def boot():
            async with app.router.lifespan_context(app):
                pass
        with patch.object(supervisor, "_startup_started", False), patch.object(supervisor, "Thread") as thread:
            asyncio.run(boot())
            thread.assert_called_once()


if __name__ == "__main__":
    unittest.main()
