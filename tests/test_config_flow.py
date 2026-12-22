"""Setup, reconfigure, reauth and options flows."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.game_ledger.api import ApiError, AuthError, EpicClient, NeedsAction, SteamClient, XboxClient
from custom_components.game_ledger.const import (
    CONF_EPIC_CODE,
    CONF_EPIC_TOKEN,
    CONF_IDLE_MINUTES,
    CONF_SHOW_PANEL,
    CONF_SOURCES,
    CONF_STEAM_API_KEY,
    CONF_STEAM_ID,
    CONF_TRACK_FRIENDS,
    CONF_XBOX_API_KEY,
    DOMAIN,
    EPIC,
    STEAM,
    XBOX,
)

STEAMID = "76561198000000001"
TOKEN = {"refresh_token": "r", "refresh_until": 9999999999, "account_id": "acct", "display_name": "Epic Person"}


class Sources:
    """Controls what each validation call does."""

    def __init__(self) -> None:
        self.steam: Exception | None = None
        self.xbox: Exception | None = None
        self.epic: Exception | None = None
        self.keys: list[str] = []
        self.codes: list[str] = []


@pytest.fixture(autouse=True)
def loaded_dependencies(hass: HomeAssistant) -> None:
    """The flow never reaches setup; mark the integration's dependencies as loaded."""
    hass.config.components.update(
        {"application_credentials", "http", "frontend", "panel_custom", "webhook", "websocket_api"}
    )


@pytest.fixture
def sources() -> Iterator[Sources]:
    state = Sources()

    async def player(client: SteamClient) -> dict[str, Any]:
        state.keys.append(client.key)
        if state.steam:
            raise state.steam
        await client.resolve()
        return {"personaname": "Darr"}

    async def account(client: XboxClient) -> dict[str, Any]:
        state.keys.append(client.key)
        if state.xbox:
            raise state.xbox
        return {"xuid": "1"}

    async def sign_in(client: EpicClient, code: str) -> dict[str, Any]:
        state.codes.append(code)
        if state.epic:
            raise state.epic
        return {**TOKEN, "refresh_token": f"new-{code}"}

    with (
        patch.object(SteamClient, "player", player),
        patch.object(SteamClient, "owned", AsyncMock(return_value=[])),
        patch.object(XboxClient, "account", account),
        patch.object(EpicClient, "sign_in", sign_in),
        patch("custom_components.game_ledger.async_setup_entry", return_value=True),
    ):
        yield state


async def start(hass: HomeAssistant) -> dict[str, Any]:
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})


async def submit(hass: HomeAssistant, result: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    return await hass.config_entries.flow.async_configure(result["flow_id"], data)


async def test_full_setup_with_openxbl(hass, sources):
    result = await start(hass)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    assert "https://steamcommunity.com/dev/apikey" in result["description_placeholders"]["steam_key_url"]

    result = await submit(hass, result, {CONF_SOURCES: [EPIC, STEAM, XBOX]})
    assert result["step_id"] == STEAM
    result = await submit(hass, result, {CONF_STEAM_API_KEY: "steam-key", CONF_STEAM_ID: STEAMID})
    assert result["step_id"] == XBOX
    assert set(result["data_schema"].schema) == {"xbox_method"}
    result = await submit(hass, result, {"xbox_method": "openxbl"})
    assert result["step_id"] == "openxbl"
    assert set(result["data_schema"].schema) == {CONF_XBOX_API_KEY}
    result = await submit(hass, result, {})
    assert result["errors"] == {"base": "xbox_key_required"}
    result = await submit(hass, result, {CONF_XBOX_API_KEY: "xbox-key"})
    assert result["step_id"] == EPIC
    result = await submit(hass, result, {CONF_EPIC_CODE: "code"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_SOURCES: [STEAM, XBOX, EPIC],
        CONF_STEAM_API_KEY: "steam-key",
        CONF_STEAM_ID: STEAMID,
        CONF_XBOX_API_KEY: "xbox-key",
        CONF_EPIC_TOKEN: {**TOKEN, "refresh_token": "new-code"},
    }
    assert result["options"] == {CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10, CONF_TRACK_FRIENDS: True}
    assert result["result"].unique_id == DOMAIN

    again = await start(hass)
    assert again["type"] is FlowResultType.FORM and again["step_id"] == "player"  # a second player


async def test_needs_a_source(hass, sources):
    result = await submit(hass, await start(hass), {CONF_SOURCES: []})
    assert result["errors"] == {"base": "no_sources"}


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (NeedsAction("steam_library_private"), "steam_private"),
        (AuthError("key"), "steam_auth"),
        (ApiError("Steam profile not found"), "steam_not_found"),
        (ApiError("Steam GetPlayerSummaries HTTP 500"), "cannot_connect"),
    ],
)
async def test_steam_errors(hass, sources, error, code):
    result = await submit(hass, await start(hass), {CONF_SOURCES: [STEAM]})
    sources.steam = error
    result = await submit(hass, result, {CONF_STEAM_API_KEY: "k", CONF_STEAM_ID: "x"})
    assert result["step_id"] == STEAM and result["errors"] == {"base": code}
    sources.steam = None
    result = await submit(hass, result, {CONF_STEAM_API_KEY: "k", CONF_STEAM_ID: STEAMID})
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(("error", "code"), [(AuthError("key"), "xbox_auth"), (ApiError("down"), "cannot_connect")])
async def test_xbox_errors(hass, sources, error, code):
    result = await submit(hass, await start(hass), {CONF_SOURCES: [XBOX]})
    sources.xbox = error
    result = await submit(hass, result, {"xbox_method": "openxbl"})
    result = await submit(hass, result, {CONF_XBOX_API_KEY: "k"})
    assert result["errors"] == {"base": code}


