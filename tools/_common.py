"""Shared helpers for the diagnostic tools.

Every capture tool writes the same record format, one JSON object per line, so
the analysis tools work on any capture:

    {"time": "...", "kind": "notification", "source": "<uuid>", "data": "ccdd..."}
    {"time": "...", "kind": "reference", "quantity": "temperature", "value": 24.0}

None of the tools writes to a characteristic.
"""

from argparse import ArgumentParser, Namespace
from collections.abc import Iterable, Iterator
import csv
from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import secrets
import sys
from types import TracebackType
from typing import Any, Self, TextIO

DEFAULT_NAME = "JOYBIBIQ"
CSV_FIELDS = ("time", "kind", "source", "data", "quantity", "value", "device", "rssi")

# Texas Instruments over-the-air download, present on JOYBIBIQ hardware. Nothing in the
# tools reads from it or subscribes to it.
FIRMWARE_UPDATE_PREFIX = "f000ffc"

# New for each run: without it, an address can be found by trying them all.
_SALT = secrets.token_bytes(16)

type Record = dict[str, Any]


class ToolError(Exception):
    """A problem to report to the user without a traceback."""


@dataclass(frozen=True, slots=True)
class Packet:
    """One captured packet."""

    time: datetime
    source: str
    data: bytes


@dataclass(frozen=True, slots=True)
class Reference:
    """A value read from the thermometer display by a person."""

    time: datetime
    quantity: str
    value: float


def now() -> str:
    """Return the current time in UTC."""
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def anonymize(address: str) -> str:
    """Return a label that does not reveal a Bluetooth address.

    A device keeps its label for as long as the tool runs.
    """
    return "device-" + hashlib.sha256(_SALT + address.upper().encode()).hexdigest()[:8]


def is_firmware_update(service_uuid: str) -> bool:
    """Return whether a service updates the firmware and must be left alone."""
    return service_uuid.lower().startswith(FIRMWARE_UPDATE_PREFIX)


def printable(text: str) -> str:
    """Replace control characters, which could change what a terminal shows."""
    return "".join(char if char.isprintable() else "\ufffd" for char in text)


def device_label(address: str, show_address: bool) -> str:
    """Return the address only if the user asked for it."""
    return address if show_address else anonymize(address)


class RecordWriter:
    """Write records as JSON lines or CSV, chosen by the file suffix."""

    def __init__(self, path: Path | None) -> None:
        """Open the output. Without a path, records are only printed."""
        self._path = path
        self._file: TextIO | None = None
        self._csv: csv.DictWriter[str] | None = None

    def __enter__(self) -> Self:
        """Open the file."""
        if self._path is not None:
            try:
                self._file = self._path.open("x", encoding="utf-8", newline="")
            except FileExistsError as err:
                raise ToolError(
                    f"{self._path} already exists; choose another name"
                ) from err
            if self._path.suffix.lower() == ".csv":
                self._csv = csv.DictWriter(
                    self._file, CSV_FIELDS, extrasaction="ignore"
                )
                self._csv.writeheader()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the file."""
        if self._file is not None:
            self._file.close()

    def write(self, record: Record) -> None:
        """Write one record right away, so an aborted capture is still useful."""
        if self._file is None:
            return
        if self._csv is not None:
            self._csv.writerow(record)
        else:
            self._file.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._file.flush()


def read_records(path: Path) -> Iterator[Record]:
    """Read a capture written by any of the tools."""
    try:
        with path.open(encoding="utf-8", newline="") as file:
            if path.suffix.lower() == ".csv":
                yield from csv.DictReader(file)
                return
            for number, line in enumerate(file, 1):
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as err:
                    raise ToolError(f"{path}:{number}: not valid JSON") from err
                if not isinstance(record, dict):
                    raise ToolError(f"{path}:{number}: not a record")
                yield record
    except (OSError, UnicodeDecodeError) as err:
        raise ToolError(f"Cannot read {path}: {err}") from err


def load_capture(
    path: Path, source: str | None = None
) -> tuple[list[Packet], list[Reference]]:
    """Return the packets, optionally from one source, and the references."""
    packets: list[Packet] = []
    references: list[Reference] = []
    for record in read_records(path):
        try:
            if record.get("kind") == "reference":
                references.append(
                    Reference(
                        datetime.fromisoformat(record["time"]),
                        record["quantity"],
                        float(record["value"]),
                    )
                )
            elif record.get("data"):
                if source and source.lower() not in str(record["source"]).lower():
                    continue
                packets.append(
                    Packet(
                        datetime.fromisoformat(record["time"]),
                        str(record["source"]),
                        bytes.fromhex(record["data"]),
                    )
                )
        except (KeyError, TypeError, ValueError) as err:
            raise ToolError(f"{path}: invalid record: {err!r}") from err
    return packets, references


def describe_frame(data: bytes) -> str:
    """Describe JOYBIBIQ frames, or return an empty string for other data."""
    parts = []
    if not data or len(data) % 10:
        return ""
    for start in range(0, len(data), 10):
        frame = data[start : start + 10]
        check = 0
        for byte in frame:
            check ^= byte
        if frame[:3] != b"\xcc\xdd\x0a" or check:
            return ""
        if frame[3] in (1, 2):
            parts.append(
                f"probe {frame[3]}: {frame[4] - 50} °C, alarm {frame[7] - 50} °C, "
                f"battery raw {frame[5]}, status 0x{frame[8]:02x}"
            )
        elif frame[3] == 0x0F:
            parts.append(
                f"base: battery raw {frame[6]}, status 0x{frame[7]:02x}, "
                f"probes {frame[8]}"
            )
        else:
            parts.append(f"type 0x{frame[3]:02x}")
    return "; ".join(parts)


def add_device_arguments(parser: ArgumentParser) -> None:
    """Add the options that select a device."""
    parser.add_argument(
        "--name",
        default=DEFAULT_NAME,
        help="start of the advertised name (default: %(default)s)",
    )
    parser.add_argument(
        "--address", help="exact address (Linux) or system identifier (macOS)"
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30,
        help="seconds to search for the device (default: %(default)s)",
    )


async def find_device(args: Namespace) -> Any:
    """Find the selected device."""
    from bleak import BleakScanner  # noqa: PLC0415

    print("Searching for the thermometer…", file=sys.stderr)
    if args.address:
        device = await BleakScanner.find_device_by_address(args.address, args.timeout)
    else:
        prefix = args.name.upper()
        device = await BleakScanner.find_device_by_filter(
            lambda found, data: (
                (data.local_name or found.name or "").upper().startswith(prefix)
            ),
            args.timeout,
        )
    if device is None:
        raise ToolError(
            "Not found. Turn on the base, take the probe out and close the phone app."
        )
    return device


def run_async(coroutine: Any) -> int:
    """Run a Bluetooth tool with readable errors."""
    import asyncio  # noqa: PLC0415

    from bleak.exc import BleakError  # noqa: PLC0415

    try:
        asyncio.run(coroutine)
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
    except (BleakError, ToolError, TimeoutError, OSError) as err:
        print(f"Error: {err or type(err).__name__}", file=sys.stderr)
        return 1
    return 0


def print_table(rows: Iterable[tuple[Any, ...]], header: tuple[str, ...]) -> None:
    """Print rows in aligned columns."""
    table = [header, *(tuple(printable(str(cell)) for cell in row) for row in rows)]
    widths = [max(len(row[index]) for row in table) for index in range(len(header))]
    for row in table:
        print(
            "  ".join(
                cell.ljust(width) for cell, width in zip(row, widths, strict=True)
            ).rstrip()
        )
