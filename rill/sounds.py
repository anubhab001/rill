"""Short sounds for what happens (Options > Sounds): A chime when a copy or move ends, a soft swish for a delete, a deeper crunch for an erase, a pop for something new, a tick for pinning, a low buzz for a failure. Made as the app starts (no sound files shipped): Tones written once to the cache folder and played with Qt Multimedia."""

from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path

RATE = 22050
_effects: dict = {}


def _tone(parts, noise: float = 0.0) -> bytes:
    """parts: (frequency, seconds, volume) pieces played one after another."""
    out = bytearray()
    rnd = random.Random(3)
    for freq, secs, vol in parts:
        n = int(RATE * secs)
        for i in range(n):
            t = i / RATE
            env = min(1.0, i / (RATE * 0.005)) * math.exp(-4.0 * t / max(secs, 0.01))
            v = math.sin(2 * math.pi * freq * t) * (1 - noise) + (rnd.uniform(-1, 1) * noise if noise else 0.0)
            out += struct.pack("<h", int(32767 * vol * env * v))
    return bytes(out)


# The tones one can give an action (name -> its making).
TONES = {
    "Ting-ling": lambda: _tone([(880, 0.09, 0.35), (1318, 0.16, 0.3)]),
    "Swish-swish": lambda: _tone([(520, 0.12, 0.25)], noise=0.7),
    "Crunch": lambda: _tone([(180, 0.2, 0.35)], noise=0.55),
    "Pop": lambda: _tone([(660, 0.05, 0.3), (990, 0.07, 0.28)]),
    "Tick-tick": lambda: _tone([(1500, 0.03, 0.25)]),
    "Buzz": lambda: _tone([(140, 0.22, 0.35), (110, 0.2, 0.3)]),
    "Doo-dee": lambda: _tone([(520, 0.04, 0.22), (780, 0.06, 0.22)]),
    "Dee-doo": lambda: _tone([(780, 0.04, 0.22), (520, 0.06, 0.22)]),
    "Ding-dong": lambda: _tone([(988, 0.12, 0.3), (784, 0.2, 0.3)]),
    "Beep-beep": lambda: _tone([(1046, 0.07, 0.22), (1046, 0.07, 0.0), (1318, 0.07, 0.22)]),
    "Clink-clink": lambda: _tone([(2093, 0.05, 0.22), (2637, 0.09, 0.18)]),
    "Knock-knock": lambda: _tone([(320, 0.05, 0.4), (260, 0.06, 0.3)], noise=0.25),
    "Ring-ring": lambda: _tone([(659, 0.25, 0.28), (1318, 0.22, 0.12)]),
    "Ping": lambda: _tone([(1760, 0.12, 0.2)]),
}

# A theme's own sounds (what one chose for an action still comes first): Retro beeps, Iceberg and Glass clink, Panda knocks like bamboo, Peacock, Marble and Temple ring.
THEME_SOUNDS = {
    "Retro Light": {"done": "Beep-beep", "ask": "Beep-beep", "new": "Beep-beep"},
    "Retro Dark": {"done": "Beep-beep", "ask": "Beep-beep", "new": "Beep-beep"},
    "Iceberg": {"done": "Clink-clink", "ask": "Ping", "new": "Ping"},
    "Glass": {"done": "Clink-clink", "ask": "Ping"},
    "Ruby": {"done": "Clink-clink", "ask": "Ping"},
    "Panda": {"done": "Knock-knock", "new": "Knock-knock", "pin": "Knock-knock"},
    "Peacock": {"done": "Ring-ring", "ask": "Ring-ring"},
    "Marble": {"done": "Ring-ring"},
    "Temple": {"done": "Ring-ring", "ask": "Ring-ring"},
}
# Each action, its name, and its tone unless one chose another ("(None)": silent).
ACTIONS = {
    "copied": ("Copy finished", "Ting-ling"),
    "moved": ("Move finished", "Ting-ling"),
    "delete": ("Moving to Recycle Bin", "Swish-swish"),
    "erase": ("Permanent deletion", "Crunch"),
    "new": ("New item", "Pop"),
    "pin": ("Bookmark", "Tick-tick"),
    "error": ("Failure", "Buzz"),
    "open": ("Opening", "Doo-dee"),
    "close": ("Close", "Dee-doo"),
    "ask": ("Question", "Ding-dong"),
}
CHOSEN: dict = {}  # action -> tone, from Settings: sound_for


