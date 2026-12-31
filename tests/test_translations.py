"""Every language must translate the same strings."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

INTEGRATION = Path(__file__).parent.parent / "custom_components/securpost_app"


def _keys(strings: dict[str, Any], prefix: str = "") -> set[str]:
    keys = set()
    for key, value in strings.items():
        path = f"{prefix}{key}"
        keys |= _keys(value, f"{path}.") if isinstance(value, dict) else {path}
    return keys


@pytest.mark.parametrize("language", ["de", "en", "es", "fr", "it", "pt"])
def test_translation_is_complete(language: str) -> None:
    source = json.loads((INTEGRATION / "strings.json").read_text())
    path = INTEGRATION / f"translations/{language}.json"
    assert _keys(json.loads(path.read_text())) == _keys(source)
