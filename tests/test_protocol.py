"""Tests for the frame decoder."""

from collections import Counter
import json
from pathlib import Path
from typing import Any

import pytest

from custom_components.sobczyk_cs5225.exceptions import FrameError
from custom_components.sobczyk_cs5225.models import (
    BaseFrame,
    BatteryLevel,
    ProbeFrame,
    UnknownFrame,
    VersionFrame,
)
from custom_components.sobczyk_cs5225.protocol import (
    base_battery_level,
    decode_frame,
    decode_notification,
    probe_battery_level,
)

from .common import BASE_FRAME, FRAMES, PROBE_FRAME, synthetic_frame, synthetic_probe


@pytest.mark.parametrize("expected", FRAMES["probe_frames"])
def test_captured_probe_frames(expected: dict[str, Any]) -> None:
    frame = decode_frame(bytes.fromhex(expected["data"]))
    assert isinstance(frame, ProbeFrame)
    assert frame.probe == 1
    assert frame.temperature == expected["temperature"]
    assert frame.alarm_temperature == expected["alarm_temperature"]
    assert frame.battery_raw == expected["battery_raw"]
    assert frame.signal_lost is expected["signal_lost"]
    assert frame.has_reading is not expected["signal_lost"]
    assert not frame.battery_low
    assert not frame.alarm_reached


@pytest.mark.parametrize("expected", FRAMES["base_frames"])
def test_captured_base_frames(expected: dict[str, Any]) -> None:
    frame = decode_frame(bytes.fromhex(expected["data"]))
    assert isinstance(frame, BaseFrame)
    assert frame.timer_seconds == expected["timer_seconds"]
    assert frame.battery_raw == expected["battery_raw"]
    assert frame.alarm_sounding is expected["alarm_sounding"]
    assert frame.probe_count == expected["probe_count"]


@pytest.mark.parametrize("expected", FRAMES["version_frames"])
def test_captured_version_frames(expected: dict[str, Any]) -> None:
    frame = decode_frame(bytes.fromhex(expected["data"]))
    assert frame == VersionFrame(bytes.fromhex(expected["payload"]))


@pytest.mark.parametrize("temperature", [-50, -1, 0, 100, 205])
def test_temperature_range_of_the_encoding(temperature: int) -> None:
    frame = decode_frame(synthetic_probe(temperature))
    assert isinstance(frame, ProbeFrame)
    assert frame.temperature == temperature


@pytest.mark.parametrize(
    ("status", "low", "reached", "received", "lost"),
    [
        (0x01, True, False, False, False),
        (0x02, False, True, False, False),
        (0x04, False, False, True, False),
        (0x08, False, False, False, True),
        (0xF0, False, False, False, False),
    ],
)
def test_probe_status_bits(
    status: int, low: bool, reached: bool, received: bool, lost: bool
) -> None:
    frame = decode_frame(synthetic_probe(20, status=status))
    assert isinstance(frame, ProbeFrame)
    assert (
        frame.battery_low,
        frame.alarm_reached,
        frame.data_received,
        frame.signal_lost,
    ) == (low, reached, received, lost)
    assert frame.has_reading is (received and not lost)


def test_second_probe_is_told_apart() -> None:
    frame = decode_frame(synthetic_probe(20, probe=2))
    assert isinstance(frame, ProbeFrame)
    assert frame.probe == 2


def test_unknown_type_is_kept() -> None:
    assert decode_frame(synthetic_frame(0x42, b"\x01\x02\x03\x04\x05")) == (
        UnknownFrame(0x42, b"\x01\x02\x03\x04\x05")
    )


