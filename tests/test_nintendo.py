"""Nintendo Switch: play read through Home Assistant's Nintendo Switch parental controls integration."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.game_ledger.api import ApiError, NeedsAction, NintendoClient
from custom_components.game_ledger.const import (
    CONF_NINTENDO_DEVICE,
    CONF_NINTENDO_PLAYER,
    CONF_SOURCES,
    DOMAIN,
    NINTENDO,
    NINTENDO_DOMAIN,
)
from custom_components.game_ledger.diagnostics import async_get_config_entry_diagnostics
from custom_components.game_ledger.parsers import parse_nintendo_usage
from custom_components.game_ledger.store import Store

from .conftest import TZ, setup

MARIO = {"name": "Super Mario Odyssey", "playing_time": 30, "image": "https://img.test/mario.png", "whitelisted": True}
ZELDA = {"name": "Zelda: Tears of the Kingdom", "playing_time": 10, "image": None, "whitelisted": True}


def test_the_usage_report_is_parsed_defensively():
    assert parse_nintendo_usage(
        [
            MARIO,
            {**MARIO, "playing_time": 25},  # the same game twice: the larger count wins
            {**ZELDA, "image": "javascript:alert(1)"},
            {"name": "<b>Kart</b>", "playing_time": 99999.5, "image": "http://img.test/k.png"},
            {"name": "Bad time", "playing_time": "10"},
            {"name": "Flag", "playing_time": True},
            {"name": "!!!", "playing_time": 5},  # no letters or digits: no id
            {"playing_time": 5},
            "junk",
        ]
    ) == [
        {
            "id": "super-mario-odyssey",
            "name": "Super Mario Odyssey",
            "minutes": 30,
            "image": "https://img.test/mario.png",
        },
        {"id": "zelda-tears-of-the-kingdom", "name": "Zelda: Tears of the Kingdom", "minutes": 10, "image": None},
        {"id": "kart", "name": "Kart", "minutes": 1440, "image": "https://img.test/k.png"},
    ]
    assert parse_nintendo_usage(None) == []


def ts(clock: str) -> int:
    return int(datetime.fromisoformat(f"2026-12-09T{clock}").replace(tzinfo=TZ).timestamp())


def games(*pairs: tuple[dict[str, Any], int]) -> list[dict[str, Any]]:
    return parse_nintendo_usage([{**app, "playing_time": minutes} for app, minutes in pairs])


def test_todays_count_becomes_history_and_lifetime(store: Store):
    playing, grew = store.apply_usage(NINTENDO, games((MARIO, 30)), ts("10:00:00"), "Switch")
    assert playing["id"] == "super-mario-odyssey" and grew == ts("10:00:00")
    # The first reading counts: 30 minutes placed just before 10:00 today.
    assert [(r["day"], r["minutes"]) for r in store.daily(1)] == [("2026-12-09", 30.0)]

    playing, _ = store.apply_usage(NINTENDO, games((MARIO, 50), (ZELDA, 5)), ts("10:20:00"), "Switch")
    assert playing["id"] == "super-mario-odyssey"  # grew most
    playing, grew = store.apply_usage(NINTENDO, games((MARIO, 50), (ZELDA, 5)), ts("10:25:00"), "Switch")
    assert playing is None and grew == ts("10:20:00")  # nothing new
    playing, _ = store.apply_usage(NINTENDO, games((ZELDA, 15)), ts("10:30:00"), "Switch")  # Mario left the report
    assert playing["id"] == "zelda-tears-of-the-kingdom"
    game = store.one("SELECT * FROM games WHERE platform=? AND game_id=?", NINTENDO, "super-mario-odyssey")
    assert game["minutes_total"] == 50 and game["devices"] == '["Switch"]'
    assert game["cover_urls"] == '["https://img.test/mario.png"]'
    assert store.one("SELECT minutes_total m FROM games WHERE game_id=?", "zelda-tears-of-the-kingdom")["m"] == 15

    # A new day starts the count again from zero; lifetime keeps adding up.
    store.apply_usage(NINTENDO, games((MARIO, 20)), ts("10:00:00") + 86400, "Switch")
    assert store.one("SELECT minutes_total m FROM games WHERE game_id=?", "super-mario-odyssey")["m"] == 70


async def nintendo_service(hass: HomeAssistant, answer: Any) -> list[ServiceCall]:
    calls: list[ServiceCall] = []

    async def report(call: ServiceCall) -> dict[str, Any]:
        calls.append(call)
        if isinstance(answer, Exception):
            raise answer
        return answer() if callable(answer) else answer

    hass.services.async_register(
        NINTENDO_DOMAIN, "device_usage_report", report, supports_response=SupportsResponse.ONLY
    )
    return calls


async def test_the_client_reads_one_player(hass: HomeAssistant):
    client = NintendoClient(hass, "switch-1", "alex")
    with pytest.raises(NeedsAction) as err:
        await client.usage()  # the Nintendo integration is not set up at all
    assert err.value.issue == "nintendo_missing"
    MockConfigEntry(domain=NINTENDO_DOMAIN).add_to_hass(hass)
    with pytest.raises(ApiError, match="not loaded yet"):
        await client.usage()  # set up, still starting
    calls = await nintendo_service(hass, {"Alex": [MARIO], "Sam": [ZELDA]})
    assert [g["id"] for g in await client.usage()] == ["super-mario-odyssey"]
    assert calls[0].data == {"device_id": "switch-1"}
    assert await NintendoClient(hass, "switch-1", "Kim").usage() is None
    with patch("homeassistant.core.ServiceRegistry.async_call", AsyncMock(return_value=None)), pytest.raises(ApiError):
        await client.report()


async def test_a_failing_report_is_an_error(hass: HomeAssistant):
    await nintendo_service(hass, HomeAssistantError("Switch offline"))
    with pytest.raises(ApiError, match="Switch offline"):
        await NintendoClient(hass, "switch-1", "alex").report()


NINTENDO_DATA = {CONF_SOURCES: [NINTENDO], CONF_NINTENDO_DEVICE: "switch-1", CONF_NINTENDO_PLAYER: "Alex"}


async def test_switch_play_becomes_entities_and_sessions(hass: HomeAssistant, deps):
    report = {"Alex": [{**MARIO, "playing_time": 30}]}
    await nintendo_service(hass, lambda: report)
    # The store also reads the clock in executor threads, which a frozen clock does not reach: patch both.
    clock = {"t": ts("12:00:00")}
    with (
        patch("custom_components.game_ledger.store.now", lambda: clock["t"]),
        patch("custom_components.game_ledger.ledger.now", lambda: clock["t"]),
    ):
        await switch_play(hass, report, clock)


async def switch_play(hass: HomeAssistant, report: dict[str, Any], clock: dict[str, int]) -> None:
    entry = await setup(hass, data=NINTENDO_DATA)
    ledger = entry.runtime_data.ledger
    assert ledger.jobs["nintendo"].status["ok"] is True
    assert hass.states.get("sensor.nintendo_switch_now_playing").state == "Super Mario Odyssey"
    assert hass.states.get("binary_sensor.nintendo_switch_playing").state == "on"
    assert hass.states.get("sensor.nintendo_switch_play_time_today").state == "0.5"  # hours
    device = next(
        d for d in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id) if d.name == "Nintendo Switch"
    )
    assert device.model

    # Nothing new: still playing until the gap passes, then the session ends.
    clock["t"] += 600
    await ledger.run_job(ledger.jobs["nintendo"])
    assert ledger.jobs["nintendo"].status["result"] == "Super Mario Odyssey"  # Nintendo's count lags
    assert entry.runtime_data.store.live()
    clock["t"] += 600
    await ledger.run_job(ledger.jobs["nintendo"])
    assert ledger.jobs["nintendo"].status["result"] is None
    assert not entry.runtime_data.store.live()

    # The player disappears from the Switch: a repair issue, cleared when they are back.
    report.pop("Alex")
    await ledger.run_job(ledger.jobs["nintendo"])
    assert ir.async_get(hass).async_get_issue(DOMAIN, "nintendo_player")
    report["alex"] = [{**MARIO, "playing_time": 40}]
    await ledger.run_job(ledger.jobs["nintendo"])
    assert ir.async_get(hass).async_get_issue(DOMAIN, "nintendo_player") is None
    assert ledger.jobs["nintendo"].status["result"] == "Super Mario Odyssey"

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"][CONF_NINTENDO_PLAYER] == "**REDACTED**"  # a child's nickname


# ---- setup ---------------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def loaded(hass: HomeAssistant) -> None:
    """GameLedger's dependencies, marked loaded (no frontend build in tests)."""
    hass.config.components.update({"frontend", "panel_custom", "webhook"})


