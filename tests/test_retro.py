"""RetroAchievements: the Web API, its parsers, the setup step, and what the games become."""

from __future__ import annotations

import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest

from custom_components.game_ledger.api import ApiError, AuthError, RetroClient
from custom_components.game_ledger.const import CONF_RETRO_KEY, CONF_RETRO_USER, CONF_SOURCES, DOMAIN, RETRO
from custom_components.game_ledger.diagnostics import async_get_config_entry_diagnostics
from custom_components.game_ledger.parsers import (
    parse_retro_achievements,
    parse_retro_profile,
    parse_retro_progress,
    parse_retro_recent,
)

from .conftest import FakeResponse, FakeSession, setup
from .test_api import routes

KEY = "x" * 32  # a made-up key
ULID = "01HZ8X5Q3V9K2M7N4P6R8S0T1W"
MEDIA = "https://media.retroachievements.org"


def profile(**extra: Any) -> dict[str, Any]:
    return {
        "User": "ledger_tester",
        "ULID": ULID,
        "UserPic": "/UserPic/ledger_tester.png",
        "TotalPoints": 1234,
        "RichPresenceMsg": "Exploring <b>the caves</b>, 3 lives",
        "RichPresenceMsgDate": "2026-12-10 20:00:00",
        "LastGameID": 1446,
        **extra,
    }


def progress_item(game_id: Any = 1446, **extra: Any) -> dict[str, Any]:
    return {
        "GameID": game_id,
        "Title": "Cold Ridge",
        "ImageIcon": "/Images/012345.png",
        "ConsoleName": "Mega Drive / Genesis",
        "MaxPossible": 30,
        "NumAwarded": 12,
        "MostRecentAwardedDate": "2026-12-01T20:00:00+00:00",
        **extra,
    }


def recent_item(game_id: Any = 1446, **extra: Any) -> dict[str, Any]:
    return {
        "GameID": game_id,
        "Title": "Cold Ridge",
        "ImageIcon": "/Images/012345.png",
        "ConsoleName": "Mega Drive / Genesis",
        "LastPlayed": "2026-12-08 21:30:00",
        "NumPossibleAchievements": 30,
        "NumAchieved": 13,
        **extra,
    }


def game_progress(**achievements: dict[str, Any]) -> dict[str, Any]:
    return {"ID": 1446, "Title": "Cold Ridge", "NumDistinctPlayers": 2000, "Achievements": achievements}


def achievement(ach_id: Any, order: int = 1, **extra: Any) -> dict[str, Any]:
    return {
        "ID": ach_id,
        "Title": "First steps",
        "Description": "Reach the <i>first</i> camp",
        "Points": 5,
        "NumAwarded": 1500,
        "BadgeName": "250336",
        "DisplayOrder": order,
        **extra,
    }


# ---- parsers ---------------------------------------------------------------------------------------


def test_the_profile_is_parsed_defensively():
    assert parse_retro_profile(profile()) == {
        "name": "ledger_tester",
        "ulid": ULID,
        "avatar": f"{MEDIA}/UserPic/ledger_tester.png",
        "points": 1234,
        "presence": "Exploring the caves , 3 lives",
        "presence_at": 1796932800,
        "game_id": "1446",
    }
    odd = parse_retro_profile(
        profile(ULID="not-a-ulid", UserPic="https://evil.example/x.png", TotalPoints="99", LastGameID=True)
    )
    assert (odd["ulid"], odd["avatar"], odd["points"], odd["game_id"]) == (None, None, 99, None)
    quiet = parse_retro_profile(profile(RichPresenceMsg=None, RichPresenceMsgDate=None, TotalPoints=None))
    assert (quiet["presence"], quiet["presence_at"], quiet["points"]) == (None, None, None)
    for bad in (None, [], {"User": ""}, {"User": 5}):
        assert parse_retro_profile(bad) is None


def test_games_are_parsed_defensively():
    titles, total = parse_retro_progress(
        {
            "Total": 3,
            "Results": [
                progress_item(),
                progress_item("../1", Title="Bad"),
                "junk",
                progress_item(7, ImageIcon="/x/../a.png", ConsoleName=None, NumAwarded=-3),
            ],
        }
    )
    assert total == 3
    assert titles == [
        {
            "game_id": "1446",
            "name": "Cold Ridge",
            "cover": [f"{MEDIA}/Images/012345.png"],
            "hero": [],
            "devices": ["Mega Drive / Genesis"],
            "achievements": 12,
            "total": 30,
            "last_played": 1796155200,
        },
        {
            "game_id": "7",
            "name": "Cold Ridge",
            "cover": [],
            "hero": [],
            "devices": [],
            "achievements": 0,
            "total": 30,
            "last_played": 1796155200,
        },
    ]
    assert parse_retro_progress({"Results": [progress_item()]})[1] == 1  # no total: what came back
    assert parse_retro_progress(None) == ([], 0)
    assert parse_retro_progress({"Results": "junk"}) == ([], 0)

    recent = parse_retro_recent([recent_item(), recent_item(None), 5])
    assert [(t["game_id"], t["achievements"], t["total"], t["last_played"]) for t in recent] == [
        ("1446", 13, 30, 1796765400)
    ]
    assert parse_retro_recent({"not": "a list"}) == []


