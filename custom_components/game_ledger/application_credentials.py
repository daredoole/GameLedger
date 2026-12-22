"""Microsoft OAuth endpoints for GameLedger Xbox accounts."""

from homeassistant.components.application_credentials import AuthorizationServer
from homeassistant.core import HomeAssistant


async def async_get_authorization_server(hass: HomeAssistant) -> AuthorizationServer:
    """Use personal Microsoft accounts for Xbox Live."""
    base = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
    return AuthorizationServer(authorize_url=f"{base}/authorize", token_url=f"{base}/token")
