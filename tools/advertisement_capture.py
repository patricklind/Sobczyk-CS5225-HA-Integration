"""Record every advertisement from a device. Read-only, never connects."""

from argparse import ArgumentParser, Namespace
import asyncio
from pathlib import Path
import sys
from typing import Any

from _common import DEFAULT_NAME, Record, RecordWriter, device_label, now, run_async


def advertisement_records(device: str, rssi: int, name: str, data: Any) -> list[Record]:
    """Return one record for each payload in an advertisement."""
    common = {"time": now(), "device": device, "rssi": rssi, "name": name}
    records = [
        {**common, "kind": "advertisement", "source": f"manufacturer:0x{key:04x}"}
        | {"data": value.hex()}
        for key, value in data.manufacturer_data.items()
    ]
    records += [
        {**common, "kind": "advertisement", "source": f"service:{key}"}
        | {"data": value.hex()}
        for key, value in data.service_data.items()
    ]
    if not records:
        records.append(
            {**common, "kind": "advertisement", "source": "name-only", "data": ""}
        )
    records[0]["service_uuids"] = list(data.service_uuids)
    return records


async def capture(args: Namespace) -> None:
    """Capture until the duration ends or the user stops."""
    from bleak import BleakScanner  # noqa: PLC0415

    count = 0
    with RecordWriter(args.output) as writer:

        def _detected(device: Any, data: Any) -> None:
            nonlocal count
            name = data.local_name or device.name or ""
            if not name.upper().startswith(args.name.upper()):
                return
            label = device_label(device.address, args.show_address)
            for record in advertisement_records(label, data.rssi, name, data):
                count += 1
                writer.write(record)
                print(
                    record["time"],
                    label,
                    data.rssi,
                    record["source"],
                    record["data"] or "-",
                )

        async with BleakScanner(_detected):
            print("Capturing. Press Ctrl+C to stop.", file=sys.stderr)
            if args.duration:
                await asyncio.sleep(args.duration)
            else:
                await asyncio.Event().wait()
    print(f"{count} records.", file=sys.stderr)


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument(
        "--name", default=DEFAULT_NAME, help="start of the name; '' for every device"
    )
    parser.add_argument("--duration", type=float, help="seconds (default: no limit)")
    parser.add_argument("--output", type=Path, help="new .jsonl or .csv file")
    parser.add_argument(
        "--show-address", action="store_true", help="record real addresses"
    )
    return run_async(capture(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
