"""Messwerte der sonnenBatterie."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import math
import time
from typing import Any

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfApparentPower,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from .coordinator import SonnenConfigEntry, SonnenCoordinator
from .entity import SonnenEntity

PARALLEL_UPDATES = 0

type Status = dict[str, Any]

# 1 manuell, 2 automatisch (Eigenverbrauch), 4 Test, 6 Erweiterungsmodul,
# 10 zeitgesteuert, 11 Auto-Optimierung
OPERATING_MODES = ["1", "2", "4", "6", "10", "11"]

# Im Standby meldet die Batterie einige Watt Pac_total_W, ohne zu laden oder zu
# entladen. Bis zu diesem Wert zählt die Leistung nur mit gesetztem Lade-/
# Entlade-Kennzeichen als Energie.
STANDBY_NOISE_W = 50


def _number(status: Status, field: str) -> float | int | None:
    """Zahl aus dem Status; die Batterie liefert manche als Text ("0")."""
    value = status.get(field)
    if value is None or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)):
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
    if not math.isfinite(value):
        return None
    return int(value) if value == int(value) else value


def _part(status: Status, field: str, sign: int) -> float | int | None:
    """Nur der positive (sign=1) oder negative (sign=-1) Anteil, als Betrag."""
    value = _number(status, field)
    return None if value is None else max(sign * value, 0)


def _battery_energy_power(status: Status, sign: int, flag: str) -> float | int | None:
    """Lade-/Entladeleistung ohne das Standby-Rauschen."""
    power = _part(status, "Pac_total_W", sign)
    if power is not None and power <= STANDBY_NOISE_W and not status.get(flag):
        return 0
    return power


def _battery_state(status: Status) -> str:
    if status.get("BatteryCharging"):
        return "charging"
    if status.get("BatteryDischarging"):
        return "discharging"
    return "standby"


def _operating_mode(status: Status) -> str | None:
    mode = str(status.get("OperatingMode"))
    return mode if mode in OPERATING_MODES else None


def _timestamp(status: Status) -> datetime | None:
    """Uhrzeit der Batterie: Ortszeit ohne Zeitzone."""
    parsed = dt_util.parse_datetime(str(status.get("Timestamp")))
    if parsed is None or parsed.tzinfo is not None:
        return parsed
    return parsed.replace(tzinfo=dt_util.get_default_time_zone())


@dataclass(frozen=True, kw_only=True)
class SonnenSensorDescription(SensorEntityDescription):
    """Beschreibung mit Feldname im JSON und optionaler Umrechnung."""

    field: str
    value_fn: Callable[[Status], StateType | datetime] | None = None
    # nicht anlegen, wenn das Feld null ist (z. B. nicht vorhandene Phasen)
    skip_null: bool = False


def _power(key: str, field: str, icon: str, **kwargs: Any) -> SonnenSensorDescription:
    return SonnenSensorDescription(
        key=key,
        field=field,
        icon=icon,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        **kwargs,
    )


def _apparent(key: str, field: str, **kwargs: Any) -> SonnenSensorDescription:
    return SonnenSensorDescription(
        key=key,
        field=field,
        device_class=SensorDeviceClass.APPARENT_POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfApparentPower.VOLT_AMPERE,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        **kwargs,
    )


def _voltage(key: str, field: str) -> SonnenSensorDescription:
    return SonnenSensorDescription(
        key=key,
        field=field,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=0,
    )


SENSORS: tuple[SonnenSensorDescription, ...] = (
    SonnenSensorDescription(
        key="battery_state",
        field="BatteryCharging",
        icon="mdi:home-battery",
        device_class=SensorDeviceClass.ENUM,
        options=["standby", "charging", "discharging"],
        value_fn=_battery_state,
    ),
    # Ladestand
    SonnenSensorDescription(
        key="usoc",
        field="USOC",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
    ),
    SonnenSensorDescription(
        key="rsoc",
        field="RSOC",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
    ),
    SonnenSensorDescription(
        key="remaining_capacity",
        field="RemainingCapacity_Wh",
        icon="mdi:battery-medium",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        suggested_display_precision=0,
    ),
    SonnenSensorDescription(
        key="backup_buffer",
        field="BackupBuffer",
        icon="mdi:battery-lock",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
    ),
    # Leistungen
    _power("consumption", "Consumption_W", "mdi:home-lightning-bolt"),
    _power("consumption_avg", "Consumption_Avg", "mdi:home-lightning-bolt"),
    _power(
        "production",
        "Production_W",
        "mdi:solar-power",
        # nachts werden teils wenige Watt negativ gemeldet
        value_fn=lambda status: _part(status, "Production_W", 1),
    ),
    # GridFeedIn_W: > 0 Einspeisung, < 0 Bezug
    _power("grid_feed_in", "GridFeedIn_W", "mdi:transmission-tower"),
    _power(
        "grid_import",
        "GridFeedIn_W",
        "mdi:transmission-tower-export",
        value_fn=lambda status: _part(status, "GridFeedIn_W", -1),
    ),
    _power(
        "grid_export",
        "GridFeedIn_W",
        "mdi:transmission-tower-import",
        value_fn=lambda status: _part(status, "GridFeedIn_W", 1),
    ),
    # Pac_total_W: > 0 Entladen, < 0 Laden
    _power("battery_power", "Pac_total_W", "mdi:home-battery"),
    _power(
        "battery_charge_power",
        "Pac_total_W",
        "mdi:battery-arrow-up",
        value_fn=lambda status: _part(status, "Pac_total_W", -1),
    ),
    _power(
        "battery_discharge_power",
        "Pac_total_W",
        "mdi:battery-arrow-down",
        value_fn=lambda status: _part(status, "Pac_total_W", 1),
    ),
    # Netz- und Gerätewerte
    SonnenSensorDescription(
        key="frequency",
        field="Fac",
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        suggested_display_precision=2,
    ),
    _voltage("ac_voltage", "Uac"),
    _voltage("battery_voltage", "Ubat"),
    _apparent("apparent_output", "Apparent_output"),
    _apparent("apparent_power_l1", "Sac1", skip_null=True),
    _apparent("apparent_power_l2", "Sac2", skip_null=True),
    _apparent("apparent_power_l3", "Sac3", skip_null=True),
    SonnenSensorDescription(
        key="system_status",
        field="SystemStatus",
        icon="mdi:transmission-tower",
        value_fn=lambda status: status.get("SystemStatus"),
    ),
    SonnenSensorDescription(
        key="operating_mode",
        field="OperatingMode",
        icon="mdi:state-machine",
        device_class=SensorDeviceClass.ENUM,
        options=OPERATING_MODES,
        value_fn=_operating_mode,
    ),
    # Ändert sich bei jeder Abfrage und füllt sonst nur die Datenbank
    SonnenSensorDescription(
        key="timestamp",
        field="Timestamp",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=_timestamp,
    ),
    SonnenSensorDescription(
        key="nvm_reinit_status",
        field="NVM_REINIT_STATUS",
        icon="mdi:memory",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)


def _energy(
    key: str, field: str, icon: str, power_fn: Callable[[Status], StateType]
) -> SonnenSensorDescription:
    return SonnenSensorDescription(
        key=key,
        field=field,
        icon=icon,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=power_fn,
    )


# Aus der Leistung (value_fn, in W) aufsummiert: die API liefert keine Zähler.
ENERGY_SENSORS: tuple[SonnenSensorDescription, ...] = (
    _energy(
        "energy_production",
        "Production_W",
        "mdi:solar-power",
        lambda status: _part(status, "Production_W", 1),
    ),
    _energy(
        "energy_consumption",
        "Consumption_W",
        "mdi:home-lightning-bolt",
        lambda status: _part(status, "Consumption_W", 1),
    ),
    _energy(
        "energy_grid_import",
        "GridFeedIn_W",
        "mdi:transmission-tower-export",
        lambda status: _part(status, "GridFeedIn_W", -1),
    ),
    _energy(
        "energy_grid_export",
        "GridFeedIn_W",
        "mdi:transmission-tower-import",
        lambda status: _part(status, "GridFeedIn_W", 1),
    ),
    _energy(
        "energy_battery_charge",
        "Pac_total_W",
        "mdi:battery-arrow-up",
        lambda status: _battery_energy_power(status, -1, "BatteryCharging"),
    ),
    _energy(
        "energy_battery_discharge",
        "Pac_total_W",
        "mdi:battery-arrow-down",
        lambda status: _battery_energy_power(status, 1, "BatteryDischarging"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SonnenConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Entitäten für alle gelieferten Felder anlegen."""
    coordinator = entry.runtime_data
    data = coordinator.data
    async_add_entities(
        SonnenSensor(coordinator, description)
        for description in SENSORS
        if description.field in data
        and not (description.skip_null and data[description.field] is None)
    )
    async_add_entities(
        SonnenEnergySensor(coordinator, description)
        for description in ENERGY_SENSORS
        if description.field in data
    )


