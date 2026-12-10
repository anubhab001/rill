"""A file that leaves a private window loses its metadata (the copy only): pictures, Office files, PDF (with pypdf), sound; other formats are left and noted."""
import struct
import zipfile
from pathlib import Path

import pytest

from rill import scrub


def _jpeg(path: Path) -> bytes:
    from PySide6.QtGui import QColor, QImage

    img = QImage(16, 16, QImage.Format_RGB32)
    img.fill(QColor("red"))
    img.save(str(path), "JPEG")
    data = path.read_bytes()
    exif = b"Exif\x00\x00" + b"MM\x00*\x00\x00\x00\x08" + b"GPSDATA"
    xmp = b"http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta/>"
    iptc = b"Photoshop 3.0\x008BIM"
    com = b"a comment"

    def seg(marker, body):
        return b"\xff" + bytes([marker]) + struct.pack(">H", len(body) + 2) + body

    out = data[:2] + seg(0xE1, exif) + seg(0xE1, xmp) + seg(0xED, iptc) + seg(0xFE, com) + data[2:]
    path.write_bytes(out)
    return out


def test_jpeg(tmp_path) -> None:
    p = tmp_path / "a.jpg"
    _jpeg(p)
    note, removed = scrub.scrub_file(p)
    assert note == "metadata removed" and {"Exif", "XMP", "IPTC", "comment"} <= set(removed)
    data = p.read_bytes()
    assert b"GPSDATA" not in data and b"xmpmeta" not in data and b"8BIM" not in data and b"a comment" not in data
    from PySide6.QtGui import QImage

    assert not QImage(str(p)).isNull()  # still a picture


def _png(path: Path) -> None:
    def chunk(kind, body):
        import zlib

        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    import zlib

    raw = zlib.compress(b"\x00\xff\x00\x00")
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + chunk(b"tEXt", b"Author\x00Someone")
                     + chunk(b"eXIf", b"MM\x00*") + chunk(b"tIME", b"\x07\xea\x01\x01\x00\x00\x00") + chunk(b"IDAT", raw) + chunk(b"IEND", b""))


def test_png(tmp_path) -> None:
    p = tmp_path / "a.png"
    _png(p)
    note, removed = scrub.scrub_file(p)
    assert note == "metadata removed" and {"text", "Exif", "time"} <= set(removed)
    data = p.read_bytes()
    assert b"Someone" not in data and b"IDAT" in data and b"IEND" in data
    from PySide6.QtGui import QImage

    assert not QImage(str(p)).isNull()


def test_webp(tmp_path) -> None:
    def chunk(kind, body):
        return kind + struct.pack("<I", len(body)) + body + (b"\x00" if len(body) & 1 else b"")

    body = b"WEBP" + chunk(b"VP8X", bytes([0x2C]) + b"\x00" * 9) + chunk(b"VP8 ", b"\x00" * 10) + chunk(b"EXIF", b"MM gps") + chunk(b"XMP ", b"<x/>")
    p = tmp_path / "a.webp"
    p.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
    note, removed = scrub.scrub_file(p)
    data = p.read_bytes()
    assert note == "metadata removed" and set(removed) == {"Exif", "XMP"}
    assert b"EXIF" not in data and b"XMP " not in data and b"VP8 " in data
    assert struct.unpack("<I", data[4:8])[0] == len(data) - 8


@pytest.mark.parametrize("ext", ["docx", "xlsx", "pptx"])
def test_office(tmp_path, ext) -> None:
    p = tmp_path / f"a.{ext}"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("[Content_Types].xml", "<Types><Override PartName=\"/docProps/custom.xml\" ContentType=\"x\"/></Types>")
        z.writestr("_rels/.rels", "<Relationships/>")
        z.writestr("docProps/core.xml", "<cp:coreProperties><dc:creator>Someone Real</dc:creator></cp:coreProperties>")
        z.writestr("docProps/app.xml", "<Properties><Company>A Firm</Company></Properties>")
        z.writestr("docProps/custom.xml", "<Properties><x>secret</x></Properties>")
        z.writestr("word/document.xml", "<w:document>text</w:document>")
    note, removed = scrub.scrub_file(p)
    assert note == "metadata removed" and "core properties" in removed and "custom.xml" in removed
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        whole = b"".join(z.read(n) for n in names)
        assert "docProps/custom.xml" not in names and b"Someone Real" not in whole and b"A Firm" not in whole and b"secret" not in whole
        assert z.read("word/document.xml") == b"<w:document>text</w:document>"
        assert b"custom.xml" not in z.read("[Content_Types].xml")
        assert z.testzip() is None


