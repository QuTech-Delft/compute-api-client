import json
from collections.abc import Callable
from pathlib import Path
from stat import S_IMODE

import pytest

from qi2_shared.settings import (
    API_SETTINGS_DIR_MODE,
    API_SETTINGS_FILE_MODE,
    DEFAULT_HOST,
    ApiSettings,
    AuthSettings,
    DevOverrides,
    TokenInfo,
)


def test_store_tokens(auth_settings: AuthSettings, tmpdir: str) -> None:
    # Arrange
    host = "https://host.com"
    api_settings = ApiSettings(auths={host: auth_settings}, default_host=host)
    stored_tokens_path = Path(tmpdir.join("tokens.json"))

    # Act
    assert auth_settings.tokens is not None
    api_settings.store_tokens(host=host, tokens=auth_settings.tokens, path=stored_tokens_path)

    # Assert
    assert api_settings == api_settings.model_validate_json(stored_tokens_path.read_text())


def test_api_settings_read_file(auth_settings: AuthSettings, tmpdir: str) -> None:
    # Arrange
    settings_file = Path(tmpdir.join("config.json"))
    host = "https://host.com"
    settings_stored = ApiSettings(auths={host: auth_settings}, default_host=host)
    settings_file.write_text(settings_stored.model_dump_json())

    # Act
    settings_read = ApiSettings.from_config_file(path=settings_file)

    # Assert
    assert settings_stored == settings_read


def test_api_settings_no_configuration_file(tmpdir: str) -> None:
    # Arrange
    settings_file = Path(tmpdir.join("non-existent.json"))

    # Act & Assert
    with pytest.raises(FileNotFoundError):
        ApiSettings.from_config_file(path=settings_file)


def test_store_tokens_creates_private_config(auth_settings: AuthSettings, token_info: TokenInfo, tmpdir: str) -> None:
    # Arrange
    host = "https://host.com"
    auth_settings.tokens = None
    api_settings = ApiSettings(auths={host: auth_settings}, default_host=host)
    config_path = Path(tmpdir.join(".quantuminspire")) / "config.json"

    # Act
    api_settings.store_tokens(host=host, tokens=token_info, path=config_path)

    # Assert
    assert api_settings.auths[host].tokens == token_info
    assert ApiSettings.from_config_file(config_path) == api_settings
    assert S_IMODE(config_path.stat().st_mode) == API_SETTINGS_FILE_MODE
    assert S_IMODE(config_path.parent.stat().st_mode) == API_SETTINGS_DIR_MODE


def test_store_tokens_restricts_existing_config(
    auth_settings: AuthSettings, token_info: TokenInfo, tmpdir: str
) -> None:
    # Arrange
    host = "https://host.com"
    api_settings = ApiSettings(auths={host: auth_settings}, default_host=host)
    config_path = Path(tmpdir.join(".quantuminspire")) / "config.json"
    config_path.parent.mkdir(mode=0o755)
    config_path.write_text(api_settings.model_dump_json())
    config_path.chmod(0o644)

    # Act
    api_settings.store_tokens(host=host, tokens=token_info, path=config_path)

    # Assert
    assert ApiSettings.from_config_file(config_path) == api_settings
    assert S_IMODE(config_path.stat().st_mode) == API_SETTINGS_FILE_MODE
    assert S_IMODE(config_path.parent.stat().st_mode) == API_SETTINGS_DIR_MODE


def test_store_tokens_keeps_fields_written_by_other_versions(
    auth_settings: AuthSettings, token_info: TokenInfo, tmpdir: str
) -> None:
    # Arrange
    host = "https://host.com"
    config = ApiSettings(auths={host: auth_settings}, default_host=host).model_dump()
    config["unknown"] = "top"
    config["auths"][host]["audience"] = "custom-audience"
    config["auths"][host]["unknown"] = "auth"
    config["auths"][host]["tokens"]["unknown"] = "tokens"
    config_path = Path(tmpdir.join("config.json"))
    config_path.write_text(json.dumps(config))
    api_settings = ApiSettings.from_config_file(config_path)

    # Act
    api_settings.store_tokens(host=host, tokens=token_info, path=config_path)

    # Assert
    stored = json.loads(config_path.read_text())
    assert stored["unknown"] == "top"
    assert stored["auths"][host]["audience"] == "custom-audience"
    assert stored["auths"][host]["unknown"] == "auth"
    assert "unknown" not in stored["auths"][host]["tokens"]  # replaced by the new tokens


def test_api_settings_read_file_with_defaults(tmpdir: str) -> None:
    # Arrange
    settings_file = Path(tmpdir.join("config.json"))
    settings_file.write_text(json.dumps({"auths": {}}))

    # Act
    settings_read = ApiSettings.from_config_file(path=settings_file)

    # Assert
    assert settings_read.default_host == DEFAULT_HOST
    assert not settings_read.auths


def test_get_host_default(auth_settings: AuthSettings) -> None:
    # Arrange
    host = "https://host.com"
    api_settings = ApiSettings(auths={host: auth_settings}, default_host=host)

    # Act & Assert
    assert api_settings.get_host() == host
    assert api_settings.active_auth_settings == auth_settings


def test_get_host_dev_override(auth_settings: AuthSettings, dev_host: str) -> None:
    # Arrange
    host = "https://host.com"
    dev_auth_settings = AuthSettings(client_id="dev_client_id")
    api_settings = ApiSettings(auths={host: auth_settings, dev_host: dev_auth_settings}, default_host=host)

    # Act & Assert
    assert api_settings.get_host() == dev_host
    assert api_settings.active_auth_settings == dev_auth_settings


def test_active_auth_settings_unknown_host(auth_settings: AuthSettings, dev_host: str) -> None:
    # Arrange
    host = "https://host.com"
    api_settings = ApiSettings(auths={host: auth_settings}, default_host=host)

    # Act & Assert
    with pytest.raises(ValueError, match=dev_host):
        _ = api_settings.active_auth_settings


@pytest.mark.parametrize(
    "dev_host, expected",
    [
        ("localhost:8000", "http://localhost:8000"),
        ("127.0.0.1:5000", "http://127.0.0.1:5000"),
        ("[::1]:8000", "http://[::1]:8000"),
        ("example.com", "https://example.com"),
        ("http://example.com", "http://example.com"),
    ],
)
def test_dev_overrides_adds_missing_scheme(set_dev_host: Callable[[str], None], dev_host: str, expected: str) -> None:
    # Arrange
    set_dev_host(dev_host)

    # Act & Assert
    assert DevOverrides().dev_host == expected


def test_owner_id(auth_settings: AuthSettings) -> None:
    # Act & Assert
    assert auth_settings.owner_id == auth_settings.team_member_id


def test_owner_id_not_set(auth_settings: AuthSettings) -> None:
    # Arrange
    auth_settings.team_member_id = None

    # Act & Assert
    with pytest.raises(ValueError):
        _ = auth_settings.owner_id
