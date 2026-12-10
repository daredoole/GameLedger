"""Logbook descriptions for GameLedger's events."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.components.logbook import LOGBOOK_ENTRY_MESSAGE, LOGBOOK_ENTRY_NAME
from homeassistant.core import Event, HomeAssistant, callback

from .const import ACHIEVEMENT_UNLOCKED, DOMAIN, NAME, SESSION_ENDED, SESSION_STARTED, WEEKLY_REPORT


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
    if kind == WEEKLY_REPORT:
        return {
            LOGBOOK_ENTRY_NAME: data.get("player") or NAME,
            LOGBOOK_ENTRY_MESSAGE: f"weekly report: {duration(data.get('minutes'))} of play",
        }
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


@callback
def async_describe_events(
    hass: HomeAssistant,
    async_describe_event: Callable[[str, str, Callable[[Event], dict[str, str]]], None],
) -> None:
    """Describe session, achievement and weekly report events."""
    for kind in (SESSION_STARTED, SESSION_ENDED, ACHIEVEMENT_UNLOCKED, WEEKLY_REPORT):
        async_describe_event(DOMAIN, f"{DOMAIN}_{kind}", describe)
