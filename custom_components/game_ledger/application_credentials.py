"""Microsoft OAuth endpoints for GameLedger Xbox accounts."""

from homeassistant.components.application_credentials import AuthorizationServer
from homeassistant.core import HomeAssistant

from .const import MICROSOFT_OAUTH


async def async_get_authorization_server(hass: HomeAssistant) -> AuthorizationServer:
    """Use personal Microsoft accounts for Xbox Live."""
    return AuthorizationServer(authorize_url=f"{MICROSOFT_OAUTH}/authorize", token_url=f"{MICROSOFT_OAUTH}/token")
