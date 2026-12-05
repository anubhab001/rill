"""Passwords and passphrases: kept in the system's keyring (Windows Credential Manager, Keychain, Secret Service) and nowhere else; never in a settings file."""

from __future__ import annotations

SERVICE = "Rill remote"


def _keyring():
    try:
        import keyring
        from keyring.backends import fail

        if isinstance(keyring.get_keyring(), fail.Keyring):
            return None
        return keyring
    except Exception:
        return None


def available() -> bool:
    return _keyring() is not None


def get(account: str) -> str | None:
    k = _keyring()
    if k is None:
        return None
    try:
        return k.get_password(SERVICE, account)
    except Exception:
        return None


def put(account: str, secret: str) -> bool:
    """True when it was kept."""
    k = _keyring()
    if k is None:
        return False
    try:
        k.set_password(SERVICE, account, secret)
        return True
    except Exception:
        return False


def forget(account: str) -> None:
    k = _keyring()
    if k is not None:
        try:
            k.delete_password(SERVICE, account)
        except Exception:
            pass
