"""The API client on its own, for answers the integration must refuse."""

from __future__ import annotations

from typing import TYPE_CHECKING

import httpx
import pytest

from custom_components.securpost_app.api import create_http_client
from custom_components.securpost_app.api.auth import SecurpostAuth
from custom_components.securpost_app.api.client import SecurpostAppClient
from custom_components.securpost_app.api.errors import (
    SecurpostApiError,
    SecurpostAuthError,
    SecurpostRateLimitError,
)

from .fake_api import COOKIE, EMAIL, PASSWORD

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from .fake_api import FakeSecurpost


@pytest.fixture
async def auth(securpost: FakeSecurpost) -> AsyncGenerator[SecurpostAuth]:  # noqa: ARG001
    async with create_http_client() as http:
        yield SecurpostAuth(http)


@pytest.fixture
def client(auth: SecurpostAuth) -> SecurpostAppClient:
    auth.restore(COOKIE, "tok-stored")
    return SecurpostAppClient(auth._http, auth)  # noqa: SLF001


async def test_sign_in_over_a_stale_cookie(auth: SecurpostAuth) -> None:
    auth.restore(COOKIE, "stale")
    assert await auth.sign_in(EMAIL, PASSWORD) is None
    assert auth.session_cookie == (COOKIE, "tok-abc")


async def test_cookie_without_origin_is_refused(securpost: FakeSecurpost) -> None:
    """Regression: this is what broke setup in Home Assistant."""
    async with securpost.client(base_url="https://api.securpost.app") as http:
        auth = SecurpostAuth(http)
        auth.restore(COOKIE, "stale")
        with pytest.raises(SecurpostAuthError, match="Origin"):
            await auth.sign_in(EMAIL, PASSWORD)


@pytest.mark.parametrize("answer", [500, b"<html>", httpx.ConnectError("down")])
async def test_sign_in_failure_is_not_a_bad_password(
    auth: SecurpostAuth, securpost: FakeSecurpost, answer: int | bytes | Exception
) -> None:
    securpost.broken["/sign-in/email"] = answer
    with pytest.raises(SecurpostApiError) as error:
        await auth.sign_in(EMAIL, PASSWORD)
    assert not isinstance(error.value, SecurpostAuthError)


@pytest.mark.parametrize("answer", [b"", b"[]", b"{}"])
async def test_sign_in_without_a_session(
    auth: SecurpostAuth, securpost: FakeSecurpost, answer: bytes
) -> None:
    securpost.broken["/sign-in/email"] = answer
    with pytest.raises(SecurpostAuthError, match="no session cookie"):
        await auth.sign_in(EMAIL, PASSWORD)


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (401, SecurpostAuthError),
        (403, SecurpostAuthError),
        (429, SecurpostRateLimitError),
        (404, SecurpostApiError),
        (500, SecurpostApiError),
        (httpx.ReadTimeout("slow"), SecurpostApiError),
        (b"<html>", SecurpostApiError),
        (b"[]", SecurpostApiError),
        (b'{"userDevices": [{}], "deviceHistories": [{}]}', SecurpostApiError),
    ],
)
async def test_bad_answers(
    client: SecurpostAppClient,
    securpost: FakeSecurpost,
    answer: int | bytes | Exception,
    error: type[Exception],
) -> None:
    securpost.broken = {"/user-devices": answer, "/history": answer}
    with pytest.raises(error):
        await client.list_devices()
    with pytest.raises(error):
        await client.list_history("dev-1")


async def test_history_is_newest_first(
    client: SecurpostAppClient, securpost: FakeSecurpost
) -> None:
    securpost.history.reverse()
    history = await client.list_history("dev-1")
    assert [event.id for event in history] == ["ev-9", "ev-8", "ev-7"]
