"""Who may change a player's own notes (status, rating, notes and price)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_PERSON


async def may_change_notes(hass: HomeAssistant, entry: ConfigEntry, user_id: str | None) -> bool:
    """A player linked to a person is that person's (or an admin's); an unlinked one is the household's.

    Without a user (an automation, a script or Home Assistant itself) the change is allowed: whoever set
    that up is already trusted with it.
    """
    if user_id is None:
        return True
    person = hass.states.get(entry.options.get(CONF_PERSON) or "")
    owner = person.attributes.get("user_id") if person else None
    if not owner or owner == user_id:
        return True
    user = await hass.auth.async_get_user(user_id)
    return bool(user and user.is_admin)
