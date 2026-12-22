"""Explicit, title-free OS metadata adapter boundary."""
import os
import re
import subprocess
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol


@dataclass(frozen=True)
class PermissionStatus:
    label: str
    state: str
    detail: str
    required: bool = False


@dataclass(frozen=True)
class ActivitySnapshot:
    application_id: str
    category: str
    idle_seconds: int
    captured_at: float


class DesktopAdapter(Protocol):
    platform_label: str

    def permission_status(self) -> PermissionStatus: ...

    def capture_snapshot(self) -> ActivitySnapshot | None: ...


_CATEGORIES = {
    "DEVELOPMENT": {"code", "code-insiders", "vscode", "pycharm", "idea", "xcode", "terminal", "iterm2", "wezterm"},
    "DOCUMENTATION": {"word", "pages", "writer", "preview", "acrobat", "docs"},
    "COMMUNICATION": {"slack", "teams", "zoom", "outlook", "mail", "discord", "messages"},
    "DESIGN": {"figma", "photoshop", "illustrator", "sketch", "blender", "canva"},
    "PRODUCTIVITY": {"excel", "numbers", "notion", "sheets", "powerpoint", "keynote"},
}


def safe_application_id(value):
    """Return only an executable or bundle identifier; never accept a title or path."""
    basename = str(value).replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not basename or len(basename) > 80 or not re.fullmatch(r"[A-Za-z0-9._+-]+", basename):
        raise ValueError("Application identifier is not a safe executable or bundle name.")
    return basename


def categorize_application(application_id):
    normalized = application_id.lower()
    stem = normalized.rsplit(".", 1)[0] if normalized.endswith(".exe") else normalized
    for category, known in _CATEGORIES.items():
        if stem in known or any(stem.endswith("." + app) for app in known):
            return category
    return "OTHER"


def build_activity_event(snapshot, session_id, duration_seconds, event_id=None):
    if not 1 <= duration_seconds <= 86400:
        raise ValueError("Activity interval must be between one second and one day.")
    event = {
        "event_id": str(uuid.UUID(str(event_id))) if event_id else str(uuid.uuid4()),
        "session_id": str(uuid.UUID(str(session_id))),
        "duration_seconds": duration_seconds,
        "occurred_at": datetime.fromtimestamp(snapshot.captured_at, timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    if snapshot.idle_seconds >= 300:
        event["event_type"] = "IDLE"
    else:
        event.update({
            "event_type": "APP_USAGE",
            "application_id": safe_application_id(snapshot.application_id),
            "category": snapshot.category,
        })
    return event


class BaseDesktopAdapter:
    platform_label = "Other desktop"

    def permission_status(self):
        return PermissionStatus(
            label="Activity access",
            state="Not required",
            detail="Application identifiers and idle durations are sampled only after you opt in during an active work session. Window titles and input contents are never collected.",
            required=False,
        )

    def capture_snapshot(self):
        return None


class MacOSAdapter(BaseDesktopAdapter):
    platform_label = "macOS"

    def permission_status(self):
        return PermissionStatus("OS access", "Checked when enabled", "macOS may require Accessibility permission to read the frontmost app identifier. Window titles are never requested.", True)

    def capture_snapshot(self):
        try:
            app = subprocess.run(
                ["osascript", "-e", 'tell application "System Events" to get bundle identifier of first application process whose frontmost is true'],
                capture_output=True, text=True, timeout=2, check=True,
            ).stdout.strip()
            from ctypes import CDLL, c_double, c_uint32
            graphics = CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            idle_function = graphics.CGEventSourceSecondsSinceLastEventType
            idle_function.argtypes = [c_uint32, c_uint32]
            idle_function.restype = c_double
            idle_seconds = max(0, int(idle_function(0, 0xFFFFFFFF)))
            app_id = safe_application_id(app)
            return ActivitySnapshot(app_id, categorize_application(app_id), idle_seconds, time.time())
        except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
            return None


class WindowsAdapter(BaseDesktopAdapter):
    platform_label = "Windows"

    def capture_snapshot(self):
        if os.name != "nt":
            return None
        try:
            import ctypes
            from ctypes import wintypes

            user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
            user32.GetForegroundWindow.restype = wintypes.HWND
            user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
            kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            window = user32.GetForegroundWindow()
            process_id = wintypes.DWORD()
            user32.GetWindowThreadProcessId(window, ctypes.byref(process_id))
            handle = kernel32.OpenProcess(0x1000, False, process_id.value)
            if not handle:
                return None
            try:
                path_buffer = ctypes.create_unicode_buffer(1024)
                length = wintypes.DWORD(len(path_buffer))
                if not kernel32.QueryFullProcessImageNameW(handle, 0, path_buffer, ctypes.byref(length)):
                    return None
                app_id = safe_application_id(path_buffer.value)
            finally:
                kernel32.CloseHandle(handle)

            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

            last_input = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
            if not user32.GetLastInputInfo(ctypes.byref(last_input)):
                return None
            idle_ms = (kernel32.GetTickCount() - last_input.dwTime) & 0xFFFFFFFF
            return ActivitySnapshot(app_id, categorize_application(app_id), idle_ms // 1000, time.time())
        except (AttributeError, OSError, ValueError):
            return None


class LinuxAdapter(BaseDesktopAdapter):
    platform_label = "Linux"

    def permission_status(self):
        wayland = bool(os.environ.get("WAYLAND_DISPLAY"))
        detail = "Wayland desktop metadata is unavailable through this adapter." if wayland else "X11 tools must be installed; window titles are never queried."
        return PermissionStatus("Desktop access", "Unavailable on Wayland" if wayland else "Checked when enabled", detail, wayland)

    def capture_snapshot(self):
        if os.environ.get("WAYLAND_DISPLAY") or not os.environ.get("DISPLAY"):
            return None
        try:
            window = subprocess.run(["xdotool", "getactivewindow"], capture_output=True, text=True, timeout=2, check=True).stdout.strip()
            pid = subprocess.run(["xdotool", "getwindowpid", window], capture_output=True, text=True, timeout=2, check=True).stdout.strip()
            app_id = safe_application_id(os.readlink(f"/proc/{int(pid)}/exe"))
            idle_ms = int(subprocess.run(["xprintidle"], capture_output=True, text=True, timeout=2, check=True).stdout.strip())
            return ActivitySnapshot(app_id, categorize_application(app_id), idle_ms // 1000, time.time())
        except (OSError, subprocess.SubprocessError, ValueError):
            return None


class OtherDesktopAdapter(BaseDesktopAdapter):
    platform_label = "Other desktop"


def create_adapter(system_name=None):
    if system_name is None:
        import sys
        system_name = sys.platform
    if system_name == "darwin":
        return MacOSAdapter()
    if system_name in {"win32", "cygwin"}:
        return WindowsAdapter()
    if system_name.startswith("linux"):
        return LinuxAdapter()
    return OtherDesktopAdapter()
