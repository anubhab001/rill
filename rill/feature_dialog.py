"""Settings > Feature...: The settings of Rill 30 drawn from the table in settings30.py, one tab for each group. A choice is saved at once; a limit is a number or Auto (the value in effect is shown); a timing left empty takes the theme's own."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import limits, settings30, theme
from .i18n import t


class FeatureDialog(QDialog):
    def __init__(self, settings: dict, save, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Feature"))
        self.setSizeGripEnabled(True)
        self._settings, self._save = settings, save
        self._theme = theme.load_theme()
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        for title, specs in settings30.GROUPS:
            if title in settings30.SHOWN_ELSEWHERE:
                continue  # drawn in Settings > Layout
            page = QWidget()
            form = QFormLayout(page)
            for spec in specs:
                w = self._widget(spec)
                if w is not None:
                    form.addRow(t(spec.label), w)
            tabs.addTab(page, t(title))
        lay.addWidget(tabs)
        buttons = QDialogButtonBox(QDialogButtonBox.Close | QDialogButtonBox.Reset)
        buttons.rejected.connect(self.accept)
        buttons.button(QDialogButtonBox.Reset).clicked.connect(self._reset)
        lay.addWidget(buttons)
        self._widgets: dict = {}

    def _set(self, key, value) -> None:
        self._settings[key] = value
        self._save(key, value)
        if key == "info_panel":
            for v in getattr(self.parent(), "_each_view", list)():
                v.toggle_info(bool(value))  # the View menu's tick follows (the window saves it)
        if key in ("name_fit", "name_widen_max", "column_width_px") and hasattr(self.parent(), "_rebuild_all_tabs"):
            from .file_view import _HorizontalMillerView

            _HorizontalMillerView.name_widen_max = int(self._settings.get("name_widen_max", 400))
            if key == "name_fit" and hasattr(self.parent(), "_apply_name_fit"):
                self.parent()._apply_name_fit()
            else:
                self.parent()._rebuild_all_tabs()
        if key == "check_boxes":
            from . import selection

            selection.State.boxes = str(value)
            for v in getattr(self.parent(), "_each_view", list)():
                v._repaint_lists()

    def _widget(self, spec):
        key, cur = spec.key, self._settings.get(spec.key, spec.default)
        if spec.kind == "bool":
            w = QCheckBox()
            w.setChecked(bool(cur))
            w.toggled.connect(lambda on, k=key: self._set(k, on))
        elif spec.kind == "choice":
            w = QComboBox()
            for label, value in spec.arg:
                w.addItem(t(label), value)
            w.setCurrentIndex(max(0, w.findData(cur)))
            w.currentIndexChanged.connect(lambda _i, k=key, w=w: self._set(k, w.currentData()))
        elif spec.kind == "int":
            lo, hi, unit = spec.arg
            w = QSpinBox()
            w.setRange(lo - 1 if spec.default is None else lo, hi)  # the lowest step stands for "the theme's own" where there is no number
            w.setSuffix(" " + t(unit))
            if spec.default is None:
                w.setSpecialValueText(t("Theme's own"))
                w.setValue(int(cur) if cur is not None else lo - 1)
                w.valueChanged.connect(lambda v, k=key, lo=lo: self._set(k, None if v < lo else v))
            else:
                w.setValue(int(cur))
                w.valueChanged.connect(lambda v, k=key: self._set(k, v))
        elif spec.kind == "limit":
            lo, hi, unit = limits.LIMITS[key][1:4]
            w = QSpinBox()
            w.setRange(lo - 1, hi)
            w.setSpecialValueText(t("Auto") + f" ({limits.get(key, self._settings)} {t(unit)})")
            w.setSuffix(" " + t(unit))
            w.setValue(lo - 1 if cur == "auto" else int(cur))
            w.valueChanged.connect(lambda v, k=key, lo=lo: self._set(k, "auto" if v < lo else v))
        elif spec.kind == "list":
            w = QPlainTextEdit("\n".join(str(x) for x in (cur or [])))
            w.setMaximumHeight(70)
            w.textChanged.connect(lambda k=key, w=w: self._set(k, [ln.strip() for ln in w.toPlainText().splitlines() if ln.strip()]))
        elif spec.kind == "text" and isinstance(spec.default, str):
            w = QLineEdit(str(cur or ""))
            w.editingFinished.connect(lambda k=key, w=w: self._set(k, w.text().strip()))
        else:
            return None  # a table (names, rules, searches): edited where it is made, or in the settings file
        w.setToolTip(t(spec.note))
        return w

    def _reset(self) -> None:
        for spec in (s for _t, specs in settings30.GROUPS for s in specs):
            self._set(spec.key, spec.default)
        self.accept()
