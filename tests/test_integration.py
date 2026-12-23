"""Tests mit der echten Beispielantwort der Batterie."""

import json
import re
from pathlib import Path

import aiohttp
import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import State
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)

from custom_components.sonnenbatterie_local import sensor as sensor_module
from custom_components.sonnenbatterie_local.api import normalize_host
from custom_components.sonnenbatterie_local.binary_sensor import BINARY_SENSORS
from custom_components.sonnenbatterie_local.const import DOMAIN
from custom_components.sonnenbatterie_local.sensor import ENERGY_SENSORS, SENSORS

HOST = "192.168.178.25"
URL = f"http://{HOST}/api/v1/status"
RAW = (Path(__file__).parent / "status.json").read_text()
STATUS = json.loads(RAW)


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations):
    pass


async def _setup(hass, aioclient_mock, **changes):
    # text/plain: der Content-Type darf keine Rolle spielen
    aioclient_mock.get(URL, text=json.dumps(STATUS | changes),
                       headers={"Content-Type": "text/plain"})
    entry = MockConfigEntry(domain=DOMAIN, entry_id="e1",
                            data={"host": HOST, "scan_interval": 30})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _state(hass, key, platform="sensor"):
    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"e1_{key}")
    return hass.states.get(entity_id).state if entity_id else None


async def test_values(hass, aioclient_mock):
    await hass.config.async_set_time_zone("Europe/Berlin")
    entry = await _setup(hass, aioclient_mock)
    assert entry.state is ConfigEntryState.LOADED
    expected = {
        "battery_state": "standby", "usoc": "0", "rsoc": "7",
        "remaining_capacity": "3285", "backup_buffer": "0",
        "consumption": "751", "consumption_avg": "718", "production": "0",
        "grid_feed_in": "-754", "grid_import": "754", "grid_export": "0",
        "battery_power": "-4", "battery_charge_power": "4",
        "battery_discharge_power": "0", "ac_voltage": "220",
        "battery_voltage": "207", "apparent_output": "84",
        "apparent_power_l1": "84", "apparent_power_l2": None,
        "apparent_power_l3": None, "system_status": "OnGrid",
        "operating_mode": "2",
    }
    assert {key: _state(hass, key) for key in expected} == expected
    assert float(_state(hass, "frequency")) == pytest.approx(50.004, abs=1e-3)
    for description in BINARY_SENSORS:
        on = description.key in ("flow_consumption_grid", "system_installed")
        assert _state(hass, description.key, "binary_sensor") == ("on" if on else "off")
    assert sensor_module._timestamp(STATUS).isoformat() == "2026-12-23T22:54:31+01:00"


async def test_every_json_field_is_used():
    used = {d.field for d in (*SENSORS, *ENERGY_SENSORS, *BINARY_SENSORS)}
    # BatteryDischarging usw. sind über die Binärsensoren abgedeckt
    assert used == set(STATUS)


async def test_translations_complete():
    base = Path(sensor_module.__file__).parent / "translations"
    for lang in ("de", "en"):
        entity = json.loads((base / f"{lang}.json").read_text())["entity"]
        assert set(entity["sensor"]) == {d.key for d in (*SENSORS, *ENERGY_SENSORS)}
        assert set(entity["binary_sensor"]) == {d.key for d in BINARY_SENSORS}


async def test_missing_and_odd_values(hass, aioclient_mock):
    await _setup(hass, aioclient_mock, OperatingMode="99", Uac=None,
                 Production_W=-5, Consumption_W=None, Timestamp="x")
    assert _state(hass, "operating_mode") == "unknown"
    assert _state(hass, "ac_voltage") == "unknown"
    assert _state(hass, "consumption") == "unknown"
    assert _state(hass, "production") == "0"
    assert sensor_module._timestamp({"Timestamp": "x"}) is None


async def test_outage_and_recovery(hass, aioclient_mock):
    entry = await _setup(hass, aioclient_mock)
    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, exc=aiohttp.ClientConnectionError())
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert _state(hass, "consumption") == "unavailable"
    assert _state(hass, "energy_grid_import") != "unavailable"
    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, text=RAW)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert _state(hass, "consumption") == "751"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_energy(hass, aioclient_mock, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(sensor_module.time, "monotonic", lambda: now[0])
    entity_id = "sensor.sonnenbatterie_energy_grid_import"
    mock_restore_cache_with_extra_data(hass, [(State(entity_id, "10"), {
        "native_value": 10.0, "native_unit_of_measurement": "kWh"})])
    entry = await _setup(hass, aioclient_mock, GridFeedIn_W=-3600)
    assert float(hass.states.get(entity_id).state) == 10

    now[0] += 100  # 3600 W * 100 s = 0,1 kWh
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert float(hass.states.get(entity_id).state) == pytest.approx(10.1)
    # Pac_total_W = -4 im Standby zählt nicht als Laden
    assert float(_state(hass, "energy_battery_charge")) == 0

    now[0] += 3600  # lange Lücke wird nicht hochgerechnet
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert float(hass.states.get(entity_id).state) == pytest.approx(10.1)


async def test_flow(hass, aioclient_mock):
    async def submit(host):
        flow = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER})
        return await hass.config_entries.flow.async_configure(
            flow["flow_id"], {"host": host, "scan_interval": 30})

    aioclient_mock.get(URL, exc=TimeoutError())
    assert (await submit(HOST))["errors"] == {"base": "cannot_connect"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, text="<html>")
    assert (await submit(HOST))["errors"] == {"base": "invalid_response"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, status=401)
    assert (await submit(HOST))["errors"] == {"base": "cannot_connect"}
    assert (await submit("http://"))["errors"] == {"host": "invalid_host"}

    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, text=RAW)
    result = await submit(URL)  # die ganze URL ist auch erlaubt
    assert result["type"] == "create_entry"
    assert result["data"] == {"host": HOST, "scan_interval": 30}
    await hass.async_block_till_done()
    assert (await submit(HOST))["reason"] == "already_configured"

    entry = result["result"]
    aioclient_mock.get(re.compile("http://10.0.0.5/.*"), text=RAW)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE,
                         "entry_id": entry.entry_id})
    done = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"host": "10.0.0.5", "scan_interval": 60})
    await hass.async_block_till_done()
    assert done["reason"] == "reconfigure_successful"
    assert entry.data == {"host": "10.0.0.5", "scan_interval": 60}
    assert entry.runtime_data.update_interval.total_seconds() == 60


def test_normalize_host():
    assert normalize_host(" 1.2.3.4/ ") == "1.2.3.4"
    assert normalize_host("sonnen.fritz.box:8080") == "sonnen.fritz.box:8080"
    for bad in ("", "a b", "http://", "1.2.3.4:abc"):
        with pytest.raises(ValueError):
            normalize_host(bad)
