"""GameLedger buttons: sync now, and bonus play time."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import GameLedgerEntity

BONUS_STEP = 15  # minutes per press

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry


PARALLEL_UPDATES = 0  # values come from the coordinator; controls write to the local store


async def async_setup_entry(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the buttons."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities([SyncButton(coordinator), BonusButton(coordinator)])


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


class BonusButton(GameLedgerEntity, ButtonEntity):
    """Fifteen more minutes of play today."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: object) -> None:
        """On the GameLedger device."""
        super().__init__(coordinator, "bonus_time")  # type: ignore[arg-type]

    async def async_press(self) -> None:
        """Add the time and refresh what the limit entities show."""
        await self.hass.async_add_executor_job(self.coordinator.store.add_bonus, BONUS_STEP)
        await self.coordinator.async_refresh()
