"""Check a layout before it is saved or drawn. Pure Python (no Home Assistant).

A layout is the x4-display kitchen layout format (texts, boxes, spacing, values_style, font) plus:
  - `sources`: which entities feed each slot (see sources.py), and
  - `clock`: the optional header clock (show always / never / when_stale, 12h or 24h).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .renderer import FONTS, STYLES
from .sources import METHODS, SLOTS

REQUIRED_TEXTS = ("date", "status", "high_label", "high", "low_label", "low", "condition", "rain", "now",
                  "train_letter", "train_status", "train_type", "train_detail", "train_notice", "headway",
                  "today_label", "tomorrow_label")
REQUIRED_BOXES = ("weather", "trains", "311")
ENTITY_ID = re.compile(r"^[a-z_][a-z0-9_]*\.[a-z0-9_]+$")
EXAMPLES = Path(__file__).resolve().parent / "examples"


class LayoutError(ValueError):
    """The layout can't be used. The message says what to fix, in plain words."""


def _int(v, lo, hi, where):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        raise LayoutError(f"{where} must be a number from {lo} to {hi}.")


def _entity(v, where):
    if not isinstance(v, str) or not ENTITY_ID.match(v):
        raise LayoutError(f"{where} must be an entity id like sensor.my_sensor (got {v!r}).")


def validate(layout) -> dict:
    """Return the layout if it is usable; raise LayoutError saying what is wrong."""
    if not isinstance(layout, dict):
        raise LayoutError("The layout must be a JSON object.")
    if layout.get("font", "atkinson") not in FONTS:
        raise LayoutError(f"font must be one of: {', '.join(FONTS)}.")
    texts, boxes = layout.get("texts"), layout.get("boxes")
    if not isinstance(texts, dict) or not isinstance(boxes, dict):
        raise LayoutError("The layout needs 'texts' and 'boxes'.")
    for name in REQUIRED_TEXTS:
        if name not in texts:
            raise LayoutError(f"texts is missing '{name}'.")
    for name in REQUIRED_BOXES:
        if name not in boxes:
            raise LayoutError(f"boxes is missing '{name}'.")
    for name, t in texts.items():
        if not isinstance(t, dict):
            raise LayoutError(f"texts.{name} must be an object.")
        _int(t.get("x"), -2000, 2000, f"texts.{name}.x")
        _int(t.get("y"), -2000, 2000, f"texts.{name}.y")
        _int(t.get("size"), 6, 300, f"texts.{name}.size")
        _int(t.get("grey", 0), 0, 255, f"texts.{name}.grey")
        if "style" in t and t["style"] not in STYLES:
            raise LayoutError(f"texts.{name}.style must be one of: {', '.join(STYLES)}.")
        if "lines" in t:
            _int(t["lines"], 1, 6, f"texts.{name}.lines")
    for name, b in boxes.items():
        if not isinstance(b, dict):
            raise LayoutError(f"boxes.{name} must be an object.")
        for k in ("x0", "y0", "x1", "y1"):
            _int(b.get(k), -2000, 2000, f"boxes.{name}.{k}")
    _int(layout.get("spacing", {}).get("train_rows", 141), 0, 1000, "spacing.train_rows")
    vs = layout.get("values_style")
    if vs is not None:
        for k in ("today", "tomorrow_changed", "tomorrow_same"):
            if vs.get(k) not in STYLES:
                raise LayoutError(f"values_style.{k} must be one of: {', '.join(STYLES)}.")
    clock = layout.get("clock") or {}
    if clock.get("show", "always") not in ("always", "never", "when_stale"):
        raise LayoutError("clock.show must be always, never or when_stale.")
    if clock.get("format", "12h") not in ("12h", "24h"):
        raise LayoutError("clock.format must be 12h or 24h.")
    if "stale_after_min" in clock:
        _int(clock["stale_after_min"], 1, 1440, "clock.stale_after_min")
    if "stale_style" in clock and clock["stale_style"] not in STYLES:
        raise LayoutError(f"clock.stale_style must be one of: {', '.join(STYLES)}.")
    _validate_sources(layout.get("sources") or {})
    return layout