@pytest.mark.parametrize(("error", "code"), [(AuthError("code"), "epic_code"), (ApiError("down"), "cannot_connect")])
async def test_epic_errors(hass, sources, error, code):
    result = await submit(hass, await start(hass), {CONF_SOURCES: [EPIC]})
    sources.epic = error
    result = await submit(hass, result, {CONF_EPIC_CODE: "bad"})
    assert result["errors"] == {"base": code}


def configured(hass: HomeAssistant, **data: Any) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DOMAIN,
        data={
            CONF_SOURCES: [STEAM, XBOX, EPIC],
            CONF_STEAM_API_KEY: "old-steam",
            CONF_STEAM_ID: STEAMID,
            CONF_XBOX_API_KEY: "old-xbox",
            CONF_EPIC_TOKEN: TOKEN,
            **data,
        },
        options={CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10},
    )
    entry.add_to_hass(hass)
    return entry


async def test_reconfigure_keeps_blank_keys_and_drops_removed_sources(hass, sources):
    entry = configured(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await submit(hass, result, {CONF_SOURCES: []})
    assert result["errors"] == {"base": "no_sources"}
    result = await submit(hass, result, {CONF_SOURCES: [STEAM, EPIC]})
    result = await submit(hass, result, {s: "update" for s in [STEAM, EPIC]})
    result = await submit(hass, result, {CONF_STEAM_ID: STEAMID})  # key left blank
    assert sources.keys == ["old-steam"]
    rotated = {**TOKEN, "refresh_token": "rotated-meanwhile"}
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_EPIC_TOKEN: rotated})
    result = await submit(hass, result, {})  # Epic: keep the sign-in
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    assert entry.data == {
        CONF_SOURCES: [STEAM, EPIC],
        CONF_STEAM_API_KEY: "old-steam",
        CONF_STEAM_ID: STEAMID,
        CONF_EPIC_TOKEN: rotated,
    }
    assert sources.codes == []


async def test_reconfigure_adds_a_source(hass, sources):
    entry = configured(hass, **{CONF_SOURCES: [STEAM]})
    del_keys = {k: v for k, v in entry.data.items() if k not in (CONF_XBOX_API_KEY, CONF_EPIC_TOKEN)}
    hass.config_entries.async_update_entry(entry, data=del_keys)
    result = await entry.start_reconfigure_flow(hass)
    result = await submit(hass, result, {CONF_SOURCES: [STEAM, EPIC]})
    assert result["data_schema"]({}) == {STEAM: "keep", EPIC: "update"}
    result = await submit(hass, result, {STEAM: "update"})
    result = await submit(hass, result, {CONF_STEAM_API_KEY: "new-steam", CONF_STEAM_ID: STEAMID})
    result = await submit(hass, result, {CONF_EPIC_CODE: "c0de"})
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_STEAM_API_KEY] == "new-steam"
    assert entry.data[CONF_EPIC_TOKEN]["refresh_token"] == "new-c0de"


