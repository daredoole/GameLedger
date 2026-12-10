"""Session and achievement event entities."""

from __future__ import annotations

from homeassistant.const import STATE_UNKNOWN
from homeassistant.helpers import entity_registry as er

from custom_components.game_ledger.const import ACHIEVEMENT_UNLOCKED, SESSION_ENDED, SESSION_STARTED, STEAM, XBOX

from .conftest import setup


def event_id(hass, entry, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id("event", "game_ledger", f"{entry.entry_id}_{key}")
    assert entity_id
    return entity_id


async def test_events_follow_the_ledger(hass, deps, clients, clock):
    entry = await setup(hass)
    other = await setup(hass, title="Second player", unique_id="second")
    ledger = entry.runtime_data.ledger
    session, achievement = event_id(hass, entry, "session"), event_id(hass, entry, "achievement")
    assert hass.states.get(session).state == STATE_UNKNOWN
    assert hass.states.get(session).attributes["event_types"] == [SESSION_STARTED, SESSION_ENDED]
    assert hass.states.get(achievement).attributes["event_types"] == [ACHIEVEMENT_UNLOCKED]

    ledger._fire(
        SESSION_STARTED, STEAM, {"game_id": "10", "game": "Ember Vale", "started_at": "2026-12-10T12:00:00+00:00"}
    )
    await hass.async_block_till_done()
    state = hass.states.get(session)
    assert state.state != STATE_UNKNOWN
    assert state.attributes["event_type"] == SESSION_STARTED
    assert state.attributes["game"] == "Ember Vale" and state.attributes["platform_name"] == "Steam"
    assert "device_id" not in state.attributes
    assert hass.states.get(achievement).state == STATE_UNKNOWN  # not its kind

    clock.tick(30)
    ledger._fire(ACHIEVEMENT_UNLOCKED, XBOX, {"game_id": "E1", "game": "Ember Vale", "achievement": "First light"})
    await hass.async_block_till_done()
    state = hass.states.get(achievement)
    assert state.attributes["event_type"] == ACHIEVEMENT_UNLOCKED
    assert state.attributes["achievement"] == "First light" and state.attributes["platform"] == XBOX

    # Another player's entities only hear their own ledger.
    assert hass.states.get(event_id(hass, other, "achievement")).state == STATE_UNKNOWN
