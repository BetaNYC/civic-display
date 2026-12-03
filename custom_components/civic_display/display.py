"""One screen, inside Home Assistant: gather data, draw the picture, take telemetry.

The drawing itself is pure (renderer.py) and runs in the executor. This file is the HA glue:
- reads states (hass.states) and the hourly forecast (weather.get_forecasts) on the event loop,
- draws on a floor timer and when a mapped entity changes (debounced),
- keeps the last good picture on any error,
- answers the X4's telemetry webhook with {"ok": true, "next_s": N}.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import timedelta
from typing import Any

from aiohttp import web

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import layout as layout_mod
from . import card, renderer, schedule, sources
from .const import (
    CONF_DEBOUNCE_S,
    CONF_FORMAT,
    CONF_LAYOUT,
    CONF_NAME,
    CONF_REFRESH_MIN_S,
    CONF_RENDER_ON_CHANGE,
    CONF_SCHEDULE,
    CONF_TOKEN,
    CONF_WEBHOOK_ID,
    DEFAULT_SCHEDULE,
    DEFAULTS,
    DOMAIN,
    EVENT_REPORT,
    IMAGE_URL,
    SIGNAL_PICTURE,
    SIGNAL_REPORT,
    WEBHOOK_URL,
)
from .telemetry import FIELDS, TelemetryState, parse_report

_LOGGER = logging.getLogger(__name__)
STORE_VERSION = 1


class CivicDisplay:
    """Everything about one screen (one config entry)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, layout: dict) -> None:
        self.hass = hass
        self.entry = entry
        self.name: str = entry.data[CONF_NAME]
        self.token: str = entry.data[CONF_TOKEN]
        self.webhook_id: str = entry.data[CONF_WEBHOOK_ID]
        self.options: dict[str, Any] = {**DEFAULTS, **{k: v for k, v in entry.options.items() if k != CONF_LAYOUT}}
        self.layout = layout
        try:
            self.schedule = schedule.parse(self.options[CONF_SCHEDULE])
        except schedule.ScheduleError as err:
            _LOGGER.warning("%s: wake schedule not usable (%s); using the default", self.name, err)
            self.schedule = schedule.parse(DEFAULT_SCHEDULE)
        self.picture: bytes | None = None
        self.upright: bytes | None = None  # the same picture, not turned: for dashboards
        self.card: dict | None = None      # the same words, for the dashboard card (card.py)
        self.etag: str | None = None
        self.picture_time = None           # when the current picture was drawn (UTC)
        self.boxes: dict = {}
        self.last_error: str | None = None
        # Seen from Home Assistant's side: when the screen last fetched its picture. Works even when
        # its wake reports don't arrive, so "did it wake?" never depends on the report alone.
        self.last_served = None            # UTC
        self.last_served_status: int | None = None
        self.last_served_by: str | None = None   # the caller's address: the screen, or someone testing the URL
        self._slot_notes: dict[str, str | None] = {}
        self.telemetry = TelemetryState()
        self._store: Store = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._lock = asyncio.Lock()
        self._debouncer = Debouncer(hass, _LOGGER, cooldown=float(self.options[CONF_DEBOUNCE_S]), immediate=False,
                                    function=self.async_render)

    # ------------------------------------------------------------ setup and teardown

    @property
    def content_type(self) -> str:
        return renderer.content_type(self.options)

    @property
    def extension(self) -> str:
        return "jpg" if self.options[CONF_FORMAT] == "jpeg" else "png"

    @property
    def image_path(self) -> str:
        return IMAGE_URL.format(device_token=self.token, ext=self.extension)

    @property
    def webhook_path(self) -> str:
        return WEBHOOK_URL.format(webhook_id=self.webhook_id)

    async def async_load(self) -> None:
        self.telemetry = TelemetryState.from_dict(await self._store.async_load())

    @callback
    def async_start(self) -> None:
        """Start the floor timer and the render-on-change listener, and draw the first picture."""
        self.entry.async_on_unload(async_track_time_interval(
            self.hass, self._async_timer, timedelta(seconds=int(self.options[CONF_REFRESH_MIN_S])),
            name=f"{DOMAIN} {self.name} refresh"))
        watched = sorted(sources.watched_entities(self.layout.get("sources") or {}))
        if watched and self.options[CONF_RENDER_ON_CHANGE]:
            self.entry.async_on_unload(async_track_state_change_event(self.hass, watched, self._async_changed))
        self.entry.async_on_unload(self._debouncer.async_shutdown)
        self.entry.async_create_background_task(self.hass, self.async_render(), f"{DOMAIN} {self.name} first render")

    async def _async_timer(self, _now) -> None:
        await self.async_render()

    @callback
    def _async_changed(self, _event: Event) -> None:
        self.hass.async_create_task(self._debouncer.async_call())

    # ------------------------------------------------------------ drawing

    async def _async_forecast(self, entity_id: str, kind: str) -> list | None:
        try:
            resp = await self.hass.services.async_call(
                "weather", "get_forecasts", {"entity_id": entity_id, "type": kind},
                blocking=True, return_response=True)
            return list(resp[entity_id]["forecast"])
        except Exception as err:  # noqa: BLE001 - a missing forecast greys out one line, never the picture
            _LOGGER.debug("%s: no %s forecast from %s: %s", self.name, kind, entity_id, err)
            return None

    async def async_gather(self) -> dict:
        """Read everything the layout's sources need. Runs on the event loop."""
        srcs = self.layout.get("sources") or {}
        forecasts = None
        wx = srcs.get("weather") or {}
        if wx.get("entity"):
            forecasts = {"hourly": await self._async_forecast(wx["entity"], "hourly")}
            if not (wx.get("high") and wx.get("low")):
                forecasts["daily"] = await self._async_forecast(wx["entity"], "daily")

        def get(entity_id: str) -> sources.StateInfo | None:
            st = self.hass.states.get(entity_id)
            if st is None:
                return None
            return sources.StateInfo(st.state, dict(st.attributes), getattr(st, "last_reported", None) or st.last_updated)

        results = sources.gather(srcs, get, forecasts)
        for slot, res in results.items():   # log each slot's problem once, and once when it clears
            if res.note != self._slot_notes.get(slot):
                if res.note:
                    _LOGGER.warning("%s: %s data problem: %s", self.name, slot, res.note)
                elif self._slot_notes.get(slot):
                    _LOGGER.info("%s: %s data is back", self.name, slot)
                self._slot_notes[slot] = res.note
        data: dict[str, Any] = dict(results)
        data["battery"] = self.telemetry.last.percent
        return data

    async def async_render(self) -> None:
        """Draw a new picture. On any error keep the last good one and log once."""
        async with self._lock:
            try:
                data = await self.async_gather()
                now = dt_util.now()
                picture, upright, boxes, card_model = await self.hass.async_add_executor_job(
                    draw_all, self.layout, data, now, self.options)
            except Exception as err:  # noqa: BLE001 - keep serving the last good picture
                msg = f"{type(err).__name__}: {err}"
                if msg != self.last_error:
                    _LOGGER.warning("%s: drawing failed, keeping the last good picture: %s", self.name, msg)
                self.last_error = msg
                return
            if self.last_error:
                _LOGGER.info("%s: drawing works again", self.name)
            self.last_error = None
            if picture != self.picture:
                self.picture = picture
                self.upright = upright
                self.card = card_model
                self.etag = hashlib.sha256(picture).hexdigest()
                self.picture_time = dt_util.utcnow()
                self.boxes = boxes
                async_dispatcher_send(self.hass, SIGNAL_PICTURE.format(self.entry.entry_id))

    @callback
    def note_download(self, status: int, remote: str | None) -> None:
        """The picture URL was fetched (200, 304, or 503 before the first drawing)."""
        self.last_served = dt_util.utcnow()
        self.last_served_status = status
        self.last_served_by = remote
        _LOGGER.debug("%s: picture fetched by %s: %s", self.name, remote, status)
        async_dispatcher_send(self.hass, SIGNAL_REPORT.format(self.entry.entry_id))

    # ------------------------------------------------------------ telemetry webhook

    def next_wake(self) -> int:
        now = dt_util.now()
        return schedule.next_wake(now.hour * 3600 + now.minute * 60 + now.second, self.schedule)

    async def async_handle_webhook(self, hass: HomeAssistant, webhook_id: str, request: web.Request) -> web.Response:
        """POST from the X4 after each wake. Replies {"ok": true, "next_s": N}."""
        try:
            body = await request.json()
            report = parse_report(body)
        except ValueError:
            return web.json_response({"ok": False, "error": "send a JSON object"}, status=400)
        received = dt_util.utcnow()
        lost = self.telemetry.apply(report, received)
        if lost:
            _LOGGER.debug("%s: %d report(s) missing before seq %s", self.name, lost, report.seq)
        self._store.async_delay_save(self.telemetry.to_dict, 10)
        if report.version:
            reg = dr.async_get(hass)
            # async_get_device(identifiers=...) is deprecated (stops working in HA 2027.8); one entry = one device.
            for device in dr.async_entries_for_config_entry(reg, self.entry.entry_id):
                if device.sw_version != report.version:
                    reg.async_update_device(device.id, sw_version=report.version)
        hass.bus.async_fire(EVENT_REPORT, {
            "entry_id": self.entry.entry_id, "name": self.name, "received": received.isoformat(),
            **{k: body[k] for k in FIELDS if k != "log" and k in body and isinstance(body[k], (str, int, float, bool, type(None)))},
        })
        async_dispatcher_send(hass, SIGNAL_REPORT.format(self.entry.entry_id))
        return web.json_response({"ok": True, "next_s": self.next_wake()})


def draw_all(layout: dict, data: dict, now, options: dict) -> tuple[bytes, bytes, dict, dict]:
    """In the executor: the X4's picture, the upright copy, the boxes, and the card's words."""
    picture, upright, boxes = renderer.render_all(layout, data, now, options)
    try:   # the card must never stop the screen's picture
        model = card.model(layout, renderer.words(layout, data, now), int(options.get("width", 800)))
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Dashboard card data failed; the picture is fine")
        model = None
    return picture, upright, boxes, model


async def async_load_layout(hass: HomeAssistant, entry: ConfigEntry) -> dict:
    """The entry's layout, or the bundled example if it has none (or a broken one)."""
    stored = entry.options.get(CONF_LAYOUT)
    if stored:
        try:
            return layout_mod.validate(stored)
        except layout_mod.LayoutError as err:
            _LOGGER.warning("%s: saved layout is not usable (%s); drawing the example instead",
                            entry.data.get(CONF_NAME), err)
    return await hass.async_add_executor_job(layout_mod.example)
