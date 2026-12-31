"""Verified, opt-in builds from the main branch's GitHub Actions workflow."""

from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile

from . import updates


_API = f"https://api.github.com/repos/{updates._REPOSITORY}"
_WORKFLOW = ".github/workflows/checks.yml"
_ARTIFACT = "osaurus-arm64-assist-windows-arm64"
_MANIFEST = "preview-build.json"
_MAX_ZIP = updates._MAX_INSTALLER + 1024 * 1024
_SHA = re.compile(r"[0-9a-f]{40}")
_PRODUCT = "org.osaurus-community.arm64-assist"


@dataclass(frozen=True)
class Run:
    number: int
    id: int
    commit: str


@dataclass(frozen=True)
class StagedPreview:
    run: Run
    installer: Path
    digest: str


def _read(path):
    updates._ensure_cache_directory(path.parent)
    info = updates._path_info(path)
    if info is None:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_size > 4096:
        raise updates.UpdateError("Invalid preview state file.")
    try:
        data = json.loads(path.read_bytes())
    except (ValueError, UnicodeError, RecursionError):
        raise updates.UpdateError("Invalid preview state file.") from None
    if not isinstance(data, dict):
        raise updates.UpdateError("Invalid preview state file.")
    return data


def _write(path, value):
    updates._ensure_cache_directory(path.parent)
    path.parent.mkdir(exist_ok=True)
    updates._path_info(path)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".preview-", delete=False) as temporary:
        stage = Path(temporary.name)
        try:
            json.dump(value, temporary)
            temporary.close()
            stage.replace(path)
        finally:
            stage.unlink(missing_ok=True)


def _owner(root):
    marker = _read(root / ".osaurus-arm64-assist-install.json")
    if not marker or marker.get("product") != _PRODUCT:
        raise updates.UpdateError("Preview updates require an owned helper installation.")
    try:
        owned_root = Path(marker["root"]).resolve()
        identifier = str(uuid.UUID(marker["installation_id"]))
    except (KeyError, TypeError, ValueError, AttributeError, OSError):
        raise updates.UpdateError("Invalid helper installation identity.") from None
    if owned_root != root or uuid.UUID(identifier).int == 0:
        raise updates.UpdateError("Invalid helper installation identity.")
    return identifier


def enabled(root, owner):
    value = _read(root / "state" / "preview-updates.json")
    return bool(value and type(value.get("schema_version")) is int and value["schema_version"] == 1
                and value.get("installation_id") == owner and value.get("enabled") is True)


def _manifest(data):
    if not isinstance(data, dict):
        raise updates.UpdateError("Invalid preview build manifest.")
    run = _run(data.get("run_number"), data.get("run_id"), data.get("commit"))
    version = data.get("version")
    if (not run or type(data.get("schema_version")) is not int or data["schema_version"] != 1
            or not isinstance(version, str) or not re.fullmatch(updates._VERSION, version)):
        raise updates.UpdateError("Invalid preview build manifest.")
    return run, version


def installed(root):
    value = _read(root / "app" / _MANIFEST)
    return _manifest(value)[0] if value else None


def configure(config, action):
    root = config.resolve().parent
    owner = _owner(root)
    if action != "status":
        _write(root / "state" / "preview-updates.json",
               {"schema_version": 1, "installation_id": owner, "enabled": action == "enable"})
    run = installed(root)
    return {"update_channel": "preview" if enabled(root, owner) else "release",
            "preview_run_number": run.number if run else None, "preview_commit": run.commit if run else None}


def _run(number, run_id, commit):
    if (type(number) is int and 0 < number < 10**12 and type(run_id) is int and 0 < run_id < 10**18
            and isinstance(commit, str) and _SHA.fullmatch(commit)):
        return Run(number, run_id, commit)
    return None


def _json(url):
    data = io.BytesIO()
    updates._fetch(url, data, time.monotonic() + updates._CHECK_SECONDS, updates._MAX_METADATA)
    try:
        value = json.loads(data.getvalue())
    except (ValueError, UnicodeError, RecursionError):
        raise updates.UpdateError("Invalid GitHub Actions metadata.") from None
    if not isinstance(value, dict):
        raise updates.UpdateError("Invalid GitHub Actions metadata.")
    return value


def _newest_run():
    reply = _json(f"{_API}/actions/workflows/checks.yml/runs?branch=main&event=push&status=success&per_page=5")
    runs = reply.get("workflow_runs")
    if not isinstance(runs, list):
        raise updates.UpdateError("Invalid GitHub Actions run listing.")
    candidates = []
    for value in runs:
        if not isinstance(value, dict):
            continue
        repository = value.get("head_repository")
        if (value.get("path") != _WORKFLOW or value.get("head_branch") != "main"
                or value.get("event") != "push" or value.get("status") != "completed"
                or value.get("conclusion") != "success" or not isinstance(repository, dict)
                or repository.get("full_name") != updates._REPOSITORY):
            continue
        run = _run(value.get("run_number"), value.get("id"), value.get("head_sha"))
        if run:
            candidates.append(run)
    return max(candidates, key=lambda run: run.number, default=None)


