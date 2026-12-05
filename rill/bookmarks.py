"""Persisted list of user-pinned folders, shown in the sidebar below the fixed system places. Kept free of any Qt dependency so it is plain to test.
"""

from __future__ import annotations

from pathlib import Path

import yaml

_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # libyaml's reader where there is one


def default_path() -> Path:
    from PySide6.QtCore import QStandardPaths

    config_dir = QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation)
    return Path(config_dir or str(Path.home() / ".rill")) / "rill" / "bookmarks.yaml"


def load(config_path: Path) -> list[str]:
    if not config_path.is_file():
        return []
    try:
        data = yaml.load(config_path.read_text(encoding="utf-8"), Loader=_LOADER)
    except (yaml.YAMLError, OSError):
        return []
    if not isinstance(data, list):
        return []
    return [p for p in data if isinstance(p, str)]


def save(config_path: Path, bookmarks: list[str]) -> None:
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(yaml.safe_dump(bookmarks, sort_keys=False), encoding="utf-8")


def ensure_exists(config_path: Path) -> Path:
    """Write an empty list if the file does not exist yet, so a fresh install still has a real, plain file to find and hand-edit."""
    if not config_path.is_file():
        save(config_path, [])
    return config_path


def add(config_path: Path, path: str) -> list[str]:
    bookmarks = load(config_path)
    if path not in bookmarks:
        bookmarks.append(path)
        save(config_path, bookmarks)
    return bookmarks


def remove(config_path: Path, path: str) -> list[str]:
    bookmarks = [p for p in load(config_path) if p != path]
    save(config_path, bookmarks)
    set_color(config_path, path, None)
    set_group(config_path, path, None)
    return bookmarks


def _colors_path(config_path: Path) -> Path:
    return config_path.with_name("bookmark_colors.yaml")


def load_colors(config_path: Path) -> dict[str, str]:
    """{bookmark path: color name}, a bookmark's "type" for now -- a sibling file rather than a new field in bookmarks.yaml, so the plain path-list format load()/save() already promise stays unchanged and old bookmarks.yaml files keep working untouched."""
    colors_path = _colors_path(config_path)
    if not colors_path.is_file():
        return {}
    try:
        data = yaml.load(colors_path.read_text(encoding="utf-8"), Loader=_LOADER)
    except (yaml.YAMLError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}


def set_color(config_path: Path, path: str, color: str | None) -> None:
    colors_path = _colors_path(config_path)
    colors = load_colors(config_path)
    if color is None:
        colors.pop(path, None)
    else:
        colors[path] = color
    colors_path.parent.mkdir(parents=True, exist_ok=True)
    colors_path.write_text(yaml.safe_dump(colors, sort_keys=False), encoding="utf-8")


def _groups_path(config_path: Path) -> Path:
    return config_path.with_name("bookmark_groups.yaml")


def load_groups(config_path: Path) -> dict[str, str]:
    """{bookmark path: group name}; ungrouped bookmarks are simply absent."""
    groups_path = _groups_path(config_path)
    if not groups_path.is_file():
        return {}
    try:
        data = yaml.load(groups_path.read_text(encoding="utf-8"), Loader=_LOADER)
    except (yaml.YAMLError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str) and v.strip()}


def set_group(config_path: Path, path: str, group: str | None) -> None:
    groups = load_groups(config_path)
    if group and group.strip():
        groups[path] = group.strip()
    else:
        groups.pop(path, None)
    groups_path = _groups_path(config_path)
    groups_path.parent.mkdir(parents=True, exist_ok=True)
    groups_path.write_text(yaml.safe_dump(groups, sort_keys=False, allow_unicode=True), encoding="utf-8")
