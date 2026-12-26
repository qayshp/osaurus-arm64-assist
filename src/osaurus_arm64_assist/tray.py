"""Optional, in-process notification-area UI for the Windows watcher."""

import ctypes as C
import os
import threading
import uuid

from . import __version__
from .tray_icons import ARTWORK, icon_resource


UINT, BOOL, HANDLE = C.c_uint32, C.c_int32, C.c_void_p
WPARAM, LPARAM = C.c_size_t, C.c_ssize_t
WNDPROC = getattr(C, "WINFUNCTYPE", C.CFUNCTYPE)(LPARAM, HANDLE, UINT, WPARAM, LPARAM)

WM_CLOSE, WM_CONTEXTMENU, WM_RBUTTONUP, WM_LBUTTONUP = 0x10, 0x7B, 0x205, 0x202
TRAY_EVENT, UPDATE_ICON = 0x8001, 0x8002  # WM_APP messages private to our window.
NIN_SELECT, NIN_KEYSELECT = 0x400, 0x401
NIM_ADD, NIM_MODIFY, NIM_DELETE, NIM_SETFOCUS, NIM_SETVERSION = range(5)
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_GUID, NIF_SHOWTIP = 1, 2, 4, 0x20, 0x80
MF_GRAYED, MF_CHECKED, MF_POPUP, MF_SEPARATOR = 1, 8, 0x10, 0x800
TPM_RIGHTBUTTON, TPM_RETURNCMD = 2, 0x100
TOGGLE_EXPERIMENTS, QUIT_HELPER, CHECK_UPDATE, INSTALL_UPDATE, TOGGLE_PREVIEW = 1, 2, 3, 4, 5
UNLOAD_MODEL = 6
DEFAULT_ICON_ID = uuid.UUID("16ac5eb7-a16c-4673-a8c3-d9cc09ff5aad")

# Stock Windows icons serve as a fallback if custom artwork fails to load.
STATES = {
    "waiting": ("Waiting for Osaurus", "egg", 32512),
    "starting": ("Starting", "egg", 32512),
    "stopping": ("Stopping", "egg", 32512),
    "ready": ("Ready", "hatchling", 32516),
    "model_loaded": ("Ready — model loaded", "hatchling", 32516),
    "error": ("Needs attention", "attention", 32515),
}

UPDATE_STATUS = {
    "checking": "Checking for updates…",
    "current": "No newer release found",
    "check_failed": "Update check failed",
    "downloading": "Preparing verified update…",
    "download_failed": "Update download failed",
    "launching": "Opening verified setup…",
    "setup_opened": "Update setup opened",
    "launch_failed": "Update setup could not start",
    "preview_waiting": "Preview ready. Waiting for the helper to be idle.",
    "preview_install_failed": "Preview setup failed. See preview-setup.log.",
    "preview_manual": "Open the installer to update dependencies.",
}
UPDATE_BUSY = {"checking", "downloading", "launching"}
UNLOAD_NOTICES = {
    "unloaded": "Model unloaded",
    "busy": "Unload skipped — model was busy",
    "failed": "Unload failed — see the helper log",
    "not_loaded": None,
}


def format_bytes(value):
    """Format a byte count for a short menu row, or return None."""
    if type(value) is not int or value < 0:
        return None
    if value >= 1024 ** 3:
        return f"{value / 1024 ** 3:.1f} GiB"
    return f"{value / 1024 ** 2:.0f} MiB"


def low_memory(memory, floor_bytes):
    """True when free physical memory is below the configured floor."""
    if not isinstance(memory, dict) or type(floor_bytes) is not int or floor_bytes <= 0:
        return False
    available = memory.get("available_physical_bytes")
    return type(available) is int and available < floor_bytes


class _Point(C.Structure):
    _fields_ = [("x", C.c_int32), ("y", C.c_int32)]


class _Message(C.Structure):
    _fields_ = [("hwnd", HANDLE), ("message", UINT), ("wParam", WPARAM), ("lParam", LPARAM),
                ("time", UINT), ("pt", _Point), ("lPrivate", UINT)]


