"""Tests for the cooking calculations."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from custom_components.sobczyk_cs5225.cooking import (
    PRESET_TARGETS,
    CookingPreset,
    CookingTracker,
)

START = datetime(2026, 1, 1, 12, tzinfo=UTC)


def _heated(per_minute: float, minutes: int, start: float = 20) -> CookingTracker:
    """Return a session with one whole-degree reading every 20 seconds."""
    tracker = CookingTracker(target=60)
    tracker.start(START)
    for step in range(minutes * 3 + 1):
        tracker.add_sample(
            START + timedelta(seconds=20 * step), round(start + per_minute * step / 3)
        )
    return tracker


@pytest.mark.parametrize("rate", [1.0, 0.5, -1.0, 0.0])
def test_rate(rate: float) -> None:
    now = START + timedelta(minutes=10)
    assert _heated(rate, 10).rate(now) == pytest.approx(rate, abs=0.05)


def test_remaining_time() -> None:
    remaining = _heated(1, 10).remaining(START + timedelta(minutes=10))
    assert remaining is not None
    assert remaining.total_seconds() / 60 == pytest.approx(30, abs=1)


@pytest.mark.parametrize("rate", [0, -1, 0.01])
def test_no_estimate_without_real_heating(rate: float) -> None:
    assert _heated(rate, 10).remaining(START + timedelta(minutes=10)) is None


def test_no_estimate_from_little_or_old_data() -> None:
    assert _heated(1, 2).remaining(START + timedelta(minutes=2)) is None
    assert _heated(1, 10).remaining(START + timedelta(minutes=30)) is None


def test_target_stays_reached_until_it_is_raised() -> None:
    tracker = CookingTracker(target=60)
    tracker.start(START)
    tracker.add_sample(START, 60)
    tracker.add_sample(START, 58)
    assert tracker.target_reached
    assert tracker.remaining(START) == timedelta()
    assert tracker.progress == 100
    tracker.set_target(70)
    assert not tracker.target_reached


def test_zero_degrees_is_a_valid_minimum() -> None:
    tracker = CookingTracker()
    tracker.start(START)
    for temperature in (0, 5):
        tracker.add_sample(START, temperature)
    assert (tracker.minimum, tracker.maximum) == (0, 5)


def test_duration() -> None:
    tracker = CookingTracker()
    assert tracker.duration(START) is None
    tracker.start(START)
    tracker.stop(START + timedelta(minutes=5))
    assert tracker.duration(START + timedelta(hours=1)) == timedelta(minutes=5)


def test_samples_without_a_session_are_ignored() -> None:
    tracker = CookingTracker(target=60)
    tracker.add_sample(START, 80)
    assert tracker.last_temperature is None
    assert not tracker.target_reached
    assert tracker.progress is None


def test_every_preset_but_custom_has_a_target() -> None:
    assert set(CookingPreset) - set(PRESET_TARGETS) == {CookingPreset.CUSTOM}


def test_round_trip() -> None:
    tracker = _heated(1, 5)
    assert CookingTracker.from_dict(tracker.as_dict()).as_dict() == tracker.as_dict()


@pytest.mark.parametrize(
    "stored",
    [
        None,
        [],
        {"preset": "spaceship", "target": "hot", "started_at": "yesterday"},
        {"preset": 3, "target": True, "started_at": "2026-01-01T00:00:00"},
    ],
)
def test_invalid_stored_state_is_ignored(stored: Any) -> None:
    assert CookingTracker.from_dict(stored).as_dict() == CookingTracker().as_dict()


def test_estimates_end_when_measurements_stop() -> None:
    tracker = _heated(1, 10)
    last = START + timedelta(minutes=10)
    assert tracker.remaining(last + timedelta(seconds=60)) is not None
    late = last + timedelta(seconds=61)
    assert tracker.rate(late) is None
    assert tracker.remaining(late) is None


def test_fast_reports_do_not_pile_up() -> None:
    tracker = CookingTracker(target=60)
    tracker.start(START)
    for step in range(1000):
        tracker.add_sample(START + timedelta(milliseconds=20 * step), 20 + step % 7)
    assert len(tracker._samples) == 20
    assert tracker.maximum == 26
