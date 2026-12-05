"""The emoji picker for badges: A grid of emoji found by name (or one typed or pasted in). Left out: Filled circles and other near-solid shapes (they read as the badge shapes themselves), and contested symbols and flags (of flags, countries' and the chequered one only)."""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLineEdit,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

# (emoji, the words it is found by)
EMOJI = [
    ("⭐", "star"), ("🌟", "glowing star"), ("✨", "sparkles"), ("❤️", "heart love"), ("💡", "idea bulb light"),
    ("📌", "pin pushpin"), ("📍", "pin location"), ("🔖", "bookmark tag"), ("🏷️", "label tag"), ("📎", "paperclip clip"),
    ("📁", "folder"), ("📂", "open folder"), ("🗂️", "dividers index"), ("📄", "page document"), ("📝", "memo note write"),
    ("📚", "books library"), ("📖", "book read"), ("🧾", "receipt bill"), ("📊", "chart bar"), ("📈", "chart up growth"),
    ("📉", "chart down"), ("🗃️", "card box archive"), ("🗄️", "cabinet files"), ("📦", "package box parcel"), ("🧳", "luggage suitcase travel"),
    ("💼", "briefcase work"), ("🎓", "graduation study course"), ("🧪", "test tube lab experiment"), ("🔬", "microscope science"), ("🔭", "telescope"),
    ("🧮", "abacus count"), ("💻", "laptop computer"), ("🖥️", "desktop computer"), ("⌨️", "keyboard"), ("🖨️", "printer print"),
    ("📷", "camera photo"), ("🎥", "film camera video"), ("🎬", "clapper movie"), ("🎵", "music note"), ("🎧", "headphones audio"),
    ("🎨", "palette art paint"), ("🖌️", "brush paint"), ("✏️", "pencil"), ("🖊️", "pen"), ("📐", "ruler triangle"),
    ("🔑", "key"), ("🔒", "lock locked"), ("🔓", "unlock open"), ("🛡️", "shield safe"), ("⚙️", "gear settings"),
    ("🔧", "wrench tool"), ("🔨", "hammer tool"), ("🧰", "toolbox tools"), ("🧩", "puzzle piece"), ("🔗", "link chain"),
    ("⏰", "alarm clock"), ("⏳", "hourglass time wait"), ("📅", "calendar date"), ("🗓️", "calendar spiral"), ("🕒", "clock three"),
    ("🚀", "rocket launch"), ("✈️", "airplane travel flight"), ("🚗", "car"), ("🚲", "bicycle bike"), ("🏠", "house home"),
    ("🏢", "office building"), ("🏫", "school"), ("🏥", "hospital"), ("🏖️", "beach holiday"), ("⛰️", "mountain"),
    ("🌍", "earth world globe"), ("🌙", "moon night"), ("☀️", "sun day"), ("⛅", "cloud sun weather"), ("❄️", "snowflake cold"),
    ("🔥", "fire hot"), ("💧", "drop water"), ("🌱", "seedling plant grow"), ("🌳", "tree"), ("🍁", "maple leaf"),
    ("🌸", "blossom flower"), ("🌻", "sunflower"), ("🍀", "clover luck"), ("🍎", "apple fruit"), ("☕", "coffee tea"),
    ("🍕", "pizza food"), ("🎂", "cake birthday"), ("🎁", "gift present"), ("🎉", "party celebrate"), ("🏆", "trophy win"),
    ("🥇", "medal first gold"), ("🎯", "target goal"), ("⚽", "football soccer"), ("🏀", "basketball"), ("♟️", "chess pawn"),
    ("🎮", "game controller"), ("🎲", "die dice game"), ("🐼", "panda"), ("🐯", "tiger"), ("🦚", "peacock"),
    ("🐱", "cat"), ("🐶", "dog"), ("🐦", "bird"), ("🐝", "bee honey"), ("🦋", "butterfly"),
    ("🐢", "turtle slow"), ("🐙", "octopus"), ("💎", "gem diamond"), ("💰", "money bag"), ("💳", "card payment"),
    ("✅", "check done tick"), ("☑️", "check box"), ("❗", "exclamation important"), ("❓", "question"), ("⚠️", "warning"),
    ("🚧", "construction work in progress"), ("♻️", "recycle"), ("☮️", "peace"), ("☯️", "yin yang"), ("♾️", "infinity"),
    ("🔔", "bell notify"), ("📣", "megaphone announce"), ("💬", "speech chat"), ("✉️", "envelope mail"), ("📮", "postbox mail"),
    ("👍", "thumbs up good"), ("👀", "eyes look"), ("🧠", "brain think"), ("💪", "strong"), ("🙏", "thanks please"),
    ("🏁", "chequered flag finish"), ("🇮🇳", "flag india"), ("🇧🇩", "flag bangladesh"), ("🇸🇪", "flag sweden"), ("🇯🇵", "flag japan"),
    ("🇰🇷", "flag korea"), ("🇬🇧", "flag united kingdom"), ("🇺🇸", "flag united states"), ("🇫🇷", "flag france"), ("🇩🇪", "flag germany"),
    ("🇸🇬", "flag singapore"), ("🇨🇳", "flag china"), ("🇨🇿", "flag czechia"), ("🇮🇩", "flag indonesia"), ("🇦🇺", "flag australia"),
]


