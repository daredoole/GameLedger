"""Session corrections affect reports and leave the captured history intact."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from custom_components.game_ledger.const import CONF_IDLE_MINUTES, CONF_PERSON, CONF_SHOW_PANEL, STEAM
from custom_components.game_ledger.store import Store

from .conftest import TZ, setup
from .test_session_preview import add_session, epoch


def test_trim_restart_restore_and_undo(tmp_path, clock):
    start = epoch("2026-12-07 23:00")
    end = start + 7200
    path = tmp_path / "history.db"
    store = Store(path, TZ)
    store.upsert_game(STEAM, "900001", name="Starfall Tactics")
    add_session(store, start, end)
    store.run("UPDATE sessions SET device='Deck'")
    original = store.export()
    args = (1, STEAM, "900001", start)
    assert store.correct_session(*args, end, 0, 120) is None
    assert store.correct_session(*args, end, 0, 0) is None
    with patch("custom_components.game_ledger.records.compute", side_effect=RuntimeError), pytest.raises(RuntimeError):
        store.correct_session(*args, end, 0, 60)
    assert store.export() == original
    trimmed = end - 3600
    assert store.correct_session(*args, end, 0, 60) == {"end": trimmed, "revision": 1, "original_end": end}
    store.close()
    store = Store(path, TZ)
    assert store.one("SELECT end FROM sessions") == {"end": end}
    assert store.sessions(7)[0]["end"] == trimmed
    assert store.sessions_between(start, end)[0]["end"] == trimmed
    assert store.game_detail(STEAM, "900001")["session_stats"]["longest"]["end"] == trimmed
    assert store.current_goals()["weekly_hours"]["current"] == 1
    assert store.hourly_play(end)[STEAM] == {start: 60, trimmed: 0}
    assert store.devices(7)[0]["hours"] == 1
    assert store.year_review(2026)["longest_session"]["minutes"] == 60
    assert store.records_summary()["records"]["longest_session"]["value"] == 60
    assert store.import_sessions(STEAM, [("900001", trimmed, end)], "steam_log")["overlapping"] == 1
    export = store.export()
    assert export["sessions"][0]["original_end"] == end
    restored = Store(tmp_path / "restore.db", TZ)
    assert restored.import_history(export)["sessions"] == 1
    assert restored.import_history(export)["sessions"] == 0
    assert restored.export()["sessions"] == export["sessions"]
    for db in [store, restored]:
        assert db.correct_session(*args, trimmed, 1, 5) is None
        assert db.correct_session(*args, trimmed, 1, 0) == {"end": end, "revision": 2, "original_end": None}
        assert db.correct_session(*args, end, 0, 60) is None
        assert db.records_summary()["records"]["longest_session"]["value"] == 120
        assert db.export()["sessions"] == original["sessions"]
        db.run("DELETE FROM sessions")
        assert not db.q("SELECT * FROM session_edits")
        db.close()


async def test_edit_requires_admin_or_linked_user_and_current_version(
    hass, deps, clients, hass_ws_client, hass_read_only_user, hass_read_only_access_token
):
    entry = await setup(hass, options={CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10, CONF_PERSON: "person.alex"})
    store = entry.runtime_data.store
    member = await hass_ws_client(hass, hass_read_only_access_token)
    admin = await hass_ws_client(hass)
    start = epoch("2026-12-08 08:00")
    end = start + 3600
    add_session(store, start, end)
    row = store.one("SELECT id FROM sessions WHERE game_id='900001'")

    async def edit(client, **change):
        msg = {
            "type": "game_ledger/correct_session",
            "entry_id": entry.entry_id,
            "platform": STEAM,
            "game_id": "900001",
            "session_id": row["id"],
            "start": start,
            "end": end,
            "revision": 0,
            "remove": 30,
        }
        await client.send_json_auto_id({**msg, **change})
        return await client.receive_json()

    assert (await edit(member))["error"]["code"] == "unauthorized"
    assert (await edit(admin, remove=-1))["error"]["code"] == "invalid_format"
    assert (await edit(admin))["result"]["end"] == end - 1800
    assert (await edit(admin))["error"]["code"] == "conflict"
    hass.states.async_set("person.alex", "home", {"user_id": hass_read_only_user.id})
    assert (await edit(member, remove=0, revision=1, end=end - 1800))["result"]["end"] == end
    for original, ok in [(end - 1, False), (end + 60, True)]:
        await admin.send_json_auto_id(
            {
                "type": "game_ledger/import_history",
                "sessions": [
                    {"platform": STEAM, "game_id": "900001", "start": start, "end": end, "original_end": original}
                ],
            }
        )
        assert (await admin.receive_json())["success"] is ok
