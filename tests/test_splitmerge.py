"""Split and merge: parts under the size, a manifest, a merge that checks and never overwrites, and undo."""

import pytest

from rill import shared_archive, splitmerge
from rill.operations import History


def test_split_and_merge_round_trip_with_undo(tmp_path):
    f = tmp_path / "big.bin"
    data = bytes(range(256)) * 9000  # about 2.2 MB
    f.write_bytes(data)
    step = splitmerge.split(str(f), 1)
    parts = sorted(tmp_path.glob("big.bin.0*"))
    assert [p.name for p in parts] == ["big.bin.001", "big.bin.002", "big.bin.003"] and (tmp_path / "big.bin.parts.json").is_file()
    assert all(p.stat().st_size <= 1 << 20 for p in parts) and step.note == "1"
    h = History(limit=10)
    h.push(step)
    h.undo()
    assert not list(tmp_path.glob("big.bin.*")) and f.exists()
    h.redo()
    assert len(list(tmp_path.glob("big.bin.0*"))) == 3
    f.unlink()
    m = splitmerge.merge(str(tmp_path / "big.bin.002"))  # any part will do
    assert (tmp_path / "big.bin").read_bytes() == data and m.kind == "merge"
    again = splitmerge.merge(str(tmp_path / "big.bin.parts.json"))  # the name is taken: a free one
    assert again.pairs[0][1].endswith("big (2).bin")
    assert (tmp_path / "big.bin").read_bytes() == data


def test_a_damaged_part_stops_the_merge_and_leaves_nothing(tmp_path):
    f = tmp_path / "x.bin"
    f.write_bytes(b"abc" * 500000)
    splitmerge.split(str(f), 1)
    f.unlink()
    p = tmp_path / "x.bin.002"
    p.write_bytes(p.read_bytes()[:-1] + b"Z")
    with pytest.raises(shared_archive.ArchiveError):
        splitmerge.merge(str(tmp_path / "x.bin.parts.json"))
    assert not (tmp_path / "x.bin").exists() and not list(tmp_path.glob("*.part"))
    (tmp_path / "x.bin.parts.json").unlink()
    with pytest.raises(OSError):
        splitmerge.merge(str(p))


def test_which_names_are_parts():
    assert splitmerge.is_part("a/b.bin.001") and splitmerge.is_part("b.parts.json") and not splitmerge.is_part("b.bin") and not splitmerge.is_part("b.1")
    assert splitmerge.manifest_of("d/b.bin.003").name == "b.bin.parts.json"