class EmojiPicker(QDialog):
    """Search by name, or type and paste one; a click picks (or unpicks)
    an emoji, and several may be picked; Alright takes them."""

    def __init__(self, parent=None, make_button=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Emoji")
        self.chosen: list[str] = []
        lay = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Name")
        self.search.setClearButtonEnabled(True)
        lay.addWidget(self.search)
        self._grid_host = QWidget()
        self._grid = QGridLayout(self._grid_host)
        self._grid.setSpacing(2)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._grid_host)
        scroll.setMinimumSize(380, 260)
        lay.addWidget(scroll, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._typed)
        buttons.rejected.connect(self.reject)
        if make_button is not None:  # the window's own manner: icon, text or both
            make_button(buttons.button(QDialogButtonBox.Ok), "check")
            make_button(buttons.button(QDialogButtonBox.Cancel), "close")
        lay.addWidget(buttons)
        self.search.textChanged.connect(self._fill)
        self.search.returnPressed.connect(self._typed)
        self._fill("")

    def _fill(self, text: str) -> None:
        while self._grid.count():
            w = self._grid.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        words = text.strip().lower()
        shown = [(e, n) for e, n in EMOJI if not words or all(w in n for w in words.split()) or words == e]
        for k, (e, name) in enumerate(shown):
            b = QToolButton()
            b.setText(e)
            b.setToolTip(name.split()[0].capitalize())
            b.setAutoRaise(True)
            b.setCheckable(True)
            b.setChecked(e in self.chosen)
            f = b.font()
            f.setPointSize(16)
            b.setFont(f)
            b.setFixedSize(40, 40)
            b.toggled.connect(lambda on, e=e: self._pick(e, on))
            self._grid.addWidget(b, k // 9, k % 9)

    def _pick(self, e: str, on: bool) -> None:
        if on and e not in self.chosen:
            self.chosen.append(e)
        elif not on and e in self.chosen:
            self.chosen.remove(e)

    def _typed(self) -> None:
        """Alright or Enter: The emoji typed or pasted in the box, else the only one the search left."""
        text = self.search.text().strip()
        words = text.lower()
        shown = [e for e, n in EMOJI if words and all(w in n for w in words.split())]
        if text and not text.isascii():
            self.chosen.append(text[:4])
        elif not self.chosen and len(shown) == 1:
            self.chosen.append(shown[0])
        if self.chosen:
            self.accept()


def style_button(button, name: str) -> None:
    """A dialog's button as the status line's are (Settings: button_style, button_colors): its icon (a tick, a cross), its word, or both."""
    from PySide6.QtGui import QColor, QIcon, QPainter, QPalette
    from PySide6.QtWidgets import QApplication

    from . import icons, theme

    settings = theme.load_settings()
    style = settings.get("button_style", "icon")
    word = button.text().replace("&", "")
    button.setToolTip(word)
    if style == "text":
        return
    ink = icons.ink_for(QApplication.palette())
    icon = icons.icon(name, ink)
    if settings.get("button_colors", "colorful") == "colorful":
        dark = QApplication.palette().color(QPalette.Window).lightness() < 110
        color = QColor({("check", False): "#2f8f52", ("check", True): "#62d08e",
                        ("close", False): "#c4423a", ("close", True): "#ff7a6e"}[(name, dark)])
        pix = icon.pixmap(24, 24)
        p = QPainter(pix)
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)
        p.fillRect(pix.rect(), color)
        p.end()
        icon = QIcon(pix)
    button.setIcon(icon)
    if style == "icon":
        button.setText("")
        button.setFixedSize(40, 28)


def pick_emoji(parent=None, make_button=None) -> list[str]:
    """The emoji picked, in order; those a badge does not take (filled circles, contested flags) are left out without a word."""
    from .sidebar import emoji_refused

    dlg = EmojiPicker(parent, make_button or style_button)
    if not dlg.exec():
        return []
    return [e for e in dlg.chosen if not emoji_refused(e)]
