"""Exercise room recovery with Home Assistant scenes and simulated hardware only."""

from pathlib import Path
import shutil

from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.core import callback
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import async_mock_service

from .test_blueprints import settle

PLAYERS = ["binary_sensor.alex_playing", "binary_sensor.lee_playing"]
LIGHT = "light.screen"
AVR = "media_player.receiver"
LAB = Path(__file__).parent / "fixtures" / "room_restore.yaml"


@pytest.fixture
async def room(hass):
    calls = []
    for sensor in PLAYERS:
        hass.states.async_set(sensor, "off")
    hass.states.async_set(
        LIGHT, "on", {"brightness": 180, "color_mode": "brightness", "supported_color_modes": ["brightness"]}
    )
    hass.states.async_set(
        AVR,
        "on",
        {
            "source": "Television",
            "source_list": ["Television", "Console"],
            "supported_features": int(
                MediaPlayerEntityFeature.SELECT_SOURCE
                | MediaPlayerEntityFeature.VOLUME_SET
                | MediaPlayerEntityFeature.TURN_ON
                | MediaPlayerEntityFeature.PLAY_MEDIA
            ),
            "volume_level": 0.34,
            "media_content_id": "test",
            "media_content_type": "music",
        },
    )

    @callback
    def apply(call):
        calls.append((call.domain, call.service))
        target = LIGHT if call.domain == "light" else AVR
        assert call.data["entity_id"] in ([target], target)
        if call.service == "turn_off":
            hass.states.async_set(LIGHT, "off")
        elif call.domain == "light":
            value = call.data["brightness"] if "brightness" in call.data else round(call.data["brightness_pct"] * 2.55)
            hass.states.async_set(
                LIGHT, "on", {"brightness": value, "color_mode": "brightness", "supported_color_modes": ["brightness"]}
            )
        else:
            attrs = dict(hass.states.get(AVR).attributes)
            hass.states.async_set(AVR, "on", attrs | {"source": call.data["source"]})

    for service in ("turn_on", "volume_set", "play_media"):
        hass.services.async_register("media_player", service, apply)
    hass.services.async_register("light", "turn_off", apply)
    hass.services.async_register("light", "turn_on", apply)
    hass.services.async_register("media_player", "select_source", apply)
    assert await async_setup_component(hass, "scene", {})
    await hass.async_block_till_done()
    target = Path(hass.config.path("blueprints/automation/game_ledger/room_restore.yaml"))
    target.parent.mkdir(parents=True, exist_ok=True)
    await hass.async_add_executor_job(shutil.copy, LAB, target)
    inputs = {"playing": PLAYERS, "lights": [LIGHT], "receiver": AVR, "source": "Console"}
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "alias": "Test room",
                "use_blueprint": {"path": "game_ledger/room_restore.yaml", "input": inputs},
            }
        },
    )
    await hass.async_block_till_done()
    yield calls
    await hass.services.async_call("automation", "turn_off", {"entity_id": "all"}, blocking=True)


async def test_restore_only_after_last_player_stops(hass, room):
    hass.states.async_set(PLAYERS[0], "on")
    await settle()
    assert hass.states.get(AVR).attributes["source"] == "Console"
    assert hass.states.get(LIGHT).attributes["brightness"] == 89
    hass.states.async_set(PLAYERS[1], "on")
    await settle()
    hass.states.async_set(PLAYERS[0], "off")
    await settle()
    assert len(room) == 2
    hass.states.async_set(PLAYERS[1], "unavailable")
    await settle()
    assert len(room) == 2
    hass.states.async_set(PLAYERS[1], "off")
    await hass.async_block_till_done()
    assert hass.states.get(AVR).attributes["source"] == "Television"
    assert hass.states.get(LIGHT).attributes["brightness"] == 180
    assert room == [("media_player", "select_source"), ("light", "turn_on")] * 2


@pytest.mark.parametrize("missing", [AVR, LIGHT, PLAYERS[1]])
async def test_unavailable_devices_prevent_partial_setup(hass, room, missing):
    hass.states.async_set(missing, "unavailable")
    hass.states.async_set(PLAYERS[0], "on")
    await settle()
    assert room == []


async def test_snapshot_is_replaced_each_time_and_restores_an_off_lamp(hass, room):
    for initial in ["on", "off"]:
        hass.states.async_set(
            LIGHT, initial, {"brightness": 50, "color_mode": "brightness", "supported_color_modes": ["brightness"]}
        )
        hass.states.async_set(PLAYERS[0], "on")
        await settle()
        assert hass.states.get(LIGHT).attributes["brightness"] == 89
        hass.states.async_set(PLAYERS[0], "off")
        await hass.async_block_till_done()
        assert hass.states.get(LIGHT).state == initial
        if initial == "on":
            assert hass.states.get(LIGHT).attributes["brightness"] == 50
    assert len(room) == 8


@pytest.mark.parametrize("device", [AVR, LIGHT, "offline"])
async def test_do_not_override_new_room_settings_or_restore_partially(hass, room, device):
    hass.states.async_set(PLAYERS[0], "on")
    await settle()
    assert len(room) == 2
    if device == LIGHT:
        hass.states.async_set(LIGHT, "on", {"brightness": 200})
    elif device == AVR:
        hass.states.async_set(AVR, "on", {"source": "Music"})
    else:
        hass.states.async_set(LIGHT, "unavailable")
    hass.states.async_set(PLAYERS[0], "off")
    await hass.async_block_till_done()
    assert len(room) == 2