async def flow_to_nintendo(hass: HomeAssistant) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [NINTENDO]})
    assert result["step_id"] == NINTENDO
    assert "nintendo_parental_controls" in result["description_placeholders"]["nintendo_url"]
    return result


async def test_setup_picks_the_switch_and_player(hass: HomeAssistant):
    result = await flow_to_nintendo(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NINTENDO_DEVICE: "switch-1"})
    assert result["errors"] == {"base": "nintendo_missing"}

    answer: dict[str, Any] = {}
    await nintendo_service(hass, lambda: answer)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NINTENDO_DEVICE: "switch-1"})
    assert result["errors"] == {"base": "nintendo_no_players"}

    answer.update({"Sam": [], "Alex": [MARIO]})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NINTENDO_DEVICE: "switch-1"})
    assert result["step_id"] == "nintendo_player"
    with patch("custom_components.game_ledger.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NINTENDO_PLAYER: "Sam"})
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_SOURCES: [NINTENDO], CONF_NINTENDO_DEVICE: "switch-1", CONF_NINTENDO_PLAYER: "Sam"}


async def test_setup_with_one_player_skips_the_question(hass: HomeAssistant):
    await nintendo_service(hass, {"Alex": [MARIO]})
    result = await flow_to_nintendo(hass)
    with patch("custom_components.game_ledger.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NINTENDO_DEVICE: "switch-1"})
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["data"][CONF_NINTENDO_PLAYER] == "Alex"


async def test_setup_when_the_switch_cannot_report(hass: HomeAssistant):
    await nintendo_service(hass, HomeAssistantError("offline"))
    result = await flow_to_nintendo(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NINTENDO_DEVICE: "switch-1"})
    assert result["errors"] == {"base": "nintendo_failed"}


