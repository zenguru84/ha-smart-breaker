# Smart Breaker Decoder (Home Assistant Custom Integration)

## 📘 Overview

This custom integration for **Home Assistant** decodes base64-encoded data coming from a **smart circuit breaker**, which exposes its readings as encoded strings (voltage, current, power, etc.).  
The integration performs all decoding locally, inside Home Assistant — no `command_line` sensors, no external Python scripts, and no redundant YAML blocks.

Main goals:
- Replace multiple command-line and template sensors with one clean integration.
- Generate decoded sensor entities automatically.
- Keep **identical entity IDs** for backward compatibility with automations and Lovelace cards.
- Allow custom friendly names for each sensor directly from YAML.

---

## ⚙️ Features

The integration automatically creates the following sensors:

| Entity ID                         | Device Class   | Unit | Description |
|-----------------------------------|----------------|------|-------------|
| `sensor.<name>_voltage`           | `voltage`      | `V`  | Line voltage (scaled ×0.1) |
| `sensor.<name>_current`           | `current`      | `A`  | Current (scaled ×0.001) |
| `sensor.<name>_power`             | `power`        | `kW` | Active power (scaled ×0.0001) |
| `sensor.<name>_power_factor`      | `power_factor` | —    | Power factor |
| `sensor.<name>_over_voltage_threshold` | `voltage` | `V` | Over-voltage threshold |
| `sensor.<name>_under_voltage_threshold`| `voltage` | `V` | Under-voltage threshold |
| `sensor.<name>_current_threshold` | `current` | `A` | Max current threshold |
| `sensor.<name>_leakage_current_limit` | `current` | `mA` | Leakage current limit |
| `sensor.<name>_temperature_threshold` | `temperature` | `°C` | Temperature limit |

All entities update automatically whenever the encoded source or fallback values change.

---

## 🧩 Installation

1. Copy the integration to:
   ```
   /config/custom_components/smart_breaker/
   ```

   Folder structure:
   ```
   custom_components/smart_breaker/
   ├── __init__.py
   ├── const.py
   ├── manifest.json
   └── sensor.py
   ```

2. Restart Home Assistant (full core restart, not just YAML reload).

3. Check **Settings → System → Logs** to confirm the component loads without errors.

---

## 🧾 Configuration Example

Add this block to your `configuration.yaml` (or include file):

```yaml
sensor:
  - platform: smart_breaker
    name: main breaker
    sources:
      voltage: sensor.main_breaker_encoded_voltage
      current: sensor.main_breaker_encoded_current
      power: sensor.main_breaker_encoded_power
      voltage_threshold: sensor.main_breaker_encoded_voltage_threshold
      current_threshold: sensor.main_breaker_encoded_current_threshold
      leakage_limit: sensor.main_breaker_encoded_leakage_limit
      temperature_threshold: sensor.main_breaker_encoded_temperature_threshold
    fallbacks:
      voltage_threshold: input_text.main_breaker_voltage_threshold_persisted
      current_threshold: input_text.main_breaker_current_threshold_persisted
      leakage_limit: input_text.main_breaker_leakage_current_limit_persisted
      temperature_threshold: input_text.main_breaker_temperature_threshold_persisted
    friendly_names:
      voltage: "Line Voltage"
      current: "Total Current"
      power: "Instant Power"
      power_factor: "Power Factor"
      over_voltage_threshold: "Over-voltage Limit"
      under_voltage_threshold: "Under-voltage Limit"
      current_threshold: "Current Limit"
      leakage_current_limit: "Leakage Limit"
      temperature_threshold: "Temperature Limit"
```

### Configuration options

#### `sources`
Defines the entities that provide base64-encoded data from the breaker.

#### `fallbacks`
Optional — defines backup entities (e.g. `input_text`) that hold the last known good value when the main encoded source is `unavailable`.

#### `friendly_names`
Optional — defines display names for each generated sensor.  
If omitted, the integration automatically builds names like `"Main breaker voltage"`.

---

## 🧮 Decoding logic

Internally, decoding follows the same logic as the original external Python scripts:
- The raw string is base64-decoded.
- The first N bytes (or a defined slice) are extracted.
- The bytes are converted to integers (`int.from_bytes(..., 'big')`).
- The results are scaled according to their physical meaning:
  - Voltage ×0.1  
  - Current ×0.001  
  - Power ×0.0001  
  - Thresholds similar scaling.

---

## 💡 Advantages vs the old YAML setup

| Before | Now |
|---------|-----|
| 8 separate `command_line` sensors running every 5 s | Single integrated decoder |
| Multiple external Python calls | Purely internal logic |
| Huge repetitive YAML | Compact YAML with clean structure |
| Slow updates due to process spawning | Instant updates triggered by state changes |
| Duplicate logic | Centralized decoding in one component |

---

## 🧰 Debugging & Notes

- Entities can be found in **Settings → Devices & Services → Entities → Search “breaker”**  
- Logs: **Settings → System → Logs** or via `ha core logs`
- To add another breaker, simply duplicate the YAML block and adjust `name:` and entity IDs.

### Enabling debug logs
Add to your `configuration.yaml`:
```yaml
logger:
  default: warning
  logs:
    custom_components.smart_breaker: debug
```

Then restart HA and check logs for decoded raw data.

---

## 🧑‍💻 Author & License

Originally developed by **Sorin** for personal use.  
Free to use and modify. No warranties or guarantees.  
Tested with Home Assistant 2023.8+.

---

## ✅ Future ideas

- [ ] Support for per-sensor custom icons  
- [ ] Config Flow (UI setup wizard)  
- [ ] Auto-detection of fallback entities  
- [ ] Expose raw values as JSON attributes for debugging

---
