"""Unit tests for VSPLUG* smart-plug support (e.g. the A10 water-pump plug)."""

from __future__ import annotations

from custom_components.vivosun_growhub.models import infer_device_type
from custom_components.vivosun_growhub.shadow import (
    build_plug_cycle_payload,
    build_plug_level_payload,
    build_plug_mode_payload,
    parse_reported_fragment,
)

# client_id shape: vivosun-<MODEL>-<appId>-<deviceId>; only the model token matters.
_PLUG_CLIENT_ID = "vivosun-VSPLUGA10-000000000000000000-000000000000000000"


def test_infer_device_type_recognizes_plug() -> None:
    assert infer_device_type("Vivo Water Pump", _PLUG_CLIENT_ID) == "plug"


def test_parse_plug_full_reported() -> None:
    reported = {
        "connected": True,
        "plug1": {
            "dev": 0,
            "mode": 1,
            "inPlan": 0,
            "lv": 100,
            "manu": {"lv": 100},
            "cycle": {"tOffset": 0, "onDur": 3000, "offDur": 600},
        },
    }
    plug = parse_reported_fragment(reported)["plug1"]
    assert plug["mode"] == 1
    assert plug["level"] == 100
    assert plug["manual_level"] == 100
    assert plug["in_plan"] is False
    assert plug["cycle_on_dur"] == 3000
    assert plug["cycle_off_dur"] == 600
    assert plug["cycle_offset"] == 0


def test_parse_plug_is_sparse() -> None:
    # A partial heartbeat carrying only cycle.offDur must not emit mode/level.
    plug = parse_reported_fragment({"plug1": {"cycle": {"offDur": 720}}})["plug1"]
    assert plug == {"cycle_off_dur": 720}
    assert "mode" not in plug
    assert "level" not in plug


def test_build_plug_level_payload_on_off_forces_manual() -> None:
    on = build_plug_level_payload(100)
    assert on == {"state": {"desired": {"plug1": {"mode": 0, "manu": {"lv": 100}}}}}
    off = build_plug_level_payload(0)
    assert off["state"]["desired"]["plug1"]["manu"]["lv"] == 0


def test_build_plug_mode_payload() -> None:
    assert build_plug_mode_payload(1) == {"state": {"desired": {"plug1": {"mode": 1}}}}


def test_build_plug_cycle_payload_sends_both_durations() -> None:
    payload = build_plug_cycle_payload(3000, 720)
    assert payload == {"state": {"desired": {"plug1": {"cycle": {"onDur": 3000, "offDur": 720}}}}}