async def test_reconfigure_keeps_the_player_and_removing_nintendo_drops_it(hass: HomeAssistant):
    await nintendo_service(hass, {"Alex": [MARIO], "Sam": [ZELDA]})
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, data=NINTENDO_DATA)
    entry.add_to_hass(hass)
    with patch("custom_components.game_ledger.async_setup_entry", return_value=True):
        result = await entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [NINTENDO]})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {NINTENDO: "update"})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NINTENDO_DEVICE: "switch-1"})
        schema = result["data_schema"].schema
        assert next(k for k in schema if k == CONF_NINTENDO_PLAYER).default() == "Alex"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NINTENDO_PLAYER: "Alex"})
        assert result["reason"] == "reconfigure_successful"
        hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_NINTENDO_PLAYER: "Gone"})
        result = await entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [NINTENDO]})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {NINTENDO: "update"})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NINTENDO_DEVICE: "switch-1"})
        assert next(k for k in result["data_schema"].schema if k == CONF_NINTENDO_PLAYER).default is vol_undefined()
        hass.config_entries.flow.async_abort(result["flow_id"])
    assert entry.data[CONF_NINTENDO_PLAYER] == "Gone"


def vol_undefined() -> Any:
    import voluptuous as vol

    return vol.UNDEFINED


def test_prior_import_survives_restart_and_public_reports(tmp_path):
    path = tmp_path / "player.db"
    game_id = "super-mario-odyssey"
    # Reproduce the stored baseline and imported day from 0.32.0.
    previous = Store(path, TZ)
    previous.apply_usage(NINTENDO, games((MARIO, 20)), ts("10:00:00"), "Switch")
    previous.run("INSERT INTO daily VALUES(?,?,?,?,?)", NINTENDO, game_id, "2026-12-07", 30, "nintendo_history")
    previous.run("UPDATE games SET minutes_total=minutes_total+30")
    previous.run("UPDATE samples SET minutes_total=minutes_total+30")
    previous.set_meta("nintendo_history", {"minutes": 30})
    before = previous.export()
    previous.close()
    current = Store(path, TZ)
    try:
        assert current.export()["daily"] == before["daily"]
        for minutes in (20, 35, 35):
            current.apply_usage(NINTENDO, games((MARIO, minutes)), ts("11:00:00"), "Switch")
        current.apply_usage(NINTENDO, games((MARIO, 10)), ts("10:00:00") + 86400, "Switch")
        assert current.one("SELECT minutes_total m FROM games")["m"] == 75
        assert current.meta("nintendo_history") == {"minutes": 30}
        days = current.daily(5, at=ts("11:00:00") + 86400)
        assert {d["day"]: d["minutes"] for d in days} == {"2026-12-07": 30, "2026-12-09": 35, "2026-12-10": 10}
        assert next(d for d in days if d["day"] == "2026-12-07")["src"] == "imported"
    finally:
        current.close()
