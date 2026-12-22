"""GameLedger Microsoft OAuth and Xbox Live."""

from __future__ import annotations

from functools import partial
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.game_ledger.api import (
    ApiError,
    AuthError,
    XboxClient,
    XboxLiveClient,
    microsoft_token,
)
from custom_components.game_ledger.application_credentials import async_get_authorization_server
from custom_components.game_ledger.const import (
    CONF_SOURCES,
    DOMAIN,
    XBOX,
)

from .conftest import FakeResponse, FakeSession, setup, stub_xbox

XUID = "2533274800000001"
XSTS = {
    "Token": "xsts-token",
    "NotAfter": "2099-01-01T00:00:00.0000000Z",
    "DisplayClaims": {"xui": [{"uhs": "hash", "xid": XUID, "gtg": "Gamer"}]},
}
PATCH_IMPL = "homeassistant.helpers.config_entry_oauth2_flow.async_get_config_entry_implementation"


def xbox_entry(hass: HomeAssistant, expires_at: float | None = None) -> MockConfigEntry:
    token = {"access_token": "ms-access", "refresh_token": "r", "expires_in": 3600}
    token["expires_at"] = expires_at if expires_at is not None else time.time() + 3600
    entry = MockConfigEntry(
        domain=DOMAIN, title="Gamer", data={"auth_implementation": "game_ledger_test", "token": token}
    )
    entry.add_to_hass(hass)
    return entry


def implementation(refresh: Any = None) -> MagicMock:
    impl = MagicMock()
    impl.async_refresh_token = AsyncMock(side_effect=refresh)
    return impl


def live(table: dict[str, Any]):
    """Handler for Xbox Live: sign-in first, then the first matching host/path key."""

    def handler(method: str, url: str, kwargs: dict[str, Any]) -> FakeResponse:
        sign_in = {"user.auth.xboxlive.com": {"Token": "user-token"}, "xsts.auth.xboxlive.com": XSTS}
        for key, answer in [*table.items(), *sign_in.items()]:  # the test's answers first
            if key in url:
                answer = answer(kwargs) if callable(answer) else answer
                return answer if isinstance(answer, FakeResponse) else FakeResponse(200, answer)
        return FakeResponse(404, None)

    return handler


async def make(hass: HomeAssistant, table: dict[str, Any], **entry: Any) -> tuple[XboxLiveClient, FakeSession]:
    session = FakeSession(live(table))
    return XboxLiveClient(session, partial(microsoft_token, hass, xbox_entry(hass, **entry))), session


async def test_signs_in_with_gameledger_and_routes_every_call(hass: HomeAssistant):
    profile = {"profileUsers": [{"id": XUID, "settings": [{"id": "Gamertag", "value": "Gamer"}]}]}
    client, session = await make(
        hass,
        {
            "profile.xboxlive.com": profile,
            "titlehub.xboxlive.com/users/xuid(2533274800000001)/titles/titlehistory": {
                "titles": [{"titleId": "1", "name": "Halo"}]
            },
            "titlehub.xboxlive.com/users/xuid(99)/titles/titlehistory": {"titles": []},
            "userstats.xboxlive.com/batch": {
                "statlistscollection": [{"stats": [{"name": "MinutesPlayed", "titleid": "1", "value": 9}]}]
            },
            "userpresence.xboxlive.com": {"devices": [{"titles": [{"id": "1", "name": "Halo", "placement": "Full"}]}]},
            "achievements.xboxlive.com": {"achievements": [{"id": 2, "progressState": "Achieved"}]},
            "peoplehub.xboxlive.com": {"people": [{"xuid": "99", "gamertag": "Pal"}]},
        },
    )
    with patch(PATCH_IMPL, AsyncMock(return_value=implementation())):
        assert (await client.account())["name"] == "Gamer"
        assert (await client.titles())[0]["name"] == "Halo"
        assert await client.titles_of("99") == []
        assert await client.minutes(XUID, ["1"]) == {"1": 9}
        assert await client.presence(XUID) == ("1", "Halo", None)
        assert (await client.achievements(XUID, "1", False))[0]["id"] == "2"
        assert (await client.achievements(XUID, "1", True))[0]["id"] == "2"
        assert (await client.friends())[0]["name"] == "Pal"
    user_auth, xsts = session.calls[0], session.calls[1]
    assert user_auth[2]["json"]["Properties"]["RpsTicket"] == "d=ms-access"
    assert xsts[2]["json"]["Properties"]["UserTokens"] == ["user-token"]
    calls = session.calls[2:]
    assert all(c[2]["headers"]["Authorization"] == "XBL3.0 x=hash;xsts-token" for c in calls)
    signing_in = (XboxLiveClient.USER_AUTH, XboxLiveClient.XSTS)
    assert len([c for c in session.calls if c[1] in signing_in]) == 2  # signed in once
    assert calls[0][2]["headers"]["x-xbl-contract-version"] == "2"
    contracts = {c[1].split("/")[2]: c[2]["headers"]["x-xbl-contract-version"] for c in calls}
    assert contracts["userpresence.xboxlive.com"] == "3" and contracts["peoplehub.xboxlive.com"] == "3"
    x360 = next(c for c in calls if "achievements" in c[1] and c[2]["headers"]["x-xbl-contract-version"] == "1")
    assert x360[2]["params"] == {"titleId": "1", "maxItems": "1000"}
    stats = next(c for c in calls if c[1].endswith("/batch"))
    assert stats[0] == "POST" and stats[2]["json"]["xuids"] == [XUID]
    assert client.friend_batch == 10 and XboxClient.friend_batch == 3


