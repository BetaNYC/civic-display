"""Charging, and Overdue: on when the X4 is later than it said it would be (next_s + grace)."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

from .const import CONF_OVERDUE_GRACE_S, SIGNAL_REPORT
from .display import CivicDisplay
from .entity import CivicDisplayEntity
from .telemetry import is_overdue, overdue_at


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    display: CivicDisplay = entry.runtime_data
    async_add_entities([ChargingSensor(display), OverdueSensor(display)])


class _Base(CivicDisplayEntity, BinarySensorEntity):
    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(
            self.hass, SIGNAL_REPORT.format(self.display.entry.entry_id), self._async_report))

    @callback
    def _async_report(self) -> None:
        self.async_write_ha_state()


class ChargingSensor(_Base):
    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING

    def __init__(self, display: CivicDisplay) -> None:
        self._setup(display, "charging")

    @property
    def is_on(self) -> bool | None:
        return self.display.telemetry.last.charging


class OverdueSensor(_Base):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, display: CivicDisplay) -> None:
        self._setup(display, "overdue")
        self._cancel = None

    @property
    def _grace(self) -> int:
        return int(self.display.options.get(CONF_OVERDUE_GRACE_S, 120))

    @property
    def is_on(self) -> bool | None:
        t = self.display.telemetry
        return is_overdue(t.received, t.last.next_s, dt_util.utcnow(), self._grace)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._cancel_timer)
        self._schedule()

    @callback
    def _cancel_timer(self) -> None:
        if self._cancel:
            self._cancel()
            self._cancel = None

    @callback
    def _schedule(self) -> None:
        """Wake up exactly when the report becomes overdue, so the switch to 'on' is on time."""
        self._cancel_timer()
        t = self.display.telemetry
        if t.received is not None:
            at = overdue_at(t.received, t.last.next_s, self._grace)
            if at > dt_util.utcnow():
                self._cancel = async_track_point_in_utc_time(self.hass, self._async_due, at)

    @callback
    def _async_due(self, _now) -> None:
        self._cancel = None
        self.async_write_ha_state()

    @callback
    def _async_report(self) -> None:
        self._schedule()
        self.async_write_ha_state()
