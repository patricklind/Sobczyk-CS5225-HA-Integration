# Hardware validation

Status for version 0.1.0-alpha.1: **experimental**. The data format was confirmed on a
physical CS5225. The integration itself has not yet been run against one.

## Confirmed on a CS5225

One device, 2026-12-22.

| Check | Result |
|---|---|
| Advertised name `JOYBIBIQ` | Seen by Home Assistant and a phone |
| Accepts a connection without pairing | Yes, from an iOS app and Chrome on macOS |
| GATT services and characteristics | As documented |
| Frame format and checksum | 42 of 42 notifications valid |
| Temperature | 28 °C matches the display. A second reading, typed as 30 °C while it was rising, was 31 °C in the data. |
| Alarm temperature | 77 °C matches the base |

## Not verified

| Check | How |
|---|---|
| Discovery and setup in Home Assistant | Follow [INSTALLATION.md](INSTALLATION.md) |
| Connection through an ESPHome proxy, and through a local adapter | Set it up near each of them |
| Temperature at 0, 40, 60 and 80 °C | Compare with the display, and with another thermometer |
| Temperature below 0 °C | Only if the manual allows it |
| Battery levels | Compare with the display from full to empty |
| Alarm sounding, alarm reached | Set the alarm on the base below the current temperature |
| Probe signal lost | Put the probe in the charger, or in a closed metal box |
| Low battery in the probe | When it happens |
| Reconnection | Turn the base off for five minutes and on again |
| Restart of Home Assistant and of a proxy | Restart each while connected |
| Stable for a whole session | Run it for three hours. Two unexplained timeouts were seen from a phone. |
| Two thermometers at once | Needs a second device |

Report results with the "Hardware report" issue template.

## Tests without hardware

The automated tests replay the CS5225 capture and frames published by others, and use
synthetic frames for errors and connection handling. The Bluetooth connection is
simulated in all of them. They do not count as hardware validation.