async def test_store_details_by_product_id(hass: HomeAssistant):
    catalog = {"Products": [{"ProductId": "9NBLGGH4R315", "LocalizedProperties": [{"ProductTitle": "Halo"}]}]}
    hub = {"titles": [{"titleId": "1", "productId": "9NBLGGH4R315"}]}
    client, session = await make(hass, {"titlehub": hub, "displaycatalog.mp.microsoft.com": catalog})
    with patch(PATCH_IMPL, AsyncMock(return_value=implementation())):
        assert (await client.details("1"))["store_url"].endswith("9NBLGGH4R315")
        assert session.calls[-1][2]["params"]["bigIds"] == "9NBLGGH4R315"
        assert "Authorization" not in session.calls[-1][2]["headers"]  # the store is public

        for odd in ({"titles": [{"productId": "../x"}]}, {"titles": ["junk"]}, None):
            client, _ = await make(hass, {"titlehub": FakeResponse(200, odd)})
            assert await client.details("1") is None
        client, _ = await make(hass, {"titlehub": hub, "displaycatalog": FakeResponse(exc=aiohttp.ClientError())})
        with pytest.raises(ApiError, match="Microsoft Store"):
            await client.details("1")
        client, _ = await make(hass, {"titlehub": hub, "displaycatalog": FakeResponse(503, None)})
        assert await client.details("1") is None


async def test_the_xsts_token_is_renewed(hass: HomeAssistant, clock):
    client, session = await make(hass, {"profile": {"profileUsers": [{"id": XUID}]}})
    with patch(PATCH_IMPL, AsyncMock(return_value=implementation())):
        await client.account()
        await client.account()
        assert sum(c[1] == XboxLiveClient.XSTS for c in session.calls) == 1
        client.xsts = (client.xsts[0], XUID, time.time() + 60)  # about to expire
        await client.account()
        assert sum(c[1] == XboxLiveClient.XSTS for c in session.calls) == 2

        client, session = await make(hass, {"profile": FakeResponse(401, None)})
        with pytest.raises(ApiError, match="renewing"):
            await client.account()
        assert client.xsts is None

        undated, _ = await make(hass, {"xsts": {**XSTS, "NotAfter": None}, "profile": {"profileUsers": [{"id": "1"}]}})
        await undated.account()
        assert undated.xsts[2] == pytest.approx(time.time() + 3600, abs=5)


