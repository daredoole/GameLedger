"""Shared fixtures: a real store, fake HTTP sessions and stub source clients."""

from __future__ import annotations

from collections.abc import Callable
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest

import custom_components

# The harness ships its own (empty) custom_components package; expose ours through it.
_OURS = str(Path(__file__).resolve().parents[1] / "custom_components")
if _OURS not in custom_components.__path__:
    custom_components.__path__.append(_OURS)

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
    return client


def stub_xbox() -> MagicMock:
    """An OpenXBL client with one title."""
    client = MagicMock()
    client.base = "https://xbl.io/api/v2"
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
    client.presence = AsyncMock(return_value=(None, None))
    client.achievements = AsyncMock(return_value=[])
    client.budget_left = MagicMock(return_value=100)
    return client


def stub_epic() -> MagicMock:
    """An Epic client with one game."""
    client = MagicMock()
    client.display_name = "Epic Person"
    client.library = AsyncMock(return_value={"Sugar": ("ns", "cat")})
    client.playtime = AsyncMock(return_value={"Sugar": 7200})
    client.catalog = AsyncMock(return_value=("Rocket League", ["https://e/c.jpg"], ["https://e/h.jpg"], True))
    return client
