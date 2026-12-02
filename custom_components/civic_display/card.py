"""What the dashboard card shows: the screen's words plus the layout's type styles, as plain JSON.
Pure Python (no Home Assistant imports), so it is tested without HA.

    model(layout, said) -> dict      said = renderer.words(layout, data, now)

The card (frontend/civic-display-card.js) lays the words out itself, so it can reflow on a phone.
It takes from the layout only what makes it look like the screen:
- each item's size (in picture pixels), style (plain, bold, italic) and grey,
- how wide the weather box is against the trains box (the two columns' split).
Positions are not sent: the card is not a copy of the picture (the Upright picture entity is that).
"""
from __future__ import annotations

from typing import Any

VERSION = 1   # bump when the shape below changes; the card checks it
ITEMS = ("date", "status", "high_label", "high", "low_label", "low", "condition", "rain", "now",
         "train_letter", "train_status", "train_type", "train_detail", "train_notice", "headway",
         "today_label", "tomorrow_label")


def _style(t: dict) -> dict:
    style = t.get("style") or ("bold" if t.get("bold") else "plain")   # older layouts said bold: true/false
    return {"size": t.get("size", 18), "style": style, "grey": t.get("grey", 0)}


def _width(box: dict | None) -> int:
    if not box:
        return 1
    return max(1, int(box.get("x1", 1)) - int(box.get("x0", 0)))


def model(layout: dict, said: dict, width: int = 800) -> dict[str, Any]:
    texts = layout.get("texts") or {}
    styles = {k: _style(texts[k]) for k in ITEMS if k in texts}
    # grid cells (parking, trash, ...) each have their own text item
    for row in said.get("grid") or []:
        for cell in row["cells"]:
            if cell["item"] in texts and cell["item"] not in styles:
                styles[cell["item"]] = _style(texts[cell["item"]])
    boxes = layout.get("boxes") or {}
    return {
        "version": VERSION,
        "width": width,   # the picture's width: the card turns pixel sizes into fractions of it
        "columns": [_width(boxes.get("weather")), _width(boxes.get("trains"))],
        "styles": styles,
        "words": said,
    }
