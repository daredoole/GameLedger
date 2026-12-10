"""Shared entity base."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME, SOURCE_NAMES, VERSION
from .coordinator import GameLedgerCoordinator


class GameLedgerEntity(CoordinatorEntity[GameLedgerCoordinator]):
    """An entity on the GameLedger device or on one platform's device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: GameLedgerCoordinator, key: str, source: str | None = None) -> None:
        """Key names the value; source scopes it to Steam, Xbox or Epic Games."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self.source = source
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_{source}_{key}" if source else f"{entry_id}_{key}"
        if source:
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, f"{entry_id}_{source}")},
                name=SOURCE_NAMES[source],
                manufacturer=NAME,
                model=SOURCE_NAMES[source],
                entry_type=DeviceEntryType.SERVICE,
            )
        else:
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, entry_id)},
                name=NAME,
                manufacturer=NAME,
                sw_version=VERSION,
                entry_type=DeviceEntryType.SERVICE,
            )

    @property
    def values(self) -> dict[str, Any]:
        """This entity's slice of the snapshot."""
        data = self.coordinator.data or {}
        return (data.get("platforms") or {}).get(self.source, {}) if self.source else data
