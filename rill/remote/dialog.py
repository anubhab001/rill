"""The window of saved remote locations: choose one and connect, edit or remove it, or type an address in the quick-connect field."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from ..i18n import t, tid
from . import address
from .manager import Manager, manager


class RemoteDialog(QDialog):
    connect_requested = Signal(object)  # a Location
    connect_other_requested = Signal(object)  # a Location, in the other of tab and window

    def __init__(self, mgr: Manager | None = None, parent=None, other: str = "window") -> None:
        super().__init__(parent)
        self.other = other
        self.mgr = mgr or manager()
        self.setWindowTitle(t("Remote connection"))
        col = QVBoxLayout(self)
        self.quick = QLineEdit()
        self.quick.setPlaceholderText("user@host:port/folder")
        self.quick.returnPressed.connect(self._quick_connect)
        col.addWidget(QLabel(t("Address")))
        col.addWidget(self.quick)
        # Hosts of the user's ssh configuration: one choice fills the form (host, user, port, key) from the entry
        from .sftp import ssh_config_hosts

        self.config_hosts = QComboBox()
        names = ssh_config_hosts()
        self.config_hosts.addItem(t("Host in ssh configuration"), "")
        for n in names:
            self.config_hosts.addItem(n, n)
        self.config_hosts.setVisible(bool(names))
        self.config_hosts.activated.connect(self._pick_config_host)
        col.addWidget(self.config_hosts)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._show_item)
        self.list.itemDoubleClicked.connect(lambda _i: self._connect())
        col.addWidget(self.list, 1)
        form = QFormLayout()
        self.name, self.host, self.user, self.key, self.folder = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(22)
        pick = QPushButton("...")
        pick.setToolTip(t("Key file"))
        pick.clicked.connect(self._pick_key)
        keyrow = QHBoxLayout()
        keyrow.addWidget(self.key, 1)
        keyrow.addWidget(pick)
        for label, w in (("Name", self.name), ("Host", self.host), ("User", self.user), ("Folder", self.folder)):
            form.addRow(t(label), w)
        col.addLayout(form)
        # Advanced: kept with the saved location, shown on request
        self.more_btn = QPushButton(t("Advanced"))
        self.more_btn.setCheckable(True)
        col.addWidget(self.more_btn)
        self.more = QWidget()
        adv = QFormLayout(self.more)
        adv.setContentsMargins(0, 0, 0, 0)
        self.timeout, self.keepalive = QSpinBox(), QSpinBox()
        self.timeout.setRange(0, 600)
        self.timeout.setSpecialValueText(t("Settings' value"))
        self.timeout.setSuffix(" s")
        self.keepalive.setRange(-1, 600)
        self.keepalive.setSpecialValueText(t("Settings' value"))
        self.keepalive.setValue(-1)
        self.keepalive.setSuffix(" s")
        self.compression = QCheckBox(t("Compression"))
        self.require_pq = QCheckBox(t("Require post-quantum key exchange"))
        self.policy, self.jump = QComboBox(), QLineEdit()
        self.policy.addItem(t("Ask about unknown hosts"), "ask")
        self.policy.addItem(t("Refuse unknown hosts"), "strict")
        self.jump.setPlaceholderText("user@host:port")
        for label, w in (("Port", self.port), ("Key file", keyrow), ("Timeout", self.timeout),
                         ("Keep-alive", self.keepalive), ("Host key", self.policy), ("Jump host", self.jump)):
            adv.addRow(t(label), w)
        adv.addRow("", self.compression)
        adv.addRow("", self.require_pq)
        self.more.setVisible(False)
        self.more_btn.toggled.connect(self.more.setVisible)
        col.addWidget(self.more)
        buttons = QHBoxLayout()
        for text, fn in (("Connect", self._connect), ("Connect in window" if other == "window" else "Connect in tab", self._connect_other), ("Save", self._save), ("Remove", self._remove), ("Forget host key", self._forget),
                         ("Close", self.reject)):
            b = QPushButton(t(text))
            b.clicked.connect(fn)
            buttons.addWidget(b)
        col.addLayout(buttons)
        self.note = QLabel()
        self.note.setWordWrap(True)
        col.addWidget(self.note)
        self._fill()

    def _fill(self) -> None:
        self.list.clear()
        if not self.mgr.store.items:
            hint = QListWidgetItem(tid("remote_no_saved"))
            hint.setFlags(Qt.NoItemFlags)
            self.list.addItem(hint)
            return
        for loc in self.mgr.store.items:
            self.list.addItem(f"{loc.label()}    {loc.user + '@' if loc.user else ''}{loc.host}")
        if self.mgr.store.items:
            self.list.setCurrentRow(0)

    def _show_item(self, row: int) -> None:
        if not 0 <= row < len(self.mgr.store.items):
            return
        loc = self.mgr.store.items[row]
        self.name.setText(loc.name)
        self.host.setText(loc.host)
        self.port.setValue(loc.port)
        self.user.setText(loc.user)
        self.key.setText(loc.key_file)
        self.folder.setText(loc.folder)
        self.timeout.setValue(loc.timeout)
        self.keepalive.setValue(loc.keepalive)
        self.compression.setChecked(loc.compression)
        self.require_pq.setChecked(loc.require_pq)
        self.policy.setCurrentIndex(max(0, self.policy.findData(loc.host_key_policy)))
        self.jump.setText(loc.jump)

    def _pick_config_host(self, _i: int = 0) -> None:
        """The entry of ~/.ssh/config for the chosen name: the name stays in Host (it is looked up again when connecting), the rest fills the form."""
        from .sftp import ssh_config_for

        name = self.config_hosts.currentData()
        if not name:
            return
        cfg = ssh_config_for(name)
        self.name.setText(name)
        self.host.setText(name)
        self.user.setText(cfg.get("user", ""))
        self.port.setValue(int(cfg.get("port", 22) or 22))
        self.key.setText((cfg.get("identityfile") or [""])[0])
        self.jump.setText(cfg.get("proxyjump", ""))
        self.note.setText(t("Filled from the ssh configuration"))

    def _pick_key(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, t("Key file"))
        if f:
            self.key.setText(f)

    def location(self) -> address.Location | None:
        if not self.host.text().strip():
            return None
        host, user, port = self.host.text().strip(), self.user.text().strip(), self.port.value()
        typed = address.parse(host) if "@" in host or ":" in host else None  # user@host:port typed in the host field
        if typed is not None:
            host, user, port = typed.host, typed.user or user, typed.port if typed.port != 22 else port
        return address.Location(host=host, user=user, port=port, folder=self.folder.text().strip(), name=self.name.text().strip(),
                                key_file=self.key.text().strip(), timeout=self.timeout.value(), keepalive=self.keepalive.value(),
                                compression=self.compression.isChecked(), host_key_policy=self.policy.currentData(),
                                jump=self.jump.text().strip(), require_pq=self.require_pq.isChecked())

    def _quick_connect(self) -> None:
        loc = address.parse(self.quick.text())
        if loc is None:
            self.note.setText(t("Not an address"))
            return
        self.connect_requested.emit(loc)
        self.accept()

    def _connect(self) -> None:
        loc = self.location()
        if loc is None:
            self.note.setText(t("A host is needed"))
            self.host.setFocus()
            return
        self.connect_requested.emit(loc)
        self.accept()

    def _connect_other(self) -> None:
        loc = self.location()
        if loc is None:
            self.note.setText(t("A host is needed"))
            self.host.setFocus()
            return
        self.connect_other_requested.emit(loc)
        self.accept()

    def _save(self) -> None:
        loc = self.location()
        if loc is None:
            self.note.setText(t("A host is needed"))
            return
        self.mgr.store.add(loc)
        self._fill()
        self.note.setText(t("Saved (no password is written to the file)"))

    def _remove(self) -> None:
        loc = self.location()
        if loc is not None and loc.name:
            self.mgr.store.remove(loc.name)
            self._fill()
            self.note.setText(tid("remote_removed", name=loc.name))
        else:
            self.note.setText(tid("remote_choose_to_remove"))

    def _forget(self) -> None:
        loc = self.location()
        if loc is not None:
            self.mgr.known.forget(loc.host, loc.port)
            self.note.setText(t("The host key is forgotten; it is asked again at the next connection"))
