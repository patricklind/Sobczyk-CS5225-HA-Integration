# Sobczyk CS5225 for Home Assistant

![Sobczyk CS5225 for Home Assistant](assets/logo.svg)

`sobczyk_cs5225` is a Home Assistant custom integration that reads the Sobczyk CS5225 meat
thermometer directly over Bluetooth. No phone app, cloud or account.

> [!WARNING]
> **Early version, still experimental.** It has followed one real cook with a physical CS5225. Its
> accuracy at cooking temperatures and long sessions are untested. See
> [what is verified](docs/HARDWARE_VALIDATION.md). Keep another thermometer at hand when
> food safety depends on it.

> [!IMPORTANT]
> **Reporting a problem:** open an [issue](https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/issues)
> with the integration and Home Assistant versions, your Bluetooth adapter or proxy, and
> the file from **Settings → Devices & services → Sobczyk CS5225 → three-dot menu →
> Download diagnostics**. The file contains no Bluetooth address. Logs can; remove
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
> The integration sends nothing to the thermometer on its own. It only sends a command when
> you, or your automation, change a setting of the base.

## Features

**From the thermometer**

| Entity | Shows |
|---|---|
| Meat temperature | Whole degrees |
| Alarm temperature on base (number) | The alarm of the base. You can change it, 1–100 °C |
| Alarm sound on base (switch) | Whether the base may make sounds |
| Stop alarm on base (button) | **Experimental.** Available while the alarm sounds |
| Display unit on base (select) | **Experimental.** Celsius or Fahrenheit on its display |
| Alarm sounding | Whether the base reports an alarm, also when its sound is off |
| Probe battery, base battery | Low, medium, high or full |
| Connected, probe signal | Whether the base and the probe can be heard |
| Bluetooth connection (switch) | Turn it off to use the phone app |

Diagnostic entities, such as the time of the last communication, are turned off at first. You
find them on the page of the device.

**Calculated by Home Assistant**, with names that start with "Cooking helper". You can turn
them off in the options.

| Entity | Shows |
|---|---|
| Target temperature, cooking preset | Your target, or one for poultry, ground meat, whole cuts, fish or leftovers. Also sets the alarm on a connected base. |
| Use target as alarm on base (button) | Sends the target again, for example if you chose it without a connection |
| Cooking session (switch), reset (button) | Starts, ends and clears a session |
| Target reached | On when the meat reaches the target **during a cooking session** |
| Duration, progress, session minimum and maximum | The current session |
| Temperature change rate | Degrees per minute, negative while cooling |
| Estimated remaining time | An estimate that assumes a steady rate |

> [!NOTE]
> When you choose a preset or a target, the integration sends it to the base as its alarm
> temperature. Without a connection nothing is sent. The kind of meat shown on the base does
> not follow. If you change the alarm on the base, your target in Home Assistant stays as it is.

> [!CAUTION]
> The estimate does not guarantee that food is safe. The presets are the USDA's safe
> minimum temperatures; whole cuts also need three minutes of rest.

## Quick start

You need Home Assistant **2026.10.0 or newer**, and a Bluetooth adapter or an ESPHome
Bluetooth proxy that allows connections.

### 1. Install with HACS

1. Open **HACS**, then three-dot menu → **Custom repositories**.
2. Add `https://github.com/patricklind/Sobczyk-CS5225-HA-Integration` with the type **Integration**.
3. Install **Sobczyk CS5225**.
4. Restart Home Assistant.

### 2. Add the thermometer

1. Turn on the base, take the probe out and close the phone app.
2. Go to **Settings → Devices & services** and add the discovered **Sobczyk CS5225**.

### 3. Add a dashboard and notifications

- [Dashboard](examples/dashboard.yaml) with built-in cards
- [Automations](examples/automations.yaml) and three
  [blueprints](docs/INSTALLATION.md#dashboard-automations-and-blueprints)

[Installation](docs/INSTALLATION.md) also covers manual installation, updates and options.

## Known limitations

- The base accepts one connection. While Home Assistant uses it, the phone app cannot
  connect. Turn off the "Bluetooth connection" switch to release it.
- Changing the unit and stopping an alarm have not been tested on a CS5225. The first worked
  on a thermometer of the same family; stopping an alarm comes from the vendor app.
  Home Assistant shows an error if the base does not confirm a change.
- The thermometer has no ambient sensor and reports no battery percentage, charging state
  or usable firmware version, so there are no entities for them.
- The base has gone back to an alarm of 77 °C after losing the connection. Home Assistant does not
  send your target again by itself: press "Use target as alarm on base", or set it again.
- Battery levels and most alarm and signal states come from documentation of the same
  hardware under other names. They have not been checked on a CS5225.
- It has only been tried through an ESPHome proxy, and with one thermometer at a time. A local
  Bluetooth adapter and several thermometers should work, but are untested.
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
