"""Ajustes dos alertas e medições feitas à mão."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import CloradorConfigEntry, CloradorCoordinator
from .entity import CloradorEntity

# A chave é o nome do campo em coordinator.Settings.
NUMBERS = (
    NumberEntityDescription(
        key="residual",
        native_min_value=0,
        native_max_value=10,
        native_step=0.1,
        native_unit_of_measurement="mg/L",
    ),
    NumberEntityDescription(
        key="leftover",
        native_min_value=0,
        native_max_value=95,
        native_step=5,
        native_unit_of_measurement=PERCENTAGE,
    ),
    NumberEntityDescription(
        key="alert_percent",
        native_min_value=0,
        native_max_value=90,
        native_step=1,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.CONFIG,
    ),
    NumberEntityDescription(
        key="alert_days",
        native_min_value=0,
        native_max_value=60,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.DAYS,
        entity_category=EntityCategory.CONFIG,
    ),
    NumberEntityDescription(
        key="min_residual",
        native_min_value=0,
        native_max_value=5,
        native_step=0.1,
        native_unit_of_measurement="mg/L",
        entity_category=EntityCategory.CONFIG,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CloradorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Cria os números."""
    async_add_entities(CloradorNumber(entry.runtime_data, d) for d in NUMBERS)


class CloradorNumber(CloradorEntity, NumberEntity):
    """Um ajuste guardado pela integração."""

    _attr_mode = NumberMode.BOX

    def __init__(
        self, coordinator: CloradorCoordinator, description: NumberEntityDescription
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        """Valor atual."""
        return getattr(self.coordinator.settings, self.entity_description.key)

    async def async_set_native_value(self, value: float) -> None:
        """Guarda o novo valor."""
        self.coordinator.async_set_setting(self.entity_description.key, value)
