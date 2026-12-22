# Research

What is known about the Sobczyk CS5225, where it comes from, and how certain it is.
Research was done on 2026-12-22.

## Conclusion

The CS5225 is a rebranded device from the JOYBIBIQ family. This was confirmed on a
physical unit: it advertises as `JOYBIBIQ`, has the same GATT layout, sends the same
frames, and reports the same version bytes as a JOYBIBIQ device that others have
documented. Who makes the electronics is not known.

## The product

| Fact | Source |
|---|---|
| CS5225 is EAN 5740007815225. Sobczyk model numbers are the last four digits of the EAN. | Danish retail listing (Elgiganten, item 840655); the pattern also fits CS-3724 and 5740007833724 |
| One wireless probe, base with display and 800 mAh battery, timer 0–99 minutes, IP67, 150 m stated range, made in China | Retail listing |
| Temperature range 0–100 °C. One retailer states 0–275 °C. | Retail listings; the manual says at most 100 °C |
| The manual for the 2024 "Trådløst Bluetooth Stegetermometer" names the app JOYBIBIQ | [Sobczyk's manuals](https://shop.caspersobczyk.dk/pages/find-din-manual). It does not state a model number. |
| Manuals for the 2025 models with one and two probes name the app CHEFBBQ | Same page |

Newer Sobczyk thermometers therefore use another protocol, and this integration does
not support them.

## Evidence from a physical CS5225

Collected by the owner of the device on 2026-12-22.

| Finding | Evidence |
|---|---|
| Advertises as `JOYBIBIQ` with flags and a name, and nothing else | Advertisement recorded by Home Assistant |
| Accepts connections, needs no pairing | nRF Connect log and capture |
| Services and characteristics as listed in [PROTOCOL.md](PROTOCOL.md) | nRF Connect log |
| 42 notifications, all valid JOYBIBIQ frames | [Capture](../tests/fixtures/cs5225_capture.json) made with `tools/web_capture.html` |
| Temperature equals the display at 28 °C, and is within one degree of a value typed as 30 °C while it was rising | Same capture |
| Alarm temperature equals the display at 77 °C | Same capture, and the owner's reading |

## Sources for the protocol

- [open-meat-probe](https://github.com/Coffee0297/open-meat-probe/blob/main/docs/PROTOCOL.md)
  (MIT): the most complete description. Its author combined captures from a base board
  marked `HKW-BQJ-N-BT 20230831_V1.1` with a reading of the original app.
- [HA-Joybibiq](https://github.com/Jocke1970/HA-Joybibiq) (MIT): independent work on an
  Apkezel thermometer. It agrees on the frame layout, temperature and alarm temperature.

What was read from the app shows what the manufacturer intended. It does not prove
what a CS5225 does, so [PROTOCOL.md](PROTOCOL.md) marks it separately. The app itself was
not examined in this project. The
[Google Play page](https://play.google.com/store/apps/details?id=cn.android.bleProbe)
does not describe the data format.

## Comparison with other thermometers

None of these work with the CS5225.

| Family | How it differs | Source |
|---|---|---|
| CHEFBBQ | Same service and characteristics, but 16-byte frames with 1/100 °C, and it needs a write every 30 seconds to keep sending | [fhempy](https://github.com/fhempy/fhempy), [homey-chefbbq](https://github.com/JSCarlsen/homey-chefbbq) |
| Inkbird, iBBQ | Matched on names such as `iBBQ*`; iBBQ uses service FFF0 and a login | Home Assistant `inkbird` |
| ThermoPro | Sends readings in advertisements; names such as `TP96*` | Home Assistant `thermopro` |
| MEATER | Own GATT layout with tip and ambient values. Home Assistant's integration uses the cloud. | [meaterble](https://github.com/nathanfaber/meaterble), Home Assistant `meater` |
| Weber iGrill | Needs an authorization step after connecting | [esphome-igrill](https://github.com/bendikwa/esphome-igrill) |
| Tuya BLE | Needs a device ID and an encryption key from the Tuya cloud | [ha_tuya_ble](https://github.com/PlusPlus-ua/ha_tuya_ble) |
| GrillEye | No public description of the protocol was found, so it could not be compared | – |
| Probe Plus, ToGrill, Chef iQ | Matched on manufacturer IDs, which the CS5225 does not send | Home Assistant `probe_plus`, `togrill`, `chef_iq` |
| AIBBQ A5S | Service 43f4b114…, 15-byte frames | [a5s-termomeeter](https://github.com/ukeskyla-beep/a5s-termomeeter) |
| CXL001 | Service 18424398…, text values | [perfectemp](https://github.com/DowLucas/perfectemp) |