def test_achievements_are_parsed_defensively():
    items = parse_retro_achievements(
        game_progress(
            b=achievement(12, order=2, DateEarned="2026-12-01 20:00:00", DateEarnedHardcore="2026-12-01 19:00:00"),
            a=achievement(11, order=2, DateEarned="2026-11-30 20:00:00"),
            c=achievement(9, order=1, BadgeName=None, NumAwarded=None, Points=True),
            d=achievement("x"),
            e="junk",
        )
    )
    assert items == [
        {
            "id": "9",
            "name": "First steps",
            "description": "Reach the first camp",
            "icon": None,
            "unlocked": False,
            "unlocked_at": None,
            "rarity": None,
            "score": None,
        },
        {
            "id": "11",
            "name": "First steps",
            "description": "Reach the first camp",
            "icon": f"{MEDIA}/Badge/250336.png",
            "unlocked": True,
            "unlocked_at": 1796068800,
            "rarity": 75.0,
            "score": 5,
        },
        {
            "id": "12",
            "name": "First steps",
            "description": "Reach the first camp",
            "icon": f"{MEDIA}/Badge/250336.png",
            "unlocked": True,
            "unlocked_at": 1796151600,  # hardcore first
            "rarity": 75.0,
            "score": 5,
        },
    ]
    nobody = parse_retro_achievements({**game_progress(a=achievement(1, NumAwarded=5)), "NumDistinctPlayers": 0})
    assert nobody[0]["rarity"] is None
    assert (
        parse_retro_achievements({**game_progress(a=achievement(1, NumAwarded=9)), "NumDistinctPlayers": 3})[0][
            "rarity"
        ]
        == 100.0
    )  # never over 100%
    assert parse_retro_achievements(None) == []
    assert parse_retro_achievements({"Achievements": []}) == []


# ---- client ----------------------------------------------------------------------------------------


def retro(table: dict[str, Any]) -> tuple[RetroClient, FakeSession]:
    session = FakeSession(routes(table))
    return RetroClient(session, "ledger_tester", KEY), session


async def test_calls_use_the_key_and_then_the_ulid():
    client, session = retro(
        {
            "GetUserProfile": profile(),
            "GetUserCompletionProgress": lambda kw: {
                "Total": 501,
                "Results": [progress_item(int(kw["params"]["o"]) + 1)] * (500 if kw["params"]["o"] == "0" else 1),
            },
            "GetUserRecentlyPlayedGames": [recent_item()],
            "GetGameInfoAndUserProgress": game_progress(a=achievement(1)),
        }
    )
    assert (await client.profile())["name"] == "ledger_tester"
    first = session.calls[0]
    assert first[1] == "https://retroachievements.org/API/API_GetUserProfile.php"
    assert first[2]["params"] == {"y": KEY, "u": "ledger_tester"}
    assert len(await client.games()) == 501
    assert session.calls[1][2]["params"] == {"y": KEY, "u": ULID, "c": "500", "o": "0"}
    assert session.calls[2][2]["params"]["o"] == "500"
    assert len(await client.recent()) == 1
    assert session.calls[3][2]["params"]["c"] == "50"
    assert [a["id"] for a in await client.achievements("1446")] == ["1"]
    assert session.calls[4][2]["params"]["g"] == "1446"


async def test_games_stop_on_an_empty_page_or_the_cap():
    client, session = retro({"GetUserCompletionProgress": {"Total": 9999, "Results": []}})
    assert await client.games() == []
    assert len(session.calls) == 1
    client, session = retro({"GetUserCompletionProgress": {"Total": 9999, "Results": [progress_item()] * 500}})
    assert len(await client.games(pages=2)) == 1000
    assert len(session.calls) == 2


async def test_errors():
    for answer, kind in (
        (FakeResponse(401, None), AuthError),
        (FakeResponse(403, None), AuthError),
        (FakeResponse(404, None), AuthError),
        (FakeResponse(422, None), AuthError),
        (FakeResponse(429, None), ApiError),
        (FakeResponse(exc=TimeoutError()), ApiError),
        (FakeResponse(200, {"User": ""}), AuthError),  # no such user
    ):
        client, _ = retro({"GetUserProfile": answer})
        with pytest.raises(kind) as err:
            await client.profile()
        assert KEY not in str(err.value)
    client, _ = retro({"GetUserProfile": profile(ULID=None)})
    client.ulid = "kept"
    await client.profile()
    assert client.ulid == "kept"


# ---- the integration -----------------------------------------------------------------------------

RETRO_DATA = {CONF_SOURCES: [RETRO], CONF_RETRO_USER: "ledger_tester", CONF_RETRO_KEY: KEY}


