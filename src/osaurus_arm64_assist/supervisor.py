"""Follow the verified Osaurus app lifetime without loading inference libraries."""
import http.client
import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
import uuid

from . import __version__, config as configuration, preview, updates
from .catalog import set_show_experimental_models, show_experimental_models
from .idle_policy import IdlePolicyError, discover_endpoint
from .osaurus_sync import MAX_BYTES, SyncError, read_json as read_osaurus_json
from .windows_process import AppMonitor, SingleInstance, own_identity

PRODUCT = "org.osaurus-community.arm64-assist"


def read_json(path):
    try:
        with Path(path).open("rb") as source:
            data = source.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            return None
        value = json.loads(data.decode("utf-8-sig"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError, UnicodeError, RecursionError):
        return None


class ServerController:
    """Reuse the PowerShell process/installation ownership boundaries."""
    def __init__(self, root, installation_id):
        self.root, self.owner = Path(root), installation_id
        self.config_path = self.root / "config.json"
        self.pending = None
        self.refresh_pending = False
        self.observed_instance = None
        self.origin = None
        self.catalog_visible = None
        self.model_sync_status = None
        self.model_ready = False
        self.loaded_model = None
        self.last_reply = None
        self.memory = self.worker = None
        self.busy = False
        self.last_refresh = float("-inf")
        self.log = (self.root / "logs" / "supervisor-commands.log").open("a", encoding="utf-8")

    def _state(self):
        value = read_json(self.root / "state" / "server.json")
        if not value or value.get("automatic_owner_id") != self.owner:
            return None
        identity = value.get("identity")
        identifier = value.get("instance_id")
        if (not isinstance(identity, dict) or type(identity.get("pid")) is not int or identity["pid"] <= 0
                or not isinstance(identifier, str) or not identifier or not isinstance(value.get("root"), str)):
            return None
        try:
            uuid.UUID(identifier)
        except ValueError:
            return None
        if os.path.normcase(str(Path(value["root"]).resolve())) != os.path.normcase(str(self.root.resolve())):
            return None
        return value

    @staticmethod
    def _request(origin, path, api_key=None, *, payload=None):
        parsed = urlsplit(origin)
        connection = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=1)
        headers = {"Connection": "close"}
        if api_key:
            headers["Authorization"] = "Bearer " + api_key
        if payload is not None:
            headers["Content-Type"] = "application/json"
            payload = json.dumps(payload).encode("utf-8")
        try:
            connection.request("GET" if payload is None else "POST", path, body=payload, headers=headers)
            response = connection.getresponse()
            if response.status != 200:
                return None
            data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                return None
            return json.loads(data)
        except (OSError, ValueError, RecursionError, http.client.HTTPException):
            return None
        finally:
            connection.close()

    @staticmethod
    def _post_status(origin, path, api_key, payload):
        parsed = urlsplit(origin)
        connection = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=15)
        headers = {"Connection": "close", "Authorization": "Bearer " + api_key,
                   "Content-Type": "application/json"}
        try:
            connection.request("POST", path, body=json.dumps(payload).encode("utf-8"), headers=headers)
            response = connection.getresponse()
            data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                return response.status, None
            try:
                return response.status, json.loads(data)
            except (ValueError, RecursionError):
                return response.status, None
        except (OSError, ValueError, RecursionError, http.client.HTTPException):
            return None, None
        finally:
            connection.close()

    def running(self):
        self.model_ready = False
        self.loaded_model = None
        self.last_reply = None
        self.memory = self.worker = None
        self.busy = False
        self.origin = self.catalog_visible = self.model_sync_status = None
        value = self._state()
        if not value:
            return False
        port = value.get("port")
        if isinstance(port, bool) or not isinstance(port, int) or not 1024 <= port <= 65535:
            return False
        origin = f"http://127.0.0.1:{port}"
        health = self._request(origin, "/health")
        running = bool(isinstance(health, dict) and health.get("service") == "osaurus-arm64-assist"
                    and health.get("instance_id") == value.get("instance_id")
                    and type(health.get("pid")) is int
                    and health.get("pid") == value.get("identity", {}).get("pid"))
        if running:
            self.origin = origin
            self.catalog_visible = health.get("catalog_visible")
            self.busy = health.get("busy") is True
            self.model_ready = health.get("model_ready") is True
            if self.model_ready:
                name = health.get("active_model_label") or health.get("active_model")
                if isinstance(name, str) and len(name) <= 128 and name.isprintable():
                    self.loaded_model = name
            reply = health.get("last_reply")
            if isinstance(reply, str) and len(reply) <= 128 and reply.isprintable():
                self.last_reply = reply
            sync = health.get("model_sync")
            self.model_sync_status = sync.get("status") if isinstance(sync, dict) else None
            memory = health.get("memory")
            if isinstance(memory, dict):
                available, commit = memory.get("available_physical_bytes"), memory.get("available_commit_bytes")
                if type(available) is int and available >= 0 and type(commit) is int and commit >= 0:
                    self.memory = {"available_physical_bytes": available, "available_commit_bytes": commit}
            worker = health.get("worker")
            if isinstance(worker, dict):
                pid, working = worker.get("pid"), worker.get("working_set_bytes")
                if type(pid) is int and pid > 0 and type(working) is int and working >= 0:
                    self.worker = {"pid": pid, "working_set_bytes": working}
            if self.observed_instance != value["instance_id"]:
                self.observed_instance = value["instance_id"]
                self.refresh_pending = True
                self.last_refresh = float("-inf")
            if self.catalog_visible is False:
                self.refresh_pending = True
        return running

    def _run(self, name, arguments):
        if self.pending is not None:
            if self.pending.poll() is None:
                return False
            self.pending = None
        shell = Path(os.environ["WINDIR"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        command = [str(shell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                   str(self.root / "app" / "scripts" / name), "-RootPath", str(self.root), *arguments]
        # A Python process can inherit PowerShell 7's module search path. A
        # Windows PowerShell child must load its matching built-in modules.
        environment = {key: value for key, value in os.environ.items()
                       if key.casefold() not in ("psmodulepath", "psmoduleanalysiscachepath")}
        environment["PSModulePath"] = str(shell.parent / "Modules")
        self.pending = subprocess.Popen(command, cwd=self.root, stdout=self.log, stderr=self.log,
                                        env=environment, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            result = self.pending.wait(timeout=45)
        except subprocess.TimeoutExpired:
            # Keep the starter attached to this process. Stop-AutoStart can
            # verify and remove the whole owned tree during maintenance.
            return False
        self.pending = None
        return result == 0

    def start(self):
        if self.running():
            return True
        result = self._run("Start.ps1", ["-AutomaticOwnerId", self.owner])
        if result and self.running():
            self.refresh_pending = True
            return True
        return False

    def stop(self):
        if self.pending is not None and self.pending.poll() is None:
            return False
        if not self._state():
            return True  # A manual or foreign server is never adopted/stopped.
        self.refresh_pending = False
        return self._run("Stop.ps1", ["-ServerOnly", "-AutomaticOwnerId", self.owner])

    def unload(self, config):
        """Release the owned model worker; return unloaded, busy, failed or not_loaded."""
        if not self.origin or not self.model_ready:
            return "not_loaded"
        status, reply = self._post_status(self.origin, "/admin/unload", config["api_key"], {})
        if status == 200 and isinstance(reply, dict) and reply.get("status") == "unloaded":
            self.model_ready = False
            self.loaded_model = None
            return "unloaded"
        if status == 409:
            return "busy"
        return "failed"

    def _set_catalog_visible(self, config, visible):
        if self.catalog_visible is visible:
            return True
        reply = self._request(self.origin, "/admin/catalog/visibility", config["api_key"],
                              payload={"visible": visible})
        if not isinstance(reply, dict) or reply.get("visible") is not visible:
            return False
        self.catalog_visible = visible
        return True

    def _provider_id(self):
        value = read_json(self.root / "state" / "osaurus-registration.json")
        if (not value or value.get("installation_id") != self.owner or value.get("status") != "connected"
                or value.get("base_url") != f"{self.origin}/v1"):
            return None
        owner = value.get("provider_id")
        return owner if isinstance(owner, str) and owner.startswith("prov-") else None

    @staticmethod
    def _model_list(reply):
        models = reply.get("data") if isinstance(reply, dict) else None
        if isinstance(models, list) and all(isinstance(item, dict) and isinstance(item.get("id"), str)
                                            for item in models):
            return models
        return None

    def _refresh_osaurus_catalog(self, config):
        try:
            endpoint = discover_endpoint(config)
            if endpoint != self.origin:
                # Osaurus gives each provider up to five seconds to list models.
                return self._model_list(read_osaurus_json(endpoint, "/v1/models?refresh=1", timeout=6.0))
        except (IdlePolicyError, SyncError):
            pass
        return None

    def quit(self, config, *, app_present):
        # Publish an empty picker while the listener still responds, then let
        # the normal owned shutdown proceed even if discovery is unavailable.
        if self.running() and self._set_catalog_visible(config, False) and app_present:
            models = self._refresh_osaurus_catalog(config)
            provider = self._provider_id()
            if provider and models and any(item.get("owned_by") == provider for item in models):
                self._refresh_osaurus_catalog(config)
        return self.stop()

    def refresh_discovery(self, config, now):
        if not self.origin or not self.refresh_pending or now - self.last_refresh < 5:
            return
        self.last_refresh = now
        if self.catalog_visible is False and not self._set_catalog_visible(config, True):
            return
        provider = self._provider_id()
        if provider:
            expected = self._model_list(self._request(self.origin, "/v1/models", config["api_key"]))
            if expected is None or (not expected and self.model_sync_status == "unavailable"):
                return  # A new automatic catalog may still be scanning.
        models = self._refresh_osaurus_catalog(config)
        if models is None:
            return
        # Osaurus may return HTTP 200 while a previously offline provider is
        # still cooling down. Keep retrying until the app's owned list matches.
        if provider and ({item["id"] for item in models if item.get("owned_by") == provider}
                         != {item["id"] for item in expected}):
            return
        self.refresh_pending = False

    def close(self):
        try:
            if self.pending is not None:
                try:
                    self.pending.wait(timeout=45)
                except subprocess.TimeoutExpired:
                    return
            self.stop()
        finally:
            self.log.close()


class LifecycleSupervisor:
    """Small state machine; unknown detection preserves the existing server."""
    def __init__(self, monitor, controller, *, grace_seconds=3, retry_seconds=15, on_start=None):
        self.monitor, self.controller = monitor, controller
        self.grace_seconds, self.retry_seconds = grace_seconds, retry_seconds
        self.absent_since = None
        self.last_attempt = float("-inf")
        self.last_error = None
        self.present_signature = None
        self.on_start = on_start

    def step(self, now, config):
        observed = self.monitor.sample()
        state = observed["state"]
        result = {"app_state": state, "app_pids": [item["pid"] for item in observed["processes"]],
                  "status": "waiting", "last_error": None}
        if state == "unknown":
            self.absent_since = None
            return {**result, "status": "detection_unknown", "last_error": "app_detection_unavailable"}
        if state == "present":
            signature = tuple(sorted((item["pid"], item["creation_filetime"]) for item in observed["processes"]))
            if signature != self.present_signature:
                self.last_attempt = float("-inf")
                self.present_signature = signature
            self.absent_since = None
            if self.controller.running():
                self.controller.refresh_discovery(config, now)
                return {**result, "status": "running"}
            if now - self.last_attempt < self.retry_seconds:
                return {**result, "status": "retry_wait", "last_error": self.last_error}
            self.last_attempt = now
            if self.on_start:
                self.on_start()
            if self.controller.start():
                self.last_error = None
                self.controller.refresh_discovery(config, now)
                return {**result, "status": "running"}
            self.last_error = "server_start_failed_or_not_owned"
            return {**result, "status": "retry_wait", "last_error": self.last_error}
        self.present_signature = None
        if self.absent_since is None:
            self.absent_since = now
        if now - self.absent_since < self.grace_seconds:
            return {**result, "status": "exit_grace"}
        # Reconcile immediately before stopping, so a relaunch during the grace
        # period or a transient snapshot failure cannot cause a false shutdown.
        confirmation = self.monitor.sample()
        if confirmation["state"] != "absent":
            self.absent_since = None
            return {**result, "status": "rechecking", "app_state": confirmation["state"],
                    "app_pids": [item["pid"] for item in confirmation["processes"]]}
        if self.controller.stop():
            self.last_attempt = float("-inf")
            return result
        return {**result, "status": "stopping", "last_error": "server_stop_pending"}


def update_indicator(indicator, status, model_ready, advanced, last_reply=None, *, loaded_model=None,
                     memory=None, worker=None, memory_floor_bytes=None, busy=False):
    if status == "running":
        state = "model_loaded" if model_ready else "ready"
    elif status in ("retry_wait", "detection_unknown", "error", "stopping"):
        state = "error"
    elif status in ("starting", "rechecking"):
        state = "starting"
    else:
        state = "waiting"
    indicator.update(state, advanced=advanced, last_reply=last_reply if status == "running" else None,
                     loaded_model=loaded_model if state == "model_loaded" else None,
                     memory=memory if status == "running" else None,
                     worker=worker if state == "model_loaded" else None,
                     memory_floor_bytes=memory_floor_bytes, busy=busy if status == "running" else False)


class UpdateController:
    """Check on sign-in and daily without blocking local app supervision."""

    CHECK_INTERVAL = 24 * 60 * 60

    def __init__(self, root, build=None):
        self.root = Path(root)
        self.build = build
        self.state = "idle"
        self.release = None
        self._next_check = float("-inf")
        self._pending = False
        self._results = SimpleQueue()

    @property
    def version(self):
        return self.release.version if self.release else None

    def step(self, now, request):
        if self._pending:
            self._finish_work()
            return
        check_due = request is None and now >= self._next_check
        if request == ("check", None) or check_due:
            self._next_check = now + self.CHECK_INTERVAL
            self._start_work("checking", lambda: updates.check_for_update(__version__))
        elif self.release and request == ("install", self.version):
            selected = self.release
            self._start_work("downloading", lambda: self._prepare_update(selected))

    def _start_work(self, state, action):
        self.state = state
        self._pending = True

        def work():
            try:
                self._results.put((action(), None))
            except Exception as error:
                self._results.put((None, error))

        try:
            threading.Thread(target=work, name="NPU Hybrid update", daemon=True).start()
        except RuntimeError as error:
            self._results.put((None, error))

    def _finish_work(self):
        try:
            result, error = self._results.get_nowait()
        except Empty:
            return
        self._pending = False
        if error:
            updates.log_update("release", self.state, "failed", build=self.build, error=error)
            if self.state == "checking":
                self.release = None
            self.state = {"checking": "check_failed", "downloading": "download_failed",
                          "launching": "launch_failed"}[self.state]
        elif self.state == "checking":
            self._set_release(result)
            updates.log_update("release", "checking", self.state, build=self.build)
        elif self.state == "downloading":
            release, installer = result
            self._set_release(release)
            if installer is not None:
                self._start_work("launching", lambda: self._open_setup(installer))
        else:
            # Shell launch doesn't wait for setup. Require another explicit
            # check before retrying a setup window the user dismissed.
            self.release = None
            self.state = "setup_opened"

    def _set_release(self, release):
        self.release = release
        self.state = "available" if release else "current"

    def _prepare_update(self, selected):
        release = updates.check_for_update(__version__)
        if release != selected:
            return release, None
        installer = updates.download_update(release, self.root / "cache" / "updates")
        return release, installer

    def _open_setup(self, installer):
        # Use the normal Windows shell so an internet-origin installer keeps
        # all Windows reputation checks and its own interactive confirmation.
        arguments = subprocess.list2cmdline(["--root", str(self.root)])
        os.startfile(str(installer), "open", arguments, str(self.root), 1)


def watch(config_path):
    if os.name != "nt":
        raise ValueError("Automatic app lifecycle requires Windows")
    # pythonw can have no standard streams, including for an early error.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    config_path = Path(config_path).resolve()
    root = config_path.parent
    marker = read_json(root / ".osaurus-arm64-assist-install.json")
    if (not marker or marker.get("product") != PRODUCT
            or os.path.normcase(str(Path(marker.get("root", "")).resolve())) != os.path.normcase(str(root))):
        raise ValueError("Automatic lifecycle requires a matching owned installation")
    installation_id = str(uuid.UUID(marker["installation_id"]))
    identity = own_identity()
    instance = str(uuid.uuid4())
    mutex = SingleInstance(f"Local\\OsaurusArm64Assist.Supervisor.{installation_id}.{identity['session_id']}")
    if not mutex.acquire():
        return
    (root / "logs").mkdir(exist_ok=True)
    log = (root / "logs" / "supervisor.log").open("a", encoding="utf-8", buffering=1)
    original_stdout, original_stderr = sys.stdout, sys.stderr
    sys.stdout = sys.stderr = log
    monitor = controller = indicator = updater = None
    state_path = root / "state" / "supervisor.json"
    stop_path = root / "state" / "supervisor-stop.json"
    record = {"product": PRODUCT, "installation_id": installation_id, "instance_id": instance,
              "config_path": str(config_path), **identity}
    previous = None
    preview_enabled = False
    try:
        preview_build = preview.installed(root)
    except (OSError, updates.UpdateError) as error:
        preview_build = None
        updates.log_update("preview", "manifest", "failed", error=error)
    build_number = preview_build.number if preview_build else None
    quit_requested = quit_completed = False
    try:
        configuration.atomic_json(state_path, {**record, "status": "starting", "app_state": "unknown",
                                               "app_pids": [], "last_error": None})
        (root / "logs").mkdir(exist_ok=True)
        monitor = AppMonitor()
        controller = ServerController(root, installation_id)
        try:
            from .tray import TrayIndicator
            indicator = TrayIndicator(icon_id=installation_id, build_number=build_number)
            updater = UpdateController(root, build_number)
        except (OSError, RuntimeError) as error:
            print(f"Tray unavailable ({type(error).__name__})")
        advanced = show_experimental_models(config_path)

        def on_start():
            if indicator:
                update_indicator(indicator, "starting", False, advanced)

        loop = LifecycleSupervisor(monitor, controller, on_start=on_start)
        while True:
            request = read_json(stop_path)
            if request and request.get("instance_id") == instance:
                break
            config = configuration.load(config_path)
            if not config.get("auto_start", True):
                break
            try:
                if indicator and indicator.take_quit_request():
                    quit_requested = True
                    indicator.update("stopping", advanced=advanced)
                    if controller.quit(config, app_present=monitor.sample()["state"] == "present"):
                        quit_completed = True
                        break
                    print("Quit Helper could not stop the managed server. Choose Quit Helper again to retry.")
                if quit_requested:
                    update = {"status": "stopping", "app_state": "unknown", "app_pids": [],
                              "last_error": "server_stop_pending"}
                else:
                    if updater:
                        operation = "configuration"
                        try:
                            configured_preview = preview.enabled(root, installation_id)
                            if indicator.take_preview_toggle() is True:
                                action = "disable" if configured_preview else "enable"
                                configured_preview = preview.configure(config_path, action)["update_channel"] == "preview"
                            if preview_enabled != configured_preview:
                                updater = (preview.PreviewController(root, installation_id, __version__)
                                           if configured_preview else UpdateController(root, build_number))
                                preview_enabled = configured_preview
                                indicator.update_preview(preview_enabled)
                            operation = "watch"
                            updater.step(time.monotonic(), indicator.take_update_request())
                        except (OSError, updates.UpdateError) as error:
                            channel = "preview" if operation == "configuration" or preview_enabled else "release"
                            updates.log_update(channel, operation, "failed", build=build_number, error=error)
                        indicator.update_release(updater.state, updater.version)
                    if indicator and indicator.take_toggle_request():
                        try:
                            set_show_experimental_models(config_path, not advanced)
                            advanced = not advanced
                            controller.refresh_pending = True
                            controller.last_refresh = float("-inf")
                        except OSError as error:
                            print(f"Tray model-picker preference could not be saved ({type(error).__name__})")
                    update = loop.step(time.monotonic(), config)
            except Exception:
                update = {"status": "error", "app_state": "unknown", "app_pids": [],
                          "last_error": "supervision_failed"}
            unload_result = None
            if indicator and indicator.take_unload_request() is True:
                try:
                    if update["status"] == "running" and controller.model_ready:
                        unload_result = controller.unload(config)
                        if unload_result != "unloaded":
                            print(f"Tray unload {unload_result}")
                    else:
                        unload_result = "not_loaded"
                except Exception as error:
                    unload_result = "failed"
                    print(f"Tray unload failed ({type(error).__name__})")
            if indicator:
                update_indicator(indicator, update["status"], controller.model_ready, advanced, controller.last_reply,
                                 loaded_model=controller.loaded_model,
                                 memory=getattr(controller, "memory", None),
                                 worker=getattr(controller, "worker", None),
                                 memory_floor_bytes=config.get("memory_floor_mib", 512) * 1024 ** 2,
                                 busy=getattr(controller, "busy", False))
                if unload_result is not None:
                    # Attach the notice to the model state after the attempt.
                    indicator.finish_unload(unload_result)
            update.update(show_experimental_models=advanced, tray_registered=bool(indicator and indicator.registered))
            if updater:
                update.update(update_status=updater.state, update_version=updater.version,
                              update_channel="preview" if preview_enabled else "release",
                              preview_run_number=build_number,
                              preview_commit=preview_build.commit if preview_build else None)
            if update != previous:
                configuration.atomic_json(state_path, {**record, **update})
                previous = update
            time.sleep(2)
    finally:
        try:
            if indicator:
                indicator.close()
            if controller:
                controller.close()
            if monitor:
                monitor.close()
            current = read_json(state_path)
            if current and current.get("instance_id") == instance:
                if quit_completed:
                    state_path.unlink(missing_ok=True)
                else:
                    configuration.atomic_json(state_path, {**record, "status": "stopped", "app_state": "unknown",
                                                           "app_pids": [], "last_error": None})
        finally:
            mutex.close()
            sys.stdout, sys.stderr = original_stdout, original_stderr
            log.close()
