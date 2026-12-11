"""Logbook descriptions for GameLedger's events."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from homeassistant.components.logbook import LOGBOOK_ENTRY_MESSAGE, LOGBOOK_ENTRY_NAME
from homeassistant.core import Event, HomeAssistant, callback

from .const import (
    ACHIEVEMENT_UNLOCKED,
    DOMAIN,
    GOAL_REACHED,
    HOUSEHOLD_REPORT,
    MILESTONE_REACHED,
    MONTHLY_REPORT,
    NAME,
    RECORD_BROKEN,
    SESSION_ENDED,
    SESSION_STARTED,
    TIME_ANSWERED,
    TIME_REQUESTED,
    WEEKLY_REPORT,
)

RECORDS = {
    "longest_session": "longest session",
    "best_day": "most play in a day",
    "longest_streak": "longest streak",
    "best_unlock_day": "most achievements in a day",
}


def duration(minutes: Any) -> str:
    """45 min, 2 h or 1 h 20 min."""
    minutes = max(int(minutes or 0), 0)
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest} min"
    return f"{hours} h {rest} min" if rest else f"{hours} h"


def describe(event: Event) -> dict[str, str]:
    """One readable line per event."""
    data = event.data
    game = data.get("game") or "a game"
    kind = str(event.event_type).removeprefix(f"{DOMAIN}_")
    if kind in (WEEKLY_REPORT, MONTHLY_REPORT):
        which = "weekly" if kind == WEEKLY_REPORT else "monthly"
        return {
            LOGBOOK_ENTRY_NAME: data.get("player") or NAME,
            LOGBOOK_ENTRY_MESSAGE: f"{which} report: {duration(data.get('minutes'))} of play",
        }
    if kind == HOUSEHOLD_REPORT:
        return {
            LOGBOOK_ENTRY_NAME: NAME,
            LOGBOOK_ENTRY_MESSAGE: f"household report: {duration(data.get('minutes'))} of play",
        }
    if kind == TIME_REQUESTED:
        return {
            LOGBOOK_ENTRY_NAME: data.get("player") or NAME,
            LOGBOOK_ENTRY_MESSAGE: f"asked for {duration(data.get('minutes'))} more",
        }
    if kind == TIME_ANSWERED:
        message = f"got {duration(data.get('minutes'))} more" if data.get("approved") else "was not given more time"
        return {LOGBOOK_ENTRY_NAME: data.get("player") or NAME, LOGBOOK_ENTRY_MESSAGE: message}
    if kind == GOAL_REACHED:
        return {LOGBOOK_ENTRY_NAME: NAME, LOGBOOK_ENTRY_MESSAGE: goal(data)}
    if kind in (RECORD_BROKEN, MILESTONE_REACHED):
        return {LOGBOOK_ENTRY_NAME: data.get("platform_name") or NAME, LOGBOOK_ENTRY_MESSAGE: achievement(kind, data)}
    if kind == SESSION_STARTED:
        message = f"started playing {game}"
    elif kind == SESSION_ENDED:
        message = f"stopped playing {game} after {duration(data.get('minutes'))}"
    else:
        name = data.get("achievement") or "an achievement"
        tier = data.get("tier")
        what = f"the {tier} trophy" if tier else "the achievement"
        message = f"unlocked {what} “{name}” in {game}"
    return {LOGBOOK_ENTRY_NAME: data.get("platform_name") or NAME, LOGBOOK_ENTRY_MESSAGE: message}


def amount(value: Any, unit: str | None) -> str:
    """A record's value in its unit."""
    if unit == "min":
        return duration(value)
    count = int(value or 0)
    if unit == "days":
        return f"{count} day{'' if count == 1 else 's'}"
    return f"{count:,} achievement{'' if count == 1 else 's'}"


def achievement(kind: str, data: Mapping[str, Any]) -> str:
    """A record broken or a milestone reached, in words."""
    value = data.get("value")
    if kind == RECORD_BROKEN:
        name = RECORDS.get(str(data.get("record")), "a record")
        where = f" in {data['game']}" if data.get("game") else ""
        unit = data.get("unit")
        return f"new record, {name}: {amount(value, unit)}{where} (was {amount(data.get('previous'), unit)})"
    count = int(value or 0)
    milestone = data.get("milestone")
    if milestone == "game_hours":
        return f"reached {count:,} hours in {data.get('game') or 'a game'}"
    if milestone == "achievements":
        return f"reached {count:,} achievements unlocked"
    if milestone == "completed_games":
        return f"completed {count:,} game{'' if count == 1 else 's'}"
    return f"reached {count:,} hours played"


def goal(data: Mapping[str, Any]) -> str:
    """A goal reached, in words."""
    target = data.get("target") or 0
    if data.get("goal") == "weekly_hours":
        return f"weekly goal reached: {target} h of play"
    return f"yearly goal reached: {target} game{'' if target == 1 else 's'} finished"


@callback
def async_describe_events(
    hass: HomeAssistant,
    async_describe_event: Callable[[str, str, Callable[[Event], dict[str, str]]], None],
) -> None:
    """Describe session, achievement, report, record, milestone and goal events."""
    for kind in (
        SESSION_STARTED,
        SESSION_ENDED,
        ACHIEVEMENT_UNLOCKED,
        WEEKLY_REPORT,
        MONTHLY_REPORT,
        RECORD_BROKEN,
        MILESTONE_REACHED,
        GOAL_REACHED,
        TIME_REQUESTED,
        TIME_ANSWERED,
        HOUSEHOLD_REPORT,
    ):
        async_describe_event(DOMAIN, f"{DOMAIN}_{kind}", describe)
