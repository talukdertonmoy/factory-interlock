
from datetime import datetime, timedelta, timezone

import pytest

from app.domain.state_machine import JunctionStateMachine


def test_initial_all_red():
    machine = JunctionStateMachine()

    signals = machine.get_desired_signals()

    assert all(value == "RED" for value in signals.values())


def test_initial_green_after_all_red_clearance():
    start = datetime(2026, 12, 7, 4, 0, tzinfo=timezone.utc)

    machine = JunctionStateMachine(phase_started_at=start)

    machine.request_direction("NS", now=start)

    machine.advance(now=start + timedelta(seconds=2))

    assert machine.phase == "GREEN"
    assert machine.active_direction == "NS"


def test_mandatory_yellow_and_all_red_sequence():
    start = datetime(2026, 12, 7, 4, 0, tzinfo=timezone.utc)

    machine = JunctionStateMachine(
        phase="GREEN",
        active_direction="NS",
        phase_started_at=start
    )

    machine.request_direction(
        "EW",
        now=start + timedelta(seconds=1)
    )

    assert machine.phase == "YELLOW"

    machine.advance(now=start + timedelta(seconds=5))

    assert machine.phase == "YELLOW"

    machine.advance(now=start + timedelta(seconds=6))

    assert machine.phase == "ALL_RED"

    machine.advance(now=start + timedelta(seconds=8))

    assert machine.phase == "GREEN"
    assert machine.active_direction == "EW"


def test_no_conflicting_green_signals():
    machine = JunctionStateMachine(
        phase="GREEN",
        active_direction="NS"
    )

    signals = machine.get_desired_signals()

    assert not (
        signals["NORTH"] == "GREEN"
        and signals["EAST"] == "GREEN"
    )

    assert signals["NORTH"] == "GREEN"
    assert signals["EAST"] == "RED"


def test_invalid_direction_rejected():
    machine = JunctionStateMachine()

    with pytest.raises(ValueError):
        machine.request_direction("NORTH")


def test_conflicting_request_during_yellow_rejected():
    machine = JunctionStateMachine(
        phase="GREEN",
        active_direction="NS"
    )

    machine.request_direction("EW")

    with pytest.raises(RuntimeError):
        machine.request_direction("NS")
