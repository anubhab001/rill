# Quick guide

## Editions

- Rill is the file browser: the cascade of columns, tabs, branches, places, themes, the clipboard window, the terminal pane and private windows.
<!-- edition: remote -->
- Rill Remote has all of that, and adds remote places over SFTP, with their own tabs, windows and server numbers.
<!-- edition: end -->

## Public and private window

- Public window keeps Recent, a history and the last operation, and files copy with their metadata.
- Private window (File > New private window, Ctrl+Shift+P) keeps none of that, wears its theme turned over, and closes without asking. Files that leave it lose their metadata in the copy: pictures (Exif, XMP, IPTC), documents (author, company, properties), sound tags, and on Windows the mark of the download source. The dates of a copy are chosen in Settings > Layout > Private window: unspecified, fixed, random in a range, the time of the copy, or Keep original time.

![A private window](screenshots/private.png)

## Places

- Local place is a folder on this computer. The sidebar lists the drives, the home folder and the folders pinned there.
<!-- edition: remote -->
- Remote place is a folder on another computer, reached over SFTP. File > Remote connection opens the saved places and a quick-connect field taking `user@host`. A remote place opens in a tab or in a window of its own, as Settings > Layout says. [REMOTE.md](REMOTE.md) describes passwords, keys and host keys.
- Each server has a number, 1 to 99, for the session. The same server shows the same number in every tab and window. The number stands after the name on the tab and in the title, on the clipboard mark in the toolbar (above the arrow that shows a transfer), and faintly behind the list in themes with a plain background. Settings > Remote chooses where it shows, its size, and what a local place shows (0 or nothing). A tooltip on the toolbar button gives the name, host and user.

![A remote tab](screenshots/remote.png)
- Downloads stay inside the chosen folder; names that could point elsewhere are made safe. Programs and scripts from a server open only after a question. Folder links on a server are not followed. Downloads stop at the announced size. Old SHA-1 RSA and DSS keys are not accepted.
- Copying between a local tab and a remote tab, or between two remote tabs, works as between two local tabs: Ctrl+C, Ctrl+V, or drag and drop. Each copy is a row of the status line, and the clipboard mark shows an arrow down for work coming in and an arrow up for work going out.
<!-- edition: end -->

## Use

- `rill` opens the window, `rill FOLDER` opens it at a folder, and `rill --version` prints the version.
- Click on a folder opens it beside the last. Enter opens, Backspace goes back, Alt+Up goes up.
- Ctrl+T opens a tab and Ctrl+W closes it. Ctrl+F searches and F2 renames.
- Ctrl+C, Ctrl+X and Ctrl+V copy, move and paste in the background, each as a row of the status line with its progress.
- Ctrl+` opens a terminal pane in the folder shown. Right-click menus hold Opening in terminal and Showing in Explorer (in a file manager on Linux).
- Settings holds themes, mouse and behavior. Every theme keeps its own choices, and a window keeps the theme it was given.
- [CUSTOMIZE.md](CUSTOMIZE.md) shows every option of the look, the private window and the server number.
- [KEYS.md](KEYS.md) lists every key, also under Help > Keyboard shortcut (F1). [FEATURES.md](FEATURES.md) lists the features.

## View and Settings

- View holds what is shown, for this window, and takes effect at once: Theme (with its variant), Cascade direction, Pane (the sections of the pane of places), the three bars (Toolbar, Menu bar, Status line), Information panel, Sorting, Grouping, Show (Hidden item, File extension, Item count and size, Tooltips with size and date) and Snap.
- Settings holds the lasting preferences, for every window: Language, Look (fonts, colors, chevron colors, icon pack, progress color, transparency), Layout, Mouse, Behavior, Feature, Key, Sound, the configuration and theme files, and Reset.
- A switch that must be in both is the same switch with the same name: Information panel (View, F11) and Settings > Feature > Information panel are one setting, and the menu's tick follows the other. Where the status line stands (in the window or of its own) is Settings > Layout > Status line in; showing or hiding it is View > Status line.
- Spacing is Compact, Regular or Spacious in View > Theme (with the theme's letters) and in Settings > Layout; both write the same setting.

## Settings

- Settings are one file, `theme.yaml`, in a folder named `rill` inside the per-user application configuration folder of the system.
- Portable and installed builds read and write the same file, so a switch between them keeps the settings.
- Deleting the file returns every choice to its default.

## Installation

Release files are at [github.com/anubhab001/rill/releases](https://github.com/anubhab001/rill/releases). The names below are of Version 29.

### Windows

- Installer: `rill-setup-30.exe` puts the program in Program Files, makes a Start menu entry and an uninstaller, and offers a desktop icon.
- Portable: `rill-portable-30.exe` is one file that runs from any folder and installs nothing.
<!-- edition: remote -->
- With remote places: `rill-remote-setup-30.exe` and `rill-remote-portable-30.exe`.
<!-- edition: end -->

### Linux

- Debian and Ubuntu: `sudo apt install ./rill_30_amd64.deb` (`arm64` on ARM computers).
- Fedora: `sudo dnf install ./rill-30-1.x86_64.rpm` (`aarch64` on ARM computers).
- AppImage: `chmod +x rill-30-x86_64.AppImage`, then run it; no installation.
<!-- edition: remote -->
- With remote places: the same names with `rill-remote` in place of `rill`.
<!-- edition: end -->

### From source

- Python 3.9 or later: `pip install .`, then `rill`.
<!-- edition: remote -->
- With remote places: `pip install ".[remote]"`.
<!-- edition: end -->
