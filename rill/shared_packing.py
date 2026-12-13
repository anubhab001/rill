"""What every tool does with an item, one source: auto-compress and auto-expand, auto-encrypt, and hide what looks sensitive. Browse of an archive as a folder is archive.py (Browse).

- compress_blob / expand_blob: a blob is stored as one flag byte and the data: 0 raw, 1 zlib. A blob is compressed only when it is at least min_size bytes, is not already a compressed format (zip, png, jpeg, gzip, 7z, mp4 and the like) and shrinks by at least a tenth; expand_blob reads either, so every reader gets the data back whatever the writer chose.
- encrypt_bytes / decrypt_bytes: AES-256-GCM with a key from the passphrase by scrypt (salt 16 bytes, nonce 12 bytes, tag; the layout is salt, nonce, ciphertext); the associated data names the use, so a blob sealed for one use does not open in another. Needs the package cryptography.
- sensitive_reason: why a text is sensitive (card number by Luhn, IBAN by mod 97, Aadhaar by Verhoeff, PAN, keys and tokens), or an empty string; on the device only. A tool hides, masks or asks according to the answer.

One copy of this file lives in each tool's package (a test keeps them alike); no tool is named in it.
"""

from __future__ import annotations

import math
import os
import re
import zlib

KINDS = ("card", "iban", "aadhaar", "pan", "token")
RAW, ZLIB = bytes([0]), bytes([1])
# The first bytes of formats that are compressed already
_COMPRESSED = tuple(bytes.fromhex(h) for h in ("504b0304", "1f8b", "377abcaf", "89504e47", "ffd8ff", "47494638", "425a68", "fd377a58", "28b52ffd", "52617221", "4f676753", "1a45dfa3", "494433"))
_SCRYPT_N = 2**15  # about 50 ms: the cost of one guess of a passphrase


class DecryptError(Exception):
    pass


def is_compressed_format(data: bytes) -> bool:
    return any(data.startswith(m) for m in _COMPRESSED) or data[4:8] == b"ftyp" or (data[:4] == b"RIFF" and data[8:12] in (b"WEBP", b"AVI "))


def compress_blob(data: bytes, min_size: int = 512, level: int = 6) -> bytes:
    """data as a blob: compressed when that pays, else raw."""
    if len(data) >= min_size and not is_compressed_format(data):
        packed = zlib.compress(data, level)
        if len(packed) <= len(data) * 0.9:
            return ZLIB + packed
    return RAW + data


def expand_blob(blob: bytes, limit: int = 1 << 30) -> bytes:
    """The data of a blob made by compress_blob; ValueError for a blob that is damaged or expands beyond limit (a bomb)."""
    flag, body = blob[:1], blob[1:]
    if flag == RAW:
        return body
    if flag == ZLIB:
        d = zlib.decompressobj()
        try:
            out = d.decompress(body, limit + 1)
        except zlib.error as e:
            raise ValueError(f"damaged blob: {e}") from e
        if len(out) > limit or d.unconsumed_tail:
            raise ValueError("the blob expands beyond the limit")
        return out
    raise ValueError("not a blob")


def _key(passphrase: str, salt: bytes) -> bytes:
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

    return Scrypt(salt=salt, length=32, n=_SCRYPT_N, r=8, p=1).derive(passphrase.encode("utf-8"))


def encrypt_bytes(passphrase: str, data: bytes, use: bytes = b"") -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if not passphrase:
        raise ValueError("a passphrase is needed")
    salt, nonce = os.urandom(16), os.urandom(12)
    return salt + nonce + AESGCM(_key(passphrase, salt)).encrypt(nonce, data, use)


def decrypt_bytes(passphrase: str, blob: bytes, use: bytes = b"") -> bytes:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    try:
        return AESGCM(_key(passphrase, blob[:16])).decrypt(blob[16:28], blob[28:], use)
    except (InvalidTag, ValueError):
        raise DecryptError("wrong passphrase or damaged data") from None


def luhn(digits: str) -> bool:
    total = 0
    for i, c in enumerate(reversed(digits)):
        d = int(c)
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def iban_ok(s: str) -> bool:
    s = s.replace(" ", "").upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s):
        return False
    moved = s[4:] + s[:4]
    return int("".join(str(int(c, 36)) for c in moved)) % 97 == 1


_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
      [5, 9, 8, 7, 6, 0, 4, 3, 2, 1], [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
      [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1], [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]


def verhoeff(digits: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


_TOKENS = [
    (r"AKIA[0-9A-Z]{16}", "AWS access key"),
    (r"gh[pousr]_[A-Za-z0-9]{30,}", "GitHub token"),
    (r"xox[abprs]-[A-Za-z0-9-]{10,}", "Slack token"),
    (r"sk-[A-Za-z0-9_-]{20,}", "secret key"),
    (r"eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}", "JSON web token"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key"),
    (r"AIza[0-9A-Za-z_-]{35}", "API key"),
    (r"(?i)\b(?:api[_-]?key|secret|token|passwd|password)\s*[:=]\s*\S{8,}", "credential assignment"),
]


def _entropy(s: str) -> float:
    return -sum(s.count(c) / len(s) * math.log2(s.count(c) / len(s)) for c in set(s))


def sensitive_reason(text: str, enabled=KINDS) -> str:
    """Why a text is sensitive (card number, IBAN, Aadhaar, PAN, token), or an empty string. Whether a text is a password is a separate question."""
    t = text.strip()
    if not t or len(t) > 5000:
        return ""
    if "card" in enabled:
        for m in re.finditer(r"(?<![\d-])(?:\d[ -]?){13,19}(?![\d-])", t):
            d = re.sub(r"\D", "", m.group())
            if 13 <= len(d) <= 19 and luhn(d) and len(set(d)) > 2:
                return "card number"
    if "iban" in enabled:
        for m in re.finditer(r"\b[A-Za-z]{2}\d{2}(?: ?[A-Za-z0-9]{2,4}){3,8}\b", t):
            if iban_ok(m.group()):
                return "IBAN"
    if "aadhaar" in enabled:
        for m in re.finditer(r"(?<!\d)([2-9]\d{3})[ -]?(\d{4})[ -]?(\d{4})(?!\d)", t):
            d = "".join(m.groups())
            if verhoeff(d):
                return "Aadhaar number"
    if "pan" in enabled and re.search(r"\b[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z]\b", t):
        return "PAN"
    if "token" in enabled:
        for pat, name in _TOKENS:
            if re.search(pat, t):
                return name
        if re.fullmatch(r"[A-Za-z0-9+/=_-]{40,}", t) and _entropy(t) >= 4.0:
            return "key or token"
    return ""
