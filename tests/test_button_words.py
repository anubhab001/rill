"""Qt's own button words: Alright for OK, and every other word kept (a translator that answered "" for the rest left Close and Cancel blank)."""
import sys


def test_button_words() -> None:
    from PySide6.QtWidgets import QApplication, QDialogButtonBox

    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import install_button_words

    install_button_words(app)
    box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Close | QDialogButtonBox.Reset)
    words = {b.text().replace("&", "") for b in box.buttons()}
    assert words == {"Alright", "Cancel", "Close", "Reset"}
