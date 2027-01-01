"""Acompanha os medidores e mantém a previsão da pastilha."""

from __future__ import annotations

import logging
import math
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import VolumeConverter, VolumeFlowRateConverter

from .const import (
    CONF_AVAILABLE_CHLORINE,
    CONF_AVERAGE_DAYS,
    CONF_DOSE,
    CONF_INITIAL_PERCENT,
    CONF_KNOWN_YIELD,
    CONF_METERS,
    CONF_TABLET_COUNT,
    CONF_TABLET_GRAMS,
    DOMAIN,
)
from .core import FlowMeter, Forecast, TabletState, VolumeMeter, forecast, theoretical_yield

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
SAVE_DELAY = 30
UPDATE_INTERVAL = timedelta(minutes=5)

type CloradorConfigEntry = ConfigEntry[CloradorCoordinator]


def storage_key(entry_id: str) -> str:
    """Arquivo em .storage de uma entrada."""
    return f"{DOMAIN}.{entry_id}"


def is_supported_unit(unit: str | None) -> bool:
    """Volume acumulado ou vazão instantânea."""
    return unit in VolumeConverter.VALID_UNITS or unit in VolumeFlowRateConverter.VALID_UNITS


@dataclass
class Settings:
    """Ajustes feitos pelas entidades number."""

    alert_percent: float = 15.0
    alert_days: float = 5.0
    min_residual: float = 0.5
    residual: float | None = None
    leftover: float = 0.0


@dataclass(frozen=True)
class CloradorData:
    """O que as entidades mostram."""

    forecast: Forecast
    yield_source: str
    replace_on: date | None
    replace_due: bool
    low_residual: bool | None


