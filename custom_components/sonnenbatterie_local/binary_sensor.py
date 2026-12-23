"""Ja/Nein-Werte der sonnenBatterie."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import SonnenConfigEntry
from .entity import SonnenEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class SonnenBinarySensorDescription(BinarySensorEntityDescription):
    """Beschreibung mit dem Feldnamen im JSON."""

    field: str


BINARY_SENSORS: tuple[SonnenBinarySensorDescription, ...] = (
    SonnenBinarySensorDescription(
        key="battery_charging",
        field="BatteryCharging",
        device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
    ),
    SonnenBinarySensorDescription(
        key="battery_discharging",
        field="BatteryDischarging",
        icon="mdi:battery-arrow-down",
    ),
    SonnenBinarySensorDescription(
        key="flow_consumption_battery",
        field="FlowConsumptionBattery",
        icon="mdi:home-battery",
    ),
    SonnenBinarySensorDescription(
        key="flow_consumption_grid",
        field="FlowConsumptionGrid",
        icon="mdi:transmission-tower-export",
    ),
    SonnenBinarySensorDescription(
        key="flow_consumption_production",
        field="FlowConsumptionProduction",
        icon="mdi:home-lightning-bolt",
    ),
    SonnenBinarySensorDescription(
        key="flow_grid_battery",
        field="FlowGridBattery",
        icon="mdi:battery-arrow-up",
    ),
    SonnenBinarySensorDescription(
        key="flow_production_battery",
        field="FlowProductionBattery",
        icon="mdi:solar-power",
    ),
    SonnenBinarySensorDescription(
        key="flow_production_grid",
        field="FlowProductionGrid",
        icon="mdi:transmission-tower-import",
    ),
    SonnenBinarySensorDescription(
        key="discharge_not_allowed",
        field="dischargeNotAllowed",
        icon="mdi:battery-lock",
    ),
    SonnenBinarySensorDescription(
        key="generator_autostart",
        field="generator_autostart",
        icon="mdi:engine",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SonnenBinarySensorDescription(
        key="system_installed",
        field="IsSystemInstalled",
        icon="mdi:check-circle-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SonnenConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Entitäten für alle gelieferten Felder anlegen."""
    coordinator = entry.runtime_data
    async_add_entities(
        SonnenBinarySensor(coordinator, description)
        for description in BINARY_SENSORS
        if description.field in coordinator.data
    )


class SonnenBinarySensor(SonnenEntity, BinarySensorEntity):
    """Ja/Nein-Wert."""

    entity_description: SonnenBinarySensorDescription

    @property
    def is_on(self) -> bool | None:
        value = self.coordinator.data.get(self.entity_description.field)
        return None if value is None else bool(value)
