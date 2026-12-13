"""Dragging a window by its title bar over another Rill window: hold it there for a delay (Settings > Window > Title-bar drag delay; the theme gives the default) and the other window lights up; let go and the tabs of the dragged window join it. Moving on, or letting go before the delay, leaves everything as it was. Between a private and a public window nothing happens (a question would stop the drag)."""

from __future__ import annotations


class Hold:
    """The timing, apart from any window: update() is told what is under the pointer and when; it says when the hold has lasted long enough."""

    def __init__(self, delay_ms: int) -> None:
        self.delay_ms = max(0, int(delay_ms))
        self.over = None
        self.since = 0.0
        self.armed = False

    def update(self, over, now_ms: float) -> bool:
        if over is None or over != self.over:
            self.over, self.since, self.armed = over, now_ms, False
        if over is not None and now_ms - self.since >= self.delay_ms:
            self.armed = True
        return self.armed

    def reset(self) -> None:
        self.over, self.since, self.armed = None, 0.0, False

    def drop_target(self):
        """The window to join at the moment of letting go (None before the delay was over)."""
        return self.over if self.armed else None
