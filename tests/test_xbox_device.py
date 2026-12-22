"""Microsoft device authorization for a GameLedger player."""

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.game_ledger.api import ApiError, AuthError, XboxDeviceLogin, XboxLiveClient, microsoft_token
from custom_components.game_ledger.config_flow import GameLedgerConfigFlow
from custom_components.game_ledger.const import CONF_XBOX_DEVICE_CLIENT, DOMAIN, MICROSOFT_OAUTH

from .conftest import FakeResponse, FakeSession
from .test_xbox_live import start_xbox

APP = "00000000-0000-4000-8000-000000000000"
DEVICE = {
    "verification_uri": "https://www.microsoft.com/link",
    "user_code": "ABC12345",
    "device_code": "private-device",
    "expires_in": 900,
}
GRANT = {"access_token": "test", "refresh_token": "renew", "expires_in": 3600}


def login_with(*responses):
    replies = iter(responses)
    session = FakeSession(lambda *_: next(replies))
    return XboxDeviceLogin(session, APP), session


async def test_device_grant_respects_poll_interval_and_does_not_persist_codes():
    login, session = login_with(
        FakeResponse(body=DEVICE),
        FakeResponse(400, {"error": "authorization_pending"}),
        FakeResponse(400, {"error": "slow_down"}),
        FakeResponse(429, {}),
        FakeResponse(body={**GRANT, "device_code": "discard"}),
    )
    assert await login.start() == (DEVICE["user_code"], DEVICE["verification_uri"])
    with patch("custom_components.game_ledger.api.asyncio.sleep", new_callable=AsyncMock) as sleep:
        result = await login.wait()
    assert [c.args[0] for c in sleep.await_args_list] == [5, 5, 10, 15]
    assert set(result) == {*GRANT, "expires_at"}
    assert result["expires_at"] == pytest.approx(time.time() + 3600, abs=2)
    assert session.calls[0][1] == MICROSOFT_OAUTH + "/devicecode"
    assert session.calls[0][2]["data"] == {"client_id": APP, "scope": "XboxLive.signin offline_access"}
    for _, url, params in session.calls[1:]:
        assert url == MICROSOFT_OAUTH + "/token"
        assert params["allow_redirects"] is False
        assert params["data"] == {
            "client_id": APP,
            "device_code": "private-device",
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        }


@pytest.mark.parametrize(
    "response",
    [
        FakeResponse(exc=TimeoutError()),
        FakeResponse(body=[]),
        FakeResponse(body={**DEVICE, "user_code": "[bad](https://example.com)"}),
        FakeResponse(400, DEVICE),
    ],
)
async def test_invalid_device_code(response):
    login, _ = login_with(response)
    with pytest.raises(ApiError):
        await login.start()


@pytest.mark.parametrize(
    ("reply", "exc"),
    [
        (FakeResponse(400, {"error": "expired_token"}), TimeoutError),
        (FakeResponse(400, {"error": "authorization_declined"}), AuthError),
        (FakeResponse(400, {"error": "bad_verification_code"}), ApiError),
        (FakeResponse(body={}), ApiError),
    ],
)
async def test_device_errors(reply, exc):
    login, _ = login_with(FakeResponse(body=DEVICE), reply)
    await login.start()
    with patch("custom_components.game_ledger.api.asyncio.sleep", new_callable=AsyncMock), pytest.raises(exc):
        await login.wait()


@pytest.mark.parametrize("lifetime", [1, 10])
async def test_expired_code_never_sent(lifetime):
    login, session = login_with(FakeResponse(body={**DEVICE, "expires_in": lifetime}))
    await login.start()

    async def suspend(_):
        login._deadline = 0

    with patch("custom_components.game_ledger.api.asyncio.sleep", suspend), pytest.raises(TimeoutError):
        await login.wait()
    assert len(session.calls) == 1


async def test_device_refresh_uses_public_client_and_persists_new_grant(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_XBOX_DEVICE_CLIENT: APP, "token": {**GRANT, "expires_at": 0}})
    entry.add_to_hass(hass)
    response = MagicMock()
    response.status = 200
    response.json = AsyncMock(return_value={**GRANT, "access_token": "fresh", "refresh_token": "rotated"})
    session = MagicMock()
    session.post = AsyncMock(return_value=response)
    with patch("homeassistant.helpers.config_entry_oauth2_flow.async_get_clientsession", return_value=session):
        assert await microsoft_token(hass, entry) == "fresh"
    session.post.assert_awaited_once_with(
        MICROSOFT_OAUTH + "/token", data={"client_id": APP, "grant_type": "refresh_token", "refresh_token": "renew"}
    )
    assert entry.data["token"]["refresh_token"] == "rotated"


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (None, None),
        (TimeoutError(), "xbox_device_expired"),
        (AuthError(), "user_rejected_authorize"),
        (ApiError(), "xbox_device_failed"),
    ],
)
async def test_device_flow(hass, deps, clients, failure, reason):
    ready = asyncio.Event()

    async def wait():
        await ready.wait()
        if failure:
            raise failure
        return GRANT

    with (
        patch("custom_components.game_ledger.config_flow.XBOX_DEVICE_CLIENT_ID", APP),
        patch("custom_components.game_ledger.config_flow.XboxDeviceLogin") as login,
        patch.object(XboxLiveClient, "account", return_value={"xuid": "123"}),
        patch("custom_components.game_ledger.XboxLiveClient", return_value=clients.xbox),
    ):
        login.return_value.start = AsyncMock(return_value=(DEVICE["user_code"], DEVICE["verification_uri"]))
        login.return_value.wait = wait
        flow = (await start_xbox(hass))["flow_id"]
        configure = hass.config_entries.flow.async_configure
        progress = await configure(flow, {})
        assert progress["description_placeholders"] == {
            "code": DEVICE["user_code"],
            "verification_url": DEVICE["verification_uri"],
        }
        assert progress["step_id"] == "xbox_device"
        login.return_value.start.assert_awaited_once()
        ready.set()
        await hass.async_block_till_done(wait_background_tasks=True)
        assert hass.config_entries.flow.async_get(flow)["step_id"] == "xbox_device_finish"
        result = await configure(flow)
        if reason:
            assert result["reason"] == reason
        else:
            assert result["data"] == {"sources": ["xbox"], "token": GRANT, CONF_XBOX_DEVICE_CLIENT: APP}


