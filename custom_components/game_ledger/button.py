"""GameLedger "sync now" button."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import GameLedgerEntity

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry


PARALLEL_UPDATES = 0  # values come from the coordinator; controls write to the local store


async def async_setup_entry(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the button."""
    async_add_entities([SyncButton(entry.runtime_data.coordinator)])


class SyncButton(GameLedgerEntity, ButtonEntity):
    """Sync every source now."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: object) -> None:
        """On the GameLedger device."""
        super().__init__(coordinator, "sync")  # type: ignore[arg-type]

    async def async_press(self) -> None:
        """Make every job due and run them."""
        ledger = self.coordinator.ledger
        ledger.request_sync()
        if await ledger.async_tick():
            await self.coordinator.async_refresh()
