"""System notices of transfers (Settings > Notice), through shared_notify: a toast on Windows, a desktop notice on Linux (notify-send), one on macOS. By default only the end or the failure of a transfer to or from a server raises one (notify_mode: network); "all" adds copies and moves of local places, "off" none. Failures only, quiet hours and whether names may show are settings too. A private window never raises one, and a notice never raises an error."""

from __future__ import annotations

from . import shared_notify

APP = "Rill"
LOCAL, NETWORK = "transfer", "network_transfer"


def config(settings: dict) -> shared_notify.Config:
    """The shared Config from the settings."""
    mode = settings.get("notify_mode", "network")
    m = "failures" if settings.get("notify_failures_only") else "on"
    events = {}
    if mode in ("network", "all"):
        events[NETWORK] = m
    if mode == "all":
        events[LOCAL] = m
    return shared_notify.Config.from_dict({"mode": "off", "events": events, "quiet_start": settings.get("notify_quiet_start"),
                                           "quiet_end": settings.get("notify_quiet_end"), "sound": False, "show_text": bool(settings.get("notify_text", False))}, APP)


def send(settings: dict, event: str, title: str, body: str = "", *, failure: bool = False, private: bool = False, plain: str = "") -> bool:
    """A notice of a transfer if the settings allow it; True when one was sent."""
    return shared_notify.notify(config(settings), event, title, body, failure=failure, private=private, plain_title=plain)
