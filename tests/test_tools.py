"""Tests for the diagnostic tools that work on files.

All captures here are synthetic, except for third-party frames from the fixtures.
"""

from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import re
import struct
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import _common
import advertisement_capture
import gatt_explorer
import hci_analyzer
import notification_capture
import packet_analyzer
import pytest
import temperature_correlator

from .common import FRAMES, PROBE_FRAME, synthetic_probe

TOOLS = Path(__file__).parent.parent / "tools"
UUID = notification_capture.DATA_CHARACTERISTIC
PEER = "00:00:5E:00:53:01"
START = datetime(2026, 1, 1, tzinfo=UTC)
MICROSECONDS = int(START.timestamp()) * 1_000_000


def _acl(att: bytes, *, start: bool = True) -> bytes:
    """Wrap data in L2CAP (for a first fragment) and an HCI ACL packet."""
    body = struct.pack("<HH", len(att), 0x0004) + att if start else att
    return b"\x02" + struct.pack("<HH", 0x40 | (0x2000 if start else 0x1000), 0) + body


def _hci_packets() -> list[bytes]:
    peer = bytes.fromhex(PEER.replace(":", ""))[::-1]
    connected = b"\x04\x3e\x13\x01\x00\x40\x00\x00\x00" + peer + bytes(7)
    payload = b"\x02\x01\x06\x09\x09JOYBIBIQ"
    advertisement = (
        b"\x04\x3e\x00\x02\x01\x00\x00" + peer + bytes((len(payload),)) + payload
    ) + b"\xc0"
    uuid = bytes.fromhex(UUID.replace("-", ""))[::-1]
    discovery = b"\x09\x15" + struct.pack("<HBH", 0x20, 0x10, 0x21) + uuid
    notification = _acl(b"\x1b\x21\x00" + PROBE_FRAME)
    return [
        advertisement,
        connected,
        _acl(discovery),
        notification,
        # The same notification in two fragments.
        notification[:12],
        _acl(notification[12:], start=False),
        _acl(b"\x0a\x30\x00"),
        _acl(b"\x0b\x64"),
        b"\x04",
        b"\x02\x40",
    ]


def _btsnoop(packets: list[bytes]) -> bytes:
    content = b"btsnoop\0" + struct.pack(">II", 1, 1002)
    for packet in packets:
        size = len(packet)
        time = MICROSECONDS + hci_analyzer.BTSNOOP_EPOCH
        content += struct.pack(">IIIIq", size, size, 0, 0, time) + packet
    return content


