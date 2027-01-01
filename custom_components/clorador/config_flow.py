"""Fluxo de configuração: medidores e pastilha."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector

from .const import (
    CONF_AVAILABLE_CHLORINE,
    CONF_AVERAGE_DAYS,
    CONF_DOSE,
    CONF_INITIAL_PERCENT,
    CONF_KNOWN_YIELD,
    CONF_METERS,
    CONF_TABLET_COUNT,
    CONF_TABLET_GRAMS,
    DEFAULTS,
    DOMAIN,
)
from .coordinator import is_supported_unit


def _number(
    minimum: float, maximum: float, step: float, unit: str | None = None
) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(
        min=minimum, max=maximum, step=step, mode=selector.NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


def options_schema(defaults: Mapping[str, Any]) -> dict[Any, Any]:
    """Campos que podem ser alterados depois."""

    def required(key: str) -> vol.Required:
        return vol.Required(key, default=defaults.get(key, DEFAULTS[key]))

    return {
        vol.Required(CONF_METERS, default=defaults.get(CONF_METERS, [])): selector.EntitySelector(
            selector.EntitySelectorConfig(domain="sensor", multiple=True)
        ),
        required(CONF_TABLET_GRAMS): _number(1, 5000, 1, "g"),
        required(CONF_TABLET_COUNT): _number(1, 50, 1),
        required(CONF_AVAILABLE_CHLORINE): _number(1, 100, 1, "%"),
        required(CONF_DOSE): _number(0.1, 10, 0.1, "mg/L"),
        vol.Optional(
            CONF_KNOWN_YIELD, description={"suggested_value": defaults.get(CONF_KNOWN_YIELD)}
        ): _number(0.1, 100000, 0.1, "m³"),
        required(CONF_AVERAGE_DAYS): _number(1, 60, 1, "d"),
    }


def user_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    """Campos da primeira configuração."""
    return vol.Schema(
        {
            vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, "Clorador")): (
                selector.TextSelector()
            ),
            **options_schema(defaults),
            vol.Required(
                CONF_INITIAL_PERCENT, default=defaults.get(CONF_INITIAL_PERCENT, 100)
            ): _number(0, 100, 5, "%"),
        }
    )


def validate(hass: HomeAssistant, user_input: Mapping[str, Any]) -> dict[str, str]:
    """Exige ao menos um medidor, todos com unidade de volume ou de vazão."""
    meters = user_input[CONF_METERS]
    if not meters:
        return {CONF_METERS: "no_meters"}
    registry = er.async_get(hass)
    for entity_id in meters:
        state = hass.states.get(entity_id)
        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if state else None
        if unit is None and (entity := registry.async_get(entity_id)):
            unit = entity.unit_of_measurement
        if not is_supported_unit(unit):
            return {CONF_METERS: "invalid_unit"}
    return {}


class CloradorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Uma entrada por clorador."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Medidores, pastilha e quanto resta dela hoje."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate(self.hass, user_input)
            if not errors:
                options = dict(user_input)
                name = options.pop(CONF_NAME)
                initial = options.pop(CONF_INITIAL_PERCENT)
                return self.async_create_entry(
                    title=name, data={CONF_INITIAL_PERCENT: initial}, options=options
                )
        return self.async_show_form(
            step_id="user", data_schema=user_schema(user_input or {}), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> CloradorOptionsFlow:
        """Opções do clorador."""
        return CloradorOptionsFlow()


class CloradorOptionsFlow(OptionsFlow):
    """Altera medidores e pastilha sem perder o histórico."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Mesmos campos da configuração inicial."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate(self.hass, user_input)
            if not errors:
                return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(options_schema(user_input or self.config_entry.options)),
            errors=errors,
        )
