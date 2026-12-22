# Troubleshooting

## The thermometer is not discovered

1. Turn on the base, take the probe out, and close the phone app or turn off Bluetooth on
   the phone. While a phone is connected, the thermometer cannot be found.
2. Open **Settings > Devices & services > Bluetooth** and look at the advertisement
   monitor. Is `JOYBIBIQ` listed?
   - **No:** the base is off or too far from an adapter.
   - **Yes, but not connectable:** only a device that listens hears it, such as a Shelly.
     Move the base closer to a Bluetooth adapter or an ESPHome proxy with `active: true`.
3. If the name is `CHEFBBQ`, or something else, the model is not supported.

## Setup fails

| Message | What to do |
|---|---|
| Could not connect | Close the phone app and any browser page connected to the thermometer, and move the base closer to a proxy. Then try again; Home Assistant avoids an adapter that just failed. The log has the technical reason. |
| Connected, but no data | Take the probe out of the base and wait until the display shows a temperature |
| Not the data format this integration supports | Make a capture as described in [REVERSE_ENGINEERING.md](REVERSE_ENGINEERING.md) and open an issue |
| No adapter or proxy that allows connections | Add one; see [INSTALLATION.md](INSTALLATION.md) |

## Entities are unavailable

This is normal while the base is off. Otherwise look at **Connected**:

- **Off:** check the **Bluetooth connection** switch. After several failures the waits
  get longer, up to 15 minutes; press **Retry connection** to try at once.
- **On, but no meat temperature:** if **Probe signal** is off, the base does not hear the
  probe. Charge the probe or move the base closer.

## The connection drops often

Move the base or a proxy closer. Metal, such as a grill lid or an oven, blocks much of the
signal. The base relays the probe, so the distance from the base to the adapter matters
as much as that from the probe to the base.

## The phone app cannot connect

Home Assistant uses the only connection. Turn off the **Bluetooth connection** switch.

## A control does not change the thermometer

- **Preset and target** set the alarm temperature on the base, if the thermometer is
  connected when you choose them. Otherwise press **Use target as alarm on base** later.
  The kind of meat shown on the base does not change.
- **Session and reset** only work inside Home Assistant. The session values stay empty
  until you turn on **Cooking session** and a new reading arrives.
- **Alarm sound on base** must be on for the base to beep.

If a change gives an error, the base did not report the new value within 10 seconds. The command
is not repeated. Check the display, and report it with the diagnostics.

**Retry connection** is greyed out while the thermometer is connected, because there is
nothing to retry.

## Battery level

The thermometer reports a raw value, which is shown in the same four steps as in its own
app. There is no percentage.

## Collect information for an issue

1. Turn on debug logging under **Settings > Devices & services > Sobczyk CS5225**, repeat
   the problem and turn it off again. The log can contain Bluetooth addresses; remove
   them.
2. Choose three dots > **Download diagnostics**. The file has no address and contains the
   last 50 notifications.
