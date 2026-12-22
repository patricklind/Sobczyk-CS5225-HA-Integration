# Sobczyk CS5225 for Home Assistant

Local Bluetooth integration for the Sobczyk CS5225 meat thermometer. No phone app, cloud
or account.

> **Experimental.** The data format is confirmed on a physical CS5225, but the integration
> itself has not yet been tested with one. See
> [what is verified](docs/HARDWARE_VALIDATION.md). Keep another thermometer at hand when
> food safety depends on it.

## What you get

**From the thermometer**

- Meat temperature, in whole degrees
- Alarm temperature set on the base, and whether the alarm sounds
- Battery level of the probe and the base: low, medium, high or full
- Connection to the base, and signal from the probe

**Calculated by Home Assistant**, on a separate "cooking helper" device that you can turn
off

- Target temperature, with optional presets for poultry, minced meat, whole cuts, fish and
  leftovers
- Cooking session with duration, progress, lowest and highest temperature
- Rate of change, and an estimate of the remaining time

The estimate assumes that the temperature keeps rising at the same rate. It does not
guarantee that food is safe. The presets are the USDA's safe minimum temperatures; whole
cuts also need three minutes of rest.

## Install

You need Home Assistant 2026.10 or newer, and a Bluetooth adapter or an ESPHome Bluetooth
proxy that allows connections.

1. In HACS, add `https://github.com/patricklind/Sobczyk-CS5225-HA-Integration` as a custom repository of type
   **Integration**, download it and restart Home Assistant.
2. Turn on the base, take the probe out and close the phone app.
3. Add the discovered thermometer under **Settings > Devices & services**.

[Installation](docs/INSTALLATION.md) also covers manual installation, updates, dashboards,
automations and blueprints.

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
