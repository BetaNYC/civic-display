"""An image entity per screen: what the X4 is being served right now, viewable in any dashboard."""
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
    async_add_entities([CivicDisplayImage(hass, display)])


class CivicDisplayImage(CivicDisplayEntity, ImageEntity):
    def __init__(self, hass: HomeAssistant, display: CivicDisplay) -> None:
        ImageEntity.__init__(self, hass)
        self._setup(display, "picture")
        self._attr_content_type = display.content_type
        self._attr_image_last_updated = display.picture_time

    async def async_image(self) -> bytes | None:
        return self.display.picture

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(
            self.hass, SIGNAL_PICTURE.format(self.display.entry.entry_id), self._async_new_picture))

    @callback
    def _async_new_picture(self) -> None:
        self._attr_image_last_updated = self.display.picture_time
        self.async_write_ha_state()
