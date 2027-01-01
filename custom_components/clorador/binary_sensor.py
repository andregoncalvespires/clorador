"""Alertas: trocar a pastilha e cloro residual baixo."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import CloradorConfigEntry, CloradorCoordinator, CloradorData
from .entity import CloradorEntity


@dataclass(frozen=True, kw_only=True)
class CloradorBinaryDescription(BinarySensorEntityDescription):
    """Alerta e sua condição."""

    value: Callable[[CloradorData], bool | None]


BINARY_SENSORS = (
    CloradorBinaryDescription(
        key="replace_due",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value=lambda data: data.replace_due,
    ),
    CloradorBinaryDescription(
        key="low_residual",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value=lambda data: data.low_residual,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CloradorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Cria os alertas."""
    async_add_entities(CloradorBinarySensor(entry.runtime_data, d) for d in BINARY_SENSORS)


class CloradorBinarySensor(CloradorEntity, BinarySensorEntity):
    """Um alerta."""

    entity_description: CloradorBinaryDescription

    def __init__(
        self, coordinator: CloradorCoordinator, description: CloradorBinaryDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        """Ligado quando há algo a fazer."""
        return self.entity_description.value(self.coordinator.data)