def _pcap(packets: list[bytes]) -> bytes:
    content = b"\xd4\xc3\xb2\xa1" + struct.pack("<HHiIII", 2, 4, 0, 0, 65535, 201)
    for packet in packets:
        size = len(packet) + 4
        content += struct.pack("<IIII", MICROSECONDS // 1_000_000, 0, size, size)
        content += bytes(4) + packet
    return content


def _block(kind: int, body: bytes) -> bytes:
    body += bytes(-len(body) % 4)
    size = struct.pack("<I", len(body) + 12)
    return struct.pack("<I", kind) + size + body + size


def _pcapng(packets: list[bytes]) -> bytes:
    content = _block(0x0A0D0D0A, struct.pack("<IHHq", 0x1A2B3C4D, 1, 0, -1))
    content += _block(1, struct.pack("<HHI", 187, 0, 0))
    for packet in packets:
        size = len(packet)
        header = struct.pack(
            "<IIIII", 0, MICROSECONDS >> 32, MICROSECONDS & 0xFFFFFFFF, size, size
        )
        content += _block(6, header + packet)
    return content


def _run(monkeypatch: pytest.MonkeyPatch, module: object, *arguments: object) -> int:
    monkeypatch.setattr("sys.argv", ["tool", *map(str, arguments)])
    return module.main()  # type: ignore[attr-defined, no-any-return]


@pytest.mark.parametrize("build", [_btsnoop, _pcap, _pcapng])
def test_hci_capture(
    build: object,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    capture = tmp_path / "capture.bin"
    capture.write_bytes(build(_hci_packets()))  # type: ignore[operator]
    output = tmp_path / "out.jsonl"
    assert (
        _run(
            monkeypatch,
            hci_analyzer,
            capture,
            "--advertisements",
            "--output",
            output,
        )
        == 0
    )
    records = [json.loads(line) for line in output.read_text().splitlines()]
    assert [(item["kind"], item["source"]) for item in records] == [
        ("advertisement", "advertisement"),
        ("notification", UUID),
        ("notification", UUID),
        ("read-response", "handle:0x0030"),
    ]
    assert records[1]["data"] == records[2]["data"] == PROBE_FRAME.hex()
    assert records[1]["time"] == START.isoformat()
    text = output.read_text() + capsys.readouterr().out
    assert PEER not in text
    assert "24 °C" in text


@pytest.mark.parametrize("build", [_btsnoop, _pcap, _pcapng])
def test_truncated_hci_captures_do_not_crash(build: object) -> None:
    content = build(_hci_packets())  # type: ignore[operator]
    for size in range(len(content)):
        decoder = hci_analyzer.HciDecoder()
        try:
            for time, packet in hci_analyzer.read_hci(content[:size]):
                decoder.feed(time, packet)
        except _common.ToolError:
            pass


def test_other_files_are_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    file = tmp_path / "notes.txt"
    file.write_text("hello")
    assert _run(monkeypatch, hci_analyzer, file) == 1
    assert "Not a btsnoop" in capsys.readouterr().err
    assert _run(monkeypatch, packet_analyzer, file) == 1
    assert "not valid JSON" in capsys.readouterr().err


def _write_capture(path: Path, temperatures: list[int]) -> None:
    with _common.RecordWriter(path) as writer:
        for index, temperature in enumerate(temperatures):
            time = (START + timedelta(minutes=index)).isoformat()
            writer.write(
                {
                    "time": time,
                    "kind": "notification",
                    "source": UUID,
                    "data": synthetic_probe(temperature).hex(),
                }
            )
            writer.write(
                {
                    "time": time,
                    "kind": "reference",
                    "quantity": "temperature",
                    "value": temperature,
                }
            )


@pytest.mark.parametrize("suffix", ["jsonl", "csv"])
def test_correlator_finds_the_temperature(
    suffix: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    capture = tmp_path / f"capture.{suffix}"
    _write_capture(capture, [20, 35, 47, 80])
    assert _run(monkeypatch, temperature_correlator, capture) == 0
    lines = capsys.readouterr().out.splitlines()
    assert any("uint8" in line and "raw × 1 -50" in line for line in lines)


def test_correlator_needs_different_values(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    capture = tmp_path / "capture.jsonl"
    _write_capture(capture, [20, 20, 20, 21])
    assert _run(monkeypatch, temperature_correlator, capture) == 1
    assert "At least 3 different" in capsys.readouterr().err


def test_packet_analyzer_recognizes_the_checksum(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    frames = [bytes.fromhex(item["data"]) for item in FRAMES["probe_frames"]]
    assert packet_analyzer.find_checksums(frames) == ["XOR of all preceding bytes"]
    assert packet_analyzer.find_checksums(frames[:1]) == []

    capture = tmp_path / "capture.jsonl"
    _write_capture(capture, [20, 35, 47])
    assert _run(monkeypatch, packet_analyzer, capture) == 0
    assert "XOR of all preceding bytes" in capsys.readouterr().out
    assert _run(monkeypatch, packet_analyzer, capture, "--compare", 0, 1) == 0
    assert capsys.readouterr().out.count("^^") == 2


def test_a_capture_never_overwrites_a_file(tmp_path: Path) -> None:
    file = tmp_path / "capture.jsonl"
    file.write_text("keep")
    with pytest.raises(_common.ToolError), _common.RecordWriter(file):
        pass
    assert file.read_text() == "keep"


def test_typed_values() -> None:
    temperature = notification_capture.parse_reference("24,5\n")
    assert temperature is not None
    assert (temperature["quantity"], temperature["value"]) == ("temperature", 24.5)
    battery = notification_capture.parse_reference("battery 80")
    assert battery is not None
    assert (battery["quantity"], battery["value"]) == ("battery", 80)
    assert notification_capture.parse_reference("hot") is None


def test_advertisement_records_accept_an_empty_payload() -> None:
    data = SimpleNamespace(manufacturer_data={}, service_data={}, service_uuids=[])
    records = advertisement_capture.advertisement_records(
        "device-1", -60, "JOYBIBIQ", data
    )
    assert records
    assert all(not item.get("data") for item in records)


@pytest.mark.parametrize("path", sorted(TOOLS.glob("*.*")), ids=lambda path: path.name)
def test_tools_never_write_to_the_thermometer(path: Path) -> None:
    assert not re.search(
        r"write_gatt|write_descriptor|writeValue", path.read_text(encoding="utf-8")
    )


def _gatt(service: str, uuid: str, properties: list[str]) -> SimpleNamespace:
    item = SimpleNamespace(uuid=uuid, handle=1, properties=properties, descriptors=[])
    return SimpleNamespace(uuid=service, description="", characteristics=[item])


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Return a device with a firmware update service, and stop after connecting."""
    client = MagicMock(start_notify=AsyncMock(), read_gatt_char=AsyncMock())
    client.read_gatt_char.return_value = b"ok"
    client.__aenter__.return_value = client
    client.services = [
        _gatt("01020304-0506-1000-8000-00805f9b34fb", UUID, ["notify", "read"]),
        _gatt(
            "F000FFC0-0451-4000-B000-000000000000",
            "f000ffc1-0451-4000-b000-000000000000",
            ["notify", "read"],
        ),
        _gatt(
            "0000180a-0000-1000-8000-00805f9b34fb",
            "00002a23-0000-1000-8000-00805f9b34fb",
            ["read"],
        ),
    ]
    monkeypatch.setattr("bleak.BleakClient", lambda *args, **kwargs: client)
    for tool in (notification_capture, gatt_explorer):
        monkeypatch.setattr(tool, "find_device", AsyncMock())
    monkeypatch.setattr(notification_capture, "_read_references", AsyncMock())
    return client


async def test_firmware_update_service_is_left_alone(client: MagicMock) -> None:
    arguments = SimpleNamespace(
        output=None, all=True, characteristic="", duration=0, read=True
    )
    await notification_capture.capture(arguments)
    (call,) = client.start_notify.await_args_list
    assert call.args[0].uuid == UUID

    await gatt_explorer.explore(arguments)
    (call,) = client.read_gatt_char.await_args_list
    assert call.args[0].uuid == UUID


def test_labels_and_names_from_other_devices(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    label = _common.anonymize(PEER)
    assert label == _common.anonymize(PEER.lower())
    monkeypatch.setattr(_common, "_SALT", b"another run")
    assert label != _common.anonymize(PEER)

    _common.print_table([("\x1b[2Jname",)], ("Name",))
    assert "\x1b" not in capsys.readouterr().out