async def test_sign_in_problems(hass: HomeAssistant):
    with pytest.raises(AuthError):
        await microsoft_token(hass, MockConfigEntry(domain="xbox"))

    expired = time.time() - 10
    for refresh, kind in (
        (aiohttp.ClientResponseError(MagicMock(), (), status=400), AuthError),
        (aiohttp.ClientResponseError(MagicMock(), (), status=503), ApiError),
        (HomeAssistantError("no implementation"), ApiError),
        (aiohttp.ClientError(), ApiError),
    ):
        client, _ = await make(hass, {}, expires_at=expired)
        with patch(PATCH_IMPL, AsyncMock(return_value=implementation(refresh))), pytest.raises(kind):
            await client.account()

    for table, kind in (
        ({"user.auth": FakeResponse(401, None)}, AuthError),
        ({"xsts.auth": FakeResponse(403, None)}, AuthError),
        ({"user.auth": FakeResponse(500, None)}, ApiError),
        ({"user.auth": FakeResponse(200, {"Token": 1})}, ApiError),
        ({"user.auth": FakeResponse(exc=TimeoutError())}, ApiError),
        ({"xsts.auth": {"Token": "t", "DisplayClaims": {"xui": [{"uhs": "h", "xid": "not-a-number"}]}}}, ApiError),
    ):
        client, _ = await make(hass, table)
        with patch(PATCH_IMPL, AsyncMock(return_value=implementation())), pytest.raises(kind):
            await client.account()


async def test_call_errors(hass: HomeAssistant):
    with patch(PATCH_IMPL, AsyncMock(return_value=implementation())):
        for answer, message in (
            (FakeResponse(429, None), "rate limit"),
            (FakeResponse(500, None), "profile HTTP 500"),
            (FakeResponse(exc=TimeoutError()), "TimeoutError"),
            (FakeResponse(200, {"profileUsers": []}), "not returned"),
        ):
            client, _ = await make(hass, {"profile": answer})
            with pytest.raises(ApiError, match=message):
                await client.account()
        client, _ = await make(hass, {})
        with pytest.raises(ApiError, match="no route"):
            await client.call("/somewhere/else")
        client.budget = 0
        with pytest.raises(ApiError, match="budget"):
            await client.call("/account")


# ---- setup -----------------------------------------------------------------------------------------


async def test_legacy_reference_pauses_xbox(hass, deps, clients):
    entry = await setup(hass, data={CONF_SOURCES: [XBOX], "xbox_entry": "old"})
    assert entry.runtime_data.ledger.xbox is None
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"xbox_setup_{entry.entry_id}")


async def test_setup_uses_own_grant(hass, deps, clients):
    with patch("custom_components.game_ledger.XboxLiveClient", return_value=stub_xbox()) as made:
        entry = await setup(
            hass,
            data={CONF_SOURCES: [XBOX], "token": {"access_token": "test"}, "auth_implementation": "game_ledger_test"},
        )
    assert made.call_args.args[1].args[1] is entry
    from custom_components.game_ledger.diagnostics import async_get_config_entry_diagnostics

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert "access_token" not in str(diag) and "game_ledger_test" not in str(diag)


async def test_refresh_updates_only_gameledger(hass):
    other = MockConfigEntry(domain="xbox", data={"token": {"access_token": "unrelated"}})
    other.add_to_hass(hass)
    entry = xbox_entry(hass, expires_at=0)
    impl = implementation()
    impl.async_refresh_token.return_value = {"access_token": "rotated", "expires_at": time.time() + 3600}
    with patch(PATCH_IMPL, return_value=impl) as resolve:
        assert await microsoft_token(hass, entry) == "rotated"
    resolve.assert_awaited_once_with(hass, entry)
    assert entry.data["token"]["access_token"] == "rotated"
    assert other.data["token"]["access_token"] == "unrelated"


@pytest.mark.parametrize("token", [{"access_token": "test"}, {"refresh_token": "test"}])
async def test_incomplete_grant(hass, token):
    from custom_components.game_ledger.config_flow import GameLedgerConfigFlow

    flow = GameLedgerConfigFlow()
    flow.hass = hass
    flow.flow_id = "test"
    flow.context = {}
    result = await flow.async_oauth_create_entry({"token": token})
    assert result["reason"] == "oauth_error"