def stub(presence_at: float | None) -> MagicMock:
    titles, _ = parse_retro_progress({"Results": [progress_item()]})
    when = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(presence_at)) if presence_at else None
    client = MagicMock()
    client.profile = AsyncMock(return_value=parse_retro_profile(profile(RichPresenceMsgDate=when)))
    client.games = AsyncMock(return_value=titles)
    client.recent = AsyncMock(return_value=parse_retro_recent([recent_item()]))
    client.achievements = AsyncMock(
        return_value=parse_retro_achievements(
            game_progress(a=achievement(1, DateEarned="2026-12-01 20:00:00"), b=achievement(2))
        )
    )
    return client


async def test_retro_games_become_entities(hass: HomeAssistant, deps, clock):
    client = stub(time.time() - 60)
    with patch("custom_components.game_ledger.RetroClient", return_value=client) as made:
        entry = await setup(hass, data=RETRO_DATA)
    assert made.call_args.args[1:] == ("ledger_tester", KEY)
    ledger = entry.runtime_data.ledger
    for job in ("retro_presence", "retro_games", "retro_achievements"):
        assert ledger.jobs[job].status["ok"] is True, job
    store = entry.runtime_data.store
    game = store.one("SELECT * FROM games WHERE platform=? AND game_id='1446'", RETRO)
    assert game["name"] == "Cold Ridge" and game["ach_total"] == 2 and game["ach_unlocked"] == 1
    assert game["last_played"] >= 1796765400
    assert hass.states.get("sensor.retroachievements_points").state == "1234"
    assert hass.states.get("sensor.retroachievements_achievements").state == "1"
    assert hass.states.get("binary_sensor.retroachievements_playing").state == "on"
    assert await hass.async_add_executor_job(store.game_name, RETRO, "1446") == "Cold Ridge"
    assert await hass.async_add_executor_job(store.game_name, RETRO, "0") is None

    # Two minutes of play are counted while the presence stays fresh.
    clock.tick(120)
    client.profile.return_value = parse_retro_profile(
        profile(RichPresenceMsgDate=time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() - 30)))
    )
    await ledger.run_job(ledger.jobs["retro_presence"])
    assert store.one("SELECT minutes_total FROM games WHERE platform=? AND game_id='1446'", RETRO)["minutes_total"] >= 2

    # An old presence update: the session is over.
    clock.tick(600)
    client.profile.return_value = parse_retro_profile(profile(RichPresenceMsgDate="2020-01-01 00:00:00"))
    await ledger.run_job(ledger.jobs["retro_presence"])
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.retroachievements_playing").state == "off"

    # Played since the first check: checked again, then it waits for the next play.
    await ledger.run_job(ledger.jobs["retro_achievements"])
    assert client.achievements.await_count == 2
    await ledger.run_job(ledger.jobs["retro_achievements"])
    assert client.achievements.await_count == 2
    client.achievements.return_value = []
    await hass.async_add_executor_job(lambda: store.upsert_game(RETRO, "1446", last_played=int(time.time()) + 1))
    await ledger.run_job(ledger.jobs["retro_achievements"])
    assert client.achievements.await_count == 3

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"][CONF_RETRO_KEY] == "**REDACTED**" and diag["entry"][CONF_RETRO_USER] == "**REDACTED**"


@pytest.fixture
def loaded(hass: HomeAssistant) -> None:
    hass.config.components.update({"frontend", "panel_custom", "webhook"})


async def test_setup_step(hass: HomeAssistant, loaded):
    async def check(client: RetroClient) -> dict[str, Any]:
        if client.key == "Down0000000000000000":
            raise ApiError("down")
        if client.key != KEY:
            raise AuthError("bad")
        return parse_retro_profile(profile())

    with (
        patch.object(RetroClient, "profile", check),
        patch("custom_components.game_ledger.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [RETRO]})
        assert result["step_id"] == RETRO
        assert result["description_placeholders"]["retro_key_url"] == "https://retroachievements.org/settings"
        for user, key, error in (
            ("bad name!", KEY, "retro_auth"),
            ("ledger_tester", "short", "retro_auth"),
            ("ledger_tester", "Wrong000000000000000", "retro_auth"),
            ("ledger_tester", "Down0000000000000000", "cannot_connect"),
        ):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], {CONF_RETRO_USER: user, CONF_RETRO_KEY: key}
            )
            assert result["errors"] == {"base": error}
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_RETRO_USER: " ledger_tester ", CONF_RETRO_KEY: KEY}
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY and result["data"] == RETRO_DATA

        # Reconfiguring keeps the key when it is left blank.
        entry = hass.config_entries.async_entries(DOMAIN)[0]
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [RETRO]})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {RETRO: "update"})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_RETRO_USER: "ledger_tester"})
        assert result["reason"] == "reconfigure_successful" and entry.data[CONF_RETRO_KEY] == KEY
        await hass.async_block_till_done()


def test_titles_without_a_last_play_keep_theirs(store):
    title = parse_retro_recent([recent_item(LastPlayed=None)])[0]
    assert store.apply_retro_titles([title]) == 1
    assert store.one("SELECT last_played, devices FROM games WHERE platform=?", RETRO) == {
        "last_played": None,
        "devices": '["Mega Drive / Genesis"]',
    }
