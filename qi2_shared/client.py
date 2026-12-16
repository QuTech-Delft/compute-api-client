from typing import Any

import compute_api_client
from qi2_shared.authentication import IdentityProvider, OauthDeviceSession
from qi2_shared.settings import ApiSettings


class Configuration(compute_api_client.Configuration):  # type: ignore[misc]
    """Original Configuration class in compute_api_client does not handle refreshing bearer tokens, so we need to add
    some functionality."""

    def __init__(self, host: str, oauth_session: OauthDeviceSession, **kwargs: Any):
        self._oauth_session = oauth_session
        super().__init__(host=host, **kwargs)

    def auth_settings(self) -> Any:
        token_info = self._oauth_session.refresh()
        self.access_token = token_info.access_token
        return super().auth_settings()


_config: Configuration | None = None


def connect() -> None:
    """Set connection configuration for the Quantum Inspire API.

    Call after logging in with the CLI. Will remove old configuration. Connects to the default host, unless overridden
    by the QI2_DEV_HOST environment variable.
    """
    global _config
    settings = ApiSettings.from_config_file()
    host = settings.get_host()
    auth_settings = settings.active_auth_settings

    if auth_settings.tokens is None:
        raise ValueError(f"No access token found for host {host}. Please connect to Quantum Inspire using the CLI.")

    _config = Configuration(
        host=host,
        oauth_session=OauthDeviceSession(host, settings, IdentityProvider(auth_settings.well_known_endpoint)),
    )


def config() -> Configuration:
    if _config is None:
        connect()

    assert _config is not None
    return _config
