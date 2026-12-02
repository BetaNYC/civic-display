"""Draw one screen. Pure: no Home Assistant, no network, no files written.

    render(layout, data, now, options) -> (picture bytes, boxes)

- layout: the screen's layout dict (positions, sizes, styles; see examples/kitchen-nyc.layout.json).
  Same keys as the x4-display kitchen layout (texts, boxes, spacing, values_style), plus `sources`
  (read by sources.py, not here) and an optional `clock` block.
- data: {"weather": SourceResult, "transit": ..., "headway": ..., "status_grid": ..., "battery": 87}
  from sources.gather() (or sources.sample()). A missing slot is drawn in its "unknown" form.
- now: the time to print (timezone-aware inside Home Assistant).
- options: format (png|jpeg), greys (4|2|full), crisp, jpeg_quality, rotate (cw|ccw|none), width, height.
- boxes: {item: [x0, y0, x1, y1]} where each item landed, before rotation (for a layout editor).

    render_all(...) -> (picture, upright picture, boxes): the upright one is for dashboards.
    words(layout, data, now) -> every word on the screen, for the dashboard card (card.py).

Ported from x4-display's render/kitchen.py (same drawing, item for item), made into a function.
Runs in Home Assistant's executor: Pillow work never blocks the event loop.
"""
from __future__ import annotations

import io
import textwrap
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .const import MAX_SIDE
from .sources import SEP, Headway, SourceResult, Weather

FONT_DIR = Path(__file__).resolve().parent / "fonts" / "atkinson-hyperlegible"
STYLES = ("plain", "bold", "italic", "bold italic")
# Each family: style -> file. Atkinson Hyperlegible (Braille Institute, SIL OFL; fonts/.../OFL.txt).
FONTS = {
    "atkinson": {"plain": "AtkinsonHyperlegible-Regular.ttf", "bold": "AtkinsonHyperlegible-Bold.ttf",
                 "italic": "AtkinsonHyperlegible-Italic.ttf", "bold italic": "AtkinsonHyperlegible-BoldItalic.ttf"},
}
DEFAULT_FONT = "atkinson"
CLOCK_DEFAULTS = {"show": "always", "format": "12h", "prefix": "as of ", "stale_after_min": 15,
                  "stale_style": "bold", "stale_grey": 0}
UNKNOWN_WEATHER = Weather(high="?", low="?", condition="?", now="?", hourly=None)


class BlankPicture(ValueError):
    """The drawing came out with no dark pixels at all. Never serve that (it would blank the screen)."""


@lru_cache(maxsize=64)
def font(size: int, style: str | bool = "plain", family: str = DEFAULT_FONT) -> ImageFont.FreeTypeFont:
    """style: plain, bold, italic or bold italic (True/False = bold/plain, as older layouts said)."""
    s = style if isinstance(style, str) and style in STYLES else ("bold" if style is True else "plain")
    files = FONTS.get(family, FONTS[DEFAULT_FONT])
    return ImageFont.truetype(str(FONT_DIR / files[s]), int(size))


def clock_text(now: datetime, fmt: str = "12h") -> str:
    """12h: '12:59 PM', '7:05 AM' (no leading zero). 24h: '12:59', '07:05'. Portable (no %-I)."""
    if fmt == "24h":
        return f"{now.hour:02d}:{now.minute:02d}"
    return f"{now.hour % 12 or 12}:{now.minute:02d} {'AM' if now.hour < 12 else 'PM'}"


def date_text(now: datetime) -> str:
    """'Wednesday, September 30' (no leading zero on the day)."""
    return f"{now:%A}, {now:%B} {now.day}"


def hour_text(t: datetime) -> str:
    return f"{t.hour % 12 or 12} {'AM' if t.hour < 12 else 'PM'}"


def pretty_types(raw: str, chars: int = 34) -> str:
    """'Planned - Part Suspended · Sunday Schedule' -> 'Planned: part suspended · Sunday schedule'."""
    out = []
    for t in str(raw).split(SEP):
        if t.startswith("Planned - "):
            t = "Planned: " + t[len("Planned - "):].lower()
        else:
            t = t[:1].upper() + t[1:].lower()
        out.append(t)
    return textwrap.shorten(SEP.join(out), chars, placeholder="…")


