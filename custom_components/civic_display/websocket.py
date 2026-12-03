"""The layout editor's commands (Phase 2). Admin only; HA's own login is the auth.

    civic_display/screens                              -> {screens: [{entry_id, name}]}
    civic_display/layout   {entry_id}                  -> {layout, has_prev}
    civic_display/preview  {entry_id, layout, sample}  -> {image, boxes, bytes}
    civic_display/save     {entry_id, layout}          -> {layout, has_prev}
    civic_display/undo     {entry_id}                  -> {layout, has_prev}
    civic_display/card     {entity_id}                 -> {name, updated, card}   (any signed-in user)

Preview draws with the real renderer and the screen's own options (format, greys), only not turned,
so what the editor shows is what the X4 gets. Sample 1 and 2 use made-up longest-likely text and are
never saved. Save and Undo write the config entry's options; the entry reloads and draws at once.

`card` is for the dashboard card, so it is not admin only. It needs read access to the entity it is
given (any of the screen's entities), and it sends only the words already on the screen.
"""
from __future__ import annotations

import base64
from datetime import datetime
from typing import Any

import voluptuous as vol

from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from . import layout as layout_mod
from . import renderer, sources
from .const import CONF_LAYOUT, CONF_LAYOUT_PREV, DOMAIN

SAMPLE_BATTERY = 15   # low, so the bold "LOW" header is checked too
SAMPLE_NOW = datetime(2026, 9, 30, 12, 59)   # longest date and time (sources.sample uses the same)


@callback
def async_register(hass: HomeAssistant) -> None:
    for cmd in (ws_screens, ws_layout, ws_preview, ws_save, ws_undo, ws_card):
        websocket_api.async_register_command(hass, cmd)


def _display(hass: HomeAssistant, connection, msg) -> Any:
    display = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if display is None:
        connection.send_error(msg["id"], "not_found", "No Civic Display screen with that id (is it loaded?).")
    return display


def _has_prev(display) -> bool:
    return bool(display.entry.options.get(CONF_LAYOUT_PREV))


@websocket_api.websocket_command({vol.Required("type"): "civic_display/screens"})
@websocket_api.require_admin
@callback
def ws_screens(hass: HomeAssistant, connection, msg) -> None:
    screens = [{"entry_id": eid, "name": d.name} for eid, d in hass.data.get(DOMAIN, {}).items()]
    connection.send_result(msg["id"], {"screens": sorted(screens, key=lambda s: s["name"].lower())})


@websocket_api.websocket_command({vol.Required("type"): "civic_display/layout", vol.Required("entry_id"): str})
@websocket_api.require_admin
@callback
def ws_layout(hass: HomeAssistant, connection, msg) -> None:
    if (display := _display(hass, connection, msg)) is None:
        return
    connection.send_result(msg["id"], {"name": display.name, "layout": display.layout, "has_prev": _has_prev(display)})


@websocket_api.websocket_command({
    vol.Required("type"): "civic_display/preview",
    vol.Required("entry_id"): str,
    vol.Required("layout"): dict,
    vol.Optional("sample", default=0): vol.In([0, 1, 2]),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_preview(hass: HomeAssistant, connection, msg) -> None:
    if (display := _display(hass, connection, msg)) is None:
        return
    try:
        layout = layout_mod.apply_edit(msg["layout"], display.layout)
    except layout_mod.LayoutError as err:
        connection.send_error(msg["id"], "invalid_layout", str(err))
        return
    if msg["sample"]:
        data: dict = {**sources.sample(msg["sample"]), "battery": SAMPLE_BATTERY}
        now = None   # the sample's own date and time: the longest ones
    else:
        data = await display.async_gather()
        now = dt_util.now()
    options = {**display.options, "rotate": "none"}
    try:
        picture, boxes = await hass.async_add_executor_job(_draw, layout, data, now, options)
    except Exception as err:  # noqa: BLE001 - tell the editor; nothing is saved
        connection.send_error(msg["id"], "draw_failed", f"{type(err).__name__}: {err}")
        return
    image = f"data:{renderer.content_type(options)};base64," + base64.b64encode(picture).decode()
    connection.send_result(msg["id"], {"image": image, "boxes": boxes, "bytes": len(picture)})


def _draw(layout: dict, data: dict, now: datetime | None, options: dict):
    if now is None:
        now = SAMPLE_NOW
    return renderer.render(layout, data, now, options)


@websocket_api.websocket_command({
    vol.Required("type"): "civic_display/save",
    vol.Required("entry_id"): str,
    vol.Required("layout"): dict,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save(hass: HomeAssistant, connection, msg) -> None:
    if (display := _display(hass, connection, msg)) is None:
        return
    try:
        layout = layout_mod.apply_edit(msg["layout"], display.layout)
        # refuse a layout that doesn't draw (with live data), so a save can never blank the screen
        data = await display.async_gather()
        await hass.async_add_executor_job(_draw, layout, data, dt_util.now(), display.options)
    except Exception as err:  # noqa: BLE001
        connection.send_error(msg["id"], "invalid_layout", str(err))
        return
    entry = display.entry
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_LAYOUT: layout, CONF_LAYOUT_PREV: display.layout})
    connection.send_result(msg["id"], {"layout": layout, "has_prev": True})


@websocket_api.websocket_command({vol.Required("type"): "civic_display/undo", vol.Required("entry_id"): str})
@websocket_api.require_admin
@callback
def ws_undo(hass: HomeAssistant, connection, msg) -> None:
    if (display := _display(hass, connection, msg)) is None:
        return
    entry = display.entry
    prev = entry.options.get(CONF_LAYOUT_PREV)
    if not prev:
        connection.send_error(msg["id"], "nothing_to_undo", "There is no earlier layout to go back to.")
        return
    try:
        prev = layout_mod.validate(prev)
    except layout_mod.LayoutError as err:
        connection.send_error(msg["id"], "invalid_layout", f"The earlier layout can't be used: {err}")
        return
    # swap, so a second Undo puts the newer one back
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_LAYOUT: prev, CONF_LAYOUT_PREV: display.layout})
    connection.send_result(msg["id"], {"layout": prev, "has_prev": True})


@websocket_api.websocket_command({vol.Required("type"): "civic_display/card", vol.Required("entity_id"): str})
@callback
def ws_card(hass: HomeAssistant, connection, msg) -> None:
    """The dashboard card's words, for the screen that owns `entity_id`."""
    entity_id = msg["entity_id"]
    if not connection.user.permissions.check_entity(entity_id, POLICY_READ):
        raise Unauthorized(entity_id=entity_id)
    entry = er.async_get(hass).async_get(entity_id)
    display = hass.data.get(DOMAIN, {}).get(entry.config_entry_id) if entry and entry.platform == DOMAIN else None
    if display is None:
        connection.send_error(msg["id"], "not_found", f"{entity_id} is not a Civic Display entity (or its screen isn't loaded).")
        return
    connection.send_result(msg["id"], {
        "name": display.name,
        "updated": display.picture_time.isoformat() if display.picture_time else None,
        "card": display.card,   # None until the first drawing
    })
