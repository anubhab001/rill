"""Terminal (View > Pane > Terminal): A real terminal in a pane, opened in the folder shown. Windows' pseudo-console (ConPTY, through pywinpty) runs the shell, and a terminal emulator (pyte) keeps its screen, so full-screen programs (vi, nano, less, htop over ssh) work as in any terminal. The shell is PowerShell unless Options names another.
"""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QEvent, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QFont, QFontMetrics, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit, QVBoxLayout, QWidget

# Keys -> what a terminal sends for them.
_KEYS = {
    Qt.Key_Return: "\r", Qt.Key_Enter: "\r", Qt.Key_Backspace: "\x7f", Qt.Key_Tab: "\t", Qt.Key_Escape: "\x1b",
    Qt.Key_Up: "\x1b[A", Qt.Key_Down: "\x1b[B", Qt.Key_Right: "\x1b[C", Qt.Key_Left: "\x1b[D",
    Qt.Key_Home: "\x1b[H", Qt.Key_End: "\x1b[F", Qt.Key_Delete: "\x1b[3~", Qt.Key_PageUp: "\x1b[5~", Qt.Key_PageDown: "\x1b[6~",
    Qt.Key_Insert: "\x1b[2~", Qt.Key_F1: "\x1bOP", Qt.Key_F2: "\x1bOQ", Qt.Key_F3: "\x1bOR", Qt.Key_F4: "\x1bOS",
}


class _Reader(QThread):
    got = Signal(str)

    def __init__(self, proc) -> None:
        super().__init__()
        self.proc = proc

    def run(self) -> None:
        while self.proc.isalive():
            try:
                data = self.proc.read(4096)
            except EOFError:
                break
            except Exception:
                break
            if data:
                self.got.emit(data)


class _Screen(QPlainTextEdit):
    """Shows the emulator's screen; every key goes to the shell."""

    typed = Signal(str)

    def event(self, event) -> bool:
        """Ctrl+letter belongs to the shell (Ctrl+D ends input, Ctrl+W deletes a word), not to the window's keys of the same name; Ctrl+Shift+C and Ctrl+Shift+V copy and paste. The window's keys with Alt, Shift, or no letter (Ctrl+`, F6, Ctrl+Tab) still work here."""
        if event.type() == QEvent.ShortcutOverride:
            mods = event.modifiers()
            if mods & Qt.ControlModifier and not mods & Qt.AltModifier and Qt.Key_A <= event.key() <= Qt.Key_Z                     and (not mods & Qt.ShiftModifier or event.key() in (Qt.Key_C, Qt.Key_V)):
                event.accept()
                return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:
        mods = event.modifiers()
        if mods & Qt.ControlModifier and Qt.Key_A <= event.key() <= Qt.Key_Z:
            if mods & Qt.ShiftModifier and event.key() == Qt.Key_C:
                self.copy()
                return
            if mods & Qt.ShiftModifier and event.key() == Qt.Key_V:
                from PySide6.QtGui import QGuiApplication

                self.typed.emit(QGuiApplication.clipboard().text())
                return
            self.typed.emit(chr(event.key() - Qt.Key_A + 1))  # Ctrl+C -> \x03 ...
            return
        if event.key() in _KEYS:
            self.typed.emit(_KEYS[event.key()])
            return
        if event.text():
            self.typed.emit(event.text())

    def focusNextPrevChild(self, nxt: bool) -> bool:
        return False  # Tab belongs to the shell here


class TerminalPane(QWidget):
    def __init__(self, folder: str, shell: str | None = None, parent=None) -> None:
        super().__init__(parent)
        import pyte

        self.view = _Screen()
        self.view.setReadOnly(False)
        self.view.setUndoRedoEnabled(False)
        self.view.setLineWrapMode(QPlainTextEdit.NoWrap)
        f = QFont("Cascadia Mono")
        if not f.exactMatch():
            f = QFont("Consolas")
        f.setStyleHint(QFont.Monospace)
        f.setPointSize(10)
        self.view.setFont(f)
        self.view.setStyleSheet("QPlainTextEdit { background: #0c0c0c; color: #cccccc; border: none; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.view)
        self.cols, self.rows = 100, 24
        self.screen = pyte.Screen(self.cols, self.rows)
        self.stream = pyte.Stream(self.screen)
        self.proc = None
        self._start(folder, shell)
        self._dirty = False
        self._paint_clock = QTimer(self)
        self._paint_clock.timeout.connect(self._paint)
        self._paint_clock.start(30)

    def _start(self, folder: str, shell: str | None) -> None:
        if sys.platform != "win32":
            self.view.setPlainText("The terminal pane runs on Windows (ConPTY).")
            return
        from winpty import PtyProcess

        cmd = shell or os.environ.get("TABBEDFM_SHELL") or "powershell.exe -NoLogo"
        self.proc = PtyProcess.spawn(cmd, cwd=folder, dimensions=(self.rows, self.cols))
        self.reader = _Reader(self.proc)
        self.reader.got.connect(self._feed)
        self.reader.start()
        self.view.typed.connect(self._write)

    def _write(self, text: str) -> None:
        if self.proc is not None and self.proc.isalive():
            self.proc.write(text)

    def _feed(self, data: str) -> None:
        self.stream.feed(data)
        self._dirty = True

    def _paint(self) -> None:
        if not self._dirty:
            return
        self._dirty = False
        lines = [line.rstrip() for line in self.screen.display]
        self.view.setPlainText("\n".join(lines))
        # The cursor where the shell has it.
        c = self.view.textCursor()
        c.movePosition(QTextCursor.Start)
        c.movePosition(QTextCursor.Down, QTextCursor.MoveAnchor, self.screen.cursor.y)
        c.movePosition(QTextCursor.StartOfLine)
        line_len = len(lines[self.screen.cursor.y]) if self.screen.cursor.y < len(lines) else 0
        c.movePosition(QTextCursor.Right, QTextCursor.MoveAnchor, min(self.screen.cursor.x, line_len))
        self.view.setTextCursor(c)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        fm = QFontMetrics(self.view.font())
        cols = max(20, (self.view.viewport().width() - 8) // max(fm.horizontalAdvance("M"), 1))
        rows = max(5, (self.view.viewport().height() - 8) // max(fm.lineSpacing(), 1))
        if (cols, rows) != (self.cols, self.rows):
            self.cols, self.rows = cols, rows
            self.screen.resize(rows, cols)
            if self.proc is not None and self.proc.isalive():
                self.proc.setwinsize(rows, cols)
            self._dirty = True

    def go_to(self, folder: str) -> None:
        """The shell changes to the folder shown (Set-Location / cd)."""
        self._write(f'cd "{folder}"\r')

    def close_shell(self) -> None:
        if self.proc is not None and self.proc.isalive():
            try:
                self.proc.terminate(force=True)
            except Exception:
                pass