@pytest.mark.parametrize("mode", ["playing", "off", "unknown-input", "unsupported"])
async def test_do_not_interrupt_playback_wake_or_switch_unknown_receiver(hass, room, mode):
    attrs = dict(hass.states.get(AVR).attributes)
    if mode == "unknown-input":
        attrs["source_list"] = ["Television"]
    if mode == "unsupported":
        attrs["supported_features"] = 0
    hass.states.async_set(AVR, mode if mode in ("off", "playing") else "on", attrs)
    hass.states.async_set(PLAYERS[0], "on")
    await settle()
    assert room == []


async def test_keep_new_volume_and_never_replay_media(hass, room):
    hass.states.async_set(PLAYERS[0], "on")
    await settle()
    attrs = dict(hass.states.get(AVR).attributes)
    hass.states.async_set(AVR, "on", attrs | {"volume_level": 0.1})
    hass.states.async_set(PLAYERS[0], "off")
    await hass.async_block_till_done()
    assert hass.states.get(AVR).attributes["source"] == "Television"
    assert hass.states.get(AVR).attributes["volume_level"] == 0.1
    assert room == [("media_player", "select_source"), ("light", "turn_on")] * 2


async def test_non_dimmable_lamp_does_not_change_receiver(hass, room):
    hass.states.async_set(LIGHT, "off", {"supported_color_modes": ["onoff"]})
    hass.states.async_set(PLAYERS[0], "on")
    await settle()
    assert room == []


async def test_no_light_change_before_receiver_acknowledges(hass, room):
    calls = async_mock_service(hass, "media_player", "select_source")
    hass.states.async_set(PLAYERS[0], "on")
    await settle()
    assert len(calls) == 1 and room == []
    assert hass.states.get(LIGHT).attributes["brightness"] == 180


async def test_play_ended_during_input_change_returns_source_without_dimming(hass, room):
    calls = async_mock_service(hass, "media_player", "select_source")
    hass.states.async_set(PLAYERS[0], "on")
    await settle()
    hass.states.async_set(PLAYERS[0], "off")
    attrs = dict(hass.states.get(AVR).attributes)
    hass.states.async_set(AVR, "on", attrs | {"source": "Console"})
    await hass.async_block_till_done()
    assert [c.data["source"] for c in calls] == ["Console", "Television"]
    assert room == []


@pytest.mark.parametrize("change", ["brightness", "offline", "player", "playing", "input_removed"])
async def test_recheck_room_before_dimming_after_delayed_input(hass, room, change):
    calls = async_mock_service(hass, "media_player", "select_source")
    hass.states.async_set(PLAYERS[0], "on")
    await settle()
    attrs = dict(hass.states.get(AVR).attributes) | {"source": "Console"}
    if change == "brightness":
        hass.states.async_set(LIGHT, "on", dict(hass.states.get(LIGHT).attributes) | {"brightness": 220})
    elif change == "offline":
        hass.states.async_set(LIGHT, "unavailable")
    elif change == "player":
        hass.states.async_set(PLAYERS[0], "unavailable")
    elif change == "input_removed":
        attrs["source_list"] = ["Console"]
    hass.states.async_set(AVR, "playing" if change == "playing" else "on", attrs)
    await settle()
    assert room == []
    assert [c.data["source"] for c in calls] == ["Console"]


@pytest.mark.parametrize("change", ["brightness", "player", "playing", "other_input"])
async def test_late_return_to_previous_input_respects_changes(hass, room, change):
    hass.states.async_set(PLAYERS[0], "on")
    await settle()
    calls = async_mock_service(hass, "media_player", "select_source")
    hass.states.async_set(PLAYERS[0], "off")
    await settle()
    assert [c.data["source"] for c in calls] == ["Television"]
    assert len(room) == 2
    assert hass.states.get(LIGHT).attributes["brightness"] == 89
    if change == "brightness":
        hass.states.async_set(LIGHT, "on", {"brightness": 210})
    elif change == "player":
        hass.states.async_set(PLAYERS[1], "on")
    attrs = dict(hass.states.get(AVR).attributes)
    attrs["source"] = "Music" if change == "other_input" else "Television"
    hass.states.async_set(AVR, "playing" if change == "playing" else "on", attrs)
    await settle()
    assert len(room) == 2


async def test_lighting_waits_for_both_receiver_acknowledgements(hass, room):
    calls = async_mock_service(hass, "media_player", "select_source")
    attrs = dict(hass.states.get(AVR).attributes)
    hass.states.async_set(PLAYERS[0], "on")
    await settle()
    assert room == []
    hass.states.async_set(AVR, "on", attrs | {"source": "Console"})
    await settle()
    assert hass.states.get(LIGHT).attributes["brightness"] == 89
    hass.states.async_set(PLAYERS[0], "off")
    await settle()
    assert [c.data["source"] for c in calls] == ["Console", "Television"]
    assert hass.states.get(LIGHT).attributes["brightness"] == 89
    hass.states.async_set(AVR, "on", attrs)
    await hass.async_block_till_done()
    assert hass.states.get(LIGHT).attributes["brightness"] == 180
    assert room == [("light", "turn_on")] * 2
