"""System notices of transfers: over the network only by default, all on request, failures only, quiet hours, private never, names only when asked."""

import datetime as dt

from rill import notices, shared_notify


def with_recorder():
    got = []
    shared_notify.set_backend(lambda title, body, sound, app: got.append((title, body, sound, app)))
    return got


def teardown_function(_f):
    shared_notify.set_backend(None)


def test_by_default_only_network_transfers_say_so():
    got = with_recorder()
    s = {}
    assert not notices.send(s, notices.LOCAL, "Transfer finished", "a.txt") and got == []
    assert notices.send(s, notices.NETWORK, "Transfer finished", "Uploading a.txt - host", plain="Transfer finished")
    assert got == [("Transfer finished", "", False, "Rill")]  # the names stay away unless asked


def test_modes_failures_names_quiet_hours_and_private():
    got = with_recorder()
    assert not notices.send({"notify_mode": "off"}, notices.NETWORK, "x")
    assert notices.send({"notify_mode": "all"}, notices.LOCAL, "Copied", "a.txt")
    assert notices.send({"notify_mode": "all", "notify_text": True}, notices.LOCAL, "Copied", "a.txt") and got[-1][:2] == ("Copied", "a.txt")
    only = {"notify_mode": "all", "notify_failures_only": True}
    assert not notices.send(only, notices.LOCAL, "ok") and notices.send(only, notices.LOCAL, "bad", failure=True)
    assert not notices.send({"notify_mode": "all"}, notices.LOCAL, "x", private=True)
    quiet = {"notify_mode": "all", "notify_quiet_start": "00:00", "notify_quiet_end": "23:59"}
    cfg = notices.config(quiet)
    assert shared_notify.in_quiet_hours(cfg, dt.datetime(2026, 1, 1, 12, 0)) and not notices.send(quiet, notices.LOCAL, "x")
    assert notices.config({"notify_quiet_start": "nonsense"}).quiet_start == ""
