"""Constants for GameLedger."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "game_ledger"
NAME: Final = "GameLedger"
VERSION: Final = "0.1.1"

STEAM: Final = "steam"
XBOX: Final = "xbox"
EPIC: Final = "epic"
SOURCES: Final = (STEAM, XBOX, EPIC)
SOURCE_NAMES: Final = {STEAM: "Steam", XBOX: "Xbox", EPIC: "Epic Games"}

CONF_SOURCES: Final = "sources"
CONF_STEAM_API_KEY: Final = "steam_api_key"
CONF_STEAM_ID: Final = "steam_id"
CONF_XBOX_API_KEY: Final = "xbox_api_key"
CONF_EPIC_CODE: Final = "epic_code"
CONF_EPIC_TOKEN: Final = "epic_token"  # noqa: S105 - a config key, not a secret
CONF_SHOW_PANEL: Final = "show_panel"
CONF_IDLE_MINUTES: Final = "idle_minutes"
CONF_TRACK_FRIENDS: Final = "track_friends"

DEFAULT_IDLE_MINUTES: Final = 10

PANEL_URL: Final = "game-ledger"
PANEL_ELEMENT: Final = "game-ledger-panel"
STATIC_URL: Final = "/game_ledger_static"
DB_FILE: Final = "game_ledger.db"

STEAM_KEY_URL: Final = "https://steamcommunity.com/dev/apikey"
STEAM_PRIVACY_URL: Final = "https://steamcommunity.com/my/edit/settings"
XBOX_KEY_URL: Final = "https://xbl.io/"
EPIC_CLIENT_ID: Final = "34a02cf8f4414e29b15921876da36f9a"
EPIC_CODE_URL: Final = f"https://www.epicgames.com/id/api/redirect?clientId={EPIC_CLIENT_ID}&responseType=code"

# Earliest believable achievement unlock (Steam's launch); older dates are console placeholders.
MIN_VALID_TS: Final = 1063324800
