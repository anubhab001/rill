"""The SFTP connection and its transfers (no Qt): listing, making, renaming and deleting, and copying files and folders in both directions with progress, cancel and resume. Errors are raised as RemoteError with a plain message."""

from __future__ import annotations

import os
import posixpath
import re
import socket
import stat as stat_mod
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import paramiko

from ..i18n import tid
from .address import Location
from .hostkeys import HostKeys, fingerprint
from . import safety

CHUNK = 32768
PART = ".rill-part"
MAX_UNSIZED = 1 << 30  # A file that says it is empty (some servers do) is read up to this much
# SHA-1 signatures with RSA (ssh-rsa) and DSA are not offered; rsa-sha2-256 and -512 stay
WEAK = {"pubkeys": ["ssh-rsa", "ssh-dss"], "keys": ["ssh-rsa", "ssh-dss"]}


class RemoteError(Exception):
    """A failure in words a user can read."""


class Cancelled(RemoteError):
    pass


class HostKeyUnknown(RemoteError):
    def __init__(self, host: str, port: int, key: paramiko.PKey) -> None:
        self.host, self.port, self.key = host, port, key
        self.fingerprint = fingerprint(key)
        super().__init__(f"The host {host} is not known yet ({key.get_name()} {self.fingerprint})")


class HostKeyChanged(RemoteError):
    def __init__(self, host: str, port: int, key: paramiko.PKey, old: str) -> None:
        self.host, self.port, self.key = host, port, key
        self.fingerprint, self.old = fingerprint(key), old
        super().__init__(f"The key of {host} changed (was {old}, now {self.fingerprint}); the connection is refused")


class NeedSecret(RemoteError):
    """A password or a key passphrase is needed (kind: password or passphrase)."""

    def __init__(self, kind: str, message: str) -> None:
        self.kind = kind
        super().__init__(message)


@dataclass
class Entry:
    name: str
    is_dir: bool
    size: int = 0
    mtime: float = 0.0
    mode: int = 0
    is_link: bool = False


def _entry(a: paramiko.SFTPAttributes) -> Entry:
    mode = a.st_mode or 0
    return Entry(getattr(a, "filename", ""), stat_mod.S_ISDIR(mode), a.st_size or 0, float(a.st_mtime or 0), mode, stat_mod.S_ISLNK(mode))


class _Policy(paramiko.MissingHostKeyPolicy):
    def __init__(self, known: HostKeys, strict: bool = False) -> None:
        self.known = known
        self.strict = strict

    def missing_host_key(self, client, hostname, key) -> None:
        host, port = hostname, 22
        if hostname.startswith("["):
            host, _, p = hostname[1:].partition("]:")
            port = int(p or 22)
        state = self.known.state(host, port, key)
        if state == "known":
            return
        if state == "changed":
            raise HostKeyChanged(host, port, key, self.known.known_fingerprint(host, port))
        if self.strict:
            raise RemoteError(f"The host {host} is not in the known hosts, and the policy of this location refuses unknown hosts")
        raise HostKeyUnknown(host, port, key)


def ssh_config_for(host: str) -> dict:
    """The user's `~/.ssh/config` entry for a host name (empty when there is none)."""
    f = Path.home() / ".ssh" / "config"
    try:
        with open(f, encoding="utf-8") as fh:
            return dict(paramiko.SSHConfig.from_file(fh).lookup(host))
    except (OSError, paramiko.SSHException, UnicodeDecodeError):
        return {}


def ssh_config_hosts(path: Path | None = None) -> list[str]:
    """The host names that `~/.ssh/config` gives an entry of their own (no wildcard, no negation), in the order of the file."""
    f = path or Path.home() / ".ssh" / "config"
    names: list[str] = []
    try:
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                parts = line.replace("=", " ", 1).split() if line.lstrip().lower().startswith("host") else []
                if len(parts) > 1 and parts[0].lower() == "host":
                    names += [n for n in parts[1:] if not any(c in n for c in "*?!") and n not in names]
    except (OSError, UnicodeDecodeError):
        return []
    return names


POST_QUANTUM = ("mlkem", "sntrup")
CLASSICAL_WARNING = "This server offers no post-quantum key exchange; recorded traffic could be decrypted later."


