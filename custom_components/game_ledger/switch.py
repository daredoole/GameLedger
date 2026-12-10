"""Curfew on or off."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .screen_time import ScreenTimeControl

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry


PARALLEL_UPDATES = 0  # values come from the coordinator; controls write to the local store


async def async_setup_entry(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the switch."""
    async_add_entities([CurfewSwitch(entry.runtime_data.coordinator)])


class CurfewSwitch(ScreenTimeControl, SwitchEntity):
    """Whether the curfew window applies."""

    def __init__(self, coordinator: object) -> None:
        """On the GameLedger device."""
        super().__init__(coordinator, "curfew")

    @property
    def is_on(self) -> bool:
        """Curfew enabled."""
        return bool(self.setting)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable the curfew."""
        await self._save(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable the curfew."""
        await self._save(False)