async def start_xbox(hass: HomeAssistant) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    return await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [XBOX]})


@pytest.mark.parametrize("failure", [None, AuthError("xbox_signed_out"), ApiError("offline")])
async def test_microsoft_flow(hass, deps, failure):
    server = await async_get_authorization_server(hass)
    assert server.authorize_url.endswith("/consumers/oauth2/v2.0/authorize")
    assert server.token_url.endswith("/consumers/oauth2/v2.0/token")
    impl = implementation()
    impl.domain = "game_ledger_test"
    impl.name = "GameLedger"
    impl.async_generate_authorize_url = AsyncMock(return_value=server.authorize_url)
    impl.async_resolve_external_data = AsyncMock(
        return_value={"access_token": "test", "refresh_token": "renew", "expires_in": 3600}
    )
    result = await start_xbox(hass)
    configure = hass.config_entries.flow.async_configure
    flow = result["flow_id"]
    assert set(result["data_schema"].schema) == {"xbox_method"}
    with patch(
        "homeassistant.helpers.config_entry_oauth2_flow.async_get_implementations", return_value={impl.domain: impl}
    ):
        result = await configure(flow, {"xbox_method": "microsoft"})
        assert result["step_id"] == "pick_implementation"
        result = await configure(flow, {"implementation": impl.domain})
    assert "XboxLive.signin" in result["url"] and "XboxLive.offline_access" in result["url"]
    await configure(flow, {"code": "test"})
    with (
        patch("custom_components.game_ledger.config_flow.XboxLiveClient") as client,
        patch("custom_components.game_ledger.async_setup_entry", return_value=True),
    ):
        client.return_value.account = AsyncMock(side_effect=failure, return_value={"xuid": XUID})
        result = await configure(flow)
        assert await client.call_args.args[1]() == "test"
    if failure:
        assert result["reason"] == ("xbox_signed_out" if isinstance(failure, AuthError) else "cannot_connect")
    else:
        assert result["data"]["auth_implementation"] == impl.domain
        assert result["data"]["token"]["access_token"] == "test"


async def test_keep_rotated_token_then_switch_to_key(hass, deps):
    entry = xbox_entry(hass)
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_SOURCES: [XBOX]})
    configure = hass.config_entries.flow.async_configure
    for method in ("keep", "openxbl"):
        result = await entry.start_reconfigure_flow(hass)
        flow = result["flow_id"]
        await configure(flow, {CONF_SOURCES: [XBOX]})
        hass.config_entries.async_update_entry(entry, data={**entry.data, "token": {"access_token": "new"}})
        with (
            patch.object(XboxClient, "account", return_value={"xuid": XUID}),
            patch("custom_components.game_ledger.async_setup_entry", return_value=True),
        ):
            await configure(flow, {XBOX: "keep" if method == "keep" else "update"})
            if method == "openxbl":
                await configure(flow, {"xbox_method": method})
                await configure(flow, {"xbox_api_key": "key"})
            await hass.async_block_till_done()
        if method == "keep":
            assert entry.data["token"]["access_token"] == "new"
        else:
            assert entry.data == {CONF_SOURCES: [XBOX], "xbox_api_key": "key"}


async def test_application_credentials_are_scoped_to_gameledger(hass, deps):
    from homeassistant.components.application_credentials import ClientCredential, async_import_client_credential
    from homeassistant.setup import async_setup_component
    from yarl import URL

    hass.config.components.add("my")
    assert await async_setup_component(hass, "application_credentials", {})
    await async_import_client_credential(hass, DOMAIN, ClientCredential("gameledger-test", "dummy"))
    result = await start_xbox(hass)
    flow = result["flow_id"]
    configure = hass.config_entries.flow.async_configure
    result = await configure(flow, {"xbox_method": "microsoft"})
    assert result["step_id"] == "pick_implementation"
    result = await configure(flow, {"implementation": DOMAIN})
    url = URL(result["url"])
    assert url.host == "login.microsoftonline.com"
    assert url.query["client_id"] == "gameledger-test"
    assert url.query["redirect_uri"] == "https://my.home-assistant.io/redirect/oauth"
    assert "client_secret" not in url.query
    hass.config_entries.flow.async_abort(flow)


