"""Profile pictures: an account's own, another account's, or an uploaded one."""

from __future__ import annotations

import base64
from typing import Any

import pytest
import voluptuous as vol

from custom_components.game_ledger.const import CONF_IDLE_MINUTES, CONF_PERSON, CONF_SHOW_PANEL, EPIC, STEAM, XBOX
from custom_components.game_ledger.store import Store
from custom_components.game_ledger.websocket_api import AVATAR_MAX, avatar_image

from .conftest import setup

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 32).decode()
JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"\0" * 32).decode()
WEBP = "data:image/webp;base64," + base64.b64encode(b"RIFF\0\0\0\0WEBPVP8 " + b"\0" * 32).decode()
STEAM_PIC = "https://avatars.steamstatic.com/a.jpg"
XBOX_PIC = "https://images-eds-ssl.xboxlive.com/b.png"


def test_pictures_follow_the_choice(store: Store):
    store.set_profile(STEAM, "Ledger", STEAM_PIC)
    store.set_profile(XBOX, "Tester", XBOX_PIC)
    store.set_profile(EPIC, "Ledger")  # Epic has no picture
    own = store.profiles()
    assert own[EPIC]["avatar_url"] is None and own[EPIC]["avatar"] is None
    assert own[STEAM] | {"updated": 0} == {
        "platform": STEAM,
        "name": "Ledger",
        "avatar_url": STEAM_PIC,
        "own_avatar_url": STEAM_PIC,
        "avatar": None,
        "score": None,
        "updated": 0,
    }

    borrowed = store.set_avatar(EPIC, use=XBOX)
    assert borrowed[EPIC]["avatar_url"] == XBOX_PIC and borrowed[EPIC]["avatar"] == XBOX
    assert borrowed[EPIC]["own_avatar_url"] is None
    assert store.summary()["profiles"][EPIC]["avatar_url"] == XBOX_PIC

    uploaded = store.set_avatar(STEAM, image=PNG)
    assert uploaded[STEAM]["avatar_url"] == PNG and uploaded[STEAM]["avatar"] == "upload"
    assert uploaded[STEAM]["own_avatar_url"] == STEAM_PIC

    # An account borrowed from that has no picture: its own stays.
    store.set_avatar(XBOX, use="psn")
    assert store.profiles()[XBOX]["avatar_url"] == XBOX_PIC
    # Its own again, and choosing itself is the same.
    assert store.set_avatar(EPIC)[EPIC]["avatar_url"] is None
    assert store.set_avatar(XBOX, use=XBOX)[XBOX]["avatar"] is None

    # A picture chosen before the account's profile is known is listed anyway.
    assert store.set_avatar("gog", image=JPEG)["gog"] == {
        "platform": "gog",
        "name": None,
        "avatar_url": JPEG,
        "own_avatar_url": None,
        "avatar": "upload",
        "score": None,
    }


def test_only_real_pictures_are_taken():
    for good in (PNG, JPEG, WEBP):
        assert avatar_image(good) == good
    svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg onload='alert(1)'/>").decode()
    for bad in (
        svg,
        "https://example.invalid/x.png",
        PNG.replace("image/png", "image/jpeg"),  # says JPEG, is PNG
        "data:image/webp;base64," + base64.b64encode(b"RIFF\0\0\0\0AVI " + b"\0" * 8).decode(),
        "data:image/png;base64,iVBORw0K===",
        "data:image/png;base64,iVBORw0Ka",  # bad padding
        "data:image/png;base64,iVBOR w0K",
        "data:image/png;base64," + "A" * AVATAR_MAX,
        None,
        5,
    ):
        with pytest.raises(vol.Invalid):
            avatar_image(bad)


async def call(ws: Any, **msg: Any) -> dict[str, Any]:
    await ws.send_json_auto_id({"type": "game_ledger/set_avatar", **msg})
    return await ws.receive_json()


async def test_choosing_from_the_panel(
    hass, deps, clients, hass_ws_client, hass_read_only_user, hass_read_only_access_token, hass_admin_user
):
    entry = await setup(hass, options={CONF_SHOW_PANEL: True, CONF_IDLE_MINUTES: 10, CONF_PERSON: "person.alex"})
    store = entry.runtime_data.store
    await hass.async_add_executor_job(store.set_profile, STEAM, "Ledger", STEAM_PIC)
    admin = await hass_ws_client(hass)
    member = await hass_ws_client(hass, hass_read_only_access_token)

    reply = await call(admin, platform=EPIC, use=STEAM)
    assert reply["success"] and reply["result"]["profiles"][EPIC]["avatar_url"] == STEAM_PIC
    reply = await call(admin, platform=EPIC, image=PNG)
    assert reply["result"]["profiles"][EPIC]["avatar"] == "upload"
    assert (await call(admin, platform=EPIC))["result"]["profiles"][EPIC]["avatar"] is None

    # Checked before anything is stored.
    for bad in (
        {"platform": "nope"},
        {"platform": EPIC, "use": "nope"},
        {"platform": EPIC, "use": STEAM, "image": PNG},
    ):
        assert (await call(admin, **bad))["error"]["code"] == "invalid_format"
    assert (await call(admin, platform=EPIC, image="data:image/svg+xml;base64,PHN2Zz4="))["error"]["code"] == (
        "invalid_format"
    )

    # A linked player's pictures are theirs (or an admin's).
    hass.states.async_set("person.alex", "home", {"user_id": hass_admin_user.id})
    assert (await call(member, platform=EPIC, use=STEAM))["error"]["code"] == "unauthorized"
    hass.states.async_set("person.alex", "home", {"user_id": hass_read_only_user.id})
    assert (await call(member, platform=EPIC, use=STEAM))["success"]
