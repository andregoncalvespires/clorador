"""Entidade base: tudo pertence ao dispositivo do clorador."""

from __future__ import annotations

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import CloradorCoordinator


class CloradorEntity(CoordinatorEntity[CloradorCoordinator]):
    """Entidade de um clorador."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: CloradorCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{key}"
        self._attr_device_info = coordinator.device_info
