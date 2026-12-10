"""Websocket commands the sidebar panel reads its data from."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
import voluptuous as vol

from .const import DOMAIN, SOURCES

if TYPE_CHECKING:
    from . import GameLedgerData

MAX_DAYS = 9200
GAME_ID = vol.All(str, vol.Length(min=1, max=128))
FRIEND_ID = vol.All(str, vol.Match(r"^\d{1,20}$"))


def _data(hass: HomeAssistant) -> GameLedgerData | None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


def _guard(
    handler: Any,
) -> Any:
    """Answer not_loaded when GameLedger is not set up; pass runtime data otherwise."""

    async def wrapper(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        data = _data(hass)
        if data is None:
            connection.send_error(msg["id"], "not_loaded", "GameLedger is not set up")
            return
        await handler(hass, connection, msg, data)

    return wrapper


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Register every command."""
    for command in (
        ws_summary,
        ws_games,
        ws_daily,
        ws_timeline,
        ws_recent,
        ws_sessions,
        ws_game,
        ws_details,
        ws_friends,
        ws_friend,
        ws_unlocks,
        ws_sync,
    ):
        websocket_api.async_register_command(hass, command)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/summary"})
@websocket_api.async_response
@_guard
async def ws_summary(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Profiles, live play, totals, estimates and sync status."""
    summary = await hass.async_add_executor_job(data.store.summary)
    ledger = data.ledger
    summary["configured"] = {source: getattr(ledger, source) is not None for source in SOURCES}
    summary["status"] = ledger.status
    connection.send_result(msg["id"], summary)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/games"})
@websocket_api.async_response
@_guard
async def ws_games(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Every game."""
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.games))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/daily",
        vol.Optional("days", default=365): vol.All(int, vol.Range(min=1, max=MAX_DAYS)),
    }
)
@websocket_api.async_response
@_guard
async def ws_daily(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Minutes per game per day, tracked and estimated."""
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.daily, msg["days"]))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/timeline"})
@websocket_api.async_response
@_guard
async def ws_timeline(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Achievement unlocks per day."""
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.timeline))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/recent",
        vol.Optional("limit", default=24): vol.All(int, vol.Range(min=1, max=200)),
    }
)
@websocket_api.async_response
@_guard
async def ws_recent(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Latest unlocks."""
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.recent, msg["limit"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/sessions",
        vol.Optional("days", default=365): vol.All(int, vol.Range(min=1, max=MAX_DAYS)),
    }
)
@websocket_api.async_response
@_guard
async def ws_sessions(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Play sessions with start and end times."""
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.sessions, msg["days"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/game",
        vol.Required("platform"): vol.In(SOURCES),
        vol.Required("game_id"): str,
    }
)
@websocket_api.async_response
@_guard
async def ws_game(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """One game with achievements, history and sessions."""
    detail = await hass.async_add_executor_job(data.store.game_detail, msg["platform"], msg["game_id"])
    if detail is None:
        connection.send_error(msg["id"], "not_found", "Unknown game")
        return
    connection.send_result(msg["id"], detail)


async def _known_game(hass: HomeAssistant, data: GameLedgerData, platform: str, game_id: str) -> bool:
    """Only ids the ledger already knows ever reach a network request."""
    row = await hass.async_add_executor_job(
        data.store.one, "SELECT 1 FROM games WHERE platform=? AND game_id=?", platform, game_id
    )
    return row is not None


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/details",
        vol.Required("platform"): vol.In(SOURCES),
        vol.Required("game_id"): GAME_ID,
    }
)
@websocket_api.async_response
@_guard
async def ws_details(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Store facts, screenshots and news for one game (fetched on first view, then cached)."""
    if not await _known_game(hass, data, msg["platform"], msg["game_id"]):
        connection.send_error(msg["id"], "not_found", "Unknown game")
        return
    connection.send_result(msg["id"], await data.ledger.details(msg["platform"], msg["game_id"]))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/friends"})
@websocket_api.async_response
@_guard
async def ws_friends(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Every friend with status, library size and games in common."""
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.friends))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/friend",
        vol.Required("platform"): vol.In(SOURCES),
        vol.Required("friend_id"): FRIEND_ID,
    }
)
@websocket_api.async_response
@_guard
async def ws_friend(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """One friend compared with you."""
    detail = await hass.async_add_executor_job(data.store.friend_detail, msg["platform"], msg["friend_id"])
    if detail is None:
        connection.send_error(msg["id"], "not_found", "Unknown friend")
        return
    connection.send_result(msg["id"], detail)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/unlocks",
        vol.Required("platform"): vol.In(SOURCES),
        vol.Required("game_id"): GAME_ID,
        vol.Required("friend_id"): FRIEND_ID,
    }
)
@websocket_api.async_response
@_guard
async def ws_unlocks(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """A friend's achievements for a game, to compare with yours."""
    platform, game_id, friend_id = msg["platform"], msg["game_id"], msg["friend_id"]
    friend = await hass.async_add_executor_job(
        data.store.one, "SELECT 1 FROM friends WHERE platform=? AND friend_id=?", platform, friend_id
    )
    if friend is None or not await _known_game(hass, data, platform, game_id):
        connection.send_error(msg["id"], "not_found", "Unknown game or friend")
        return
    connection.send_result(msg["id"], {"unlocks": await data.ledger.unlocks(platform, game_id, friend_id)})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/sync"})
@websocket_api.async_response
@_guard
async def ws_sync(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Sync every source now."""
    data.ledger.request_sync()
    connection.send_result(msg["id"], {"ok": True})
