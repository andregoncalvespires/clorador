"""Sensores de consumo e previsão da pastilha."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import CloradorConfigEntry, CloradorCoordinator
from .entity import CloradorEntity


@dataclass(frozen=True, kw_only=True)
class CloradorSensorDescription(SensorEntityDescription):
    """Sensor e de onde vem o valor."""

    value: Callable[[CloradorCoordinator], float | date | datetime | None]
    attributes: Callable[[CloradorCoordinator], dict[str, Any]] | None = None


def _yield_attributes(coordinator: CloradorCoordinator) -> dict[str, Any]:
    return {
        "origem": {
            "learned": "aprendido",
            "informed": "informado",
            "theoretical": "teórico",
        }[coordinator.data.yield_source],
        "trocas": [asdict(cycle) for cycle in coordinator.state.history],
    }


SENSORS = (
    CloradorSensorDescription(
        key="remaining_percent",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=lambda c: c.data.forecast.percent,
    ),
    CloradorSensorDescription(
        key="replace_on",
        device_class=SensorDeviceClass.DATE,
        value=lambda c: c.data.replace_on,
    ),
    CloradorSensorDescription(
        key="days_left",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value=lambda c: c.data.forecast.days,
    ),
    CloradorSensorDescription(
        key="treated_volume",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        value=lambda c: c.data.forecast.consumed,
    ),
    CloradorSensorDescription(
        key="remaining_volume",
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda c: c.data.forecast.remaining,
    ),
    CloradorSensorDescription(
        key="daily_average",
        native_unit_of_measurement="m³/d",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value=lambda c: c.data.forecast.average,
    ),
    CloradorSensorDescription(
        key="last_replacement",
        device_class=SensorDeviceClass.TIMESTAMP,
        # Pastilha já em uso na instalação: a data real da troca é desconhecida.
        value=lambda c: None if c.state.estimated else c.state.cycle_start,
    ),
    CloradorSensorDescription(
        key="capacity",
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=1,
        value=lambda c: c.data.forecast.capacity,
        attributes=_yield_attributes,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CloradorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Cria os sensores."""
    async_add_entities(CloradorSensor(entry.runtime_data, d) for d in SENSORS)


class CloradorSensor(CloradorEntity, SensorEntity):
    """Um valor calculado."""

    entity_description: CloradorSensorDescription
    _unrecorded_attributes = frozenset({"trocas"})

    def __init__(
        self, coordinator: CloradorCoordinator, description: CloradorSensorDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | date | datetime | None:
        """Valor atual."""
        value = self.entity_description.value(self.coordinator)
        return round(value, 3) if isinstance(value, float) else value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Histórico de trocas, no sensor de rendimento."""
        attributes = self.entity_description.attributes
        return attributes(self.coordinator) if attributes else None
