"""GameLedger events as event entities: sessions, achievements unlocked, records and milestones."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    ACHIEVEMENT_UNLOCKED,
    GOAL_REACHED,
    MILESTONE_REACHED,
    RECORD_BROKEN,
    SESSION_ENDED,
    SESSION_STARTED,
    event_signal,
)
from .entity import GameLedgerEntity

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry
    from .coordinator import GameLedgerCoordinator

PARALLEL_UPDATES = 0  # pushed by the ledger
KINDS = {
    "session": [SESSION_STARTED, SESSION_ENDED],
    "achievement": [ACHIEVEMENT_UNLOCKED],
    "records": [RECORD_BROKEN, MILESTONE_REACHED, GOAL_REACHED],
}


async def async_setup_entry(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the session and achievement events."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(GameLedgerEvent(coordinator, key) for key in KINDS)


class GameLedgerEvent(GameLedgerEntity, EventEntity):
    """The latest event of one kind, with the same data as the game_ledger_* bus event."""

    def __init__(self, coordinator: GameLedgerCoordinator, key: str) -> None:
        """On the GameLedger device."""
        super().__init__(coordinator, key)
        self._attr_event_types = KINDS[key]

    async def async_added_to_hass(self) -> None:
        """Listen to this player's ledger."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, event_signal(self.coordinator.ledger.entry.entry_id), self._on_event)
        )

    @callback
    def _on_event(self, kind: str, payload: dict[str, Any]) -> None:
        if kind not in self._attr_event_types:
            return
        # device_id names the platform's device for device triggers; the entity is already on a device.
        self._trigger_event(kind, {k: v for k, v in payload.items() if k != "device_id"})
        self.async_write_ha_state()
