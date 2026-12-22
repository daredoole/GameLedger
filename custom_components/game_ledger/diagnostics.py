"""Diagnostics with every credential redacted."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import (
    CONF_EPIC_TOKEN,
    CONF_GOG_TOKEN,
    CONF_NINTENDO_PLAYER,
    CONF_PLAYNITE_WEBHOOK,
    CONF_PSN_TOKEN,
    CONF_RETRO_KEY,
    CONF_RETRO_USER,
    CONF_STEAM_API_KEY,
    CONF_STEAM_ID,
    CONF_XBOX_API_KEY,
)

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry

REDACT = {
    "token",
    "auth_implementation",
    CONF_PLAYNITE_WEBHOOK,
    CONF_STEAM_API_KEY,
    CONF_STEAM_ID,
    CONF_XBOX_API_KEY,
    CONF_EPIC_TOKEN,
    CONF_PSN_TOKEN,
    CONF_NINTENDO_PLAYER,
    CONF_GOG_TOKEN,
    CONF_RETRO_USER,
    CONF_RETRO_KEY,
}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: GameLedgerConfigEntry) -> dict[str, Any]:
    """Sync status, row counts and options; no keys, tokens or account ids."""
    store = entry.runtime_data.store

    def counts() -> dict[str, Any]:
        return {
            table: (store.one(f"SELECT COUNT(*) n FROM {table}") or {}).get("n")  # noqa: S608
            for table in (
                "games",
                "samples",
                "daily",
                "sessions",
                "achievements",
                "estimates",
                "friends",
                "friend_games",
                "cache",
            )
        }

    return {
        "entry": async_redact_data(dict(entry.data), REDACT),
        "options": dict(entry.options),
        # A job's result can name the account (the Xbox job returns the gamertag): keep only its type.
        "status": {
            job: {**state, "result": type(state["result"]).__name__} if "result" in state else state
            for job, state in entry.runtime_data.ledger.status.items()
        },
        "rows": await hass.async_add_executor_job(counts),
    }
