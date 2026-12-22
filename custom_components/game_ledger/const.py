"""Constants for GameLedger."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "game_ledger"
NAME: Final = "GameLedger"
VERSION: Final = "0.32.0"

STEAM: Final = "steam"
XBOX: Final = "xbox"
EPIC: Final = "epic"
PSN: Final = "psn"
NINTENDO: Final = "nintendo"
GOG: Final = "gog"
RETRO: Final = "retro"
PC: Final = "pc"
SOURCES: Final = (STEAM, XBOX, PSN, EPIC, NINTENDO, GOG, RETRO, PC)
# A player's own status for a game, in the order the panel offers them.
STATUSES: Final = ("playing", "backlog", "beaten", "completed", "dropped", "wishlist")
NOTES_MAX: Final = 2000
PRICE_MAX: Final = 100000
SOURCE_NAMES: Final = {
    STEAM: "Steam",
    XBOX: "Xbox",
    PSN: "PlayStation",
    EPIC: "Epic Games",
    NINTENDO: "Nintendo Switch",
    GOG: "GOG",
    RETRO: "RetroAchievements",
    PC: "PC games",
}

CONF_SOURCES: Final = "sources"
CONF_STEAM_API_KEY: Final = "steam_api_key"
CONF_STEAM_ID: Final = "steam_id"
CONF_XBOX_API_KEY: Final = "xbox_api_key"
CONF_XBOX_METHOD: Final = "xbox_method"
CONF_EPIC_CODE: Final = "epic_code"
CONF_EPIC_TOKEN: Final = "epic_token"  # noqa: S105 - a config key, not a secret
CONF_PSN_NPSSO: Final = "psn_npsso"
CONF_PSN_TOKEN: Final = "psn_token"  # noqa: S105 - a config key, not a secret
CONF_PC_GAMES: Final = "pc_games"  # entities that are on while a game runs
CONF_GOG_CODE: Final = "gog_code"
CONF_GOG_TOKEN: Final = "gog_token"  # noqa: S105 - a config key, not a secret
CONF_RETRO_USER: Final = "retro_user"
CONF_RETRO_KEY: Final = "retro_key"
CONF_NINTENDO_DEVICE: Final = "nintendo_device"
CONF_NINTENDO_PLAYER: Final = "nintendo_player"
CONF_SHOW_PANEL: Final = "show_panel"
CONF_IDLE_MINUTES: Final = "idle_minutes"
CONF_TRACK_FRIENDS: Final = "track_friends"
CONF_WEEKLY_REPORT: Final = "weekly_report"

DEFAULT_IDLE_MINUTES: Final = 10

PANEL_URL: Final = "game-ledger"
PANEL_ELEMENT: Final = "game-ledger-panel"
STATIC_URL: Final = "/game_ledger_static"
DB_FILE: Final = "game_ledger.db"
CONF_DB: Final = "db_file"  # set on every player after the first, who keeps DB_FILE
CONF_PERSON: Final = "person"
CONF_WORKDAY: Final = "workday"  # a binary sensor that is off on weekends and holidays

STEAM_KEY_URL: Final = "https://steamcommunity.com/dev/apikey"
STEAM_PRIVACY_URL: Final = "https://steamcommunity.com/my/edit/settings"
# Public Entra application ID for device sign-in. Hide the method until registered.
XBOX_DEVICE_CLIENT_ID: Final = "62b92d05-589a-4399-aaac-0087d54ccc67"
CONF_XBOX_DEVICE_CLIENT: Final = "xbox_device_client"
MICROSOFT_OAUTH: Final = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
XBOX_KEY_URL: Final = "https://xbl.io/"
XBOX_URL: Final = "https://github.com/daredoole/GameLedger#xbox-sign-in"
PSN_SIGN_IN_URL: Final = "https://www.playstation.com/"
PSN_NPSSO_URL: Final = "https://ca.account.sony.com/api/v1/ssocookie"
PSN_PRIVACY_URL: Final = "https://www.playstation.com/acct/management"
# GOG Galaxy's public client, as Heroic, Lutris and lgogdownloader use it.
GOG_CLIENT_ID: Final = "46899977096215655"
GOG_REDIRECT: Final = "https://embed.gog.com/on_login_success?origin=client"
GOG_CODE_URL: Final = (
    f"https://auth.gog.com/auth?client_id={GOG_CLIENT_ID}&redirect_uri=https%3A%2F%2Fembed.gog.com%2Fon_login_success"
    "%3Forigin%3Dclient&response_type=code&layout=client2"
)
GOG_PRIVACY_URL: Final = "https://www.gog.com/account/settings/privacy"
# Nintendo Switch play comes from Home Assistant's own Nintendo Switch parental controls integration.
NINTENDO_DOMAIN: Final = "nintendo_parental_controls"
NINTENDO_URL: Final = "https://www.home-assistant.io/integrations/nintendo_parental_controls/"
EPIC_CLIENT_ID: Final = "34a02cf8f4414e29b15921876da36f9a"
EPIC_CODE_URL: Final = f"https://www.epicgames.com/id/api/redirect?clientId={EPIC_CLIENT_ID}&responseType=code"

# Earliest believable achievement unlock (Steam's launch); older dates are console placeholders.
MIN_VALID_TS: Final = 1063324800

# Bus events, also offered as device triggers and described in the logbook.
SESSION_STARTED: Final = "session_started"
SESSION_ENDED: Final = "session_ended"
ACHIEVEMENT_UNLOCKED: Final = "achievement_unlocked"
EVENT_TYPES: Final = (SESSION_STARTED, SESSION_ENDED, ACHIEVEMENT_UNLOCKED)


def event_signal(entry_id: str) -> str:
    """The dispatcher signal a player's ledger sends each event on, for the event entities."""
    return f"{DOMAIN}_{entry_id}_event"