def _remember_exchange() -> None:
    """Paramiko forgets the exchange it agreed on once it is done: each exchange is wrapped so the transport keeps the name (`rill_kex`)."""
    try:
        table = paramiko.Transport._kex_info
        for name, cls in list(table.items()):
            if getattr(cls, "rill_wrapped", False):
                continue

            def make(transport, _name=name, _cls=cls):
                transport.rill_kex = _name
                return _cls(transport)

            make.rill_wrapped = True
            table[name] = make
    except (AttributeError, TypeError):
        pass  # another paramiko: the exchange is then not told, and nothing is warned about


_remember_exchange()


def _require_pq_everywhere() -> bool:
    """Settings > Security > Require post-quantum: every remote location needs a post-quantum key exchange."""
    try:
        from .. import theme

        return bool(theme.load_settings().get("require_pq", False))
    except Exception:  # noqa: BLE001 - settings unreadable: the location's own choice stands
        return False


def kex_name(transport) -> str:
    """The key exchange the transport negotiated ("" when it cannot be told)."""
    return str(getattr(transport, "rill_kex", "") or "")


def is_post_quantum(name: str) -> bool:
    return any(p in name for p in POST_QUANTUM)


class Connection:
    """One logged-in server. Calls may come from several threads; each call holds a lock of its own channel, and a transfer takes a channel of its own."""

    def __init__(self, loc: Location, known: HostKeys, password: str | None = None, passphrase: str | None = None,
                 timeout: float = 15, keepalive: float = 30) -> None:
        self.loc, self.known = loc, known
        self.password, self.passphrase = password, passphrase
        self.timeout = loc.timeout or timeout
        self.keepalive = loc.keepalive if loc.keepalive >= 0 else keepalive
        self._jump: paramiko.SSHClient | None = None
        self.client: paramiko.SSHClient | None = None
        self._sftp: paramiko.SFTPClient | None = None
        self._lock = threading.RLock()
        self.reason = ""  # Why the last connect or call failed, in words

    # --- connecting ---
    def connect(self) -> None:
        if not re.fullmatch(r"[A-Za-z0-9._:-]+", self.loc.host) or self.loc.host.startswith("-"):
            raise RemoteError(f"The host name {self.loc.host!r} is not valid")
        cfg = ssh_config_for(self.loc.host)
        host = cfg.get("hostname", self.loc.host)
        port = self.loc.port if self.loc.port != 22 else int(cfg.get("port", 22))
        user = self.loc.user or cfg.get("user", "")
        keyfiles = [self.loc.key_file] if self.loc.key_file else list(cfg.get("identityfile", []))
        sock = None
        if self.loc.jump:
            sock = self._through_jump(host, port, keyfiles)
        elif "proxycommand" in cfg:
            sock = paramiko.ProxyCommand(cfg["proxycommand"])
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(_Policy(self.known, self.loc.host_key_policy == "strict"))
        # A key stored for the typed name is looked up by that name, so it is trusted under it
        try:
            client.connect(host, port=port, username=user or None, password=self.password or None,
                           key_filename=[os.path.expanduser(k) for k in keyfiles] or None, passphrase=self.passphrase or None,
                           timeout=self.timeout, banner_timeout=self.timeout, auth_timeout=self.timeout, sock=sock,
                           allow_agent=True, look_for_keys=not keyfiles, compress=self.loc.compression,
                           disabled_algorithms=WEAK)
        except RemoteError:
            client.close()
            raise
        except paramiko.BadHostKeyException as e:
            client.close()
            raise HostKeyChanged(host, port, e.key, fingerprint(e.expected_key)) from None
        except paramiko.PasswordRequiredException:
            client.close()
            raise NeedSecret("passphrase", "The key file needs its passphrase") from None
        except paramiko.AuthenticationException:
            client.close()
            if self.password is None:
                raise NeedSecret("password", "The server asks for a password") from None
            raise NeedSecret("password", "The password was not accepted") from None
        except (socket.timeout, TimeoutError):
            client.close()
            raise RemoteError(f"The server did not answer in {self.timeout:g} seconds") from None
        except socket.gaierror:
            client.close()
            raise RemoteError(f"The name {host} is not known") from None
        except ConnectionRefusedError:
            client.close()
            raise RemoteError(f"The server {host} refused the connection (is SSH running on port {port}?)") from None
        except (OSError, paramiko.SSHException, EOFError) as e:
            client.close()
            if "unable to connect" in str(e).lower() or isinstance(e, OSError) and not isinstance(e, paramiko.SSHException):
                raise RemoteError(tid("remote_err_unreachable", host=host, port=port)) from None
            raise RemoteError(f"The connection failed: {e}") from None
        self.kex = kex_name(client.get_transport())
        if (self.loc.require_pq or _require_pq_everywhere()) and not is_post_quantum(self.kex):
            client.close()
            raise RemoteError(CLASSICAL_WARNING.replace("recorded traffic could be decrypted later.", "the connection is refused."))
        self.client = client
        if self.keepalive:
            client.get_transport().set_keepalive(int(self.keepalive))
        self._sftp = client.open_sftp()
        self._sftp.get_channel().settimeout(self.timeout * 4)

    def _through_jump(self, host: str, port: int, keyfiles: list):
        """A channel to the server through the jump host (logged in by the agent or the key file; no password)."""
        from .address import parse

        j = parse(self.loc.jump)
        if j is None:
            raise RemoteError(f"The jump host {self.loc.jump} is not an address (user@host:port)")
        jc = paramiko.SSHClient()
        jc.set_missing_host_key_policy(_Policy(self.known, self.loc.host_key_policy == "strict"))
        try:
            jc.connect(j.host, port=j.port, username=j.user or self.loc.user or None, key_filename=[os.path.expanduser(k) for k in keyfiles] or None,
                       timeout=self.timeout, banner_timeout=self.timeout, auth_timeout=self.timeout, allow_agent=True, look_for_keys=not keyfiles, disabled_algorithms=WEAK)
            self._jump = jc
            return jc.get_transport().open_channel("direct-tcpip", (host, port), ("127.0.0.1", 0), timeout=self.timeout)
        except RemoteError:
            jc.close()
            raise
        except paramiko.AuthenticationException:
            jc.close()
            raise RemoteError(f"The jump host {j.host} did not accept the login (it needs the agent or a key file)") from None
        except (OSError, paramiko.SSHException, EOFError) as e:
            jc.close()
            raise RemoteError(f"The jump host {j.host} failed: {e}") from None

    def alive(self) -> bool:
        t = self.client.get_transport() if self.client else None
        return bool(t and t.is_active())

    def ensure(self, tries: int = 3) -> None:
        """Reconnect when the connection was lost (a host key or a password problem is not retried)."""
        if self.alive():
            return
        last = None
        for i in range(tries):
            try:
                self.close()
                self.connect()
                return
            except (HostKeyUnknown, HostKeyChanged, NeedSecret):
                raise
            except RemoteError as e:
                last = e
                if i < tries - 1:
                    threading.Event().wait(1)
        raise RemoteError(str(last))

    def close(self) -> None:
        with self._lock:
            for c in (self._sftp, self.client, self._jump):
                try:
                    if c:
                        c.close()
                except Exception:
                    pass
            self._sftp = self.client = self._jump = None

    # --- calls ---
    def _call(self, fn: Callable, *args):
        with self._lock:
            self.ensure()
            try:
                return fn(self._sftp, *args)
            except FileNotFoundError:
                raise RemoteError(f"Not found: {args[0] if args else ''}") from None
            except PermissionError:
                raise RemoteError(f"Not allowed: {args[0] if args else ''}") from None
            except (OSError, paramiko.SSHException, EOFError, socket.timeout) as e:
                if not self.alive():
                    raise RemoteError("The connection was lost") from None
                raise RemoteError(str(e) or e.__class__.__name__) from None

    def home(self) -> str:
        return self._call(lambda s, *_: s.normalize("."))

    def list(self, path: str) -> list[Entry]:
        def walk(s, p):
            out = []
            for a in s.listdir_iter(p):
                if not safety.valid_remote_name(getattr(a, "filename", "")):
                    continue  # A name that would walk out of its folder is not shown
                out.append(_entry(a))
                if len(out) > safety.MAX_ENTRIES:
                    raise RemoteError(f"The folder has more than {safety.MAX_ENTRIES} items; the listing was stopped")
            return out

        return self._call(walk, path)

    def stat(self, path: str) -> Entry:
        e = _entry(self._call(lambda s, p: s.stat(p), path))
        e.name = posixpath.basename(path.rstrip("/")) or "/"
        return e

    def exists(self, path: str) -> bool:
        try:
            self.stat(path)
            return True
        except RemoteError:
            return False

    def is_dir(self, path: str) -> bool:
        try:
            return self.stat(path).is_dir
        except RemoteError:
            return False

    def mkdir(self, path: str) -> None:
        self._call(lambda s, p: s.mkdir(p), path)

    def rename(self, old: str, new: str) -> None:
        self._call(lambda s, a, b: s.rename(a, b), old, new)

    def remove(self, path: str) -> None:
        """A file, or a folder with everything in it."""
        if self.is_dir_nolink(path):
            for e in self.list(path):
                self.remove(posixpath.join(path, e.name))
            self._call(lambda s, p: s.rmdir(p), path)
        else:
            self._call(lambda s, p: s.remove(p), path)

    def is_dir_nolink(self, path: str) -> bool:
        a = self._call(lambda s, p: s.lstat(p), path)
        return stat_mod.S_ISDIR(a.st_mode or 0)

    def utime(self, path: str, mtime: float) -> None:
        try:
            self._call(lambda s, p, m: s.utime(p, (m, m)), path, int(mtime))
        except RemoteError:
            pass  # Some servers refuse; the date is not essential

    def channel(self) -> paramiko.SFTPClient:
        """A channel of its own, for one transfer."""
        with self._lock:
            self.ensure()
            sftp = self.client.open_sftp()
            sftp.get_channel().settimeout(self.timeout * 4)  # A server that stops answering ends the transfer, it cannot hang it
            return sftp

    # --- size of a tree, for progress ---
    def tree_size(self, path: str, _depth: int = 0) -> tuple[int, int]:
        """(items, bytes) of a file or folder."""
        if _depth > safety.MAX_DEPTH:
            raise RemoteError("The folders are nested too deeply; the copy was stopped")
        e = self.stat(path)
        if not e.is_dir:
            return 1, e.size
        n, b = 1, 0
        for c in self.list(path):
            cn, cb = self.tree_size(posixpath.join(path, c.name), _depth + 1) if c.is_dir else (1, c.size)
            n, b = n + cn, b + cb
        return n, b

    # --- transfers ---
    def download(self, remote: str, local: str | Path, progress: Callable[[int], None] | None = None,
                 cancel: threading.Event | None = None, resume: bool = False) -> None:
        """One file. Written under a temporary name and renamed at the end; a cancelled copy leaves nothing unless resume was asked for (then the part stays, and the next call continues it)."""
        local = Path(local)
        part = local.with_name(local.name + PART)
        sftp = self.channel()
        try:
            src = sftp.stat(remote)
            size = src.st_size or 0
            have = part.stat().st_size if resume and part.exists() else 0
            if have > size:
                have = 0
            done = have
            try:
                limit = size or MAX_UNSIZED  # An endless file stops at the size the server announced
                with sftp.open(remote, "rb") as r, open(part, "ab" if have else "wb") as w:
                    r.prefetch(size) if size else None
                    if have:
                        r.seek(have)
                    while done < limit:
                        if cancel is not None and cancel.is_set():
                            raise Cancelled("Cancelled")
                        data = r.read(min(CHUNK, limit - done))
                        if not data:
                            break
                        w.write(data)
                        done += len(data)
                        if progress:
                            progress(len(data))
            except Cancelled:
                if not resume:
                    part.unlink(missing_ok=True)
                raise
            except (OSError, paramiko.SSHException, EOFError, socket.timeout) as e:
                if not resume:
                    part.unlink(missing_ok=True)
                raise RemoteError(f"The transfer stopped after {done} of {size} bytes: {e}") from None
            os.replace(part, local)
            if src.st_mtime:
                os.utime(local, (src.st_mtime, src.st_mtime))
        finally:
            sftp.close()

    def upload(self, local: str | Path, remote: str, progress: Callable[[int], None] | None = None,
               cancel: threading.Event | None = None, resume: bool = False) -> None:
        """One file, written under a temporary name and renamed at the end."""
        local = Path(local)
        size = local.stat().st_size
        part = remote + PART
        sftp = self.channel()
        try:
            have = 0
            if resume:
                try:
                    have = sftp.stat(part).st_size or 0
                except OSError:
                    have = 0
                if have > size:
                    have = 0
            done = have
            try:
                with open(local, "rb") as r, sftp.open(part, "ab" if have else "wb") as w:
                    w.set_pipelined(True)
                    if have:
                        r.seek(have)
                    while True:
                        if cancel is not None and cancel.is_set():
                            raise Cancelled("Cancelled")
                        data = r.read(CHUNK)
                        if not data:
                            break
                        w.write(data)
                        done += len(data)
                        if progress:
                            progress(len(data))
            except Cancelled:
                if not resume:
                    self._quiet_remove(sftp, part)
                raise
            except (OSError, paramiko.SSHException, EOFError, socket.timeout) as e:
                if not resume:
                    self._quiet_remove(sftp, part)
                raise RemoteError(f"The transfer stopped after {done} of {size} bytes: {e}") from None
            try:
                sftp.posix_rename(part, remote)
            except (OSError, IOError):
                try:
                    sftp.remove(remote)
                except OSError:
                    pass
                sftp.rename(part, remote)
            mt = int(local.stat().st_mtime)
            try:
                sftp.utime(remote, (mt, mt))
            except OSError:
                pass
        finally:
            sftp.close()

    @staticmethod
    def _quiet_remove(sftp, path) -> None:
        try:
            sftp.remove(path)
        except Exception:
            pass

    def download_tree(self, remote: str, local_parent: str | Path, progress=None, cancel=None, clash=None, resume=False,
                      _depth: int = 0, _top: bool = True) -> Path:
        """A file or folder into a local folder; the new path. `clash(name)` answers "replace", "skip" or "both" when the name exists.
        The name is made safe first (it cannot leave the folder). The item asked for is followed once when it is a link; links to folders inside a folder are not followed (no loops, no walk to /etc)."""
        if _depth > safety.MAX_DEPTH:
            raise RemoteError("The folders are nested too deeply; the copy was stopped")
        parent = Path(local_parent)
        name = safety.safe_name(posixpath.basename(remote.rstrip("/")) or "root")
        target = _resolve_local(parent / name, clash)
        if target is None:
            return parent / name
        if not safety.inside(parent, target):
            raise RemoteError(f"The name {name!r} would land outside the target folder; it was not copied")
        if self.stat(remote).is_dir:
            target.mkdir(exist_ok=True)
            for e in self.list(remote):
                if e.is_link and e.is_dir is False and not self._link_is_file(posixpath.join(remote, e.name)):
                    continue  # A link to a folder (or to nothing) inside a folder is left alone
                self.download_tree(posixpath.join(remote, e.name), target, progress, cancel, clash, resume, _depth + 1, False)
        else:
            self.download(remote, target, progress, cancel, resume)
            if safety.is_risky(target.name):
                safety.mark_from_internet(target)
        return target

    def _link_is_file(self, path: str) -> bool:
        try:
            return not self.stat(path).is_dir
        except RemoteError:
            return False

    def upload_tree(self, local: str | Path, remote_parent: str, progress=None, cancel=None, clash=None, resume=False, _depth: int = 0) -> str:
        """A file or folder up. A link or junction to a folder inside a folder is not followed (no loops); the item asked for is."""
        local = Path(local)
        if _depth > safety.MAX_DEPTH:
            raise RemoteError("The folders are nested too deeply; the copy was stopped")
        target = self._resolve_remote(posixpath.join(remote_parent, local.name), clash)
        if target is None:
            return posixpath.join(remote_parent, local.name)
        if local.is_dir():
            if not self.exists(target):
                self.mkdir(target)
            for c in sorted(local.iterdir()):
                if safety.is_link_or_junction(c) and c.is_dir():
                    continue
                self.upload_tree(c, target, progress, cancel, clash, resume, _depth + 1)
        else:
            self.upload(local, target, progress, cancel, resume)
        return target

    def _resolve_remote(self, path: str, clash) -> str | None:
        if not self.exists(path):
            return path
        if self.is_dir(path) and clash is None:
            return path  # Folders merge
        choice = clash(posixpath.basename(path)) if clash else "replace"
        if choice == "skip":
            return None
        if choice == "both":
            stem, ext = posixpath.splitext(path)
            n = 2
            while self.exists(f"{stem} ({n}){ext}"):
                n += 1
            return f"{stem} ({n}){ext}"
        return path


def _resolve_local(path: Path, clash) -> Path | None:
    if not path.exists():
        return path
    if path.is_dir() and clash is None:
        return path
    choice = clash(path.name) if clash else "replace"
    if choice == "skip":
        return None
    if choice == "both":
        n = 2
        while path.with_name(f"{path.stem} ({n}){path.suffix}").exists():
            n += 1
        return path.with_name(f"{path.stem} ({n}){path.suffix}")
    return path
