"""Diagnostics: the raw devices payload, with anything personal masked.

The API is undocumented, so the payload is what shows new or changed fields.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import TYPE_CHECKING, Any

from .api.errors import SecurpostApiError

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from . import SecurpostConfigEntry

REDACTED = "**REDACTED**"

# Masked whole: these could pass for an enum value or carry coordinates.
PERSONAL_KEYS = frozenset(
    {
        "address",
        "city",
        "country",
        "firstName",
        "lastName",
        "location",
        "name",
        "ownerUser",
        "shareCode",
    }
)
_ENUM_VALUE = re.compile(r"[A-Z]+(_[A-Z]+)*")


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,  # noqa: ARG001
    entry: SecurpostConfigEntry,
) -> dict[str, Any]:
    """Return the current devices payload, masked."""
    try:
        payload = await entry.runtime_data.client.raw_devices()
    except SecurpostApiError as err:
        return {"error": type(err).__name__}
    return {"devices": redact(payload)}


def redact(value: Any) -> Any:  # noqa: ANN401  # decoded JSON is untyped
    """Mask every string that is neither an API enum value nor a date.

    Deny by default, so a personal field added to the API later stays masked.
    """
    if isinstance(value, dict):
        return {
            key: REDACTED if key in PERSONAL_KEYS and item is not None else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str) and not _is_safe(value):
        return REDACTED
    return value


def _is_safe(value: str) -> bool:
    if _ENUM_VALUE.fullmatch(value):
        return True
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    # fromisoformat also accepts bare digits such as "20260908".
    return "T" in value
