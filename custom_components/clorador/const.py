"""Constantes da integração Clorador."""

from homeassistant.const import Platform

DOMAIN = "clorador"
PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.NUMBER, Platform.SENSOR]

CONF_METERS = "meters"
CONF_TABLET_GRAMS = "tablet_grams"
CONF_TABLET_COUNT = "tablet_count"
CONF_AVAILABLE_CHLORINE = "available_chlorine"
CONF_DOSE = "dose"
CONF_KNOWN_YIELD = "known_yield"
CONF_AVERAGE_DAYS = "average_days"
CONF_INITIAL_PERCENT = "initial_percent"

DEFAULTS = {
    CONF_TABLET_GRAMS: 200,
    CONF_TABLET_COUNT: 1,
    CONF_AVAILABLE_CHLORINE: 90,
    CONF_DOSE: 2,
    CONF_AVERAGE_DAYS: 14,
}
