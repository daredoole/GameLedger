"""Xbox Live directly, signed in through Home Assistant's own Xbox integration."""

from __future__ import annotations

import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.game_ledger.api import ApiError, AuthError, NeedsAction, XboxClient, XboxLiveClient
from custom_components.game_ledger.const import (
    CONF_SOURCES,
    CONF_XBOX_API_KEY,
    CONF_XBOX_ENTRY,
    DOMAIN,
    XBOX,
    XBOX_DOMAIN,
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
    entry = MockConfigEntry(domain=XBOX_DOMAIN, title="Gamer", data={"auth_implementation": "xbox", "token": token})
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
    return XboxLiveClient(hass, session, xbox_entry(hass, **entry).entry_id), session


async def test_signs_in_through_the_xbox_integration_and_routes_every_call(hass: HomeAssistant):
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
    gone = XboxLiveClient(hass, FakeSession(live({})), "missing")
    with pytest.raises(NeedsAction) as err:
        await gone.account()
    assert err.value.issue == "xbox_missing"
    other = MockConfigEntry(domain=DOMAIN)
    other.add_to_hass(hass)
    with pytest.raises(NeedsAction):
        await XboxLiveClient(hass, FakeSession(live({})), other.entry_id).account()

    expired = time.time() - 10
    for refresh, kind in (
        (aiohttp.ClientResponseError(MagicMock(), (), status=400), NeedsAction),
        (aiohttp.ClientResponseError(MagicMock(), (), status=503), ApiError),
        (HomeAssistantError("no implementation"), ApiError),
        (aiohttp.ClientError(), ApiError),
    ):
        client, _ = await make(hass, {}, expires_at=expired)
        with patch(PATCH_IMPL, AsyncMock(return_value=implementation(refresh))), pytest.raises(kind):
            await client.account()

    for table, kind in (
        ({"user.auth": FakeResponse(401, None)}, NeedsAction),
        ({"xsts.auth": FakeResponse(403, None)}, NeedsAction),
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


async def test_setup_uses_the_xbox_integration(hass: HomeAssistant, deps, clients):
    entry_id = xbox_entry(hass).entry_id
    client = stub_xbox()
    client.friend_batch = 10
    with patch("custom_components.game_ledger.XboxLiveClient", return_value=client) as made:
        entry = await setup(hass, data={CONF_SOURCES: [XBOX], CONF_XBOX_ENTRY: entry_id})
    assert made.call_args.args[2] == entry_id
    assert entry.runtime_data.ledger.xbox is client
    ledger = entry.runtime_data.ledger
    client.titles.side_effect = NeedsAction("xbox_signed_out")
    await ledger.run_job(ledger.jobs["xbox_titles"])
    assert ir.async_get(hass).async_get_issue(DOMAIN, "xbox_signed_out")


@pytest.fixture
def loaded(hass: HomeAssistant) -> None:
    hass.config.components.update({"frontend", "panel_custom", "webhook"})


async def start_xbox(hass: HomeAssistant) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    return await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [XBOX]})


async def test_setup_offers_the_xbox_integration_or_a_key(hass: HomeAssistant, loaded):
    result = await start_xbox(hass)
    assert list(result["data_schema"].schema) == [CONF_XBOX_API_KEY]  # no Xbox integration: a key only
    hass.config_entries.flow.async_abort(result["flow_id"])

    entry_id = xbox_entry(hass).entry_id
    answers = iter(
        [NeedsAction("xbox_signed_out"), ApiError("down"), AuthError("bad key"), {"xuid": "1"}, {"xuid": "1"}]
    )

    async def account(client: XboxClient) -> dict[str, Any]:
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    with (
        patch.object(XboxClient, "account", account),
        patch.object(XboxLiveClient, "account", account),
        patch("custom_components.game_ledger.async_setup_entry", return_value=True),
    ):
        result = await start_xbox(hass)
        schema = result["data_schema"].schema
        assert next(k for k in schema if k == CONF_XBOX_ENTRY).default() == entry_id
        configure = hass.config_entries.flow.async_configure
        result = await configure(result["flow_id"], {CONF_XBOX_ENTRY: entry_id})
        assert result["errors"] == {"base": "xbox_signed_out"}
        result = await configure(result["flow_id"], {CONF_XBOX_ENTRY: entry_id})
        assert result["errors"] == {"base": "cannot_connect"}
        result = await configure(result["flow_id"], {CONF_XBOX_ENTRY: "openxbl"})
        assert result["errors"] == {"base": "xbox_key_required"}
        result = await configure(result["flow_id"], {CONF_XBOX_ENTRY: "openxbl", CONF_XBOX_API_KEY: "k"})
        assert result["errors"] == {"base": "xbox_auth"}
        result = await configure(result["flow_id"], {CONF_XBOX_ENTRY: entry_id})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["data"] == {CONF_SOURCES: [XBOX], CONF_XBOX_ENTRY: entry_id}

        # Switching an existing player from the Xbox integration to a key, and back.
        mine = MockConfigEntry(domain=DOMAIN, unique_id="p2", data={CONF_SOURCES: [XBOX], CONF_XBOX_ENTRY: entry_id})
        mine.add_to_hass(hass)
        result = await mine.start_reconfigure_flow(hass)
        result = await configure(result["flow_id"], {CONF_SOURCES: [XBOX]})
        assert next(k for k in result["data_schema"].schema if k == CONF_XBOX_ENTRY).default() == entry_id
        result = await configure(result["flow_id"], {CONF_XBOX_ENTRY: "openxbl", CONF_XBOX_API_KEY: "key"})
        assert result["reason"] == "reconfigure_successful"
        assert mine.data == {CONF_SOURCES: [XBOX], CONF_XBOX_API_KEY: "key"}
        await hass.async_block_till_done()
        result = await mine.start_reconfigure_flow(hass)
        result = await configure(result["flow_id"], {CONF_SOURCES: [XBOX]})
        assert next(k for k in result["data_schema"].schema if k == CONF_XBOX_ENTRY).default() == "openxbl"
        hass.config_entries.flow.async_abort(result["flow_id"])
