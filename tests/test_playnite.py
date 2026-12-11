"""Playnite: the webhook it reports to, what the reports become, and its setup step."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.components import webhook
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.network import NoURLAvailableError
import pytest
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
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PLAYNITE: True})
        assert result["description_placeholders"]["playnite_url"].endswith(hook)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert entry.data[CONF_PLAYNITE_WEBHOOK] == hook
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SOURCES: [PC]})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_PC_GAMES: ["binary_sensor.game"], CONF_PLAYNITE: False}
        )
        assert result["reason"] == "reconfigure_successful"
        assert CONF_PLAYNITE_WEBHOOK not in entry.data
        await hass.async_block_till_done()
