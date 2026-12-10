"""When the curfew starts and ends."""

from __future__ import annotations

from datetime import time
from typing import TYPE_CHECKING

from homeassistant.components.time import TimeEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .screen_time import ScreenTimeControl

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry


PARALLEL_UPDATES = 0  # values come from the coordinator; controls write to the local store


async def async_setup_entry(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add both ends of the window."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities([CurfewTime(coordinator, "curfew_start"), CurfewTime(coordinator, "curfew_end")])


class CurfewTime(ScreenTimeControl, TimeEntity):
    """A local time of day, stored as HH:MM."""

    def __init__(self, coordinator: object, key: str) -> None:
        """curfew_start or curfew_end."""
        super().__init__(coordinator, key)

    @property
    def native_value(self) -> time | None:
        """The stored time."""
        return time.fromisoformat(self.setting) if self.setting else None

    async def async_set_value(self, value: time) -> None:
        """Save a new time."""
        await self._save(value.strftime("%H:%M"))
