from collections.abc import Callable

import pytest

from qi2_shared.settings import AuthSettings, TokenInfo

QI2_DEV_HOST_ENV = "QI2_DEV_HOST"


@pytest.fixture
def token_info() -> TokenInfo:
    return TokenInfo(
        access_token="access_token",
        expires_in=100,
        refresh_token="refresh_token",
        refresh_expires_in=1000,
        generated_at=1,
    )


@pytest.fixture
def auth_settings(token_info: TokenInfo) -> AuthSettings:
    return AuthSettings(
        client_id="client_id",
        code_challenge_method="code_challenge_method",
        code_verifyer_length=1,
        well_known_endpoint="https://host.com/well-known-endpoint",
        tokens=token_info,
        team_member_id=1,
    )


@pytest.fixture(autouse=True)
def no_dev_host(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(QI2_DEV_HOST_ENV, raising=False)


@pytest.fixture
def set_dev_host(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    def _set_dev_host(host: str) -> None:
        monkeypatch.setenv(QI2_DEV_HOST_ENV, host)

    return _set_dev_host


@pytest.fixture
def dev_host(set_dev_host: Callable[[str], None]) -> str:
    host = "https://dev.host.com"
    set_dev_host(host)
    return host
