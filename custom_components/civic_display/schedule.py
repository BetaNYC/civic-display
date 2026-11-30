"""Wake schedule: when should the X4 wake next? Pure Python (no Home Assistant), tested in tests/.

The schedule is a small table of (starts at, every). Written as text in the options flow:
    "00:00 3600, 05:00 600, 05:30 180, 09:00 600"
= every 60 min from midnight, every 10 min from 5:00, every 3 min from 5:30, every 10 min from 9:00.

next_wake() is the same rule the X4 app has built in (x4-app/src/lock.lua): use the current part's
"every", but never jump past the next switch time. Then, because the X4 host lines wakes up on
multiples of the interval, the answer is snapped down to a value that divides the hour.
"""
from __future__ import annotations

import re

# Values that divide the hour, so the host's aligned wakes land on clean marks. The host allows 30-3600 s.
DIVISORS = (30, 60, 120, 180, 240, 300, 600, 900, 1200, 1800, 3600)
MIN_S, MAX_S = 30, 3600
_ITEM = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*(?:=|\s)\s*(\d+)\s*([sm]?)\s*$", re.I)


class ScheduleError(ValueError):
    """The schedule text can't be used. The message says why, in plain words."""


def parse(text: str) -> list[tuple[int, int]]:
    """'00:00 3600, 05:30 180' -> [(0, 3600), (330, 180)] (start in minutes, every in seconds).
    'every' may end in s or m ('3m' = 180). Items are separated by commas or new lines."""
    items = [p for p in re.split(r"[,\n;]+", text or "") if p.strip()]
    if not items:
        raise ScheduleError("The schedule is empty.")
    out: list[tuple[int, int]] = []
    for item in items:
        m = _ITEM.match(item)
        if not m:
            raise ScheduleError(f"Can't read '{item.strip()}'. Write it like '05:30 180'.")
        hh, mm, every, unit = int(m[1]), int(m[2]), int(m[3]), m[4].lower()
        if hh > 23 or mm > 59:
            raise ScheduleError(f"'{item.strip()}' is not a time of day.")
        if unit == "m":
            every *= 60
        if every not in DIVISORS:
            raise ScheduleError(
                f"'{item.strip()}': every must divide the hour: " + ", ".join(str(d) for d in DIVISORS) + " seconds."
            )
        out.append((hh * 60 + mm, every))
    starts = [s for s, _ in out]
    if starts != sorted(starts) or len(set(starts)) != len(starts):
        raise ScheduleError("Put the times in order, each once.")
    if starts[0] != 0:
        raise ScheduleError("The first time must be 00:00.")
    return out


def format_schedule(table: list[tuple[int, int]]) -> str:
    return ", ".join(f"{s // 60:02d}:{s % 60:02d} {e}" for s, e in table)


def raw_next(seconds_since_midnight: int, table: list[tuple[int, int]]) -> int:
    """The X4 app's own rule (lock.lua next_wake), unchanged: the current part's interval, but never
    past the next switch. Clamped to 30-3600."""
    now = int(seconds_since_midnight)
    every, nxt = 600, 86400
    for i, (start, ev) in enumerate(table):
        if now >= start * 60:
            every = ev
            nxt = table[i + 1][0] * 60 if i + 1 < len(table) else 86400
    return max(MIN_S, min(every, nxt - now, MAX_S))


def snap(value: int) -> int:
    """Largest value that divides the hour and is not more than `value` (at least 30)."""
    best = DIVISORS[0]
    for d in DIVISORS:
        if d <= value:
            best = d
    return best


def next_wake(seconds_since_midnight: int, table: list[tuple[int, int]]) -> int:
    """What Home Assistant tells the X4 in its reply: raw_next(), snapped to divide the hour."""
    return snap(raw_next(seconds_since_midnight, table))
