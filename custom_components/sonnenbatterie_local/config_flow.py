"""Einrichtung über die Oberfläche."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_SCAN_INTERVAL
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    SonnenApiError,
    SonnenInvalidResponse,
    async_get_status,
    normalize_host,
)
from .const import (
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
            vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)
        ),
    }
)


class SonnenConfigFlow(ConfigFlow, domain=DOMAIN):
    """Fragt nur Adresse und Abfrageintervall ab."""

    VERSION = 1

    async def _async_validate(
        self, user_input: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, str]]:
        """Eingaben bereinigen und die Batterie einmal abfragen."""
        try:
            host = normalize_host(user_input[CONF_HOST])
        except ValueError:
            return user_input, {CONF_HOST: "invalid_host"}
        data = {**user_input, CONF_HOST: host}
        try:
            await async_get_status(async_get_clientsession(self.hass), host)
        except SonnenInvalidResponse:
            return data, {"base": "invalid_response"}
        except SonnenApiError:
            return data, {"base": "cannot_connect"}
        return data, {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Neue Batterie einrichten."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input, errors = await self._async_validate(user_input)
            if not errors:
                self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
                return self.async_create_entry(
                    title=f"Sonnenbatterie ({user_input[CONF_HOST]})", data=user_input
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Adresse oder Intervall ändern."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input, errors = await self._async_validate(user_input)
            if not errors:
                if user_input[CONF_HOST] != entry.data[CONF_HOST]:
                    self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
                return self.async_update_reload_and_abort(
                    entry,
                    title=f"Sonnenbatterie ({user_input[CONF_HOST]})",
                    data=user_input,
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )
