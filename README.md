# Rill

A file browser built around the cascade: each folder opens beside the last (Miller columns, as in macOS Finder), left to right, right to left or top to bottom, with tabs, branches and a pane of places. It runs on Windows and Linux.

![Light](docs/screenshots/light.png)

![Peacock](docs/screenshots/peacock.png)

## Install

Windows: an installer or a portable executable from the [releases](https://github.com/anubhab001/rill/releases). Linux, Debian and Ubuntu:

```bash
curl -fsSL https://anubhab001.github.io/rill/rill-archive-keyring.gpg | sudo tee /usr/share/keyrings/rill-archive-keyring.gpg > /dev/null
echo "deb [signed-by=/usr/share/keyrings/rill-archive-keyring.gpg] https://anubhab001.github.io/rill/apt stable main" | sudo tee /etc/apt/sources.list.d/rill.list
sudo apt update && sudo apt install rill
```

Fedora:

```bash
sudo curl -fsSL -o /etc/yum.repos.d/rill.repo https://anubhab001.github.io/rill/rill.repo
sudo dnf install rill
```

The releases carry the same as .deb, .rpm and AppImage files. From source (Python 3.9 or later): `pip install .` and `rill`.

<!-- edition: remote -->
Rill Remote (the package rill-remote, and the files with remote in their names) adds remote locations over SFTP; see [docs/REMOTE.md](docs/REMOTE.md). From source, `pip install ".[remote]"` adds it.

<!-- edition: end -->
## Usage

- `rill` opens the window; `rill FOLDER` opens it at a folder; `rill --version` prints the version.
- A click on a folder opens it beside the last; Enter, Backspace and Alt+Up open, go back and go up.
- Ctrl+T opens a tab and Ctrl+W closes it; Ctrl+F searches and F2 renames.
- Ctrl+C, Ctrl+X and Ctrl+V copy, move and paste in the background, each as a row of the status line with its progress.
- Ctrl+` opens a terminal pane in the folder shown; Settings holds themes, mouse and behavior.

Every key is listed in [docs/KEYS.md](docs/KEYS.md) and under Help > Keyboard shortcut (F1). Features are in [docs/FEATURES.md](docs/FEATURES.md), the manual in docs/manual/manual.pdf.

## License

MIT, see [LICENSE](LICENSE). Folder and star icons from [Openclipart](https://openclipart.org/detail/354572/yellow-folder-icon) ([star](https://openclipart.org/detail/188942/star-pictogram)), public domain; the panda of the Panda theme's progress is drawn on an outline by Margot Michaud ([PhyloPic](https://www.phylopic.org/images/887ea34b-b62a-4126-9e98-434d6000dd0c/ailuropoda-melanoleuca), CC0 1.0).

Created with Anthropic's Claude.
