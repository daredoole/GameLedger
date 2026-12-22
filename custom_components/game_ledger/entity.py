"""Shared entity base."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_DB, DOMAIN, NAME, SOURCE_NAMES, VERSION, XBOX
from .coordinator import GameLedgerCoordinator


class GameLedgerEntity(CoordinatorEntity[GameLedgerCoordinator]):
    """An entity on the GameLedger device or on one platform's device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: GameLedgerCoordinator, key: str, source: str | None = None) -> None:
        """Key names the value; source scopes it to Steam, Xbox or Epic Games."""
        super().__init__(coordinator)
        entry = coordinator.ledger.entry
        entry_id = entry.entry_id
        # The first player keeps the plain names; every other player's devices carry their name.
        player = entry.title if CONF_DB in entry.data else None
        self.source = source
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_{source}_{key}" if source else f"{entry_id}_{key}"
        if source:
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, f"{entry_id}_{source}")},
                name=f"{player} {SOURCE_NAMES[source]}" if player else SOURCE_NAMES[source],
                manufacturer=NAME,
                model=SOURCE_NAMES[source],
                entry_type=DeviceEntryType.SERVICE,
            )
        else:
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, entry_id)},
                name=f"{NAME} {player}" if player else NAME,
                manufacturer=NAME,
                sw_version=VERSION,
                entry_type=DeviceEntryType.SERVICE,
            )

    @property
    def available(self) -> bool:
        """Keep saved Xbox totals available while live presence awaits sign-in."""
        if self.source == XBOX and self._attr_translation_key in ("playing", "now_playing"):
            return self.coordinator.ledger.xbox is not None and super().available
        return super().available

    @property
    def values(self) -> dict[str, Any]:
        """This entity's slice of the snapshot."""
        data = self.coordinator.data or {}
        return (data.get("platforms") or {}).get(self.source, {}) if self.source else data


def platform_device(hass: HomeAssistant, entry_id: str, platform: str | None) -> dr.DeviceEntry | None:
    """The device for one platform of the entry (None: the overall device), on HA before and after per-entry ids."""
    registry = dr.async_get(hass)
    identifier = (DOMAIN, f"{entry_id}_{platform}" if platform else entry_id)
    if hasattr(registry, "async_get_device_by_identifier"):
        device: dr.DeviceEntry | None = registry.async_get_device_by_identifier(identifier, entry_id)
        return device
    return registry.async_get_device(identifiers={identifier})