# Fired every Monday morning for the week before, on the overall device.
WEEKLY_REPORT: Final = "weekly_report"
MONTHLY_REPORT: Final = "monthly_report"
HOUSEHOLD_REPORT: Final = "household_report"  # every player's week together, with two or more players
ADD_BONUS_TIME: Final = "add_bonus_time"
CONF_CHORES: Final = "chores"  # a to-do list whose finished items earn bonus time
CONF_CHORE_MINUTES: Final = "chore_minutes"
DEFAULT_CHORE_MINUTES: Final = 15
CONF_PLAYNITE: Final = "playnite"  # the PC games step: Playnite reports here
CONF_PLAYNITE_WEBHOOK: Final = "playnite_webhook"  # the secret webhook id Playnite posts to
PLAYNITE_ADDON_URL: Final = "https://github.com/daredoole/GameLedger#playnite"
PLAYNITE_PREFIX: Final = "pn-"  # Playnite games among the PC games
CONF_DEVICES: Final = "devices"  # entities that are on while a handheld or streaming client is in use
CHORES_KEPT: Final = 1000  # finished chore ids remembered
REQUEST_MORE_TIME: Final = "request_more_time"
ANSWER_TIME_REQUEST: Final = "answer_time_request"
TIME_REQUESTED: Final = "time_requested"
TIME_ANSWERED: Final = "time_answered"
REQUEST_WAIT: Final = 600  # seconds before an unanswered request can be replaced by a new one
BONUS_MAX: Final = 720  # minutes of bonus time in one day
RECORD_BROKEN: Final = "record_broken"
MILESTONE_REACHED: Final = "milestone_reached"
GOAL_REACHED: Final = "goal_reached"
OVERALL_EVENTS: Final = (
    WEEKLY_REPORT,
    MONTHLY_REPORT,
    RECORD_BROKEN,
    MILESTONE_REACHED,
    GOAL_REACHED,
    TIME_REQUESTED,
    TIME_ANSWERED,
)  # on the overall device
REPORT_HOUR: Final = 9
MAX_UNLOCK_EVENTS: Final = 25  # per game and sync; a long offline streak should not flood automations
