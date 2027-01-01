"""Botões para registrar e desfazer a troca da pastilha."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import CloradorConfigEntry, CloradorCoordinator
from .entity import CloradorEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CloradorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Cria os botões."""
    async_add_entities([ReplaceButton(entry.runtime_data), UndoButton(entry.runtime_data)])


class ReplaceButton(CloradorEntity, ButtonEntity):
    """Troquei a pastilha."""

    def __init__(self, coordinator: CloradorCoordinator) -> None:
        super().__init__(coordinator, "replaced")

    async def async_press(self) -> None:
        """Encerra o ciclo e começa outro."""
        await self.coordinator.async_replace()


class UndoButton(CloradorEntity, ButtonEntity):
    """Desfaz uma troca registrada por engano."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: CloradorCoordinator) -> None:
        super().__init__(coordinator, "undo")

    @property
    def available(self) -> bool:
        """Só há o que desfazer depois de uma troca."""
        return super().available and self.coordinator.state.previous is not None

    async def async_press(self) -> None:
        """Volta ao ciclo anterior."""
        await self.coordinator.async_undo()
