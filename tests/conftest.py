"""Shared fixtures: a real store, fake HTTP sessions and stub source clients."""

from __future__ import annotations

from collections.abc import Callable
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

from homeassistant.components import frontend
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

import custom_components

# The harness ships its own (empty) custom_components package; expose ours through it.
_OURS = str(Path(__file__).resolve().parents[1] / "custom_components")
if _OURS not in custom_components.__path__:
    custom_components.__path__.append(_OURS)

from custom_components.game_ledger.const import (  # noqa: E402
    CONF_EPIC_TOKEN,
    CONF_IDLE_MINUTES,
    CONF_SHOW_PANEL,
    CONF_SOURCES,
    CONF_STEAM_API_KEY,
    CONF_STEAM_ID,
    CONF_XBOX_API_KEY,
    DOMAIN,
    EPIC,
    STEAM,
    XBOX,
)
from custom_components.game_ledger.store import Store  # noqa: E402

NOW = "2026-12-09 17:00:00+00:00"  # noon in New York
TZ = ZoneInfo("America/New_York")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components in every test."""
    return


@pytest.fixture
def clock(freezer):
    """Frozen wall clock at NOW."""
    freezer.move_to(NOW)
    return freezer


@pytest.fixture
def store(tmp_path, clock):
    """An empty store in New York time."""
    db = Store(tmp_path / "ledger.db", TZ)
    yield db
    db.close()


class FakeResponse:
    """Enough of aiohttp's response for the clients."""

    def __init__(
        self,
        status: int = 200,
        body: Any = None,
        *,
        text: str | None = None,
        headers: dict[str, str] | None = None,
        exc: BaseException | None = None,
    ) -> None:
        self.status, self.body, self._text, self.headers, self.exc = status, body, text, headers or {}, exc

    async def __aenter__(self) -> FakeResponse:
        if self.exc:
            raise self.exc
        return self

    async def __aexit__(self, *args: Any) -> bool:
        return False

    async def text(self) -> str:
        return self._text if self._text is not None else json.dumps(self.body)

    async def json(self, content_type: str | None = None) -> Any:
        if self._text is not None:
            return json.loads(self._text)
        return self.body


class FakeSession:
    """Routes each request to a handler(method, url, kwargs) -> FakeResponse."""

    def __init__(self, handler: Callable[[str, str, dict[str, Any]], FakeResponse]) -> None:
        self.handler = handler
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append((method, url, kwargs))
        return self.handler(method, url, kwargs)

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        return self.request("POST", url, **kwargs)


@pytest.fixture
def session_factory():
    """Build a FakeSession from a handler."""
    return FakeSession


def stub_steam() -> MagicMock:
    """A Steam client whose calls succeed with one owned game."""
    client = MagicMock()
    client.player = AsyncMock(return_value={"personaname": "Darr", "avatarfull": "https://a/s.jpg", "personastate": 1})
    client.owned = AsyncMock(
        return_value=[{"game_id": "10", "name": "Counter-Strike", "minutes": 600, "recent": 30, "last_played": None}]
    )
    client.assets = AsyncMock(return_value={"10": {"header": "https://cdn/10.jpg"}})
    client.replay = AsyncMock(return_value=None)
    client.achievements = AsyncMock(return_value=[])
    client.friends = AsyncMock(return_value=[friend("111", "Pal", game_id="10", game_name="Counter-Strike")])
    client.owned_by = AsyncMock(
        return_value=[{"game_id": "10", "name": "Counter-Strike", "minutes": 900, "recent": 0, "last_played": 1}]
    )
    client.unlocks = AsyncMock(return_value={"WIN": 1796800000})
    client.details = AsyncMock(return_value={"description": "Shoot", "screenshots": []})
    client.news = AsyncMock(return_value=[{"id": "1", "title": "Update", "patch": True}])
    return client


def friend(friend_id: str, name: str, **extra: Any) -> dict[str, Any]:
    """A friend as the parsers produce it."""
    return {
        "friend_id": friend_id,
        "name": name,
        "avatar_url": f"https://a/{friend_id}.jpg",
        "online": 1,
        "status": "Online",
        "game_id": None,
        "game_name": None,
        "last_seen": None,
        "since": 1500000000,
        "score": None,
        "private": 0,
        **extra,
    }


def stub_xbox() -> MagicMock:
    """An OpenXBL client with one title."""
    client = MagicMock()
    client.base = "https://xbl.io/api/v2"
    client.friend_batch = 3
    client.account = AsyncMock(
        return_value={"xuid": "2535", "name": "Gamer", "avatar": "https://a/x.png", "score": 12000}
    )
    client.titles = AsyncMock(
        return_value=[
            {
                "game_id": "1234",
                "name": "Forza",
                "devices": ["XboxSeries"],
                "last_played": None,
                "ach_unlocked": 1,
                "ach_total": 2,
                "score_unlocked": 10,
                "score_total": 20,
                "cover": ["https://x/c.jpg"],
                "hero": [],
            }
        ]
    )
    client.minutes = AsyncMock(return_value={"1234": 90})
    client.presence = AsyncMock(return_value=(None, None, None))
    client.achievements = AsyncMock(return_value=[])
    client.budget_left = MagicMock(return_value=100)
    client.friends = AsyncMock(return_value=[friend("2600", "XPal", score=5000)])
    client.titles_of = AsyncMock(return_value=[])
    client.unlocks = AsyncMock(return_value={})
    client.details = AsyncMock(return_value=None)
    return client


