"""Assist: play time and now-playing intents, and the sentences for the built-in agent."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hassil import Intents, recognize
from homeassistant.core import HomeAssistant
from homeassistant.helpers import intent
from homeassistant.util import yaml as yaml_util
import pytest

from custom_components.game_ledger.intents import INTENT_NOW_PLAYING, INTENT_PLAY_TIME, spoken

from .conftest import friend, setup

SENTENCES = Path(__file__).parents[1] / "custom_sentences" / "en" / "game_ledger.yaml"


@pytest.mark.parametrize(
    ("minutes", "text"),
    [
        (0, "no time"),
        (None, "no time"),
        (1, "1 minute"),
        (45, "45 minutes"),
        (60, "1 hour"),
        (125, "2 hours and 5 minutes"),
    ],
)
def test_spoken(minutes, text):
    assert spoken(minutes) == text


def snapshot(**screen_time: Any) -> dict[str, Any]:
    return {
        "playing": None,
        "platforms": {
            "steam": {"today": 90, "week": 300, "lifetime": 6000},
            "xbox": {"today": 40, "week": 40, "lifetime": 1200},
            "psn": {"today": 0, "week": 0, "lifetime": 0},
        },
        "screen_time": {"limit": 0, **screen_time},
    }


async def ask(hass: HomeAssistant, intent_type: str, **slots: Any) -> str:
    response = await intent.async_handle(
        hass, "test", intent_type, {key: {"value": value} for key, value in slots.items()}
    )
    return response.speech["plain"]["speech"]


async def test_play_time_answers(hass: HomeAssistant, deps, clients):
    entry = await setup(hass)
    coordinator = entry.runtime_data.coordinator
    coordinator.data = snapshot()
    assert await ask(hass, INTENT_PLAY_TIME) == (
        "You played 2 hours and 10 minutes today: 1 hour and 30 minutes on Steam, 40 minutes on Xbox."
    )
    assert (
        await ask(hass, INTENT_PLAY_TIME, period="week", platform="Steam") == "You played 5 hours on Steam this week."
    )
    assert await ask(hass, INTENT_PLAY_TIME, period="lifetime", platform="PlayStation") == (
        "You haven't played on PlayStation yet."
    )
    assert await ask(hass, INTENT_PLAY_TIME, period="week") == "You played 5 hours and 40 minutes this week: " + (
        "5 hours on Steam, 40 minutes on Xbox."
    )
    coordinator.data["platforms"]["xbox"]["today"] = 0
    assert await ask(hass, INTENT_PLAY_TIME, platform="") == "You played 1 hour and 30 minutes today."

    coordinator.data = snapshot(limit=180, remaining=50, over_limit=False)
    assert (await ask(hass, INTENT_PLAY_TIME)).endswith(" 50 minutes left today.")
    coordinator.data = snapshot(limit=60, remaining=0, over_limit=True)
    assert (await ask(hass, INTENT_PLAY_TIME)).endswith(" You have reached today's limit.")
    assert "limit" not in await ask(hass, INTENT_PLAY_TIME, platform="xbox")  # the limit counts every platform

    coordinator.data = None
    assert await ask(hass, INTENT_PLAY_TIME) == "You haven't played today."
    with pytest.raises(intent.IntentHandleError, match="does not track Origin"):
        await ask(hass, INTENT_PLAY_TIME, platform="Origin")
    with pytest.raises(intent.InvalidSlotInfo):
        await ask(hass, INTENT_PLAY_TIME, period="yesterday")


async def test_now_playing_answers(hass: HomeAssistant, deps, clients):
    clients.steam.friends.return_value = [
        friend("111", "Nova", game_id="10", game_name="Counter-Strike"),
        friend("222", "Pixel"),
        friend("333", "Rook", online=0, status="Offline"),
    ]
    entry = await setup(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    coordinator = entry.runtime_data.coordinator
    coordinator.data = {"playing": "Astro Trail", "playing_platform": "psn"}
    assert await ask(hass, INTENT_NOW_PLAYING) == "You are playing Astro Trail on PlayStation."
    coordinator.data = {}
    assert await ask(hass, INTENT_NOW_PLAYING, name=" ") == "You are not playing anything right now."
    assert await ask(hass, INTENT_NOW_PLAYING, name="nova") == "Nova is playing Counter-Strike on Steam."
    assert await ask(hass, INTENT_NOW_PLAYING, name="Pixel") == "Pixel is online on Steam, not in a game."
    assert await ask(hass, INTENT_NOW_PLAYING, name="Rook") == "Rook is offline on Steam."
    assert await ask(hass, INTENT_NOW_PLAYING, name="Ghost") == "I don't know a friend called Ghost."


async def test_intents_follow_the_integration(hass: HomeAssistant, deps, clients):
    entry = await setup(hass)
    assert {INTENT_PLAY_TIME, INTENT_NOW_PLAYING} <= {h.intent_type for h in intent.async_get(hass)}
    for handler in intent.async_get(hass):
        if handler.intent_type in (INTENT_PLAY_TIME, INTENT_NOW_PLAYING):
            assert handler.description and handler.platforms is None  # offered to AI assistants as tools
    await hass.config_entries.async_unload(entry.entry_id)
    assert not {INTENT_PLAY_TIME, INTENT_NOW_PLAYING} & {h.intent_type for h in intent.async_get(hass)}


async def test_intents_without_a_loaded_entry(hass: HomeAssistant):
    from custom_components.game_ledger.intents import async_setup_intents

    async_setup_intents(hass)
    with pytest.raises(intent.IntentHandleError, match="not set up"):
        await ask(hass, INTENT_PLAY_TIME)


@pytest.mark.parametrize(
    ("sentence", "intent_name", "slots"),
    [
        ("how long have I played today", INTENT_PLAY_TIME, {"period": "today"}),
        ("how much did I play this week on xbox", INTENT_PLAY_TIME, {"period": "week", "platform": "xbox"}),
        ("how long did I game in total on ps5", INTENT_PLAY_TIME, {"period": "lifetime", "platform": "playstation"}),
        ("how long did I play today on switch", INTENT_PLAY_TIME, {"period": "today", "platform": "nintendo"}),
        ("how much have I played this week on gog", INTENT_PLAY_TIME, {"period": "week", "platform": "gog"}),
        ("how long did I play on my pc", INTENT_PLAY_TIME, {"platform": "pc"}),
        ("what's my gaming time", INTENT_PLAY_TIME, {}),
        ("how much game time do I have left today", INTENT_PLAY_TIME, {}),
        ("how long has Alex played today", INTENT_PLAY_TIME, {"player": "Alex", "period": "today"}),
        ("how much game time does Alex have left", INTENT_PLAY_TIME, {"player": "Alex"}),
        ("what am I playing", INTENT_NOW_PLAYING, {}),
        ("what is Nova playing right now", INTENT_NOW_PLAYING, {"name": "Nova"}),
        ("is Quiet Storm online", INTENT_NOW_PLAYING, {"name": "Quiet Storm"}),
    ],
)
def test_sentences_reach_the_intents(sentence, intent_name, slots):
    intents = Intents.from_dict(yaml_util.load_yaml_dict(SENTENCES))
    result = recognize(sentence, intents)
    assert result is not None and result.intent.name == intent_name
    assert {name: e.value for name, e in result.entities.items()} == slots


def test_every_sentence_slot_is_one_the_intents_accept():
    from custom_components.game_ledger.intents import PERIODS, PLATFORM_WORDS

    lists = yaml_util.load_yaml_dict(SENTENCES)["lists"]
    assert {v["out"] for v in lists["period"]["values"]} == set(PERIODS)
    assert {v["out"] for v in lists["platform"]["values"]} <= set(PLATFORM_WORDS)
