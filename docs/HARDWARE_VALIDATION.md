# Hardware validation

Status for version 0.1.0-alpha.4: **experimental**. The data format, the alarm control and
one real cook in Home Assistant were confirmed on a physical CS5225. Accuracy at cooking
temperatures, long sessions and several states have not been checked.

## Confirmed on a CS5225

One device, 2026-12-22 and 2026-12-23. The changes made in 0.1.0-alpha.4 have only been tested
with simulated reports.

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
| Setting the alarm from Home Assistant | More than ten changes between 63 and 79 °C, each reported back by the thermometer |
| Alarm sound switch | Turned on and off twice. The base reported each change. Whether it is silent was not checked. |
| Restart of Home Assistant | It connected again by itself and kept the cooking session |
| Alarm changed outside Home Assistant | A change to 52 °C showed up in Home Assistant |
| Cooking preset | Choosing Poultry set the alarm on the base to 74 °C within a second |
| "Use target as alarm on base" | Set the alarm to 63, 72 and 79 °C |
| Cooking session and reset | React in Home Assistant |
| One real cook | About 50 minutes connected, 3106 notifications since the restart of Home Assistant, none invalid. The meat went from 0 to 79 °C steadily. The values were not compared with the display. |
| Alarm sounding, reported | Turned on when the meat reached the alarm at 79 °C, with the sound switched off. It went on and off twice in the first 12 seconds, then stayed on for 48 seconds. Whether the base beeped is not known. |
| Reconnection | It connected again by itself after several interruptions, once after a failed attempt because no Bluetooth adapter had a free connection |
| Base after an interruption | The alarm was back at 77 °C, whatever it was set to before |
| First report after connecting | Twice 0 °C, followed by 21 and 24 °C within about a second. Dropped since 0.1.0-alpha.4. |

## Not verified

| Check | How |
|---|---|
| Connection through a local adapter | Set it up near one, away from proxies |
| Accuracy at 0, 40, 60 and 80 °C | Compare with the display, and with another thermometer |
| Temperature below 0 °C | Only if the manual allows it |
| Battery levels | Compare with the display from full to empty |
| Alarm with the sound on and off | Let the alarm sound with both |
| Display unit | Change it and look at the display |
| Stop alarm button | Press it while the alarm sounds |
| Alarm reached (its own bit) | Download diagnostics while the alarm sounds |
| Probe signal lost | Put the probe in the charger, or in a closed metal box |
| Low battery in the probe | When it happens |
| Restart of a proxy | Restart it while connected |
| Stable for a whole session | Run it for three hours. Two unexplained timeouts were seen from a phone. |
| Two thermometers at once | Needs a second device |

Report results with the "Hardware report" issue template.

## Tests without hardware

The automated tests replay the CS5225 capture and frames published by others, and use
synthetic frames for errors and connection handling. The Bluetooth connection is
simulated in all of them. They do not count as hardware validation.