def stub_epic() -> MagicMock:
    """An Epic client with one game."""
    client = MagicMock()
    client.display_name = "Epic Person"
    client.library = AsyncMock(return_value={"Sugar": ("ns", "cat")})
    client.playtime = AsyncMock(return_value={"Sugar": 7200})
    client.catalog = AsyncMock(return_value=("Rocket League", ["https://e/c.jpg"], ["https://e/h.jpg"], True))
    client.details = AsyncMock(return_value={"description": "Cars", "screenshots": []})
    return client


PSN_TITLE = {
    "game_id": "PPSA00001",
    "name": "Astro Trail",
    "cover": ["https://image.api.playstation.com/cover.png"],
    "hero": ["https://image.api.playstation.com/hero.png"],
    "minutes": 600,
    "last_played": 1_700_000_000,
    "first_played": 1_690_000_000,
    "devices": ["PS5"],
}
PSN_TROPHIES = [
    {
        "id": "0",
        "name": "Lift Off",
        "description": "Launch",
        "icon": None,
        "unlocked": True,
        "unlocked_at": 1_700_000_000,
        "rarity": 80.0,
        "score": 15,
        "tier": "bronze",
    },
    {
        "id": "1",
        "name": "Star Map",
        "description": "All of it",
        "icon": None,
        "unlocked": False,
        "unlocked_at": None,
        "rarity": 2.5,
        "score": 300,
        "tier": "platinum",
    },
]


def stub_psn() -> MagicMock:
    """A PlayStation client with one game, two trophies and one friend."""
    client = MagicMock()
    client.token = {"refresh_token": "r", "refresh_until": 9999999999, "account_id": "1234"}
    client.account_id = "1234"
    client.budget_left = MagicMock(return_value=200)
    client.profile = AsyncMock(return_value={"name": "StarPilot", "avatar": "https://p.test/a.png", "level": 12})
    client.titles = AsyncMock(return_value=[dict(PSN_TITLE)])
    client.presence = AsyncMock(return_value=("PPSA00001", "Astro Trail", True, None))
    client.trophy_sets = AsyncMock(return_value={"PPSA00001": ("NPWR00001_00", "trophy2")})
    client.trophies = AsyncMock(return_value=[dict(t) for t in PSN_TROPHIES])
    client.friends = AsyncMock(return_value=[friend("5555", "Comet", game_id="PPSA00001", game_name="Astro Trail")])
    client.unlocks = AsyncMock(return_value={"0": 1_700_000_100, "1": 0})
    client.details = AsyncMock(return_value={"description": "Fly", "screenshots": []})
    return client


# ---- integration setup ---------------------------------------------------------------

TOKEN = {"refresh_token": "r", "refresh_until": 9999999999, "account_id": "acct", "display_name": "Epic Person"}
DATA = {
    CONF_SOURCES: [STEAM, XBOX, EPIC],
    CONF_STEAM_API_KEY: "steam-key",
    CONF_STEAM_ID: "76561198000000001",
    CONF_XBOX_API_KEY: "xbox-key",
    CONF_EPIC_TOKEN: TOKEN,
}


@pytest.fixture
async def deps(hass: HomeAssistant, tmp_path: Path) -> None:
    """Real http and websocket_api; frontend and panel_custom marked loaded (no frontend build in tests)."""
    hass.config.config_dir = str(tmp_path)
    hass.config.components.update({"frontend", "panel_custom", "webhook"})
    hass.data[frontend.DATA_EXTRA_MODULE_URL] = frontend.UrlManager(lambda *_: None, [])
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "websocket_api", {})


@pytest.fixture
def clients():
    """Stub source clients handed to the integration."""
    ns = SimpleNamespace(
        steam=stub_steam(), xbox=stub_xbox(), epic=stub_epic(), psn=stub_psn(), on_token=None, on_psn_token=None
    )

    def make_epic(session, token, on_token):
        ns.on_token = on_token
        ns.epic.token = token
        return ns.epic

    def make_psn(session, token, on_token):
        ns.on_psn_token = on_token
        ns.psn.token = token
        return ns.psn

    with (
        patch("custom_components.game_ledger.SteamClient", return_value=ns.steam),
        patch("custom_components.game_ledger.XboxClient", return_value=ns.xbox),
        patch("custom_components.game_ledger.EpicClient", side_effect=make_epic),
        patch("custom_components.game_ledger.PsnClient", side_effect=make_psn),
    ):
        yield ns


async def setup(
    hass: HomeAssistant, data=None, options=None, title: str = "GameLedger", unique_id: str = DOMAIN
) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=title,
        unique_id=unique_id,
        data=data or DATA,
        options={CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10} if options is None else options,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry
