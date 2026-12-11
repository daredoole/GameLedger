"""Daily play limit and goals."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import GameLedgerEntity
from .screen_time import ScreenTimeControl

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry


PARALLEL_UPDATES = 0  # values come from the coordinator; controls write to the local store


async def async_setup_entry(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the limit and the goals."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        [
            DailyLimit(coordinator),
            WeekendLimit(coordinator),
            Goal(coordinator, "weekly_hours", 168),
            Goal(coordinator, "yearly_finished", 365),
        ]
    )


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


class WeekendLimit(DailyLimit):
    """Minutes allowed on weekends and holidays; until set, the daily limit applies then too."""

    def __init__(self, coordinator: object) -> None:
        ScreenTimeControl.__init__(self, coordinator, "weekend_limit")

    @property
    def native_value(self) -> float | None:
        """The weekend limit, or the daily limit it follows."""
        minutes: float | None = self.setting
        return minutes if minutes is not None else (self.values.get("screen_time") or {}).get("limit")


class Goal(GameLedgerEntity, NumberEntity):
    """A target: hours of play per week or games finished per year; 0 means none."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: Any, goal: str, maximum: int) -> None:
        """One of Store.goals()' keys, on the GameLedger device."""
        super().__init__(coordinator, f"goal_{goal}")
        self.goal = goal
        self._attr_native_max_value = maximum
        self._attr_native_unit_of_measurement = UnitOfTime.HOURS if goal == "weekly_hours" else None

    @property
    def native_value(self) -> float | None:
        """The target."""
        target: float | None = ((self.values.get("goals") or {}).get(self.goal) or {}).get("target")
        return target

    async def async_set_native_value(self, value: float) -> None:
        """Save a new target."""
        coordinator = self.coordinator
        await self.hass.async_add_executor_job(coordinator.store.set_goal, self.goal, int(value))
        await coordinator.async_refresh()