def _validate_sources(sources) -> None:
    if not isinstance(sources, dict):
        raise LayoutError("sources must be an object.")
    for slot, src in sources.items():
        if slot not in SLOTS:
            raise LayoutError(f"sources.{slot}: unknown slot. Use: {', '.join(SLOTS)}.")
        if not isinstance(src, dict):
            raise LayoutError(f"sources.{slot} must be an object.")
        if src.get("kind") != SLOTS[slot]:
            raise LayoutError(f"sources.{slot} must have kind '{SLOTS[slot]}' (got {src.get('kind')!r}).")
        if src.get("method", "entities") not in METHODS:
            raise LayoutError(f"sources.{slot}.method must be one of: {', '.join(METHODS)}.")
        where = f"sources.{slot}"
        if slot == "weather":
            if src.get("entity"):
                _entity(src["entity"], f"{where}.entity")
                if not src["entity"].startswith("weather."):
                    raise LayoutError(f"{where}.entity must be a weather.* entity.")
            for k in ("high", "low", "condition", "now"):
                if src.get(k):
                    _entity(src[k], f"{where}.{k}")
        elif slot == "transit":
            rows = src.get("rows")
            if not isinstance(rows, list) or not rows:
                raise LayoutError(f"{where}.rows must be a list with at least one line.")
            for i, row in enumerate(rows):
                if not isinstance(row, dict) or not str(row.get("line", "")).strip():
                    raise LayoutError(f"{where}.rows[{i}] needs a 'line' label.")
                _entity(row.get("detail"), f"{where}.rows[{i}].detail")
                for k in ("type", "notices"):
                    if row.get(k):
                        _entity(row[k], f"{where}.rows[{i}].{k}")
        elif slot == "headway":
            arr = src.get("arrivals")
            if not isinstance(arr, list) or not 2 <= len(arr) <= 5:
                raise LayoutError(f"{where}.arrivals must list 2 to 5 arrival-time entities.")
            for i, e in enumerate(arr):
                _entity(e, f"{where}.arrivals[{i}]")
        elif slot == "status_grid":
            cells = src.get("cells")
            if not isinstance(cells, list):
                raise LayoutError(f"{where}.cells must be a list.")
            for i, cell in enumerate(cells):
                if not isinstance(cell, dict) or not cell.get("label"):
                    raise LayoutError(f"{where}.cells[{i}] needs a 'label'.")
                _entity(cell.get("today"), f"{where}.cells[{i}].today")
                if cell.get("tomorrow"):
                    _entity(cell["tomorrow"], f"{where}.cells[{i}].tomorrow")


def parse(text: str) -> dict:
    """JSON text from the config flow -> a checked layout."""
    try:
        layout = json.loads(text)
    except json.JSONDecodeError as err:
        raise LayoutError(f"Not valid JSON: {err.msg} (line {err.lineno}, column {err.colno}).") from err
    return validate(layout)


def example(name: str = "kitchen-nyc.layout.json") -> dict:
    """The bundled example layout (generic placeholder entity ids)."""
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


# What the layout editor (Phase 2, see docs/roadmap.md) may change. Everything else, like `sources` and `clock`, comes
# from the saved layout, so a drag can never rewire which entities feed the screen.
EDITABLE = ("texts", "boxes", "spacing", "values_style", "font")


def apply_edit(new, saved: dict) -> dict:
    """The editor's layout -> a checked layout to save or preview.

    Takes only the EDITABLE parts from `new` and keeps the rest of `saved`. The editor must send the
    same items the saved layout has (it moves things; it doesn't add or remove them)."""
    if not isinstance(new, dict):
        raise LayoutError("The layout must be a JSON object.")
    out = {k: v for k, v in saved.items() if k not in EDITABLE}
    for k in EDITABLE:
        if k in new:
            out[k] = new[k]
        elif k in saved:
            out[k] = saved[k]
    for part in ("texts", "boxes"):
        if not isinstance(out.get(part), dict) or set(out[part]) != set(saved.get(part) or {}):
            raise LayoutError(f"{part}: the items differ from the saved layout. Reload the editor.")
    return validate(json.loads(json.dumps(out)))   # a deep copy: never share objects with `saved`