class SonnenSensor(SonnenEntity, SensorEntity):
    """Messwert aus dem Status."""

    entity_description: SonnenSensorDescription

    @property
    def native_value(self) -> StateType | datetime:
        description = self.entity_description
        if description.value_fn is not None:
            return description.value_fn(self.coordinator.data)
        return _number(self.coordinator.data, description.field)


class SonnenEnergySensor(SonnenEntity, RestoreSensor):
    """Energie (kWh), aus der Leistung (W) aufsummiert.

    Jeder Leistungswert zählt bis zur nächsten erfolgreichen Abfrage. Längere
    Lücken (Ausfall, Home Assistant aus) werden nicht mitgezählt, statt einen
    veralteten Wert hochzurechnen.
    """

    entity_description: SonnenSensorDescription

    MIN_MAX_GAP = 600  # Sekunden; überbrückt die nächtliche Wartungspause

    def __init__(
        self, coordinator: SonnenCoordinator, description: SonnenSensorDescription
    ) -> None:
        super().__init__(coordinator, description)
        self._energy = 0.0
        self._last_power: float | None = None
        self._last_time = 0.0

    async def async_added_to_hass(self) -> None:
        """Zählerstand nach einem Neustart wiederherstellen."""
        await super().async_added_to_hass()
        last = await self.async_get_last_sensor_data()
        if last is not None and last.native_value is not None:
            try:
                self._energy = float(last.native_value)
            except (TypeError, ValueError):
                pass
        self._sample()

    @property
    def available(self) -> bool:
        """Der Zählerstand gilt auch, während die Batterie nicht antwortet."""
        return True

    @property
    def native_value(self) -> float:
        return round(self._energy, 5)

    def _sample(self) -> None:
        if not self.coordinator.last_update_success:
            return
        power = self.entity_description.value_fn(self.coordinator.data)
        if power is None:
            return
        now = time.monotonic()
        max_gap = max(
            self.MIN_MAX_GAP, 3 * self.coordinator.update_interval.total_seconds()
        )
        elapsed = now - self._last_time
        if self._last_power is not None and elapsed <= max_gap:
            self._energy += self._last_power * elapsed / 3_600_000
        self._last_power = power
        self._last_time = now

    @callback
    def _handle_coordinator_update(self) -> None:
        self._sample()
        super()._handle_coordinator_update()
