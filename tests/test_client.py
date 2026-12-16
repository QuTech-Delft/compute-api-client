from unittest.mock import MagicMock

import pytest
from pytest_mock import MockerFixture

from qi2_shared.client import Configuration, config, connect
from qi2_shared.settings import ApiSettings, AuthSettings, TokenInfo


@pytest.fixture
def api_settings(auth_settings: AuthSettings, mocker: MockerFixture, monkeypatch: pytest.MonkeyPatch) -> ApiSettings:
    monkeypatch.setattr("qi2_shared.client._config", None)
    api_settings = ApiSettings(auths={"https://host.com": auth_settings}, default_host="https://host.com")
    mocker.patch("qi2_shared.client.ApiSettings.from_config_file", return_value=api_settings)

    return api_settings


def test_connect_no_tokens(api_settings: ApiSettings) -> None:
    # Arrange
    api_settings.auths[api_settings.default_host].tokens = None

    # Act & Assert
    with pytest.raises(ValueError):
        connect()


def test_connect_unknown_dev_host(api_settings: ApiSettings, dev_host: str) -> None:
    # Act & Assert
    with pytest.raises(ValueError, match=dev_host):
        connect()


def test_connect_dev_host(
    api_settings: ApiSettings, auth_settings: AuthSettings, dev_host: str, mocker: MockerFixture
) -> None:
    # Arrange
    api_settings.auths[dev_host] = auth_settings
    session_mock = mocker.patch("qi2_shared.client.OauthDeviceSession")
    identity_provider_mock = mocker.patch("qi2_shared.client.IdentityProvider")

    # Act
    conf = config()

    # Assert
    assert conf.host == dev_host
    session_mock.assert_called_once_with(dev_host, api_settings, identity_provider_mock.return_value)
    identity_provider_mock.assert_called_once_with(auth_settings.well_known_endpoint)


def test_config(api_settings: ApiSettings, mocker: MockerFixture) -> None:
    # Arrange
    session = MagicMock()
    mocker.patch("qi2_shared.client.OauthDeviceSession", return_value=session)
    mocker.patch("qi2_shared.client.IdentityProvider")

    # Act
    conf = config()

    # Assert
    assert conf._oauth_session == session


def test_configuration_auth_settings(token_info: TokenInfo) -> None:
    # Arrange
    session = MagicMock()
    session.refresh.return_value = token_info
    config = Configuration(host="host", oauth_session=session)

    # Act
    config.auth_settings()

    # Assert
    assert config.access_token == token_info.access_token
