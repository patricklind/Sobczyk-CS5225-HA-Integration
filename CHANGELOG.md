# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions
follow [Semantic Versioning](https://semver.org/).

## [0.1.0-alpha.1] - 2026-12-22

First experimental version. The data format was confirmed on a physical CS5225. The
integration itself has not been tested with one yet; see
[HARDWARE_VALIDATION.md](https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/blob/main/docs/HARDWARE_VALIDATION.md).

### Added

- Bluetooth discovery and setup, with a check of the data format.
- Meat temperature, alarm temperature, battery levels, alarm, connection and probe signal.
- Reconnection with growing waits, detection of old data, and a switch that releases the
  connection for the phone app.
- Optional cooking helper with target, presets, session, rate and estimated time.
- English and Danish translations.
- Dashboards, automations, blueprints and an ESPHome proxy example.
- Read-only tools for captures and protocol analysis.

### Known limitations

- Battery levels, alarm states, a lost probe signal and temperatures outside 28–31 °C have
  not been checked on a CS5225.
- The alarm on the base cannot be changed from Home Assistant.

[0.1.0-alpha.1]: https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/releases/tag/v0.1.0-alpha.1