class CloradorCoordinator(DataUpdateCoordinator[CloradorData]):
    """Um clorador: soma os medidores e prevê a troca."""

    config_entry: CloradorConfigEntry

    def __init__(self, hass: HomeAssistant, entry: CloradorConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=UPDATE_INTERVAL,
        )
        self.settings = Settings()
        self.state: TabletState
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, storage_key(entry.entry_id)
        )
        self._volumes: dict[str, VolumeMeter] = {}
        self._flows: dict[str, FlowMeter] = {}
        self._warned: set[str] = set()
        self.device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )

    # --- configuração ----------------------------------------------------------

    @property
    def meters(self) -> list[str]:
        """Medidores cuja água é somada."""
        return self.config_entry.options[CONF_METERS]

    @property
    def grams(self) -> float:
        """Massa da carga completa de pastilhas."""
        options = self.config_entry.options
        return options[CONF_TABLET_GRAMS] * options[CONF_TABLET_COUNT]

    def capacity(self) -> tuple[float, str]:
        """Rendimento da carga em m³ e de onde ele veio."""
        learned = self.state.learned_per_gram()
        if learned is not None:
            return learned * self.grams, "learned"
        options = self.config_entry.options
        if known := options.get(CONF_KNOWN_YIELD):
            return known, "informed"
        return (
            theoretical_yield(self.grams, options[CONF_AVAILABLE_CHLORINE], options[CONF_DOSE]),
            "theoretical",
        )

    # --- ciclo de vida ---------------------------------------------------------

    async def async_setup(self) -> None:
        """Recupera o estado gravado e passa a ouvir os medidores."""
        now = dt_util.now()
        stored = await self._store.async_load()
        if stored:
            self.state = TabletState.from_dict(stored["state"])
            self.settings = Settings(**stored["settings"])
            self._volumes = {
                entity_id: VolumeMeter(**meter)
                for entity_id, meter in stored["volumes"].items()
                if entity_id in self.meters
            }
        else:
            self.state = TabletState(cycle_start=now, tracking_start=now)
            percent = self.config_entry.data.get(CONF_INITIAL_PERCENT, 100)
            if percent < 100:
                self.state.consumed = self.capacity()[0] * (1 - percent / 100)
                self.state.estimated = True
        self._read_all()
        self._schedule_save()
        self.config_entry.async_on_unload(
            async_track_state_change_event(self.hass, self.meters, self._meter_changed)
        )

    async def async_save(self) -> None:
        """Grava imediatamente."""
        await self._store.async_save(self._serialize())

    def _serialize(self) -> dict[str, Any]:
        return {
            "state": self.state.to_dict(),
            "settings": asdict(self.settings),
            "volumes": {entity_id: asdict(meter) for entity_id, meter in self._volumes.items()},
        }

    @callback
    def _schedule_save(self) -> None:
        self._store.async_delay_save(self._serialize, SAVE_DELAY)

    # --- medição ---------------------------------------------------------------

    @callback
    def _meter_changed(self, event: Event[EventStateChangedData]) -> None:
        self._read(event.data["entity_id"], event.data["new_state"])
        self.publish()

    def _read_all(self) -> None:
        for entity_id in self.meters:
            self._read(entity_id, self.hass.states.get(entity_id))

    def _read(self, entity_id: str, state: State | None) -> None:
        """Transforma a leitura de um medidor em m³ do ciclo."""
        now = dt_util.now()
        value = _number(state)
        if value is None or state is None:
            if flow := self._flows.get(entity_id):
                self.state.add(flow.update(None, now), now.date())
            return
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
        if unit in VolumeConverter.VALID_UNITS:
            volume = VolumeConverter.convert(value, unit, UnitOfVolume.CUBIC_METERS)
            added = self._volumes.setdefault(entity_id, VolumeMeter()).update(volume)
        elif unit in VolumeFlowRateConverter.VALID_UNITS:
            rate = VolumeFlowRateConverter.convert(
                value, unit, UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR
            )
            added = self._flows.setdefault(entity_id, FlowMeter()).update(rate, now)
        else:
            if entity_id not in self._warned:
                self._warned.add(entity_id)
                _LOGGER.warning("Medidor %s ignorado: unidade %s não suportada", entity_id, unit)
            return
        self.state.add(added, now.date())

    async def _async_update_data(self) -> CloradorData:
        self._read_all()
        self._schedule_save()
        return self._compute()

    @callback
    def publish(self) -> None:
        """Recalcula, atualiza as entidades e agenda a gravação."""
        self._schedule_save()
        self.async_set_updated_data(self._compute())

    def _compute(self) -> CloradorData:
        now = dt_util.now()
        capacity, source = self.capacity()
        average = self.state.daily_average(now, int(self.config_entry.options[CONF_AVERAGE_DAYS]))
        result = forecast(self.state.consumed, capacity, average)
        replace_on = None
        # Previsões de muitos anos só indicam que quase não houve consumo.
        if result.days is not None and result.days < 3650:
            replace_on = now.date() + timedelta(days=math.floor(result.days))
        settings = self.settings
        return CloradorData(
            forecast=result,
            yield_source=source,
            replace_on=replace_on,
            replace_due=result.percent <= settings.alert_percent
            or (result.days is not None and result.days <= settings.alert_days),
            low_residual=(
                None if settings.residual is None else settings.residual < settings.min_residual
            ),
        )

    # --- ações -----------------------------------------------------------------

    async def async_replace(self) -> None:
        """Pastilha trocada agora."""
        self._read_all()
        self.state.replace(dt_util.now(), self.grams, self.capacity()[0], self.settings.leftover)
        self.settings.leftover = 0.0
        self.settings.residual = None
        self.publish()
        await self.async_save()

    async def async_undo(self) -> None:
        """Desfaz a última troca registrada."""
        if self.state.undo():
            self.publish()
            await self.async_save()

    @callback
    def async_set_setting(self, key: str, value: float) -> None:
        """Ajuste vindo de uma entidade number."""
        setattr(self.settings, key, value)
        self.publish()


def _number(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    return value if math.isfinite(value) else None
