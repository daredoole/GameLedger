"""Config, reconfigure, reauth and options flows: about two minutes from start to dashboard."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
import logging
from pathlib import Path
import re
import secrets
import sqlite3
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.config_entry_oauth2_flow import AbstractOAuth2FlowHandler
from homeassistant.helpers.selector import (
    BooleanSelector,
    DeviceSelector,
    DeviceSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from . import playnite
from .api import (
    ApiError,
    AuthError,
    EpicClient,
    GogClient,
    NeedsAction,
    NintendoClient,
    PsnClient,
    RetroClient,
    SteamClient,
    XboxClient,
    XboxDeviceLogin,
    XboxLiveClient,
)
from .const import (
    CONF_CHORE_MINUTES,
    CONF_CHORES,
    CONF_DB,
    CONF_DEVICES,
    CONF_EPIC_CODE,
    CONF_EPIC_TOKEN,
    CONF_GOG_CODE,
    CONF_GOG_TOKEN,
    CONF_IDLE_MINUTES,
    CONF_NINTENDO_DEVICE,
    CONF_NINTENDO_PLAYER,
    CONF_PC_GAMES,
    CONF_PERSON,
    CONF_PLAYNITE,
    CONF_PLAYNITE_WEBHOOK,
    CONF_PSN_NPSSO,
    CONF_PSN_TOKEN,
    CONF_RETRO_KEY,
    CONF_RETRO_USER,
    CONF_SHOW_PANEL,
    CONF_SOURCES,
    CONF_STEAM_API_KEY,
    CONF_STEAM_ID,
    CONF_TRACK_FRIENDS,
    CONF_WEEKLY_REPORT,
    CONF_WORKDAY,
    CONF_XBOX_API_KEY,
    CONF_XBOX_DEVICE_CLIENT,
    CONF_XBOX_METHOD,
    DB_FILE,
    DEFAULT_CHORE_MINUTES,
    DEFAULT_IDLE_MINUTES,
    DOMAIN,
    EPIC,
    EPIC_CODE_URL,
    GOG,
    GOG_CODE_URL,
    NAME,
    NINTENDO,
    NINTENDO_DOMAIN,
    NINTENDO_URL,
    PC,
    PLAYNITE_ADDON_URL,
    PSN,
    PSN_NPSSO_URL,
    PSN_SIGN_IN_URL,
    RETRO,
    SOURCES,
    STEAM,
    STEAM_KEY_URL,
    STEAM_PRIVACY_URL,
    XBOX,
    XBOX_DEVICE_CLIENT_ID,
    XBOX_KEY_URL,
    XBOX_URL,
)
from .store import xbox_account_matches

SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
TEXT = TextSelector()
OPENXBL = "openxbl"
MAX_PC_GAMES = 100
PLACEHOLDERS = {
    "steam_key_url": STEAM_KEY_URL,
    "steam_privacy_url": STEAM_PRIVACY_URL,
    "xbox_key_url": XBOX_KEY_URL,
    "epic_code_url": EPIC_CODE_URL,
    "psn_sign_in_url": PSN_SIGN_IN_URL,
    "psn_npsso_url": PSN_NPSSO_URL,
    "nintendo_url": NINTENDO_URL,
    "gog_code_url": GOG_CODE_URL,
    "retro_key_url": "https://retroachievements.org/settings",
    "xbox_url": XBOX_URL,
}


async def validate_steam(hass: Any, key: str, steam_id: str) -> tuple[str | None, str | None]:
    """(SteamID64, None) when the key works and the library is visible, else (None, error)."""
    client = SteamClient(async_get_clientsession(hass), key, steam_id)
    try:
        await client.player()
        await client.owned()
    except NeedsAction:
        return None, "steam_private"
    except AuthError:
        return None, "steam_auth"
    except ApiError as err:
        return None, "steam_not_found" if "not found" in str(err) else "cannot_connect"
    return client.steamid, None


async def validate_epic(hass: Any, code: str) -> tuple[dict[str, Any] | None, str | None]:
    """(token, None) after exchanging the one-time code, else (None, error)."""
    try:
        token = await EpicClient(async_get_clientsession(hass), None).sign_in(code)
    except AuthError:
        return None, "epic_code"
    except ApiError:
        return None, "cannot_connect"
    return token, None


async def validate_retro(hass: Any, user: str, key: str) -> str | None:
    """None when RetroAchievements accepts the username and Web API key, else an error key."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]{2,32}", user) or not re.fullmatch(r"[A-Za-z0-9]{16,64}", key):
        return "retro_auth"
    try:
        await RetroClient(async_get_clientsession(hass), user, key).profile()
    except AuthError:
        return "retro_auth"
    except ApiError:
        return "cannot_connect"
    return None


