"""GameLedger: Steam, Xbox, PlayStation and Epic Games play history for Home Assistant."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv, device_registry as dr, issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change, async_track_time_interval
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util
import voluptuous as vol

from . import chores, playnite
from .api import (
    EpicClient,
    GogClient,
    NintendoClient,
    PcClient,
    PsnClient,
    RetroClient,
    SteamClient,
    XboxClient,
    XboxLiveClient,
    microsoft_token,
)
from .const import (
    ADD_BONUS_TIME,
    ANSWER_TIME_REQUEST,
    BONUS_MAX,
    CONF_CHORE_MINUTES,
    CONF_CHORES,
    CONF_DB,
    CONF_DEVICES,
    CONF_EPIC_TOKEN,
    CONF_GOG_TOKEN,
    CONF_IDLE_MINUTES,
    CONF_NINTENDO_DEVICE,
    CONF_NINTENDO_PLAYER,
    CONF_PC_GAMES,
    CONF_PLAYNITE_WEBHOOK,
    CONF_PSN_TOKEN,
    CONF_RETRO_KEY,
    CONF_RETRO_USER,
    CONF_SHOW_PANEL,
    CONF_SOURCES,
    CONF_STEAM_API_KEY,
    CONF_STEAM_ID,
    CONF_TRACK_FRIENDS,
    CONF_WEEKLY_REPORT,
    CONF_XBOX_API_KEY,
    DB_FILE,
    DEFAULT_CHORE_MINUTES,
    DEFAULT_IDLE_MINUTES,
    DOMAIN,
    EPIC,
    GOG,
    HOUSEHOLD_REPORT,
    MONTHLY_REPORT,
    NINTENDO,
    PC,
    PSN,
    REPORT_HOUR,
    REQUEST_MORE_TIME,
    RETRO,
    STEAM,
    WEEKLY_REPORT,
    XBOX,
)
from .coordinator import GameLedgerCoordinator
from .intents import async_remove_intents, async_setup_intents
from .ledger import Ledger
from .panel import async_register_cards, async_register_panel, async_unregister_cards, async_unregister_panel
from .report import (
    async_build,
    async_build_household,
    async_build_month,
    async_send_household,
    async_send_monthly,
    async_send_weekly,
)
from .statistics import STATISTICS_MINUTE, async_update_statistics
from .store import Store
from .websocket_api import async_register_commands

PLATFORMS = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.EVENT,
    Platform.IMAGE,
    Platform.NUMBER,
    Platform.SWITCH,
    Platform.TIME,
    Platform.TODO,
]
TICK = timedelta(seconds=10)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
REPORT_SCHEMA = vol.Schema(
    {
        vol.Optional("config_entry_id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Optional("weeks_ago", default=1): vol.All(vol.Coerce(int), vol.Range(min=0, max=52)),
    }
)
HOUSEHOLD_SCHEMA = vol.Schema(
    {vol.Optional("weeks_ago", default=1): vol.All(vol.Coerce(int), vol.Range(min=0, max=52))}
)
BONUS_SCHEMA = vol.Schema(
    {
        vol.Optional("config_entry_id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Required("minutes"): vol.All(vol.Coerce(int), vol.Range(min=1, max=BONUS_MAX)),
    }
)
REQUEST_SCHEMA = vol.Schema(
    {
        vol.Optional("config_entry_id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Optional("minutes", default=30): vol.All(vol.Coerce(int), vol.Range(min=5, max=240)),
    }
)
ANSWER_SCHEMA = vol.Schema(
    {
        vol.Optional("config_entry_id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Required("request_id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Required("approve"): cv.boolean,
        vol.Optional("minutes"): vol.All(vol.Coerce(int), vol.Range(min=1, max=BONUS_MAX)),
    }
)
MONTH_SCHEMA = vol.Schema(
    {
        vol.Optional("config_entry_id"): vol.All(str, vol.Length(min=1, max=64)),
        vol.Optional("months_ago", default=1): vol.All(vol.Coerce(int), vol.Range(min=0, max=24)),
    }
)


@dataclass
class GameLedgerData:
    """Runtime objects of a loaded entry."""

    store: Store
    ledger: Ledger
    coordinator: GameLedgerCoordinator
    options: dict[str, Any] = field(default_factory=dict)


type GameLedgerConfigEntry = ConfigEntry[GameLedgerData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the panel's websocket commands and the weekly report action."""
    async_register_commands(hass)

    def loaded(call: ServiceCall) -> GameLedgerConfigEntry:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        wanted = call.data.get("config_entry_id")
        entry = next((e for e in entries if e.entry_id == wanted), None) if wanted else next(iter(entries), None)
        if entry is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
        return entry

    async def household_report(call: ServiceCall) -> ServiceResponse:
        return await async_build_household(hass, call.data["weeks_ago"])

    async def weekly_report(call: ServiceCall) -> ServiceResponse:
        return await async_build(hass, loaded(call), call.data["weeks_ago"])

    async def monthly_report(call: ServiceCall) -> ServiceResponse:
        return await async_build_month(hass, loaded(call), call.data["months_ago"])

    hass.services.async_register(
        DOMAIN, WEEKLY_REPORT, weekly_report, schema=REPORT_SCHEMA, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN,
        HOUSEHOLD_REPORT,
        household_report,
        schema=HOUSEHOLD_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )

    async def parent(call: ServiceCall) -> None:
        """Bonus time and answers come from an administrator or an automation, not from a child's account."""
        if call.context.user_id:
            user = await hass.auth.async_get_user(call.context.user_id)
            if user is None or not user.is_admin:
                raise Unauthorized(context=call.context)

    async def add_bonus_time(call: ServiceCall) -> ServiceResponse:
        await parent(call)
        entry = loaded(call)
        bonus = await hass.async_add_executor_job(entry.runtime_data.store.add_bonus, call.data["minutes"])
        await entry.runtime_data.coordinator.async_refresh()
        return {"bonus_minutes": bonus}

    async def request_more_time(call: ServiceCall) -> ServiceResponse:
        return await loaded(call).runtime_data.ledger.request_time(call.data["minutes"])

    async def answer_time_request(call: ServiceCall) -> ServiceResponse:
        await parent(call)
        entry = loaded(call)
        answer = await entry.runtime_data.ledger.answer_time(
            call.data["request_id"], call.data["approve"], call.data.get("minutes")
        )
        if answer is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_request")
        await entry.runtime_data.coordinator.async_refresh()
        return {"status": answer["status"], "minutes": answer["minutes"]}

    hass.services.async_register(
        DOMAIN, REQUEST_MORE_TIME, request_more_time, schema=REQUEST_SCHEMA, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN,
        ANSWER_TIME_REQUEST,
        answer_time_request,
        schema=ANSWER_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, ADD_BONUS_TIME, add_bonus_time, schema=BONUS_SCHEMA, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, MONTHLY_REPORT, monthly_report, schema=MONTH_SCHEMA, supports_response=SupportsResponse.ONLY
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GameLedgerConfigEntry) -> bool:
    """Open the store, build the configured sources and start syncing."""
    tz = dt_util.get_time_zone(hass.config.time_zone) or UTC
    store = await hass.async_add_executor_job(Store, Path(hass.config.path(entry.data.get(CONF_DB, DB_FILE))), tz)
    session = async_get_clientsession(hass)
    data = entry.data
    sources = data.get(CONF_SOURCES, [])

    if STEAM in sources:
        await hass.async_add_executor_job(store.bind_replay, data[CONF_STEAM_ID])

    def saver(key: str) -> Callable[[dict[str, Any]], Awaitable[None]]:
        async def save(token: dict[str, Any]) -> None:
            hass.config_entries.async_update_entry(entry, data={**entry.data, key: token})

        return save

    xbox: XboxClient | None = None
    if XBOX in sources:
        if data.get("token"):
            xbox = XboxLiveClient(session, partial(microsoft_token, hass, entry))
        elif data.get(CONF_XBOX_API_KEY):
            xbox = XboxClient(session, data[CONF_XBOX_API_KEY])
        else:
            # Older players referenced a separate Xbox entry. Leave other sources running.
            issue_id = f"xbox_setup_{entry.entry_id}"
            ir.async_create_issue(
                hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="xbox_setup",
                translation_placeholders={"player": entry.title},
            )
            entry.async_on_unload(lambda: ir.async_delete_issue(hass, DOMAIN, issue_id))

    ledger = Ledger(
        hass,
        entry,
        store,
        steam=SteamClient(session, data[CONF_STEAM_API_KEY], data[CONF_STEAM_ID]) if STEAM in sources else None,
        xbox=xbox,
        epic=EpicClient(session, data.get(CONF_EPIC_TOKEN), saver(CONF_EPIC_TOKEN)) if EPIC in sources else None,
        psn=PsnClient(session, data.get(CONF_PSN_TOKEN), saver(CONF_PSN_TOKEN)) if PSN in sources else None,
        nintendo=NintendoClient(hass, data[CONF_NINTENDO_DEVICE], data[CONF_NINTENDO_PLAYER])
        if NINTENDO in sources
        else None,
        gog=GogClient(session, data.get(CONF_GOG_TOKEN), saver(CONF_GOG_TOKEN)) if GOG in sources else None,
        pc=PcClient(hass, data.get(CONF_PC_GAMES) or []) if PC in sources else None,
        retro=RetroClient(session, data[CONF_RETRO_USER], data[CONF_RETRO_KEY]) if RETRO in sources else None,
        idle_minutes=entry.options.get(CONF_IDLE_MINUTES, DEFAULT_IDLE_MINUTES),
        friends=entry.options.get(CONF_TRACK_FRIENDS, True),
        devices=entry.options.get(CONF_DEVICES) or [],
    )
    if not entry.options.get(CONF_TRACK_FRIENDS, True):  # turned off: keep nothing about other players
        await hass.async_add_executor_job(store.clear_friends)
    coordinator = GameLedgerCoordinator(hass, entry, store, ledger)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = GameLedgerData(store, ledger, coordinator, dict(entry.options))

    async def tick(_now: datetime | None = None) -> None:
        await ledger.async_tick(coordinator.async_refresh)

    entry.async_on_unload(async_track_time_interval(hass, tick, TICK, name="GameLedger sync"))
    if PC in sources and entry.data.get(CONF_PLAYNITE_WEBHOOK):
        entry.async_on_unload(playnite.async_register(hass, entry))
    if todo := entry.options.get(CONF_CHORES):
        minutes = entry.options.get(CONF_CHORE_MINUTES, DEFAULT_CHORE_MINUTES)
        entry.async_on_unload(chores.watch(hass, store, coordinator, todo, minutes))
    if entry.options.get(CONF_WEEKLY_REPORT, True):

        async def weekly(now: datetime) -> None:
            await async_send_weekly(hass, entry, now)
            await async_send_monthly(hass, entry, now)
            await async_send_household(hass, entry, now)

        entry.async_on_unload(async_track_time_change(hass, weekly, hour=REPORT_HOUR, minute=0, second=0))
    entry.async_create_background_task(hass, tick(), "GameLedger first sync")

    async def hourly(_now: datetime | None = None) -> None:
        await async_update_statistics(hass, entry, store)

    entry.async_on_unload(async_track_time_change(hass, hourly, minute=STATISTICS_MINUTE, second=0))
    entry.async_create_background_task(hass, hourly(), "GameLedger statistics")
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_stale_devices(hass, entry)
    await async_register_cards(hass)
    if entry.options.get(CONF_SHOW_PANEL, True):
        await async_register_panel(hass)
    async_setup_intents(hass)
    entry.async_on_unload(lambda: _remove_intents_if_last(hass, entry))
    entry.async_on_unload(entry.add_update_listener(_async_entry_updated))
    return True


