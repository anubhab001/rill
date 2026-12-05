"""Locate bundled image assets, whether running from source or from a PyInstaller-frozen binary (which extracts data files under sys._MEIPASS).
"""

from __future__ import annotations

import sys
from pathlib import Path


def asset_path(name: str) -> str:
    here = Path(__file__).resolve().parent / "assets" / name
    if here.is_file() or not hasattr(sys, "_MEIPASS"):
        return str(here)
    return str(Path(sys._MEIPASS) / "rill_assets" / name)
