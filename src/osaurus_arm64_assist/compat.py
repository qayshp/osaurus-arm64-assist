"""Read-only checks that show whether this PC can run the helper.

Nothing here changes state. Each check takes plain facts, so the tests need no
Windows PC and no model. `collect()` reads the live machine.
"""
import ctypes as C
import os
from pathlib import Path
import platform
import sysconfig
import urllib.error
import urllib.request

GIB = 1024 ** 3
STATES = ("ok", "warn", "fail")
RANK = {"fail": 0, "warn": 1, "ok": 2}


def entry(name, status, detail):
    """Build one check result."""
    if status not in STATES:
        raise ValueError(f"Unknown check status: {status}")
    return {"name": name, "status": status, "detail": detail}


def size(value):
    """Format a byte count for a short doctor line."""
    if type(value) is not int or value < 0:
        return "unknown"
    if value >= GIB:
        return f"{value / GIB:.1f} GiB"
    return f"{value / 1024 ** 2:.0f} MiB"


def platform_check(os_name, machine, platform_tag):
    """The DSP runtime needs native ARM64 CPython on Windows."""
    if os_name != "nt":
        return entry("Windows on ARM64", "fail", "This helper runs only on Windows 11 on ARM64.")
    if (machine or "").lower() not in ("arm64", "aarch64"):
        return entry("Windows on ARM64", "fail", f"This PC reports {machine or 'no machine type'}; a Snapdragon X PC is required.")
    if "arm64" not in (platform_tag or "").lower():
        return entry("ARM64 Python", "fail", "Use ARM64 CPython; x64 Python under emulation cannot load the runtime.")
    return entry("Windows on ARM64", "ok", f"{platform_tag}; native ARM64 Python.")


def memory_check(total, available):
    """Compare total and free physical memory with the usual model sizes."""
    if type(total) is not int or total <= 0:
        return entry("Memory", "warn", "Total physical memory is unknown; this check needs Windows.")
    if total < 8 * GIB:
        return entry("Memory", "fail", f"{size(total)} total. Use a PC with 8 GiB or more.")
    if type(available) is int and available < 2 * GIB:
        return entry("Memory", "warn", f"Only {size(available)} free of {size(total)}. Unload the model or close an app before a load.")
    if total < 16 * GIB:
        return entry("Memory", "warn", f"{size(total)} total. Use 16 GiB or more for a 4B model on the NPU.")
    return entry("Memory", "ok", f"{size(available)} free of {size(total)}.")


def runtime_check(report):
    """Read the result of native.verify_runtime()."""
    if not isinstance(report, dict) or not isinstance(report.get("files"), list):
        return entry("Runtime files", "warn", "Runtime was not inspected.")
    missing = [item["file"] for item in report["files"] if not item.get("exists")]
    changed = [item["file"] for item in report["files"] if item.get("exists") and not item.get("sha256_matches")]
    extras = report.get("unexpected_native_files") or []
    if missing:
        return entry("Runtime files", "fail", f"{len(missing)} file(s) missing, starting with {missing[0]}. Reinstall the pinned runtime.")
    if changed:
        return entry("Runtime files", "fail", f"{changed[0]} does not match the pinned hash. Reinstall the pinned runtime.")
    if extras:
        return entry("Runtime files", "fail", f"Unexpected native file {extras[0]}. Remove extra native files.")
    if not report.get("verified"):
        return entry("Runtime files", "fail", "Runtime integrity could not be verified. Reinstall the pinned runtime.")
    return entry("Runtime files", "ok", f"{len(report['files'])} files match the pinned runtime.")


def model_check(profiles):
    """Every configured GGUF must still exist at its registered path."""
    models = [value for value in profiles if isinstance(value, dict)] if isinstance(profiles, list) else []
    if not models:
        return entry("Model files", "warn", "No model profile. Add one with models add.")
    missing = [value.get("id", "?") for value in models if not Path(str(value.get("path", ""))).is_file()]
    if missing:
        return entry("Model files", "fail", f"{len(missing)} model file(s) missing, starting with {missing[0]}. Register the current Osaurus path.")
    return entry("Model files", "ok", f"{len(models)} configured file(s) present.")


