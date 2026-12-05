"""Windows installer script of an edition, for Inno Setup (scripts/make_edition.py writes it and runs ISCC.exe).

The installer puts the executable in Program Files, adds a Start menu entry with the icon of Rill, an uninstaller and, as an optional task, a desktop icon. Settings stay in the folder of the user. The portable build is the bare executable.
"""

from __future__ import annotations

from pathlib import Path


def script(tool: dict, dist: Path, root: Path, version: str) -> str:
    name = tool["name"]
    lines = [
        "[Setup]",
        rf"AppName={tool['title']}",
        rf"AppVersion={version}",
        rf"AppPublisher={tool['publisher']}",
        rf"DefaultDirName={{autopf}}\{name}",
        rf"DefaultGroupName={tool['title']}",
        rf"UninstallDisplayIcon={{app}}\{name}.exe",
        rf"SetupIconFile={root / tool['icon']}",
        rf"OutputDir={dist / 'installer'}",
        rf"OutputBaseFilename={name}-setup-{version}",
        "Compression=lzma2",
        "SolidCompression=yes",
        "PrivilegesRequired=lowest",
        "PrivilegesRequiredOverridesAllowed=dialog",
        "",
        "[Messages]",
        rf"WelcomeLabel1=Installer of {tool['title']}",
        "",
        "[Tasks]",
        'Name: "desktopicon"; Description: "Desktop icon"; Flags: unchecked',
        "",
        "[Files]",
        rf'Source: "{dist / tool["exe"]}"; DestDir: "{{app}}"; DestName: "{name}.exe"; Flags: ignoreversion',
        "",
        "[Icons]",
        rf'Name: "{{group}}\{tool["title"]}"; Filename: "{{app}}\{name}.exe"; AppUserModelID: "anubhab001.rill"',
        rf'Name: "{{autodesktop}}\{tool["title"]}"; Filename: "{{app}}\{name}.exe"; AppUserModelID: "anubhab001.rill"; Tasks: desktopicon',
        "",
        "[Run]",
        rf'Filename: "{{app}}\{name}.exe"; Description: "{tool["title"]} after the installation"; Flags: nowait postinstall skipifsilent',
    ]
    return "\n".join(lines) + "\n"
