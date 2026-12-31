"""Record notifications together with the values on the thermometer display.

While it runs, type what the display shows and press Enter:

    24          the temperature is 24 °C
    battery 80  any other quantity, here a battery of 80 %

The tool only enables notifications. It never writes to a characteristic.
"""

from argparse import ArgumentParser, Namespace
import asyncio
from pathlib import Path
import sys
from typing import Any

from _common import (
    Record,
    RecordWriter,
    ToolError,
    add_device_arguments,
    describe_frame,
    find_device,
    is_firmware_update,
    now,
    run_async,
)

DATA_CHARACTERISTIC = "000084cf-f7e3-55b4-6c4c-9fd140100a17"


def parse_reference(line: str) -> Record | None:
    """Parse a typed display value."""
    words = line.replace(",", ".").split()
    if not words or len(words) > 2:
        return None
    try:
        value = float(words[-1])
    except ValueError:
        return None
    quantity = words[0].lower() if len(words) == 2 else "temperature"
    return {"time": now(), "kind": "reference", "quantity": quantity, "value": value}


async def _read_references(writer: RecordWriter) -> None:
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader()
    await loop.connect_read_pipe(
        lambda: asyncio.StreamReaderProtocol(reader), sys.stdin
    )
    while line := await reader.readline():
        record = parse_reference(line.decode(errors="replace"))
        if record is None:
            print("Type a number, or a name and a number.", file=sys.stderr)
            continue
        writer.write(record)
        print(f"{record['time']}  noted {record['quantity']} = {record['value']:g}")


async def capture(args: Namespace) -> None:
    """Subscribe and record until stopped or disconnected."""
    from bleak import BleakClient  # noqa: PLC0415

    device = await find_device(args)
    disconnected = asyncio.Event()
    with RecordWriter(args.output) as writer:

        def _received(characteristic: Any, data: bytearray) -> None:
            record = {
                "time": now(),
                "kind": "notification",
                "source": characteristic.uuid,
                "data": data.hex(),
            }
            writer.write(record)
            print(f"{record['time']}  {data.hex(' ')}  {describe_frame(bytes(data))}")

        async with BleakClient(
            device, disconnected_callback=lambda _: disconnected.set()
        ) as client:
            wanted = [
                item
                for service in client.services
                if not is_firmware_update(service.uuid)
                for item in service.characteristics
                if {"notify", "indicate"} & set(item.properties)
                and (args.all or item.uuid.lower() == args.characteristic.lower())
            ]
            if not wanted:
                raise ToolError(
                    "The characteristic was not found. Run gatt_explorer.py, "
                    "then try again with --characteristic or --all."
                )
            for item in wanted:
                await client.start_notify(item, _received)
            print("Capturing. Type display values; Ctrl+C stops.", file=sys.stderr)
            references = asyncio.create_task(_read_references(writer))
            try:
                async with asyncio.timeout(args.duration):
                    await disconnected.wait()
                print("The thermometer disconnected.", file=sys.stderr)
            except TimeoutError:
                print("Done.", file=sys.stderr)
            finally:
                references.cancel()


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    add_device_arguments(parser)
    parser.add_argument("--characteristic", default=DATA_CHARACTERISTIC)
    parser.add_argument(
        "--all",
        action="store_true",
        help="subscribe to every characteristic, except for firmware updates",
    )
    parser.add_argument("--duration", type=float, help="seconds (default: no limit)")
    parser.add_argument("--output", type=Path, help="new .jsonl or .csv file")
    return run_async(capture(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
