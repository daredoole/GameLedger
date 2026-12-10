"""Daily play limit."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .screen_time import ScreenTimeControl

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry


PARALLEL_UPDATES = 0  # values come from the coordinator; controls write to the local store


async def async_setup_entry(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the limit."""
    async_add_entities([DailyLimit(entry.runtime_data.coordinator)])


class DailyLimit(ScreenTimeControl, NumberEntity):
    """Minutes of play allowed per day; 0 turns the limit off."""

    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_native_min_value = 0
    _attr_native_max_value = 1440
    _attr_native_step = 15
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: object) -> None:
        """On the GameLedger device."""
        super().__init__(coordinator, "daily_limit", "limit")

    @property
    def native_value(self) -> float | None:
        """The limit in minutes."""
        minutes: float | None = self.setting
        return minutes

    async def async_set_native_value(self, value: float) -> None:
        """Save a new limit."""
        await self._save(int(value))
