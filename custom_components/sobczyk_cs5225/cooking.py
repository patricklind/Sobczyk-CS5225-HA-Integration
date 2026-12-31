"""Cooking helper calculations.

Pure software: nothing in this module knows about Bluetooth or the thermometer,
and all estimates are guidance, not a food-safety guarantee.
"""

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any, Final, Self

RATE_WINDOW: Final = timedelta(minutes=10)
# The thermometer reports whole degrees, so short spans say little.
RATE_MIN_SPAN: Final = timedelta(minutes=3)
RATE_MIN_SAMPLES: Final = 4
# One sample per second is plenty, however fast reports arrive.
SAMPLE_INTERVAL: Final = timedelta(seconds=1)
# Without new measurements for this long, the rate says nothing about now.
RATE_MAX_AGE: Final = timedelta(minutes=1)
ESTIMATE_MIN_RATE: Final = 0.05
ESTIMATE_MAX: Final = timedelta(hours=24)

TARGET_MIN: Final = 0
TARGET_MAX: Final = 100


class CookingPreset(StrEnum):
    """Food categories with a published safe minimum temperature."""

    CUSTOM = "custom"
    POULTRY = "poultry"
    GROUND_MEAT = "ground_meat"
    WHOLE_CUTS = "whole_cuts"
    FISH = "fish"
    LEFTOVERS = "leftovers"


# USDA FSIS safe minimum internal temperatures (165, 160 and 145 °F), rounded up
# to whole degrees Celsius. Whole cuts also need three minutes of rest.
PRESET_TARGETS: Final[Mapping[CookingPreset, int]] = {
    CookingPreset.POULTRY: 74,
    CookingPreset.GROUND_MEAT: 72,
    CookingPreset.WHOLE_CUTS: 63,
    CookingPreset.FISH: 63,
    CookingPreset.LEFTOVERS: 74,
}


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else None


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


@dataclass(slots=True)
class CookingTracker:
    """Track one cooking session at a time."""

    preset: CookingPreset = CookingPreset.CUSTOM
    target: float | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    first_temperature: float | None = None
    last_temperature: float | None = None
    minimum: float | None = None
    maximum: float | None = None
    target_reached: bool = False
    _samples: deque[tuple[datetime, float]] = field(default_factory=deque)

    @property
    def active(self) -> bool:
        """Return whether a session is running."""
        return self.started_at is not None and self.ended_at is None

    def set_target(self, target: float) -> None:
        """Set a custom target temperature."""
        self.preset = CookingPreset.CUSTOM
        self._change_target(target)

    def set_preset(self, preset: CookingPreset) -> None:
        """Select a preset; a custom preset keeps the current target."""
        self.preset = preset
        if (target := PRESET_TARGETS.get(preset)) is not None:
            self._change_target(target)

    def _change_target(self, target: float) -> None:
        self.target = target
        self.target_reached = (
            self.active
            and self.last_temperature is not None
            and self.last_temperature >= target
        )

    def start(self, now: datetime) -> None:
        """Start a new session, discarding the previous one."""
        self.reset()
        self.started_at = now

    def stop(self, now: datetime) -> None:
        """End the session but keep its results."""
        if self.active:
            self.ended_at = now
            self._samples.clear()

    def reset(self) -> None:
        """Clear the session. The target and preset are kept."""
        self.started_at = None
        self.ended_at = None
        self.first_temperature = None
        self.last_temperature = None
        self.minimum = None
        self.maximum = None
        self.target_reached = False
        self._samples.clear()

    def add_sample(self, now: datetime, temperature: float) -> None:
        """Add a measurement to the running session."""
        if not self.active:
            return
        if self.first_temperature is None:
            self.first_temperature = temperature
        self.last_temperature = temperature
        if self.minimum is None or temperature < self.minimum:
            self.minimum = temperature
        if self.maximum is None or temperature > self.maximum:
            self.maximum = temperature
        if not self._samples or now - self._samples[-1][0] >= SAMPLE_INTERVAL:
            self._samples.append((now, temperature))
        while now - self._samples[0][0] > RATE_WINDOW:
            self._samples.popleft()
        if self.target is not None and temperature >= self.target:
            self.target_reached = True

    def duration(self, now: datetime) -> timedelta | None:
        """Return how long the session has lasted."""
        if self.started_at is None:
            return None
        return max((self.ended_at or now) - self.started_at, timedelta())

    def rate(self, now: datetime) -> float | None:
        """Return the change in °C per minute; negative means cooling.

        It is unknown while no new measurements arrive.
        """
        samples = [item for item in self._samples if now - item[0] <= RATE_WINDOW]
        if (
            len(samples) < RATE_MIN_SAMPLES
            or now - samples[-1][0] > RATE_MAX_AGE
            or samples[-1][0] - samples[0][0] < RATE_MIN_SPAN
        ):
            return None
        origin = samples[0][0]
        times = [(when - origin).total_seconds() / 60 for when, _ in samples]
        temperatures = [temperature for _, temperature in samples]
        mean_time = sum(times) / len(times)
        mean_temperature = sum(temperatures) / len(temperatures)
        spread = sum((time - mean_time) ** 2 for time in times)
        slope = (
            sum(
                (time - mean_time) * (temperature - mean_temperature)
                for time, temperature in zip(times, temperatures, strict=True)
            )
            / spread
        )
        return round(slope, 2)

    def remaining(self, now: datetime) -> timedelta | None:
        """Estimate the time left, assuming the current rate continues."""
        if not self.active or self.target is None or self.last_temperature is None:
            return None
        if self.target_reached:
            return timedelta()
        rate = self.rate(now)
        if rate is None or rate < ESTIMATE_MIN_RATE:
            return None
        estimate = timedelta(minutes=(self.target - self.last_temperature) / rate)
        return estimate if estimate <= ESTIMATE_MAX else None

    @property
    def progress(self) -> int | None:
        """Return how far the temperature has come from the start to the target."""
        if (
            self.target is None
            or self.first_temperature is None
            or self.last_temperature is None
        ):
            return None
        if self.target_reached:
            return 100
        span = self.target - self.first_temperature
        if span <= 0:
            return None
        done = (self.last_temperature - self.first_temperature) / span
        return round(min(max(done, 0), 1) * 100)

    def as_dict(self) -> dict[str, Any]:
        """Return the state to store. Samples are short-lived and left out."""
        return {
            "preset": self.preset.value,
            "target": self.target,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "first_temperature": self.first_temperature,
            "last_temperature": self.last_temperature,
            "minimum": self.minimum,
            "maximum": self.maximum,
            "target_reached": self.target_reached,
        }

    @classmethod
    def from_dict(cls, stored: Any) -> Self:
        """Restore stored state, ignoring anything that is not valid."""
        if not isinstance(stored, Mapping):
            return cls()
        preset = stored.get("preset")
        return cls(
            preset=(
                CookingPreset(preset)
                if preset in list(CookingPreset)
                else CookingPreset.CUSTOM
            ),
            target=_number(stored.get("target")),
            started_at=_parse_time(stored.get("started_at")),
            ended_at=_parse_time(stored.get("ended_at")),
            first_temperature=_number(stored.get("first_temperature")),
            last_temperature=_number(stored.get("last_temperature")),
            minimum=_number(stored.get("minimum")),
            maximum=_number(stored.get("maximum")),
            target_reached=stored.get("target_reached") is True,
        )
