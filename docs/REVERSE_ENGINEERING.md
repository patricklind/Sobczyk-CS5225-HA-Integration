# Captures and protocol analysis

The tools help to check the protocol on a device, or to study one that behaves
differently. They only listen: no tool writes to a characteristic.

Captures can identify a device. The Python tools replace addresses with labels unless
`--show-address` is given. Look through a file before you share it. Git ignores captures
in this repository.

## The simplest capture

[`tools/web_capture.html`](../tools/web_capture.html) needs no installation.

1. Turn off Bluetooth on the phone, turn on the base and take the probe out.
2. Open the file in Chrome or Edge on a computer, press **Connect** and choose `JOYBIBIQ`.
   On macOS, allow Bluetooth for the browser if asked.
3. Type the temperature on the display and press **Save temperature**. Repeat it at a few
   different temperatures.
4. Press **Download file**.

## Python tools

They run on Linux and macOS with Python 3.14 or newer.

```
python3 -m venv .venv
. .venv/bin/activate
pip install -r tools/requirements.txt
```

On macOS, allow Bluetooth for the terminal under **System Settings > Privacy & Security >
Bluetooth**. macOS shows an identifier of its own instead of the Bluetooth address.

| Tool | Purpose |
|---|---|
| `ble_scanner.py` | List devices, with manufacturer and service data |
| `advertisement_capture.py` | Record every advertisement |
| `gatt_explorer.py` | List services and characteristics, and optionally read values |
| `notification_capture.py` | Record notifications while you type what the display shows |
| `packet_analyzer.py` | Find constants, counters and checksums; compare packets |
| `temperature_correlator.py` | Find the bytes that follow the temperature or battery |
| `hci_analyzer.py` | Read Android and Wireshark captures |

`--help` describes the options. Output files are JSON lines, or CSV if the name ends in
`.csv`.

### Check the temperature

```
python tools/notification_capture.py --output capture.jsonl
```

Type the temperature on the display at each step, when it has settled:

1. Room temperature.
2. Ice water, about 0 °C.
3. Warm water, about 40 °C and 60 °C.
4. Hot water, about 80 °C. Do not exceed the limit in the manual.

Then:

```
python tools/temperature_correlator.py capture.jsonl
python tools/packet_analyzer.py capture.jsonl
```

For the battery, type `battery 3` for three bars and so on over a full discharge, and add
`--quantity battery` to the correlator.

## Capture the traffic of the Android app

Only needed to study something that the notifications do not show.

1. Turn on **Developer options** and **Enable Bluetooth HCI snoop log**, then turn
   Bluetooth off and on.
2. Use the app with the thermometer. Write down what you do, and when.
3. Turn the log off again and create a bug report: **Developer options > Take bug
   report**, or `adb bugreport report.zip`.
4. Find `btsnoop_hci.log` in the ZIP, usually in `FS/data/misc/bluetooth/logs`.
5. Run `python tools/hci_analyzer.py btsnoop_hci.log --output app.jsonl`.

The log holds the traffic of **every** Bluetooth device the phone used, and the bug report
holds much more about the phone. Never share either. Share only the output of
`hci_analyzer.py`, limited to the thermometer: `--source 0a16` for what the app sends and
`--source 0a17` for the readings. If the log starts after the phone connected, the sources are
called `handle:0x…` instead. Find the one whose data starts with `cc aa` or `cc dd`.

### Wireshark

Open the same log in Wireshark. Useful filters are `btatt`, `btatt.opcode == 0x1b` for
notifications and `btatt.opcode == 0x52` for writes. Save a selection as pcapng to use it
with `hci_analyzer.py`. A radio sniffer gives another link type, which the tool rejects.
