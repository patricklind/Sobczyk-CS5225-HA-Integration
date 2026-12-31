# Security

## Report a problem

Use [private vulnerability reporting](https://github.com/patricklind/Sobczyk-CS5225-HA-Integration/security/advisories/new).
Do not open a public issue. Only the newest version gets fixes.

## Security review

Review of version 0.1.2, 2026-12-31. It covers the source code and automated
tests; nobody has tried to attack a real device. No critical issues are known.

| Area | Assessment |
|---|---|
| **Authentication and encryption** | The thermometer has none. Anyone within Bluetooth range can read the temperature, connect to it, and send it commands. The integration cannot change that. |
| **Impersonation** | A device that copies the address and the format can send false temperatures. This cannot be detected. Do not let an automation that could cause harm depend on this thermometer alone. |
| **Malformed data** | A notification with a wrong length, header or checksum is dropped and counted. Unknown frame types are ignored. The tests cover truncated, extended and altered data. |
| **Input validation** | The options and the target have limits. Stored state is checked when it is loaded. |
| **Unsafe writes** | The integration has two kinds of commands: the alarm temperature (1–100 °C), and the sound, display unit and alarm state of the base. Each is sent once, only when a user or an automation changes that setting or the cooking target or presses one of the two alarm buttons, and only to the command characteristic of the thermometer's own service. The tools contain no commands. The firmware update service is never touched. |
| **Denial of service** | Another device can occupy the only connection. The integration waits longer after each connection without valid data, up to 15 minutes, and at least 5 seconds after any other. It does not try at all while the thermometer is not heard. The log of received data is limited to 50 entries, and cooking samples to one per second for 10 minutes. |
| **Connection abuse** | There is one connection per thermometer, and it is closed when the entry is unloaded or Home Assistant stops. |
| **Diagnostics** | The Bluetooth address and the name of the entry are left out. If the address occurs in received data, it is replaced. |
| **Identifiers** | Home Assistant stores the Bluetooth address, which it needs to connect. The last four characters appear in names. |
| **Network** | The integration and the tools make no network requests. |
| **Dependencies** | The integration installs no packages; it uses those that come with Home Assistant. The tools need `bleak` 3.1.0. PyPI listed no known vulnerabilities for `bleak`, `bleak-retry-connector` and `habluetooth` on the review date. |
| **Release** | GitHub Actions are pinned to commits, except Home Assistant's hassfest, which has no versions. It runs with read access only. |

Logs from Home Assistant, above all debug logs, can contain Bluetooth addresses. Remove them before you
share a log.
