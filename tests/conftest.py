"""Fixtures: a fake Securpost API and the integration set up against it."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from custom_components.securpost_app import api
from custom_components.securpost_app.const import DOMAIN

from .fake_api import COOKIE, EMAIL, PASSWORD, FakeSecurpost

try:
    from pytest_homeassistant.common import MockConfigEntry
except ImportError:  # the minimum Home Assistant predates the official package
    from pytest_homeassistant_custom_component.common import MockConfigEntry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from this repository."""


@pytest.fixture
def securpost(monkeypatch: pytest.MonkeyPatch) -> FakeSecurpost:
    """Replace the network with a fake Securpost API."""
    fake = FakeSecurpost()
    monkeypatch.setattr(api, "httpx", SimpleNamespace(AsyncClient=fake.client))
    return fake


@pytest.fixture
def entry(hass: HomeAssistant, securpost: FakeSecurpost) -> MockConfigEntry:  # noqa: ARG001
    """Return a config entry that is added but not set up."""
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        title=EMAIL,
        data={
            "email": EMAIL,
            "password": PASSWORD,
            "session_cookie_name": COOKIE,
            "session_token": "tok-stored",
        },
    )
    config_entry.add_to_hass(hass)
    return config_entry


@pytest.fixture
async def loaded(hass: HomeAssistant, entry: MockConfigEntry) -> MockConfigEntry:
    """Return a config entry that is set up."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
