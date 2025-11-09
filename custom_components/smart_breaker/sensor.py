import base64
from typing import Optional

import voluptuous as vol
from homeassistant.const import (
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.components.sensor import (
    SensorEntity,
    PLATFORM_SCHEMA,
    SensorDeviceClass,
    SensorStateClass,
)
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.restore_state import RestoreEntity

CONF_NAME = "name"
CONF_SOURCES = "sources"
CONF_FALLBACKS = "fallbacks"
CONF_FRIENDLY_NAMES = "friendly_names"

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_SOURCES): {
            vol.Required("voltage"): cv.entity_id,
            vol.Required("current"): cv.entity_id,
            vol.Required("power"): cv.entity_id,
            vol.Required("voltage_threshold"): cv.entity_id,
            vol.Required("current_threshold"): cv.entity_id,
            vol.Required("leakage_limit"): cv.entity_id,
            vol.Required("temperature_threshold"): cv.entity_id,
        },
        vol.Optional(CONF_FALLBACKS, default={}): {
            vol.Optional("voltage_threshold"): cv.entity_id,
            vol.Optional("current_threshold"): cv.entity_id,
            vol.Optional("leakage_limit"): cv.entity_id,
            vol.Optional("temperature_threshold"): cv.entity_id,
        },
        vol.Optional(CONF_FRIENDLY_NAMES, default={}): {
            vol.Optional("voltage"): cv.string,
            vol.Optional("current"): cv.string,
            vol.Optional("power"): cv.string,
            vol.Optional("power_factor"): cv.string,
            vol.Optional("over_voltage_threshold"): cv.string,
            vol.Optional("under_voltage_threshold"): cv.string,
            vol.Optional("current_threshold"): cv.string,
            vol.Optional("leakage_current_limit"): cv.string,
            vol.Optional("temperature_threshold"): cv.string,
        },
    }
)


def _to_bytes(s):
    if not s or s.lower() in ("unknown", "unavailable", "none", "null"):
        return None
    try:
        return base64.b64decode(s)
    except Exception:
        return None


def _head_int(b64s, n):
    data = _to_bytes(b64s)
    if data is None or len(data) < n:
        return None
    return int.from_bytes(data[:n], "big")


