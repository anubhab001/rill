"""Automatic rules (Settings > Automatic): what is done with an item that arrives in a folder by a copy, a move or a paste, when its name matches a rule. Each rule: a pattern (a regular expression on the name), an action, and optionally min_mb (only items at least so large) and folder (only in that folder or under it).

- compress: a file or folder gets a zip beside it (shared_archive.compress; links are skipped); the original stays unless remove_original is set.
- expand: an archive is unpacked into a folder named after it, beside it (the guards of shared_archive); the archive stays unless remove_original is set.
- encrypt: a file is sealed into NAME.sealed (AES-256-GCM, a key from the passphrase by scrypt: shared_packing.encrypt_bytes); the passphrase is asked once and kept in memory only; the original stays unless remove_original is set. open_sealed() gives the data back.
- hide: the item is hidden (the attribute on Windows, a leading dot elsewhere).
Setting auto_hide_sensitive hides, besides, a small text file whose text looks sensitive (shared_packing.sensitive_reason: card number, IBAN, Aadhaar, PAN, key or token).

A rule that fails changes nothing and says why; a rule never touches an item it made itself (a .sealed or .zip made by a rule is not matched again)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import shared_archive, shared_packing

ACTIONS = ("compress", "expand", "encrypt", "hide")
USE = b"rill-sealed"
SEALED = ".sealed"
MAGIC = b"RILLSEAL1"


@dataclass
class Rule:
    pattern: str
    action: str
    min_mb: float = 0
    folder: str = ""
    remove_original: bool = False

    @classmethod
    def from_dict(cls, d) -> "Rule | None":
        if not isinstance(d, dict) or d.get("action") not in ACTIONS or not d.get("pattern"):
            return None
        try:
            re.compile(str(d["pattern"]))
            return cls(str(d["pattern"]), d["action"], float(d.get("min_mb", 0) or 0), str(d.get("folder", "") or ""), bool(d.get("remove_original", False)))
        except (re.error, ValueError, TypeError):
            return None


def rules_from(settings: dict) -> list[Rule]:
    out = [Rule.from_dict(d) for d in (settings.get("auto_rules") or [])]
    return [r for r in out if r]


def _size(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink())


def matches(rule: Rule, path: str) -> bool:
    p = Path(path)
    if p.suffix == SEALED and rule.action == "encrypt":
        return False
    if rule.folder:
        try:
            p.resolve().relative_to(Path(rule.folder).resolve())
        except (ValueError, OSError):
            return False
    if not re.search(rule.pattern, p.name, re.IGNORECASE):
        return False
    try:
        return rule.min_mb <= 0 or _size(p) >= rule.min_mb * (1 << 20)
    except OSError:
        return False


def _free(p: Path) -> Path:
    from .operations import free_name

    return free_name(p)


def seal(path: Path, passphrase: str) -> Path:
    out = _free(path.with_name(path.name + SEALED))
    out.write_bytes(MAGIC + shared_packing.encrypt_bytes(passphrase, path.read_bytes(), USE))
    return out


def open_sealed(path: str | Path, passphrase: str, dest: str | Path | None = None) -> Path:
    raw = Path(path).read_bytes()
    if not raw.startswith(MAGIC):
        raise shared_packing.DecryptError("not a sealed file")
    data = shared_packing.decrypt_bytes(passphrase, raw[len(MAGIC):], USE)
    out = Path(dest) if dest else _free(Path(path).with_suffix(""))
    out.write_bytes(data)
    return out


def _remove(p: Path) -> None:
    from .operations import remove_tree

    if p.is_dir():
        remove_tree(p)
    else:
        p.unlink()


def run(rule: Rule, path: str, passphrase=None) -> str:
    """Does one rule on one item; returns the sentence for the status line. Raises nothing but ValueError for a missing passphrase."""
    from . import shell_ops, tools

    p = Path(path)
    if rule.action == "compress":
        fmt = "zip"
        out = tools.compress([str(p)], fmt)
        if rule.remove_original:
            _remove(p)
        return f"Compress {out.name}"
    if rule.action == "expand":
        if not shared_archive.is_archive(p):
            return ""
        out = shell_ops.extract(str(p))
        if rule.remove_original:
            p.unlink()
        return f"Extract {out.name}"
    if rule.action == "encrypt":
        if not p.is_file():
            return ""
        word = passphrase() if callable(passphrase) else passphrase
        if not word:
            raise ValueError("no passphrase")
        out = seal(p, word)
        if rule.remove_original:
            p.unlink()
        return f"Seal {out.name}"
    if rule.action == "hide":
        shell_ops.set_hidden(str(p), True)
        return f"Hide {p.name}"
    return ""


def looks_sensitive(path: str, kinds=shared_packing.KINDS, max_kb: int = 256) -> str:
    """Why a small text file looks sensitive (empty when it does not or cannot be read as text)."""
    p = Path(path)
    try:
        if not p.is_file() or p.stat().st_size > max_kb << 10:
            return ""
        raw = p.read_bytes()
    except OSError:
        return ""
    if b"\x00" in raw[:2048]:
        return ""
    return shared_packing.sensitive_reason(raw.decode("utf-8", errors="replace"), kinds)


def apply(paths: list[str], settings: dict, passphrase=None) -> list[str]:
    """The rules of the settings on the items; the sentences of what was done (or why not), one for each."""
    said: list[str] = []
    rules = rules_from(settings)
    for path in paths:
        for rule in rules:
            if not matches(rule, path):
                continue
            try:
                s = run(rule, path, passphrase)
            except (OSError, ValueError, shared_archive.ArchiveError, shared_packing.DecryptError) as exc:
                s = f"{rule.action} {Path(path).name} failed: {exc}"
            if s:
                said.append(s)
        if settings.get("auto_hide_sensitive") and looks_sensitive(path):
            from . import shell_ops

            shell_ops.set_hidden(path, True)
            said.append(f"Hide {Path(path).name}")
    return said
