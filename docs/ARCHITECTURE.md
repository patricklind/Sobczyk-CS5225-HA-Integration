# Architecture

```
Advertisement ──► Home Assistant Bluetooth ──► ThermometerConnection ──► decode_notification
 (any adapter        (picks adapter or               (bluetooth.py)           (protocol.py)
  or proxy)           proxy)                                                       │
                                                                                   ▼
 thermometer entities ◄────────────── ThermometerCoordinator ◄──────────────── frames
                                                │ (coordinator.py)
                                                ▼
 cooking helper entities ◄── CookingCoordinator ── CookingTracker (cooking.py)
```

| File | Responsibility |
|---|---|
| `protocol.py`, `models.py` | Decode frames and build commands. No Bluetooth, no Home Assistant. |
| `bluetooth.py` | Connect, subscribe, reconnect, clean up |
| `coordinator.py` | Hold the latest data and tell the entities |
| `cooking.py` | Calculate sessions, rates and estimates. Knows nothing about Bluetooth. |
| `store.py` | Keep the session and the connection switch across restarts |
| `config_flow.py` | Discovery, setup and options |
| `sensor.py` and the other platforms | Entities |
| `diagnostics.py` | Export without addresses |

## Decisions

**An active connection.** The thermometer puts no measurements in its advertisements.
The integration only connects when it is heard, and it never scans by itself.

**Push instead of polling.** Data arrives as notifications. Nothing is requested,
so the integration causes no extra radio traffic while connected.

**Discovery by name.** `JOYBIBIQ` is all the device offers. Setup therefore connects once
and requires a valid probe or base frame before it creates anything. Another product with
the same name but another format is rejected.

**Few commands.** The integration enables notifications, which writes the standard
Bluetooth descriptor. Commands set the alarm temperature, the sound and the unit of the
base, or stop its alarm. Each is sent once, when a user asks for it, and counts as done when
the base reports the new value. The rest of the command repeats the latest report, as the
app does.

**The target is also the alarm.** Choosing a preset or a target sends it to the base, because
a target that the base ignores looks broken. It is sent when it is chosen and not after a
later reconnection, so nothing is written without a user behind it.

**One device in Home Assistant.** The names of calculated entities start with "Cooking
helper", so that they are not taken for functions of the hardware. They can be turned off.

**Setup succeeds while the thermometer is off,** because that is its normal state between
meals. Its entities are then unavailable.

## Connection handling

1. Wait until an adapter that can connect hears the thermometer.
2. Connect through `bleak-retry-connector`. Home Assistant picks the adapter for each
   attempt, so another one can take over after a failure.
3. Subscribe, and pass on every valid frame.
4. If nothing valid arrives within the "data expires after" time, disconnect.
5. Always disconnect cleanly, then go back to step 1.

| Setting | Value |
|---|---|
| Connection timeout | 60 seconds for up to two attempts; option, 30–120 |
| Data expires after | 90 seconds; option, 45–600 |
| Wait after a failure | 5 seconds, doubling to 300 |
| After 8 failures in a row | One attempt every 15 minutes while the device is heard |

A session that delivered valid data resets the count. So does the "Retry connection"
button, and a device that disappears and comes back.

The "Bluetooth connection" switch releases the connection, so the phone app can be used.

## Data that is not trusted

A notification is dropped as a whole if its length, header or checksum is wrong. It is
counted and shows up in the diagnostics. Frames of an unknown type are ignored. The meat
temperature is unknown when the base says that it has no signal from the probe.