# Older names of the tones (kept in settings files): the new ones are words for the sound, as Bengali has them (doubled).
OLD_NAMES = {"Chime": "Ting-ling", "Swish": "Swish-swish", "Tick": "Tick-tick", "Rise": "Doo-dee", "Fall": "Dee-doo", "Beep": "Beep-beep",
             "Clink": "Clink-clink", "Knock": "Knock-knock", "Bell": "Ring-ring", "None": "(None)"}


def tone_for(action: str) -> str:
    """One's own choice, else the theme's own, else the plain default."""
    if action in ("copied", "moved") and not CHOSEN.get(action) and CHOSEN.get("done"):
        action = "done"
    if CHOSEN.get(action):
        return OLD_NAMES.get(CHOSEN[action], CHOSEN[action])
    try:
        from . import theme as _theme

        mine = THEME_SOUNDS.get(_theme.load_theme(), {})
        own = mine.get(action) or (mine.get("done") if action in ("copied", "moved") else None)
    except Exception:  # noqa: BLE001 - no settings yet
        own = None
    return own or ACTIONS.get(action, ("", "(None)"))[1]


_DESIGNS = TONES  # by tone name


def _folder() -> Path:
    from PySide6.QtCore import QStandardPaths

    d = Path(QStandardPaths.writableLocation(QStandardPaths.CacheLocation) or ".") / "rill-sounds"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _wave(tone: str) -> Path:
    """The tone as a wave file, made once (named by its design too, so a tone redrawn is made again)."""
    import hashlib

    # By the compiled design, not its source: a built exe has no source files (inspect.getsource failed there, and a sound's error stopped the close it came with).
    code = _DESIGNS[tone].__code__
    mark = hashlib.md5(code.co_code + repr(code.co_consts).encode()).hexdigest()[:6]
    path = _folder() / f"{tone}-{mark}.wav"
    if not path.exists():
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(_DESIGNS[tone]())
    return path


# Loading is silent: nothing plays in the first seconds after start (a restored window, a folder read), whatever is chosen.
import time as _time

QUIET_UNTIL = [_time.monotonic() + 4]


def play(kind: str, tone: str | None = None) -> None:
    """A sound never stops what it comes with (a tab closing, a copy ending): any fault in playing it is swallowed."""
    try:
        _play(kind, tone)
    except Exception:  # noqa: BLE001 - no sound is better than a close that does nothing
        pass


def _play(kind: str, tone: str | None = None) -> None:
    """Plays the sound for an action (copied, moved, delete, erase, new, pin, error, open, close, ask): Its chosen tone, or `tone` itself (Test)."""
    if tone is None and _time.monotonic() < QUIET_UNTIL[0]:  # a Test still sounds
        return
    kind = tone or tone_for(kind)
    if kind not in _DESIGNS:
        return
    import sys

    if sys.platform == "win32":
        # Windows plays a wave file itself (no media library to carry).
        import winsound

        winsound.PlaySound(str(_wave(kind)), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return
    effect = _effects.get(kind)
    if effect is None:
        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtMultimedia import QSoundEffect
        except ImportError:
            return
        effect = QSoundEffect()
        effect.setSource(QUrl.fromLocalFile(str(_wave(kind))))
        effect.setVolume(0.6)
        _effects[kind] = effect
    effect.play()


def for_message(text: str) -> str | None:
    """Which sound a status message calls for."""
    first = text.split(" ", 1)[0]
    if "to Recycle Bin" in text and "failed" not in text:
        return "delete"
    if first in ("Open", "Opened"):
        return "open"
    if "failed" in text or text.startswith(("Stopped", "Could not")):
        return "error"
    return {"Paste": "copied", "Move": "moved", "Delete": "delete", "Erase": "erase", "New": "new",
            "Pin": "pin", "Unpin": "pin", "Bookmark": "pin"}.get(first)
