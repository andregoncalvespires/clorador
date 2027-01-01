"""Cálculo puro do consumo da pastilha, sem dependência do Home Assistant.

Volumes em m³, vazões em m³/h, massas em g.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from statistics import median
from typing import Any

LEARN_CYCLES = 3
HISTORY_LIMIT = 24
KEEP_DAYS = 60
# Abaixo desta fração do rendimento esperado a troca não ensina nada (toque acidental).
MIN_LEARN_FRACTION = 0.1
MAX_LEARN_LEFTOVER = 80.0
# Queda maior que 10% no totalizador é reinício; menor é oscilação de leitura.
RESET_RATIO = 0.9
# Totalizadores acima disto não voltam ao valor antigo em uma única leitura após reiniciar.
GLITCH_MIN = 1.0


@dataclass
class VolumeMeter:
    """Converte leituras de um totalizador em incrementos."""

    last: float | None = None
    before_reset: float | None = None

    def update(self, value: float) -> float:
        """Recebe a leitura atual e devolve quantos m³ passaram."""
        if value < 0:
            return 0.0
        if self.last is None:
            self.last = value
            return 0.0
        if value < self.last:
            if value >= self.last * RESET_RATIO:
                return 0.0
            self.before_reset = self.last
            self.last = value
            # O que já foi medido depois do reinício também é consumo. Mas uma queda
            # parcial pode ser só leitura ruim, então só conta se for pequena.
            return value if value < GLITCH_MIN else 0.0
        before, self.before_reset = self.before_reset, None
        delta = value - self.last
        if before is not None and before >= GLITCH_MIN and value >= before:
            # Caiu e voltou ao patamar anterior: a queda era leitura falsa.
            delta = value - before
        self.last = value
        return delta


@dataclass
class FlowMeter:
    """Integra uma vazão no tempo (valor anterior mantido até a próxima leitura)."""

    rate: float | None = None
    since: datetime | None = None

    def update(self, rate: float | None, now: datetime) -> float:
        """Recebe a vazão atual (None = indisponível) e devolve os m³ desde a última."""
        volume = 0.0
        if self.rate and self.since is not None and now > self.since:
            volume = self.rate * (now - self.since).total_seconds() / 3600
        self.rate = max(rate, 0.0) if rate is not None else None
        self.since = now
        return volume


@dataclass
class Cycle:
    """Uma carga de pastilha já trocada."""

    start: str
    end: str
    volume: float
    grams: float
    leftover: float
    learned: float | None  # m³ por grama; None quando o ciclo não serve para aprender


@dataclass
class TabletState:
    """Tudo o que precisa sobreviver a um reinício."""

    cycle_start: datetime
    tracking_start: datetime
    consumed: float = 0.0
    # Ciclo que começou com a pastilha já usada: o volume é estimado e não ensina.
    estimated: bool = False
    daily: dict[str, float] = field(default_factory=dict)
    history: list[Cycle] = field(default_factory=list)
    previous: dict[str, Any] | None = None

    def add(self, volume: float, today: date) -> None:
        """Soma água tratada ao ciclo e ao dia."""
        if volume <= 0:
            return
        self.consumed += volume
        key = today.isoformat()
        self.daily[key] = self.daily.get(key, 0.0) + volume
        oldest = (today - timedelta(days=KEEP_DAYS)).isoformat()
        self.daily = {day: value for day, value in self.daily.items() if day >= oldest}

    def learned_per_gram(self) -> float | None:
        """Mediana das últimas trocas, em m³ por grama de pastilha."""
        values = [c.learned for c in self.history if c.learned is not None]
        return median(values[-LEARN_CYCLES:]) if values else None

    def replace(self, now: datetime, grams: float, expected: float, leftover: float) -> None:
        """Registra a troca da pastilha e começa um ciclo novo."""
        used = 1 - leftover / 100
        useful = (
            not self.estimated
            and leftover <= MAX_LEARN_LEFTOVER
            and self.consumed >= expected * used * MIN_LEARN_FRACTION
            and self.consumed > 0
        )
        self.previous = {
            "cycle_start": self.cycle_start.isoformat(),
            "consumed": self.consumed,
            "estimated": self.estimated,
        }
        self.history.append(
            Cycle(
                start=self.cycle_start.isoformat(),
                end=now.isoformat(),
                volume=round(self.consumed, 3),
                grams=grams,
                leftover=leftover,
                learned=self.consumed / used / grams if useful else None,
            )
        )
        del self.history[:-HISTORY_LIMIT]
        self.cycle_start = now
        self.consumed = 0.0
        self.estimated = False

    def undo(self) -> bool:
        """Desfaz a última troca; a água que passou depois dela volta ao ciclo."""
        if self.previous is None:
            return False
        self.cycle_start = datetime.fromisoformat(self.previous["cycle_start"])
        self.consumed += self.previous["consumed"]
        self.estimated = self.previous["estimated"]
        self.previous = None
        if self.history:
            self.history.pop()
        return True

    def daily_average(self, now: datetime, window: int) -> float | None:
        """Consumo médio em m³/dia; None até completar um dia de medição."""
        elapsed = (now - self.tracking_start).total_seconds() / 86400
        if elapsed < 1:
            return None
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today_fraction = (now - midnight).total_seconds() / 86400
        first = (now.date() - timedelta(days=window)).isoformat()
        total = sum(value for day, value in self.daily.items() if day >= first)
        return total / min(elapsed, window + today_fraction)

    def to_dict(self) -> dict[str, Any]:
        """Formato gravado em disco."""
        data = asdict(self)
        data["cycle_start"] = self.cycle_start.isoformat()
        data["tracking_start"] = self.tracking_start.isoformat()
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TabletState:
        """Recupera o estado gravado."""
        return cls(
            **{
                **data,
                "cycle_start": datetime.fromisoformat(data["cycle_start"]),
                "tracking_start": datetime.fromisoformat(data["tracking_start"]),
                "history": [Cycle(**cycle) for cycle in data["history"]],
            }
        )


def theoretical_yield(grams: float, available_percent: float, dose: float) -> float:
    """Rendimento teórico em m³: g de cloro ativo ÷ dose (mg/L equivale a g/m³)."""
    return grams * available_percent / 100 / dose


@dataclass(frozen=True)
class Forecast:
    """Situação atual da pastilha."""

    consumed: float
    capacity: float
    remaining: float
    percent: float
    average: float | None
    days: float | None


def forecast(consumed: float, capacity: float, average: float | None) -> Forecast:
    """Quanto resta e por quantos dias, no ritmo médio de consumo."""
    remaining = max(capacity - consumed, 0.0)
    if remaining == 0:
        days: float | None = 0.0
    else:
        days = remaining / average if average else None
    return Forecast(consumed, capacity, remaining, remaining / capacity * 100, average, days)