def _slice_int(b64s, total_len, start, end):
    data = _to_bytes(b64s)
    if data is None or len(data) < end:
        return None
    data = data[:total_len]
    if len(data) < end:
        return None
    return int.from_bytes(data[start:end], "big")


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    name = config[CONF_NAME]  # e.g. "main breaker"
    src = config[CONF_SOURCES]
    fb = config.get(CONF_FALLBACKS, {})
    friendly = config.get(CONF_FRIENDLY_NAMES, {})

    class DecodeModel:
        def __init__(self):
            self.raw = {}

        def _get(self, entity_id, fb_id=None):
            st = hass.states.get(entity_id)
            v = st and st.state
            if (v in (None, "unknown", "unavailable")) and fb_id:
                st = hass.states.get(fb_id)
                v = st and st.state
            return v

        def update(self):
            enc_v = self._get(src["voltage"])
            enc_i = self._get(src["current"])
            enc_p = self._get(src["power"])
            enc_vth = self._get(
                src["voltage_threshold"], fb.get("voltage_threshold")
            )
            enc_ith = self._get(
                src["current_threshold"], fb.get("current_threshold")
            )
            enc_lkg = self._get(src["leakage_limit"], fb.get("leakage_limit"))
            enc_tmp = self._get(
                src["temperature_threshold"], fb.get("temperature_threshold")
            )

            # raw decode
            self.raw = {
                "voltage": _head_int(enc_v, 2),  # 0.1 V
                "current": _head_int(enc_i, 3),  # 0.001 A
                "power": _head_int(enc_p, 3),  # 0.0001 kW
                "ov_th": _head_int(enc_vth, 2),  # 0.1 V
                "uv_th": _slice_int(enc_vth, 6, 4, 6),  # 0.1 V (bytes 4..5)
                "i_th": _head_int(enc_ith, 3),  # 0.001 A
                "lkg": _slice_int(enc_lkg, 5, 3, 5),  # mA (bytes 3..4)
                "t_th": _head_int(enc_tmp, 1),  # °C
            }

        @property
        def ready(self) -> bool:
            # Require the main triplet at minimum (voltage/current/power)
            return (
                self.raw.get("voltage") is not None
                and self.raw.get("current") is not None
                and self.raw.get("power") is not None
            )

        # scaled — return None when missing (avoid 0 spikes)
        @property
        def voltage(self) -> Optional[float]:
            rv = self.raw.get("voltage")
            return round(rv * 0.1, 2) if rv is not None else None

        @property
        def current(self) -> Optional[float]:
            rv = self.raw.get("current")
            return round(rv * 0.001, 3) if rv is not None else None

        @property
        def power(self) -> Optional[float]:
            rv = self.raw.get("power")
            return round(rv * 0.0001, 4) if rv is not None else None

        @property
        def ov_th(self) -> Optional[float]:
            rv = self.raw.get("ov_th")
            return round(rv * 0.1, 2) if rv is not None else None

        @property
        def uv_th(self) -> Optional[float]:
            rv = self.raw.get("uv_th")
            return round(rv * 0.1, 2) if rv is not None else None

        @property
        def i_th(self) -> Optional[float]:
            rv = self.raw.get("i_th")
            return round(rv * 0.001, 3) if rv is not None else None

        @property
        def lkg(self) -> Optional[float]:
            return float(self.raw["lkg"]) if self.raw.get("lkg") is not None else None

        @property
        def t_th(self) -> Optional[float]:
            return float(self.raw["t_th"]) if self.raw.get("t_th") is not None else None

        @property
        def pf(self) -> Optional[float]:
            V, I, P = self.voltage, self.current, self.power
            if V and I and P:
                try:
                    return round(P / (V * I / 1000), 2)
                except ZeroDivisionError:
                    return None
            return None

    model = DecodeModel()
    model.update()

    device_info = {
        "identifiers": {("smart_breaker", name)},
        "name": name,
        "manufacturer": "Custom",
        "model": "Smart Circuit Breaker",
    }

    entities = [
        _NumSensor(
            friendly.get("voltage", f"{name} voltage"),
            f"{name}_voltage",
            UnitOfElectricPotential.VOLT,
            SensorDeviceClass.VOLTAGE,
            model,
            "voltage",
            device_info,
        ),
        _NumSensor(
            friendly.get("current", f"{name} current"),
            f"{name}_current",
            UnitOfElectricCurrent.AMPERE,
            SensorDeviceClass.CURRENT,
            model,
            "current",
            device_info,
        ),
        _NumSensor(
            friendly.get("power", f"{name} power"),
            f"{name}_power",
            UnitOfPower.KILO_WATT,
            SensorDeviceClass.POWER,
            model,
            "power",
            device_info,
        ),
        _NumSensor(
            friendly.get("over_voltage_threshold", f"{name} over voltage threshold"),
            f"{name}_over_voltage_threshold",
            UnitOfElectricPotential.VOLT,
            SensorDeviceClass.VOLTAGE,
            model,
            "ov_th",
            device_info,
        ),
        _NumSensor(
            friendly.get("under_voltage_threshold", f"{name} under voltage threshold"),
            f"{name}_under_voltage_threshold",
            UnitOfElectricPotential.VOLT,
            SensorDeviceClass.VOLTAGE,
            model,
            "uv_th",
            device_info,
        ),
        _NumSensor(
            friendly.get("current_threshold", f"{name} current threshold"),
            f"{name}_current_threshold",
            UnitOfElectricCurrent.AMPERE,
            SensorDeviceClass.CURRENT,
            model,
            "i_th",
            device_info,
        ),
        _NumSensor(
            friendly.get("leakage_current_limit", f"{name} leakage current limit"),
            f"{name}_leakage_current_limit",
            "mA",
            SensorDeviceClass.CURRENT,
            model,
            "lkg",
            device_info,
        ),
        _NumSensor(
            friendly.get("temperature_threshold", f"{name} temperature threshold"),
            f"{name}_temperature_threshold",
            UnitOfTemperature.CELSIUS,
            SensorDeviceClass.TEMPERATURE,
            model,
            "t_th",
            device_info,
        ),
        _PFSensor(
            friendly.get("power_factor", f"{name} power factor"),
            f"{name}_power_factor",
            model,
            device_info,
        ),
    ]

    async_add_entities(entities, True)

    watched = list(src.values()) + list(fb.values())

    async def _state_change(ev):
        model.update()
        for e in entities:
            e.async_write_ha_state()

    async_track_state_change_event(hass, watched, _state_change)


class _NumSensor(SensorEntity, RestoreEntity):
    _attr_should_poll = False
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, name, unique_id, unit, device_class, model, prop, device_info):
        self._attr_name = name
        self._attr_unique_id = unique_id
        self._unit = unit
        self._device_class = device_class
        self._model = model
        self._prop = prop
        self._attr_device_info = device_info
        self._attr_native_value = None  # may be restored

    @property
    def available(self) -> bool:
        # Only available once main sources are ready
        return self._model.ready

    @property
    def native_value(self):
        # Return None when not ready to avoid zero spikes on graphs
        return getattr(self._model, self._prop)

    @property
    def native_unit_of_measurement(self):
        return self._unit

    @property
    def device_class(self):
        return self._device_class

    async def async_added_to_hass(self):
        # Restore last state on startup to prevent drop-to-zero
        last = await self.async_get_last_state()
        current_val = getattr(self._model, self._prop)
        if last and last.state not in (None, "unknown", "unavailable") and current_val is None:
            try:
                self._attr_native_value = float(last.state)
            except (ValueError, TypeError):
                self._attr_native_value = None


class _PFSensor(SensorEntity, RestoreEntity):
    _attr_should_poll = False
    _attr_icon = "mdi:angle-acute"
    _attr_device_class = "power_factor"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, name, unique_id, model, device_info):
        self._attr_name = name
        self._attr_unique_id = unique_id
        self._model = model
        self._attr_device_info = device_info
        self._attr_native_value = None

    @property
    def available(self) -> bool:
        return self._model.ready

    @property
    def native_value(self):
        return self._model.pf

    async def async_added_to_hass(self):
        last = await self.async_get_last_state()
        current_val = self._model.pf
        if last and last.state not in (None, "unknown", "unavailable") and current_val is None:
            try:
                self._attr_native_value = float(last.state)
            except (ValueError, TypeError):
                self._attr_native_value = None
