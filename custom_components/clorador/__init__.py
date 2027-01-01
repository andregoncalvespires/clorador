"""Clorador: vida útil da pastilha de cloro pelo consumo de água."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import PLATFORMS
from .coordinator import (
    STORAGE_VERSION,
    CloradorConfigEntry,
    CloradorCoordinator,
    storage_key,
)


async def async_setup_entry(hass: HomeAssistant, entry: CloradorConfigEntry) -> bool:
    """Configura um clorador."""
    coordinator = CloradorCoordinator(hass, entry)
    await coordinator.async_setup()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CloradorConfigEntry) -> bool:
    """Descarrega um clorador."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_save()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: CloradorConfigEntry) -> None:
    """Apaga o histórico junto com o clorador."""
    await Store(hass, STORAGE_VERSION, storage_key(entry.entry_id)).async_remove()


async def _async_reload(hass: HomeAssistant, entry: CloradorConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
