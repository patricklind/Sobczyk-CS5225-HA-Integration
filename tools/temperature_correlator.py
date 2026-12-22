"""Find the bytes that follow the values a person read from the display.

Works for temperature and, with --quantity battery, for battery values. A match
is a hint, not proof: use references spread over a wide range.
"""

from argparse import ArgumentParser
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
import sys

from _common import Packet, Reference, ToolError, load_capture, print_table

MIN_DISTINCT_REFERENCES = 3

ENCODINGS: dict[str, tuple[int, Callable[[bytes], int]]] = {
    "uint8": (1, lambda raw: raw[0]),
    "uint16 little-endian": (2, lambda raw: int.from_bytes(raw, "little")),
    "uint16 big-endian": (2, lambda raw: int.from_bytes(raw, "big")),
    "int16 little-endian": (2, lambda raw: int.from_bytes(raw, "little", signed=True)),
    "int16 big-endian": (2, lambda raw: int.from_bytes(raw, "big", signed=True)),
}


@dataclass(frozen=True, slots=True)
class Match:
    """A field that can be converted to the reference by scale and offset."""

    prefix: str
    offset: int
    encoding: str
    scale: float
    constant: float
    worst_error: float
    pairs: int


def fit(raw: list[float], values: list[float]) -> tuple[float, float, float] | None:
    """Return scale, constant and worst error of the best straight line."""
    mean_raw = sum(raw) / len(raw)
    mean_value = sum(values) / len(values)
    spread = sum((item - mean_raw) ** 2 for item in raw)
    if not spread:
        return None
    scale = (
        sum(
            (item - mean_raw) * (value - mean_value)
            for item, value in zip(raw, values, strict=True)
        )
        / spread
    )
    constant = mean_value - scale * mean_raw
    worst = max(
        abs(scale * item + constant - value)
        for item, value in zip(raw, values, strict=True)
    )
    return scale, constant, worst


def pair(
    packets: list[Packet], references: list[Reference], max_age: float
) -> list[tuple[bytes, float]]:
    """Pair each reference with the packet closest in time."""
    pairs = []
    for reference in references:
        closest = min(packets, key=lambda packet: abs(packet.time - reference.time))
        if abs((closest.time - reference.time).total_seconds()) <= max_age:
            pairs.append((closest.data, reference.value))
    return pairs


def correlate(
    packets: list[Packet],
    references: list[Reference],
    *,
    max_age: float,
    tolerance: float,
    prefix_length: int,
) -> list[Match]:
    """Try every offset and encoding within each packet type."""
    groups: dict[tuple[str, bytes, int], list[Packet]] = {}
    for packet in packets:
        key = (packet.source, packet.data[:prefix_length], len(packet.data))
        groups.setdefault(key, []).append(packet)
    matches = []
    for (_, prefix, length), group in groups.items():
        pairs = pair(group, references, max_age)
        if len({value for _, value in pairs}) < MIN_DISTINCT_REFERENCES:
            continue
        for encoding, (size, decode) in ENCODINGS.items():
            for offset in range(length - size + 1):
                raw = [float(decode(data[offset : offset + size])) for data, _ in pairs]
                result = fit(raw, [value for _, value in pairs])
                if result is None or result[2] > tolerance:
                    continue
                matches.append(
                    Match(prefix.hex(" "), offset, encoding, *result, len(pairs))
                )
    return sorted(matches, key=lambda match: match.worst_error)


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="capture with references")
    parser.add_argument("--quantity", default="temperature")
    parser.add_argument("--source", help="only sources containing this text")
    parser.add_argument(
        "--max-age", type=float, default=30, help="seconds between packet and value"
    )
    parser.add_argument("--tolerance", type=float, default=1, help="allowed error")
    parser.add_argument(
        "--prefix-length",
        type=int,
        default=4,
        help="leading bytes that tell packet types apart",
    )
    args = parser.parse_args()
    try:
        packets, references = load_capture(args.capture, args.source)
        references = [item for item in references if item.quantity == args.quantity]
        if len({item.value for item in references}) < MIN_DISTINCT_REFERENCES:
            raise ToolError(
                f"At least {MIN_DISTINCT_REFERENCES} different {args.quantity} values "
                "are needed. Record more with notification_capture.py."
            )
        if not packets:
            raise ToolError("The capture contains no packets")
        matches = correlate(
            packets,
            references,
            max_age=args.max_age,
            tolerance=args.tolerance,
            prefix_length=args.prefix_length,
        )
    except ToolError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    if not matches:
        print("No field follows the values.")
        return 0
    print_table(
        (
            (
                match.prefix,
                match.offset,
                match.encoding,
                f"raw × {match.scale:.4g} {match.constant:+.4g}",
                f"{match.worst_error:.2f}",
                match.pairs,
            )
            for match in matches
        ),
        ("PACKET", "OFFSET", "ENCODING", "CONVERSION", "WORST ERROR", "PAIRS"),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
