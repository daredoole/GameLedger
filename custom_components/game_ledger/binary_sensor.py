"""GameLedger "playing" binary sensors."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PSN, STEAM, XBOX
from .entity import GameLedgerEntity

if TYPE_CHECKING:
    from . import GameLedgerConfigEntry


async def async_setup_entry(
    hass: HomeAssistant, entry: GameLedgerConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """One overall sensor, plus one per source that reports live presence."""
    coordinator = entry.runtime_data.coordinator
    ledger = entry.runtime_data.ledger
    entities = [PlayingSensor(coordinator)]
    entities += [PlayingSensor(coordinator, s) for s in (STEAM, XBOX, PSN) if getattr(ledger, s) is not None]
    async_add_entities(entities)


class PlayingSensor(GameLedgerEntity, BinarySensorEntity):
    """On while a game is running."""

    def __init__(self, coordinator: object, source: str | None = None) -> None:
        """Overall or per source."""
        super().__init__(coordinator, "playing", source)  # type: ignore[arg-type]

    @property
    def is_on(self) -> bool:
        """Whether a game is running."""
        return bool(self.values.get("playing"))