class _WindowClass(C.Structure):
    _fields_ = [("style", UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", C.c_int), ("cbWndExtra", C.c_int),
                ("hInstance", HANDLE), ("hIcon", HANDLE), ("hCursor", HANDLE), ("hbrBackground", HANDLE),
                ("lpszMenuName", C.c_wchar_p), ("lpszClassName", C.c_wchar_p)]


class _Guid(C.Structure):
    _fields_ = [("data1", UINT), ("data2", C.c_uint16), ("data3", C.c_uint16), ("data4", C.c_ubyte * 8)]


class _NotifyIconData(C.Structure):
    _fields_ = [("cbSize", UINT), ("hWnd", HANDLE), ("uID", UINT), ("uFlags", UINT),
                ("uCallbackMessage", UINT), ("hIcon", HANDLE), ("szTip", C.c_wchar * 128),
                ("dwState", UINT), ("dwStateMask", UINT), ("szInfo", C.c_wchar * 256),
                ("uVersion", UINT), ("szInfoTitle", C.c_wchar * 64), ("dwInfoFlags", UINT),
                ("guidItem", _Guid), ("hBalloonIcon", HANDLE)]


class _WindowsApi:
    def __init__(self):
        user = C.WinDLL("user32", use_last_error=True)
        kernel = C.WinDLL("kernel32", use_last_error=True)
        shell = C.WinDLL("shell32", use_last_error=True)
        word = C.c_wchar_p
        for library, name, result, args in (
            (kernel, "GetModuleHandleW", HANDLE, [word]),
            (user, "RegisterClassW", C.c_uint16, [C.POINTER(_WindowClass)]),
            (user, "UnregisterClassW", BOOL, [word, HANDLE]),
            (user, "RegisterWindowMessageW", UINT, [word]),
            (user, "CreateWindowExW", HANDLE, [UINT, word, word, UINT, C.c_int, C.c_int, C.c_int, C.c_int,
                                              HANDLE, HANDLE, HANDLE, C.c_void_p]),
            (user, "DestroyWindow", BOOL, [HANDLE]),
            (user, "DefWindowProcW", LPARAM, [HANDLE, UINT, WPARAM, LPARAM]),
            (user, "PostMessageW", BOOL, [HANDLE, UINT, WPARAM, LPARAM]),
            (user, "PostQuitMessage", None, [C.c_int]),
            (user, "GetMessageW", BOOL, [C.POINTER(_Message), HANDLE, UINT, UINT]),
            (user, "TranslateMessage", BOOL, [C.POINTER(_Message)]),
            (user, "DispatchMessageW", LPARAM, [C.POINTER(_Message)]),
            (user, "LoadIconW", HANDLE, [HANDLE, C.c_void_p]),
            (user, "CreateIconFromResourceEx", HANDLE, [C.c_void_p, UINT, BOOL, UINT, C.c_int, C.c_int, UINT]),
            (user, "DestroyIcon", BOOL, [HANDLE]),
            (user, "GetCursorPos", BOOL, [C.POINTER(_Point)]),
            (user, "CreatePopupMenu", HANDLE, []),
            (user, "AppendMenuW", BOOL, [HANDLE, UINT, WPARAM, word]),
            (user, "SetForegroundWindow", BOOL, [HANDLE]),
            (user, "TrackPopupMenu", BOOL, [HANDLE, UINT, C.c_int, C.c_int, C.c_int, HANDLE, C.c_void_p]),
            (user, "EndMenu", BOOL, []),
            (user, "DestroyMenu", BOOL, [HANDLE]),
            (shell, "Shell_NotifyIconW", BOOL, [UINT, C.POINTER(_NotifyIconData)]),
        ):
            function = getattr(library, name)
            function.restype, function.argtypes = result, args
            setattr(self, name, function)


class TrayIndicator:
    """Run the window's message pump in a thread, without a separate process.

    Status values are the keys of STATES. The caller owns policy and applies
    queued changes on its own thread. Explorer may place the icon in overflow.
    """

    def __init__(self, *, icon_id=None, build_number=None):
        self._guid = _Guid.from_buffer_copy(uuid.UUID(str(icon_id or DEFAULT_ICON_ID)).bytes_le)
        self._build_number = build_number
        self._lock = threading.Lock()
        self._status, self._advanced = "waiting", False
        self._loaded_model = None
        self._last_reply = None
        self._memory = self._worker = None
        self._memory_floor_bytes = None
        self._low_memory = self._busy = False
        self._unload_notice = None
        self._closed = self._toggle_requested = self._quit_requested = False
        self._unload_requested = self._unload_pending = False
        self._update_state, self._update_version, self._update_request = "idle", None, None
        self._preview = self._preview_toggle = False
        self._window = self._api = None
        self._icons = {}
        self._registered = self._version4 = False
        self._menu_open = False
        self._thread = None
        if os.name == "nt":
            self._thread = threading.Thread(target=self._run, name="NPU Hybrid tray", daemon=True)
            self._thread.start()

    @property
    def registered(self):
        """Whether Explorer accepted the icon, independent of overflow placement."""
        with self._lock:
            return self._registered

    def update(self, status: str, *, advanced: bool, last_reply=None, loaded_model=None,
               memory=None, worker=None, memory_floor_bytes=None, busy=False):
        with self._lock:
            self._memory_floor_bytes = memory_floor_bytes if type(memory_floor_bytes) is int and memory_floor_bytes > 0 else None
            low = low_memory(memory, self._memory_floor_bytes)
            changed = (status, advanced, low) != (self._status, self._advanced, self._low_memory)
            worker = worker if isinstance(worker, dict) else None
            if (status != self._status or loaded_model != self._loaded_model
                    or (worker or {}).get("pid") != (self._worker or {}).get("pid")):
                self._unload_notice = None
            self._status, self._advanced = status, advanced
            self._low_memory, self._busy = low, busy is True
            self._loaded_model = loaded_model
            self._last_reply = last_reply
            self._memory = memory if isinstance(memory, dict) else None
            self._worker = worker
            if status != "model_loaded":
                self._unload_pending = False
            if not self._closed and self._window and (changed or not self._registered):
                self._api.PostMessageW(self._window, UPDATE_ICON, 0, 0)

    def take_unload_request(self) -> bool:
        with self._lock:
            requested = self._unload_requested
            self._unload_requested = False
            return requested

    def finish_unload(self, result=None):
        """Clear the pending label and show the last unload result in the menu."""
        with self._lock:
            self._unload_pending = False
            notice = None if result is None else UNLOAD_NOTICES.get(result, UNLOAD_NOTICES["failed"])
            changed = notice != self._unload_notice
            self._unload_notice = notice
            if not self._closed and self._window and changed:
                self._api.PostMessageW(self._window, UPDATE_ICON, 0, 0)

    def take_toggle_request(self) -> bool:
        with self._lock:
            requested = self._toggle_requested
            self._toggle_requested = False
            return requested

    def take_quit_request(self) -> bool:
        with self._lock:
            requested = self._quit_requested
            self._quit_requested = False
            return requested

    def take_preview_toggle(self) -> bool:
        with self._lock:
            requested = self._preview_toggle
            self._preview_toggle = False
            return requested

    def update_preview(self, enabled):
        with self._lock:
            changed = enabled != self._preview
            self._preview = enabled
            if not self._closed and self._window and changed:
                self._api.PostMessageW(self._window, UPDATE_ICON, 0, 0)

    def update_release(self, state, version):
        with self._lock:
            changed = (state, version) != (self._update_state, self._update_version)
            self._update_state, self._update_version = state, version
            if not self._closed and self._window and changed:
                self._api.PostMessageW(self._window, UPDATE_ICON, 0, 0)

    def take_update_request(self):
        with self._lock:
            request = self._update_request
            self._update_request = None
            return request

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if self._window:
                self._api.PostMessageW(self._window, WM_CLOSE, 0, 0)
        if self._thread:
            self._thread.join(timeout=1)

    def _icon_data(self, hwnd):
        data = _NotifyIconData()
        data.cbSize, data.hWnd, data.uID = C.sizeof(data), hwnd, 1
        data.uFlags, data.guidItem = NIF_GUID, self._guid
        return data

    def _publish(self, hwnd):
        with self._lock:
            label, shape, fallback = STATES.get(self._status, STATES["error"])
            registered = self._registered
            update_state, update_version, preview = self._update_state, self._update_version, self._preview
        data = self._icon_data(hwnd)
        data.uFlags |= NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_SHOWTIP
        data.uCallbackMessage = TRAY_EVENT
        data.hIcon = self._icons.get(shape) or self._api.LoadIconW(None, fallback)
        tip = f"NPU Hybrid — {label}"
        if preview:
            tip += " · Main preview"
        elif update_version and update_state not in UPDATE_BUSY:
            tip += f" · Update {update_version} available"
        data.szTip = tip
        with self._lock:
            if self._low_memory:
                data.szTip += " · low memory"
        notify = self._api.Shell_NotifyIconW
        if registered and notify(NIM_MODIFY, C.byref(data)):
            return
        added = bool(notify(NIM_ADD, C.byref(data)))
        data.uVersion = 4  # NOTIFYICON_VERSION_4
        self._version4 = added and bool(notify(NIM_SETVERSION, C.byref(data)))
        with self._lock:
            self._registered = added

    def _menu(self, hwnd, anchor):
        if self._menu_open:
            return
        with self._lock:
            label = STATES.get(self._status, STATES["error"])[0]
            if self._status == "model_loaded" and self._loaded_model:
                label = "Loaded · " + self._loaded_model.replace("&", "&&")
            elif self._status == "ready":
                label = "Ready · no model loaded"
            advanced = self._advanced
            last_reply = self._last_reply
            memory, worker = self._memory, self._worker
            model_loaded = self._status == "model_loaded"
            unload_pending = self._unload_pending
            unload_notice = self._unload_notice
            low, busy = self._low_memory, self._busy
            update_state, update_version, preview = self._update_state, self._update_version, self._preview
        api = self._api
        menu = api.CreatePopupMenu()
        if not menu:
            return
        submenu = None
        self._menu_open = True
        try:
            submenu = api.CreatePopupMenu()
            if not submenu:
                return
            api.AppendMenuW(menu, MF_GRAYED, 0, f"NPU Hybrid — {label}")
            if last_reply:
                api.AppendMenuW(menu, MF_GRAYED, 0, "Last reply — " + last_reply.replace("&", "&&"))
            if model_loaded and worker:
                used = format_bytes(worker.get("working_set_bytes"))
                if used:
                    api.AppendMenuW(menu, MF_GRAYED, 0, f"Model memory — {used}")
            free = format_bytes(memory.get("available_physical_bytes")) if memory else None
            if low and free:
                api.AppendMenuW(menu, MF_GRAYED, 0, f"Low memory — free {free}")
            if busy:
                api.AppendMenuW(menu, MF_GRAYED, 0, "Busy — a reply is running")
            if free:
                api.AppendMenuW(menu, MF_GRAYED, 0, f"Free RAM — {free}")
            if model_loaded:
                if unload_pending:
                    api.AppendMenuW(menu, MF_GRAYED, 0, "Unloading model…")
                else:
                    api.AppendMenuW(menu, 0, UNLOAD_MODEL, "Unload model")
            if unload_notice:
                api.AppendMenuW(menu, MF_GRAYED, 0, unload_notice)
            api.AppendMenuW(submenu, MF_CHECKED if advanced else 0, TOGGLE_EXPERIMENTS,
                            "Show experimental models")
            api.AppendMenuW(submenu, MF_CHECKED if preview else 0, TOGGLE_PREVIEW, "Follow main previews")
            if not api.AppendMenuW(menu, MF_POPUP, submenu, "Advanced"):
                return
            submenu = None  # The parent menu now owns it.
            api.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            version_label = f"Version {__version__.replace('&', '&&')}"
            if self._build_number is not None:
                version_label += f" · Build {self._build_number}"
            api.AppendMenuW(menu, MF_GRAYED, 0, version_label)
            update_label = UPDATE_STATUS.get(update_state)
            if preview and update_state == "current":
                update_label = "Main preview is up to date"
            if update_label:
                api.AppendMenuW(menu, MF_GRAYED, 0, update_label)
            if update_state not in UPDATE_BUSY:
                if update_version and not preview:
                    api.AppendMenuW(menu, 0, INSTALL_UPDATE, f"Install update {update_version}")
                api.AppendMenuW(menu, 0, CHECK_UPDATE, "Check for updates")
            api.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            api.AppendMenuW(menu, 0, QUIT_HELPER, "Quit Helper")
            position = _Point()
            if anchor is None or anchor == (-1, -1):
                if not api.GetCursorPos(C.byref(position)):
                    return
            else:
                position.x, position.y = anchor
            api.SetForegroundWindow(hwnd)
            action = api.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD,
                                        position.x, position.y, 0, hwnd, None)
            api.PostMessageW(hwnd, 0, 0, 0)  # Dismiss cleanly on subsequent clicks.
            api.Shell_NotifyIconW(NIM_SETFOCUS, C.byref(self._icon_data(hwnd)))
            with self._lock:
                if self._closed:
                    return
                if action == TOGGLE_EXPERIMENTS:
                    self._toggle_requested = True
                elif action == TOGGLE_PREVIEW:
                    self._preview_toggle = True
                elif action == UNLOAD_MODEL:
                    self._unload_requested = True
                    self._unload_pending = True
                    self._unload_notice = None
                elif action == QUIT_HELPER:
                    self._quit_requested = True
                elif action == CHECK_UPDATE and update_state not in UPDATE_BUSY:
                    self._update_request = ("check", None)
                elif action == INSTALL_UPDATE and update_version and not preview and update_state not in UPDATE_BUSY:
                    self._update_request = ("install", update_version)
        finally:
            self._menu_open = False
            if submenu:
                api.DestroyMenu(submenu)
            api.DestroyMenu(menu)

    def _run(self):
        hwnd = registered_class = None
        try:
            api = self._api = _WindowsApi()
            for shape in ARTWORK:
                resource = icon_resource(shape)
                icon = api.CreateIconFromResourceEx(C.create_string_buffer(resource), len(resource),
                                                    1, 0x00030000, 0, 0, 0)
                if icon:
                    self._icons[shape] = icon
            taskbar_created = api.RegisterWindowMessageW("TaskbarCreated")
            instance = api.GetModuleHandleW(None)
            class_name = f"OsaurusArm64Assist.Tray.{uuid.uuid4()}"

            @WNDPROC
            def dispatch(window, message, wparam, lparam):
                if message == WM_CLOSE:
                    if self._menu_open:
                        api.EndMenu()
                    api.PostQuitMessage(0)
                elif taskbar_created and message == taskbar_created:
                    with self._lock:
                        self._registered = False
                    self._publish(window)
                elif message == UPDATE_ICON:
                    self._publish(window)
                elif message == TRAY_EVENT:
                    event = lparam & 0xffff
                    if self._version4:
                        if (lparam >> 16) & 0xffff == 1 and event in (WM_CONTEXTMENU, NIN_SELECT, NIN_KEYSELECT):
                            self._menu(window, (C.c_int16(wparam).value, C.c_int16(wparam >> 16).value))
                    elif wparam == 1 and event in (WM_RBUTTONUP, WM_LBUTTONUP):
                        self._menu(window, None)
                else:
                    return api.DefWindowProcW(window, message, wparam, lparam)
                return 0

            window_class = _WindowClass(lpfnWndProc=dispatch, hInstance=instance, lpszClassName=class_name)
            registered_class = api.RegisterClassW(C.byref(window_class))
            if not registered_class:
                return
            # A hidden top-level window can receive the TaskbarCreated broadcast.
            hwnd = api.CreateWindowExW(0, class_name, "NPU Hybrid", 0, 0, 0, 0, 0, None, None, instance, None)
            if not hwnd:
                return
            with self._lock:
                if self._closed:
                    return
                self._window = hwnd
            self._publish(hwnd)
            message = _Message()
            while api.GetMessageW(C.byref(message), None, 0, 0) > 0:
                api.TranslateMessage(C.byref(message))
                api.DispatchMessageW(C.byref(message))
        except (AttributeError, OSError, ValueError):
            # Explorer/UI availability is independent of provider readiness.
            return
        finally:
            with self._lock:
                self._window = None
                self._registered = False
            if hwnd:
                api.Shell_NotifyIconW(NIM_DELETE, C.byref(self._icon_data(hwnd)))
                api.DestroyWindow(hwnd)
            if registered_class:
                api.UnregisterClassW(class_name, instance)
            for icon in self._icons.values():
                api.DestroyIcon(icon)
            self._icons.clear()