def _artifact(run):
    reply = _json(f"{_API}/actions/runs/{run.id}/artifacts?name={_ARTIFACT}&per_page=10")
    artifacts = reply.get("artifacts")
    if not isinstance(artifacts, list):
        raise updates.UpdateError("Invalid preview artifact listing.")
    matches = [item for item in artifacts if isinstance(item, dict) and item.get("name") == _ARTIFACT]
    if len(matches) != 1:
        raise updates.UpdateError("The successful build has no unique installer artifact.")
    asset = matches[0]
    size, artifact_id, digest = asset.get("size_in_bytes"), asset.get("id"), asset.get("digest")
    origin = asset.get("workflow_run")
    if (asset.get("expired") is not False or type(size) is not int or not 0 < size <= _MAX_ZIP
            or type(artifact_id) is not int or not 0 < artifact_id < 10**18
            or not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
            or not isinstance(origin, dict) or origin.get("id") != run.id
            or origin.get("head_sha") != run.commit or origin.get("head_branch") != "main"):
        raise updates.UpdateError("Preview artifact provenance is invalid or expired.")
    return artifact_id, size, digest.removeprefix("sha256:")


def _download_artifact(artifact_id, path):
    cli = shutil.which("gh.exe")
    if not cli:
        raise updates.UpdateError("Install GitHub CLI and sign in to receive previews.")
    environment = {name: value for name, value in os.environ.items()
                   if name.upper() not in {"GH_TOKEN", "GITHUB_TOKEN", "GH_HOST", "GH_REPO", "GH_DEBUG"}}
    environment["GH_PROMPT_DISABLED"] = "1"
    try:
        with path.open("wb") as output:
            result = subprocess.run(
                [cli, "api", "--hostname", "github.com",
                 f"repos/{updates._REPOSITORY}/actions/artifacts/{artifact_id}/zip"],
                env=environment, stdout=output, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                timeout=100, creationflags=subprocess.CREATE_NO_WINDOW,
            )
        if result.returncode:
            raise updates.UpdateError("GitHub CLI could not download the preview. Check its sign-in.")
    except (OSError, subprocess.TimeoutExpired):
        raise updates.UpdateError("Could not download the preview artifact.") from None


def _extract(path, directory, run, version):
    try:
        with zipfile.ZipFile(path) as archive:
            manifest = archive.getinfo(_MANIFEST)
            if manifest.file_size > 4096:
                raise updates.UpdateError("Oversized preview build manifest.")
            embedded_run, build_version = _manifest(json.loads(archive.read(manifest)))
            name = updates._installer_name(build_version)
            if (embedded_run != run or sorted(archive.namelist()) != sorted([_MANIFEST, name, name + ".sha256"])):
                raise updates.UpdateError("Preview artifact does not match the successful build.")
            if updates._version_key(build_version) < updates._version_key(version):
                return None
            payload, checksum = archive.getinfo(name), archive.getinfo(name + ".sha256")
            if not 0 < payload.file_size <= updates._MAX_INSTALLER or not 0 < checksum.file_size <= updates._MAX_CHECKSUM:
                raise updates.UpdateError("Invalid preview asset size.")
            match = re.fullmatch(rb"([0-9a-fA-F]{64})[ \t]+\*?" + re.escape(name.encode("ascii")) + rb"\r?\n?",
                                 archive.read(checksum))
            if not match:
                raise updates.UpdateError("Invalid preview installer checksum.")
            digest = match[1].decode("ascii").lower()
            destination = directory / name
            updates._path_info(destination)
            staged = directory / "installer.part"
            with archive.open(payload) as source, staged.open("xb") as output:
                shutil.copyfileobj(source, output, length=65536)
            _verify(staged, digest)
            updates._mark_internet_download(staged, f"https://github.com/{updates._REPOSITORY}/actions/runs/{run.id}")
            staged.replace(destination)
            return StagedPreview(run, destination, digest)
    except (OSError, ValueError, UnicodeError, RecursionError, KeyError, zipfile.BadZipFile):
        raise updates.UpdateError("Could not validate the preview installer artifact.") from None


def _verify(path, expected):
    info = updates._path_info(path)
    if info is None or not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= updates._MAX_INSTALLER:
        raise updates.UpdateError("Missing or invalid preview executable.")
    with path.open("rb") as binary:
        if not updates._is_arm64_installer(binary, info.st_size):
            raise updates.UpdateError("The preview is not a Windows ARM64 executable.")
        binary.seek(0)
        if hashlib.file_digest(binary, "sha256").hexdigest() != expected:
            raise updates.UpdateError("The preview installer failed its SHA-256 check.")


