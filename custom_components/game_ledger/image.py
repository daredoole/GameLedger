"""GameLedger image: the cover of the game being played now."""

from __future__ import annotations

from ipaddress import ip_address
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import GameLedgerEntity

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry
    from .coordinator import GameLedgerCoordinator

PARALLEL_UPDATES = 0  # the cover is fetched only when it changes
LOCAL_SUFFIXES = (".local", ".lan", ".home", ".internal", ".localhost", ".home.arpa")


async def async_setup_entry(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the cover image."""
    async_add_entities([NowPlayingCover(hass, entry.runtime_data.coordinator)])


def _safe(url: object) -> str | None:
    """Home Assistant fetches the cover itself: only from a public https address, never a local one."""
    if not isinstance(url, str):
        return None
    try:
        host = urlsplit(url).hostname if urlsplit(url).scheme == "https" else None
    except ValueError:
        return None
    if not host or "." not in host or host.endswith(LOCAL_SUFFIXES):
        return None
    try:
        ip_address(host)
    except ValueError:
        return url  # a name, not an address
    return None


class NowPlayingCover(GameLedgerEntity, ImageEntity):
    """The now-playing game's cover art; no image while nothing is played."""

    def __init__(self, hass: HomeAssistant, coordinator: GameLedgerCoordinator) -> None:
        """On the GameLedger device."""
        GameLedgerEntity.__init__(self, coordinator, "cover")
        ImageEntity.__init__(self, hass, verify_ssl=True)
        self._attr_image_url = _safe(self.values.get("cover"))
        self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        url = _safe(self.values.get("cover"))
        if url != self._attr_image_url:
            self._attr_image_url = url
            self._cached_image = None
            self._attr_image_last_updated = dt_util.utcnow()
        super()._handle_coordinator_update()