def _device_ids(entry: GameLedgerConfigEntry) -> set[str]:
    """The overall device and one per configured source."""
    return {entry.entry_id, *(f"{entry.entry_id}_{source}" for source in entry.data.get(CONF_SOURCES, []))}


def _remove_stale_devices(hass: HomeAssistant, entry: GameLedgerConfigEntry) -> None:
    """Drop the devices of sources that were removed with Reconfigure."""
    registry = dr.async_get(hass)
    keep = _device_ids(entry)
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if not any(domain == DOMAIN and key in keep for domain, key in device.identifiers):
            registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, device: dr.DeviceEntry
) -> bool:
    """A device can be deleted once its source is no longer configured."""
    keep = _device_ids(entry)
    return not any(domain == DOMAIN and key in keep for domain, key in device.identifiers)


def _remove_intents_if_last(hass: HomeAssistant, entry: GameLedgerConfigEntry) -> None:
    """Intents serve every player; remove them with the last one."""
    if not [e for e in hass.config_entries.async_loaded_entries(DOMAIN) if e.entry_id != entry.entry_id]:
        async_remove_intents(hass)


async def _async_entry_updated(hass: HomeAssistant, entry: GameLedgerConfigEntry) -> None:
    """Reload when options change (not when the Epic token rotates)."""
    if dict(entry.options) != entry.runtime_data.options:
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: GameLedgerConfigEntry) -> bool:
    """Stop syncing, remove the panel and close the store."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        others = [e for e in hass.config_entries.async_loaded_entries(DOMAIN) if e.entry_id != entry.entry_id]
        if not any(e.options.get(CONF_SHOW_PANEL, True) for e in others):
            async_unregister_panel(hass)
        if not others:
            async_unregister_cards(hass)
        await entry.runtime_data.ledger.async_close()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: GameLedgerConfigEntry) -> None:
    """Delete the history database when the integration is removed."""

    def remove() -> None:
        for suffix in ("", "-wal", "-shm"):
            Path(hass.config.path(entry.data.get(CONF_DB, DB_FILE) + suffix)).unlink(missing_ok=True)

    await hass.async_add_executor_job(remove)
