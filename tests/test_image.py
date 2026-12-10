"""The now-playing cover image."""

from __future__ import annotations

from http import HTTPStatus

from homeassistant.helpers import entity_registry as er
import httpx
import pytest
import respx

from custom_components.game_ledger.image import _safe

from .conftest import setup

COVER = "https://cdn.example.com/covers/ember-vale.jpg"
OTHER = "https://cdn.example.com/covers/quiet-harbor.jpg"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def image_id(hass, entry) -> str:
    entity_id = er.async_get(hass).async_get_entity_id("image", "game_ledger", f"{entry.entry_id}_cover")
    assert entity_id
    return entity_id


@pytest.mark.parametrize(
    ("url", "safe"),
    [
        (COVER, True),
        ("http://cdn.example.com/a.jpg", False),
        ("https://192.168.0.10/a.jpg", False),
        ("https://[::1]/a.jpg", False),
        ("https://localhost/a.jpg", False),
        ("https://nas.local/a.jpg", False),
        ("https://router.home.arpa/a.jpg", False),
        ("https://[bad/a.jpg", False),
        ("file:///etc/passwd", False),
        (None, False),
        (["https://cdn.example.com/a.jpg"], False),
    ],
)
def test_only_public_https_covers_are_fetched(url, safe):
    assert _safe(url) == (url if safe else None)


async def test_the_cover_follows_the_game_being_played(hass, deps, clients, hass_client, clock):
    entry = await setup(hass)
    coordinator = entry.runtime_data.coordinator
    entity_id = image_id(hass, entry)
    client = await hass_client()
    first = hass.states.get(entity_id).state

    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(COVER).mock(
            return_value=httpx.Response(200, content=PNG, headers={"content-type": "image/png"})
        )
        mock.get(OTHER).mock(return_value=httpx.Response(200, content=PNG, headers={"content-type": "image/png"}))

        clock.tick(5)
        coordinator.async_set_updated_data({**coordinator.data, "cover": COVER})
        await hass.async_block_till_done()
        state = hass.states.get(entity_id)
        assert state.state != first
        response = await client.get(hass.states.get(entity_id).attributes["entity_picture"])
        assert response.status == HTTPStatus.OK and await response.read() == PNG
        await client.get(hass.states.get(entity_id).attributes["entity_picture"])
        assert route.call_count == 1  # kept until the cover changes

        # The same cover again: nothing changes.
        coordinator.async_set_updated_data({**coordinator.data, "cover": COVER})
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state == state.state

        clock.tick(5)
        coordinator.async_set_updated_data({**coordinator.data, "cover": OTHER})
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state != state.state
        await client.get(hass.states.get(entity_id).attributes["entity_picture"])
        assert mock.calls.last.request.url == OTHER

    # Nothing played (or an address it must not fetch): no image.
    coordinator.async_set_updated_data({**coordinator.data, "cover": "https://10.0.0.1/x.jpg"})
    await hass.async_block_till_done()
    response = await client.get(hass.states.get(entity_id).attributes["entity_picture"])
    assert response.status == HTTPStatus.INTERNAL_SERVER_ERROR