def test_pdf_with_pypdf(tmp_path) -> None:
    pypdf = pytest.importorskip("pypdf")
    w = pypdf.PdfWriter()
    w.add_blank_page(100, 100)
    w.add_metadata({"/Author": "Someone Real", "/Title": "Private plan"})
    p = tmp_path / "a.pdf"
    with open(p, "wb") as fh:
        w.write(fh)
    note, removed = scrub.scrub_file(p)
    assert note == "metadata removed"
    info = pypdf.PdfReader(str(p)).metadata or {}
    assert "Someone Real" not in str(dict(info)) and "Private plan" not in str(dict(info))
    assert len(pypdf.PdfReader(str(p)).pages) == 1


def test_mp3_and_flac(tmp_path) -> None:
    frames = b"\xff\xfb\x90\x00" + b"\x00" * 60
    tag = b"ID3\x03\x00\x00\x00\x00\x00\x10" + b"TIT2" + b"\x00" * 12
    v1 = b"TAG" + b"Title" + b"\x00" * 120
    p = tmp_path / "a.mp3"
    p.write_bytes(tag + frames + v1)
    note, removed = scrub.scrub_file(p)
    assert note == "metadata removed" and set(removed) == {"ID3v2", "ID3v1"} and p.read_bytes() == frames

    def block(kind, body, last=False):
        return bytes([kind | (0x80 if last else 0)]) + len(body).to_bytes(3, "big") + body

    q = tmp_path / "a.flac"
    q.write_bytes(b"fLaC" + block(0, b"\x00" * 34) + block(4, b"ARTIST=Someone") + block(6, b"cover", last=True) + b"audio")
    note, removed = scrub.scrub_file(q)
    data = q.read_bytes()
    assert note == "metadata removed" and set(removed) == {"tags", "picture"}
    assert b"Someone" not in data and data.endswith(b"audio") and data[4] & 0x80  # the last block is marked


def test_unknown_and_clean_files_and_the_original(tmp_path) -> None:
    t = tmp_path / "a.txt"
    t.write_text("plain")
    assert scrub.scrub_file(t) == ("unknown format", []) and t.read_text() == "plain"
    src = tmp_path / "src.jpg"
    _jpeg(src)
    before = src.read_bytes()
    copy = tmp_path / "copy.jpg"
    copy.write_bytes(before)
    scrub.scrub_file(copy)
    assert src.read_bytes() == before and copy.read_bytes() != before  # the original is never changed
    clean = tmp_path / "clean.png"
    _png(clean)
    scrub.scrub_file(clean)
    assert scrub.scrub_file(clean)[0] == "no metadata found"


def test_a_private_copy_is_scrubbed(tmp_path) -> None:
    from rill.operations import Transfer

    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    _jpeg(src / "a.jpg")
    original = (src / "a.jpg").read_bytes()
    task = Transfer([str(src / "a.jpg")], str(dst), move=False)
    task.strip_meta = True
    task._total = 1
    task._done = 0
    task._copy_tree(src / "a.jpg", dst / "a.jpg")
    assert b"GPSDATA" not in (dst / "a.jpg").read_bytes()
    assert (src / "a.jpg").read_bytes() == original
    assert task.scrub_notes[0][1] == "metadata removed"


