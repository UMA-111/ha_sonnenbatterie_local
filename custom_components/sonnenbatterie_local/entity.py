"""Gemeinsame Basis der Entitäten."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SonnenCoordinator


class SonnenEntity(CoordinatorEntity[SonnenCoordinator]):
    """Entität der sonnenBatterie."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: SonnenCoordinator, description: EntityDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        # Der Status enthält keine Seriennummer, daher die ID des Eintrags.
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_translation_key = description.key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Sonnenbatterie",
            manufacturer="sonnen",
            configuration_url=f"http://{coordinator.host}/",
        )
