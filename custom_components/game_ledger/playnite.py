"""Playnite: the GameLedger add-on for Playnite reports to a local webhook.

Playnite covers the launchers GameLedger cannot reach (EA, Ubisoft, Battle.net, Amazon, itch.io,
emulators). It reports three things, each a small JSON body:

- ``{"event": "playing", "game": {...}}`` when a game starts, and every few minutes while it runs;
- ``{"event": "stopped", "game": {...}}`` when it ends, with the game's new play time;
- ``{"event": "library", "games": [...]}`` when Playnite starts, with every game's play time.

A game is ``{"id", "name", "source", "minutes", "last_played"}``. The games join the PC games
account; play time comes from Playnite's own count, and live sessions from the reports.
"""

from __future__ import annotations

from collections.abc import Callable
from http import HTTPStatus
import logging
import re
from typing import TYPE_CHECKING, Any

from aiohttp import web
from homeassistant.components import webhook
from homeassistant.core import HomeAssistant
from homeassistant.helpers.network import NoURLAvailableError
import voluptuous as vol

from .const import CONF_PLAYNITE_WEBHOOK, NAME, PLAYNITE_PREFIX

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry

_LOGGER = logging.getLogger(__name__)

PLAYNITE_GAP = 600  # a game last reported as playing longer ago than this has stopped
MAX_GAMES = 10000


def _whole(value: Any) -> int:
    """A whole number that is not a boolean."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise vol.Invalid("expected a whole number")
    return value


def _text(limit: int) -> Any:
    def check(value: Any) -> str:
        if not isinstance(value, str):
            raise vol.Invalid("expected text")
        text = re.sub(r"[\x00-\x1f\x7f]+", " ", value)
        text = re.sub(r"\s+", " ", text).strip()[:limit]
        if not text:
            raise vol.Invalid("empty text")
        return text

    return check


GAME = vol.Schema(
    {
        vol.Required("id"): vol.All(str, vol.Match(r"^[A-Za-z0-9-]{1,64}$")),
        vol.Required("name"): _text(200),
        vol.Optional("source"): vol.Any(None, _text(60)),
        vol.Optional("minutes"): vol.Any(None, vol.All(_whole, vol.Range(min=0, max=10_000_000))),
        vol.Optional("last_played"): vol.Any(None, vol.All(_whole, vol.Range(min=0, max=4_102_444_800))),
    },
    extra=vol.REMOVE_EXTRA,
)
PAYLOAD = vol.Any(
    vol.Schema(
        {vol.Required("event"): vol.In(("playing", "stopped")), vol.Required("game"): GAME}, extra=vol.REMOVE_EXTRA
    ),
    vol.Schema(
        {vol.Required("event"): "library", vol.Required("games"): vol.All([GAME], vol.Length(max=MAX_GAMES))},
        extra=vol.REMOVE_EXTRA,
    ),
)


def game_id(playnite_id: str) -> str:
    """The PC game id of a Playnite game."""
    return PLAYNITE_PREFIX + playnite_id.lower()


def async_register(hass: HomeAssistant, entry: GameLedgerConfigEntry) -> Callable[[], None]:
    """Listen on the entry's webhook, reachable from the local network only; returns how to stop."""

    async def handle(hass: HomeAssistant, webhook_id: str, request: web.Request) -> web.Response:
        try:
            payload = PAYLOAD(await request.json())
        except (ValueError, vol.Invalid) as err:
            _LOGGER.debug("Playnite report refused: %s", err)
            return web.json_response({"ok": False}, status=HTTPStatus.BAD_REQUEST)
        await entry.runtime_data.ledger.playnite_report(payload)
        await entry.runtime_data.coordinator.async_refresh()  # reports are rare: show them at once
        return web.json_response({"ok": True})

    webhook.async_register(
        hass,
        "game_ledger",
        f"{NAME} Playnite",
        entry.data[CONF_PLAYNITE_WEBHOOK],
        handle,
        local_only=True,
        allowed_methods=("POST",),
    )
    return lambda: webhook.async_unregister(hass, entry.data[CONF_PLAYNITE_WEBHOOK])


def webhook_url(hass: HomeAssistant, webhook_id: str) -> str:
    """The address to paste into the Playnite add-on: Home Assistant's local address when it has one."""
    try:
        return webhook.async_generate_url(hass, webhook_id, allow_external=False, prefer_external=False)
    except NoURLAvailableError:  # no local address known: the path to put after it
        return webhook.async_generate_path(webhook_id)