async def test_cancel_stops_polling(hass, deps):
    stopped = asyncio.Event()
    started = asyncio.Event()

    async def wait():
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    with (
        patch("custom_components.game_ledger.config_flow.XBOX_DEVICE_CLIENT_ID", APP),
        patch("custom_components.game_ledger.config_flow.XboxDeviceLogin") as login,
    ):
        login.return_value.start = AsyncMock(return_value=(DEVICE["user_code"], DEVICE["verification_uri"]))
        login.return_value.wait = wait
        flow = (await start_xbox(hass))["flow_id"]
        await hass.config_entries.flow.async_configure(flow, {"xbox_method": "device"})
        await asyncio.wait_for(started.wait(), 2)
        hass.config_entries.flow.async_abort(flow)
        await asyncio.wait_for(stopped.wait(), 2)
        assert not hass.config_entries.async_entries(DOMAIN)


async def test_device_start_failure(hass, deps):
    with (
        patch("custom_components.game_ledger.config_flow.XBOX_DEVICE_CLIENT_ID", APP),
        patch.object(XboxDeviceLogin, "start", side_effect=ApiError()),
    ):
        flow = (await start_xbox(hass))["flow_id"]
        result = await hass.config_entries.flow.async_configure(flow, {"xbox_method": "device"})
        assert result["reason"] == "xbox_device_failed"
    missing = GameLedgerConfigFlow()
    missing.hass = hass
    missing.flow_id = "test"
    missing.context = {}
    assert (await missing.async_step_xbox_device_finish())["reason"] == "xbox_device_failed"


@pytest.mark.parametrize("app", ["", APP])
async def test_existing_openxbl_keeps_default(hass, deps, app):

    entry = MockConfigEntry(domain=DOMAIN, data={"sources": ["xbox"], "xbox_api_key": "existing"})
    entry.add_to_hass(hass)
    with patch("custom_components.game_ledger.config_flow.XBOX_DEVICE_CLIENT_ID", app):
        flow = (await entry.start_reconfigure_flow(hass))["flow_id"]
        result = await hass.config_entries.flow.async_configure(flow, {"sources": ["xbox"]})
        result = await hass.config_entries.flow.async_configure(flow, {"xbox": "update"})
        schema = result["data_schema"]
        assert schema({})["xbox_method"] == "openxbl"
        assert ("device" in schema.schema["xbox_method"].config["options"]) == bool(app)
        hass.config_entries.flow.async_abort(flow)


async def test_device_reconnect_rejects_wrong_player_before_replacing_credentials(hass, deps, clients):
    from .conftest import setup

    data = {"sources": ["xbox"], "xbox_api_key": "existing"}
    entry = await setup(hass, data=data)
    ready = asyncio.Event()

    async def wait():
        await ready.wait()
        return GRANT

    with (
        patch("custom_components.game_ledger.config_flow.XBOX_DEVICE_CLIENT_ID", APP),
        patch("custom_components.game_ledger.config_flow.XboxDeviceLogin") as login,
        patch.object(XboxLiveClient, "account", return_value={"xuid": "9999"}),
    ):
        login.return_value.start = AsyncMock(return_value=(DEVICE["user_code"], DEVICE["verification_uri"]))
        login.return_value.wait = wait
        flow = (await entry.start_reconfigure_flow(hass))["flow_id"]
        configure = hass.config_entries.flow.async_configure
        choice = await configure(flow, {"sources": ["xbox"]})
        choice = await configure(flow, {"xbox": "update"})
        assert set(choice["data_schema"].schema) == {"xbox_method"}
        progress = await configure(flow, {"xbox_method": "device"})
        assert progress["step_id"] == "xbox_device"
        ready.set()
        await hass.async_block_till_done(wait_background_tasks=True)
        assert (await configure(flow))["reason"] == "xbox_wrong_player"
        assert entry.data == data
        assert entry.runtime_data.ledger.xbox is clients.xbox


@pytest.mark.parametrize(
    "url", ["https://www.microsoft.com/link", "https://microsoft.com/devicelogin", "https://www.microsoft.com/link/"]
)
async def test_microsoft_returns_the_matching_verification_page(url):
    login, _ = login_with(FakeResponse(body={**DEVICE, "verification_uri": url}))
    assert await login.start() == (DEVICE["user_code"], url)


@pytest.mark.parametrize(
    "url",
    [
        None,
        "https://microsoft.com.example.org/link",
        "http://www.microsoft.com/link",
        "https://www.microsoft.com/link?redirect=other",
    ],
)
async def test_reject_untrusted_verification_url(url):
    login, _ = login_with(FakeResponse(body={**DEVICE, "verification_uri": url}))
    with pytest.raises(ApiError):
        await login.start()
