"""Websocket commands the sidebar panel reads its data from."""

from __future__ import annotations

import base64
import binascii
from datetime import date
from functools import partial
import re
from typing import TYPE_CHECKING, Any

from homeassistant.components import websocket_api
from homeassistant.components.frontend.storage import async_user_store
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .access import may_change_notes
from .config_flow import clean_options, current_options
from .const import (
    CONF_CHORE_MINUTES,
    CONF_CHORES,
    CONF_DEVICES,
    CONF_IDLE_MINUTES,
    CONF_PERSON,
    CONF_PLAYNITE_WEBHOOK,
    CONF_SHOW_PANEL,
    CONF_SOURCES,
    CONF_TRACK_FRIENDS,
    CONF_WEEKLY_REPORT,
    CONF_WORKDAY,
    DOMAIN,
    EPIC,
    NOTES_MAX,
    PC,
    PRICE_MAX,
    SOURCES,
    STATUSES,
    STEAM,
)
from .importers import (
    GAME_ACTIVITY,
    IMPORT_MAX_BYTES,
    MAX_SESSION,
    MIN_SESSION,
    STEAM_LOG,
    game_activity_sessions,
    parse_steam_process_log,
)
from .statistics import async_update_statistics

if TYPE_CHECKING:
    from . import GameLedgerData

MAX_DAYS = 9200
GAME_ID = vol.All(str, vol.Length(min=1, max=128))
FRIEND_ID = vol.All(str, vol.Match(r"^\d{1,20}$"))


ENTRY: dict[Any, Any] = {vol.Optional("entry_id"): vol.All(str, vol.Length(min=1, max=64))}

AVATAR_MAX = 200_000  # characters of an uploaded picture; the page sends it resized to 256 px
_AVATAR = re.compile(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/]+={0,2})")
_MAGIC = {"png": (b"\x89PNG\r\n\x1a\n",), "jpeg": (b"\xff\xd8\xff",), "webp": (b"RIFF",)}


def avatar_image(value: Any) -> str:
    """An uploaded picture: a PNG, JPEG or WebP data URL whose bytes are that kind of image (never SVG)."""
    match = _AVATAR.fullmatch(value) if isinstance(value, str) and len(value) <= AVATAR_MAX else None
    if not match:
        raise vol.Invalid("expected a PNG, JPEG or WebP picture of at most 200 kB")
    try:
        raw = base64.b64decode(match[2], validate=True)
    except binascii.Error as err:
        raise vol.Invalid("the picture is not valid base64") from err
    kind = match[1]
    if not raw.startswith(_MAGIC[kind]) or (kind == "webp" and raw[8:12] != b"WEBP"):
        raise vol.Invalid("the picture is not the kind of image it says it is")
    return str(value)


def _data(hass: HomeAssistant, entry_id: str | None = None) -> GameLedgerData | None:
    """One player's runtime data: the given entry, or the first player's."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if entry_id is not None:
        entries = [e for e in entries if e.entry_id == entry_id]
    return entries[0].runtime_data if entries else None


def _players(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Every loaded player, with their linked person's picture and user for the panel's switcher."""
    players = []
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        person = hass.states.get(entry.options.get(CONF_PERSON) or "")
        attrs = person.attributes if person else {}
        players.append(
            {
                "entry_id": entry.entry_id,
                "name": entry.title,
                "picture": attrs.get("entity_picture"),
                "user_id": attrs.get("user_id"),
            }
        )
    return players