@pytest.mark.parametrize("method", ["openxbl", "microsoft"])
async def test_upgrade_protects_player_history(hass, deps, clients, method):
    from custom_components.game_ledger.const import CONF_DB

    data = {CONF_SOURCES: [XBOX], "xbox_entry": "legacy", CONF_DB: "game_ledger_second.db"}
    entry = await setup(hass, data=data)
    store = entry.runtime_data.store
    await hass.async_add_executor_job(store.set_meta, "xbox_xuid", "2535")
    await hass.async_add_executor_job(store.set_notes, XBOX, "1234", None, 4, "My notes", None)
    configure = hass.config_entries.flow.async_configure
    for xuid in ("999", "2535"):
        result = await entry.start_reconfigure_flow(hass)
        flow = result["flow_id"]
        await configure(flow, {CONF_SOURCES: [XBOX]})
        await configure(flow, {XBOX: "update"})
        if method == "openxbl":
            with patch.object(XboxClient, "account", return_value={"xuid": xuid}):
                await configure(flow, {"xbox_method": "openxbl"})
                result = await configure(flow, {"xbox_api_key": "new"})
            if xuid == "999":
                assert result["errors"] == {"base": "xbox_wrong_player"}
                hass.config_entries.flow.async_abort(flow)
        else:
            impl = implementation()
            impl.domain = "game_ledger_test"
            impl.name = "GameLedger"
            impl.async_generate_authorize_url = AsyncMock(return_value="https://example.com/auth")
            impl.async_resolve_external_data = AsyncMock(
                return_value={"access_token": "test", "refresh_token": "refresh", "expires_in": 3600}
            )
            with patch(
                "homeassistant.helpers.config_entry_oauth2_flow.async_get_implementations",
                return_value={impl.domain: impl},
            ):
                await configure(flow, {"xbox_method": method})
                await configure(flow, {"implementation": impl.domain})
            await configure(flow, {"code": "test"})
            with (
                patch.object(XboxLiveClient, "account", return_value={"xuid": xuid}),
                patch("custom_components.game_ledger.XboxLiveClient", return_value=clients.xbox),
            ):
                result = await configure(flow)
                await hass.async_block_till_done(wait_background_tasks=True)
            if xuid == "999":
                assert result["reason"] == "xbox_wrong_player"
        if xuid == "999":
            assert entry.data == data
            assert entry.runtime_data.store is store
        else:
            assert result["reason"] == "reconfigure_successful"
            await hass.async_block_till_done(wait_background_tasks=True)
            assert "xbox_entry" not in entry.data
            assert entry.data[CONF_DB] == data[CONF_DB]
            assert entry.runtime_data.ledger.xbox is clients.xbox
            assert not ir.async_get(hass).async_get_issue(DOMAIN, f"xbox_setup_{entry.entry_id}")
            saved = await hass.async_add_executor_job(entry.runtime_data.store.export)
            assert "My notes" in str(saved)


async def test_xbox_check_fails_safely(hass, deps):
    from pathlib import Path

    from custom_components.game_ledger.const import DB_FILE

    entry = MockConfigEntry(domain=DOMAIN, data={CONF_SOURCES: [XBOX], "xbox_entry": "legacy"})
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    flow = result["flow_id"]
    configure = hass.config_entries.flow.async_configure
    await configure(flow, {s: "update" for s in entry.data[CONF_SOURCES]})
    await hass.async_add_executor_job(Path(hass.config.path(DB_FILE)).write_bytes, b"invalid test database")
    await configure(flow, {"xbox_method": "openxbl"})
    for xuid, reason in (("None", "cannot_connect"), (XUID, "xbox_history_unavailable")):
        with patch.object(XboxClient, "account", return_value={"xuid": xuid}):
            result = await configure(flow, {"xbox_api_key": "test"})
        assert result["errors"] == {"base": reason}
    assert entry.data["xbox_entry"] == "legacy"
