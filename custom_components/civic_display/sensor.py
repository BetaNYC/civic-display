"""Telemetry sensors, one set per screen, filled by the X4's wake reports (webhook)."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfInformation,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import card
from .const import SIGNAL_PICTURE, SIGNAL_REPORT
from .display import CivicDisplay
from .entity import CivicDisplayEntity

DIAG = EntityCategory.DIAGNOSTIC


@dataclass(frozen=True, kw_only=True)
class CivicSensorDescription(SensorEntityDescription):
    value_fn: Callable[[CivicDisplay], Any]
    attrs_fn: Callable[[CivicDisplay], dict[str, Any]] | None = None
    from_report: bool = True   # False: Home Assistant knows it itself, no wake report needed


SENSORS: tuple[CivicSensorDescription, ...] = (
    CivicSensorDescription(key="battery", device_class=SensorDeviceClass.BATTERY, native_unit_of_measurement=PERCENTAGE,
                           state_class=SensorStateClass.MEASUREMENT, value_fn=lambda d: d.telemetry.last.percent),
    CivicSensorDescription(key="voltage", device_class=SensorDeviceClass.VOLTAGE, entity_category=DIAG,
                           native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
                           state_class=SensorStateClass.MEASUREMENT, value_fn=lambda d: d.telemetry.last.voltage_mv),
    CivicSensorDescription(key="temperature", device_class=SensorDeviceClass.TEMPERATURE, entity_category=DIAG,
                           native_unit_of_measurement=UnitOfTemperature.CELSIUS,
                           state_class=SensorStateClass.MEASUREMENT, value_fn=lambda d: d.telemetry.last.temperature_c),
    CivicSensorDescription(key="last_report", device_class=SensorDeviceClass.TIMESTAMP,
                           value_fn=lambda d: d.telemetry.received),
    CivicSensorDescription(key="last_download", device_class=SensorDeviceClass.DURATION, entity_category=DIAG,
                           native_unit_of_measurement=UnitOfTime.MILLISECONDS,
                           state_class=SensorStateClass.MEASUREMENT, value_fn=lambda d: d.telemetry.last.fetch_ms),
    CivicSensorDescription(key="download_status", entity_category=DIAG,
                           value_fn=lambda d: d.telemetry.last.fetch_status),
    CivicSensorDescription(key="bytes_saved", device_class=SensorDeviceClass.DATA_SIZE, entity_category=DIAG,
                           native_unit_of_measurement=UnitOfInformation.BYTES,
                           state_class=SensorStateClass.MEASUREMENT, value_fn=lambda d: d.telemetry.last.saved_bytes),
    CivicSensorDescription(key="next_wake", device_class=SensorDeviceClass.DURATION, entity_category=DIAG,
                           native_unit_of_measurement=UnitOfTime.SECONDS, value_fn=lambda d: d.telemetry.last.next_s),
    CivicSensorDescription(key="wake_reason", entity_category=DIAG, value_fn=lambda d: d.telemetry.last.reason),
    CivicSensorDescription(key="app_version", entity_category=DIAG, value_fn=lambda d: d.telemetry.last.version),
    # When the screen last fetched its picture, as Home Assistant saw it (not from a report).
    CivicSensorDescription(key="last_picture_download", device_class=SensorDeviceClass.TIMESTAMP,
                           from_report=False, value_fn=lambda d: d.last_served,
                           attrs_fn=lambda d: {"status": d.last_served_status, "fetched_by": d.last_served_by}),
    # The X4's diary (wakes.txt), sent with each report by app 0.6.0+. State: the newest line.
    # Attribute "lines": the last lines kept, newest last; not recorded (it changes every report).
    CivicSensorDescription(key="wake_log", entity_category=DIAG,
                           value_fn=lambda d: (d.telemetry.log[-1][:255] if d.telemetry.log else None),
                           attrs_fn=lambda d: {"lines": list(d.telemetry.log)}),
    CivicSensorDescription(key="lost_reports", state_class=SensorStateClass.TOTAL_INCREASING,
                           value_fn=lambda d: d.telemetry.lost if d.telemetry.reports else None),
)


# The screen's words as one line each: what the last drawing said. For phone widgets and the like.
LINES = ("weather", "trains", "today")


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    display: CivicDisplay = entry.runtime_data
    async_add_entities([*(CivicDisplaySensor(display, desc) for desc in SENSORS),
                        *(CivicDisplayLine(display, key) for key in LINES)])


def _lines(display: CivicDisplay) -> dict | None:
    model = display.card
    if not model or not model.get("words"):
        return None
    return card.lines(model["words"])


class CivicDisplayLine(CivicDisplayEntity, RestoreSensor):
    """One line of the screen's words (weather, trains or today). Changes when the picture does.
    Restored after a restart until the first drawing. "Today" carries tomorrow as an attribute."""

    def __init__(self, display: CivicDisplay, key: str) -> None:
        self._key = key
        self._setup(display, f"{key}_line")
        self._restored: Any = None
        self._restored_attrs: dict[str, Any] | None = None

    @property
    def native_value(self) -> Any:
        said = _lines(self.display)
        return self._restored if said is None else said[self._key]

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self._key != "today":
            return None
        said = _lines(self.display)
        return self._restored_attrs if said is None else {"tomorrow": said["tomorrow"]}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_sensor_data()) is not None:
            self._restored = last.native_value
        if self._key == "today" and (state := await self.async_get_last_state()) is not None:
            self._restored_attrs = {"tomorrow": state.attributes.get("tomorrow")}
        self.async_on_remove(async_dispatcher_connect(
            self.hass, SIGNAL_PICTURE.format(self.display.entry.entry_id), self.async_write_ha_state))


class CivicDisplaySensor(CivicDisplayEntity, RestoreSensor):
    """Reads the screen's telemetry. The telemetry is saved to HA storage, so it survives restarts;
    RestoreSensor covers the case where that storage is empty (the value from before is shown)."""

    entity_description: CivicSensorDescription
    _unrecorded_attributes = frozenset({"lines"})

    def __init__(self, display: CivicDisplay, description: CivicSensorDescription) -> None:
        self.entity_description = description
        self._setup(display, description.key)
        self._restored: Any = None

    @property
    def native_value(self) -> Any:
        if self.entity_description.from_report and self.display.telemetry.received is None:
            return self._restored
        value = self.entity_description.value_fn(self.display)
        if value is None and not self.entity_description.from_report:
            return self._restored   # after a restart, until the screen fetches again
        return value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs_fn
        if not fn or (self.entity_description.from_report and self.display.telemetry.received is None):
            return None
        return fn(self.display)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_sensor_data()) and (
                self.display.telemetry.received is None or not self.entity_description.from_report):
            self._restored = last.native_value
        self.async_on_remove(async_dispatcher_connect(
            self.hass, SIGNAL_REPORT.format(self.display.entry.entry_id), self.async_write_ha_state))
