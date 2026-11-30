"""Telemetry from the X4: read one wake report, keep the running state. Pure Python (no Home Assistant).

The X4 app POSTs this JSON after each picture download (x4-app/src/common.lua, report_battery):
    percent, charging, voltage_mv, temperature_c, reason, seq, version, next_s,
    fetch_status, fetch_ms, saved_bytes, device_time
Every field is optional: if the app can't encode the full body it sends only percent and charging.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from typing import Any

FIELDS = ("percent", "charging", "voltage_mv", "temperature_c", "reason", "seq", "version", "next_s",
          "fetch_status", "fetch_ms", "saved_bytes", "device_time")


def _num(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and abs(f) != float("inf") else None   # drop NaN and infinity


def _int(v: Any) -> int | None:
    f = _num(v)
    return int(f) if f is not None else None


def _bool(v: Any) -> bool | None:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str) and v.strip().lower() in ("true", "1", "yes", "on"):
        return True
    if isinstance(v, str) and v.strip().lower() in ("false", "0", "no", "off"):
        return False
    return None


def _text(v: Any, limit: int = 32) -> str | None:
    if v is None or isinstance(v, (dict, list)):
        return None
    s = str(v).strip()
    return s[:limit] if s else None


@dataclass
class Report:
    """One wake report, cleaned up. A field the X4 didn't send (or sent garbled) is None."""
    percent: int | None = None
    charging: bool | None = None
    voltage_mv: int | None = None
    temperature_c: float | None = None
    reason: str | None = None
    seq: int | None = None
    version: str | None = None
    next_s: int | None = None
    fetch_status: int | None = None
    fetch_ms: int | None = None
    saved_bytes: int | None = None
    device_time: str | None = None


def parse_report(body: Any) -> Report:
    """Turn the POSTed JSON into a Report. Raises ValueError only if it isn't a JSON object."""
    if not isinstance(body, dict):
        raise ValueError("report must be a JSON object")
    pct = _int(body.get("percent"))
    if pct is not None and not 0 <= pct <= 100:
        pct = None
    return Report(
        percent=pct,
        charging=_bool(body.get("charging")),
        voltage_mv=_int(body.get("voltage_mv")),
        temperature_c=_num(body.get("temperature_c")),
        reason=_text(body.get("reason")),
        seq=_int(body.get("seq")),
        version=_text(body.get("version")),
        next_s=_int(body.get("next_s")),
        fetch_status=_int(body.get("fetch_status")),
        fetch_ms=_int(body.get("fetch_ms")),
        saved_bytes=_int(body.get("saved_bytes")),
        device_time=_text(body.get("device_time"), 16),
    )


def is_overdue(last_report: datetime | None, next_s: int | None, now: datetime, grace_s: int) -> bool | None:
    """True when the X4 should have reported by now: now - last report > its next_s + grace.
    None (unknown) before the first report. A report without next_s counts as 3600 s, the longest wake."""
    if last_report is None:
        return None
    wait = (next_s if next_s and next_s > 0 else 3600) + max(0, grace_s)
    return now - last_report > timedelta(seconds=wait)


def overdue_at(last_report: datetime, next_s: int | None, grace_s: int) -> datetime:
    """The moment is_overdue() turns True."""
    wait = (next_s if next_s and next_s > 0 else 3600) + max(0, grace_s)
    return last_report + timedelta(seconds=wait, milliseconds=1)


@dataclass
class TelemetryState:
    """What we know about one X4, kept across reports (and across restarts, via to_dict/from_dict)."""
    last: Report = field(default_factory=Report)
    received: datetime | None = None
    last_seq: int | None = None
    lost: int = 0
    reports: int = 0

    def apply(self, report: Report, received: datetime) -> int:
        """Take in one report. Returns how many reports were newly found missing (gaps in seq).
        seq going down (the app was reinstalled, or its storage cleared) starts a new count: no loss."""
        new_lost = 0
        if report.seq is not None:
            if self.last_seq is not None and report.seq > self.last_seq + 1:
                new_lost = report.seq - self.last_seq - 1
            self.last_seq = report.seq
        self.lost += new_lost
        self.reports += 1
        self.last = report
        self.received = received
        return new_lost

    def to_dict(self) -> dict:
        return {"last": asdict(self.last), "received": self.received.isoformat() if self.received else None,
                "last_seq": self.last_seq, "lost": self.lost, "reports": self.reports}

    @classmethod
    def from_dict(cls, d: dict | None) -> "TelemetryState":
        if not isinstance(d, dict):
            return cls()
        last = d.get("last") if isinstance(d.get("last"), dict) else {}
        try:
            rep = Report(**{k: last.get(k) for k in FIELDS})
        except TypeError:
            rep = Report()
        try:
            received = datetime.fromisoformat(d["received"]) if d.get("received") else None
        except (TypeError, ValueError):
            received = None
        return cls(last=rep, received=received, last_seq=_int(d.get("last_seq")),
                   lost=_int(d.get("lost")) or 0, reports=_int(d.get("reports")) or 0)
