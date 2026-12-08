# Quick guide

## Editions

- Rill is the file browser: the cascade of columns, tabs, branches, places, themes, the clipboard window and the terminal pane.
<!-- edition: remote -->
- Rill Remote has all of that, and adds remote places over SFTP, with their own tabs, windows and server numbers.
<!-- edition: end -->

## Places

- A local place is a folder on this computer. The sidebar lists the drives, the home folder and the folders pinned there.
<!-- edition: remote -->
- A remote place is a folder on another computer, reached over SFTP. File > Remote connection opens the saved places and a quick-connect field taking `user@host`. A remote place opens in a tab or in a window of its own, as Settings > Layout says. [REMOTE.md](REMOTE.md) describes passwords, keys and host keys.
- Each server has a number, 1 to 99, for the session. The same server shows the same number in every tab and window. The number stands after the name on the tab and in the title, on the clipboard mark in the toolbar, and faintly behind the list in themes with a plain background. A tooltip on the toolbar button gives the name, host and user.

![A remote tab](screenshots/remote.png)
- Copying between a local tab and a remote tab, or between two remote tabs, works as between two local tabs: Ctrl+C, Ctrl+V, or drag and drop. Each copy is a row of the status line, and the clipboard mark shows an arrow down for work coming in and an arrow up for work going out.
<!-- edition: end -->

## Use

- `rill` opens the window, `rill FOLDER` opens it at a folder, and `rill --version` prints the version.
- A click on a folder opens it beside the last. Enter opens, Backspace goes back, Alt+Up goes up.
- Ctrl+T opens a tab and Ctrl+W closes it. Ctrl+F searches and F2 renames.
- Ctrl+C, Ctrl+X and Ctrl+V copy, move and paste in the background, each as a row of the status line with its progress.
- Ctrl+` opens a terminal pane in the folder shown. Right-click menus hold Opening in terminal and Showing in Explorer (in a file manager on Linux).
- Settings holds themes, mouse and behavior. Every theme keeps its own choices, and a window keeps the theme it was given.
- [KEYS.md](KEYS.md) lists every key, also under Help > Keyboard shortcut (F1). [FEATURES.md](FEATURES.md) lists the features.

## Settings

- The settings are one file, `theme.yaml`, in a folder named `rill` inside the per-user application configuration folder of the system.
- Portable and installed builds read and write the same file, so a switch between them keeps the settings.
- Deleting the file returns every choice to its default.

## Installation

Release files are at [github.com/anubhab001/rill/releases](https://github.com/anubhab001/rill/releases). The names below are of Version 28.

### Windows

- Installer: `rill-setup-28.exe` puts the program in Program Files, makes a Start menu entry and an uninstaller, and offers a desktop icon.
- Portable: `rill-portable-28.exe` is one file that runs from any folder and installs nothing.
<!-- edition: remote -->
- With remote places: `rill-remote-setup-28.exe` and `rill-remote-portable-28.exe`.
<!-- edition: end -->

### Linux

- Debian and Ubuntu: `sudo apt install ./rill_28_amd64.deb` (`arm64` on ARM computers).
- Fedora: `sudo dnf install ./rill-28-1.x86_64.rpm` (`aarch64` on ARM computers).
- AppImage: `chmod +x rill-28-x86_64.AppImage`, then run it; no installation.
<!-- edition: remote -->
- With remote places: the same names with `rill-remote` in place of `rill`.
<!-- edition: end -->

### From source

- Python 3.9 or later: `pip install .`, then `rill`.
<!-- edition: remote -->
- With remote places: `pip install ".[remote]"`.
<!-- edition: end -->
