"""Civic Display: Home Assistant draws an e-ink picture and serves it to an Xteink X4.

One config entry per screen. Each gets its own picture URL (with a secret token), telemetry webhook,
HA device and entities. See README.md and docs/architecture.md.
"""
from __future__ import annotations

import logging
from pathlib import Path

import PIL

from homeassistant.components import frontend, panel_custom, webhook
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .display import CivicDisplay, async_load_layout
from .http import CivicDisplayImageView
from .websocket import async_register as async_register_ws

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.IMAGE]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PANEL_URL = "civic-display"            # the sidebar page: /civic-display
STATIC_URL = "/civic_display_static"   # the editor's and the card's JavaScript (public, no secrets in it)
FONTS_URL = "/civic_display_fonts"     # Atkinson Hyperlegible, so the dashboard card matches the screen
FRONTEND = Path(__file__).resolve().parent / "frontend"
FONTS = Path(__file__).resolve().parent / "fonts" / "atkinson-hyperlegible"
CARD_JS = "civic-display-card.js"     # the dashboard card: type custom:civic-display-card

type CivicDisplayConfigEntry = ConfigEntry[CivicDisplay]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the picture URL once; each screen is found by its token."""
    hass.data.setdefault(DOMAIN, {})
    hass.http.register_view(CivicDisplayImageView(hass))
    async_register_ws(hass)
    # Layout editor: a sidebar page for admins only. The commands it calls check admin too.
    await hass.http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(FRONTEND), False),
                                                 StaticPathConfig(FONTS_URL, str(FONTS), True)])
    version = await hass.async_add_executor_job(_file_version, "civic-display-panel.js")
    await panel_custom.async_register_panel(
        hass, frontend_url_path=PANEL_URL, webcomponent_name="civic-display-panel",
        sidebar_title="Civic Display", sidebar_icon="mdi:monitor-dashboard",
        module_url=f"{STATIC_URL}/civic-display-panel.js?v={version}", require_admin=True)
    # Dashboard card: loaded on every dashboard page, so no resource needs adding by hand.
    card_version = await hass.async_add_executor_job(_file_version, CARD_JS)
    frontend.add_extra_js_url(hass, f"{STATIC_URL}/{CARD_JS}?v={card_version}")
    _LOGGER.info("Civic Display ready; drawing with Pillow %s", PIL.__version__)
    return True


def _file_version(name: str) -> str:
    """Changes whenever the file changes, so browsers fetch the new one."""
    return str(int((FRONTEND / name).stat().st_mtime))


async def async_setup_entry(hass: HomeAssistant, entry: CivicDisplayConfigEntry) -> bool:
    layout = await async_load_layout(hass, entry)
    display = CivicDisplay(hass, entry, layout)
    await display.async_load()
    entry.runtime_data = display
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = display

    webhook.async_register(hass, DOMAIN, f"Civic Display {display.name}", display.webhook_id,
                           display.async_handle_webhook, local_only=True, allowed_methods=("POST",))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    display.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CivicDisplayConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        webhook.async_unregister(hass, entry.runtime_data.webhook_id)
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return ok


async def _async_reload(hass: HomeAssistant, entry: CivicDisplayConfigEntry) -> None:
    """Options or secrets changed: start the screen again with them."""
    await hass.config_entries.async_reload(entry.entry_id)
