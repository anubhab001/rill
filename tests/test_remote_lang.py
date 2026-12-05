"""Every text the remote code shows has its English id and a Bengali word, and the ids are the remote ones (so an edition without remote can drop them)."""

import re
from pathlib import Path

from rill import i18n

ROOT = Path(__file__).resolve().parents[1] / "rill"


def _source() -> str:
    return "".join(f.read_text(encoding="utf-8") for f in (ROOT / "remote").glob("*.py"))


def test_every_remote_text_is_translated():
    en = i18n.english_ids()
    bn = i18n._read(i18n.shipped_dir() / "bn.yaml")[1]
    src = _source()
    values = set(en.values())
    shown = set(re.findall(r'\bt\("([^"]+)"\)', src))
    assert not [s for s in shown if s not in values], [s for s in shown if s not in values]
    ids = set(re.findall(r'tid\("([a-z_]+)"', src))
    assert ids <= set(en) and ids <= set(bn)
    remote_ids = [k for k in en if k.startswith("remote_")]
    assert remote_ids and all(k in bn for k in remote_ids)
    # Parts of a composed text survive in Bengali
    for k in remote_ids:
        assert set(re.findall(r"{(\w+)}", en[k])) == set(re.findall(r"{(\w+)}", bn[k])), k
