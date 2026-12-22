"""Extract Bluetooth LE data from an HCI capture.

Reads Android HCI snoop logs (btsnoop) and Wireshark files (pcap and pcapng)
that contain Bluetooth HCI packets. Writes the record format of the other
tools. Addresses are replaced by labels unless --show-address is given.
"""

from argparse import ArgumentParser
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
import struct
import sys

from _common import Record, RecordWriter, ToolError, describe_frame, device_label

BTSNOOP_MAGIC = b"btsnoop\0"
BTSNOOP_H4 = 1002
# Microseconds from year 0 to 1970, as used by btsnoop.
BTSNOOP_EPOCH = 0x00DCDDB30F2F8000
UNIX_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

LINKTYPE_H4 = 187
LINKTYPE_H4_WITH_DIRECTION = 201

H4_ACL = 0x02
H4_EVENT = 0x04
ATT_CHANNEL = 0x0004

ATT_KINDS = {
    0x0B: "read-response",
    0x12: "write",
    0x1B: "notification",
    0x1D: "indication",
    0x52: "write",
}

type HciPacket = tuple[datetime, bytes]


def _timestamp(microseconds: int) -> datetime:
    try:
        return UNIX_EPOCH + timedelta(microseconds=microseconds)
    except OverflowError as err:
        raise ToolError("The capture contains an invalid time") from err


def _read_btsnoop(content: bytes) -> Iterator[HciPacket]:
    _, datalink = struct.unpack_from(">II", content, 8)
    if datalink != BTSNOOP_H4:
        raise ToolError(f"Unsupported btsnoop datalink type {datalink}")
    position = 16
    while position + 24 <= len(content):
        _, included, _, _, time = struct.unpack_from(">IIIIq", content, position)
        position += 24
        if position + included > len(content):
            break  # The log was cut off while it was being written.
        yield _timestamp(time - BTSNOOP_EPOCH), content[position : position + included]
        position += included


def _strip_direction(linktype: int, data: bytes) -> bytes:
    if linktype == LINKTYPE_H4_WITH_DIRECTION:
        return data[4:]
    if linktype == LINKTYPE_H4:
        return data
    raise ToolError(
        f"Unsupported link type {linktype}. Only Bluetooth HCI captures are supported."
    )