def _guard(
    handler: Any,
) -> Any:
    """Answer not_loaded when GameLedger is not set up; pass runtime data otherwise."""

    async def wrapper(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        data = _data(hass, msg.get("entry_id"))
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
        ws_save_preferences,
        ws_games,
        ws_daily,
        ws_adjustments,
        ws_timeline,
        ws_recent,
        ws_sessions,
        ws_session_preview,
        ws_correct_session,
        ws_game,
        ws_details,
        ws_friends,
        ws_friend,
        ws_unlocks,
        ws_backgrounds,
        ws_set_notes,
        ws_search,
        ws_import_days,
        ws_import_steam_log,
        ws_import_game_activity,
        ws_sync,
        ws_wrapped,
        ws_replay_exclusion,
        ws_request_time,
        ws_set_avatar,
        ws_options,
        ws_set_options,
        ws_export,
        ws_import_history,
    ):
        websocket_api.async_register_command(hass, command)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_preferences",
        **ENTRY,
        vol.Required("expected"): vol.All(int, vol.Range(min=0, max=2**53 - 1)),
        vol.Required("value"): vol.Schema(
            {vol.Required("version"): vol.All(int, vol.Range(min=1, max=2**53 - 1)), vol.Required("lists"): list},
            extra=vol.ALLOW_EXTRA,
        ),
    }
)
@websocket_api.async_response
@_guard
async def ws_save_preferences(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Save only against the viewer's last confirmed revision for this player."""
    store = await async_user_store(hass, connection.user.id)
    key = f"game_ledger_library_{data.ledger.entry.entry_id}"
    current = store.data.get(key)
    version = current.get("version", 0) if isinstance(current, dict) else 0
    if msg["expected"] != version:
        connection.send_result(msg["id"], {"conflict": current})
        return
    if msg["value"]["version"] <= version:
        connection.send_error(msg["id"], "invalid_version", "A new revision is required")
        return
    # UserStore assigns the new value before its first await. No other
    # panel can pass the same revision check while the file is being saved.
    await store.async_set_item(key, msg["value"])
    connection.send_result(msg["id"], {})


def _can_correct(hass: HomeAssistant, data: GameLedgerData, user: Any) -> bool:
    """History edits require explicit ownership even when a player is unlinked."""
    person = hass.states.get(data.ledger.entry.options.get(CONF_PERSON) or "")
    return bool(user.is_admin or (person and person.attributes.get("user_id") == user.id))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/summary", **ENTRY})
@websocket_api.async_response
@_guard
async def ws_summary(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Profiles, live play, totals, estimates and sync status."""
    summary = await hass.async_add_executor_job(data.store.summary)
    ledger = data.ledger
    configured = ledger.entry.data.get(CONF_SOURCES, [])
    summary["configured"] = {source: source in configured for source in SOURCES}
    summary["playnite"] = bool(ledger.entry.data.get(CONF_PLAYNITE_WEBHOOK))
    summary["status"] = ledger.status
    summary["players"] = _players(hass)
    summary["player"] = data.ledger.entry.entry_id
    summary["can_correct"] = _can_correct(hass, data, connection.user)
    connection.send_result(msg["id"], summary)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/wrapped",
        **ENTRY,
        vol.Required("year"): vol.All(int, vol.Range(min=2000, max=2100)),
    }
)
@websocket_api.async_response
@_guard
async def ws_wrapped(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """A year in review; years after this one have nothing to show."""
    if msg["year"] > dt_util.now().year:
        connection.send_error(msg["id"], "not_found", "That year has not started")
        return
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.year_review, msg["year"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/replay_exclusion",
        **ENTRY,
        vol.Required("game_id"): vol.All(str, vol.Match(r"^[0-9]{1,10}$")),
        vol.Required("month"): vol.All(str, vol.Match(r"^20[0-9]{2}-(0[1-9]|1[0-2])$")),
        vol.Required("seconds"): vol.All(int, vol.Range(min=1, max=31 * 86400)),
        vol.Required("exclude"): bool,
    }
)
@websocket_api.async_response
@_guard
async def ws_replay_exclusion(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Restrict per-month Wrapped corrections to the player or an administrator."""
    if not _can_correct(hass, data, connection.user):
        connection.send_error(msg["id"], "unauthorized", "Only the linked player or an admin can edit Wrapped")
        return
    changed = await hass.async_add_executor_job(
        data.store.set_replay_exclusion, msg["game_id"], msg["month"], msg["seconds"], msg["exclude"]
    )
    if not changed:
        connection.send_error(msg["id"], "conflict", "Replay credit changed")
        return
    connection.send_result(msg["id"], {})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/request_time",
        **ENTRY,
        vol.Required("minutes"): vol.All(int, vol.Range(min=5, max=240)),
    }
)
@websocket_api.async_response
@_guard
async def ws_request_time(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Ask a parent for more time today; the answer comes through the screen-time status."""
    request = await data.ledger.request_time(msg["minutes"])
    await data.coordinator.async_refresh()
    connection.send_result(msg["id"], request)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/games", **ENTRY})
@websocket_api.async_response
@_guard
async def ws_games(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Every game."""
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.games))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/daily",
        **ENTRY,
        vol.Optional("days", default=365): vol.All(int, vol.Range(min=1, max=MAX_DAYS)),
    }
)
@websocket_api.async_response
@_guard
async def ws_daily(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Minutes per game per day, tracked and estimated."""
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.daily, msg["days"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/adjustments",
        **ENTRY,
        vol.Required("days"): vol.All(int, vol.Range(min=1, max=MAX_DAYS)),
    }
)
@websocket_api.async_response
@_guard
async def ws_adjustments(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Explain time omitted from the player's daily report."""
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.adjustments, msg["days"]))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/timeline", **ENTRY})
@websocket_api.async_response
@_guard
async def ws_timeline(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Achievement unlocks per day."""
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.timeline))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/recent",
        **ENTRY,
        vol.Optional("limit", default=24): vol.All(int, vol.Range(min=1, max=200)),
        vol.Optional("offset", default=0): vol.All(int, vol.Range(min=0, max=2147483647)),
        vol.Optional("start", default=0): vol.All(int, vol.Range(min=0, max=253402300799)),
        vol.Optional("end", default=253402300799): vol.All(int, vol.Range(min=0, max=253402300799)),
        vol.Optional("platform", default=""): vol.All(str, vol.Length(max=40)),
        vol.Optional("query", default=""): vol.All(str, vol.Length(max=100)),
    }
)
@websocket_api.async_response
@_guard
async def ws_recent(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Latest unlocks."""
    connection.send_result(
        msg["id"],
        await hass.async_add_executor_job(
            data.store.recent, msg["limit"], msg["offset"], msg["start"], msg["end"], msg["platform"], msg["query"]
        ),
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/sessions",
        **ENTRY,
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
        vol.Required("type"): f"{DOMAIN}/correct_session",
        **ENTRY,
        vol.Required("revision"): vol.All(int, vol.Range(min=0, max=2**53 - 1)),
        vol.Required("remove"): vol.All(int, vol.Range(min=0, max=2880)),
        vol.Required("session_id"): vol.All(int, vol.Range(min=1, max=2**53 - 1)),
        vol.Required("platform"): vol.In(SOURCES),
        vol.Required("game_id"): str,
        vol.Required("start"): vol.All(int, vol.Range(min=1, max=253402300799)),
        vol.Required("end"): vol.All(int, vol.Range(min=1, max=253402300799)),
    }
)
@websocket_api.async_response
@_guard
async def ws_correct_session(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Only a linked player or administrator can change a completed session."""
    if not _can_correct(hass, data, connection.user):
        connection.send_error(msg["id"], "unauthorized", "Only the linked player or an admin can correct sessions")
        return
    result = await hass.async_add_executor_job(
        data.store.correct_session,
        msg["session_id"],
        msg["platform"],
        msg["game_id"],
        msg["start"],
        msg["end"],
        msg["revision"],
        msg["remove"],
    )
    if result is None:
        connection.send_error(msg["id"], "conflict", "Session changed or correction is invalid")
        return
    await data.coordinator.async_request_refresh()
    await async_update_statistics(hass, data.ledger.entry, data.store, full=True)
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/session_preview",
        **ENTRY,
        vol.Required("session_id"): vol.All(int, vol.Range(min=1, max=2**53 - 1)),
        vol.Required("platform"): vol.In(SOURCES),
        vol.Required("game_id"): str,
        vol.Required("start"): vol.All(int, vol.Range(min=1, max=253402300799)),
        vol.Required("end"): vol.All(int, vol.Range(min=1, max=253402300799)),
    }
)
@websocket_api.async_response
@_guard
async def ws_session_preview(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Return the evidence for a proposed trim, scoped to an unchanged closed session."""
    days = await hass.async_add_executor_job(
        data.store.session_preview, msg["session_id"], msg["platform"], msg["game_id"], msg["start"], msg["end"]
    )
    if days is None:
        connection.send_error(msg["id"], "not_found", "Closed session not found")
        return
    connection.send_result(msg["id"], days)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/game",
        **ENTRY,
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
        **ENTRY,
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


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/friends", **ENTRY})
@websocket_api.async_response
@_guard
async def ws_friends(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Every friend with status, library size and games in common."""
    connection.send_result(msg["id"], await hass.async_add_executor_job(data.store.friends))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/friend",
        **ENTRY,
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
        **ENTRY,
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


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/backgrounds",
        **ENTRY,
        vol.Required("source"): vol.In(("steam", "wallhaven")),
        vol.Optional("query", default=""): vol.All(str, vol.Length(max=100)),
        vol.Optional("page", default=1): vol.All(int, vol.Range(min=1, max=50)),
    }
)
@websocket_api.async_response
@_guard
async def ws_backgrounds(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Backgrounds for the look settings: Steam's (equipped and Points Shop) or a wallpaper search."""
    if msg["source"] == "wallhaven" and not msg["query"].strip():
        connection.send_error(msg["id"], "invalid_format", "Enter something to search for")
        return
    connection.send_result(msg["id"], await data.ledger.backgrounds(msg["source"], msg["query"], msg["page"]))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_notes",
        vol.Optional("status_only", default=False): bool,
        **ENTRY,
        vol.Required("platform"): vol.In(SOURCES),
        vol.Required("game_id"): GAME_ID,
        vol.Optional("status"): vol.Any(None, vol.In(STATUSES)),
        vol.Optional("rating"): vol.Any(None, vol.All(int, vol.Range(min=1, max=5))),
        vol.Optional("notes", default=""): vol.All(str, vol.Length(max=NOTES_MAX)),
        vol.Optional("price"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=PRICE_MAX))),
        vol.Optional("currency"): vol.Any(None, vol.All(str, vol.Match(r"^[A-Z]{3}\Z"))),
    }
)
@websocket_api.async_response
@_guard
async def ws_set_notes(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Save the player's status, rating, notes and price paid for one of their games."""
    if not await may_change_notes(hass, data.ledger.entry, connection.user.id):
        connection.send_error(msg["id"], "unauthorized", "Only this player or an admin can change their notes")
        return
    if not await _known_game(hass, data, msg["platform"], msg["game_id"]):
        connection.send_error(msg["id"], "not_found", "Unknown game")
        return
    if msg["status_only"]:
        saved = await hass.async_add_executor_job(
            partial(data.store.update_notes, msg["platform"], msg["game_id"], status=msg.get("status"))
        )
    else:
        saved = await hass.async_add_executor_job(
            data.store.set_notes,
            msg["platform"],
            msg["game_id"],
            msg.get("status"),
            msg.get("rating"),
            msg["notes"].strip(),
            msg.get("price"),
            msg.get("currency"),
        )
    await data.coordinator.async_request_refresh()  # the backlog list follows
    connection.send_result(msg["id"], {"notes": saved})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/search",
        **ENTRY,
        vol.Required("query"): vol.All(str, vol.Strip, vol.Length(min=2, max=100)),
    }
)
@websocket_api.async_response
@_guard
async def ws_search(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Achievements matching a search, for the panel's search everywhere (games and friends are already loaded)."""
    found = await hass.async_add_executor_job(data.store.search_achievements, msg["query"])
    connection.send_result(msg["id"], {"achievements": found})


def _day_rows(rows: list[list[Any]]) -> list[list[Any]]:
    seen = set()
    for platform, game_id, day, _ in rows:
        key = (platform, game_id, day)
        if (
            day != date.fromisoformat(day).isoformat()
            or day < "2003-09-12"
            or day >= dt_util.now().date().isoformat()
            or key in seen
        ):
            raise vol.Invalid("Expected unique past game-days")
        seen.add(key)
    return rows


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/import_days",
        vol.Optional("limit_steam", default=False): bool,
        **ENTRY,
        vol.Optional("expected_preview"): vol.All(str, vol.Match(r"^[0-9a-f]{64}\Z")),
        vol.Required("rows"): vol.All(
            list,
            vol.Length(min=1, max=5000),
            [
                vol.All(
                    list,
                    vol.ExactSequence(
                        [vol.In((STEAM, EPIC)), GAME_ID, str, vol.All(int, vol.Range(min=60, max=86400))]
                    ),
                )
            ],
            _day_rows,
        ),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_guard
async def ws_import_days(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Review measured PC days first, then save only the reviewed gaps."""
    platforms = {p for p in (STEAM, EPIC) if getattr(data.ledger, p) is not None}
    result = await hass.async_add_executor_job(
        partial(
            data.store.import_days,
            msg["rows"],
            data.ledger.entry.entry_id,
            platforms,
            msg.get("expected_preview"),
            limit_steam=msg["limit_steam"],
        )
    )
    if "expected_preview" in msg and result.get("added"):
        await data.coordinator.async_request_refresh()
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/import_steam_log",
        vol.Optional("expected_preview"): vol.All(str, vol.Match(r"^[0-9a-f]{64}\Z")),
        vol.Optional("preview", default=False): bool,
        **ENTRY,
        vol.Required("text"): vol.All(str, vol.Length(max=IMPORT_MAX_BYTES)),
        vol.Required("time_zone"): cv.time_zone,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_guard
async def ws_import_steam_log(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Add the sessions in a Steam client's gameprocess_log.txt (read in the computer's time zone)."""
    if data.ledger.steam is None:
        connection.send_error(msg["id"], "not_configured", "Steam is not set up for this player")
        return
    tz = dt_util.get_time_zone(msg["time_zone"]) or dt_util.get_default_time_zone()
    sessions = await hass.async_add_executor_job(parse_steam_process_log, msg["text"], tz)
    await _import_sessions(hass, connection, msg, data, STEAM, sessions, STEAM_LOG)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/import_game_activity",
        vol.Optional("expected_preview"): vol.All(str, vol.Match(r"^[0-9a-f]{64}\Z")),
        vol.Optional("preview", default=False): bool,
        **ENTRY,
        vol.Required("rows"): vol.All(
            list,
            vol.Length(min=1, max=5000),
            [
                vol.ExactSequence(
                    [
                        vol.All(str, vol.Match(r"(?i)^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z")),
                        vol.All(
                            str,
                            vol.Length(max=40),
                            vol.Match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)\Z"),
                        ),
                        vol.All(int, vol.Range(min=MIN_SESSION, max=MAX_SESSION)),
                    ]
                )
            ],
        ),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_guard
async def ws_import_game_activity(
    hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData
) -> None:
    """Import only session fields, without receiving hardware logs or Playnite paths."""
    if not data.ledger.entry.data.get(CONF_PLAYNITE_WEBHOOK):
        connection.send_error(msg["id"], "not_configured", "Playnite is not set up for this player")
        return
    rows = msg["rows"]
    sessions = await hass.async_add_executor_job(game_activity_sessions, rows, int(dt_util.utcnow().timestamp()))
    if len(sessions) != len(rows):
        connection.send_error(msg["id"], "invalid_session", "Invalid or unfinished GameActivity session")
        return
    await _import_sessions(hass, connection, msg, data, PC, sessions, GAME_ACTIVITY)


async def _import_sessions(
    hass: HomeAssistant,
    connection: Any,
    msg: dict[str, Any],
    data: GameLedgerData,
    platform: str,
    sessions: list[tuple[str, int, int]],
    source: str,
) -> None:
    result = await hass.async_add_executor_job(
        data.store.import_sessions,
        platform,
        sessions,
        source,
        msg["preview"],
        msg.get("expected_preview"),
        data.ledger.entry.entry_id,
    )
    if result.get("conflict"):
        connection.send_result(msg["id"], result)
        return
    result["found"] = len(sessions)
    if result["added"] and not msg["preview"]:
        await data.coordinator.async_request_refresh()
        await async_update_statistics(hass, data.ledger.entry, data.store, full=True)
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/sync", **ENTRY})
@websocket_api.async_response
@_guard
async def ws_sync(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Sync every source now."""
    data.ledger.request_sync()
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_avatar",
        **ENTRY,
        vol.Required("platform"): vol.In(SOURCES),
        vol.Exclusive("use", "picture"): vol.In(SOURCES),
        vol.Exclusive("image", "picture"): avatar_image,
    }
)
@websocket_api.async_response
@_guard
async def ws_set_avatar(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Choose an account's picture: another account's, an uploaded one, or (neither given) its own."""
    if not await may_change_notes(hass, data.ledger.entry, connection.user.id):
        connection.send_error(msg["id"], "unauthorized", "Only this player or an admin can change their pictures")
        return
    profiles = await hass.async_add_executor_job(
        data.store.set_avatar, msg["platform"], msg.get("use"), msg.get("image")
    )
    await data.coordinator.async_request_refresh()  # the cards follow
    connection.send_result(msg["id"], {"profiles": profiles})


def _entity(*domains: str) -> Any:
    """An entity id in one of these domains, or nothing."""
    return vol.Any(None, vol.All(cv.entity_id, cv.entity_domain(list(domains))))


DEVICE_DOMAINS = ("binary_sensor", "switch", "input_boolean", "media_player")
OPTIONS: dict[Any, Any] = {
    vol.Required(CONF_SHOW_PANEL): bool,
    vol.Required(CONF_IDLE_MINUTES): vol.All(int, vol.Range(min=5, max=60)),
    vol.Required(CONF_TRACK_FRIENDS): bool,
    vol.Required(CONF_WEEKLY_REPORT): bool,
    vol.Optional(CONF_PERSON): _entity("person"),
    vol.Optional(CONF_WORKDAY): _entity("binary_sensor"),
    vol.Optional(CONF_CHORES): _entity("todo"),
    vol.Required(CONF_CHORE_MINUTES): vol.All(int, vol.Range(min=5, max=120)),
    vol.Optional(CONF_DEVICES, default=list): vol.All(
        [vol.All(cv.entity_id, cv.entity_domain(list(DEVICE_DOMAINS)))], vol.Length(max=20)
    ),
}


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/options", **ENTRY})
@websocket_api.require_admin
@websocket_api.async_response
@_guard
async def ws_options(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """The player's options, as the options form shows them."""
    connection.send_result(msg["id"], {"options": current_options(data.ledger.entry.options)})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/set_options", **ENTRY, **OPTIONS})
@websocket_api.require_admin
@websocket_api.async_response
@_guard
async def ws_set_options(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Save the player's options, as the options form does; GameLedger reloads to use them."""
    options = clean_options(msg)
    entry = data.ledger.entry
    hass.config_entries.async_update_entry(entry, options=options)
    connection.send_result(msg["id"], {"options": current_options(entry.options)})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/export", **ENTRY})
@websocket_api.async_response
@_guard
async def ws_export(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """The player's whole history, for this player or an admin to download."""
    if not await may_change_notes(hass, data.ledger.entry, connection.user.id):
        connection.send_error(msg["id"], "unauthorized", "Only this player or an admin can export their history")
        return
    export = await hass.async_add_executor_job(data.store.export)
    export["player"] = data.ledger.entry.title
    connection.send_result(msg["id"], export)


# One part of a GameLedger export, as the Settings page sends it (several parts keep each message small).
# Every field is checked; anything else in a row is dropped.
EPOCH = vol.Any(None, vol.All(int, vol.Range(min=0, max=4_102_444_800)))
COUNT = vol.Any(None, vol.All(int, vol.Range(min=0, max=1_000_000)))
TEXT = vol.Any(None, vol.All(str, vol.Length(max=1000)))
ROW_KEY: dict[Any, Any] = {vol.Required("platform"): vol.In(SOURCES), vol.Required("game_id"): GAME_ID}
IMPORT_ROWS = 20_000  # rows per part


def _rows(fields: dict[Any, Any]) -> Any:
    return vol.All([vol.Schema({**ROW_KEY, **fields}, extra=vol.REMOVE_EXTRA)], vol.Length(max=IMPORT_ROWS))


def _session(row: dict[str, Any]) -> dict[str, Any]:
    if not 0 < row["end"] - row["start"] <= 2 * 86400:
        raise vol.Invalid("a session ends after it starts, within two days")
    if "original_end" in row and not row["end"] < row["original_end"] <= row["start"] + 2 * 86400:
        raise vol.Invalid("invalid original session end")
    return row


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/import_history",
        **ENTRY,
        vol.Optional("games"): _rows(
            {
                vol.Required("name"): vol.All(str, vol.Length(min=1, max=300)),
                vol.Optional("minutes_total"): COUNT,
                vol.Optional("last_played"): EPOCH,
                vol.Optional("ach_unlocked"): COUNT,
                vol.Optional("ach_total"): COUNT,
                vol.Optional("score_unlocked"): COUNT,
                vol.Optional("score_total"): COUNT,
                vol.Optional("first_seen"): EPOCH,
            }
        ),
        vol.Optional("daily"): _rows(
            {
                vol.Required("day"): vol.All(str, vol.Match(r"^\d{4}-\d\d-\d\d$")),
                vol.Required("minutes"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1440)),
                vol.Optional("source"): vol.Any(None, vol.All(str, vol.Length(max=32))),
            }
        ),
        vol.Optional("sessions"): vol.All(
            [
                vol.All(
                    vol.Schema(
                        {
                            **ROW_KEY,
                            vol.Optional("name"): TEXT,
                            vol.Required("start"): vol.All(int, vol.Range(min=0, max=4_102_444_800)),
                            vol.Required("end"): vol.All(int, vol.Range(min=0, max=4_102_444_800)),
                            vol.Optional("original_end"): vol.All(int, vol.Range(min=0, max=4_102_444_800)),
                            vol.Optional("source"): vol.Any(None, vol.All(str, vol.Length(max=32))),
                            vol.Optional("device"): vol.Any(None, vol.All(str, vol.Length(max=100))),
                        },
                        extra=vol.REMOVE_EXTRA,
                    ),
                    _session,
                )
            ],
            vol.Length(max=IMPORT_ROWS),
        ),
        vol.Optional("achievements"): _rows(
            {
                vol.Required("ach_id"): vol.All(str, vol.Length(min=1, max=256)),
                vol.Optional("name"): TEXT,
                vol.Optional("description"): TEXT,
                vol.Optional("unlocked"): vol.Any(None, vol.In((0, 1))),
                vol.Optional("unlocked_at"): EPOCH,
                vol.Optional("rarity"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=100))),
                vol.Optional("score"): COUNT,
                vol.Optional("tier"): vol.Any(None, vol.All(str, vol.Length(max=16))),
            }
        ),
        vol.Optional("notes"): _rows(
            {
                vol.Optional("status"): vol.Any(None, vol.In(STATUSES)),
                vol.Optional("rating"): vol.Any(None, vol.All(int, vol.Range(min=1, max=5))),
                vol.Optional("notes"): vol.Any(None, vol.All(str, vol.Length(max=NOTES_MAX))),
                vol.Optional("price"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=PRICE_MAX))),
                vol.Optional("currency"): vol.Any(None, vol.All(str, vol.Match(r"^[A-Z]{3}\Z"))),
                vol.Optional("status_since"): EPOCH,
                vol.Optional("updated"): EPOCH,
            }
        ),
        vol.Optional("finish", default=False): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_guard
async def ws_import_history(hass: HomeAssistant, connection: Any, msg: dict[str, Any], data: GameLedgerData) -> None:
    """Add one part of a GameLedger export; with finish, place estimates again and refresh everything."""
    part: dict[str, list[dict[str, Any]]] = {
        k: msg[k] for k in ("games", "daily", "sessions", "achievements", "notes") if k in msg
    }
    added = await hass.async_add_executor_job(data.store.import_history, part)
    if msg["finish"]:
        await hass.async_add_executor_job(data.store.rebuild_estimates)
        await data.coordinator.async_request_refresh()
        await async_update_statistics(hass, data.ledger.entry, data.store, full=True)
    connection.send_result(msg["id"], added)
