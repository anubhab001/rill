"""Rill in two editions, each a source folder of its own (and, from it, an executable and a Windows installer):

    public            the file manager
    remote            public, with remote locations (SFTP)

    python scripts/make_edition.py public              # the source folder build/editions/rill-public
    python scripts/make_edition.py all --exe           # two folders, a one-file executable of each (Windows, below normal priority)
    python scripts/make_edition.py remote --exe --installer
    python scripts/make_edition.py all --check         # the folders only, and the checks that a missing part is absent and nothing imports it

The code of a part that an edition leaves out is removed from the copy: no file, no function, no setting, no translation and no sentence of the README of that part remains. The source carries its markers:

    # edition: remote        lines kept only when the edition has the part
    # edition: not remote    lines kept only when it has not
    # edition: end
    some_line()  # edition: remote     one line, the same way
    <!-- edition: remote -->  ...  <!-- edition: end -->     in Markdown

and the translation files drop every entry whose id or English text names a part left out. Whole files go by the table PARTS below. Nothing is built into the source tree itself.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "editions"

EDITIONS = {
    "public": (),
    "remote": ("remote",),
}
TITLES = {"public": "Rill", "remote": "Rill Remote"}

# What each part owns, as paths under ROOT (glob patterns); removed from an edition without it.
PARTS = {
    "remote": ["rill/remote", "tests/test_remote_*.py", "tests/test_private_remote_*.py", "tests/sftp_server.py", "docs/REMOTE.md"],
}
# Words that must not appear anywhere in an edition without the part (a test looks for them).
WORDS = {"remote": ["remote", "sftp", "paramiko", "(?<![a-z-])keyring(?!s/|[.]gpg)"]}
# Dependencies a part adds.
REQUIRES = {"remote": ["paramiko>=5.1", "keyring>=24"]}
BASE_REQUIRES = ["PySide6>=6.6", "pyyaml>=6.0", "pywinpty; sys_platform == 'win32'", "pyte", "psutil>=5.9"]

_OPEN = re.compile(r"^\s*(?:#|%|<!--)\s*edition:\s*(not\s+)?(\w+)\s*(?:-->)?\s*$")
_LINE = re.compile(r"^(?P<code>.*\S)\s+#\s*edition:\s*(?P<not>not\s+)?(?P<part>remote)\s*$")
_UNCOMMENT = re.compile(r"^(\s*)[#%]\| ?")
_SPLIT = ("*.py", "*.yaml", "*.md", "*.toml", "*.spec", "*.txt", "*.cfg")


def strip_text(text: str, parts: tuple[str, ...], only: tuple[str, ...] | None = None) -> str:
    """The text with each marked region kept or dropped for an edition with `parts`. Inside a region for a part, `not part` starts its other half. With `only`, just the markers of those parts are resolved and the others stay in the text as they are."""
    out: list[str] = []
    keep = [True]
    frames: list[tuple[str, bool, bool]] = []  # (part, written as "not part", resolved here)
    for line in text.split(chr(10)):
        m = _OPEN.match(line)
        if m:
            word, neg = m.group(2), bool(m.group(1))
            if word == "end":
                if not frames[-1][2]:
                    out.append(line)
                keep.pop()
                frames.pop()
                continue
            if only is not None and word not in only:
                out.append(line)
                frames.append((word, neg, False))
                keep.append(keep[-1])
            elif neg and frames and frames[-1][:2] == (word, False) and frames[-1][2]:
                keep[-1] = keep[-2] and (word not in parts)  # The other half of the region just open
                frames[-1] = (word, True, True)
            else:
                keep.append(keep[-1] and ((word in parts) != neg))
                frames.append((word, neg, True))
            continue
        if not keep[-1]:
            continue
        m = _LINE.match(line)
        if m and (only is None or m.group("part") in only):
            if (m.group("part") in parts) == bool(m.group("not")):
                continue
            line = m.group("code")
            if m.group("not"):
                line = _UNCOMMENT.sub(r"\1", line)
        elif frames and frames[-1][1] and frames[-1][2]:
            line = _UNCOMMENT.sub(r"\1", line)  # The other half is kept in the source as comments (#| ), so the whole tree stays valid
        out.append(line)
    if len(keep) != 1:
        raise ValueError("an edition marker is not closed")
    return chr(10).join(out)


def strip_yaml_strings(text: str, parts: tuple[str, ...], english: dict[str, str]) -> str:
    """A language file without the entries (by id) whose id or English text names a part that is left out."""
    gone = [p for p in WORDS if p not in parts]
    if not gone:
        return text
    rx = re.compile("|".join(w for p in gone for w in WORDS[p]), re.I)
    bad = {k for k, v in english.items() if rx.search(k) or rx.search(v)}
    keep = []
    for line in text.split("\n"):
        m = re.match(r"^  ([A-Za-z0-9_]+):", line)
        if m and m.group(1) in bad:
            continue
        keep.append(line)
    return "\n".join(keep)


def _english() -> dict[str, str]:
    import yaml

    data = yaml.safe_load((ROOT / "rill" / "assets" / "lang" / "en.yaml").read_text(encoding="utf-8"))
    return {k: str(v) for k, v in data["strings"].items()}


LF = chr(10)


def read_lf(f: Path) -> str:
    return f.read_bytes().decode("utf-8").replace(chr(13) + LF, LF)


ALWAYS_REMOVED = ["tests/test_editions.py"]  # About the build itself: not in any edition


def _removed(rel: str, parts: tuple[str, ...]) -> bool:
    if rel in ALWAYS_REMOVED:
        return True
    for part, patterns in PARTS.items():
        if part in parts:
            continue
        for pat in patterns:
            if rel == pat or rel.startswith(pat.rstrip("/") + "/") or fnmatch.fnmatch(rel, pat):
                return True
    return False


def _copy_tree(src: Path, dst: Path, parts: tuple[str, ...], english: dict[str, str]) -> None:
    for f in sorted(src.rglob("*")):
        rel = f.relative_to(ROOT).as_posix()
        if f.is_dir() or "__pycache__" in f.parts or f.suffix in (".pyc",) or _removed(rel, parts):
            continue
        target = dst / f.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        if f.suffix in (".py", ".md", ".toml", ".spec", ".txt", ".cfg") or f.name.endswith(".yaml"):
            text = f.read_bytes().decode("utf-8").replace("\r\n", "\n")
            text = strip_text(text, parts)
            if f.parent.name == "lang" and f.suffix == ".yaml":
                text = strip_yaml_strings(text, parts, english)
            target.write_text(text, encoding="utf-8", newline="\n")
        else:
            shutil.copy2(f, target)


def features_source(edition: str, parts: tuple[str, ...]) -> str:
    flags = "".join(f"{p.upper()} = True\n" for p in parts)  # Only the parts it has are named
    return ('"""The parts this edition has (written by scripts/make_edition.py; the source tree itself has all)."""\n\n'
            f'PUBLIC = True\n{flags}EDITION = "{edition}"\n')


def spec_source(edition: str, parts: tuple[str, ...], windows: bool = True) -> str:
    text = (ROOT / "rill-windows.spec").read_text(encoding="utf-8").replace("\r\n", "\n")
    text = strip_text(text, parts)
    text = text.replace("name='rill-windows'", f"name='rill-{edition}-windows'")
    return text


def build_source(edition: str, out: Path = OUT) -> Path:
    """The source folder of an edition: out/rill-<edition>."""
    parts = EDITIONS[edition]
    dst = out / f"rill-{edition}"
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    english = _english()
    for sub in ("rill", "tests"):
        _copy_tree(ROOT / sub, dst, parts, english)
    for name in ("README.md", "LICENSE", "pyproject.toml", "rill-windows.spec"):  # (and docs, below)
        f = ROOT / name
        if name == "rill-windows.spec":
            (dst / f"rill-{edition}-windows.spec").write_text(spec_source(edition, parts), encoding="utf-8", newline="\n")
            continue
        text = f.read_bytes().decode("utf-8").replace("\r\n", "\n")
        if name == "pyproject.toml":
            text = _pyproject(strip_text(text, parts), edition, parts)
        elif name == "README.md":
            text = _readme(strip_text(text, parts), edition, parts)
        (dst / name).write_text(text, encoding="utf-8", newline="\n")
    for f in sorted((ROOT / "docs").glob("*.md")):
        if f.name.startswith(("BETA-", "SECURITY-REVIEW")):  # a report of the development, not part of any edition
            continue
        if not _removed(f.relative_to(ROOT).as_posix(), parts):
            (dst / "docs").mkdir(exist_ok=True)
            text = strip_text(read_lf(f), parts)
            (dst / "docs" / f.name).write_text(text, encoding="utf-8", newline=LF)
    (dst / "scripts").mkdir()
    shutil.copy2(ROOT / "scripts" / "run_gui.py", dst / "scripts" / "run_gui.py")
    reqs = BASE_REQUIRES + [r for p in parts for r in REQUIRES.get(p, [])]
    (dst / "requirements.txt").write_text("\n".join(reqs) + "\n", encoding="utf-8", newline="\n")
    (dst / "rill" / "features.py").write_text(features_source(edition, parts), encoding="utf-8", newline="\n")
    # Parts that are not there are not packaged
    return dst


def _pyproject(text: str, edition: str, parts: tuple[str, ...]) -> str:
    deps = BASE_REQUIRES + [r for p in parts for r in REQUIRES.get(p, [])]
    block = "dependencies = [\n" + "".join(f'    "{d}",\n' for d in deps) + "]"
    text = re.sub(r"dependencies = \[.*?\n\]", lambda _m: block, text, count=1, flags=re.S)
    text = text.replace('name = "rill"', f'name = "rill-{edition}"', 1)
    return text


def _readme(text: str, edition: str, parts: tuple[str, ...]) -> str:
    has = {"public": "the file manager with private windows", "remote": "remote locations (SFTP)"}
    mine = ["public"] + [p for p in parts if p != "private"]
    line = f"Edition: {TITLES[edition]} ({', '.join(has[m] for m in mine)})."
    head, sep, rest = text.partition("\n")
    return head + "\n\n" + line + "\n" + rest


# --- checks ---
def files_of(folder: Path) -> list[Path]:
    return [f for f in folder.rglob("*") if f.is_file() and "__pycache__" not in f.parts and "dist" not in f.relative_to(folder).parts
            and "build" not in f.relative_to(folder).parts]


def missing_part_words(folder: Path, parts: tuple[str, ...]) -> list[str]:
    """Places where a part left out still shows (by its words, in any file: text, names of files and folders)."""
    found = []
    for part, words in WORDS.items():
        if part in parts:
            continue
        rx = re.compile("|".join(words), re.I)
        for f in files_of(folder):
            rel = f.relative_to(folder).as_posix()
            if f.name == "LICENSE" or f.name.startswith("shared_"):  # a shared module is an unchanged copy; its words are not Rill's
                continue
            if rx.search(rel):
                found.append(f"{rel} (name)")
                continue
            if f.suffix in (".png", ".ico", ".svg", ".pdf", ".gif", ".jpg", ".ttf", ".otf", ".wav", ".ogg", ".mp3"):
                continue
            try:
                text = f.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for n, ln in enumerate(text.split("\n"), 1):
                if rx.search(ln):
                    found.append(f"{rel}:{n}: {ln.strip()[:80]}")
    return found


def unresolved_imports(folder: Path) -> list[str]:
    """Imports of a module of the package that is not in the folder."""
    pkg = folder / "rill"
    bad = []
    for f in pkg.rglob("*.py"):
        if "__pycache__" in f.parts:
            continue
        tree = ast.parse(f.read_text(encoding="utf-8"))
        here = f.relative_to(folder).with_suffix("").parts
        here = here[:-1] if here[-1] == "__init__" else here[:-1]  # the package of this file
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.ImportFrom):
                base = list(here[: len(here) - (node.level - 1)]) if node.level else []
                mod = (node.module or "").split(".") if node.module else []
                if node.level:
                    target = base + mod
                elif mod and mod[0] == "rill":
                    target = mod
                else:
                    continue
                names.append(target)
                for a in node.names:  # from . import x: x may be a module
                    names.append(target + [a.name])
            elif isinstance(node, ast.Import):
                for a in node.names:
                    if a.name.split(".")[0] == "rill":
                        names.append(a.name.split("."))
            for parts_ in names:
                p = folder.joinpath(*parts_)
                if not (p.with_suffix(".py").exists() or (p / "__init__.py").exists() or p.is_dir() or _is_attribute(folder, parts_)):
                    bad.append(f"{f.relative_to(folder).as_posix()}: {'.'.join(parts_)}")
    return sorted(set(bad))


def _is_attribute(folder: Path, parts_: list[str]) -> bool:
    """`from rill.x import name`: name is in x.py, not a module of its own."""
    p = folder.joinpath(*parts_[:-1])
    return p.with_suffix(".py").exists() or (p / "__init__.py").exists()


# --- executable and installer ---
def build_exe(folder: Path, edition: str) -> Path:
    """A one-file executable of the folder, with PyInstaller at below normal priority."""
    flags = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) if sys.platform.startswith("win") else 0
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", "dist", "--workpath", "build", f"rill-{edition}-windows.spec"]
    if not sys.platform.startswith("win"):
        cmd = ["nice", "-n", "19"] + cmd
    subprocess.run(cmd, cwd=folder, check=True, creationflags=flags)
    suffix = ".exe" if sys.platform.startswith("win") else ""
    exe = folder / "dist" / f"rill-{edition}-windows{suffix}"
    if not sys.platform.startswith("win"):
        linux = exe.with_name(f"rill-{edition}-linux")
        exe.rename(linux)
        exe = linux
    return exe


def build_installer(folder: Path, edition: str, exe: Path) -> Path | None:
    """The Windows installer, through scripts/make_installer.py (its script writer)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("make_installer", ROOT / "scripts" / "make_installer.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    version = (folder / "rill" / "__init__.py").read_text(encoding="utf-8").split("=", 1)[1].strip().strip("\"'")
    tool = {"name": f"rill-{edition}", "title": TITLES[edition], "exe": exe.name, "extra_exes": [], "icon": "rill/assets/logo.ico",
            "publisher": "Rill", "url": "", "associations": []}
    dist = folder / "dist"
    (dist / "installer").mkdir(parents=True, exist_ok=True)
    iss = dist / "installer" / f"rill-{edition}.iss"
    iss.write_text(mod.script(tool, dist, folder, version), encoding="utf-8")
    import os

    iscc = shutil.which("ISCC") or next((str(p) for p in (Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"), Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
                                                           Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe") if p.is_file()), None)
    if not iscc:
        print("Inno Setup is not installed; the script is", iss)
        return None
    subprocess.run([iscc, "/Q", str(iss)], check=True, creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    return dist / "installer" / f"rill-{edition}-setup-{version}.exe"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("edition", choices=list(EDITIONS) + ["all"])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--check", action="store_true", help="the checks on the folders")
    ap.add_argument("--exe", action="store_true", help="a one-file executable (one at a time)")
    ap.add_argument("--installer", action="store_true", help="the Windows installer (needs the executable)")
    a = ap.parse_args()
    for edition in (list(EDITIONS) if a.edition == "all" else [a.edition]):
        folder = build_source(edition, a.out)
        print("source:", folder)
        if a.check:
            problems = missing_part_words(folder, EDITIONS[edition]) + unresolved_imports(folder)
            print("  checks:", "none found" if not problems else len(problems))
            for pr in problems:
                print("   ", pr.encode("ascii", "replace").decode())
        exe = None
        if a.exe or a.installer:
            exe = build_exe(folder, edition)
            print("  executable:", exe, f"{exe.stat().st_size / 1e6:.1f} MB")
        if a.installer and sys.platform.startswith("win"):
            inst = build_installer(folder, edition, exe)
            if inst:
                print("  installer:", inst, f"{inst.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
