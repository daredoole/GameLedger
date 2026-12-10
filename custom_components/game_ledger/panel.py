"""The GameLedger sidebar panel and dashboard cards."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN, PANEL_ELEMENT, PANEL_URL, STATIC_URL, VERSION

FRONTEND_DIR = Path(__file__).parent / "frontend"
STATIC_REGISTERED = f"{DOMAIN}_static_registered"
CARDS_URL = f"{STATIC_URL}/game-ledger-cards.js?v={VERSION}"
CARDS_REGISTERED = f"{DOMAIN}_cards_registered"


async def _async_serve_frontend(hass: HomeAssistant) -> None:
    """Serve the frontend folder (panel and cards) once."""
    if not hass.data.get(STATIC_REGISTERED):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), cache_headers=False)]
        )
        hass.data[STATIC_REGISTERED] = True


async def async_register_cards(hass: HomeAssistant) -> None:
    """Load the dashboard cards on every dashboard, with no resource to add by hand."""
    await _async_serve_frontend(hass)
    if not hass.data.get(CARDS_REGISTERED):
        frontend.add_extra_js_url(hass, CARDS_URL)
        hass.data[CARDS_REGISTERED] = True


@callback
def async_unregister_cards(hass: HomeAssistant) -> None:
    """Stop loading the cards."""
    if hass.data.pop(CARDS_REGISTERED, False):
        frontend.remove_extra_js_url(hass, CARDS_URL)


async def async_register_panel(hass: HomeAssistant) -> None:
    """Serve the panel module and add the sidebar entry."""
    await _async_serve_frontend(hass)
    if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
        return
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=PANEL_ELEMENT,
        sidebar_title="Games",
        sidebar_icon="mdi:controller",
        module_url=f"{STATIC_URL}/game-ledger-panel.js?v={VERSION}",
        embed_iframe=True,
        require_admin=False,
    )


@callback
def async_unregister_panel(hass: HomeAssistant) -> None:
    """Remove the sidebar entry."""
    if PANEL_URL in hass.data.get(frontend.DATA_PANELS, {}):
        frontend.async_remove_panel(hass, PANEL_URL)