def rain_line(w: Weather, now: datetime) -> str:
    """First rainy stretch in the next hours of the hourly forecast (amounts in mm)."""
    if w.hourly is None:
        return "Rain: ?"
    wet = []
    for h in w.hourly[: w.hourly_hours]:
        if (h.precip_mm or 0) > w.min_mm:
            t = h.time
            if t.tzinfo is not None and now.tzinfo is not None:
                t = t.astimezone(now.tzinfo)
            wet.append(t)
    if not wet:
        return "No rain expected"
    return f"Rain around {hour_text(wet[0])}" if len(wet) == 1 else f"Rain {hour_text(wet[0])} to {hour_text(wet[-1])}"


def biggest_gap(h: Headway) -> int | None:
    """Biggest gap in minutes between the next three arrivals; None if fewer than two are known."""
    ts = h.arrivals[:3]
    if len(ts) < 2:
        return None
    return max(int((b - a).total_seconds() // 60) for a, b in zip(ts, ts[1:]))


def _data(v: Any) -> Any:
    return v.data if isinstance(v, SourceResult) else v


def _is_stale(data: dict, now: datetime, minutes: float) -> bool:
    times = [r.updated for r in data.values() if isinstance(r, SourceResult) and r.updated is not None]
    if not times:
        return False
    try:
        return (now - min(times)).total_seconds() > minutes * 60
    except TypeError:   # naive vs aware: can't tell, so don't claim stale
        return False


class _Canvas:
    """The drawing helpers from kitchen.py, bound to one picture."""

    def __init__(self, layout: dict, width: int, height: int):
        self.L = layout
        self.TX, self.BX = layout["texts"], layout["boxes"]
        self.family = layout.get("font", DEFAULT_FONT)
        if self.family not in FONTS:
            self.family = DEFAULT_FONT
        self.img = Image.new("L", (width, height), 255)
        self.d = ImageDraw.Draw(self.img)
        self.drawn: dict[str, list[int]] = {}

    def font(self, size: int, style: Any) -> ImageFont.FreeTypeFont:
        return font(int(size), style, self.family)

    @staticmethod
    def style(t: dict) -> str:
        return t.get("style") or ("bold" if t.get("bold") else "plain")   # older layouts said bold: true/false

    def put(self, name, text, dx=0, dy=0, sty=None, grey=None, anchor="la", multiline=False, x=None):
        """Draw text with item `name`'s settings, shifted by dx/dy; remember where it landed."""
        t = self.TX[name]
        f = self.font(t["size"], self.style(t) if sty is None else sty)
        xy = ((t["x"] if x is None else x) + dx, t["y"] + dy)
        fill = t["grey"] if grey is None else grey
        if multiline:
            self.d.multiline_text(xy, text, font=f, fill=fill)
            bb = self.d.multiline_textbbox(xy, text, font=f)
        else:
            self.d.text(xy, text, font=f, fill=fill, anchor=anchor)
            bb = self.d.textbbox(xy, text, font=f, anchor=anchor)
        o = self.drawn.setdefault(name, list(bb))
        self.drawn[name] = [min(o[0], bb[0]), min(o[1], bb[1]), max(o[2], bb[2]), max(o[3], bb[3])]
        return bb

    def box(self, name):
        b = self.BX[name]
        self.d.rounded_rectangle((b["x0"], b["y0"], b["x1"], b["y1"]), radius=14, outline=0, width=3)
        self.drawn["box:" + name] = [b["x0"], b["y0"], b["x1"], b["y1"]]

    def fit(self, text, f, width, lines):
        """Wrap text into at most `lines` lines no wider than `width` pixels (measured, so any font works).
        Breaks between words; a word too long for a line is cut. If it still doesn't fit, the last line ends in …"""
        d = self.d
        out, cur = [], ""
        for w in str(text).split():
            while d.textlength(w, font=f) > width:            # a single word wider than the line
                i = len(w)
                while i > 1 and d.textlength(w[:i], font=f) > width:
                    i -= 1
                if cur:
                    out.append(cur)
                    cur = ""
                out.append(w[:i])
                w = w[i:]
            trial = f"{cur} {w}" if cur else w
            if d.textlength(trial, font=f) <= width:
                cur = trial
            else:
                out.append(cur)
                cur = w
        if cur:
            out.append(cur)
        if len(out) > lines:
            last = out[lines - 1]
            while last and d.textlength(last + "…", font=f) > width:
                last = last[:-1].rstrip()
            out = out[: lines - 1] + [last.rstrip(" ·,") + "…"]
        return "\n".join(out)

    def put_fit(self, name, text, dy=0):
        """A train text that wraps to its item's `lines` within the trains box.
        Returns how much taller than one line it came out."""
        t = self.TX[name]
        f = self.font(t["size"], self.style(t))
        width = self.BX["trains"]["x1"] - 12 - t["x"]
        body = self.fit(text, f, width, t.get("lines", 2))
        bb = self.put(name, body, dy=dy, multiline=True)
        one = self.d.textbbox((t["x"], t["y"] + dy), body.split("\n")[0], font=f)
        return bb[3] - one[3]


def words(layout: dict, data: dict, now: datetime) -> dict:
    """Every word the screen shows, and which ones are emphasized. No positions, no pixels.
    The picture (draw) and the dashboard card (card.py) both read this, so they always say the same."""
    clock = {**CLOCK_DEFAULTS, **(layout.get("clock") or {})}

    # header: date, then "as of 12:59 PM  ·  battery 87%"
    btxt, low = "", False
    batt = data.get("battery")
    if isinstance(batt, (int, float)) and not isinstance(batt, bool):
        b = int(float(batt))
        low = b < 20
        btxt = f"battery {b}%" + (" LOW" if low else "")
    show = clock.get("show", "always")
    stale = show == "when_stale" and _is_stale(data, now, float(clock.get("stale_after_min", 15)))
    parts = []
    if show == "always" or stale:
        parts.append(str(clock.get("prefix", "as of ")) + clock_text(now, clock.get("format", "12h")))
    if btxt:
        parts.append(btxt)
    status_style = status_grey = None
    if low:
        status_style, status_grey = "bold", 0
    elif stale:
        status_style, status_grey = clock.get("stale_style", "bold"), clock.get("stale_grey", 0)

    w = _data(data.get("weather")) or UNKNOWN_WEATHER
    cond = str(w.condition).replace("partlycloudy", "partly cloudy").replace("-", " ").capitalize()

    trains = []
    for row in _data(data.get("transit")) or []:
        t = {"line": row.line, "state": row.status,
             "status": {"good": "Good service", "disrupted": "Not normal"}.get(row.status, "No data"),
             "type": None, "detail": None, "notice": None}
        if row.status == "disrupted":
            t["type"] = pretty_types(SEP.join(row.kind), 200) if row.kind else None   # "" still takes its line
            t["detail"] = row.detail or ""
        elif row.status == "good" and row.notices:
            t["notice"] = "Notice: " + pretty_types(SEP.join(row.notices), 200)
        trains.append(t)
    headway = None
    hw = _data(data.get("headway"))
    if isinstance(hw, Headway):
        gap = biggest_gap(hw)
        if gap is not None and gap > hw.threshold_min:
            headway = f"{hw.line} trains {gap} min apart"

    # status grid: today and tomorrow. Tomorrow is emphasized only where it changes.
    vs = layout.get("values_style") or {"today": "bold", "tomorrow_changed": "bold", "tomorrow_same": "plain"}
    items = layout.get("texts") or {}
    grid = []
    cells = _data(data.get("status_grid")) or []
    for r, label in enumerate(("today", "tomorrow")):
        out = []
        for cell in cells:
            if cell.item not in items:
                continue
            raw = cell.today if r == 0 else cell.tomorrow
            if raw is None:   # no entity for it: nothing drawn, but the card keeps the column
                out.append({"item": cell.item, "label": cell.label, "value": None, "style": None})
                continue
            v = raw.title()
            if r == 0:
                vsty = vs["today"]
            else:
                vsty = vs["tomorrow_changed"] if v != cell.today.title() else vs["tomorrow_same"]
            out.append({"item": cell.item, "label": cell.label, "value": v, "style": vsty})
        grid.append({"row": label, "label": label.title(), "cells": out})

    return {
        "date": date_text(now),
        "status": "  ·  ".join(parts) if parts else None,
        "status_style": status_style, "status_grey": status_grey,
        "weather": {"high": f"{w.high}°", "low": f"{w.low}°", "condition": cond,
                    "rain": rain_line(w, now), "now": f"Now {w.now}°"},
        "trains": trains, "headway": headway, "grid": grid,
    }


def draw(layout: dict, data: dict, now: datetime, width: int = 800, height: int = 480) -> tuple[Image.Image, dict]:
    """Draw the landscape picture (mode L, not yet turned). Returns (image, boxes)."""
    c = _Canvas(layout, width, height)
    TX = c.TX
    say = words(layout, data, now)

    c.put("date", say["date"])
    if say["status"]:
        c.put("status", say["status"], anchor="ra", sty=say["status_style"], grey=say["status_grey"])

    # weather (left, big)
    c.box("weather")
    w = say["weather"]
    for k, lbl in (("high", "High"), ("low", "Low")):
        c.put(f"{k}_label", lbl)
        c.put(k, w[k])
    c.put("condition", w["condition"])
    c.put("rain", w["rain"])
    c.put("now", w["now"])

    # trains (right, big): one row per line, plain text labels only (transit agencies' terms bar route bullets)
    c.box("trains")
    row_gap = layout.get("spacing", {}).get("train_rows", 141)
    for i, row in enumerate(say["trains"]):
        dy = i * row_gap
        c.put("train_letter", row["line"], dy=dy)
        c.put("train_status", row["status"], dy=dy)
        if row["state"] == "disrupted":
            extra = 0
            if row["type"] is not None:   # the details move down when the type wraps to a second line
                extra = c.put_fit("train_type", row["type"], dy=dy)
            c.put_fit("train_detail", row["detail"], dy=dy + extra)
        elif row["notice"]:
            c.put_fit("train_notice", row["notice"], dy=dy)
    if say["headway"]:
        c.put("headway", say["headway"])

    # status grid (bottom, small)
    c.box("311")
    row2 = TX["tomorrow_label"]["y"] - TX["today_label"]["y"]
    for r, row in enumerate(say["grid"]):
        c.put(f"{row['row']}_label", row["label"])
        for cell in row["cells"]:
            if cell["value"] is None:
                continue
            lbl = f"{cell['label']}: "
            c.put(cell["item"], lbl, dy=r * row2)
            t = TX[cell["item"]]
            c.put(cell["item"], cell["value"], dy=r * row2, sty=cell["style"], grey=0,
                  x=t["x"] + c.d.textlength(lbl, font=c.font(t["size"], c.style(t))))
    return c.img, c.drawn


def encode(img: Image.Image, options: dict) -> bytes:
    """Turn, check, reduce greys and save. PNG greys: 4 (default), 2 or full; crisp narrows the
    half-tone bands at 4 greys. JPEG: quality (default 30); greys are left alone (they make JPEG bigger)."""
    rot = options.get("rotate", "cw")
    if rot == "cw":
        img = img.transpose(Image.Transpose.ROTATE_270)
    elif rot == "ccw":
        img = img.transpose(Image.Transpose.ROTATE_90)
    if max(img.size) > MAX_SIDE:
        raise ValueError(f"picture is {img.size[0]}x{img.size[1]}; the X4 refuses anything over {MAX_SIDE} px a side")
    if img.getextrema()[0] >= 200:
        raise BlankPicture("the picture has no dark pixels")
    buf = io.BytesIO()
    if options.get("format", "png") == "jpeg":
        img.save(buf, "JPEG", quality=int(options.get("jpeg_quality", 30)), optimize=True)
        return buf.getvalue()
    greys = str(options.get("greys", "4"))
    if greys == "4" and options.get("crisp", True):
        # narrower in-between bands: letter edges carry fewer half-tones, grey text (60-90) stays dark grey
        img = img.convert("L").point(lambda v: 0 if v <= 55 else 85 if v <= 140 else 170 if v <= 190 else 255)
    elif greys in ("2", "4"):
        step = 255 / (int(greys) - 1)
        img = img.convert("L").point(lambda v: round(round(v / step) * step))
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def render(layout: dict, data: dict, now: datetime, options: dict | None = None) -> tuple[bytes, dict]:
    """The whole job: draw, turn, encode. Raises on a broken layout; the caller keeps its last good picture."""
    options = options or {}
    img, boxes = draw(layout, data, now, int(options.get("width", 800)), int(options.get("height", 480)))
    return encode(img, options), boxes


def render_all(layout: dict, data: dict, now: datetime, options: dict | None = None) -> tuple[bytes, bytes, dict]:
    """Draw once, encode twice: (picture for the screen, the same picture upright for dashboards, boxes).
    Upright means not turned, so it reads the right way up in a browser. Same format and greys."""
    options = options or {}
    img, boxes = draw(layout, data, now, int(options.get("width", 800)), int(options.get("height", 480)))
    picture = encode(img, options)
    upright = picture if options.get("rotate", "cw") == "none" else encode(img, {**options, "rotate": "none"})
    return picture, upright, boxes


def content_type(options: dict) -> str:
    return "image/jpeg" if options.get("format") == "jpeg" else "image/png"
