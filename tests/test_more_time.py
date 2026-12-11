"""Asking for more time, and a parent answering."""

from __future__ import annotations

from typing import Any

from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import ServiceValidationError, Unauthorized
import pytest
from pytest_homeassistant_custom_component.common import MockUser, async_capture_events

from custom_components.game_ledger import logbook
from custom_components.game_ledger.const import DOMAIN, TIME_ANSWERED, TIME_REQUESTED
from custom_components.game_ledger.store import Store

from .conftest import setup


def test_one_request_at_a_time(store: Store, clock):
    assert store.time_request() is None
    first = store.request_time(30)
    assert first["new"] is True and first["status"] == "pending" and len(first["id"]) == 16
    assert store.request_time(60) == {**first, "new": False}  # still waiting
    assert store.answer_time("wrong", True) is None
    assert store.answer_time(first["id"], False)["status"] == "declined"
    assert store.answer_time(first["id"], True) is None  # answered already
    assert store.bonus_today(store_now(store)) == 0
    status = store.screen_time_status()
    assert status["request"] == {"minutes": 30, "at": first["at"], "status": "declined"}
    assert "id" not in status["request"]

    second = store.request_time(45)
    assert second["new"] is True and second["id"] != first["id"]
    clock.tick(601)
    third = store.request_time(20)  # unanswered for over ten minutes: a new one replaces it
    assert third["new"] is True and store.answer_time(second["id"], True) is None
    answered = store.answer_time(third["id"], True, minutes=40)
    assert answered["status"] == "approved" and answered["minutes"] == 40
    assert store.bonus_today(store_now(store)) == 40

    clock.tick(86400)
    assert store.time_request() is None  # requests are for their own day
    assert store.answer_time(third["id"], True) is None


def store_now(store: Store) -> Any:
    from datetime import datetime

    return datetime.now(store.tz)


async def test_ask_and_answer(
    hass: HomeAssistant, deps, clients, hass_ws_client, hass_admin_user: MockUser, hass_read_only_user: MockUser
):
    entry = await setup(hass)
    coordinator = entry.runtime_data.coordinator
    asked = async_capture_events(hass, f"{DOMAIN}_{TIME_REQUESTED}")
    answered = async_capture_events(hass, f"{DOMAIN}_{TIME_ANSWERED}")
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": f"{DOMAIN}/request_time", "minutes": 30})
    result = (await ws.receive_json())["result"]
    assert result["status"] == "pending" and result["minutes"] == 30 and "id" not in result
    await ws.send_json_auto_id({"type": f"{DOMAIN}/request_time", "minutes": 1})
    assert (await ws.receive_json())["error"]["code"] == "invalid_format"
    await hass.async_block_till_done()
    assert len(asked) == 1
    event = asked[0].data
    assert event["minutes"] == 30 and event["player"] == "GameLedger" and event["device_id"]
    assert set(event) >= {"request_id", "today", "today_limit", "entry_id"}
    assert coordinator.data["screen_time"]["request"]["status"] == "pending"

    # The same request again from the action: no second notification.
    again = await hass.services.async_call(DOMAIN, "request_more_time", {}, blocking=True, return_response=True)
    assert again == {**result, "minutes": 30}
    await hass.async_block_till_done()
    assert len(asked) == 1

    async def answer(context: Context | None = None, **data: Any) -> Any:
        return await hass.services.async_call(
            DOMAIN, "answer_time_request", data, blocking=True, return_response=True, context=context
        )

    child = hass_read_only_user  # not an administrator
    with pytest.raises(Unauthorized):
        await answer(Context(user_id=child.id), request_id=event["request_id"], approve=True)
    with pytest.raises(Unauthorized):
        await answer(Context(user_id="gone"), request_id=event["request_id"], approve=True)
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN, "add_bonus_time", {"minutes": 60}, blocking=True, context=Context(user_id=child.id)
        )
    with pytest.raises(ServiceValidationError):
        await answer(request_id="0000", approve=True)
    reply = await answer(Context(user_id=hass_admin_user.id), request_id=event["request_id"], approve=True, minutes=45)
    assert reply == {"status": "approved", "minutes": 45}
    await hass.async_block_till_done()
    assert answered[0].data["approved"] is True and answered[0].data["minutes"] == 45
    assert coordinator.data["screen_time"]["bonus"] == 45
    assert coordinator.data["screen_time"]["request"]["status"] == "approved"
    line = logbook.describe(asked[0])
    assert line == {"name": "GameLedger", "message": "asked for 30 min more"}
