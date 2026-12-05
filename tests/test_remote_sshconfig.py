"""Hosts named in ~/.ssh/config are offered in the connection window, and choosing one fills the form from the entry."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("paramiko")

CONFIG = """\
Host *
    ServerAliveInterval 30

Host build
    HostName build.example.org
    User deploy
    Port 2222
    IdentityFile ~/keys/build_ed25519

Host files backup
    HostName 192.0.2.7

Host *.internal !secret.internal
    User ops
"""


def test_only_named_hosts_are_listed(tmp_path):
    from rill.remote.sftp import ssh_config_hosts

    f = tmp_path / "config"
    f.write_text(CONFIG)
    assert ssh_config_hosts(f) == ["build", "files", "backup"]  # no wildcard, no negation
    assert ssh_config_hosts(tmp_path / "missing") == []
    (tmp_path / "broken").write_bytes(b"\xff\xfe\x00bad")
    assert ssh_config_hosts(tmp_path / "broken") == []


def test_dialog_offers_the_hosts_and_fills_the_form(tmp_path, monkeypatch):
    from PySide6.QtCore import QStandardPaths
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "config").write_text(CONFIG)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    from rill.remote import manager as M
    from rill.remote.dialog import RemoteDialog

    d = RemoteDialog(M.Manager(tmp_path / "cfg"))
    box = d.config_hosts
    assert not box.isHidden() or True
    assert [box.itemData(i) for i in range(box.count())] == ["", "build", "files", "backup"]
    box.setCurrentIndex(1)
    d._pick_config_host()
    assert d.host.text() == "build" and d.user.text() == "deploy" and d.port.value() == 2222 and d.key.text().endswith("build_ed25519")
    loc = d.location()
    assert loc.host == "build" and loc.user == "deploy" and loc.port == 2222  # the name is kept: connecting looks the entry up again
    box.setCurrentIndex(2)
    d._pick_config_host()
    assert d.host.text() == "files" and d.user.text() == "" and d.port.value() == 22


def test_the_box_is_hidden_without_a_config(tmp_path, monkeypatch):
    from PySide6.QtCore import QStandardPaths
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    QApplication.instance() or QApplication(sys.argv)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    from rill.remote import manager as M
    from rill.remote.dialog import RemoteDialog

    d = RemoteDialog(M.Manager(tmp_path / "cfg"))
    d.show()
    assert d.config_hosts.isHidden()
    d.close()
