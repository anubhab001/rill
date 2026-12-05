"""Copy, paste with a name taken (Keep both), delete and permanent delete, answered through the status line as a user would."""
import sys
import time

from PySide6.QtCore import QStandardPaths


def test_paste_keep_both_delete_and_erase(tmp_path) -> None:
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill import theme as T
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    for n in ("a.txt", "b.txt", "c.txt"):
        (src / n).write_text(n * 100)
    T.save_settings({"confirm_delete": True, "confirm_permanent": True, "ask_in": "status line", "session": None, "at_start": "home",
                     "on_clash": "ask"})
    w = MainWindow(str(src))
    w.show()

    def pump(seconds=0.4):
        t = time.time()
        while time.time() - t < seconds:
            app.processEvents()
            time.sleep(0.01)

    def settle():
        for _ in range(100):
            if not v._rows:
                return
            pump(0.1)

    pump(0.8)
    v = w._active_view()
    v.navigate(str(src / "a.txt"))
    pump()
    v._copy_current()
    v.navigate(str(dst))
    pump()
    v._paste()
    settle()
    v._paste()  # the name is taken now
    pump(0.6)
    st = v.status
    st._q_choice.setCurrentIndex(st._q_choice.findText("Keep both"))
    st._q_ok.click()
    settle()
    # Until the second copy has really ended (it may start a moment after the click): at most ten seconds.
    for _ in range(100):
        if sorted(p.name for p in dst.iterdir()) == ["a (2).txt", "a.txt"]:
            break
        pump(0.1)
    assert sorted(p.name for p in dst.iterdir()) == ["a (2).txt", "a.txt"]
    v.navigate(str(src / "b.txt"))
    pump()
    v._delete_current()
    pump()
    st._q_ok.click()
    pump()
    v.navigate(str(src / "c.txt"))
    pump()
    v._delete_current(permanent=True)
    pump()
    st._q_ok.click()
    pump()
    assert sorted(p.name for p in src.iterdir()) == ["a.txt"]
    w._closing = True
    w.close()
