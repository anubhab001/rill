"""Desktop notifications for every tool: A toast in the Windows notification area, a desktop notification on Linux (and one on macOS).

A tool keeps a Config (read from its settings file with Config.from_dict) and calls notify() when something happens:

    notify.notify(cfg, "job_done", "Printing finished", "3 files")

Nothing is shown unless the settings allow it: The default mode is "off". Each event has a mode of its own ("off", "failures" or "on"; a failure event is one that went wrong), a quiet hours window keeps every notification back, and no sound is played unless asked for. The text of a message is shown only when the settings allow it (show_text); otherwise a plain title stands in. An item marked hidden or private never produces a notification. A notification never raises: A missing helper program only means that nothing is shown.

The sender is replaceable (set_backend), so a test shows nothing on the screen. One copy of this file lives in each tool's package (a test keeps them alike); it holds no name of any tool.
"""

from __future__ import annotations

import datetime as _dt
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Callable

MODES = ("off", "failures", "on")


@dataclass
class Config:
    """What is allowed: `mode` for every event without a mode of its own, `events` (event name to mode), quiet hours (start and end as "HH:MM", both empty for none; a window may pass midnight), sound and whether the text of a message may be shown."""

    mode: str = "off"
    events: dict[str, str] = field(default_factory=dict)
    quiet_start: str = ""
    quiet_end: str = ""
    sound: bool = False
    show_text: bool = False
    app_name: str = ""

    @classmethod
    def from_dict(cls, data: dict | None, app_name: str = "") -> "Config":
        """A Config from a settings mapping; a value that is not valid keeps the safe default (off)."""
        data = data if isinstance(data, dict) else {}
        mode = data.get("mode")
        events = data.get("events") if isinstance(data.get("events"), dict) else {}
        return cls(
            mode=mode if mode in MODES else "off",
            events={str(k): v for k, v in events.items() if v in MODES},
            quiet_start=_clock(data.get("quiet_start")),
            quiet_end=_clock(data.get("quiet_end")),
            sound=data.get("sound") is True,
            show_text=data.get("show_text") is True,
            app_name=app_name,
        )

    def mode_of(self, event: str) -> str:
        return self.events.get(event, self.mode)


def _clock(value) -> str:
    """"HH:MM" if the value is one, else an empty string."""
    try:
        h, m = str(value).split(":")
        if 0 <= int(h) < 24 and 0 <= int(m) < 60:
            return f"{int(h):02d}:{int(m):02d}"
    except ValueError:
        pass
    return ""


def in_quiet_hours(cfg: Config, now: _dt.datetime | None = None) -> bool:
    """True when `now` is inside the quiet window (a window that passes midnight, 22:00 to 07:00, is handled)."""
    if not cfg.quiet_start or not cfg.quiet_end or cfg.quiet_start == cfg.quiet_end:
        return False
    now = now or _dt.datetime.now()
    here = f"{now.hour:02d}:{now.minute:02d}"
    if cfg.quiet_start < cfg.quiet_end:
        return cfg.quiet_start <= here < cfg.quiet_end
    return here >= cfg.quiet_start or here < cfg.quiet_end


def allowed(cfg: Config, event: str, failure: bool = False, private: bool = False, now: _dt.datetime | None = None) -> bool:
    """Whether a notification for `event` may be shown now."""
    if private:
        return False
    mode = cfg.mode_of(event)
    if mode == "off" or (mode == "failures" and not failure):
        return False
    return not in_quiet_hours(cfg, now)


# ---- the senders ----

Backend = Callable[[str, str, bool, str], None]


def _xml(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&apos;")


def _send_windows(title: str, body: str, sound: bool, app: str) -> None:
    # A toast through the system's own PowerShell (no module to install); the command runs hidden and is not waited for.
    audio = "" if sound else "<audio silent=\"true\"/>"
    xml = f"<toast><visual><binding template=\"ToastGeneric\"><text>{_xml(title)}</text><text>{_xml(body)}</text></binding></visual>{audio}</toast>"
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null;"
        "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
        f"$x.LoadXml('{xml.replace(chr(39), chr(39) * 2)}');"
        f"$n = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{(app or 'Notification').replace(chr(39), '')}');"
        "$n.Show([Windows.UI.Notifications.ToastNotification]::new($x))"
    )
    subprocess.Popen(
        ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", script],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _send_linux(title: str, body: str, sound: bool, app: str) -> None:
    tool = shutil.which("notify-send")
    if tool is None:
        return
    cmd = [tool]
    if app:
        cmd += ["-a", app]
    if not sound:
        cmd += ["-h", "boolean:suppress-sound:true"]
    subprocess.Popen(cmd + ["--", title, body], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _send_mac(title: str, body: str, sound: bool, app: str) -> None:
    def quote(s: str) -> str:
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'

    script = f"display notification {quote(body)} with title {quote(title)}" + (' sound name "default"' if sound else "")
    subprocess.Popen(["osascript", "-e", script], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _system_backend() -> Backend:
    if sys.platform.startswith("win"):
        return _send_windows
    if sys.platform == "darwin":
        return _send_mac
    return _send_linux


_backend: list[Backend | None] = [None]


def set_backend(send: Backend | None) -> None:
    """Replace the sender (a test passes a recorder); None returns to the system's own."""
    _backend[0] = send


def notify(cfg: Config, event: str, title: str, body: str = "", *, failure: bool = False, private: bool = False,
           now: _dt.datetime | None = None, plain_title: str = "") -> bool:
    """Show a notification if the settings allow it; True if one was sent. Without show_text the body is dropped and `plain_title` (or `title`) stands alone, so a message's own words never reach the screen unasked."""
    if not allowed(cfg, event, failure, private, now):
        return False
    if not cfg.show_text:
        title, body = (plain_title or title), ""
    try:
        (_backend[0] or _system_backend())(title, body, cfg.sound, cfg.app_name)
    except Exception:  # noqa: BLE001 - a notification is never worth a failure of the tool
        return False
    return True
