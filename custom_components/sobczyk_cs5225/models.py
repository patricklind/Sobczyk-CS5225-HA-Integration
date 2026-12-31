"""Data models for the Sobczyk CS5225 integration."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class BatteryLevel(StrEnum):
    """Coarse battery level, in the steps used by the vendor app."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    FULL = "full"


@dataclass(frozen=True, slots=True)
class ProbeFrame:
    """Report about one probe."""

    probe: int
    temperature: int
    alarm_temperature: int
    battery_raw: int
    food_type: int
    status: int

    @property
    def battery_low(self) -> bool:
        """Return whether the probe reports a low battery."""
        return bool(self.status & 0x01)

    @property
    def alarm_reached(self) -> bool:
        """Return whether the alarm temperature set on the base is reached."""
        return bool(self.status & 0x02)

    @property
    def data_received(self) -> bool:
        """Return whether the base has received data from the probe."""
        return bool(self.status & 0x04)

    @property
    def signal_lost(self) -> bool:
        """Return whether the base has lost the signal from the probe."""
        return bool(self.status & 0x08)

    @property
    def has_reading(self) -> bool:
        """Return whether the temperature is a current measurement."""
        return self.data_received and not self.signal_lost


@dataclass(frozen=True, slots=True)
class BaseFrame:
    """Report about the base unit."""

    timer_seconds: int
    battery_raw: int
    status: int
    probe_count: int

    @property
    def fahrenheit(self) -> bool:
        """Return whether the display of the base shows Fahrenheit."""
        return bool(self.status & 0x01)

    @property
    def pairing(self) -> bool:
        """Return whether the base is pairing with a probe."""
        return bool(self.status & 0x04)

    @property
    def timer_running(self) -> bool:
        """Return whether the timer of the base is running."""
        return bool(self.status & 0x08)

    @property
    def sound_on(self) -> bool:
        """Return whether the base is allowed to make sounds."""
        return bool(self.status & 0x02)

    @property
    def alarm_sounding(self) -> bool:
        """Return whether the base reports an alarm, with or without sound."""
        return bool(self.status & 0x40)


@dataclass(frozen=True, slots=True)
class VersionFrame:
    """Version report. The meaning of the bytes is unknown."""

    payload: bytes


@dataclass(frozen=True, slots=True)
class UnknownFrame:
    """A well-formed frame of a type that is not documented."""

    frame_type: int
    payload: bytes


type Frame = ProbeFrame | BaseFrame | VersionFrame | UnknownFrame


@dataclass(frozen=True, slots=True)
class ThermometerData:
    """The latest known state of the thermometer."""

    connected: bool = False
    probe: ProbeFrame | None = None
    probe_updated: datetime | None = None
    base: BaseFrame | None = None
    base_updated: datetime | None = None
    last_communication: datetime | None = None

    @property
    def temperature(self) -> int | None:
        """Return the meat temperature in Celsius, if it is a current reading."""
        if self.probe is None or not self.probe.has_reading:
            return None
        return self.probe.temperature
