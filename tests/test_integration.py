"""Integração rodando dentro do Home Assistant."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.clorador.const import DEFAULTS, DOMAIN

A, B = "sensor.valvula_1", "sensor.valvula_2"
OPTIONS = {"meters": [A, B], **DEFAULTS}


def meter(hass: HomeAssistant, entity_id: str, value: Any, unit: str = "m³") -> None:
    hass.states.async_set(entity_id, str(value), {"unit_of_measurement": unit})


async def setup(hass: HomeAssistant, initial: int = 100, **options: Any) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Clorador",
        data={"initial_percent": initial},
        options={**OPTIONS, **options},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def value(hass: HomeAssistant, entry: MockConfigEntry, platform: str, key: str) -> str:
    return hass.states.get(entity(hass, entry, platform, key)).state


def entity(hass: HomeAssistant, entry: MockConfigEntry, platform: str, key: str) -> str:
    found = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
    assert found
    return found


async def press(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> None:
    await hass.services.async_call(
        "button", "press", {"entity_id": entity(hass, entry, "button", key)}, blocking=True
    )


async def set_number(hass: HomeAssistant, entry: MockConfigEntry, key: str, number: float) -> None:
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity(hass, entry, "number", key), "value": number},
        blocking=True,
    )


async def test_soma_valvulas_com_unidades_diferentes(hass: HomeAssistant) -> None:
    meter(hass, A, 10)
    meter(hass, B, 5000, "L")
    entry = await setup(hass)
    assert value(hass, entry, "sensor", "remaining_percent") == "100.0"
    meter(hass, A, 19)
    meter(hass, B, 14000, "L")
    await hass.async_block_till_done()
    assert float(value(hass, entry, "sensor", "treated_volume")) == 18
    assert float(value(hass, entry, "sensor", "remaining_percent")) == 80
    assert value(hass, entry, "sensor", "replace_on") == "unknown"


async def test_previsao_alerta_troca_e_desfazer(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2027-01-01T15:00:00+00:00")
    meter(hass, A, 0)
    meter(hass, B, 0)
    entry = await setup(hass)
    for day in range(1, 11):
        freezer.tick(timedelta(days=1))
        meter(hass, A, day * 6)
        await hass.async_block_till_done()
    assert float(value(hass, entry, "sensor", "daily_average")) == 6
    assert float(value(hass, entry, "sensor", "days_left")) == 5
    assert value(hass, entry, "sensor", "replace_on") == "2027-01-16"
    assert value(hass, entry, "binary_sensor", "replace_due") == "on"

    await set_number(hass, entry, "alert_days", 2)
    assert value(hass, entry, "binary_sensor", "replace_due") == "off"

    await press(hass, entry, "replaced")
    capacity = hass.states.get(entity(hass, entry, "sensor", "capacity"))
    assert float(capacity.state) == 60
    assert capacity.attributes["origem"] == "aprendido"
    assert float(value(hass, entry, "sensor", "remaining_percent")) == 100

    await press(hass, entry, "undo")
    assert float(value(hass, entry, "sensor", "treated_volume")) == 60
    assert float(value(hass, entry, "sensor", "capacity")) == 90
    assert value(hass, entry, "button", "undo") == "unavailable"


async def test_vazao_constante_conta_sem_nova_leitura(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    meter(hass, A, 20, "L/min")
    entry = await setup(hass, meters=[A])
    for _ in range(12):
        freezer.tick(timedelta(minutes=5, seconds=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert float(value(hass, entry, "sensor", "treated_volume")) == pytest.approx(1.2, rel=0.02)


async def test_recarregar_mantem_estado_e_conta_o_intervalo(hass: HomeAssistant) -> None:
    meter(hass, A, 10)
    meter(hass, B, 0)
    entry = await setup(hass)
    meter(hass, A, 12)
    await hass.async_block_till_done()
    await set_number(hass, entry, "alert_percent", 30)
    assert await hass.config_entries.async_unload(entry.entry_id)
    hass.states.async_set(A, "unavailable")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert float(value(hass, entry, "sensor", "treated_volume")) == 2
    meter(hass, A, 15)
    await hass.async_block_till_done()
    assert float(value(hass, entry, "sensor", "treated_volume")) == 5
    assert float(value(hass, entry, "number", "alert_percent")) == 30


async def test_pastilha_ja_em_uso(hass: HomeAssistant) -> None:
    entry = await setup(hass, initial=40)
    assert float(value(hass, entry, "sensor", "remaining_percent")) == 40
    assert value(hass, entry, "sensor", "last_replacement") == "unknown"
    await press(hass, entry, "replaced")
    assert float(value(hass, entry, "sensor", "capacity")) == 90


async def test_cloro_residual(hass: HomeAssistant) -> None:
    entry = await setup(hass)
    assert value(hass, entry, "binary_sensor", "low_residual") == "unknown"
    await set_number(hass, entry, "residual", 0.2)
    assert value(hass, entry, "binary_sensor", "low_residual") == "on"
    await set_number(hass, entry, "residual", 1)
    assert value(hass, entry, "binary_sensor", "low_residual") == "off"
    await press(hass, entry, "replaced")
    assert value(hass, entry, "binary_sensor", "low_residual") == "unknown"


async def test_fluxo_e_opcoes(hass: HomeAssistant) -> None:
    meter(hass, A, 1)
    meter(hass, B, 20, "°C")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    form = {"name": "Poço", "initial_percent": 100, **OPTIONS}
    for meters, error in (([], "no_meters"), ([A, B], "invalid_unit")):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**form, "meters": meters}
        )
        assert result["errors"] == {"meters": error}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**form, "meters": [A]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    entry = result["result"]
    assert entry.title == "Poço"
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**OPTIONS, "meters": [A], "known_yield": 120}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert float(value(hass, entry, "sensor", "capacity")) == 120


async def test_remover_apaga_historico(hass: HomeAssistant, hass_storage: dict[str, Any]) -> None:
    entry = await setup(hass)
    await press(hass, entry, "replaced")
    assert f"{DOMAIN}.{entry.entry_id}" in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert f"{DOMAIN}.{entry.entry_id}" not in hass_storage