async def validate_gog(hass: Any, code: str) -> tuple[dict[str, Any] | None, str | None]:
    """(token, None) after exchanging the one-time code, else (None, error)."""
    try:
        token = await GogClient(async_get_clientsession(hass), None).sign_in(code)
    except AuthError:
        return None, "gog_code"
    except ApiError:
        return None, "cannot_connect"
    return token, None


async def validate_psn(hass: Any, npsso: str) -> tuple[dict[str, Any] | None, str | None]:
    """(token, None) after exchanging the NPSSO value, else (None, error)."""
    try:
        token = await PsnClient(async_get_clientsession(hass), None).sign_in(npsso)
    except AuthError:
        return None, "psn_npsso"
    except ApiError:
        return None, "cannot_connect"
    return token, None


class GameLedgerConfigFlow(AbstractOAuth2FlowHandler, domain=DOMAIN):
    """Pick sources, then one short step per source."""

    DOMAIN = DOMAIN
    VERSION = 1

    @property
    def logger(self) -> logging.Logger:
        """Return the flow logger."""
        return logging.getLogger(__name__)

    @property
    def extra_authorize_data(self) -> dict[str, str]:
        """Request Xbox access and a refresh token for background sync."""
        return {"scope": "XboxLive.signin XboxLive.offline_access", "prompt": "select_account"}

    def __init__(self) -> None:
        """Start empty."""
        super().__init__()
        self.data: dict[str, Any] = {}
        self.pending: list[str] = []
        self.required_setup: set[str] = set()
        self.new_tokens: set[str] = set()
        self._device_task: asyncio.Task[dict[str, Any]] | None = None
        self._user_code = ""
        self._verification_url = ""
        self.player: dict[str, Any] = {}
        self.nintendo_players: list[str] = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: Any) -> GameLedgerOptionsFlow:
        """Options: sidebar panel and idle detection."""
        return GameLedgerOptionsFlow()

    @staticmethod
    def _accounts(options: list[str]) -> SelectSelector:
        return SelectSelector(
            SelectSelectorConfig(
                options=options, multiple=True, mode=SelectSelectorMode.LIST, translation_key=CONF_SOURCES
            )
        )

    def _sources_schema(self, chosen: list[str]) -> vol.Schema:
        return vol.Schema({vol.Required(CONF_SOURCES, default=chosen): self._accounts(list(SOURCES))})

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Which accounts to track; another player first gives their name."""
        if self._async_current_entries() and not self.player:
            return await self.async_step_player()
        return await self._sources_step("user", user_input, [STEAM, XBOX])

    async def async_step_player(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Name the new player and optionally link them to a person."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            taken = {e.title.casefold() for e in self._async_current_entries()}
            if not name:
                errors[CONF_NAME] = "name_required"
            elif name.casefold() in taken:
                errors[CONF_NAME] = "name_taken"
            else:
                player_id = uuid4().hex[:12]
                self.player = {"id": player_id, "name": name, CONF_PERSON: user_input.get(CONF_PERSON)}
                self.data[CONF_DB] = f"game_ledger_{player_id}.db"
                return await self._sources_step("user", None, [STEAM, XBOX])
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): TEXT,
                vol.Optional(CONF_PERSON): EntitySelector(EntitySelectorConfig(domain="person")),
            }
        )
        return self.async_show_form(step_id="player", data_schema=schema, errors=errors)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Add or remove sources, or replace keys."""
        if not self.data:
            self.data = dict(self._get_reconfigure_entry().data)
        return await self._sources_step("reconfigure", user_input, self.data.get(CONF_SOURCES, []))

    async def _sources_step(self, step: str, user_input: dict[str, Any] | None, default: list[str]) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            chosen = [s for s in SOURCES if s in user_input[CONF_SOURCES]]
            if chosen:
                self.data[CONF_SOURCES] = chosen
                if step == "reconfigure":
                    self.required_setup = set(chosen) - set(default)
                    return await self.async_step_connections()
                self.pending = list(chosen)
                return await self._next()
            errors["base"] = "no_sources"
        return self.async_show_form(
            step_id=step,
            data_schema=self._sources_schema(default),
            errors=errors,
            description_placeholders=PLACEHOLDERS,
        )

    async def async_step_connections(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Always review each selected connection before committing a reconfiguration."""
        return await self._connection_choices("connections", user_input)

    async def _connection_choices(self, step: str, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        chosen = self.data[CONF_SOURCES]
        if XBOX in chosen and not (self.data.get("token") or self.data.get(CONF_XBOX_API_KEY)):
            self.required_setup.add(XBOX)
        if user_input is not None:
            self.pending = [s for s in chosen if s in self.required_setup or user_input[s] == "update"]
            if self.pending or step == "connections":
                return await self._next()
        fields = {}
        for source in chosen:
            choices = ["update"] if source in self.required_setup else ["keep", "update"]
            fields[vol.Required(source, default=choices[0])] = SelectSelector(
                SelectSelectorConfig(options=choices, mode=SelectSelectorMode.LIST, translation_key="connection_action")
            )
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema(fields),
            errors={"base": "choose_update"} if user_input is not None else {},
        )

    async def _next(self) -> ConfigFlowResult:
        if self.pending:
            step: Callable[[], Awaitable[ConfigFlowResult]] = getattr(self, f"async_step_{self.pending[0]}")
            return await step()
        self.data.pop("xbox_entry", None)  # Retired reference to the core integration.
        for source, keys in (
            (STEAM, (CONF_STEAM_API_KEY, CONF_STEAM_ID)),
            (XBOX, (CONF_XBOX_API_KEY, "token", "auth_implementation", CONF_XBOX_DEVICE_CLIENT)),
            (EPIC, (CONF_EPIC_TOKEN,)),
            (PSN, (CONF_PSN_TOKEN,)),
            (NINTENDO, (CONF_NINTENDO_DEVICE, CONF_NINTENDO_PLAYER)),
            (GOG, (CONF_GOG_TOKEN,)),
            (RETRO, (CONF_RETRO_USER, CONF_RETRO_KEY)),
            (PC, (CONF_PC_GAMES, CONF_PLAYNITE_WEBHOOK)),
        ):
            if source not in self.data[CONF_SOURCES]:
                for key in keys:
                    self.data.pop(key, None)
        if self.source in ("reconfigure", "reauth"):
            entry = self._get_reconfigure_entry() if self.source == "reconfigure" else self._get_reauth_entry()
            if "token" in self.data and XBOX not in self.new_tokens:
                self.data["token"] = entry.data["token"]
            for source, key in ((EPIC, CONF_EPIC_TOKEN), (PSN, CONF_PSN_TOKEN), (GOG, CONF_GOG_TOKEN)):
                if source in self.data[CONF_SOURCES] and source not in self.new_tokens:
                    # The running integration may have rotated the token while this flow was open.
                    self.data[key] = entry.data.get(key)
            return self.async_update_reload_and_abort(entry, data=self.data)
        options = {CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: DEFAULT_IDLE_MINUTES, CONF_TRACK_FRIENDS: True}
        if self.player:
            await self.async_set_unique_id(f"{DOMAIN}_{self.player['id']}")
            if self.player.get(CONF_PERSON):
                options[CONF_PERSON] = self.player[CONF_PERSON]
            return self.async_create_entry(title=self.player["name"], data=self.data, options=options)
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=NAME, data=self.data, options=options)

    def _done(self, source: str) -> None:
        self.pending.remove(source)

    async def async_step_steam(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Steam Web API key and profile."""
        errors: dict[str, str] = {}
        have_key = bool(self.data.get(CONF_STEAM_API_KEY))
        if user_input is not None:
            key = user_input.get(CONF_STEAM_API_KEY) or self.data.get(CONF_STEAM_API_KEY, "")
            steamid, error = await validate_steam(self.hass, key, user_input[CONF_STEAM_ID])
            if error:
                errors["base"] = error
            else:
                self.data.update({CONF_STEAM_API_KEY: key, CONF_STEAM_ID: steamid})
                self._done(STEAM)
                return await self._next()
        key_field = vol.Optional(CONF_STEAM_API_KEY) if have_key else vol.Required(CONF_STEAM_API_KEY)
        schema = vol.Schema(
            {key_field: SECRET, vol.Required(CONF_STEAM_ID, default=self.data.get(CONF_STEAM_ID, "")): TEXT}
        )
        return self.async_show_form(
            step_id=STEAM, data_schema=schema, errors=errors, description_placeholders=PLACEHOLDERS
        )

    async def _check_xbox(self, client: XboxClient) -> str | None:
        """Protect a player's existing history when changing the Xbox sign-in."""
        try:
            account = await client.account()
        except AuthError:
            return "xbox_auth"
        except ApiError:
            return "cannot_connect"
        xuid = str(account["xuid"])
        if not xuid.isdecimal():
            return "cannot_connect"
        if self.source in ("reconfigure", "reauth"):
            path = Path(self.hass.config.path(self.data.get(CONF_DB, DB_FILE)))
            try:
                matches = await self.hass.async_add_executor_job(xbox_account_matches, path, xuid)
            except (OSError, sqlite3.Error, ValueError):
                return "xbox_history_unavailable"
            if not matches:
                return "xbox_wrong_player"
        return None

    async def async_step_xbox(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose a GameLedger Microsoft sign-in or an OpenXBL key."""
        methods = ["microsoft", OPENXBL]
        default = OPENXBL
        if XBOX_DEVICE_CLIENT_ID:
            methods.insert(0, "device")
            if not self.data.get(CONF_XBOX_API_KEY):
                default = "device"
        if user_input is not None:
            method = user_input[CONF_XBOX_METHOD]
            if method == "device":
                return await self.async_step_xbox_device()
            if method == "microsoft":
                return await self.async_step_pick_implementation()
            return await self.async_step_openxbl()
        fields = {
            vol.Required(CONF_XBOX_METHOD, default=default): SelectSelector(
                SelectSelectorConfig(options=methods, mode=SelectSelectorMode.LIST, translation_key=CONF_XBOX_METHOD)
            ),
        }
        return self.async_show_form(
            step_id=XBOX, data_schema=vol.Schema(fields), description_placeholders={"xbox_url": XBOX_URL}
        )

    async def async_step_openxbl(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for a key only after the player explicitly chooses OpenXBL."""
        errors: dict[str, str] = {}
        if user_input is not None:
            key = user_input.get(CONF_XBOX_API_KEY) or self.data.get(CONF_XBOX_API_KEY, "")
            if not key:
                errors["base"] = "xbox_key_required"
            elif error := await self._check_xbox(XboxClient(async_get_clientsession(self.hass), key)):
                errors["base"] = error
            else:
                self.data.pop("token", None)
                self.data.pop("auth_implementation", None)
                self.data.pop(CONF_XBOX_DEVICE_CLIENT, None)
                self.data[CONF_XBOX_API_KEY] = key
                self._done(XBOX)
                return await self._next()
        return self.async_show_form(
            step_id=OPENXBL,
            data_schema=vol.Schema({vol.Optional(CONF_XBOX_API_KEY): SECRET}),
            errors=errors,
            description_placeholders={"xbox_key_url": XBOX_KEY_URL},
        )

    async def async_step_xbox_device(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show only the short code. Home Assistant cancels the task if setup closes."""
        if self._device_task is None:
            login = XboxDeviceLogin(async_get_clientsession(self.hass), XBOX_DEVICE_CLIENT_ID)
            try:
                self._user_code, self._verification_url = await login.start()
            except ApiError:
                return self.async_abort(reason="xbox_device_failed")
            self._device_task = self.hass.async_create_background_task(login.wait(), "GameLedger Xbox sign-in")
        if self._device_task.done():
            self._user_code = ""
            return self.async_show_progress_done(next_step_id="xbox_device_finish")
        return self.async_show_progress(
            step_id="xbox_device",
            progress_action="xbox_device",
            description_placeholders={"code": self._user_code, "verification_url": self._verification_url},
            progress_task=self._device_task,
        )

    async def async_step_xbox_device_finish(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Continue the player setup only after Microsoft approval."""
        if self._device_task is None:
            return self.async_abort(reason="xbox_device_failed")
        try:
            token = self._device_task.result()
        except TimeoutError:
            return self.async_abort(reason="xbox_device_expired")
        except AuthError:
            return self.async_abort(reason="user_rejected_authorize")
        except ApiError:
            return self.async_abort(reason="xbox_device_failed")
        finally:
            self._device_task = None
        return await self.async_oauth_create_entry({"token": token, CONF_XBOX_DEVICE_CLIENT: XBOX_DEVICE_CLIENT_ID})

    async def async_oauth_create_entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        """Verify Xbox Live before saving the Microsoft grant for this player."""
        token = data["token"]
        if not token.get("access_token") or not token.get("refresh_token"):
            return self.async_abort(reason="oauth_error")

        async def access_token() -> str:
            return str(token["access_token"])

        client = XboxLiveClient(async_get_clientsession(self.hass), access_token)
        if error := await self._check_xbox(client):
            return self.async_abort(reason="xbox_signed_out" if error == "xbox_auth" else error)
        self.data.pop(CONF_XBOX_API_KEY, None)
        self.data.pop("auth_implementation", None)
        self.data.pop(CONF_XBOX_DEVICE_CLIENT, None)
        self.data.update(data)
        self.new_tokens.add(XBOX)
        self._done(XBOX)
        return await self._next()

    async def async_step_epic(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """One-time Epic authorization code."""
        errors: dict[str, str] = {}
        signed_in = bool(self.data.get(CONF_EPIC_TOKEN))
        if user_input is not None:
            code = user_input.get(CONF_EPIC_CODE, "")
            if not code and signed_in:
                self._done(EPIC)
                return await self._next()
            token, error = await validate_epic(self.hass, code)
            if error:
                errors["base"] = error
            elif (
                signed_in
                and self.data[CONF_EPIC_TOKEN].get("account_id")
                and (not token or token.get("account_id") != self.data[CONF_EPIC_TOKEN]["account_id"])
            ):
                errors["base"] = "epic_wrong_player"
            else:
                self.data[CONF_EPIC_TOKEN] = token
                self.new_tokens.add(EPIC)
                self._done(EPIC)
                return await self._next()
        code_field = vol.Optional(CONF_EPIC_CODE) if signed_in else vol.Required(CONF_EPIC_CODE)
        return self.async_show_form(
            step_id=EPIC,
            data_schema=vol.Schema({code_field: SECRET}),
            errors=errors,
            description_placeholders=PLACEHOLDERS,
        )

    async def async_step_gog(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The one-time code GOG shows after signing in."""
        errors: dict[str, str] = {}
        signed_in = bool(self.data.get(CONF_GOG_TOKEN))
        if user_input is not None:
            code = user_input.get(CONF_GOG_CODE, "")
            if not code and signed_in:
                self._done(GOG)
                return await self._next()
            token, error = await validate_gog(self.hass, code)
            if error:
                errors["base"] = error
            else:
                self.data[CONF_GOG_TOKEN] = token
                self.new_tokens.add(GOG)
                self._done(GOG)
                return await self._next()
        code_field = vol.Optional(CONF_GOG_CODE) if signed_in else vol.Required(CONF_GOG_CODE)
        return self.async_show_form(
            step_id=GOG,
            data_schema=vol.Schema({code_field: SECRET}),
            errors=errors,
            description_placeholders=PLACEHOLDERS,
        )

    async def async_step_retro(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """RetroAchievements username and Web API key."""
        errors: dict[str, str] = {}
        have_key = bool(self.data.get(CONF_RETRO_KEY))
        if user_input is not None:
            user = user_input[CONF_RETRO_USER].strip()
            key = (user_input.get(CONF_RETRO_KEY) or self.data.get(CONF_RETRO_KEY, "")).strip()
            if error := await validate_retro(self.hass, user, key):
                errors["base"] = error
            else:
                self.data.update({CONF_RETRO_USER: user, CONF_RETRO_KEY: key})
                self._done(RETRO)
                return await self._next()
        key_field = vol.Optional(CONF_RETRO_KEY) if have_key else vol.Required(CONF_RETRO_KEY)
        schema = vol.Schema(
            {vol.Required(CONF_RETRO_USER, default=self.data.get(CONF_RETRO_USER, "")): TEXT, key_field: SECRET}
        )
        return self.async_show_form(
            step_id=RETRO, data_schema=schema, errors=errors, description_placeholders=PLACEHOLDERS
        )

    async def async_step_psn(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The NPSSO value from PlayStation's sign-in cookie page."""
        errors: dict[str, str] = {}
        signed_in = bool(self.data.get(CONF_PSN_TOKEN))
        if user_input is not None:
            npsso = user_input.get(CONF_PSN_NPSSO, "")
            if not npsso and signed_in:
                self._done(PSN)
                return await self._next()
            token, error = await validate_psn(self.hass, npsso)
            if error:
                errors["base"] = error
            else:
                self.data[CONF_PSN_TOKEN] = token
                self.new_tokens.add(PSN)
                self._done(PSN)
                return await self._next()
        field = vol.Optional(CONF_PSN_NPSSO) if signed_in else vol.Required(CONF_PSN_NPSSO)
        return self.async_show_form(
            step_id=PSN,
            data_schema=vol.Schema({field: SECRET}),
            errors=errors,
            description_placeholders=PLACEHOLDERS,
        )

    async def async_step_pc(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Entities that are on while a PC game runs, one per game, and Playnite."""
        errors: dict[str, str] = {}
        if user_input is not None:
            games = list(dict.fromkeys(user_input.get(CONF_PC_GAMES) or []))[:MAX_PC_GAMES]
            if not games and not user_input.get(CONF_PLAYNITE):
                errors["base"] = "pc_empty"
            else:
                self.data[CONF_PC_GAMES] = games
                if user_input.get(CONF_PLAYNITE):
                    self.data.setdefault(CONF_PLAYNITE_WEBHOOK, secrets.token_hex(32))
                    return await self.async_step_playnite()
                self.data.pop(CONF_PLAYNITE_WEBHOOK, None)
                self._done(PC)
                return await self._next()
        schema = vol.Schema(
            {
                vol.Optional(CONF_PC_GAMES, default=self.data.get(CONF_PC_GAMES, vol.UNDEFINED)): EntitySelector(
                    EntitySelectorConfig(domain=["binary_sensor", "sensor", "switch", "input_boolean"], multiple=True)
                ),
                vol.Required(CONF_PLAYNITE, default=bool(self.data.get(CONF_PLAYNITE_WEBHOOK))): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id=PC, data_schema=schema, errors=errors)

    async def async_step_playnite(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The address to paste into the GameLedger add-on for Playnite."""
        if user_input is not None:
            self._done(PC)
            return await self._next()
        url = playnite.webhook_url(self.hass, self.data[CONF_PLAYNITE_WEBHOOK])
        return self.async_show_form(
            step_id="playnite",
            data_schema=vol.Schema({}),
            description_placeholders={"playnite_url": url, "addon_url": PLAYNITE_ADDON_URL},
        )

    async def async_step_nintendo(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The Switch, from Home Assistant's Nintendo Switch parental controls integration."""
        errors: dict[str, str] = {}
        if user_input is not None:
            device = user_input[CONF_NINTENDO_DEVICE]
            try:
                players = sorted(map(str, await NintendoClient(self.hass, device, "").report()))
            except NeedsAction:
                errors["base"] = "nintendo_missing"
            except ApiError:
                errors["base"] = "nintendo_failed"
            else:
                if not players:
                    errors["base"] = "nintendo_no_players"
                else:
                    self.data[CONF_NINTENDO_DEVICE] = device
                    self.nintendo_players = players
                    if len(players) == 1:
                        return await self.async_step_nintendo_player({CONF_NINTENDO_PLAYER: players[0]})
                    return await self.async_step_nintendo_player()
        schema = vol.Schema(
            {
                vol.Required(CONF_NINTENDO_DEVICE, default=self.data.get(CONF_NINTENDO_DEVICE, vol.UNDEFINED)): (
                    DeviceSelector(DeviceSelectorConfig(integration=NINTENDO_DOMAIN))
                )
            }
        )
        return self.async_show_form(
            step_id=NINTENDO, data_schema=schema, errors=errors, description_placeholders=PLACEHOLDERS
        )

    async def async_step_nintendo_player(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Which of the Switch's players this is."""
        if user_input is not None:
            self.data[CONF_NINTENDO_PLAYER] = user_input[CONF_NINTENDO_PLAYER]
            self._done(NINTENDO)
            return await self._next()
        current = self.data.get(CONF_NINTENDO_PLAYER)
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_NINTENDO_PLAYER, default=current if current in self.nintendo_players else vol.UNDEFINED
                ): SelectSelector(SelectSelectorConfig(options=self.nintendo_players, mode=SelectSelectorMode.LIST))
            }
        )
        return self.async_show_form(step_id="nintendo_player", data_schema=schema)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """A key was rejected or the Epic sign-in lapsed."""
        self.data = dict(entry_data)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Only prompt for the connections the player wants to renew."""
        return await self._connection_choices("reauth_confirm", user_input)


def clean_options(values: dict[str, Any]) -> dict[str, Any]:
    """The options as stored: minutes as whole numbers, and unset entities left out.

    The options form and the Games page's Settings both save through this.
    """
    return {
        CONF_SHOW_PANEL: bool(values[CONF_SHOW_PANEL]),
        CONF_IDLE_MINUTES: int(values[CONF_IDLE_MINUTES]),
        CONF_TRACK_FRIENDS: bool(values[CONF_TRACK_FRIENDS]),
        CONF_WEEKLY_REPORT: bool(values[CONF_WEEKLY_REPORT]),
        **{key: values[key] for key in (CONF_PERSON, CONF_WORKDAY, CONF_CHORES, CONF_DEVICES) if values.get(key)},
        CONF_CHORE_MINUTES: int(values[CONF_CHORE_MINUTES]),
    }


def current_options(options: Mapping[str, Any]) -> dict[str, Any]:
    """Every option with its default filled in, as the options form shows them."""
    return {
        CONF_SHOW_PANEL: options.get(CONF_SHOW_PANEL, True),
        CONF_IDLE_MINUTES: options.get(CONF_IDLE_MINUTES, DEFAULT_IDLE_MINUTES),
        CONF_TRACK_FRIENDS: options.get(CONF_TRACK_FRIENDS, True),
        CONF_WEEKLY_REPORT: options.get(CONF_WEEKLY_REPORT, True),
        CONF_PERSON: options.get(CONF_PERSON),
        CONF_WORKDAY: options.get(CONF_WORKDAY),
        CONF_CHORES: options.get(CONF_CHORES),
        CONF_CHORE_MINUTES: options.get(CONF_CHORE_MINUTES, DEFAULT_CHORE_MINUTES),
        CONF_DEVICES: list(options.get(CONF_DEVICES) or []),
    }


class GameLedgerOptionsFlow(OptionsFlow):
    """Sidebar panel, idle detection and friends."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """One form."""
        if user_input is not None:
            return self.async_create_entry(data=clean_options(user_input))
        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(CONF_SHOW_PANEL, default=options.get(CONF_SHOW_PANEL, True)): BooleanSelector(),
                vol.Required(
                    CONF_IDLE_MINUTES, default=options.get(CONF_IDLE_MINUTES, DEFAULT_IDLE_MINUTES)
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=5, max=60, step=5, unit_of_measurement="min", mode=NumberSelectorMode.SLIDER
                    )
                ),
                vol.Required(CONF_TRACK_FRIENDS, default=options.get(CONF_TRACK_FRIENDS, True)): BooleanSelector(),
                vol.Required(CONF_WEEKLY_REPORT, default=options.get(CONF_WEEKLY_REPORT, True)): BooleanSelector(),
                vol.Optional(CONF_PERSON, description={"suggested_value": options.get(CONF_PERSON)}): EntitySelector(
                    EntitySelectorConfig(domain="person")
                ),
                vol.Optional(CONF_WORKDAY, description={"suggested_value": options.get(CONF_WORKDAY)}): EntitySelector(
                    EntitySelectorConfig(domain="binary_sensor")
                ),
                vol.Optional(CONF_CHORES, description={"suggested_value": options.get(CONF_CHORES)}): EntitySelector(
                    EntitySelectorConfig(domain="todo")
                ),
                vol.Required(
                    CONF_CHORE_MINUTES, default=options.get(CONF_CHORE_MINUTES, DEFAULT_CHORE_MINUTES)
                ): NumberSelector(
                    NumberSelectorConfig(min=5, max=120, step=5, unit_of_measurement="min", mode=NumberSelectorMode.BOX)
                ),
                vol.Optional(CONF_DEVICES, description={"suggested_value": options.get(CONF_DEVICES)}): EntitySelector(
                    EntitySelectorConfig(
                        domain=["binary_sensor", "switch", "input_boolean", "media_player"], multiple=True
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
