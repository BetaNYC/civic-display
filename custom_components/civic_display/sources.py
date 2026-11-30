"""Data sources: turn Home Assistant states into the small, fixed shapes the renderer draws.
Pure Python (no Home Assistant imports), so it is tested without HA.

Phase 1 has one method, "entities" (see docs/roadmap.md): the layout's `sources` block maps each slot to
entity ids the user already has. Nothing about where anyone lives is in this code: every entity id
comes from the layout, which the user sets up in Home Assistant.

Slots (fixed in phase 1, one per box on the screen):
    weather      kind "weather"         high, low, condition, now, hourly rain
    transit      kind "transit_status"  one row per line: good / disrupted / unknown
    headway      kind "headway"         next few arrivals; the renderer shows the biggest gap
    status_grid  kind "status_grid"     today / tomorrow cells (e.g. city services)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Literal

SLOTS = {"weather": "weather", "transit": "transit_status", "headway": "headway", "status_grid": "status_grid"}
METHODS = ("entities",)
BAD = {"", "none", "unknown", "unavailable", "?"}   # states that mean "no value"
SEP = " · "                                         # how list-like sensor states join their items


@dataclass
class StateInfo:
    """What the renderer needs from one HA state. The HA side builds these from hass.states."""
    state: str
    attributes: dict = field(default_factory=dict)
    reported: datetime | None = None   # last time the entity was written (last_reported), for staleness


StateGetter = Callable[[str], "StateInfo | None"]


@dataclass
class SourceResult:
    data: Any = None                  # None = no data at all
    updated: datetime | None = None   # oldest write time among its inputs
    ok: bool = True
    note: str | None = None           # short reason for the log; never drawn


@dataclass
class TransitRow:
    line: str
    status: Literal["good", "disrupted", "unknown"]
    kind: list[str] = field(default_factory=list)
    detail: str | None = None
    notices: list[str] = field(default_factory=list)


@dataclass
class GridCell:
    label: str
    item: str            # which layout text item places this cell ("parking", "trash", ...)
    today: str
    tomorrow: str | None  # None = no tomorrow entity mapped


@dataclass
class HourlyPoint:
    time: datetime
    precip_mm: float | None


@dataclass
class Weather:
    high: str
    low: str
    condition: str
    now: str
    unit: str | None = None
    hourly: list[HourlyPoint] | None = None   # None = forecast failed; [] = no hours
    hourly_hours: int = 16
    min_mm: float = 0.1


@dataclass
class Headway:
    line: str
    arrivals: list[datetime]
    threshold_min: int = 12


# ---------------------------------------------------------------- helpers

def _value(v: Any) -> str:
    """A number or word as drawn. Whole numbers lose their .0; no value is '?'."""
    if v is None:
        return "?"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int, float)):
        return str(int(round(v)))   # temperatures and counts are drawn whole
    s = str(v).strip()
    return "?" if s.lower() in BAD else s


def _items(raw: str | None) -> list[str]:
    if raw is None or raw.strip().lower() in BAD:
        return []
    return [p.strip() for p in raw.split(SEP) if p.strip()]


class _Reader:
    """Reads states and remembers the oldest write time among them."""

    def __init__(self, get: StateGetter):
        self.get = get
        self.oldest: datetime | None = None
        self.missing: list[str] = []

    def state(self, entity_id: str | None) -> str | None:
        info = self.info(entity_id)
        return None if info is None else info.state

    def info(self, entity_id: str | None) -> StateInfo | None:
        if not entity_id:
            return None
        info = self.get(entity_id)
        if info is None:
            self.missing.append(entity_id)
            return None
        if info.reported is not None and (self.oldest is None or info.reported < self.oldest):
            self.oldest = info.reported
        return info

    def result(self, data: Any) -> SourceResult:
        note = ("missing: " + ", ".join(self.missing)) if self.missing else None
        return SourceResult(data=data, updated=self.oldest, ok=not self.missing, note=note)


def _parse_time(v: Any) -> datetime | None:
    if isinstance(v, datetime):
        return v
    try:
        return datetime.fromisoformat(str(v))
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- one function per kind

def weather_from(src: dict, get: StateGetter, forecasts: dict | None) -> SourceResult:
    """forecasts: {"hourly": [...] or None, "daily": [...] or None} from weather.get_forecasts."""
    r = _Reader(get)
    forecasts = forecasts or {}
    w = r.info(src.get("entity"))
    attrs = w.attributes if w else {}
    daily = forecasts.get("daily") or []
    first = daily[0] if daily and isinstance(daily[0], dict) else {}

    def pick(key: str, fallback: Any) -> str:
        if src.get(key):
            return _value(r.state(src[key]))
        return _value(fallback)

    hourly_raw = forecasts.get("hourly")
    hourly = None
    if isinstance(hourly_raw, list):
        hourly = []
        for h in hourly_raw:
            t = _parse_time(h.get("datetime")) if isinstance(h, dict) else None
            if t is None:
                continue
            mm = h.get("precipitation")
            hourly.append(HourlyPoint(t, float(mm) if isinstance(mm, (int, float)) else None))
    data = Weather(
        high=pick("high", first.get("temperature")),
        low=pick("low", first.get("templow")),
        condition=pick("condition", w.state if w else None),
        now=pick("now", attrs.get("temperature")),
        unit=attrs.get("temperature_unit"),
        hourly=hourly,
        hourly_hours=int(src.get("hourly_hours", 16)),
        min_mm=float(src.get("min_mm", 0.1)),
    )
    res = r.result(data)
    if src.get("entity") and hourly is None:
        res.ok, res.note = False, (res.note + "; " if res.note else "") + "no hourly forecast"
    return res


def transit_from(src: dict, get: StateGetter) -> SourceResult:
    r = _Reader(get)
    good_word = src.get("good_word", "Good service")
    rows = []
    for row in src.get("rows", []):
        detail = r.state(row.get("detail"))
        types = r.state(row.get("type"))
        notices = r.state(row.get("notices"))
        if detail is None or detail.strip().lower() in BAD:
            status = "unknown"
        elif detail == good_word:
            status = "good"
        else:
            status = "disrupted"
        rows.append(TransitRow(line=str(row.get("line", "?")), status=status, kind=_items(types),
                               detail=None if status != "disrupted" else detail, notices=_items(notices)))
    return r.result(rows)


def headway_from(src: dict, get: StateGetter) -> SourceResult:
    r = _Reader(get)
    times = [t for t in (_parse_time(r.state(e)) for e in src.get("arrivals", [])) if t is not None]
    times.sort()
    return r.result(Headway(line=str(src.get("line", "")), arrivals=times,
                            threshold_min=int(src.get("threshold_min", 12))))


def grid_from(src: dict, get: StateGetter) -> SourceResult:
    r = _Reader(get)
    cells = []
    for c in src.get("cells", []):
        label = str(c.get("label", "?"))
        today = _value(r.state(c.get("today")))
        tomorrow = _value(r.state(c["tomorrow"])) if c.get("tomorrow") else None
        cells.append(GridCell(label=label, item=str(c.get("item") or label.lower()), today=today, tomorrow=tomorrow))
    return r.result(cells)


def gather(sources: dict, get: StateGetter, forecasts: dict | None = None) -> dict[str, SourceResult]:
    """All slots at once: {slot: SourceResult}. A slot with no source is left out (drawn as unknown).
    Never raises for bad data: a broken slot comes back with ok=False and a note."""
    out: dict[str, SourceResult] = {}
    for slot, src in (sources or {}).items():
        try:
            if slot == "weather":
                out[slot] = weather_from(src, get, forecasts)
            elif slot == "transit":
                out[slot] = transit_from(src, get)
            elif slot == "headway":
                out[slot] = headway_from(src, get)
            elif slot == "status_grid":
                out[slot] = grid_from(src, get)
        except Exception as err:  # noqa: BLE001 - one bad slot must not stop the others
            out[slot] = SourceResult(ok=False, note=f"{type(err).__name__}: {err}")
    return out


def watched_entities(sources: dict) -> set[str]:
    """Every entity id the sources read: a change to any of them should re-render."""
    found: set[str] = set()

    def walk(v: Any, key: str = "") -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, k)
        elif isinstance(v, list):
            for x in v:
                walk(x, key)
        elif isinstance(v, str) and key in ("entity", "high", "low", "condition", "now", "detail", "type",
                                            "notices", "arrivals", "today", "tomorrow"):
            found.add(v)

    walk(sources or {})
    return found


def oldest_update(results: dict[str, SourceResult]) -> datetime | None:
    times = [r.updated for r in results.values() if r.updated is not None]
    return min(times) if times else None


# ---------------------------------------------------------------- sample data (made up, generic)

LONG_TYPE = "Planned - Stops Skipped · Planned - Reroute · Delays"
LONG_TEXT = ("Line A trains skip three stations in each direction while crews make station repairs. "
             "Take a train going the other way to a stop where you can transfer.")


def sample(n: int = 1, now: datetime | None = None) -> dict[str, SourceResult]:
    """The longest likely text in every slot, so a layout can be checked for overlaps on a bad day.
    1: line A disrupted, line B good with notices. 2: both disrupted. Made-up text, no real places."""
    now = now or datetime(2026, 9, 30, 12, 59)
    day = (now + timedelta(days=1)).replace(minute=0, second=0, microsecond=0)
    hourly = [HourlyPoint(day.replace(hour=h), 2.0 if 10 <= h <= 12 else 0.0) for h in range(0, 16)]
    weather = Weather(high="100", low="-10", condition="lightning-rainy", now="-10", unit="°F", hourly=hourly)
    rows = [TransitRow("A", "disrupted", LONG_TYPE.split(SEP), LONG_TEXT)]
    if n == 2:
        rows.append(TransitRow("B", "disrupted", LONG_TYPE.split(SEP), LONG_TEXT.replace("Line A", "Line B")))
    else:
        rows.append(TransitRow("B", "good", [], None, ["Sunday Schedule", "Station Notice", "Planned - Extra Transfer"]))
    t0 = now.replace(second=0, microsecond=0)
    headway = Headway("A", [t0 + timedelta(minutes=m) for m in (2, 27, 33)])
    cells = [GridCell("Parking", "parking", "Not In Effect", "In Effect"),
             GridCell("Trash", "trash", "Delayed", "Not In Effect"),
             GridCell("Schools", "schools", "Not In Session", "Not In Session")]
    return {"weather": SourceResult(weather), "transit": SourceResult(rows),
            "headway": SourceResult(headway), "status_grid": SourceResult(cells)}
