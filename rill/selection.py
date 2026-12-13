"""Selection mode with check boxes (Settings > Selection): A small box at the icon's corner shows what is chosen. Boxes show never, on hover, or always (Settings: check_boxes); Ctrl+Space starts the selection mode (Settings: selection_key), where a click on any item turns its box on or off, a folder is not opened, and Enter does the same for the item in use; Esc leaves the mode."""

from __future__ import annotations

from PySide6.QtCore import QRect

BOX = 14


class State:
    """What is in force for every list: the mode (started by Ctrl+Space) and when the boxes show."""

    mode = False
    boxes = "hover"  # never, hover or always


def box_rect(row: QRect, rtl: bool = False) -> QRect:
    """The check box in a row: at the leading edge, centered up and down."""
    x = row.right() - BOX - 1 if rtl else row.left() + 2
    return QRect(x, row.top() + (row.height() - BOX) // 2, BOX, BOX)


def shown(hovered: bool, selected: bool) -> bool:
    """Whether a row has its box drawn now: always in the selection mode and under "always"; on hover (and where it is chosen) under "hover"."""
    if State.mode or State.boxes == "always":
        return True
    return State.boxes == "hover" and (hovered or selected)


def clicks_box(row: QRect, pos, rtl: bool, hovered: bool, selected: bool) -> bool:
    """Whether a click at pos turns the box of this row: anywhere on the row in the selection mode, else on the box when it shows."""
    if State.mode:
        return True
    return shown(hovered, selected) and box_rect(row, rtl).contains(pos)
