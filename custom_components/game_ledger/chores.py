"""Earn play time by finishing chores on a Home Assistant to-do list."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event

if TYPE_CHECKING:
    from .coordinator import GameLedgerCoordinator
    from .store import Store

_LOGGER = logging.getLogger(__name__)


async def completed_items(hass: HomeAssistant, todo: str) -> list[str] | None:
    """The uids of the list's completed items; None when the list cannot be read."""
    try:
        response: Any = await hass.services.async_call(
            "todo",
            "get_items",
            {"status": ["completed"]},
            target={"entity_id": todo},
            blocking=True,
            return_response=True,
        )
    except Exception:
        _LOGGER.debug("Could not read the chore list %s", todo, exc_info=True)
        return None
    items = (response or {}).get(todo, {}).get("items", [])
    return [str(item["uid"]) for item in items if item.get("uid")]


async def check(hass: HomeAssistant, store: Store, coordinator: GameLedgerCoordinator, todo: str, minutes: int) -> int:
    """Give minutes of bonus time for each chore finished since the last check; returns the minutes given."""
    done = await completed_items(hass, todo)
    if done is None:
        return 0
    earned = await hass.async_add_executor_job(store.earn_chores, done, minutes)
    if earned:
        await coordinator.async_refresh()
    return earned


def watch(hass: HomeAssistant, store: Store, coordinator: GameLedgerCoordinator, todo: str, minutes: int) -> Any:
    """Check the list now, and whenever it changes; returns the unsubscribe callback."""

    @callback
    def changed(_event: Event[EventStateChangedData]) -> None:
        hass.async_create_background_task(check(hass, store, coordinator, todo, minutes), "GameLedger chores")

    hass.async_create_background_task(check(hass, store, coordinator, todo, minutes), "GameLedger chores")
    return async_track_state_change_event(hass, [todo], changed)
