"""Describe the structure of captured packets: constants, counters, checksums."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from collections.abc import Callable
from functools import reduce
from itertools import pairwise
from operator import xor
from pathlib import Path
import sys

from _common import (
    Packet,
    ToolError,
    describe_frame,
    load_capture,
    print_table,
    printable,
)

type Checksum = Callable[[bytes], int]


def _crc8(polynomial: int, initial: int) -> Checksum:
    def _calculate(data: bytes) -> int:
        crc = initial
        for byte in data:
            crc ^= byte
            for _ in range(8):
                crc = ((crc << 1) ^ polynomial if crc & 0x80 else crc << 1) & 0xFF
        return crc

    return _calculate


CHECKSUMS: dict[str, Checksum] = {
    "XOR of all preceding bytes": lambda data: reduce(xor, data, 0),
    "sum of all preceding bytes": lambda data: sum(data) & 0xFF,
    "negated sum": lambda data: -sum(data) & 0xFF,
    "inverted sum": lambda data: ~sum(data) & 0xFF,
    "CRC-8 (0x07)": _crc8(0x07, 0x00),
    "CRC-8/MAXIM bits unreflected (0x31)": _crc8(0x31, 0x00),
    "CRC-8 (0x31, init 0xFF)": _crc8(0x31, 0xFF),
}


def find_checksums(packets: list[bytes]) -> list[str]:
    """Return the checksums that explain the last byte of every packet.

    At least three different packets are required, because one match in 256 is
    a coincidence.
    """
    distinct = {packet for packet in packets if len(packet) > 2}
    if len(distinct) < 3:
        return []
    return [
        name
        for name, calculate in CHECKSUMS.items()
        if all(calculate(packet[:-1]) == packet[-1] for packet in distinct)
    ]


def describe_offset(values: list[int]) -> str:
    """Summarize how one byte behaves over time."""
    distinct = set(values)
    if len(distinct) == 1:
        return "constant"
    steps = {(after - before) % 256 for before, after in pairwise(values)}
    if steps == {1}:
        return "counter"
    return f"{len(distinct)} values"


def compare(first: bytes, second: bytes) -> str:
    """Mark the bytes that differ between two packets."""
    width = max(len(first), len(second))
    marks = [
        "  " if first[index : index + 1] == second[index : index + 1] else "^^"
        for index in range(width)
    ]
    return f"{first.hex(' ')}\n{second.hex(' ')}\n{' '.join(marks)}".rstrip()


def analyze(packets: list[Packet]) -> None:
    """Print a report for each source and packet length."""
    groups: defaultdict[tuple[str, int], list[Packet]] = defaultdict(list)
    for packet in packets:
        groups[packet.source, len(packet.data)].append(packet)
    for (source, length), group in sorted(groups.items()):
        seconds = (group[-1].time - group[0].time).total_seconds()
        print(
            f"\n{printable(source)}: {len(group)} packets of {length} bytes in {seconds:.0f} s"
        )
        data = [packet.data for packet in group]
        rows = []
        for offset in range(length):
            values = [packet[offset] for packet in data]
            rows.append(
                (
                    offset,
                    f"{min(values):02x}",
                    f"{max(values):02x}",
                    describe_offset(values),
                )
            )
        print_table(rows, ("OFFSET", "MIN", "MAX", "BEHAVIOUR"))
        matches = find_checksums(data)
        print("Last byte:", ", ".join(matches) or "no known checksum found")
        print("Most common packets:")
        for common, count in Counter(data).most_common(5):
            print(f"  {count:5}  {common.hex(' ')}  {describe_frame(common)}".rstrip())


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help=".jsonl or .csv capture")
    parser.add_argument("--source", help="only sources containing this text")
    parser.add_argument(
        "--compare",
        nargs=2,
        type=int,
        metavar=("FIRST", "SECOND"),
        help="show the difference between two packets, counted from 0",
    )
    args = parser.parse_args()
    try:
        packets, _ = load_capture(args.capture, args.source)
        if not packets:
            raise ToolError("The capture contains no packets")
        if args.compare:
            if not all(0 <= index < len(packets) for index in args.compare):
                raise ToolError(f"Choose numbers from 0 to {len(packets) - 1}")
            print(compare(*(packets[index].data for index in args.compare)))
        else:
            analyze(packets)
    except ToolError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
