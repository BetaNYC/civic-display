"""Two image entities per screen, viewable in any dashboard:
- Picture: exactly what the X4 is served (turned to fit the portrait panel, so sideways in a browser).
- Upright picture: the same drawing, not turned. Use this one on a dashboard; tap opens it the right way up.
"""
from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import SIGNAL_PICTURE
from .display import CivicDisplay
from .entity import CivicDisplayEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    display: CivicDisplay = entry.runtime_data
    async_add_entities([CivicDisplayImage(hass, display), CivicDisplayImage(hass, display, upright=True)])


class CivicDisplayImage(CivicDisplayEntity, ImageEntity):
    def __init__(self, hass: HomeAssistant, display: CivicDisplay, upright: bool = False) -> None:
        ImageEntity.__init__(self, hass)
        self._upright = upright
        self._setup(display, "upright_picture" if upright else "picture")
        self._attr_content_type = display.content_type
        self._attr_image_last_updated = display.picture_time

    async def async_image(self) -> bytes | None:
        return self.display.upright if self._upright else self.display.picture

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(
            self.hass, SIGNAL_PICTURE.format(self.display.entry.entry_id), self._async_new_picture))

    @callback
    def _async_new_picture(self) -> None:
        self._attr_image_last_updated = self.display.picture_time
        self.async_write_ha_state()