async def test_reauth(hass, sources):
    entry = configured(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await submit(hass, result, {s: "update" for s in entry.data[CONF_SOURCES]})
    assert result["step_id"] == STEAM
    result = await submit(hass, result, {CONF_STEAM_ID: STEAMID})
    sources.xbox = AuthError("still bad")
    result = await submit(hass, result, {})
    assert result["step_id"] == "openxbl"
    result = await submit(hass, result, {})
    assert result["errors"] == {"base": "xbox_auth"}
    sources.xbox = None
    result = await submit(hass, result, {CONF_XBOX_API_KEY: "new-xbox"})
    result = await submit(hass, result, {CONF_EPIC_CODE: "fresh"})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_successful"
    assert entry.data[CONF_XBOX_API_KEY] == "new-xbox"
    assert entry.data[CONF_EPIC_TOKEN]["refresh_token"] == "new-fresh"


async def test_options(hass, sources):
    entry = configured(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SHOW_PANEL: False, CONF_IDLE_MINUTES: 15.0, CONF_TRACK_FRIENDS: False}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        CONF_SHOW_PANEL: False,
        CONF_IDLE_MINUTES: 15,
        CONF_TRACK_FRIENDS: False,
        "weekly_report": True,  # on unless turned off
        "chore_minutes": 15,
    }
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10, CONF_TRACK_FRIENDS: True, "devices": ["binary_sensor.deck"]},
    )
    assert entry.options["devices"] == ["binary_sensor.deck"]


async def test_epic_reconfigure_rejects_another_account(hass, sources):
    original = {**TOKEN, "account_id": "original"}
    entry = configured(hass, **{CONF_EPIC_TOKEN: original})
    result = await entry.start_reconfigure_flow(hass)
    result = await submit(hass, result, {CONF_SOURCES: [EPIC]})
    result = await submit(hass, result, {EPIC: "update"})
    result = await submit(hass, result, {CONF_EPIC_CODE: "other"})
    assert result["errors"] == {"base": "epic_wrong_player"}
    assert entry.data[CONF_EPIC_TOKEN] == original


@pytest.mark.parametrize("reauth", [True, False])
async def test_only_selected_connection_is_prompted(hass, sources, reauth):
    from custom_components.game_ledger.const import SOURCES

    entry = configured(hass, **{CONF_SOURCES: list(SOURCES)})
    if reauth:
        result = await entry.start_reauth_flow(hass)
        result = await submit(hass, result, {})
        assert result["errors"] == {"base": "choose_update"}
    else:
        result = await entry.start_reconfigure_flow(hass)
        result = await submit(hass, result, {CONF_SOURCES: list(SOURCES)})
        assert result["step_id"] == "connections"
    assert result["data_schema"]({}) == {key: "keep" for key in SOURCES}
    result = await submit(hass, result, {EPIC: "update"})
    assert result["step_id"] == EPIC
    result = await submit(hass, result, {CONF_EPIC_CODE: "fresh"})
    assert result["reason"] == ("reauth_successful" if reauth else "reconfigure_successful")
    assert sources.keys == []
    assert entry.data[CONF_XBOX_API_KEY] == "old-xbox"
    assert entry.data[CONF_STEAM_API_KEY] == "old-steam"
    assert entry.data[CONF_SOURCES] == list(SOURCES)
    assert entry.data[CONF_EPIC_TOKEN]["refresh_token"] == "new-fresh"
    assert not set(SOURCES).intersection(entry.data)


async def test_keep_every_connection_by_default(hass, sources):
    entry = configured(hass)
    saved = dict(entry.data)
    result = await entry.start_reconfigure_flow(hass)
    result = await submit(hass, result, {CONF_SOURCES: saved[CONF_SOURCES]})
    assert result["step_id"] == "connections"
    assert result["data_schema"]({}) == {STEAM: "keep", XBOX: "keep", EPIC: "keep"}
    assert entry.data == saved
    result = await submit(hass, result, {})
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == saved
    assert not sources.keys and not sources.codes