def test_a_move_inside_the_drive_is_scrubbed_where_it_arrives(tmp_path) -> None:
    from rill.operations import Transfer

    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    _jpeg(src / "a.jpg")
    seen = []
    task = Transfer([str(src / "a.jpg")], str(dst), move=True)
    task.strip_meta = True
    task.finished_step.connect(lambda step, text: seen.append(text))
    task.run()
    assert not (src / "a.jpg").exists() and b"GPSDATA" not in (dst / "a.jpg").read_bytes()
    assert seen and "metadata removed" in seen[0] and "Exif" in seen[0], seen


def test_the_finished_words() -> None:
    assert scrub.summary([]) == ""
    assert scrub.summary([("a.txt", "unknown format", [])]) == "unknown format"
    one = scrub.summary([("a.jpg", "metadata removed", ["Exif", "XMP"])])
    assert one == "metadata removed: Exif, XMP"
    both = scrub.summary([("a.jpg", "metadata removed", ["Exif"]), ("b.png", "metadata removed", ["text"]), ("c.txt", "unknown format", [])])
    assert both.startswith("metadata removed from 2 files: Exif, text") and "1 left as they are" in both


def _choice(theme="Basic Light", **settings):
    return scrub.date_choice(lambda k, d=None: settings.get(k, d), theme)


def test_the_date_of_a_copy_by_theme_and_choice() -> None:
    import random
    import time
    from datetime import datetime

    assert _choice() == ("unspecified", "") and scrub.date_for(_choice()) == 315532800
    retro = _choice("Retro Dark")
    assert retro[0] == "fixed" and datetime.fromtimestamp(scrub.date_for(retro)).year == 1985  # a date of the 1980s
    assert _choice("Retro Light", private_dates="unspecified") == ("unspecified", "")  # a choice beats the theme
    fixed = _choice(private_dates="fixed", private_date_fixed="2001-02-03 04:05")
    assert datetime.fromtimestamp(scrub.date_for(fixed)) == datetime(2001, 2, 3, 4, 5)
    assert scrub.date_for(_choice(private_dates="fixed", private_date_fixed="not a date")) == 315532800  # the fallback
    now = time.time()
    assert abs(scrub.date_for(_choice(private_dates="copy")) - now) < 5
    drawn = {scrub.date_for(_choice(private_dates="random", private_date_range="1990s"), random.Random(k)) for k in range(5)}
    assert len(drawn) == 5 and all(datetime.fromtimestamp(d).year == 1990 + 0 or 1990 <= datetime.fromtimestamp(d).year <= 1999 for d in drawn)
    year = scrub.date_for(_choice(private_dates="random", private_date_range="year"))
    assert now - 366 * 86400 <= year <= now + 5
    between = scrub.date_for(_choice(private_dates="random", private_date_range="2001-01-01..2001-01-02"))
    assert datetime(2001, 1, 1).timestamp() <= between <= datetime(2001, 1, 2).timestamp()


def test_a_private_copy_gets_the_chosen_date(tmp_path) -> None:
    from datetime import datetime

    from rill.operations import Transfer

    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    (src / "a.txt").write_text("x")
    task = Transfer([str(src / "a.txt")], str(dst), move=False)
    task.strip_meta = True
    task.date_choice = _choice(private_dates="fixed", private_date_fixed="2001-02-03 04:05")
    task.run()
    assert datetime.fromtimestamp((dst / "a.txt").stat().st_mtime) == datetime(2001, 2, 3, 4, 5)
    other = Transfer([str(src / "a.txt")], str(dst / ".."), move=False)  # no choice made: the unspecified date
    other.strip_meta = True
    other.run()
    assert int((tmp_path / "a.txt").stat().st_mtime) == 315532800


def test_keep_the_original_time(tmp_path) -> None:
    import os

    from rill.operations import Transfer

    assert _choice(private_dates="keep") == ("keep", "")
    src = tmp_path / "a.txt"
    src.write_text("x")
    os.utime(src, (1_000_000_000, 1_000_000_000))
    w = Transfer.__new__(Transfer)
    w.date_choice = ("keep", "")
    assert w._date(src) == 1_000_000_000
