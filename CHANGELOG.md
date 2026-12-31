# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions
follow [Semantic Versioning](https://semver.org/).

## [0.1.2] - 2026-12-31

Fixes from a review of the whole repository. They were tested with a simulated thermometer
only. The integration is still an early version; see
[HARDWARE_VALIDATION.md](https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/blob/main/docs/HARDWARE_VALIDATION.md).

### Fixed

- A connection that succeeded on the second attempt was dropped at once.
- With Home Assistant in Fahrenheit, some targets set the alarm on the base up to a degree
  too low, so the base could sound before "Target reached" turned on.
- Turning off "Bluetooth connection" now also stops an attempt that is under way. Turning it
  off and on during one no longer drops the next connection.
- The temperature change rate and the remaining time become unknown after a minute without
  new measurements, instead of showing an old estimate.
- Setup fails at once, with the right message, if the thermometer disconnects during it.
- The log no longer shows the Bluetooth address when setup fails.
- Updating an entity with `homeassistant.update_entity` no longer logs an error.
- Blueprints and example automations: a lost probe signal is also noticed right after a
  reconnection, a low battery is not repeated after each reconnection, and a reset session
  sends no message. **Import the blueprints again, or copy the examples again, to get this.**

### Changed

- The capture tools leave the firmware update service alone also with `--all`, do not read
  identifying values, use new device labels in each run, and hide control characters.
- The documentation says that "Target reached" needs a cooking session, and what has only
  been tried with one thermometer and an ESPHome proxy.

## [0.1.1] - 2026-12-23

The first normal release, so HACS shows a version number and offers it by itself. The code is
the same as in 0.1.0-alpha.4.

It is still an early version. It has followed one real cook with a CS5225, and setting the
alarm from Home Assistant works. Not yet checked on one: accuracy at cooking temperatures, a
session of several hours, the stop alarm button, the display unit, battery levels and a lost
probe signal. See
[HARDWARE_VALIDATION.md](https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/blob/main/docs/HARDWARE_VALIDATION.md).

## [0.1.0-alpha.4] - 2026-12-23

Still experimental; see
[HARDWARE_VALIDATION.md](https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/blob/main/docs/HARDWARE_VALIDATION.md).

### Fixed

- A false 0 °C right after connecting no longer reaches the history or the minimum of a
  cooking session. Meat that really is at 0 °C still shows, one report later.
- After a reconnection, the alarm temperature and other values from before it no longer show
  until the base has reported again.

### Changed

- Diagnostics show when the last error happened and when the base last connected, so an
  error that has been recovered from no longer looks current.
- The validation report covers a first real cook: the cooking presets and the target set the
  alarm on the base, and the base reported a sounding alarm at 79 °C.

## [0.1.0-alpha.3] - 2026-12-23

Still experimental; see
[HARDWARE_VALIDATION.md](https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/blob/main/docs/HARDWARE_VALIDATION.md).

### Changed

- Choosing a cooking preset or a target now also sets the alarm temperature on the base.
  Before, it only changed the target in Home Assistant.
- The presets show their temperature.
- Turning the alarm sound on and off worked on a CS5225.

### Removed

- The Danish translation and dashboard. Names are now in English in every language. Entity
  IDs of existing installations stay as they are.

## [0.1.0-alpha.2] - 2026-12-23

Still experimental; see
[HARDWARE_VALIDATION.md](https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/blob/main/docs/HARDWARE_VALIDATION.md).

### Added

- Experimental, not yet tested on a CS5225: turn the alarm sound of the base on or off,
  stop a sounding alarm, and choose the unit on the display.
- Button that sends the target of the cooking helper to the base as its alarm.
- Diagnostic entities for the timer of the base and probe pairing, off by default.

### Changed

- One entity for the alarm temperature on the base, which shows and changes it. The separate
  sensor with the same value is removed. If you use it, switch to the number.
- Setting the alarm temperature from Home Assistant worked on a CS5225.

## [0.1.0-alpha.1] - 2026-12-23

First experimental version. It has been set up once with a physical CS5225 and shows its
readings. Much is still untested; see
[HARDWARE_VALIDATION.md](https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/blob/main/docs/HARDWARE_VALIDATION.md).

### Added

- Bluetooth discovery and setup, with a check of the data format.
- Meat temperature, alarm temperature, battery levels, alarm, connection and probe signal.
- Experimental: set the alarm temperature on the base from Home Assistant.
- Reconnection with growing waits, detection of old data, and a switch that releases the
  connection for the phone app.
- Optional cooking helper with target, presets, session, rate and estimated time.
- English and Danish translations.
- Dashboards, automations, blueprints and an ESPHome proxy example.
- Read-only tools for captures and protocol analysis.

### Known limitations

- Battery levels, alarm states, a lost probe signal and temperatures outside 28–31 °C have
  not been checked on a CS5225.
- Setting the alarm on the base has not been tested on a CS5225 either.

[0.1.2]: https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/releases/tag/v0.1.2
[0.1.1]: https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/releases/tag/v0.1.1
[0.1.0-alpha.4]: https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/releases/tag/v0.1.0-alpha.4
[0.1.0-alpha.3]: https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/releases/tag/v0.1.0-alpha.3
[0.1.0-alpha.2]: https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/releases/tag/v0.1.0-alpha.2
[0.1.0-alpha.1]: https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/releases/tag/v0.1.0-alpha.1
