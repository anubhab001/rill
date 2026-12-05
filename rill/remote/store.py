"""Saved remote locations: a small JSON file beside the settings (name, host, port, user, key file, folder; nothing secret)."""

from __future__ import annotations

import json
from pathlib import Path

from .address import Location


class Store:
    def __init__(self, file: Path) -> None:
        self.file = Path(file)
        self.items: list[Location] = []
        self.load()

    def load(self) -> None:
        try:
            data = json.loads(self.file.read_text(encoding="utf-8"))
            self.items = [Location.from_json(d) for d in data.get("locations", []) if d.get("host")]
        except (OSError, ValueError, AttributeError):
            self.items = []

    def save(self) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"locations": [i.to_json() for i in self.items]}, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.file)

    def add(self, loc: Location) -> None:
        """Added, or replaced when one of the same name exists."""
        loc.name = loc.name or loc.label()
        self.items = [i for i in self.items if i.name != loc.name] + [loc]
        self.save()

    def remove(self, name: str) -> None:
        self.items = [i for i in self.items if i.name != name]
        self.save()

    def find(self, name: str) -> Location | None:
        return next((i for i in self.items if i.name == name), None)
