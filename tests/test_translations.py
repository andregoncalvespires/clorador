"""Garante que as traduções cobrem tudo o que o código expõe."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from custom_components.clorador.binary_sensor import BINARY_SENSORS
from custom_components.clorador.config_flow import options_schema, user_schema
from custom_components.clorador.number import NUMBERS
from custom_components.clorador.sensor import SENSORS

INTEGRATION = Path(__file__).parents[1] / "custom_components" / "clorador"


def load(name: str) -> dict[str, Any]:
    return json.loads((INTEGRATION / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("lang", ["en", "pt-BR"])
def test_traducoes(lang: str) -> None:
    data = load(f"translations/{lang}.json")
    expected = {
        "sensor": {d.key for d in SENSORS},
        "binary_sensor": {d.key for d in BINARY_SENSORS},
        "number": {d.key for d in NUMBERS},
        "button": {"replaced", "undo"},
    }
    assert {platform: set(items) for platform, items in data["entity"].items()} == expected
    user = {key.schema for key in user_schema({}).schema}
    options = {key.schema for key in options_schema({})}
    assert set(data["config"]["step"]["user"]["data"]) == user
    assert set(data["options"]["step"]["init"]["data"]) == options
    for flow in ("config", "options"):
        assert set(data[flow]["error"]) == {"no_meters", "invalid_unit"}


def test_icones_existem() -> None:
    entity = load("translations/en.json")["entity"]
    for platform, items in load("icons.json")["entity"].items():
        assert set(items) <= set(entity[platform])
