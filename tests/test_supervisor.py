"""Automatic lifecycle decisions with fake apps/controllers and local fixtures."""
import copy
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from osaurus_arm64_assist import supervisor

OWNER = "11111111-1111-4111-8111-111111111111"
INSTANCE = "22222222-2222-4222-8222-222222222222"
ORIGIN = "http://127.0.0.1:8082"
APP_ORIGIN = "http://127.0.0.1:1444"
CONFIG = {"osaurus_url": APP_ORIGIN, "api_key": "synthetic-companion-test-key"}


def sample(state="present", pid=7, created=133000000000000007):
    return {"state": state, "processes": [{"pid": pid, "creation_filetime": created}] if state == "present" else []}


class FakeMonitor:
    def __init__(self, *samples):
        self.samples = list(samples)
        self.last = sample("absent")
        self.calls = self.closed = 0

    def sample(self):
        self.calls += 1
        if self.samples: self.last = self.samples.pop(0)
        return copy.deepcopy(self.last)

    def close(self):
        self.closed += 1


class FakeController:
    def __init__(self, running=False, starts=(True,), stops=(True,)):
        self.is_running = running
        self.starts, self.stops = list(starts), list(stops)
        self.start_count = self.stop_count = self.closed = 0
        self.refreshes = []

    def running(self):
        return self.is_running

    def start(self):
        self.start_count += 1
        result = self.starts.pop(0) if self.starts else True
        if result: self.is_running = True
        return result

    def stop(self):
        self.stop_count += 1
        result = self.stops.pop(0) if self.stops else True
        if result: self.is_running = False
        return result

    def quit(self, config, *, app_present):
        return self.stop()

    def refresh_discovery(self, config, now):
        self.refreshes.append((dict(config), now))

    def close(self):
        self.closed += 1