def stage_newer(root, version, current, failed, run):
    if not run or (current and (run.number <= current.number or run.commit == current.commit)):
        return None
    if run == failed:
        raise updates.UpdateError("This preview previously failed. Choose Check for updates to retry.")
    artifact_id, size, digest = _artifact(run)
    cache = root / "cache" / "updates" / "preview"
    updates._ensure_cache_directory(cache)
    cache.mkdir(parents=True, exist_ok=True)
    updates._ensure_cache_directory(cache)
    if current:
        for entry in cache.iterdir():
            name = re.fullmatch(r"([0-9]+)-[a-z0-9_]{8}", entry.name)
            if not name or int(name[1]) > current.number:
                continue
            try:
                updates._ensure_cache_directory(entry)
                files = list(entry.iterdir())
                if len(files) == 1 and re.fullmatch(rf"OsaurusArm64Assist-{updates._VERSION}-win-arm64\.exe", files[0].name):
                    info = updates._path_info(files[0])
                    if info and stat.S_ISREG(info.st_mode):
                        files[0].unlink()
                        entry.rmdir()
            except (OSError, updates.UpdateError):
                pass
    directory = Path(tempfile.mkdtemp(prefix=f"{run.number}-", dir=cache))
    archive = directory / "download.zip"
    try:
        _download_artifact(artifact_id, archive)
        if archive.stat().st_size != size:
            raise updates.UpdateError("Preview archive size differs from GitHub.")
        with archive.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != digest:
                raise updates.UpdateError("Preview archive SHA-256 differs from GitHub.")
        return _extract(archive, directory, run, version)
    finally:
        archive.unlink(missing_ok=True)
        (directory / "installer.part").unlink(missing_ok=True)
        if not any(directory.iterdir()):
            directory.rmdir()


class PreviewController:
    """Run previews independently of the numbered public-release channel."""

    interval = 120
    retry_idle_seconds = 25

    def __init__(self, root, owner, version):
        self.root, self.owner, self.package_version = root, owner, version
        self.installed = installed(root)
        self.build = self.installed.number if self.installed else None
        self._last_check = None
        self.state, self.version = "idle", None
        self._next_check = self._next_launch = float("-inf")
        self._results, self._download_pending = SimpleQueue(), False
        self._staged = self._installer = None
        self._attempt = root / "state" / "preview-attempt.json"

    def step(self, now, request):
        if self._installer is not None:
            code = self._installer.poll()
            if code is None:
                return
            self._installer = None
            if code == 75:
                self._attempt.unlink(missing_ok=True)
                self.state, self._next_launch = "preview_waiting", now + self.retry_idle_seconds
            else:
                self.state = "preview_manual" if code == 76 else ("preview_install_failed" if code else "setup_opened")
                updates.log_update("preview", "setup", self.state, build=self.build, target=self._staged.run.number)
                self._discard()
            return
        if self._download_pending:
            try:
                self._staged, error, target = self._results.get_nowait()
            except Empty:
                return
            self._download_pending = False
            self.version = str(self._staged.run.number) if self._staged else None
            self.state = "preview_waiting" if self._staged else ("check_failed" if error else "current")
            # Record startup and recovery without repeating "current" every two minutes.
            if self.state != "current" or self._last_check != "current":
                updates.log_update("preview", "staging" if target else "checking", self.state,
                                   build=self.build, target=target, error=error)
            self._last_check = self.state
            return
        if self._staged is not None and now >= self._next_launch:
            self._launch()
        elif self._staged is None and (request == ("check", None) or now >= self._next_check):
            self._next_check = now + self.interval
            previous = None if request == ("check", None) else _read(self._attempt)
            failed = _run(previous.get("number"), previous.get("id"), previous.get("commit")) if previous else None
            self._download_pending, self.state = True, "checking"

            def download():
                run = None
                try:
                    run = _newest_run()
                    stage = stage_newer(self.root, self.package_version, self.installed, failed, run)
                    self._results.put((stage, None, stage.run.number if stage else None))
                except (updates.UpdateError, OSError, RuntimeError, ValueError) as error:
                    self._results.put((None, error, run.number if run else None))

            threading.Thread(target=download, daemon=True, name="NPU Hybrid preview").start()

    def _discard(self):
        stage = self._staged
        self._staged, self.version = None, None
        if stage is not None:
            stage.installer.unlink(missing_ok=True)
            stage.installer.parent.rmdir()

    def _launch(self):
        stage = self._staged
        if not enabled(self.root, self.owner):
            self._discard()
            return
        try:
            _verify(stage.installer, stage.digest)
            run = stage.run
            _write(self._attempt, {"number": run.number, "id": run.id, "commit": run.commit})
            with (self.root / "logs" / "preview-setup.log").open("wb") as log:
                self._installer = subprocess.Popen(
                    [str(stage.installer), "--preview-update", "--root", str(self.root)], cwd=self.root.parent,
                    stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW,
                )
            self.state = "launching"
        except (OSError, updates.UpdateError) as error:
            self.state = "preview_install_failed"
            updates.log_update("preview", "launching", "failed", build=self.build,
                               target=stage.run.number, error=error)
            self._discard()
