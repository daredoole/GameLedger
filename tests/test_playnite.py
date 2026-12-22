"""Playnite: the webhook it reports to, what the reports become, and its setup step."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.components import webhook
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.network import NoURLAvailableError
import pytest
from pytest_homeassistant_custom_component.common import async_capture_events
import voluptuous as vol

from custom_components.game_ledger import playnite
from custom_components.game_ledger.const import (
    CONF_PC_GAMES,
    CONF_PLAYNITE,
    CONF_PLAYNITE_WEBHOOK,
    CONF_SOURCES,
    DOMAIN,
    PC,
    PLAYNITE_ADDON_URL,
)
from custom_components.game_ledger.diagnostics import async_get_config_entry_diagnostics
from custom_components.game_ledger.importers import game_activity_sessions
from custom_components.game_ledger.store import now

from .conftest import setup

HOOK = "a" * 64  # a made-up webhook id
GUID = "6F2C1E0A-1B2C-4D5E-8F90-0123456789AB"
GAME_ID = "pn-" + GUID.lower()
DATA = {CONF_SOURCES: [PC], CONF_PC_GAMES: [], CONF_PLAYNITE_WEBHOOK: HOOK}


def game(**extra: Any) -> dict[str, Any]:
    return {"id": GUID, "name": "Starfield Run", "source": "EA app", "minutes": 120, **extra}


# ---- what a report may hold -----------------------------------------------------------------


def test_reports_are_checked():
    ok = playnite.PAYLOAD({"event": "playing", "game": {**game(), "cover": "C:\\x.jpg"}, "extra": 1})
    assert ok == {"event": "playing", "game": game()}  # unknown fields are dropped
    cleaned = playnite.PAYLOAD({"event": "stopped", "game": game(name="  Two\x00\n Words ", source=None)})
    assert cleaned["game"]["name"] == "Two Words" and cleaned["game"]["source"] is None
    assert playnite.PAYLOAD({"event": "library", "games": [game(), game(id="2", minutes=None)]})["event"] == "library"
    for bad in (
        {"event": "playing"},
        {"event": "dance", "game": game()},
        {"event": "playing", "game": game(id="../x")},
        {"event": "playing", "game": game(id="x" * 65)},
        {"event": "playing", "game": game(name=" \t ")},
        {"event": "playing", "game": game(name=5)},
        {"event": "playing", "game": game(minutes=True)},
        {"event": "playing", "game": game(minutes=-1)},
        {"event": "playing", "game": game(minutes=1.5)},
        {"event": "playing", "game": game(last_played=9_999_999_999)},
        {"event": "library", "games": [game()] * (playnite.MAX_GAMES + 1)},
        [],
    ):
        with pytest.raises(vol.Invalid):
            playnite.PAYLOAD(bad)
    assert len(playnite.PAYLOAD({"event": "playing", "game": game(name="x" * 500)})["game"]["name"]) == 200


# ---- the webhook ------------------------------------------------------------------------------


@pytest.fixture
async def hook(hass: HomeAssistant, deps) -> None:
    assert await webhook.async_setup(hass, {})  # deps only marks it loaded: set it up for real here


async def test_reports_become_pc_games_and_sessions(hass: HomeAssistant, hook, hass_client_no_auth):
    entry = await setup(hass, data=DATA)
    store = entry.runtime_data.store
    ledger = entry.runtime_data.ledger
    client = await hass_client_no_auth()

    async def post(body: Any) -> int:
        response = await client.post(f"/api/webhook/{HOOK}", json=body)
        return response.status

    # Playnite opens: every game, with its play time as the baseline.
    played_at = now() - 86400
    assert (
        await post(
            {"event": "library", "games": [game(last_played=played_at), game(id="B2", name="Other", minutes=None)]}
        )
        == 200
    )
    row = store.one("SELECT * FROM games WHERE platform=? AND game_id=?", PC, GAME_ID)
    assert row["name"] == "Starfield Run" and row["devices"] == '["EA app"]' and row["minutes_total"] == 120
    assert row["last_played"] == played_at
    assert store.one("SELECT SUM(minutes) m FROM daily WHERE game_id=?", GAME_ID)["m"] is None  # no history made up

    # A game starts: a live session on the PC games account.
    assert await post({"event": "playing", "game": game()}) == 200
    await hass.async_block_till_done()
    assert [(s["platform"], s["game_id"], s["name"]) for s in store.live()] == [(PC, GAME_ID, "Starfield Run")]
    assert hass.states.get("sensor.pc_games_now_playing").state == "Starfield Run"

    # It stops after 45 minutes: those minutes count, and the session ends.
    assert await post({"event": "stopped", "game": game(minutes=165)}) == 200
    await hass.async_block_till_done()
    assert store.one("SELECT SUM(minutes) m FROM daily WHERE game_id=?", GAME_ID)["m"] == 45
    assert not store.live()
    assert ledger.playnite_now is None

    # Reports stop coming (Playnite closed mid-game): the session ends on its own.
    assert await post({"event": "playing", "game": game()}) == 200
    assert store.live()
    ledger.playnite_now["at"] -= playnite.PLAYNITE_GAP
    await ledger.run_job(ledger.jobs["pc"])
    assert ledger.jobs["pc"].status["result"] is None

    # Anything else is refused and changes nothing.
    assert await post({"event": "playing", "game": game(id="../etc")}) == 400
    response = await client.post(f"/api/webhook/{HOOK}", data="not json")
    assert response.status == 400
    assert store.one("SELECT COUNT(*) n FROM games WHERE platform=?", PC)["n"] == 2
    assert store.one("SELECT minutes_total m FROM games WHERE game_id='pn-b2'")["m"] == 0  # no play time sent

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"][CONF_PLAYNITE_WEBHOOK] == "**REDACTED**"

    # Unloaded: nobody listens any more.
    assert await hass.config_entries.async_unload(entry.entry_id)
    ledger.playnite_now = None
    response = await client.post(f"/api/webhook/{HOOK}", json={"event": "playing", "game": game()})
    assert response.status == 200  # Home Assistant answers unknown webhooks the same, to reveal nothing
    assert ledger.playnite_now is None


async def test_playnite_stop_and_game_activity_preview(hass, hook, hass_client_no_auth, hass_ws_client):
    """A stop before the next poll is enough to recognise a session in GameActivity."""
    entry = await setup(hass, data=DATA)
    client = await hass_client_no_auth()
    ws = await hass_ws_client(hass)
    ended = async_capture_events(hass, "game_ledger_session_ended")
    url = f"/api/webhook/{HOOK}"
    start = 1_738_692_900  # 2025-02-04 18:15 UTC
    with patch("custom_components.game_ledger.ledger.now", return_value=start) as timestamp:
        assert (await client.post(url, json={"event": "playing", "game": game()})).status == 200
        timestamp.return_value += 77
        stopped = {"event": "stopped", "game": game(id=GUID.lower(), minutes=121)}
        assert (await client.post(url, json=stopped)).status == 200
    await hass.async_block_till_done()
    assert [event.data["ended_at"] for event in ended] == ["2025-02-04T18:16:17+00:00"]
    assert ended[0].data["minutes"] == 1
    assert not entry.runtime_data.store.live()

    # The same play in a different time zone, plus one older session missing from the PC history.
    # Use the two rows sent by the browser test for the same synthetic GameActivity file.
    path = Path(__file__).parent / "ui" / "fixtures" / "gameactivity" / f"{GUID.lower()}.json"
    items = json.loads(await hass.async_add_executor_job(path.read_bytes))["Items"]
    rows = [[path.stem, item["DateSession"], item["ElapsedSeconds"]] for item in items[:2]]

    async def upload(**options):
        await ws.send_json_auto_id({"type": "game_ledger/import_game_activity", "rows": rows, **options})
        return (await ws.receive_json())["result"]

    async def saved():
        return await hass.async_add_executor_job(entry.runtime_data.store.game_detail, PC, GAME_ID)

    before = await saved()
    with patch("custom_components.game_ledger.websocket_api.async_update_statistics") as stats:
        preview = await upload(preview=True)
        assert preview["sample"] == [{"name": "Starfield Run", "start": start - 3600, "seconds": 125}]
        assert preview["overlapping"] == 1
        assert preview["total_seconds"] == 125
        assert await upload(preview=True) == preview
        assert await saved() == before
        assert not stats.called
        assert (await upload(expected_preview=preview["revision"]))["added"] == 1
        repeat = await upload(preview=True)
        assert repeat["added"] == 0 and repeat["overlapping"] == 2 and not repeat["sample"]
        assert stats.call_count == 1
    after = await saved()
    assert before["game"]["minutes"] == after["game"]["minutes"] == 121
    assert len(after["sessions"]) == 2
    older = after["sessions"][1]
    assert older["source"] == "game_activity"
    assert older["start"] == start - 3600 and older["end"] - older["start"] == 125


async def test_playnite_late_stops(hass, hook, clock):
    """A delayed report can update totals without stopping another game or reviving expired play."""
    entry = await setup(hass, data=DATA)
    ledger, store = entry.runtime_data.ledger, entry.runtime_data.store
    await ledger.playnite_report({"event": "playing", "game": game()})
    other = game(id="B2", name="Other")
    clock.tick(43)
    await ledger.playnite_report({"event": "playing", "game": other})
    clock.tick(11)
    await ledger.playnite_report({"event": "stopped", "game": game(minutes=121)})
    assert [s["game_id"] for s in store.live()] == ["pn-b2"]
    assert store.one("SELECT minutes_total FROM games WHERE game_id=?", GAME_ID)["minutes_total"] == 121
    clock.tick(60)
    await ledger.run_job(ledger.jobs["pc"])
    last_seen = now()
    clock.tick(playnite.PLAYNITE_GAP)
    await ledger.playnite_report({"event": "stopped", "game": other})
    assert store.one("SELECT open, end FROM sessions WHERE game_id='pn-b2'") == {"open": 0, "end": last_seen}


async def test_playnite_stop_does_not_extend_a_process_session(hass, hook, clock):
    sensor = "binary_sensor.other_game"
    hass.states.async_set(sensor, "on")
    entry = await setup(hass, data={**DATA, CONF_PC_GAMES: [sensor]})
    ledger, store = entry.runtime_data.ledger, entry.runtime_data.store
    await ledger.playnite_report({"event": "playing", "game": game()})
    last_seen = now()
    clock.tick(33)
    hass.states.async_set(sensor, "off")
    stop = {"event": "stopped", "game": game()}
    await ledger.playnite_report(stop)
    await ledger.playnite_report(stop)
    assert store.q("SELECT game_id, end, open FROM sessions") == [{"game_id": sensor, "end": last_seen, "open": 0}]


async def test_playnite_stop_during_pc_poll(hass, hook, clock):
    """An in-flight poll must not reopen a game after its stop report."""
    entry = await setup(hass, data=DATA)
    ledger, store = entry.runtime_data.ledger, entry.runtime_data.store
    await ledger.playnite_report({"event": "playing", "game": game()})
    clock.tick(61)
    polling = asyncio.Event()
    resume = asyncio.Event()
    presence = ledger._presence

    async def delayed_presence(*args):
        polling.set()
        await resume.wait()
        await presence(*args)

    with patch.object(ledger, "_presence", delayed_presence):
        tick = asyncio.create_task(ledger.async_tick())
        await asyncio.wait_for(polling.wait(), timeout=5)
        clock.tick(17)
        with patch.object(ledger, "db", AsyncMock(wraps=ledger.db)) as db:
            stop = asyncio.create_task(ledger.playnite_report({"event": "stopped", "game": game()}))
            await asyncio.sleep(0)  # let the stop handler reach its first await
            resume.set()
            writes_started = db.called
            await asyncio.gather(tick, stop)
            assert not writes_started  # the poll still owned the PC session
    assert store.q("SELECT start, end, open FROM sessions") == [{"start": now() - 78, "end": now(), "open": 0}]


async def test_without_playnite_there_is_no_webhook(hass: HomeAssistant, hook, hass_client_no_auth):
    await setup(hass, data={CONF_SOURCES: [PC], CONF_PC_GAMES: ["binary_sensor.game"]})
    assert not hass.data.get("webhook")


async def test_the_address_to_paste(hass: HomeAssistant, hook):
    await hass.config.async_update(internal_url="http://homeassistant.local:8123")
    assert playnite.webhook_url(hass, HOOK) == f"http://homeassistant.local:8123/api/webhook/{HOOK}"
    with patch.object(webhook, "async_generate_url", side_effect=NoURLAvailableError):
        assert playnite.webhook_url(hass, HOOK) == f"/api/webhook/{HOOK}"  # no local address known


# ---- setup ------------------------------------------------------------------------------------


@pytest.fixture
def loaded(hass: HomeAssistant) -> None:
    hass.config.components.update({"frontend", "panel_custom", "webhook"})


async def test_setup_step(hass: HomeAssistant, loaded):
    with (
        patch("custom_components.game_ledger.async_setup_entry", return_value=True),
        patch("custom_components.game_ledger.async_unload_entry", return_value=True),  # reloads on reconfigure
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [PC]})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PLAYNITE: False})
        assert result["errors"] == {"base": "pc_empty"}
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PLAYNITE: True})
        assert result["step_id"] == "playnite"
        placeholders = result["description_placeholders"]
        assert placeholders["addon_url"] == PLAYNITE_ADDON_URL
        hook = placeholders["playnite_url"].rsplit("/", 1)[1]
        assert len(hook) == 64
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["data"] == {CONF_SOURCES: [PC], CONF_PC_GAMES: [], CONF_PLAYNITE_WEBHOOK: hook}

        # Reconfiguring keeps the address; turning Playnite off forgets it.
        entry = hass.config_entries.async_entries(DOMAIN)[0]
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [PC]})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {PC: "update"})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PLAYNITE: True})
        assert result["description_placeholders"]["playnite_url"].endswith(hook)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert entry.data[CONF_PLAYNITE_WEBHOOK] == hook
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [PC]})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {PC: "update"})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_PC_GAMES: ["binary_sensor.game"], CONF_PLAYNITE: False}
        )
        assert result["reason"] == "reconfigure_successful"
        assert CONF_PLAYNITE_WEBHOOK not in entry.data
        await hass.async_block_till_done()


async def test_import_game_activity(hass, hook, hass_ws_client, hass_read_only_access_token):
    entry = await setup(hass, data=DATA)
    store = entry.runtime_data.store
    await hass.async_add_executor_job(
        store.apply_playnite, [{"id": GUID, "name": "Starfield Run", "minutes": 75}], now()
    )
    admin = await hass_ws_client(hass)
    member = await hass_ws_client(hass, hass_read_only_access_token)

    async def upload(ws, rows, **options):
        await ws.send_json_auto_id({"type": "game_ledger/import_game_activity", "rows": rows, **options})
        return await ws.receive_json()

    await admin.send_json_auto_id({"type": "game_ledger/summary"})
    assert (await admin.receive_json())["result"]["playnite"] is True
    # The newest session can be far beyond the initial ten. Preview in chronological
    # order even for an unsorted file with a duplicate and an unsynced title.
    many = [[GUID, f"2025-02-04T{hour:02}:15:00Z", 120 + hour] for hour in reversed(range(13))]
    many.extend([many[0], ["0" + GUID[1:], "2025-02-04T14:00:00Z", 3600]])
    batch = (await upload(admin, many, preview=True))["result"]
    assert batch["added"] == 13 and batch["overlapping"] == batch["not_in_library"] == 1
    assert batch["titles"] == ["Starfield Run"]
    assert batch["remaining"] == [[0, batch["first"] + hour * 3600, 120 + hour] for hour in range(10, 13)]
    assert batch["total_seconds"] == sum(range(120, 133))
    assert (await upload(admin, many, preview=True))["result"] == batch
    assert not store.q("SELECT 1 FROM sessions")

    row = [GUID, "2025-02-04T18:15:00.0000000Z", 1800]
    assert (await upload(member, [row]))["error"]["code"] == "unauthorized"
    for invalid in [
        [],
        [row] * 5001,
        [[GUID, "2025-02-04T18:15:00", 60]],
        [["not-guid", row[1], 60]],
        [[GUID, row[1], True]],
        [[GUID, row[1], 999999]],
        [[GUID, row[1]]],
    ]:
        assert (await upload(admin, invalid))["error"]["code"] == "invalid_format"
    for stamp in ["2025-02-30T18:15:00Z", "2099-01-01T18:15:00Z", "2000-01-01T00:00:00Z"]:
        assert (await upload(admin, [row, [GUID, stamp, 60]]))["error"]["code"] == "invalid_session"
    assert game_activity_sessions([[GUID, "2025-02-04T18:15:00", 60]], now()) == []
    rows = [row, [GUID.lower(), "2025-02-04T19:20:00+01:00", 600], ["0" + GUID[1:], row[1], 60]]
    with patch("custom_components.game_ledger.websocket_api.async_update_statistics") as stats:
        preview = (await upload(admin, rows, preview=True))["result"]
        assert not stats.called
        revision = preview.pop("revision")
        first = (await upload(admin, rows, expected_preview=revision))["result"]
        stale = await upload(admin, rows, expected_preview=revision)
        assert stale["result"] == {"conflict": True}
        assert preview.pop("matched") == ["Starfield Run"]
        assert preview.pop("sample") == [{"name": "Starfield Run", "start": first["first"], "seconds": 1800}]
        assert preview.pop("total_seconds") == 1800
        assert preview == first
        assert first["added"] == first["overlapping"] == first["not_in_library"] == 1
        assert (await upload(admin, rows))["result"]["added"] == 0
        assert stats.call_count == 1
    saved = await hass.async_add_executor_job(store.game_detail, PC, GAME_ID)
    assert saved["sessions"][0]["source"] == "game_activity"
    assert saved["sessions"][0]["end"] - saved["sessions"][0]["start"] == 1800


async def test_history_requires_playnite(hass, hook, hass_ws_client):
    await setup(hass, data={CONF_SOURCES: [PC], CONF_PC_GAMES: ["binary_sensor.game"]})
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id(
        {"type": "game_ledger/import_game_activity", "rows": [[GUID, "2025-02-04T18:15:00Z", 60]]}
    )
    assert (await ws.receive_json())["error"]["code"] == "not_configured"
