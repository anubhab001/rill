"""The panda's legs go through four frames for each stride of the way it walks (no walking where it does not move)."""
import sys

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainter


def _frame(frac: float, phase: float = 0.0) -> QImage:
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication(sys.argv)
    from rill import progress_themes

    img = QImage(400, 40, QImage.Format_ARGB32)
    img.fill(0xFFFFFFFF)
    p = QPainter(img)
    progress_themes._panda(p, QRectF(0, 0, 400, 40), frac, phase)
    p.end()
    return img


def test_legs_follow_the_distance_not_the_clock() -> None:
    assert _frame(0.5, 0.0) == _frame(0.5, 0.37)  # standing still, the clock changes nothing
    # One stride is about 0.62 of the panda's height (30 px here) along a track of about 400 px: the four frames come within a few percent of the way.
    frames = {bytes(_frame(0.20 + k * 0.004).constBits()) for k in range(12)}
    assert len(frames) >= 8  # it moves, and the legs differ between frames


def test_four_poses_repeat_every_stride() -> None:
    from rill import progress_themes as pt

    seen = []
    for k in range(4):
        img = QImage(120, 60, QImage.Format_ARGB32)
        img.fill(0xFFFFFFFF)
        p = QPainter(img)
        p.translate(60, 55)
        pt._panda_side(p, 40.0, (k + 0.5) / 4)
        p.end()
        seen.append(bytes(img.constBits()))
    assert seen[0] == seen[2]  # the two frames with both pairs of legs under the body are alike
    assert len(set(seen)) == 3
