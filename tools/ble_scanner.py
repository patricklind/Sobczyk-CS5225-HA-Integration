"""List Bluetooth Low Energy devices in range. Read-only."""

from argparse import ArgumentParser, Namespace
import json
import sys
from typing import Any

from _common import device_label, print_table, run_async


async def scan(args: Namespace) -> None:
    """Scan for a while and print what was heard."""
    from bleak import BleakScanner  # noqa: PLC0415

    print(f"Scanning for {args.duration:g} seconds…", file=sys.stderr)
    found = await BleakScanner.discover(timeout=args.duration, return_adv=True)
    devices: list[dict[str, Any]] = [
        {
            "device": device_label(device.address, args.show_address),
            "name": data.local_name or device.name or "",
            "rssi": data.rssi,
            "service_uuids": data.service_uuids,
            "manufacturer_data": {
                f"0x{key:04x}": value.hex()
                for key, value in data.manufacturer_data.items()
            },
            "service_data": {
                key: value.hex() for key, value in data.service_data.items()
            },
        }
        for device, data in found.values()
        if args.name.upper() in (data.local_name or device.name or "").upper()
    ]
    devices.sort(key=lambda item: -item["rssi"])
    if args.json:
        print(json.dumps(devices, indent=2, ensure_ascii=False))
        return
    print_table(
        (
            (
                item["name"] or "(no name)",
                item["rssi"],
                item["device"],
                " ".join(item["service_uuids"]) or "-",
                " ".join(f"{k}:{v}" for k, v in item["manufacturer_data"].items())
                or "-",
            )
            for item in devices
        ),
        ("NAME", "RSSI", "DEVICE", "SERVICES", "MANUFACTURER DATA"),
    )


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, default=10, help="seconds to scan")
    parser.add_argument("--name", default="", help="only names containing this text")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument(
        "--show-address", action="store_true", help="show real addresses"
    )
    return run_async(scan(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
