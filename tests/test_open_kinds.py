"""An archive opened becomes a folder in a new tab (unpacked once per version); a shortcut opens where it points."""

import os
import zipfile

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication


def test_archive_and_shortcut_open_in_tabs(tmp_path):
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication([])
    from rill import theme
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    theme.save_settings({**theme.DEFAULTS, "language": "en-US"}, theme.ensure_exists())
    z = tmp_path / "pack.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("inside/a.txt", "hello")
    w = MainWindow(str(tmp_path), rooted=True)
    n = w._n_tabs()
    w._open_file(str(z))
    assert w._n_tabs() == n + 1
    shown = w.tabs.widget(w._n_tabs() - 1).current_folder_path()
    assert (os.path.join(shown, "inside", "a.txt")) and os.path.isfile(os.path.join(shown, "inside", "a.txt"))
    from rill import shell_ops

    assert shell_ops.browse_archive(str(z)) == shell_ops.browse_archive(str(z))  # once per version
    target = tmp_path / "far" / "away"
    target.mkdir(parents=True)
    link = shell_ops.make_shortcut(str(target), str(tmp_path))
    w._open_file(str(link))
    assert w._n_tabs() == n + 2
    assert os.path.normcase(w.tabs.widget(w._n_tabs() - 1).current_folder_path()) == os.path.normcase(str(target))
    w.close()
