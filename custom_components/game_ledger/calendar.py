"""GameLedger calendar: every tracked play session, and the one going on now."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import SOURCE_NAMES
from .entity import GameLedgerEntity

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry
    from .coordinator import GameLedgerCoordinator

PARALLEL_UPDATES = 0  # sessions come from the local store


async def async_setup_entry(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the calendar."""
    async_add_entities([SessionCalendar(entry.runtime_data.coordinator)])


def _minutes(seconds: float) -> str:
    minutes = max(1, round(seconds / 60))
    return f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"


def _event(session: dict[str, Any], live: bool = False) -> CalendarEvent:
    start = dt_util.utc_from_timestamp(session["start"])
    # A session going on now has played until now, and lasts a minute more so the calendar shows it as current.
    played = dt_util.utcnow() if live else dt_util.utc_from_timestamp(session["end"])
    platform = SOURCE_NAMES.get(session["platform"], session["platform"])
    return CalendarEvent(
        start=start,
        end=played + timedelta(minutes=1) if live else played,
        summary=session["name"] or "Unknown game",
        description=" · ".join(
            filter(None, (platform, session.get("device"), _minutes((played - start).total_seconds())))
        ),
        location=session.get("device") or platform,
        uid=f"{session['platform']}-{session['id']}" if "id" in session else None,
    )


class SessionCalendar(GameLedgerEntity, CalendarEntity):
    """Play sessions as calendar events; on while a game is being played."""

    def __init__(self, coordinator: GameLedgerCoordinator) -> None:
        """On the GameLedger device."""
        super().__init__(coordinator, "sessions")

    @property
    def event(self) -> CalendarEvent | None:
        """The game being played now (the one started first, when there are several)."""
        live = [
            {"platform": platform, "name": v["playing"], "start": v["since"], "end": None}
            for platform, v in (self.values.get("platforms") or {}).items()
            if v.get("playing") and v.get("since")
        ]
        if not live:
            return None
        session = min(live, key=lambda s: s["start"])
        return _event(session, live=True)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Sessions overlapping the window."""
        sessions = await hass.async_add_executor_job(
            self.coordinator.ledger.store.sessions_between, start_date.timestamp(), end_date.timestamp()
        )
        return [_event(s) for s in sessions]
