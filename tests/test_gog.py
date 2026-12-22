"""GOG: sign-in, the profile's game stats, and what they become."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import urlparse

import aiohttp
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.game_ledger.api import ApiError, AuthError, GogClient, NeedsAction
from custom_components.game_ledger.const import (
    CONF_GOG_CODE,
    CONF_GOG_TOKEN,
    CONF_SOURCES,
    DOMAIN,
    GOG,
    GOG_CLIENT_ID,
    GOG_REDIRECT,
)
from custom_components.game_ledger.diagnostics import async_get_config_entry_diagnostics
from custom_components.game_ledger.parsers import parse_gog_stats, parse_gog_user

from .conftest import FakeResponse, FakeSession, setup
from .test_api import routes

CODE = "AbCdEf0123456789_-xyzQRS"
USER = {"userId": "4815", "username": "ledger_tester", "avatar": "https://images.gog.com/abc123", "isLoggedIn": True}


def stats_page(*items: dict[str, Any], pages: int = 1) -> dict[str, Any]:
    return {"page": 1, "pages": pages, "_embedded": {"items": list(items)}}


def item(game_id: str, title: str, minutes: Any = 90, achievements: Any = 4, last: Any = "2026-12-01T20:00:00+00:00"):
    return {
        "game": {"id": game_id, "title": title, "image": "//images.gog.com/hash" + game_id},
        "stats": {"4815": {"playtime": minutes, "achievements": achievements, "lastSession": last}},
    }


# ---- parsers ---------------------------------------------------------------------------------------


def test_the_account_is_parsed_defensively():
    assert parse_gog_user(USER) == {
        "user_id": "4815",
        "username": "ledger_tester",
        "avatar": "https://images.gog.com/abc123.jpg",
    }
    assert (
        parse_gog_user({**USER, "avatar": "https://images.gog.com/a.png"})["avatar"] == "https://images.gog.com/a.png"
    )
    assert parse_gog_user({**USER, "avatar": None})["avatar"] is None
    for bad in (None, [], {"userId": "1"}, {**USER, "username": "../../admin"}, {**USER, "userId": ""}):
        assert parse_gog_user(bad) is None


def test_profile_stats_are_parsed_defensively():
    titles, pages = parse_gog_stats(
        stats_page(
            item("1207658924", "<i>The Witcher</i>"),
            {  # another user's stats only: still the profile's game
                "game": {"id": 42, "title": "Owned", "image": "javascript:alert(1)"},
                "stats": {"999": {"playtime": 5}},
            },
            item("7", "Odd values", minutes=True, achievements="3", last="nope"),
            {"game": {"id": "../7", "title": "Bad id"}},
            {"game": "junk"},
            "junk",
            pages=3,
        ),
        "4815",
    )
    assert pages == 3
    assert titles == [
        {
            "game_id": "1207658924",
            "name": "The Witcher",
            "cover": ["https://images.gog.com/hash1207658924_glx_vertical_cover.jpg"],
            "hero": [],
            "devices": ["PC"],
            "last_played": int(datetime(2026, 12, 1, 20, tzinfo=UTC).timestamp()),
            "minutes": 90,
            "achievements": 4,
        },
        {
            "game_id": "42",
            "name": "Owned",
            "cover": [],
            "hero": [],
            "devices": ["PC"],
            "last_played": None,
            "minutes": 5,
            "achievements": None,
        },
        {
            "game_id": "7",
            "name": "Odd values",
            "cover": ["https://images.gog.com/hash7_glx_vertical_cover.jpg"],
            "hero": [],
            "devices": ["PC"],
            "last_played": None,
            "minutes": 0,
            "achievements": None,
        },
    ]
    assert parse_gog_stats({"_embedded": {"items": [{"game": {"id": "1", "title": None}, "stats": []}]}}, "x") == (
        [
            {
                "game_id": "1",
                "name": None,
                "cover": [],
                "hero": [],
                "devices": ["PC"],
                "last_played": None,
                "minutes": 0,
                "achievements": None,
            }
        ],
        1,
    )
    assert parse_gog_stats(None, "x") == ([], 0)
    assert parse_gog_stats({"_embedded": "junk", "pages": True}, "x") == ([], 1)


# ---- client ----------------------------------------------------------------------------------------


def grant(**extra: Any):
    def answer(kwargs: dict[str, Any]) -> dict[str, Any]:
        return {"access_token": "access", "expires_in": 3600, "refresh_token": "refresh-2", "user_id": "4815", **extra}

    return answer


async def test_sign_in_takes_the_address_and_rotates(clock):
    saved = AsyncMock()
    session = FakeSession(routes({"auth.gog.com/token": grant(), "userData.json": USER}))
    client = GogClient(session, None, saved)
    token = await client.sign_in(f"https://embed.gog.com/on_login_success?origin=client&code={CODE}&x=1 ")
    assert token == {
        "refresh_token": "refresh-2",
        "user_id": "4815",
        "username": "ledger_tester",
        "avatar": "https://images.gog.com/abc123.jpg",
    }
    assert client.username == "ledger_tester"
    saved.assert_awaited_once_with(token)
    params = session.calls[0][2]["params"]
    assert params["client_id"] == GOG_CLIENT_ID and params["code"] == CODE and params["redirect_uri"] == GOG_REDIRECT
    assert params["grant_type"] == "authorization_code" and params["client_secret"] == GogClient.SECRET
    assert session.calls[1][2]["headers"]["Authorization"] == "Bearer access"

    await client.ensure()  # still fresh
    assert len(session.calls) == 2
    clock.tick(7200)
    await client.ensure()
    assert session.calls[2][2]["params"]["grant_type"] == "refresh_token"
    assert session.calls[2][2]["params"]["refresh_token"] == "refresh-2"
    assert len(session.calls) == 3  # the username is known: no second account lookup

    raw = GogClient(FakeSession(routes({"auth.gog.com/token": grant(), "userData.json": USER})), None)
    assert (await raw.sign_in(CODE))["username"] == "ledger_tester"


async def test_sign_in_errors():
    client = GogClient(FakeSession(routes({})), None)
    for bad in ("", "short", "code=", "https://x/?code=bad code"):
        with pytest.raises(AuthError):
            await client.sign_in(bad)
    for answer, kind in (
        (FakeResponse(exc=aiohttp.ClientError()), ApiError),
        (FakeResponse(503, {}), ApiError),
        (FakeResponse(400, {"error": "invalid_grant"}), AuthError),
        (FakeResponse(200, {"access_token": "a"}), AuthError),
        (FakeResponse(200, ["not a dict"]), AuthError),
    ):
        client = GogClient(FakeSession(lambda *a, answer=answer: answer), None)
        with pytest.raises(kind):
            await client.sign_in(CODE)
    nobody = GogClient(FakeSession(routes({"auth.gog.com/token": grant(), "userData.json": {}})), None)
    with pytest.raises(ApiError, match="account"):
        await nobody.sign_in(CODE)
    with pytest.raises(AuthError, match="expired"):
        await GogClient(FakeSession(routes({})), {}).ensure()


def gog_client(table: dict[str, Any]) -> tuple[GogClient, FakeSession]:
    session = FakeSession(routes({"auth.gog.com/token": grant(), **table}))
    return GogClient(session, {"refresh_token": "r", "user_id": "4815", "username": "ledger_tester"}), session


async def test_games_follow_the_pages_and_stop():
    pages = iter([stats_page(item("1", "One"), pages=2), stats_page(item("2", "Two"), pages=2)])
    client, session = gog_client({"/games/stats": lambda kw: next(pages)})
    assert [t["game_id"] for t in await client.games()] == ["1", "2"]
    stats = [c for c in session.calls if "/games/stats" in c[1]]
    assert stats[0][1] == "https://www.gog.com/u/ledger_tester/games/stats"
    assert stats[1][2]["params"] == {"sort": "recent_playtime", "order": "desc", "page": "2"}

    endless, session = gog_client({"/games/stats": stats_page(pages=999)})
    assert await endless.games() == []
    assert sum("/games/stats" in c[1] for c in session.calls) == 40


async def test_get_errors():
    answers = iter([FakeResponse(401, None), FakeResponse(200, stats_page())])
    client, session = gog_client({"/games/stats": lambda kw: next(answers)})
    assert await client.games() == []
    assert sum(c[1] == GogClient.OAUTH for c in session.calls) == 2
    for answer, kind in (
        (FakeResponse(401, None), AuthError),
        (FakeResponse(403, None), NeedsAction),
        (FakeResponse(500, None), ApiError),
        (FakeResponse(exc=TimeoutError()), ApiError),
    ):
        client, _ = gog_client({"/games/stats": answer})
        with pytest.raises(kind):
            await client.games()


# ---- the integration -----------------------------------------------------------------------------

TOKEN = {"refresh_token": "r", "user_id": "4815", "username": "ledger_tester", "avatar": None}
GOG_DATA = {CONF_SOURCES: [GOG], CONF_GOG_TOKEN: TOKEN}


async def test_gog_games_become_entities(hass: HomeAssistant, deps):
    titles, _ = parse_gog_stats(stats_page(item("1", "The Witcher", minutes=600, achievements=12)), "4815")
    client = MagicMock(token=TOKEN, games=AsyncMock(return_value=titles))
    with patch("custom_components.game_ledger.GogClient", return_value=client) as made:
        entry = await setup(hass, data=GOG_DATA)
    assert made.call_args.args[1] == TOKEN
    ledger = entry.runtime_data.ledger
    assert ledger.jobs["gog"].status["ok"] is True
    assert hass.states.get("sensor.gog_lifetime_play_time").state == "10.0"
    assert hass.states.get("sensor.gog_achievements").state == "12"
    assert hass.states.get("binary_sensor.gog_playing") is None  # GOG has no live presence
    profile = entry.runtime_data.store.one("SELECT * FROM profile WHERE platform=?", GOG)
    assert profile["name"] == "ledger_tester"

    client.games.side_effect = NeedsAction("gog_private")
    await ledger.run_job(ledger.jobs["gog"])
    assert ir.async_get(hass).async_get_issue(DOMAIN, "gog_private")
    client.games.side_effect = None
    client.token = {**TOKEN, "username": None}
    await ledger.run_job(ledger.jobs["gog"])
    assert ir.async_get(hass).async_get_issue(DOMAIN, "gog_private") is None

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"][CONF_GOG_TOKEN] == "**REDACTED**"


@pytest.fixture
def loaded(hass: HomeAssistant) -> None:
    hass.config.components.update({"frontend", "panel_custom", "webhook"})


async def test_setup_and_reconfigure(hass: HomeAssistant, loaded):
    async def sign_in(client: GogClient, code: str) -> dict[str, Any]:
        if code != CODE:
            raise ApiError("down") if code == "down" else AuthError("bad")
        return TOKEN

    with (
        patch.object(GogClient, "sign_in", sign_in),
        patch("custom_components.game_ledger.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [GOG]})
        assert result["step_id"] == GOG
        assert urlparse(result["description_placeholders"]["gog_code_url"]).hostname == "auth.gog.com"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_GOG_CODE: "nope"})
        assert result["errors"] == {"base": "gog_code"}
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_GOG_CODE: "down"})
        assert result["errors"] == {"base": "cannot_connect"}
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_GOG_CODE: CODE})
        assert result["type"] is FlowResultType.CREATE_ENTRY and result["data"] == GOG_DATA

        entry = MockConfigEntry(domain=DOMAIN, unique_id="other", data=GOG_DATA)
        entry.add_to_hass(hass)
        result = await entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [GOG]})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {GOG: "update"})
        rotated = {**TOKEN, "refresh_token": "rotated"}
        hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_GOG_TOKEN: rotated})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})  # keep the sign-in
        assert result["reason"] == "reconfigure_successful"
        assert entry.data[CONF_GOG_TOKEN] == rotated
        await hass.async_block_till_done()
