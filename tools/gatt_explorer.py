"""List the GATT services of a device and optionally read values.

Never writes, and never reads from firmware update services.
"""

from argparse import ArgumentParser, Namespace
import json
from pathlib import Path
import sys
from typing import Any

from _common import ToolError, add_device_arguments, find_device, run_async

# Texas Instruments over-the-air download, reported on JOYBIBIQ hardware.
FIRMWARE_UPDATE_PREFIX = "f000ffc"


async def explore(args: Namespace) -> None:
    """Connect once and describe the services."""
    from bleak import BleakClient  # noqa: PLC0415
    from bleak.exc import BleakError  # noqa: PLC0415

    if args.output and args.output.exists():
        raise ToolError(f"{args.output} already exists; choose another name")
    device = await find_device(args)
    services: list[dict[str, Any]] = []
    async with BleakClient(device) as client:
        for service in client.services:
            firmware_update = service.uuid.lower().startswith(FIRMWARE_UPDATE_PREFIX)
            suffix = "  (firmware update, left alone)" if firmware_update else ""
            print(f"\nService {service.uuid}  {service.description}{suffix}")
            characteristics = []
            for item in service.characteristics:
                entry: dict[str, Any] = {
                    "uuid": item.uuid,
                    "handle": item.handle,
                    "properties": sorted(item.properties),
                    "descriptors": [found.uuid for found in item.descriptors],
                }
                print(f"  {item.uuid}  {', '.join(entry['properties'])}")
                if args.read and "read" in item.properties and not firmware_update:
                    try:
                        value = bytes(await client.read_gatt_char(item))
                    except BleakError as err:
                        print(f"    could not read: {err}")
                    else:
                        entry["value"] = value.hex()
                        text = value.decode("ascii", "replace")
                        shown = f"  {text!r}" if text.isprintable() else ""
                        print(f"    {value.hex(' ') or '(empty)'}{shown}")
                characteristics.append(entry)
            services.append({"uuid": service.uuid, "characteristics": characteristics})
    if args.output:
        args.output.write_text(json.dumps(services, indent=2) + "\n", encoding="utf-8")
        print(f"\nSaved to {args.output}", file=sys.stderr)


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    add_device_arguments(parser)
    parser.add_argument(
        "--read", action="store_true", help="also read readable characteristics"
    )
    parser.add_argument("--output", type=Path, help="new .json file")
    return run_async(explore(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
