"""What the dashboard card shows: the screen's words plus the layout's type styles, as plain JSON.
Pure Python (no Home Assistant imports), so it is tested without HA.

    model(layout, said) -> dict      said = renderer.words(layout, data, now)
    lines(said) -> dict              one line of plain text each for weather, trains, today, tomorrow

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


LIMIT = 255   # the most a sensor state can hold
SEP = " · "


def _cut(text: str | None) -> str | None:
    if not text:
        return None
    return text if len(text) <= LIMIT else text[: LIMIT - 1].rstrip() + "…"


def _grid_line(said: dict, row: str) -> str | None:
    for r in said.get("grid") or []:
        if r["row"] == row:
            return _cut(SEP.join(f"{c['label']}: {c['value']}" for c in r["cells"] if c["value"]))
    return None


def lines(said: dict) -> dict[str, str | None]:
    """The screen's words as short lines, for text sensors (phone widgets, voice, notifications).
    They say what the screen says; None where the screen has nothing to say."""
    w = said.get("weather") or {}
    weather = None
    if w:
        now = str(w.get("now", "")).removeprefix("Now ").strip()
        weather = f"{now} {w.get('condition', '')}".strip()
        weather += f" · H{str(w.get('high', '')).rstrip('°')} L{str(w.get('low', '')).rstrip('°')}"
        rain = w.get("rain")
        if rain and rain.startswith("Rain") and not rain.startswith("Rain:"):   # "Rain 10 AM to 12 PM"
            weather += f" · {rain}"
    trains = []
    for t in said.get("trains") or []:
        text = f"{t['line']} {t['status']}"
        if t.get("type"):
            text += f": {t['type']}"
        trains.append(text)
    if said.get("headway"):
        trains.append(said["headway"])
    return {
        "weather": _cut(weather),
        "trains": _cut(SEP.join(trains)),
        "today": _grid_line(said, "today"),
        "tomorrow": _grid_line(said, "tomorrow"),
    }
