"""Cálculo puro."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from custom_components.clorador.core import (
    FlowMeter,
    TabletState,
    VolumeMeter,
    forecast,
    theoretical_yield,
)

T0 = datetime.fromisoformat("2027-01-01T12:00:00-03:00")


def run(values: list[float]) -> float:
    meter = VolumeMeter()
    return sum(meter.update(value) for value in values)


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([100, 101, 103], 3),
        ([100, 99.99, 101], 1),  # oscilação não é reinício
        ([100, 101, 0, 101.5], 1.5),  # zero falso no meio
        ([100, 50, 101], 1),  # leitura parcial falsa
        ([100, 101, 0, 0.2, 0.5], 1.5),  # medidor trocado
        ([0, 0.05, 0, 0.06], 0.11),  # válvula que zera a cada uso
        ([0, 0.05, 0.02, 0.06], 0.11),
        ([5, -1, 6], 1),
    ],
)
def test_totalizador(values: list[float], expected: float) -> None:
    assert run(values) == pytest.approx(expected)


def test_vazao_integrada_e_pausa_quando_indisponivel() -> None:
    meter = FlowMeter()
    assert meter.update(1.2, T0) == 0
    assert meter.update(0.6, T0 + timedelta(minutes=10)) == pytest.approx(0.2)
    assert meter.update(None, T0 + timedelta(minutes=20)) == pytest.approx(0.1)
    assert meter.update(1.2, T0 + timedelta(hours=5)) == 0


def test_rendimento_teorico() -> None:
    assert theoretical_yield(200, 90, 2) == pytest.approx(90)


def state(consumed: float = 0) -> TabletState:
    return TabletState(cycle_start=T0, tracking_start=T0, consumed=consumed)


def test_aprende_descontando_a_sobra() -> None:
    tablet = state(60)
    tablet.replace(T0, grams=200, expected=90, leftover=25)
    assert tablet.learned_per_gram() == pytest.approx(80 / 200)
    assert tablet.consumed == 0


def test_mediana_das_tres_ultimas() -> None:
    tablet = state()
    for volume in (300, 80, 100, 90):
        tablet.consumed = volume
        tablet.replace(T0, 200, 90, 0)
    assert tablet.learned_per_gram() == pytest.approx(90 / 200)


@pytest.mark.parametrize(("consumed", "estimated"), [(0, False), (2, False), (80, True)])
def test_troca_que_nao_ensina(consumed: float, estimated: bool) -> None:
    tablet = state(consumed)
    tablet.estimated = estimated
    tablet.replace(T0, 200, 90, 0)
    assert tablet.learned_per_gram() is None


def test_desfazer_preserva_agua_que_passou_depois() -> None:
    tablet = state(40)
    tablet.replace(T0 + timedelta(days=3), 200, 90, 0)
    tablet.add(1, T0.date())
    assert tablet.undo()
    assert tablet.consumed == 41
    assert tablet.cycle_start == T0
    assert tablet.history == []
    assert not tablet.undo()


def test_media_diaria() -> None:
    tablet = state()
    for day in range(31):
        tablet.add(1.0 if day < 20 else 2.0, (T0 + timedelta(days=day)).date())
    assert tablet.daily_average(T0 + timedelta(hours=23), 14) is None
    end = T0 + timedelta(days=30, hours=11, minutes=59)
    assert tablet.daily_average(end, 7) == pytest.approx(2, rel=0.01)


def test_media_logo_apos_instalar() -> None:
    tablet = state()
    tablet.add(3, T0.date())
    assert tablet.daily_average(T0 + timedelta(days=2), 14) == pytest.approx(1.5)


def test_previsao() -> None:
    result = forecast(60, 90, 1.5)
    assert (result.remaining, result.days) == (30, 20)
    assert result.percent == pytest.approx(33.33, abs=0.01)
    assert forecast(10, 90, 0).days is None
    assert forecast(95, 90, 1).days == 0
    assert forecast(95, 90, 1).percent == 0


def test_ida_e_volta_do_disco() -> None:
    tablet = state(50)
    tablet.add(1, T0.date())
    tablet.replace(T0, 200, 90, 0)
    assert TabletState.from_dict(tablet.to_dict()) == tablet
