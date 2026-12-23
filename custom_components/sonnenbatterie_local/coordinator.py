"""Zyklische Abfrage der Statusdaten."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SonnenApiError, async_get_status
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

type SonnenConfigEntry = ConfigEntry[SonnenCoordinator]


class SonnenCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fragt /api/v1/status einmal pro Intervall für alle Entitäten ab."""

    config_entry: SonnenConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SonnenConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.host: str = entry.data[CONF_HOST]

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await async_get_status(
                async_get_clientsession(self.hass), self.host
            )
        except SonnenApiError as err:
            raise UpdateFailed(str(err)) from err
