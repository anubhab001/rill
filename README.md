# Rill

A file browser built around the cascade: each folder opens beside the last (Miller columns, as in macOS Finder), left to right, right to left or top to bottom, with tabs, branches and a pane of places. It runs on Windows and Linux.

![Rill](docs/screenshots/rill.png)

<table><tr>
<td align="center"><a href="docs/screenshots/basic-dark.png"><img src="docs/screenshots/basic-dark.png" width="160"></a><br>Dark</td>
<td align="center"><a href="docs/screenshots/retro-dark.png"><img src="docs/screenshots/retro-dark.png" width="160"></a><br>Retro Dark</td>
<td align="center"><a href="docs/screenshots/neon.png"><img src="docs/screenshots/neon.png" width="160"></a><br>Neon</td>
<td align="center"><a href="docs/screenshots/iceberg.png"><img src="docs/screenshots/iceberg.png" width="160"></a><br>Iceberg</td>
<td align="center"><a href="docs/screenshots/panda.png"><img src="docs/screenshots/panda.png" width="160"></a><br>Panda</td>
<td align="center"><a href="docs/screenshots/peacock.png"><img src="docs/screenshots/peacock.png" width="160"></a><br>Peacock</td>
</tr></table>

## Install

Windows, from the [releases](https://github.com/anubhab001/rill/releases):

- Installer: `rill-setup-27.exe`
- Portable: `rill-portable-27.exe`

Debian and Ubuntu take the package from an apt source, added with these lines:

```bash
curl -fsSL https://anubhab001.github.io/packages/packages-archive-keyring.gpg | sudo tee /usr/share/keyrings/packages-archive-keyring.gpg > /dev/null
echo "deb [signed-by=/usr/share/keyrings/packages-archive-keyring.gpg] https://anubhab001.github.io/packages/apt stable main" | sudo tee /etc/apt/sources.list.d/packages.list
sudo apt update && sudo apt install rill
```

Fedora takes it from a dnf repository, added with these lines:

```bash
sudo curl -fsSL -o /etc/yum.repos.d/packages.repo https://anubhab001.github.io/packages/packages.repo
sudo dnf install rill
```

The releases carry the same as .deb, .rpm and AppImage files. A source installation (Python 3.9 or later) is `pip install .`, after which `rill` starts it.

<!-- edition: remote -->
Rill Remote (the package rill-remote; the files `rill-remote-setup-27.exe` as installer and `rill-remote-portable-27.exe` as portable) adds remote locations over SFTP; they are described in [docs/REMOTE.md](docs/REMOTE.md). A source installation takes them with `pip install ".[remote]"`.

<!-- edition: end -->
## Usage

- `rill` opens the window; `rill FOLDER` opens it at a folder; `rill --version` prints the version.
- A click on a folder opens it beside the last; Enter, Backspace and Alt+Up open, go back and go up.
- Ctrl+T opens a tab and Ctrl+W closes it; Ctrl+F searches and F2 renames.
- Ctrl+C, Ctrl+X and Ctrl+V copy, move and paste in the background, each as a row of the status line with its progress.
- Ctrl+` opens a terminal pane in the folder shown; Settings holds themes, mouse and behavior.

Every key is listed in [docs/KEYS.md](docs/KEYS.md) and under Help > Keyboard shortcut (F1). Features are in [docs/FEATURES.md](docs/FEATURES.md). The manual is [rill-manual-27.pdf](https://github.com/anubhab001/rill/releases/download/Version-27/rill-manual-27.pdf).

## License

MIT

## Acknowledgement

Folder and star icons from [Openclipart](https://openclipart.org/detail/354572/yellow-folder-icon) ([star](https://openclipart.org/detail/188942/star-pictogram)), public domain; the panda of the Panda theme's progress is drawn on an outline by Margot Michaud ([PhyloPic](https://www.phylopic.org/images/887ea34b-b62a-4126-9e98-434d6000dd0c/ailuropoda-melanoleuca), CC0 1.0).

Created with Anthropic's Claude.
