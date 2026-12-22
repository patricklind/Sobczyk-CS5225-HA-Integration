# Hardware validation

Status for version 0.1.0-alpha.3: **experimental**. The data format and a first run in Home
Assistant were confirmed on a physical CS5225. Long sessions, most of the temperature range
and the alarm states have not been checked.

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
| Setup in Home Assistant 2026.12.3 | Works. A first attempt failed, probably because the time limit left no room for a second adapter; the limit was raised. |
| Connection through an ESPHome proxy | Works, every notification valid: 91 in the first session, 179 in a later one |
| Setting the alarm from Home Assistant | Sent once, 77 to 78 °C. The thermometer reported 78. |
| Alarm sound switch | Turned on and off twice. The base reported each change. Whether it is silent was not checked. |
| Restart of Home Assistant | It connected again by itself and kept the cooking session |
| Alarm changed outside Home Assistant | A change to 52 °C showed up in Home Assistant |
| Cooking preset, target, session and reset | React in Home Assistant. That the preset sets the alarm on the base is new in 0.1.0-alpha.3 and has not been checked. |

## Not verified

| Check | How |
|---|---|
| Connection through a local adapter | Set it up near one, away from proxies |
| Temperature at 0, 40, 60 and 80 °C | Compare with the display, and with another thermometer |
| Temperature below 0 °C | Only if the manual allows it |
| Battery levels | Compare with the display from full to empty |
| Alarm with the sound on and off | Let the alarm sound with both |
| Display unit | Change it and look at the display |
| Stop alarm button | Press it while the alarm sounds |
| Alarm sounding, alarm reached | Set the alarm on the base below the current temperature |
| Probe signal lost | Put the probe in the charger, or in a closed metal box |
| Low battery in the probe | When it happens |
| Reconnection | Turn the base off for five minutes and on again |
| Restart of a proxy | Restart it while connected |
| Stable for a whole session | Run it for three hours. Two unexplained timeouts were seen from a phone. |
| Two thermometers at once | Needs a second device |

Report results with the "Hardware report" issue template.

## Tests without hardware

The automated tests replay the CS5225 capture and frames published by others, and use
synthetic frames for errors and connection handling. The Bluetooth connection is
simulated in all of them. They do not count as hardware validation.
