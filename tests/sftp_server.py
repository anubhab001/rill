"""A small SFTP server for the tests: paramiko's server side on 127.0.0.1, in threads, serving one folder (nothing beyond this machine; no network)."""

from __future__ import annotations

import os
import socket
import threading

import paramiko
from paramiko import SFTPAttributes, SFTPHandle, SFTPServer, SFTPServerInterface
from paramiko.sftp import SFTP_NO_SUCH_FILE, SFTP_OK, SFTP_PERMISSION_DENIED


class _Handle(SFTPHandle):
    def stat(self):
        try:
            return SFTPAttributes.from_stat(os.fstat(self.readfile.fileno() if self.readfile else self.writefile.fileno()))
        except OSError as e:
            return SFTPServer.convert_errno(e.errno)

    def chattr(self, attr):
        return SFTP_OK


class _Files(SFTPServerInterface):
    ROOT = "."

    def _real(self, path: str) -> str:
        path = os.path.normpath("/" + path.lstrip("/")).lstrip("\\/")
        return os.path.join(self.ROOT, path)

    def list_folder(self, path):
        real = self._real(path)
        try:
            out = []
            for name in os.listdir(real):
                a = SFTPAttributes.from_stat(os.lstat(os.path.join(real, name)))
                a.filename = name
                out.append(a)
            return out
        except OSError as e:
            return SFTPServer.convert_errno(e.errno)

    def stat(self, path):
        try:
            return SFTPAttributes.from_stat(os.stat(self._real(path)))
        except OSError as e:
            return SFTPServer.convert_errno(e.errno)

    def lstat(self, path):
        try:
            return SFTPAttributes.from_stat(os.lstat(self._real(path)))
        except OSError as e:
            return SFTPServer.convert_errno(e.errno)

    def open(self, path, flags, attr):
        real = self._real(path)
        try:
            binary = getattr(os, "O_BINARY", 0)
            fd = os.open(real, flags | binary, 0o666)
        except OSError as e:
            return SFTPServer.convert_errno(e.errno)
        if flags & os.O_WRONLY:
            mode = "ab" if flags & os.O_APPEND else "wb"
        elif flags & os.O_RDWR:
            mode = "a+b" if flags & os.O_APPEND else "r+b"
        else:
            mode = "rb"
        f = os.fdopen(fd, mode)
        h = _Handle(flags)
        h.filename = real
        h.readfile = f
        h.writefile = f
        return h

    def remove(self, path):
        try:
            os.remove(self._real(path))
        except OSError as e:
            return SFTPServer.convert_errno(e.errno)
        return SFTP_OK

    def rename(self, oldpath, newpath):
        try:
            os.rename(self._real(oldpath), self._real(newpath))
        except OSError as e:
            return SFTPServer.convert_errno(e.errno)
        return SFTP_OK

    def posix_rename(self, oldpath, newpath):
        try:
            os.replace(self._real(oldpath), self._real(newpath))
        except OSError as e:
            return SFTPServer.convert_errno(e.errno)
        return SFTP_OK

    def mkdir(self, path, attr):
        try:
            os.mkdir(self._real(path))
        except OSError as e:
            return SFTPServer.convert_errno(e.errno)
        return SFTP_OK

    def rmdir(self, path):
        try:
            os.rmdir(self._real(path))
        except OSError as e:
            return SFTPServer.convert_errno(e.errno)
        return SFTP_OK

    def chattr(self, path, attr):
        try:
            if attr.st_mtime is not None:
                os.utime(self._real(path), (attr.st_atime or attr.st_mtime, attr.st_mtime))
        except OSError as e:
            return SFTPServer.convert_errno(e.errno)
        return SFTP_OK

    def canonicalize(self, path):
        return os.path.normpath("/" + path.replace("\\", "/")).replace("\\", "/") if path not in (".", "") else "/"


class _Auth(paramiko.ServerInterface):
    def __init__(self, server: "SftpTestServer") -> None:
        self.s = server

    def check_auth_password(self, username, password):
        ok = username == self.s.user and password == self.s.password
        return paramiko.AUTH_SUCCESSFUL if ok else paramiko.AUTH_FAILED

    def check_auth_publickey(self, username, key):
        if self.s.client_key is not None and username == self.s.user and key == self.s.client_key:
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def get_allowed_auths(self, username):
        return "password,publickey"

    def check_channel_request(self, kind, chanid):
        return paramiko.OPEN_SUCCEEDED if kind == "session" else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED


class SftpTestServer:
    """Starts on a free port; `root` is the folder served. `stop()` ends it."""

    _key = None

    def __init__(self, root, user="tester", password="secret", client_key=None, port=0) -> None:
        self.root, self.user, self.password, self.client_key = str(root), user, password, client_key
        if SftpTestServer._key is None:
            SftpTestServer._key = paramiko.RSAKey.generate(2048)
        self.host_key = SftpTestServer._key
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", port))
        self.sock.listen(8)
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self.running = True
        self.transports: list[paramiko.Transport] = []
        self.files = type("_ServedFiles", (_Files,), {"ROOT": self.root})  # one folder per server
        self.thread = threading.Thread(target=self._accept, daemon=True)
        self.thread.start()

    def _accept(self) -> None:
        while self.running:
            try:
                conn, _ = self.sock.accept()
            except (socket.timeout, OSError):
                continue
            t = paramiko.Transport(conn)
            t.add_server_key(self.host_key)
            t.set_subsystem_handler("sftp", SFTPServer, self.files)
            self.transports.append(t)
            try:
                t.start_server(server=_Auth(self))
            except Exception:
                pass

    def drop_clients(self) -> None:
        """Cut every connection (the server stays), as when a network fails."""
        for t in self.transports:
            try:
                t.close()
            except Exception:
                pass
        self.transports.clear()

    def stop(self) -> None:
        self.running = False
        self.drop_clients()
        try:
            self.sock.close()
        except OSError:
            pass
