"""The JOYBIBIQ frame format used by the Sobczyk CS5225.

This module has no Home Assistant or Bluetooth dependencies. It decodes data sent
by the thermometer and builds the commands that a user can ask for.

Evidence for every field is recorded in docs/PROTOCOL.md.
"""

from functools import reduce
from operator import xor
from typing import Final

from .exceptions import FrameError
from .models import (
    BaseFrame,
    BatteryLevel,
    Frame,
    ProbeFrame,
    UnknownFrame,
    VersionFrame,
)

NOTIFY_CHARACTERISTIC_UUID: Final = "000084cf-f7e3-55b4-6c4c-9fd140100a17"

SERVICE_UUID: Final = "01020304-0506-1000-8000-00805f9b34fb"
COMMAND_CHARACTERISTIC_UUID: Final = "000084cf-f7e3-55b4-6c4c-9fd140100a16"

FRAME_LENGTH: Final = 10
FRAME_HEADER: Final = bytes((0xCC, 0xDD, FRAME_LENGTH))
COMMAND_HEADER: Final = bytes((0xCC, 0xAA, FRAME_LENGTH))

TYPE_PROBE_1: Final = 0x01
TYPE_PROBE_2: Final = 0x02
TYPE_BASE: Final = 0x0F
TYPE_VERSION: Final = 0xFF

TEMPERATURE_OFFSET: Final = 50
# Reported battery values are this much lower than those in commands.
_BATTERY_OFFSET: Final = 122

ALARM_MIN: Final = 1
ALARM_MAX: Final = 100

# Raw bytes at or above which the vendor app shows full, high and medium.
_PROBE_BATTERY_STEPS: Final = (138, 120, 90)
_BASE_BATTERY_STEPS: Final = (153, 136, 98)


def checksum(data: bytes) -> int:
    """Return the XOR of all bytes."""
    return reduce(xor, data, 0)


def decode_frame(data: bytes) -> Frame:
    """Decode exactly one frame, or raise FrameError."""
    if len(data) != FRAME_LENGTH:
        raise FrameError(f"expected {FRAME_LENGTH} bytes, got {len(data)}")
    if data[:3] != FRAME_HEADER:
        raise FrameError("unexpected header")
    if checksum(data[:-1]) != data[-1]:
        raise FrameError("checksum mismatch")

    frame_type = data[3]
    payload = data[4:9]
    if frame_type in (TYPE_PROBE_1, TYPE_PROBE_2):
        return ProbeFrame(
            probe=frame_type,
            temperature=payload[0] - TEMPERATURE_OFFSET,
            battery_raw=payload[1],
            food_type=payload[2],
            alarm_temperature=payload[3] - TEMPERATURE_OFFSET,
            status=payload[4],
        )
    if frame_type == TYPE_BASE:
        return BaseFrame(
            timer_seconds=int.from_bytes(payload[:2], "big"),
            battery_raw=payload[2],
            status=payload[3],
            probe_count=payload[4],
        )
    if frame_type == TYPE_VERSION:
        return VersionFrame(payload)
    return UnknownFrame(frame_type, payload)


def decode_notification(data: bytes) -> list[Frame]:
    """Decode a notification, which can hold several whole frames.

    The notification is rejected as a whole if any part of it is malformed,
    because frame boundaries can then no longer be trusted.
    """
    if not data or len(data) % FRAME_LENGTH:
        raise FrameError(f"length {len(data)} is not a multiple of {FRAME_LENGTH}")
    return [
        decode_frame(data[start : start + FRAME_LENGTH])
        for start in range(0, len(data), FRAME_LENGTH)
    ]


def build_alarm_command(probe: ProbeFrame, alarm_temperature: int) -> bytes:
    """Return the command that sets the alarm temperature of a probe.

    The command repeats the latest report from the probe, as the vendor app does,
    so that nothing but the alarm temperature changes.
    """
    if not ALARM_MIN <= alarm_temperature <= ALARM_MAX:
        raise ValueError(f"alarm temperature out of range: {alarm_temperature}")
    body = COMMAND_HEADER + bytes(
        (
            probe.probe,
            probe.temperature + TEMPERATURE_OFFSET,
            (probe.battery_raw + _BATTERY_OFFSET) & 0xFF,
            probe.food_type,
            alarm_temperature + TEMPERATURE_OFFSET,
            probe.status & 0xF0,
        )
    )
    return body + bytes((checksum(body),))


def build_base_command(
    base: BaseFrame,
    *,
    sound_on: bool | None = None,
    fahrenheit: bool | None = None,
    stop_alarm: bool = False,
) -> bytes:
    """Return the command that changes settings of the base.

    Everything that is not given repeats the latest report from the base. Stopping
    the alarm also stops the timer, as in the vendor app.
    """
    flags = (
        0x01 * (base.fahrenheit if fahrenheit is None else fahrenheit)
        | 0x02 * (base.sound_on if sound_on is None else sound_on)
        | 0x08 * (base.timer_running and not stop_alarm)
        | 0x40 * (base.alarm_sounding and not stop_alarm)
    )
    body = (
        COMMAND_HEADER
        + bytes((TYPE_BASE,))
        + base.timer_seconds.to_bytes(2, "big")
        + bytes((0, flags, 0))
    )
    return body + bytes((checksum(body),))


def _battery_level(raw: int, steps: tuple[int, int, int]) -> BatteryLevel:
    full, high, medium = steps
    if raw >= full:
        return BatteryLevel.FULL
    if raw >= high:
        return BatteryLevel.HIGH
    if raw >= medium:
        return BatteryLevel.MEDIUM
    return BatteryLevel.LOW


def probe_battery_level(raw: int) -> BatteryLevel:
    """Return the coarse level for a raw probe battery byte."""
    return _battery_level(raw, _PROBE_BATTERY_STEPS)


def base_battery_level(raw: int) -> BatteryLevel:
    """Return the coarse level for a raw base battery byte."""
    return _battery_level(raw, _BASE_BATTERY_STEPS)
