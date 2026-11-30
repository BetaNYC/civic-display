"""Shared base for every Civic Display entity: one HA device per screen."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .display import CivicDisplay


class CivicDisplayEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def _setup(self, display: CivicDisplay, key: str) -> None:
        self.display = display
        self._attr_translation_key = key
        self._attr_unique_id = f"{display.entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, display.entry.entry_id)},
            name=display.name,
            manufacturer="Xteink",
            model="X4",
            sw_version=display.telemetry.last.version,
        )
