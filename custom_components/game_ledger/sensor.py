"""GameLedger sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_SOURCES, GOG, NINTENDO, PC, PSN, RETRO, SOURCES, STEAM, XBOX
from .entity import GameLedgerEntity

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry

NOT_PLAYING = "Not playing"


@dataclass(frozen=True, kw_only=True)
class LedgerSensorDescription(SensorEntityDescription):
    """A sensor and how to read it from a snapshot slice."""

    value: Callable[[dict[str, Any]], Any]
    sources: tuple[str, ...] = SOURCES


def _minutes(field: str) -> Callable[[dict[str, Any]], Any]:
    return lambda v: v.get(field, 0)


DURATION: dict[str, Any] = {
    "device_class": SensorDeviceClass.DURATION,
    "native_unit_of_measurement": UnitOfTime.MINUTES,
    "suggested_unit_of_measurement": UnitOfTime.HOURS,
    "suggested_display_precision": 1,
}

OVERALL: tuple[LedgerSensorDescription, ...] = (
    LedgerSensorDescription(
        key="play_time_remaining",
        value=lambda v: (v.get("screen_time") or {}).get("remaining"),
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_display_precision=0,
    ),
    LedgerSensorDescription(key="now_playing", value=lambda v: v.get("playing") or NOT_PLAYING),
    LedgerSensorDescription(
        key="play_time_today", value=_minutes("today"), state_class=SensorStateClass.TOTAL_INCREASING, **DURATION
    ),
    LedgerSensorDescription(
        key="play_time_week", value=_minutes("week"), state_class=SensorStateClass.TOTAL_INCREASING, **DURATION
    ),
    LedgerSensorDescription(
        key="play_streak",
        value=lambda v: v.get("streak", 0),
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    LedgerSensorDescription(
        key="achievements_week",
        value=lambda v: v.get("achievements_week", 0),
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    LedgerSensorDescription(key="most_played_week", value=lambda v: (v.get("top_week") or {}).get("name")),
    LedgerSensorDescription(
        key="goal_weekly_hours",
        value=lambda v: ((v.get("goals") or {}).get("weekly_hours") or {}).get("progress"),
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    LedgerSensorDescription(
        key="goal_yearly_finished",
        value=lambda v: ((v.get("goals") or {}).get("yearly_finished") or {}).get("progress"),
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)

PER_SOURCE: tuple[LedgerSensorDescription, ...] = (
    LedgerSensorDescription(
        key="now_playing",
        value=lambda v: v.get("playing") or NOT_PLAYING,
        sources=(STEAM, XBOX, PSN, NINTENDO, RETRO, PC),
    ),
    LedgerSensorDescription(
        key="play_time_today", value=_minutes("today"), state_class=SensorStateClass.TOTAL_INCREASING, **DURATION
    ),
    LedgerSensorDescription(
        key="lifetime_play_time",
        value=_minutes("lifetime"),
        state_class=SensorStateClass.TOTAL_INCREASING,
        **DURATION,
    ),
    LedgerSensorDescription(
        key="achievements",
        value=lambda v: v.get("achievements", 0),
        state_class=SensorStateClass.TOTAL_INCREASING,
        sources=(STEAM, XBOX, PSN, GOG, RETRO),
    ),
    LedgerSensorDescription(
        key="gamerscore", value=lambda v: v.get("score"), state_class=SensorStateClass.TOTAL_INCREASING, sources=(XBOX,)
    ),
    LedgerSensorDescription(
        key="points", value=lambda v: v.get("score"), state_class=SensorStateClass.TOTAL_INCREASING, sources=(RETRO,)
    ),
    LedgerSensorDescription(
        key="trophy_level", value=lambda v: v.get("score"), state_class=SensorStateClass.MEASUREMENT, sources=(PSN,)
    ),
)


PARALLEL_UPDATES = 0  # values come from the coordinator; controls write to the local store


async def async_setup_entry(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Overall sensors plus a set per configured source."""
    coordinator = entry.runtime_data.coordinator
    configured = entry.data.get(CONF_SOURCES, [])
    entities: list[LedgerSensor] = [LedgerSensor(coordinator, d) for d in OVERALL]
    for source in SOURCES:
        if source not in configured:
            continue
        entities += [LedgerSensor(coordinator, d, source) for d in PER_SOURCE if source in d.sources]
    async_add_entities(entities)


class LedgerSensor(GameLedgerEntity, SensorEntity):
    """A value from the snapshot."""

    entity_description: LedgerSensorDescription

    def __init__(self, coordinator: Any, description: LedgerSensorDescription, source: str | None = None) -> None:
        """Bind a description to the overall device or one source's device."""
        super().__init__(coordinator, description.key, source)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Current value."""
        return self.entity_description.value(self.values)

    @property
    def entity_picture(self) -> str | None:
        """Cover art of the game being played."""
        return self.values.get("cover") if self.entity_description.key == "now_playing" else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Game, source, device and start of the current session; platform and minutes of the week's top game."""
        if self.entity_description.key.startswith("goal_"):
            goal = (self.values.get("goals") or {}).get(self.entity_description.key.removeprefix("goal_"))
            return {k: goal[k] for k in ("target", "current", "period")} if goal else None
        if self.entity_description.key == "most_played_week":
            top = self.values.get("top_week")
            return {k: top[k] for k in ("platform", "game_id", "minutes")} if top else None
        if self.entity_description.key != "now_playing" or not self.values.get("playing"):
            return None
        since = self.values.get("since")
        return {
            "source": self.source or self.values.get("playing_platform"),
            "since": datetime.fromtimestamp(since, UTC).isoformat() if since else None,
            "played_on": self.values.get("device"),
        }
