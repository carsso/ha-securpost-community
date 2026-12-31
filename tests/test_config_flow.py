"""Signing in from the Home Assistant interface."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import httpx
import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from custom_components.securpost_app.const import DOMAIN

from .fake_api import CODE, COOKIE, EMAIL, PASSWORD, FakeSecurpost

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .conftest import MockConfigEntry

GOOD = {"email": EMAIL, "password": PASSWORD}


async def _start(hass: HomeAssistant) -> dict[str, Any]:
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


async def _submit(
    hass: HomeAssistant, form: dict[str, Any], values: dict[str, str]
) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_configure(form["flow_id"], values)
    await hass.async_block_till_done()
    return result


async def test_sign_in(hass: HomeAssistant, securpost: FakeSecurpost) -> None:
    form = await _start(hass)
    assert (form["type"], form["step_id"]) == (FlowResultType.FORM, "user")

    form = await _submit(hass, form, {**GOOD, "password": "bad"})
    assert form["errors"] == {"base": "invalid_auth"}

    securpost.broken["/sign-in/email"] = httpx.ConnectError("down")
    form = await _submit(hass, form, GOOD)
    assert form["errors"] == {"base": "cannot_connect"}

    securpost.broken.clear()
    result = await _submit(hass, form, GOOD)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == EMAIL
    assert result["data"] == {
        **GOOD,
        "session_cookie_name": COOKIE,
        "session_token": "tok-abc",
    }


@pytest.mark.parametrize("mode", ["totp", "otp"])
async def test_two_factor(
    hass: HomeAssistant, securpost: FakeSecurpost, mode: str
) -> None:
    securpost.two_factor = mode
    form = await _submit(hass, await _start(hass), GOOD)
    assert form["step_id"] == "two_factor"

    form = await _submit(hass, form, {"code": "000000"})
    assert form["errors"] == {"base": "invalid_code"}

    securpost.broken[f"/verify-{mode}"] = 500
    form = await _submit(hass, form, {"code": CODE})
    assert form["errors"] == {"base": "cannot_connect"}

    securpost.broken.clear()
    result = await _submit(hass, form, {"code": CODE})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["session_token"] == "tok-2fa"
    # A second email would invalidate the code the user is typing.
    assert securpost.calls("/send-otp") == 1


async def test_password_changed_before_the_code(
    hass: HomeAssistant, securpost: FakeSecurpost
) -> None:
    securpost.two_factor = "totp"
    form = await _submit(hass, await _start(hass), GOOD)
    securpost.password = "changed"
    form = await _submit(hass, form, {"code": CODE})
    assert (form["step_id"], form["errors"]) == ("user", {"base": "invalid_auth"})


async def test_two_factor_disabled_before_the_code(
    hass: HomeAssistant, securpost: FakeSecurpost
) -> None:
    securpost.two_factor = "totp"
    form = await _submit(hass, await _start(hass), GOOD)
    securpost.two_factor = None
    result = await _submit(hass, form, {"code": CODE})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_only_one_account(hass: HomeAssistant, loaded: MockConfigEntry) -> None:  # noqa: ARG001
    result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_reauth(
    hass: HomeAssistant, loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    securpost.password = "changed"
    form = await loaded.start_reauth_flow(hass)
    assert form["step_id"] == "reauth_confirm"
    assert [str(key) for key in form["data_schema"].schema] == ["password"]

    form = await _submit(hass, form, {"password": "bad"})
    assert form["errors"] == {"base": "invalid_auth"}

    result = await _submit(hass, form, {"password": "changed"})
    assert result["reason"] == "reauth_successful"
    assert loaded.data == {
        "email": EMAIL,
        "password": "changed",
        "session_cookie_name": COOKIE,
        "session_token": "tok-abc",
    }


async def test_reauth_without_a_stored_email(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    hass.config_entries.async_update_entry(entry, data={})
    form = await entry.start_reauth_flow(hass)
    assert [str(key) for key in form["data_schema"].schema] == ["email", "password"]
    result = await _submit(hass, form, GOOD)
    assert result["reason"] == "reauth_successful"
