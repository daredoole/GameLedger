"""Coordinator that hands the store's entity snapshot to sensors."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from .ledger import Ledger
    from .store import Store

_LOGGER = logging.getLogger(__name__)


class GameLedgerCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Refreshes entity values every minute and after each sync."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, store: Store, ledger: Ledger) -> None:
        """Read from the store; the ledger does the network work."""
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=timedelta(minutes=1))
        self.store, self.ledger = store, ledger

    async def _async_update_data(self) -> dict[str, Any]:
        return await self.hass.async_add_executor_job(self.store.sensor_snapshot)
