"""Read and verify installer updates from the companion's public GitHub releases."""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import queue
import re
import socket
import stat
import tempfile
import threading
import time
from urllib.parse import urlsplit

from . import __version__


_REPOSITORY = "qayshp/osaurus-arm64-assist"
_RELEASES_URL = f"https://api.github.com/repos/{_REPOSITORY}/releases?per_page=20"
_ASSET_BASE = f"https://github.com/{_REPOSITORY}/releases/download"
_ASSET_HOSTS = {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}
_VERSION_NUMBER = r"(?:0|[1-9][0-9]{0,7})"
_VERSION = r"\.".join([_VERSION_NUMBER] * 3)
_TAG = re.compile(rf"v({_VERSION})(?:-alpha\.([1-9][0-9]{{0,7}}))?")
_DIGEST = re.compile(r"[0-9a-f]{64}")
_MAX_METADATA = 2 * 1024 * 1024
_MAX_INSTALLER = 64 * 1024 * 1024
_MAX_CHECKSUM = 1024
_MAX_ERROR_BODY = 4096
_CHECK_SECONDS = 12
_DOWNLOAD_SECONDS = 120


class UpdateError(Exception):
    """Updater failure with a local diagnostic. Never include external text."""


def _utc(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def log_update(channel, operation, outcome, *, build=None, target=None, error=None):
    """Write one watcher event. Only UpdateError carries a local, safe diagnostic."""
    fields = [_utc(datetime.now(timezone.utc)), "updater", f"channel={channel}",
              f"operation={operation}", f"result={outcome}"]
    if build is not None:
        fields.append(f"build={build}")
    if target is not None:
        fields.append(f"target={target}")
    if error is not None:
        # Standard library exceptions may contain local paths, credentials or URLs.
        fields.append(str(error) if type(error) is UpdateError else type(error).__name__)
    print(" ".join(fields))


def _secondary_limit(response, limit):
    """Inspect only small GitHub API errors within the active transport deadline."""
    cap = min(limit, _MAX_ERROR_BODY)
    length = response.getheader("Content-Length")
    if response.getheader("Content-Encoding", "identity").strip().lower() != "identity":
        return False
    if length is not None and (not re.fullmatch(r"[0-9]{1,12}", length) or int(length) > cap):
        return False
    try:
        body = response.read(cap)
        if (length is None and len(body) == cap) or (length is not None and len(body) != int(length)):
            return False  # A partial body cannot establish the reason.
        data = json.loads(body.decode("utf-8"))
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        return False
    message = data.get("message") if isinstance(data, dict) else None
    return isinstance(message, str) and bool(re.match(
        r"(?:you (?:have )?(?:exceeded|triggered) (?:a |the )?secondary rate limit\b"
        r"|secondary rate limit (?:was |has been )?exceeded\b)",
        message.strip(), re.IGNORECASE,
    ))


def _http_error(response, limit, *, asset):
    status = response.status
    if status not in (403, 429) or asset:
        return UpdateError(f"GitHub returned HTTP {status} for the update.")

    # https://docs.github.com/rest/using-the-rest-api/rate-limits-for-the-rest-api
    # Never forward GitHub's reason phrase, body, URL or raw header values.
    if _secondary_limit(response, limit):
        reason = "secondary rate limit"
    elif response.getheader("X-RateLimit-Remaining") == "0":
        reason = "primary rate limit exhausted"
    else:
        reason = "forbidden, cause unknown" if status == 403 else "too many requests"
    details = [f"GitHub HTTP {status} ({reason})"]
    delay = response.getheader("Retry-After", "")
    if re.fullmatch(r"[0-9]{1,10}", delay):
        details.append(f"retry_after={int(delay)}s")
    reset = response.getheader("X-RateLimit-Reset", "")
    if re.fullmatch(r"[0-9]{1,10}", reset):
        details.append(f"reset={_utc(datetime.fromtimestamp(int(reset), timezone.utc))}")
    return UpdateError(" ".join(details))


@dataclass(frozen=True)
class _Asset:
    size: int
    digest: str


@dataclass(frozen=True)
class ReleaseUpdate:
    version: str
    tag: str
    installer: _Asset
    checksum: _Asset


def _installer_name(version):
    return f"OsaurusArm64Assist-{version}-win-arm64.exe"


def _version_key(version):
    return tuple(int(part) for part in version.split("."))


def _valid_asset(asset, maximum):
    return (isinstance(asset, _Asset) and type(asset.size) is int and 0 < asset.size <= maximum
            and isinstance(asset.digest, str) and _DIGEST.fullmatch(asset.digest))


def _find_asset(assets, tag, name, maximum):
    matches = [value for value in assets if isinstance(value, dict) and value.get("name") == name]
    if len(matches) != 1:
        return None
    value = matches[0]
    if value.get("state") != "uploaded" or value.get("browser_download_url") != f"{_ASSET_BASE}/{tag}/{name}":
        return None
    digest = value.get("digest")
    if not isinstance(digest, str) or not digest.startswith("sha256:"):
        return None
    asset = _Asset(value.get("size"), digest.removeprefix("sha256:"))
    return asset if _valid_asset(asset, maximum) else None


def _select_release(releases, current_version):
    if not isinstance(releases, list):
        raise UpdateError("GitHub returned invalid release metadata.")
    if not isinstance(current_version, str) or not re.fullmatch(_VERSION, current_version):
        raise UpdateError("The installed version cannot be compared with releases.")
    current = _version_key(current_version)
    newest = best_key = None
    for release in releases:
        if not isinstance(release, dict) or release.get("draft") is not False:
            continue
        tag, assets = release.get("tag_name"), release.get("assets")
        match = _TAG.fullmatch(tag) if isinstance(tag, str) else None
        if not match or not isinstance(assets, list):
            continue
        version, alpha = match.groups()
        numerical = _version_key(version)
        key = numerical, alpha is None, int(alpha or 0)
        if numerical <= current or (best_key is not None and key <= best_key):
            continue
        name = _installer_name(version)
        installer = _find_asset(assets, tag, name, _MAX_INSTALLER)
        checksum = _find_asset(assets, tag, name + ".sha256", _MAX_CHECKSUM)
        if installer and checksum:
            newest, best_key = ReleaseUpdate(version, tag, installer, checksum), key
    return newest


def _remaining(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise UpdateError("The update operation timed out.")
    return remaining


def _connect(connection, deadline):
    # System DNS can take longer than the socket timeout. The worker owns no
    # cache data and closes a connection that completes after we leave.
    result = queue.Queue(maxsize=1)
    abandoned = threading.Event()

    def connect():
        failure = None
        try:
            connection.connect()
        except (OSError, http.client.HTTPException) as error:
            failure = error
        result.put(failure)
        if abandoned.is_set():
            connection.close()

    threading.Thread(target=connect, daemon=True).start()
    try:
        failure = result.get(timeout=_remaining(deadline))
    except (queue.Empty, UpdateError):
        abandoned.set()
        raise UpdateError("The update operation timed out.") from None
    if failure:
        raise failure


def _fetch(url, output, deadline, limit, *, expected_size=None, asset=False):
    """Stream a bounded response, following only known HTTPS asset redirects."""
    host_set = {"github.com"} if asset else {"api.github.com"}
    accept = "application/octet-stream" if asset else "application/vnd.github+json"
    for _ in range(4):
        try:
            location = urlsplit(url)
        except ValueError:
            raise UpdateError("GitHub returned an invalid download address.") from None
        if (location.scheme != "https" or location.netloc not in host_set or not location.path.startswith("/")
                or location.fragment or not re.fullmatch(r"[!-~]+", url) or "\\" in url):
            raise UpdateError("GitHub returned an unexpected download address.")
        request_path = location.path + ("?" + location.query if location.query else "")
        connection = http.client.HTTPSConnection(location.hostname, timeout=min(_remaining(deadline), 10))
        expired = threading.Event()
        timer = None
        try:
            _connect(connection, deadline)
            transport = connection.sock
            if transport is None:
                raise UpdateError("Could not connect to GitHub for the update.")

            def expire():
                expired.set()
                try:
                    transport.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            transport.settimeout(_remaining(deadline))
            timer = threading.Timer(_remaining(deadline), expire)
            timer.daemon = True
            timer.start()
            connection.request("GET", request_path, headers={
                "Accept": accept, "Connection": "close",
                "User-Agent": f"OsaurusArm64Assist/{__version__}",
            })
            # Hold the underlying transport so a deadline can interrupt reads
            # even when the server sends Connection: close.
            with http.client.HTTPResponse(transport, method="GET") as response:
                response.begin()
                if asset and response.status in (301, 302, 303, 307, 308):
                    url = response.getheader("Location", "")
                    host_set = _ASSET_HOSTS
                    continue
                if response.status != 200:
                    raise _http_error(response, limit, asset=asset)
                length = response.getheader("Content-Length")
                if length is not None:
                    if not re.fullmatch(r"[0-9]{1,12}", length):
                        raise UpdateError("GitHub returned an invalid update size.")
                    length = int(length)
                    if length > limit or (expected_size is not None and length != expected_size):
                        raise UpdateError("GitHub returned an unexpected update size.")
                if response.getheader("Content-Encoding", "identity").strip().lower() != "identity":
                    raise UpdateError("GitHub returned an unexpected update encoding.")
                count, digest = 0, hashlib.sha256()
                while True:
                    transport.settimeout(_remaining(deadline))
                    chunk = response.read1(min(65536, limit + 1 - count))
                    if not chunk:
                        break
                    count += len(chunk)
                    if count > limit:
                        raise UpdateError("The downloaded update is larger than expected.")
                    digest.update(chunk)
                    output.write(chunk)
                _remaining(deadline)
                if ((expected_size is not None and count != expected_size)
                        or (length is not None and count != length)):
                    raise UpdateError("The downloaded update is incomplete.")
                return digest.hexdigest()
        except (OSError, http.client.HTTPException) as error:
            if expired.is_set() or isinstance(error, TimeoutError):
                raise UpdateError("The update operation timed out.") from None
            raise UpdateError("Could not download the update from GitHub.") from None
        finally:
            if timer:
                timer.cancel()
                timer.join(timeout=.05)
            connection.close()
    raise UpdateError("GitHub returned too many update redirects.")


def check_for_update(current_version: str) -> ReleaseUpdate | None:
    """Return the newest published installer with a higher package version."""
    output = io.BytesIO()
    _fetch(_RELEASES_URL, output, time.monotonic() + _CHECK_SECONDS, _MAX_METADATA)
    try:
        releases = json.loads(output.getvalue())
    except (ValueError, UnicodeError, RecursionError):
        raise UpdateError("GitHub returned invalid release metadata.") from None
    return _select_release(releases, current_version)


def _path_info(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise UpdateError("The update cache contains a redirected path.")
    return info


def _ensure_cache_directory(cache_dir):
    for directory in (*reversed(cache_dir.parents), cache_dir):
        info = _path_info(directory)
        if info is not None and not stat.S_ISDIR(info.st_mode):
            raise UpdateError("The update cache directory path is obstructed.")


def _is_arm64_installer(source, size):
    header = source.read(64)
    if len(header) != 64 or header[:2] != b"MZ":
        return False
    pe_offset = int.from_bytes(header[60:64], "little")
    if not 64 <= pe_offset <= size - 26:
        return False
    source.seek(pe_offset)
    pe = source.read(26)
    if len(pe) != 26 or pe[:6] != b"PE\0\0\x64\xaa" or pe[24:26] != b"\x0b\x02":
        return False
    characteristics = int.from_bytes(pe[22:24], "little")
    return characteristics & 0x2002 == 0x0002  # Executable image, not a DLL.


def _mark_internet_download(path, url):
    if os.name == "nt":
        # Preserve the Internet Zone so normal Windows shell checks can run.
        Path(f"{path}:Zone.Identifier").write_bytes(f"[ZoneTransfer]\r\nZoneId=3\r\nHostUrl={url}\r\n".encode("ascii"))


def download_update(update: ReleaseUpdate, cache_dir: Path) -> Path:
    """Stage a verified executable in the caller's owned cache directory."""
    match = _TAG.fullmatch(update.tag)
    if (not match or match[1] != update.version or not _valid_asset(update.installer, _MAX_INSTALLER)
            or not _valid_asset(update.checksum, _MAX_CHECKSUM)):
        raise UpdateError("The selected release lacks a verified Windows ARM64 installer.")
    name = _installer_name(update.version)
    url = f"{_ASSET_BASE}/{update.tag}/{name}"
    deadline = time.monotonic() + _DOWNLOAD_SECONDS
    checksum = io.BytesIO()
    digest = _fetch(url + ".sha256", checksum, deadline, update.checksum.size,
                    expected_size=update.checksum.size, asset=True)
    pattern = rb"([0-9a-fA-F]{64})[ \t]+\*?" + re.escape(name.encode("ascii")) + rb"\r?\n?"
    match = re.fullmatch(pattern, checksum.getvalue())
    if digest != update.checksum.digest or not match or match[1].decode("ascii").lower() != update.installer.digest:
        raise UpdateError("The installer checksum does not match the GitHub release.")

    cache_dir = Path(os.path.abspath(cache_dir))
    destination = cache_dir / name
    part = None
    try:
        _ensure_cache_directory(cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        _ensure_cache_directory(cache_dir)
        info = _path_info(destination)
        if info is not None and not stat.S_ISREG(info.st_mode):
            raise UpdateError("The installer cache path is obstructed.")
        if info is not None and info.st_size == update.installer.size:
            with destination.open("rb") as source:
                if _is_arm64_installer(source, info.st_size):
                    source.seek(0)
                    if hashlib.file_digest(source, "sha256").hexdigest() == update.installer.digest:
                        _remaining(deadline)
                        _mark_internet_download(destination, url)
                        return destination
        with tempfile.NamedTemporaryFile(mode="w+b", dir=cache_dir, prefix=".download-", suffix=".tmp",
                                         delete=False) as temporary:
            part = Path(temporary.name)
            digest = _fetch(url, temporary, deadline, update.installer.size,
                            expected_size=update.installer.size, asset=True)
            if digest != update.installer.digest:
                raise UpdateError("The downloaded installer failed the SHA-256 check.")
            temporary.flush()
            temporary.seek(0)
            if not _is_arm64_installer(temporary, update.installer.size):
                raise UpdateError("The downloaded installer is not a native Windows ARM64 executable.")
        _mark_internet_download(part, url)
        _ensure_cache_directory(cache_dir)
        _path_info(destination)
        _remaining(deadline)
        part.replace(destination)
        return destination
    except OSError:
        raise UpdateError("Could not stage the verified installer in the helper's update cache.") from None
    finally:
        if part is not None:
            try:
                part.unlink(missing_ok=True)
            except OSError:
                pass