@pytest.mark.parametrize(
    "data",
    [
        b"",
        PROBE_FRAME[:1],
        PROBE_FRAME[:-1],
        PROBE_FRAME + b"\x00",
        b"\xcc\xaa" + PROBE_FRAME[2:],
        b"\xcc\xdd\x0b" + PROBE_FRAME[3:],
        PROBE_FRAME[:-1] + bytes((PROBE_FRAME[-1] ^ 1,)),
        bytes(10),
        b"\xff" * 10,
        b"\x00" * 512,
    ],
)
def test_malformed_data_is_rejected(data: bytes) -> None:
    with pytest.raises(FrameError):
        decode_frame(data)
    with pytest.raises(FrameError):
        decode_notification(data)


def test_every_single_bit_error_is_detected() -> None:
    for position in range(len(PROBE_FRAME) * 8):
        damaged = bytearray(PROBE_FRAME)
        damaged[position // 8] ^= 1 << position % 8
        with pytest.raises(FrameError):
            decode_frame(bytes(damaged))


def test_notification_with_several_frames() -> None:
    frames = decode_notification(BASE_FRAME + PROBE_FRAME)
    assert [type(frame) for frame in frames] == [BaseFrame, ProbeFrame]


def test_one_bad_frame_rejects_the_notification() -> None:
    with pytest.raises(FrameError):
        decode_notification(PROBE_FRAME + bytes(10))


@pytest.mark.parametrize(
    ("raw", "level"),
    [
        (0, BatteryLevel.LOW),
        (89, BatteryLevel.LOW),
        (90, BatteryLevel.MEDIUM),
        (120, BatteryLevel.HIGH),
        (137, BatteryLevel.HIGH),
        (138, BatteryLevel.FULL),
        (255, BatteryLevel.FULL),
    ],
)
def test_probe_battery_level(raw: int, level: BatteryLevel) -> None:
    assert probe_battery_level(raw) is level


@pytest.mark.parametrize(
    ("raw", "level"),
    [
        (97, BatteryLevel.LOW),
        (98, BatteryLevel.MEDIUM),
        (136, BatteryLevel.HIGH),
        (153, BatteryLevel.FULL),
    ],
)
def test_base_battery_level(raw: int, level: BatteryLevel) -> None:
    assert base_battery_level(raw) is level


def test_capture_from_a_physical_cs5225() -> None:
    """Every notification decodes, and the values follow the display."""
    capture = json.loads(
        (Path(__file__).parent / "fixtures" / "cs5225_capture.json").read_text()
    )
    probes: list[tuple[float, ProbeFrame]] = []
    kinds: Counter[type] = Counter()
    for item in capture["notifications"]:
        for frame in decode_notification(bytes.fromhex(item["data"])):
            kinds[type(frame)] += 1
            if isinstance(frame, ProbeFrame):
                probes.append((item["seconds"], frame))
    assert kinds == {ProbeFrame: 20, BaseFrame: 21, VersionFrame: 1}
    assert all(frame.probe == 1 and frame.has_reading for _, frame in probes)
    temperatures = [frame.temperature for _, frame in probes]
    assert temperatures == sorted(temperatures)
    assert (temperatures[0], temperatures[-1]) == (28, 31)

    alarm = capture["alarm_temperature_on_display"]
    assert {frame.alarm_temperature for _, frame in probes} == {alarm}

    # The temperature was rising, so the display and the typed value can lag.
    for reading in capture["display_readings"]:
        latest = [frame for seconds, frame in probes if seconds <= reading["seconds"]][
            -1
        ]
        assert abs(latest.temperature - reading["temperature"]) <= 1


def test_reports_after_the_alarm_was_changed() -> None:
    """The alarm and the food type differ from the first capture."""
    path = Path(__file__).parent / "fixtures" / "cs5225_capture.json"
    reports = json.loads(path.read_text())["later_reports"]["data"]
    *bases, probe = (decode_frame(bytes.fromhex(data)) for data in reports)
    assert all(isinstance(b, BaseFrame) and b.timer_seconds == 300 for b in bases)
    assert isinstance(probe, ProbeFrame)
    assert (probe.temperature, probe.alarm_temperature, probe.food_type) == (25, 52, 0)
