"""Every setting the dialogs offer is one the settings file keeps (a key missing from DEFAULTS was silently dropped on saving)."""
import re
from pathlib import Path

from rill import options, theme


def test_every_offered_setting_is_kept():
    src = (Path(options.__file__)).read_text(encoding="utf-8")
    offered = set(re.findall(r'self\.(?:combo|check)\("([a-z_]+)"', src)) | set(options.DEFAULTS)
    missing = sorted(k for k in offered if k not in theme.DEFAULTS and not k.startswith("show_"))
    assert missing == []
