# Vivosun GrowHub — Home Assistant Integration (dev)

Unofficial Home Assistant **custom integration** for Vivosun GrowHub devices
(lighting, fans, humidifier, heater, camera, climate telemetry). HACS default.
This repo is a **fork** of `lientry/homeassistant-vivosun-growhub` used for local
patches that are PR'd upstream.

## Stack & layout
- **Python 3.11+**, Home Assistant custom integration. Domain **`vivosun_growhub`**.
- Code lives in `custom_components/vivosun_growhub/` — `api.py`, `aws_auth.py`,
  `config_flow.py`, and the platform files (`sensor.py`, `binary_sensor.py`,
  `fan.py`, `light.py`, `climate.py`, `camera.py`, …).
- Runtime: **hybrid MQTT (AWS IoT device shadows) + REST** (`iot_class: cloud_polling`).
- Tests: **pytest** in `tests/`. Lint/type: **ruff** + **mypy** (config in `pyproject.toml`).
- `.venv/` is the local virtualenv (gitignored).

## Workflow
- The git remote is **`fork`** (philipwryan), NOT `origin`. Upstream is `lientry`.
- Work on feature branches (current: **`e42-vpd-fallback-and-c08-support`**), then PR upstream.
- **Run before pushing:** `pytest`, plus `ruff check` and `mypy` — keep them clean.

## Active work (this fork)
- **E42 VPD fallback** — integration VPD returned `unknown` on the E42; compute a fallback.
- **AeroLush C08 climate support** — cool/off verified on hardware; heat/dry/fan_only
  func-mapping needs physical verification.
- Hardware on this dev's HA: E42 GrowHub ("Upstairs"), C08 AC, H09 humidifier. After
  code changes, verify real entities via the **home-assistant** MCP server (see `.mcp.json`).

## Safety
- **Never commit** anything under `docs/recon/` or `docs/e2e_fixes/` (device creds,
  AWS shadow dumps — already gitignored), or real credentials of any kind.
- This code drives **real grow hardware**. Validate control-path changes
  (fan/light/climate/humidifier) carefully before shipping — a bad mapping can turn
  the wrong device on/off.
