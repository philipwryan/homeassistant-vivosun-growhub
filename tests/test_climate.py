"""Tests for Vivosun climate platform."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast
from unittest.mock import AsyncMock

import pytest
from homeassistant.components.climate.const import ClimateEntityFeature, HVACAction, HVACMode
from homeassistant.const import UnitOfTemperature
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vivosun_growhub.climate import (
    VivosunAirConditionerClimateEntity,
    VivosunHeaterClimateEntity,
    async_setup_entry,
)
from custom_components.vivosun_growhub.const import DOMAIN, MODE_AUTO, MODE_MANUAL
from custom_components.vivosun_growhub.models import DeviceInfo, RuntimeData
from custom_components.vivosun_growhub.shadow import (
    build_aircd_func_payload,
    build_aircd_on_payload,
    build_aircd_target_humidity_payload,
    build_aircd_target_temp_payload,
    build_aircd_wind_payload,
    build_heat_mode_payload,
    build_heat_on_payload,
    build_heat_target_payload,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity import Entity

    from custom_components.vivosun_growhub.coordinator import VivosunCoordinator

_DEV_ID = "heater-1"


class _StubCoordinator:
    def __init__(self) -> None:
        self.data: dict[str, object] = {}
        self._device = DeviceInfo(
            device_id=_DEV_ID,
            client_id="vivosun-VSHEATW70-acc-heater-1",
            topic_prefix="prefix/heater",
            name="AeroFlux W70",
            online=True,
            scene_id=66078,
            device_type="heater",
        )
        self.is_mqtt_connected = True
        self.async_publish_shadow_update = AsyncMock()

    @property
    def devices(self) -> list[DeviceInfo]:
        return [self._device]

    def get_device(self, device_id: str) -> DeviceInfo | None:
        if device_id == self._device.device_id:
            return self._device
        return None


def _make_entity(
    coordinator: _StubCoordinator, *, temp_unit: str = "celsius"
) -> VivosunHeaterClimateEntity:
    entry = MockConfigEntry(domain=DOMAIN, title="t", data={}, options={"temp_unit": temp_unit})
    return VivosunHeaterClimateEntity(cast("VivosunCoordinator", coordinator), entry, _DEV_ID)


async def test_climate_setup_creates_one_entity(hass: HomeAssistant) -> None:
    coordinator = _StubCoordinator()
    entry = MockConfigEntry(domain=DOMAIN, title="t", data={})
    runtime = RuntimeData(entry_id=entry.entry_id, coordinator=cast("VivosunCoordinator", coordinator))
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = runtime

    added: list[VivosunHeaterClimateEntity] = []

    def _add(new_entities: Iterable[Entity], update_before_add: bool = False) -> None:
        _ = update_before_add
        added.extend(cast("Iterable[VivosunHeaterClimateEntity]", new_entities))

    await async_setup_entry(hass, entry, _add)

    assert len(added) == 1
    assert added[0].unique_id == f"vivosun_growhub_{_DEV_ID}_climate"


async def test_climate_state_mapping_in_celsius() -> None:
    coordinator = _StubCoordinator()
    coordinator.data = {
        "shadows": {
            _DEV_ID: {
                "heat": {
                    "on": True,
                    "state": 1,
                    "mode": MODE_AUTO,
                    "target_temp": 2350,
                    "level": 7,
                },
                "connection": {"connected": True},
            }
        },
        "sensors": {_DEV_ID: {"pTemp": 2175}},
    }
    entity = _make_entity(coordinator)

    assert entity.temperature_unit == UnitOfTemperature.CELSIUS
    assert entity.hvac_mode == HVACMode.HEAT
    assert entity.hvac_action == HVACAction.HEATING
    assert entity.target_temperature == 23.5
    assert entity.current_temperature == 21.75
    assert entity.preset_mode == "auto"
    assert entity.extra_state_attributes == {"level": 7}
    assert entity.available is True
    assert entity.device_info.get("model") == "VSHEATW70"


async def test_climate_state_mapping_in_fahrenheit() -> None:
    coordinator = _StubCoordinator()
    coordinator.data = {
        "shadows": {_DEV_ID: {"heat": {"on": True, "state": 0, "mode": MODE_MANUAL, "target_temp": 2350}}},
        "sensors": {_DEV_ID: {"pTemp": 2175}},
    }
    entity = _make_entity(coordinator, temp_unit="fahrenheit")

    assert entity.temperature_unit == UnitOfTemperature.FAHRENHEIT
    assert entity.hvac_mode == HVACMode.HEAT
    assert entity.hvac_action == HVACAction.IDLE
    assert entity.target_temperature == pytest.approx(74.3)
    assert entity.current_temperature == pytest.approx(71.15)
    assert entity.preset_mode == "manual"


async def test_climate_fahrenheit_bounds_match_display_unit() -> None:
    coordinator = _StubCoordinator()
    entity = _make_entity(coordinator, temp_unit="fahrenheit")

    assert entity.min_temp == 32
    assert entity.max_temp == 104


async def test_climate_commands_publish_expected_shadow_payloads() -> None:
    coordinator = _StubCoordinator()
    entity = _make_entity(coordinator)

    await entity.async_set_hvac_mode(HVACMode.HEAT)
    coordinator.async_publish_shadow_update.assert_awaited_once_with(
        build_heat_on_payload(True), device_id=_DEV_ID
    )

    coordinator.async_publish_shadow_update.reset_mock()
    await entity.async_turn_off()
    coordinator.async_publish_shadow_update.assert_awaited_once_with(
        build_heat_on_payload(False), device_id=_DEV_ID
    )

    coordinator.async_publish_shadow_update.reset_mock()
    await entity.async_set_temperature(temperature=23.5)
    coordinator.async_publish_shadow_update.assert_awaited_once_with(
        build_heat_target_payload(2350), device_id=_DEV_ID
    )

    coordinator.async_publish_shadow_update.reset_mock()
    entity_f = _make_entity(coordinator, temp_unit="fahrenheit")
    await entity_f.async_set_temperature(temperature=77.0)
    coordinator.async_publish_shadow_update.assert_awaited_once_with(
        build_heat_target_payload(2500), device_id=_DEV_ID
    )

    coordinator.async_publish_shadow_update.reset_mock()
    await entity.async_set_preset_mode("auto")
    coordinator.async_publish_shadow_update.assert_awaited_once_with(
        build_heat_mode_payload(MODE_AUTO), device_id=_DEV_ID
    )

    coordinator.async_publish_shadow_update.reset_mock()
    await entity.async_set_preset_mode("manual")
    coordinator.async_publish_shadow_update.assert_awaited_once_with(
        build_heat_mode_payload(MODE_MANUAL), device_id=_DEV_ID
    )


_AC_DEV_ID = "aircon-1"


class _StubAirConCoordinator:
    def __init__(self) -> None:
        self.data: dict[str, object] = {}
        self._device = DeviceInfo(
            device_id=_AC_DEV_ID,
            client_id="vivosun-VSACA08-acc-aircon-1",
            topic_prefix="prefix/aircon",
            name="AeroLush C08",
            online=True,
            scene_id=66078,
            device_type="air_conditioner",
        )
        self.is_mqtt_connected = True
        self.async_publish_shadow_update = AsyncMock()

    @property
    def devices(self) -> list[DeviceInfo]:
        return [self._device]

    def get_device(self, device_id: str) -> DeviceInfo | None:
        if device_id == self._device.device_id:
            return self._device
        return None


def _make_aircon_entity(
    coordinator: _StubAirConCoordinator, *, temp_unit: str = "celsius"
) -> VivosunAirConditionerClimateEntity:
    entry = MockConfigEntry(domain=DOMAIN, title="t", data={}, options={"temp_unit": temp_unit})
    return VivosunAirConditionerClimateEntity(cast("VivosunCoordinator", coordinator), entry, _AC_DEV_ID)


def _aircd_data(**aircd: object) -> dict[str, object]:
    return {
        "shadows": {_AC_DEV_ID: {"aircd": aircd, "connection": {"connected": True}}},
        "sensors": {_AC_DEV_ID: {"pTemp": 2650, "pHumi": 5500}},
    }


async def test_climate_setup_creates_aircon_entity(hass: HomeAssistant) -> None:
    coordinator = _StubAirConCoordinator()
    entry = MockConfigEntry(domain=DOMAIN, title="t", data={})
    runtime = RuntimeData(entry_id=entry.entry_id, coordinator=cast("VivosunCoordinator", coordinator))
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = runtime

    added: list[VivosunAirConditionerClimateEntity] = []

    def _add(new_entities: Iterable[Entity], update_before_add: bool = False) -> None:
        _ = update_before_add
        added.extend(cast("Iterable[VivosunAirConditionerClimateEntity]", new_entities))

    await async_setup_entry(hass, entry, _add)

    assert len(added) == 1
    assert isinstance(added[0], VivosunAirConditionerClimateEntity)
    assert added[0].unique_id == f"vivosun_growhub_{_AC_DEV_ID}_climate"


async def test_aircon_hvac_mode_maps_state_and_func() -> None:
    coordinator = _StubAirConCoordinator()
    entity = _make_aircon_entity(coordinator)

    coordinator.data = _aircd_data(state=0, func=1)
    assert entity.hvac_mode == HVACMode.OFF
    assert entity.hvac_action == HVACAction.OFF

    coordinator.data = _aircd_data(state=1, func=1, pause=0)
    assert entity.hvac_mode == HVACMode.COOL
    assert entity.hvac_action == HVACAction.COOLING

    coordinator.data = _aircd_data(state=1, func=3, pause=0)
    assert entity.hvac_mode == HVACMode.DRY

    coordinator.data = _aircd_data(state=1, func=1, pause=1)
    assert entity.hvac_action == HVACAction.IDLE


async def test_aircon_temperatures_scale_and_convert() -> None:
    coordinator = _StubAirConCoordinator()
    coordinator.data = _aircd_data(state=1, func=1, tTemp=2399, wdLv=50, tMin=1600)
    coordinator.data["shadows"][_AC_DEV_ID]["aircd"] = {
        "state": 1,
        "func": 1,
        "target_temp": 2399,
        "wind_level": 50,
        "min_target_temp": 1600,
    }

    entity = _make_aircon_entity(coordinator)
    assert entity.current_temperature == 26.5
    assert entity.current_humidity == 55.0
    assert entity.target_temperature == 23.99
    assert entity.min_temp == 16.0
    assert entity.fan_mode == "medium"

    entity_f = _make_aircon_entity(coordinator, temp_unit="fahrenheit")
    assert entity_f.temperature_unit == UnitOfTemperature.FAHRENHEIT
    assert entity_f.current_temperature == pytest.approx(79.7)
    assert entity_f.target_temperature == pytest.approx(75.18, abs=0.01)
    assert entity_f.min_temp == pytest.approx(60.8)


async def test_aircon_commands_publish_expected_payloads() -> None:
    coordinator = _StubAirConCoordinator()
    entity = _make_aircon_entity(coordinator)

    await entity.async_set_hvac_mode(HVACMode.OFF)
    coordinator.async_publish_shadow_update.assert_awaited_once_with(
        build_aircd_on_payload(False), device_id=_AC_DEV_ID
    )
    coordinator.async_publish_shadow_update.reset_mock()

    await entity.async_set_hvac_mode(HVACMode.DRY)
    coordinator.async_publish_shadow_update.assert_awaited_once_with(
        build_aircd_func_payload(3), device_id=_AC_DEV_ID
    )
    coordinator.async_publish_shadow_update.reset_mock()

    await entity.async_set_temperature(temperature=24)
    coordinator.async_publish_shadow_update.assert_awaited_once_with(
        build_aircd_target_temp_payload(2400), device_id=_AC_DEV_ID
    )
    coordinator.async_publish_shadow_update.reset_mock()

    await entity.async_set_fan_mode("high")
    coordinator.async_publish_shadow_update.assert_awaited_once_with(
        build_aircd_wind_payload(100), device_id=_AC_DEV_ID
    )


async def test_aircon_set_temperature_converts_from_fahrenheit() -> None:
    coordinator = _StubAirConCoordinator()
    entity = _make_aircon_entity(coordinator, temp_unit="fahrenheit")

    await entity.async_set_temperature(temperature=75)
    coordinator.async_publish_shadow_update.assert_awaited_once_with(
        build_aircd_target_temp_payload(2389), device_id=_AC_DEV_ID
    )


async def test_aircon_target_humidity_reads_and_publishes() -> None:
    coordinator = _StubAirConCoordinator()
    entity = _make_aircon_entity(coordinator)

    coordinator.data = _aircd_data(state=1, func=3, target_humidity=8000)
    assert entity.target_humidity == 80

    await entity.async_set_humidity(55)
    coordinator.async_publish_shadow_update.assert_awaited_once_with(
        build_aircd_target_humidity_payload(5500), device_id=_AC_DEV_ID
    )


async def test_aircon_supports_target_humidity_feature() -> None:
    coordinator = _StubAirConCoordinator()
    entity = _make_aircon_entity(coordinator)

    assert ClimateEntityFeature.TARGET_HUMIDITY & entity.supported_features
    assert entity.min_humidity == 30
    assert entity.max_humidity == 80


async def test_aircon_dry_reports_idle_once_humidity_target_met() -> None:
    """A satisfied unit must not look like a running one (pHumi is 55.00%)."""
    coordinator = _StubAirConCoordinator()
    entity = _make_aircon_entity(coordinator)

    # Target below the reading: still work to do.
    coordinator.data = _aircd_data(state=1, func=3, pause=0, target_humidity=5000)
    assert entity.hvac_action == HVACAction.DRYING

    # Target met -> idle, even though the device still reports state=1.
    coordinator.data = _aircd_data(state=1, func=3, pause=0, target_humidity=8000)
    assert entity.hvac_mode == HVACMode.DRY
    assert entity.hvac_action == HVACAction.IDLE


async def test_aircon_cool_reports_idle_once_temp_target_met() -> None:
    """Probe temp is 26.50C in the fixture."""
    coordinator = _StubAirConCoordinator()
    entity = _make_aircon_entity(coordinator)

    coordinator.data = _aircd_data(state=1, func=1, pause=0, target_temp=2400)
    assert entity.hvac_action == HVACAction.COOLING

    coordinator.data = _aircd_data(state=1, func=1, pause=0, target_temp=2800)
    assert entity.hvac_action == HVACAction.IDLE


async def test_aircon_unknown_setpoint_never_reads_as_idle() -> None:
    """Missing data must not be mistaken for a satisfied unit."""
    coordinator = _StubAirConCoordinator()
    entity = _make_aircon_entity(coordinator)

    coordinator.data = _aircd_data(state=1, func=3, pause=0)
    assert entity.target_humidity is None
    assert entity.hvac_action == HVACAction.DRYING


async def test_aircon_fan_only_is_never_idle() -> None:
    coordinator = _StubAirConCoordinator()
    entity = _make_aircon_entity(coordinator)

    coordinator.data = _aircd_data(state=1, func=4, pause=0, target_humidity=8000, target_temp=2800)
    assert entity.hvac_mode == HVACMode.FAN_ONLY
    assert entity.hvac_action == HVACAction.FAN


async def test_aircon_exposes_power_and_pause_attributes() -> None:
    coordinator = _StubAirConCoordinator()
    entity = _make_aircon_entity(coordinator)

    coordinator.data = _aircd_data(state=1, func=3, pause=1, target_humidity=8000)
    attrs = entity.extra_state_attributes
    assert attrs["power_state"] == 1
    assert attrs["pause"] == 1
    assert entity.hvac_action == HVACAction.IDLE
