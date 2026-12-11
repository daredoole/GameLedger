"""Coordinator that hands the store's entity snapshot to sensors."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import CONF_WORKDAY, DOMAIN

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
        self.workday: str | None = entry.options.get(CONF_WORKDAY)  # options changes reload the entry

    async def _async_update_data(self) -> dict[str, Any]:
        self.store.free_today = free_day(self.hass, self.workday)
        return await self.hass.async_add_executor_job(self.store.sensor_snapshot)


def free_day(hass: HomeAssistant, workday: str | None) -> bool | None:
    """Whether today is a day off by the workday sensor (off on weekends and holidays); None without one."""
    state = hass.states.get(workday) if workday else None
    if state is None or state.state not in ("on", "off"):
        return None
    return state.state == "off"