class LifecycleStateMachineTests(unittest.TestCase):
    def loop(self, *samples, controller=None):
        monitor, controller = FakeMonitor(*samples), controller or FakeController()
        return supervisor.LifecycleSupervisor(monitor, controller), monitor, controller

    def test_verified_presence_starts_once_and_refreshes_without_loading_a_model(self):
        loop, _, controller = self.loop(sample())
        self.assertEqual(loop.step(0, {})["status"], "running")
        self.assertEqual(loop.step(2, {})["status"], "running")
        self.assertEqual(controller.start_count, 1)
        self.assertEqual(controller.refreshes, [({}, 0), ({}, 2)])
        self.assertEqual(controller.stop_count, 0)

    def test_start_indicator_fires_only_when_start_is_attempted(self):
        monitor = FakeMonitor(sample("absent"), sample("present"))
        controller = FakeController(starts=(False, True))
        signal = mock.Mock()
        loop = supervisor.LifecycleSupervisor(monitor, controller, on_start=signal)
        loop.step(0, {})
        signal.assert_not_called()
        loop.step(2, {})
        loop.step(4, {})
        signal.assert_called_once()
        loop.step(17, {})
        self.assertEqual(signal.call_count, 2)

    def test_tray_distinguishes_listener_readiness_from_model_readiness(self):
        icon = mock.Mock()
        for status, model_ready, expected in (
            ("waiting", False, "waiting"), ("starting", False, "starting"),
            ("running", False, "ready"), ("running", True, "model_loaded"),
            ("retry_wait", False, "error"),
        ):
            supervisor.update_indicator(icon, status, model_ready, True)
            icon.update.assert_called_with(expected, advanced=True)

    def test_absence_never_starts_and_needs_grace_plus_fresh_confirmation_to_stop(self):
        loop, monitor, controller = self.loop(sample("absent"), controller=FakeController(running=True))
        self.assertEqual(loop.step(0, {})["status"], "exit_grace")
        self.assertEqual(loop.step(2, {})["status"], "exit_grace")
        self.assertEqual(controller.stop_count, 0)
        self.assertEqual(loop.step(3, {})["status"], "waiting")
        self.assertEqual(monitor.calls, 4, "a separate reconciliation sample is required before stop")
        self.assertEqual(controller.stop_count, 1)
        self.assertEqual(controller.start_count, 0)

    def test_unknown_preserves_running_server_and_restarts_absence_grace(self):
        loop, _, controller = self.loop(sample("absent"), sample("unknown"), sample("absent"),
            controller=FakeController(running=True))
        loop.step(0, {})
        self.assertEqual(loop.step(2, {})["status"], "detection_unknown")
        self.assertEqual(loop.step(3, {})["status"], "exit_grace")
        self.assertTrue(controller.is_running)
        self.assertEqual(controller.start_count + controller.stop_count, 0)

    def test_relaunch_during_grace_does_not_stop_a_running_companion(self):
        loop, _, controller = self.loop(sample(), sample("absent"), sample(created=133000000000000008),
            controller=FakeController(running=True))
        loop.step(0, {}); loop.step(2, {})
        self.assertEqual(loop.step(4, {})["status"], "running")
        self.assertEqual(controller.stop_count, 0)

    def test_present_or_unknown_confirmation_prevents_stop(self):
        for confirmation in (sample(pid=8), sample("unknown")):
            with self.subTest(confirmation=confirmation):
                loop, _, controller = self.loop(sample("absent"), sample("absent"), confirmation,
                    controller=FakeController(running=True))
                loop.step(0, {})
                self.assertEqual(loop.step(3, {})["status"], "rechecking")
                self.assertEqual(controller.stop_count, 0)

    def test_failed_start_has_bounded_backoff_and_retries(self):
        controller = FakeController(starts=(False, True))
        loop, _, _ = self.loop(sample(), controller=controller)
        self.assertEqual(loop.step(0, {})["last_error"], "server_start_failed_or_not_owned")
        self.assertEqual(loop.step(14, {})["status"], "retry_wait")
        self.assertEqual(controller.start_count, 1)
        self.assertEqual(loop.step(15, {})["status"], "running")
        self.assertEqual(controller.start_count, 2)
        self.assertIsNone(loop.last_error)

    def test_reopen_during_exit_grace_resets_previous_lifetime_backoff(self):
        controller = FakeController(starts=(False, True))
        loop, _, _ = self.loop(sample(), sample("absent"), sample(created=133000000000000099), controller=controller)
        loop.step(0, {}); loop.step(1, {})
        self.assertEqual(loop.step(2, {})["status"], "running")
        self.assertEqual(controller.start_count, 2)

    def test_pid_reuse_without_an_observed_absent_sweep_starts_new_lifetime(self):
        controller = FakeController(starts=(False, True))
        loop, _, _ = self.loop(sample(), sample(created=133000000000000099), controller=controller)
        loop.step(0, {})
        self.assertEqual(loop.step(2, {})["status"], "running")
        self.assertEqual(controller.start_count, 2)

    def test_unknown_then_same_app_does_not_bypass_retry_backoff(self):
        controller = FakeController(starts=(False, True))
        loop, _, _ = self.loop(sample(), sample("unknown"), sample(), controller=controller)
        loop.step(0, {}); loop.step(1, {})
        self.assertEqual(loop.step(2, {})["status"], "retry_wait")
        self.assertEqual(controller.start_count, 1)

    def test_pending_stop_is_reconciled_again_before_retry(self):
        controller = FakeController(running=True, stops=(False, True))
        loop, monitor, _ = self.loop(sample("absent"), controller=controller)
        loop.step(0, {})
        self.assertEqual(loop.step(3, {})["status"], "stopping")
        self.assertEqual(loop.step(5, {})["status"], "waiting")
        self.assertEqual(controller.stop_count, 2)
        self.assertEqual(monitor.calls, 5)


class ControllerOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(); self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root/"logs").mkdir(); (self.root/"state").mkdir()
        self.controller = supervisor.ServerController(self.root, OWNER)
        # Close the fixture log directly: cleanup must never run a real script.
        self.addCleanup(self.controller.log.close)
        run_patch = mock.patch.object(self.controller, "_run", return_value=True)
        self.run = run_patch.start(); self.addCleanup(run_patch.stop)
        request_patch = mock.patch.object(self.controller, "_request", return_value=self.health())
        self.request = request_patch.start(); self.addCleanup(request_patch.stop)
        osaurus_patch = mock.patch.object(supervisor, "read_osaurus_json", return_value={"data": []})
        self.osaurus = osaurus_patch.start(); self.addCleanup(osaurus_patch.stop)

    def health(self, **changes):
        return {"service": "osaurus-arm64-assist", "instance_id": INSTANCE, "pid": 7, **changes}

    def write_state(self, **changes):
        value = {"automatic_owner_id": OWNER, "root": str(self.root), "port": 8082,
            "instance_id": INSTANCE, "identity": {"pid": 7}, **changes}
        (self.root/"state/server.json").write_text(json.dumps(value), encoding="utf-8")
        return value

    def write_registration(self):
        registration = {"installation_id": OWNER, "status": "connected", "base_url": ORIGIN + "/v1",
                        "provider_id": "prov-assist"}
        (self.root/"state/osaurus-registration.json").write_text(json.dumps(registration), encoding="utf-8")

    def test_only_matching_owner_uuid_pid_and_health_identify_running_server(self):
        self.write_state()
        self.assertTrue(self.controller.running())
        self.request.assert_called_once_with(ORIGIN, "/health")
        for value in (None, {}, self.health(service="other"), self.health(instance_id=OWNER), self.health(pid=8)):
            with self.subTest(health=value):
                self.request.return_value = value
                self.assertFalse(self.controller.running())

    def test_boolean_health_pid_is_not_an_integer_identity(self):
        self.write_state(identity={"pid": 1}); self.request.return_value = self.health(pid=True)
        self.assertFalse(self.controller.running())

    def test_ready_model_state_only_comes_from_verified_owned_listener(self):
        self.write_state()
        self.request.return_value = self.health(model_loaded=True, model_ready=False)
        self.assertTrue(self.controller.running())
        self.assertFalse(self.controller.model_ready)
        self.request.return_value = self.health(model_loaded=True, model_ready=True)
        self.assertTrue(self.controller.running())
        self.assertTrue(self.controller.model_ready)
        self.request.return_value = self.health(pid=8, model_ready=True)
        self.assertFalse(self.controller.running())
        self.assertFalse(self.controller.model_ready)

    def test_manual_foreign_and_malformed_state_are_not_adopted_or_stopped(self):
        malformed = [{"automatic_owner_id": None}, {"automatic_owner_id": "foreign-install"},
            {"root": str(self.root/"other-install")}, {"identity": {}}, {"identity": {"pid": True}},
            {"identity": {"pid": 0}}, {"identity": None}, {"instance_id": None}, {"instance_id": ""},
            {"instance_id": "not-a-uuid"}]
        for changes in malformed:
            with self.subTest(changes=changes):
                self.write_state(**changes)
                self.assertFalse(self.controller.running())
                self.assertTrue(self.controller.stop())
        self.request.assert_not_called(); self.run.assert_not_called()

    def test_matching_owned_stop_passes_owner_and_server_only_flags(self):
        self.write_state(); self.controller.refresh_pending = True
        self.assertTrue(self.controller.stop())
        self.run.assert_called_once_with("Stop.ps1", ["-ServerOnly", "-AutomaticOwnerId", OWNER])
        self.assertFalse(self.controller.refresh_pending)

    def test_start_never_adopts_an_existing_manual_server(self):
        self.write_state(automatic_owner_id=None)
        self.assertFalse(self.controller.start())
        self.run.assert_called_once_with("Start.ps1", ["-AutomaticOwnerId", OWNER])
        self.assertFalse(self.controller.refresh_pending)
        self.assertIsNone(supervisor.read_json(self.root/"state/server.json")["automatic_owner_id"])

    def test_start_schedules_discovery_only_after_owned_listener_is_verified(self):
        def start(name, arguments):
            self.write_state(); return True
        self.run.side_effect = start
        self.assertTrue(self.controller.start())
        self.assertTrue(self.controller.refresh_pending)
        self.run.assert_called_once_with("Start.ps1", ["-AutomaticOwnerId", OWNER])

    def test_pending_starter_prevents_stop_script_racing_its_start(self):
        self.write_state(); self.controller.pending = mock.Mock()
        self.controller.pending.poll.return_value = None
        self.assertFalse(self.controller.stop())
        self.run.assert_not_called()

    def test_windows_powershell_child_isolates_module_paths_and_preserves_other_environment(self):
        environment = {"WINDIR": str(self.root/"Windows"),
            "PSModulePath": "synthetic-untrusted-pwsh-modules",
            "pSmOdUlEpAtH": "synthetic-second-module-path",
            "psModuleAnalysisCachePath": "synthetic-untrusted-module-cache",
            "OSAURUS_API_KEY": "synthetic-test-only-environment-key", "OTHER_SETTING": "preserved"}
        before = dict(environment)
        child = mock.Mock(); child.wait.return_value = 0
        with mock.patch.object(supervisor, "os", SimpleNamespace(environ=environment)), \
                mock.patch.object(supervisor.subprocess, "Popen", return_value=child) as launch, \
                mock.patch.object(supervisor.subprocess, "CREATE_NO_WINDOW", 0x08000000, create=True):
            # Bypass this fixture's _run mock; Popen itself remains entirely fake.
            self.assertTrue(supervisor.ServerController._run(self.controller, "Start.ps1", []))
        options = launch.call_args.kwargs
        supplied = options["env"]
        shell = Path(environment["WINDIR"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
        self.assertEqual(launch.call_args.args[0][0], str(shell))
        self.assertEqual(supplied["PSModulePath"], str(shell.parent/"Modules"))
        self.assertEqual([key for key in supplied if key.casefold() == "psmodulepath"], ["PSModulePath"])
        self.assertNotIn("psmoduleanalysiscachepath", {key.casefold() for key in supplied})
        self.assertEqual(supplied["OSAURUS_API_KEY"], environment["OSAURUS_API_KEY"])
        self.assertEqual(supplied["OTHER_SETTING"], "preserved")
        self.assertEqual(environment, before, "module-path isolation must affect only the child")
        self.assertEqual(options["creationflags"], 0x08000000)
        child.wait.assert_called_once_with(timeout=45)

    def test_discovery_retries_on_its_own_interval_and_never_calls_inference(self):
        self.write_state()
        self.assertTrue(self.controller.running())
        self.osaurus.side_effect = [supervisor.SyncError("network_unavailable"), {"data": []}]
        self.controller.refresh_discovery(CONFIG, 0)
        self.controller.refresh_discovery(CONFIG, 4.9)
        self.assertEqual(self.osaurus.call_count, 1)
        self.controller.refresh_discovery(CONFIG, 5)
        self.controller.refresh_discovery(CONFIG, 10)
        self.assertEqual(self.osaurus.call_args_list,
                         [mock.call(APP_ORIGIN, "/v1/models?refresh=1", timeout=6.0)] * 2)
        self.assertFalse(self.controller.refresh_pending)
        self.request.assert_called_once_with(ORIGIN, "/health")
        self.run.assert_not_called()

    def test_stale_success_retries_until_the_expected_owned_models_are_restored(self):
        self.write_state(); self.write_registration()
        self.assertTrue(self.controller.running())
        self.request.return_value = {"data": [{"id": "raptor-hybrid"}]}
        other_provider = {"id": "raptor-hybrid", "owned_by": "prov-other"}
        our_model = {"id": "raptor-hybrid", "owned_by": "prov-assist"}
        self.osaurus.side_effect = [{"data": [other_provider]}] * 6 + [{"data": [other_provider, our_model]}]
        for now in range(0, 30, 5):
            self.controller.refresh_discovery(CONFIG, now)
            self.assertTrue(self.controller.refresh_pending)
        self.controller.refresh_discovery(CONFIG, 30)
        self.assertFalse(self.controller.refresh_pending)
        self.assertEqual(self.osaurus.call_count, 7)
        expected = mock.call(ORIGIN, "/v1/models", CONFIG["api_key"])
        self.assertEqual(self.request.call_args_list[1:], [expected] * 7)
        self.run.assert_not_called()

    def test_empty_owned_catalog_completes_only_after_inventory_has_been_available(self):
        self.write_state(); self.write_registration()
        self.request.side_effect = [
            self.health(catalog_visible=True, model_sync={"status": "unavailable"}),
            {"data": []},
            self.health(catalog_visible=True, model_sync={"status": "live"}),
            {"data": []},
        ]
        self.assertTrue(self.controller.running())
        self.controller.refresh_discovery(CONFIG, 0)
        self.assertTrue(self.controller.refresh_pending)
        self.osaurus.assert_not_called()
        self.assertTrue(self.controller.running())
        self.osaurus.return_value = {"data": [{"id": "other", "owned_by": "prov-other"}]}
        self.controller.refresh_discovery(CONFIG, 5)
        self.assertFalse(self.controller.refresh_pending)
        self.osaurus.assert_called_once()

    def test_adopting_a_hidden_listener_restores_visibility_before_discovery(self):
        self.write_state(); self.write_registration()
        self.request.side_effect = [
            self.health(catalog_visible=False), None, {"visible": True}, {"data": [{"id": "raptor-hybrid"}]},
        ]
        self.osaurus.return_value = {"data": [{"id": "raptor-hybrid", "owned_by": "prov-assist"}]}
        self.assertTrue(self.controller.running())
        self.controller.refresh_discovery(CONFIG, 0)
        self.assertTrue(self.controller.refresh_pending)
        self.osaurus.assert_not_called()
        self.controller.refresh_discovery(CONFIG, 5)
        self.assertFalse(self.controller.refresh_pending)
        show = mock.call(ORIGIN, "/admin/catalog/visibility", CONFIG["api_key"], payload={"visible": True})
        self.assertEqual(self.request.call_args_list, [
            mock.call(ORIGIN, "/health"), show, show, mock.call(ORIGIN, "/v1/models", CONFIG["api_key"]),
        ])
        self.osaurus.assert_called_once()
        self.run.assert_not_called()

    def test_quit_hides_then_refreshes_a_stale_app_catalog_before_the_owned_stop(self):
        self.write_state(); self.write_registration()
        self.request.side_effect = [self.health(catalog_visible=True), {"visible": False}]
        self.osaurus.side_effect = [  # The first forced request can join a stale in-flight fetch.
            {"data": [{"id": "raptor-hybrid", "owned_by": "prov-assist"}]}, {"data": []},
        ]
        events = mock.Mock()
        events.attach_mock(self.request, "request")
        events.attach_mock(self.osaurus, "osaurus")
        events.attach_mock(self.run, "run")
        self.assertTrue(self.controller.quit(CONFIG, app_present=True))
        refresh = mock.call.osaurus(APP_ORIGIN, "/v1/models?refresh=1", timeout=6.0)
        self.assertEqual(events.mock_calls, [
            mock.call.request(ORIGIN, "/health"),
            mock.call.request(ORIGIN, "/admin/catalog/visibility", CONFIG["api_key"], payload={"visible": False}),
            refresh, refresh, mock.call.run("Stop.ps1", ["-ServerOnly", "-AutomaticOwnerId", OWNER]),
        ])

    def test_quit_attempts_owned_stop_when_visibility_or_app_refresh_is_unavailable(self):
        self.write_state()
        for hide in (None, {"visible": False}):
            with self.subTest(hide=hide):
                self.request.side_effect = [self.health(catalog_visible=True), hide]
                self.osaurus.side_effect = supervisor.SyncError("network_unavailable")
                self.assertTrue(self.controller.quit(CONFIG, app_present=True))
        self.assertEqual(self.run.call_count, 2)
        self.osaurus.assert_called_once()

    def test_quit_without_osaurus_running_does_not_refresh_or_open_it(self):
        self.write_state()
        self.request.side_effect = [self.health(catalog_visible=True), {"visible": False}]
        self.assertTrue(self.controller.quit(CONFIG, app_present=False))
        self.osaurus.assert_not_called()
        self.run.assert_called_once_with("Stop.ps1", ["-ServerOnly", "-AutomaticOwnerId", OWNER])

    def test_quit_with_unverified_listener_only_uses_the_safe_stop_path(self):
        self.write_state()
        self.request.return_value = self.health(pid=9)
        self.assertTrue(self.controller.quit(CONFIG, app_present=True))
        self.request.assert_called_once_with(ORIGIN, "/health")
        self.osaurus.assert_not_called()
        self.run.assert_called_once_with("Stop.ps1", ["-ServerOnly", "-AutomaticOwnerId", OWNER])


class StateAndWatchTests(unittest.TestCase):
    def test_read_json_accepts_bounded_objects_only(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"state.json"
            self.assertIsNone(supervisor.read_json(path))
            for data in (b'[]', b'null', b'{invalid', b'\xff', b'['*1200+b']'*1200):
                path.write_bytes(data); self.assertIsNone(supervisor.read_json(path))
            value = b'{"safe":true}'
            path.write_bytes(value+b' '*(1024*1024-len(value)))
            self.assertEqual(supervisor.read_json(path), {"safe": True})
            path.write_bytes(value+b' '*(1024*1024+1-len(value)))
            self.assertIsNone(supervisor.read_json(path))

    def test_disabled_configuration_closes_watcher_resources_without_sampling_or_starting(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); config_path = root/"config.json"
            (root/".osaurus-arm64-assist-install.json").write_text(json.dumps({
                "product": supervisor.PRODUCT, "root": str(root), "installation_id": OWNER}), encoding="utf-8")
            monitor, controller, mutex = FakeMonitor(sample()), FakeController(), mock.Mock()
            mutex.acquire.return_value = True
            fake_os = SimpleNamespace(name="nt", path=os.path, devnull=os.devnull)
            with mock.patch.object(supervisor, "os", fake_os), \
                    mock.patch.object(supervisor, "own_identity", return_value={"pid": 123, "creation_filetime": 456, "session_id": 1}), \
                    mock.patch.object(supervisor, "SingleInstance", return_value=mutex), \
                    mock.patch.object(supervisor, "AppMonitor", return_value=monitor), \
                    mock.patch.object(supervisor, "ServerController", return_value=controller), \
                    mock.patch("osaurus_arm64_assist.tray.TrayIndicator"), \
                    mock.patch.object(supervisor.configuration, "load", return_value={"auto_start": False}), \
                    mock.patch.object(supervisor.time, "sleep") as sleep:
                supervisor.watch(config_path)
            self.assertEqual(monitor.calls, 0)
            self.assertEqual(controller.start_count, 0)
            self.assertEqual((monitor.closed, controller.closed), (1, 1))
            mutex.close.assert_called_once(); sleep.assert_not_called()

    def test_tray_quit_keeps_failed_stop_visible_until_retry_succeeds(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config_path = root/"config.json"
            config_content = b'{"auto_start":true}'
            config_path.write_bytes(config_content)
            (root/".osaurus-arm64-assist-install.json").write_text(json.dumps({
                "product": supervisor.PRODUCT, "root": str(root), "installation_id": OWNER}), encoding="utf-8")
            state_path = root/"state/supervisor.json"
            monitor = FakeMonitor(sample())
            controller = FakeController(running=True, stops=(False, True))
            controller.model_ready = False
            mutex, indicator = mock.Mock(), mock.Mock(registered=True)
            indicator.take_quit_request.side_effect = (False, True, False, True)
            indicator.take_toggle_request.return_value = False
            states = []

            def snapshot(_):
                states.append(supervisor.read_json(state_path))
                self.assertLessEqual(len(states), 3, "watcher should quit after the successful stop")

            fake_os = SimpleNamespace(name="nt", path=os.path, devnull=os.devnull)
            with mock.patch.object(supervisor, "os", fake_os), \
                    mock.patch.object(supervisor, "own_identity", return_value={"pid": 123, "creation_filetime": 456, "session_id": 1}), \
                    mock.patch.object(supervisor, "SingleInstance", return_value=mutex), \
                    mock.patch.object(supervisor, "AppMonitor", return_value=monitor), \
                    mock.patch.object(supervisor, "ServerController", return_value=controller), \
                    mock.patch("osaurus_arm64_assist.tray.TrayIndicator", return_value=indicator), \
                    mock.patch.object(supervisor.configuration, "load", return_value={"auto_start": True}), \
                    mock.patch.object(supervisor.time, "sleep", side_effect=snapshot):
                supervisor.watch(config_path)
            self.assertEqual([state["status"] for state in states], ["running", "stopping", "stopping"])
            self.assertEqual(states[1]["last_error"], "server_stop_pending")
            self.assertEqual(monitor.calls, 3, "only initial supervision and the two requested quits should sample Osaurus")
            self.assertEqual(len(controller.refreshes), 1, "failed quit should not restore discovery")
            self.assertEqual(controller.stop_count, 2)
            self.assertFalse(controller.is_running)
            self.assertEqual((monitor.closed, controller.closed), (1, 1))
            indicator.update.assert_any_call("error", advanced=False)
            indicator.close.assert_called_once()
            mutex.close.assert_called_once()
            self.assertFalse(state_path.exists())
            self.assertEqual(config_path.read_bytes(), config_content)


if __name__ == "__main__":
    unittest.main()
