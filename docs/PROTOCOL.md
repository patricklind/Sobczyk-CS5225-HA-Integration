# Protocol

How the CS5225 communicates. Multi-byte values are big-endian.

Each fact has one of these levels of evidence:

- **CS5225**: seen on a physical CS5225.
- **Same family**: seen on another JOYBIBIQ device, not yet on a CS5225.
- **App**: read from the JOYBIBIQ app by others. It shows intent, not behaviour.

The sources are listed in [RESEARCH.md](RESEARCH.md).

## Advertising

| Item | Value | Evidence |
|---|---|---|
| Name | `JOYBIBIQ` | CS5225 |
| Payload | Flags `02 01 06` and the name | CS5225 |
| Manufacturer data, service data, service UUIDs | None | CS5225 |

There is no temperature in the advertisement, so passive reading is not possible. The
name is the only way to recognize the device before connecting.

## Connection

| Item | Value | Evidence |
|---|---|---|
| Pairing, authentication, encryption | None | CS5225 |
| Simultaneous connections | One | Same family |
| Service | `01020304-0506-1000-8000-00805f9b34fb` | CS5225 |
| Measurements | `000084cf-f7e3-55b4-6c4c-9fd140100a17`, notify only | CS5225 |
| Commands | `000084cf-f7e3-55b4-6c4c-9fd140100a16`, write without response | CS5225 (present) |
| Battery Service, Battery Level | Reads `00` while the device works, so it is not used | CS5225 |
| Device Information | Placeholder values, so it is not used | Same family |
| `FEE0` with `FEE1`–`FEE5` | Purpose unknown | CS5225 (present) |
| `F000FFC0-0451-4000-B000-000000000000` | Texas Instruments firmware update | CS5225 (present) |

> **Never write to the firmware update service.** A stray write can destroy the device.

After subscribing, the device sends a version, base and probe frame at once. In the
CS5225 capture it then sent a base and a probe frame every 2 seconds. The other
documented device sends them about every 20 seconds, and when a button is pressed.
The reason for the difference is unknown.

A phone log from the same CS5225 shows two connections that timed out, one after about
2 minutes and one after 16 seconds. The cause is unknown.

## Frames

A notification holds one or more frames of 10 bytes:

| Byte | Content | Evidence |
|---|---|---|
| 0–1 | `CC DD` | CS5225 |
| 2 | Length, `0A` | CS5225 |
| 3 | Type | CS5225 |
| 4–8 | Payload | CS5225 |
| 9 | XOR of bytes 0–8 | CS5225 |

### Probe, type `01` (and `02` for a second probe)

| Byte | Content | Evidence |
|---|---|---|
| 4 | Temperature in °C, plus 50 | CS5225 (matches the display at 28 °C; reported 0–79 °C) |
| 5 | Battery, raw | CS5225 (present), meaning from App |
| 6 | Food type chosen in the app | CS5225 (values 7 and 0), meaning from App |
| 7 | Alarm temperature in °C, plus 50 | CS5225 at 77 °C, and follows the command from 63 to 79 °C |
| 8, bit 0 | Battery low | App |
| 8, bit 1 | Alarm temperature reached | App |
| 8, bit 2 | Data received from the probe | CS5225 (always set), meaning from App |
| 8, bit 3 | No signal from the probe | Same family |
| 8, bits 4–7 | "Taste level" | App |

The offset of 50 leaves room for temperatures down to −50 °C. No temperature below zero
has been captured from any device. The resolution is 1 °C, and the value is always in
Celsius, whatever the display shows.

The first probe report after connecting can be a false 0 °C. A CS5225 did this twice, and sent
21 and 24 °C within about a second; open-meat-probe describes the same. The integration drops a
first report of 0 °C and uses the next one, which also covers meat that really is at 0 °C.

The food type probably follows the choice of meat on the base. The CS5225 sent 7 with an
alarm of 77 °C and 0 with 52 °C, and the manual lists seven kinds of meat and a program.
Which number is which is unknown, so it is only in the diagnostics.

### Base, type `0F`

| Byte | Content | Evidence |
|---|---|---|
| 4–5 | Timer in seconds; 300 when idle | CS5225 (300), meaning from Same family |
| 6 | Battery, raw | CS5225 (present), meaning from App |
| 7, bit 0 | Display shows Fahrenheit | Same family |
| 7, bit 1 | Sound on | CS5225 (follows the command), meaning from App |
| 7, bit 2 | Probe pairing | App |
| 7, bit 3 | Timer running | Same family |
| 7, bits 4–5 | "Probe mode" | App |
| 7, bit 6 | Alarm is sounding | CS5225 (set when the meat reached the alarm), meaning from Same family |
| 8 | Number of probes | CS5225 (1) |

### Version, type `FF`

The CS5225 sends `CC DD 0A FF 10 15 0F 02 00 EC`, the same as the device documented by
open-meat-probe. The meaning of the bytes is unknown, so no firmware version is shown.

### Battery

The app adds 122 to the raw byte and shows four levels. The integration shows the same
levels, not a percentage, because no relation to a percentage is known.

| Level | Probe, raw | Base, raw |
|---|---|---|
| Full | 138 and up | 153 and up |
| High | 120–137 | 136–152 |
| Medium | 90–119 | 98–135 |
| Low | Below 90 | Below 98 |

The CS5225 capture has 158 for the probe, and 174 and 184 for the base. The thresholds
come from the app and have not been checked against a battery that runs down.

## Example

`CC DD 0A 01 4E 9E 07 7F 04 B6` from the CS5225: probe 1, 4E is 78 − 50 = 28 °C, alarm at
7F or 127 − 50 = 77 °C, data received.

## Commands

Commands have the header `CC AA 0A` and the same checksum. This project uses two
types.

Type `01` sets the alarm temperature of probe 1:

| Byte | Value |
|---|---|
| d0 | The temperature byte from the latest report |
| d1 | The battery byte from the latest report + 122, lowest 8 bits |
| d2 | The food type from the latest report |
| d3 | The new alarm temperature + 50 |
| d4 | The high half of the status byte from the latest report |

`CC AA 0A 01 59 05 00 6E 00 5F` sets 60 °C. The thermometer has accepted the command when
its next probe report has the new alarm temperature.

Evidence: [open-meat-probe](https://github.com/Coffee0297/open-meat-probe/blob/main/docs/PROTOCOL.md)
reports it as confirmed on a thermometer with the same version bytes as the CS5225. A CS5225
changed its alarm after this command more than ten times and reported each new value. After it
had been disconnected, it reported 77 °C again.

Type `0F` changes settings of the base. This project uses it for the sound, the unit
and to stop an alarm:

| Byte | Value |
|---|---|
| d0, d1 | The timer from the latest report |
| d2, d4 | 0 |
| d3 | Bit 0 Fahrenheit, bit 1 sound, bit 3 timer running, bit 6 alarm. Bits that do not change repeat the latest report. |

`CC AA 0A 0F 01 2C 00 02 00 4C` turns the sound on and `CC AA 0A 0F 01 2C 00 00 00 4E`
turns it off, with the timer at 300 seconds. To stop an alarm, bits 3 and 6 are cleared.

The source is the same. There, the sound and the unit are confirmed on the related
thermometer; stopping an alarm comes from reading the app and is not confirmed. A CS5225
accepted the sound command and reported each change. **The unit and stopping an alarm have
not been tested on one.** The app repeats the stop command up to 6 times. This
project sends it once and reports an error if the alarm goes on.

The timer is left out: starting it made the related base beep at once, and its use is
unknown.
