"""The question on closing a window of several tabs: its title and text, the check box Asking every time (ticked at first), the stored setting."""
import sys

import pytest
from PySide6.QtCore import QStandardPaths


def _window(tmp_path):
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill import theme as T
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    T.save_settings({"theme": "Basic Light", "session": None, "at_start": "home"})
    T.apply_theme(app, "Basic Light")
    w = MainWindow(str(tmp_path / "a"))
    w._open_new_tab(str(tmp_path / "b"))
    return w


@pytest.mark.parametrize("untick,expect", [(False, True), (True, False)])
def test_the_question_and_its_check_box(tmp_path, monkeypatch, untick, expect) -> None:
    from PySide6.QtWidgets import QMessageBox

    w = _window(tmp_path)
    w._settings["confirm_close"] = True
    seen = {}

    def ask(box):
        seen["title"], seen["text"] = box.windowTitle(), box.text()
        seen["box"] = box.checkBox().text()
        seen["ticked"] = box.checkBox().isChecked()
        seen["buttons"] = sorted(b.text().replace("&", "") for b in box.buttons())
        if untick:
            box.checkBox().setChecked(False)
        next(b for b in box.buttons() if b.text().replace("&", "") == "Close window").click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", ask)
    monkeypatch.setattr(type(w), "_save_setting", lambda self, k, v: self._settings.__setitem__(k, v))
    w.close()
    assert seen["title"] == "Closing 2-tab window" and seen["text"] == "This window has 2 tabs open."
    assert seen["box"] == "Asking every time" and seen["ticked"] is True
    assert seen["buttons"] == ["Close this tab only", "Close window", "Keep open"]
    assert w._settings["confirm_close"] is expect
    w._settings["confirm_close"] = False  # the teardown closes without a question


def test_the_file_menu_commands_are_nouns(tmp_path) -> None:
    w = _window(tmp_path)
    w._settings["confirm_close"] = False
    texts = [a.text() for m in w.menuBar().findChildren(type(w.menuBar().addMenu("x"))) for a in m.actions()]
    assert "Closing tab" in texts and "Closing window" in texts
    assert "Close tab" not in texts and "Close window" not in texts
