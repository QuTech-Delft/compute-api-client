"""Module containing the handler for the Quantum Inspire persistent configuration.

The configuration file is shared between the Quantum Inspire CLI and the libraries that use this package, so the models
in this module are the single definition of its contents.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    HttpUrl,
    field_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

Url = Annotated[str, BeforeValidator(lambda value: str(HttpUrl(value)).rstrip("/"))]


# Variables that are alse reused in the SDK
API_SETTINGS_DIR = ".quantuminspire"
API_SETTINGS_FILENAME = "config.json"
API_SETTINGS_PATH = Path.joinpath(Path.home(), API_SETTINGS_DIR, API_SETTINGS_FILENAME)
API_SETTINGS_FILE_MODE = 0o600  # owner read/write only, the file contains tokens
API_SETTINGS_DIR_MODE = 0o700  # owner only
API_SETTINGS_JSON_INDENT = 2

LOOPBACK_HOSTNAMES = ("localhost", "127.0.0.1", "::1")
DEFAULT_HOST = "https://api.quantum-inspire.com"
DEFAULT_WELL_KNOWN_ENDPOINT = (
    "https://auth.qi2.quantum-inspire.com/realms/oidc_production/.well-known/openid-configuration"
)


def write_private_file(path: Path, content: str, encoding: str | None = None) -> None:
    """Write content to a file that only its owner can read and write.

    The permissions are restricted before the content is written, so the content is never readable by other users. The
    parent directory is created if missing and made owner-only as well.

    Args:
        path: The path of the file to write.
        content: The content to write to the file.
        encoding: The encoding of the file. Defaults to the platform default.
    Returns:
        None
    """
    path.parent.mkdir(mode=API_SETTINGS_DIR_MODE, parents=True, exist_ok=True)
    path.parent.chmod(mode=API_SETTINGS_DIR_MODE)
    path.touch(mode=API_SETTINGS_FILE_MODE, exist_ok=True)
    path.chmod(API_SETTINGS_FILE_MODE)
    path.write_text(content, encoding=encoding)


class TokenInfo(BaseModel):
    """A pydantic model for storing all information regarding oauth access and refresh tokens."""

    # Keep fields unknown to this version, so they survive a rewrite of the configuration file
    model_config = ConfigDict(extra="allow")

    access_token: str
    expires_in: int  # [s]
    refresh_token: str
    refresh_expires_in: int | None = None  # [s]
    generated_at: float = Field(default_factory=time.time)

    @property
    def access_expires_at(self) -> float:
        """Unix timestamp containing the time when the access token will expire."""
        return self.generated_at + self.expires_in


class AuthSettings(BaseModel):
    """Pydantic model for storing all auth related settings for a given host."""

    # Keep fields unknown to this version, so they survive a rewrite of the configuration file
    model_config = ConfigDict(extra="allow")

    client_id: str = "compute-job-manager"
    audience: str = "compute-job-manager"
    # Keycloak requires api-access in scope for compute-job-manager audience
    # Auth0 requires offline_access in scope for sending a refresh token
    scope: str = "api-access openid profile email offline_access"
    code_challenge_method: str = "S256"
    code_verifyer_length: int = 64
    well_known_endpoint: Url = DEFAULT_WELL_KNOWN_ENDPOINT
    tokens: TokenInfo | None = None
    team_member_id: int | None = None

    @property
    def owner_id(self) -> int:
        """The team member id to use as owner of the resources created on this host."""
        if self.team_member_id is None:
            raise ValueError("Please set the default team_member_id for this host!")
        return self.team_member_id


class DevOverrides(BaseSettings):
    """Developer-only runtime overrides.

    Read from the environment, never persisted.
    """

    model_config = SettingsConfigDict(env_prefix="QI2_")

    dev_host: Url | None = None  # env var: QI2_DEV_HOST

    @field_validator("dev_host", mode="before")
    @classmethod
    def _add_missing_scheme(cls, value: str | None) -> str | None:
        """Add a scheme to a host given without one.

        Loopback hosts get 'http://', as a local development server rarely serves HTTPS; any other host gets 'https://'.
        """
        if value is None:
            return None
        parsed = urlparse(value)
        if parsed.scheme and parsed.netloc:
            return value
        scheme = "http" if urlparse(f"//{value}").hostname in LOOPBACK_HOSTNAMES else "https"
        return f"{scheme}://{value}"


class ApiSettings(BaseModel):
    """The settings class for the Quantum Inspire persistent configuration."""

    # Keep fields unknown to this version, so they survive a rewrite of the configuration file
    model_config = ConfigDict(extra="allow")

    auths: dict[Url, AuthSettings]
    default_host: Url = DEFAULT_HOST

    def get_host(self) -> Url:
        """The host to connect to: the QI2_DEV_HOST environment variable overrides the default host."""
        return DevOverrides().dev_host or self.default_host

    @property
    def active_auth_settings(self) -> AuthSettings:
        """The auth settings for the host returned by get_host."""
        host = self.get_host()
        if host not in self.auths:
            raise ValueError(f"No settings found for host {host}. Please connect to Quantum Inspire using the CLI.")
        return self.auths[host]

    def store_tokens(self, host: Url, tokens: TokenInfo, path: Path = API_SETTINGS_PATH) -> None:
        """Stores the team_member_id, access and refresh tokens in the config.json file.

        Args:
            host: The hostname of the API for which the tokens are intended.
            tokens: OAuth access and refresh tokens.
            path: The path to the config.json file. Defaults to API_SETTINGS_FILE.
        Returns:
            None
        """
        self.auths[host].tokens = tokens
        self.to_config_file(path)

    def to_config_file(self, path: Path = API_SETTINGS_PATH) -> None:
        """Write the configuration to a file that only its owner can read and write.

        Args:
            path: The path to the config.json file. Defaults to API_SETTINGS_FILE.
        Returns:
            None
        """
        write_private_file(path, self.model_dump_json(indent=API_SETTINGS_JSON_INDENT))

    @classmethod
    def from_config_file(cls, path: Path = API_SETTINGS_PATH) -> ApiSettings:
        """Load the configuration from a file."""
        if not path.is_file():
            raise FileNotFoundError("No configuration file found. Please connect to Quantum Inspire using the CLI.")

        api_settings = path.read_text()
        return cls.model_validate_json(api_settings)
