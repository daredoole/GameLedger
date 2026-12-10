"""Shared base for the screen-time controls: each writes one setting, then refreshes the entities."""

from __future__ import annotations

from typing import Any

from homeassistant.const import EntityCategory

from .entity import GameLedgerEntity


class ScreenTimeControl(GameLedgerEntity):
    """A screen-time setting on the GameLedger device."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: Any, key: str, setting: str | None = None) -> None:
        """The entity key, and the setting it changes when that differs."""
        super().__init__(coordinator, key)
        self.setting_key = setting or key

    @property
    def setting(self) -> Any:
        """The current value of this control's setting."""
        return (self.values.get("screen_time") or {}).get(self.setting_key)

    async def _save(self, value: Any) -> None:
        coordinator = self.coordinator
        await self.hass.async_add_executor_job(lambda: coordinator.store.set_screen_time(**{self.setting_key: value}))
        await coordinator.async_refresh()
