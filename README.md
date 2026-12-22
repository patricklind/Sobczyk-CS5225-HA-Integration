# Sobczyk CS5225 for Home Assistant

![Sobczyk CS5225 for Home Assistant](assets/logo.svg)

`sobczyk_cs5225` is a Home Assistant custom integration that reads the Sobczyk CS5225 meat
thermometer directly over Bluetooth. No phone app, cloud or account.

> [!WARNING]
> **Experimental (0.1.0-alpha.1).** It has been set up once with a physical CS5225 and shows
> its readings. Long sessions, most temperatures and the alarm states are untested. See
> [what is verified](docs/HARDWARE_VALIDATION.md). Keep another thermometer at hand when
> food safety depends on it.

> [!IMPORTANT]
> **Reporting a problem:** open an [issue](https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/issues)
> with the integration and Home Assistant versions, your Bluetooth adapter or proxy, and
> the file from **Settings → Devices & services → Sobczyk CS5225 → three-dot menu →
> Download diagnostics**. The file contains no Bluetooth address. Debug logs can; remove
> it before you post one.

## Overview

```mermaid
flowchart LR
    P["Probe"] --> B["Base<br/>JOYBIBIQ"]
    B -->|Bluetooth| A["Adapter or<br/>ESPHome proxy"]
    A --> I["sobczyk_cs5225"]
    I --> T["Thermometer entities"]
    I --> C["Cooking helper entities"]
```

> [!NOTE]
> Data only goes from the thermometer to Home Assistant. The integration never sends
> commands.

## Features

**From the thermometer**

| Entity | Shows |
|---|---|
| Meat temperature | Whole degrees |
| Alarm temperature on base | The alarm set with the buttons on the base |
| Alarm sounding | Whether the base beeps |
| Probe battery, base battery | Low, medium, high or full |
| Connected, probe signal | Whether the base and the probe can be heard |
| Bluetooth connection (switch) | Turn it off to use the phone app |

**Calculated by Home Assistant**, on a separate "cooking helper" device that you can turn
off

| Entity | Shows |
|---|---|
| Target temperature, cooking preset | Your target, or one for poultry, minced meat, whole cuts, fish or leftovers |
| Cooking session (switch) | Starts and ends a session |
| Duration, progress, session minimum and maximum | The current session |
| Temperature change rate | Degrees per minute, negative while cooling |
| Estimated remaining time | An estimate that assumes a steady rate |

> [!NOTE]
> The cooking helper does not change anything on the thermometer. If you set a target of
> 74 °C, the alarm on the base stays where its buttons put it, and the base does not beep at
> your target. Use a [notification](examples/automations.yaml) for that.

> [!CAUTION]
> The estimate does not guarantee that food is safe. The presets are the USDA's safe
> minimum temperatures; whole cuts also need three minutes of rest.

## Quick start

You need Home Assistant **2026.10.0 or newer**, and a Bluetooth adapter or an ESPHome
Bluetooth proxy that allows connections.

### 1. Install with HACS

1. Open **HACS**, then three-dot menu → **Custom repositories**.
2. Add `https://github.com/patricklind/Sobczyk-CS5225-HA-Integration` with the type **Integration**.
3. Install **Sobczyk CS5225**. Until the first release, HACS shows a commit instead of a
   version number.
4. Restart Home Assistant.

### 2. Add the thermometer

1. Turn on the base, take the probe out and close the phone app.
2. Go to **Settings → Devices & services** and add the discovered **Sobczyk CS5225**.

### 3. Add a dashboard and notifications

- [Dashboard](examples/dashboard.yaml) with built-in cards, also
  [in Danish](examples/dashboard.da.yaml)
- [Automations](examples/automations.yaml) and three
  [blueprints](docs/INSTALLATION.md#dashboard-automations-and-blueprints)

[Installation](docs/INSTALLATION.md) also covers manual installation, updates and options.

## Known limitations

- The base accepts one connection. While Home Assistant uses it, the phone app cannot
  connect. Turn off the "Bluetooth connection" switch to release it.
- The alarm on the base can be read but not changed. The integration never sends commands.
- The thermometer has no ambient sensor and reports no battery percentage, charging state
  or usable firmware version, so there are no entities for them.
- Battery levels and most alarm and signal states come from documentation of the same
  hardware under other names. They have not been checked on a CS5225.
- Only the first probe is shown.
- Sobczyk models that use the CHEFBBQ app are not supported.
- Other thermometers named `JOYBIBIQ` use the same format and may work, but are untested.

## Documentation

[Troubleshooting](docs/TROUBLESHOOTING.md) ·
[Protocol](docs/PROTOCOL.md) ·
[Research](docs/RESEARCH.md) ·
[Architecture](docs/ARCHITECTURE.md) ·
[Captures](docs/REVERSE_ENGINEERING.md) ·
[Hardware validation](docs/HARDWARE_VALIDATION.md) ·
[Security](SECURITY.md) ·
[Contributing](CONTRIBUTING.md) ·
[Changelog](CHANGELOG.md)

## Credits

The protocol was first documented by
[open-meat-probe](https://github.com/Coffee0297/open-meat-probe) and
[HA-Joybibiq](https://github.com/Jocke1970/HA-Joybibiq).

This project is not affiliated with Sobczyk or JOYBIBIQ. [MIT license](LICENSE).