def _read_pcap(content: bytes) -> Iterator[HciPacket]:
    order, divisor = {
        b"\xd4\xc3\xb2\xa1": ("<", 1),
        b"\xa1\xb2\xc3\xd4": (">", 1),
        b"\x4d\x3c\xb2\xa1": ("<", 1000),
        b"\xa1\xb2\x3c\x4d": (">", 1000),
    }[content[:4]]
    (linktype,) = struct.unpack_from(f"{order}I", content, 20)
    position = 24
    while position + 16 <= len(content):
        seconds, fraction, included, _ = struct.unpack_from(
            f"{order}IIII", content, position
        )
        position += 16
        if position + included > len(content):
            break
        yield (
            _timestamp(seconds * 1_000_000 + fraction // divisor),
            _strip_direction(linktype, content[position : position + included]),
        )
        position += included


def _ticks_per_second(options: bytes, order: str) -> int:
    position = 0
    while position + 4 <= len(options):
        code, length = struct.unpack_from(f"{order}HH", options, position)
        if code == 0:
            break
        if code == 9 and length == 1:
            value = options[position + 4]
            return int(2 ** (value & 0x7F) if value & 0x80 else 10**value)
        position += 4 + (length + 3) // 4 * 4
    return 1_000_000


def _read_pcapng(content: bytes) -> Iterator[HciPacket]:
    order = "<"
    interfaces: list[tuple[int, int]] = []
    position = 0
    while position + 12 <= len(content):
        if content[position : position + 4] == b"\x0a\x0d\x0d\x0a":
            magic = content[position + 8 : position + 12]
            order = "<" if magic == b"\x4d\x3c\x2b\x1a" else ">"
            interfaces = []
        kind, length = struct.unpack_from(f"{order}II", content, position)
        if length < 12 or position + length > len(content):
            break
        body = content[position + 8 : position + length - 4]
        if kind == 1:
            (linktype,) = struct.unpack_from(f"{order}H", body)
            interfaces.append((linktype, _ticks_per_second(body[8:], order)))
        elif kind == 6:
            interface, high, low, included, _ = struct.unpack_from(
                f"{order}IIIII", body
            )
            if interface >= len(interfaces):
                raise ToolError("The capture refers to an unknown interface")
            linktype, ticks = interfaces[interface]
            time = ((high << 32) | low) * 1_000_000 // ticks
            yield _timestamp(time), _strip_direction(linktype, body[20 : 20 + included])
        position += length


def read_hci(content: bytes) -> Iterator[HciPacket]:
    """Return H4 packets from any supported file format."""
    try:
        if content.startswith(BTSNOOP_MAGIC):
            yield from _read_btsnoop(content)
        elif content[:4] == b"\x0a\x0d\x0d\x0a":
            yield from _read_pcapng(content)
        elif content[:4] in (
            b"\xd4\xc3\xb2\xa1",
            b"\xa1\xb2\xc3\xd4",
            b"\x4d\x3c\xb2\xa1",
            b"\xa1\xb2\x3c\x4d",
        ):
            yield from _read_pcap(content)
        else:
            raise ToolError("Not a btsnoop, pcap or pcapng file")
    except struct.error as err:
        raise ToolError("The capture is damaged") from err


def _uuid(raw: bytes) -> str:
    if len(raw) == 2:
        return f"0000{raw[::-1].hex()}-0000-1000-8000-00805f9b34fb"
    text = raw[::-1].hex()
    return f"{text[:8]}-{text[8:12]}-{text[12:16]}-{text[16:20]}-{text[20:]}"


def _address(raw: bytes) -> str:
    return raw[::-1].hex(":").upper()


@dataclass(slots=True)
class _Connection:
    """State of one LE connection."""

    address: str | None = None
    characteristics: dict[int, str] = field(default_factory=dict)
    buffer: bytes = b""
    reading: int | None = None


class HciDecoder:
    """Follow connections and extract attribute values and advertisements."""

    def __init__(self, *, show_address: bool = False) -> None:
        """Initialize the decoder."""
        self._show_address = show_address
        self._connections: dict[int, _Connection] = {}

    def feed(self, time: datetime, packet: bytes) -> list[Record]:
        """Decode one H4 packet, ignoring anything incomplete."""
        try:
            if packet[:1] == bytes((H4_EVENT,)):
                return self._event(time, packet[1:])
            if packet[:1] == bytes((H4_ACL,)):
                return self._acl(time, packet[1:])
        except IndexError, struct.error:
            return []
        return []

    def _event(self, time: datetime, event: bytes) -> list[Record]:
        code, parameters = event[0], event[2:]
        if code == 0x05:
            (handle,) = struct.unpack_from("<H", parameters, 1)
            self._connections.pop(handle & 0x0FFF, None)
        elif code == 0x3E and parameters[0] in (0x01, 0x0A):
            if parameters[1] == 0:
                (handle,) = struct.unpack_from("<H", parameters, 2)
                self._connections[handle & 0x0FFF] = _Connection(
                    _address(parameters[6:12])
                )
        elif code == 0x3E and parameters[0] == 0x02:
            return self._legacy_reports(time, parameters)
        elif code == 0x3E and parameters[0] == 0x0D:
            return self._extended_reports(time, parameters)
        return []

    def _legacy_reports(self, time: datetime, parameters: bytes) -> list[Record]:
        records = []
        position = 2
        for _ in range(parameters[1]):
            address = _address(parameters[position + 2 : position + 8])
            length = parameters[position + 8]
            data = parameters[position + 9 : position + 9 + length]
            records.append(self._advertisement(time, address, data))
            position += 10 + length
        return records

    def _extended_reports(self, time: datetime, parameters: bytes) -> list[Record]:
        records = []
        position = 2
        for _ in range(parameters[1]):
            address = _address(parameters[position + 3 : position + 9])
            length = parameters[position + 23]
            data = parameters[position + 24 : position + 24 + length]
            records.append(self._advertisement(time, address, data))
            position += 24 + length
        return records

    def _advertisement(self, time: datetime, address: str, data: bytes) -> Record:
        return {
            "time": time.isoformat(),
            "kind": "advertisement",
            "source": "advertisement",
            "device": device_label(address, self._show_address),
            "data": data.hex(),
        }

    def _acl(self, time: datetime, packet: bytes) -> list[Record]:
        header, _ = struct.unpack_from("<HH", packet)
        connection = self._connections.setdefault(header & 0x0FFF, _Connection())
        payload = packet[4:]
        if (header >> 12) & 0x03 == 0x01:
            connection.buffer += payload
        else:
            connection.buffer = payload
        if len(connection.buffer) < 4:
            return []
        length, channel = struct.unpack_from("<HH", connection.buffer)
        if len(connection.buffer) < 4 + length:
            return []
        data = connection.buffer[4 : 4 + length]
        connection.buffer = b""
        if channel != ATT_CHANNEL or not data:
            return []
        return self._attribute(time, connection, data)

    def _attribute(
        self, time: datetime, connection: _Connection, data: bytes
    ) -> list[Record]:
        opcode = data[0]
        if opcode == 0x09:
            self._learn_characteristics(connection, data)
        elif opcode == 0x0A:
            (connection.reading,) = struct.unpack_from("<H", data, 1)
        elif opcode in ATT_KINDS:
            if opcode == 0x0B:
                handle, value = connection.reading, data[1:]
                connection.reading = None
            else:
                (handle,) = struct.unpack_from("<H", data, 1)
                value = data[3:]
            if handle is None:
                return []
            address = connection.address
            return [
                {
                    "time": time.isoformat(),
                    "kind": ATT_KINDS[opcode],
                    "source": connection.characteristics.get(
                        handle, f"handle:0x{handle:04x}"
                    ),
                    "device": (
                        device_label(address, self._show_address)
                        if address
                        else "unknown"
                    ),
                    "data": value.hex(),
                }
            ]
        return []

    @staticmethod
    def _learn_characteristics(connection: _Connection, data: bytes) -> None:
        """Remember UUIDs from a characteristic discovery response."""
        size = data[1]
        if size not in (7, 21):
            return
        for start in range(2, len(data) - size + 1, size):
            (handle,) = struct.unpack_from("<H", data, start + 3)
            connection.characteristics[handle] = _uuid(data[start + 5 : start + size])


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="btsnoop, pcap or pcapng file")
    parser.add_argument("--output", type=Path, help="new .jsonl or .csv file")
    parser.add_argument(
        "--advertisements", action="store_true", help="include advertisements"
    )
    parser.add_argument("--source", help="only sources containing this text")
    parser.add_argument(
        "--show-address", action="store_true", help="show real addresses"
    )
    args = parser.parse_args()
    decoder = HciDecoder(show_address=args.show_address)
    count = 0
    try:
        content = args.capture.read_bytes()
        with RecordWriter(args.output) as writer:
            for time, packet in read_hci(content):
                for record in decoder.feed(time, packet):
                    if record["kind"] == "advertisement" and not args.advertisements:
                        continue
                    if (
                        args.source
                        and args.source.lower() not in record["source"].lower()
                    ):
                        continue
                    count += 1
                    writer.write(record)
                    print(
                        record["time"],
                        record["device"],
                        record["kind"],
                        record["source"],
                        record["data"],
                        describe_frame(bytes.fromhex(record["data"])),
                    )
    except (OSError, ToolError) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    print(f"{count} records.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
