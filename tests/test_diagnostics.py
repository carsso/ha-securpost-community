"""Diagnostics must stay useful without leaking anything personal."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from custom_components.securpost_app.diagnostics import (
    REDACTED,
    async_get_config_entry_diagnostics,
    redact,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .conftest import MockConfigEntry
    from .fake_api import FakeSecurpost


async def test_dump(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    dump = await async_get_config_entry_diagnostics(hass, loaded)
    text = json.dumps(dump)
    for leak in ("dev-1", "Front door", "ABC123", "example.com", "ev-9", "/media"):
        assert leak not in text

    history = dump["devices"]["userDevices"][0]["lastHistory"]
    assert history["trigger"] == "DETECTION"
    assert history["createdAt"] == "2026-09-08T09:00:00+00:00"
    assert history["battery"] == {"level": 87, "low": False}


def test_unknown_fields_keep_their_name_not_their_text() -> None:
    assert redact(
        {
            "onboardingActions": [{"type": "INSTALL_ANTENNA"}],
            "location": {"latitude": 48.85},
            "ownerUser": {"lastName": "DOE"},
            "newField": "12 rue Exemple",
            "phone": "0600000000",
            "code": "20260908",
            "name": None,
        }
    ) == {
        "onboardingActions": [{"type": "INSTALL_ANTENNA"}],
        "location": REDACTED,
        "ownerUser": REDACTED,
        "newField": REDACTED,
        "phone": REDACTED,
        "code": REDACTED,
        "name": None,
    }


async def test_api_failure_is_reported_without_its_text(
    hass: HomeAssistant, loaded: MockConfigEntry, securpost: FakeSecurpost
) -> None:
    securpost.broken["/user-devices"] = 500
    dump = await async_get_config_entry_diagnostics(hass, loaded)
    assert dump == {"error": "SecurpostApiError"}