def endpoint_check(reachable, port):
    """The helper server can be stopped on purpose, so this is only a warning."""
    if reachable:
        return entry("Helper server", "ok", f"Answering on 127.0.0.1:{port}.")
    return entry("Helper server", "warn", f"No answer on 127.0.0.1:{port}. The helper is stopped, or it is not installed yet.")


def catalog_present(runtime):
    """Read the signed DSP catalog state from the runtime report, or None."""
    files = runtime.get("files") if isinstance(runtime, dict) else None
    for item in files or []:
        if isinstance(item, dict) and str(item.get("file", "")).lower().endswith(".cat"):
            return item.get("exists") is True
    return None


def driver_check(signed_catalog):
    """A signed catalog is a hint only; execution needs a model test."""
    if signed_catalog is True:
        return entry("NPU driver", "ok", "Signed DSP catalog present. Only a model test proves NPU execution.")
    if signed_catalog is False:
        return entry("NPU driver", "warn", "No signed DSP catalog. NPU modes need the vendor DSP package.")
    return entry("NPU driver", "warn", "DSP package state is unknown. Run scripts/Doctor.ps1 for driver inventory.")


class _MemoryStatus(C.Structure):
    _fields_ = [("length", C.c_ulong), ("load", C.c_ulong)] + [(name, C.c_ulonglong) for name in
        ("total_phys", "avail_phys", "total_page", "avail_page", "total_virtual", "avail_virtual", "avail_extended")]


def physical_memory():
    """Return total and available physical bytes on Windows, or None."""
    if os.name != "nt":
        return None
    try:
        value = _MemoryStatus(); value.length = C.sizeof(value)
        if not C.windll.kernel32.GlobalMemoryStatusEx(C.byref(value)):
            return None
    except (AttributeError, OSError, ValueError):
        return None
    return {"total_physical_bytes": int(value.total_phys), "available_physical_bytes": int(value.avail_phys)}


def probe_endpoint(port, timeout=1.0):
    """Return True when the local companion or Osaurus answers. Never raise."""
    try:
        request = urllib.request.Request(f"http://127.0.0.1:{int(port)}/health")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=timeout) as response:
            return 200 <= response.status < 500
    except (urllib.error.URLError, OSError, ValueError):
        return False


def collect(config, runtime=None, reachable=None, memory=None):
    """Build the full check list from injected and live facts."""
    memory = physical_memory() if memory is None else memory
    memory = memory if isinstance(memory, dict) else {}
    port = config.get("port", 8082)
    if reachable is None:
        reachable = probe_endpoint(port)
    return [
        platform_check(os.name, platform.machine(), sysconfig.get_platform()),
        memory_check(memory.get("total_physical_bytes"), memory.get("available_physical_bytes")),
        runtime_check(runtime),
        model_check(config.get("models", [])),
        endpoint_check(reachable, port),
        driver_check(catalog_present(runtime)),
    ]


def first_action(checks):
    """Name the one thing to fix first, or state that nothing blocks a test."""
    ranked = sorted(checks, key=lambda value: RANK.get(value.get("status"), 3))
    if not ranked or ranked[0].get("status") == "ok":
        return "No blocking problem found. Run a model self-test to prove execution."
    first = ranked[0]
    return f"Fix first: {first['name']} — {first['detail']}"


def failed(checks):
    """True when any check must be fixed before a model test."""
    return any(value.get("status") == "fail" for value in checks)


def table(checks):
    """Render the checks as short aligned lines."""
    rows = [(value.get("status", "warn").upper(), value.get("name", ""), value.get("detail", "")) for value in checks]
    width = max([len(name) for _, name, _ in rows] or [0])
    return "\n".join(f"{status:<4}  {name:<{width}}  {detail}" for status, name, detail in rows)
