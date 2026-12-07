
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional


YELLOW_DURATION = 5
ALL_RED_DURATION = 2

DIRECTIONS = ("NS", "EW")


def utc_now():
    return datetime.now(timezone.utc)


@dataclass
class JunctionStateMachine:
    phase: str = "ALL_RED"
    active_direction: Optional[str] = None
    target_direction: Optional[str] = None
    phase_started_at: datetime = None

    def __post_init__(self):
        if self.phase_started_at is None:
            self.phase_started_at = utc_now()

    def request_direction(self, direction: str, now=None):
        """
        Request a movement direction.
        NS = NORTH + SOUTH
        EW = EAST + WEST
        """

        if direction not in DIRECTIONS:
            raise ValueError("Direction must be NS or EW")

        now = now or utc_now()

        # Already serving this direction.
        if self.phase == "GREEN" and self.active_direction == direction:
            return self.get_desired_signals()

        # Do not replace a pending transition.
        if self.phase == "YELLOW":
            if self.target_direction == direction:
                return self.get_desired_signals()
            raise RuntimeError("A direction change is already in progress")

        if self.phase == "ALL_RED":
            if self.target_direction is not None:
                if self.target_direction != direction:
                    raise RuntimeError("Another direction is already pending")
                return self.get_desired_signals()

            self.target_direction = direction

            # Initial startup: remain ALL_RED for 2 seconds.
            self.phase_started_at = now
            return self.get_desired_signals()

        if self.phase == "GREEN":
            # Start mandatory clearance sequence.
            self.phase = "YELLOW"
            self.target_direction = direction
            self.phase_started_at = now

            return self.get_desired_signals()

        raise RuntimeError(f"Cannot request direction in phase {self.phase}")

    def advance(self, now=None):
        """
        Advance the state machine when a phase deadline expires.
        This method does not block or sleep.
        """

        now = now or utc_now()

        elapsed = (now - self.phase_started_at).total_seconds()

        if self.phase == "YELLOW" and elapsed >= YELLOW_DURATION:
            self.phase = "ALL_RED"
            self.phase_started_at = now

        elif self.phase == "ALL_RED" and elapsed >= ALL_RED_DURATION:
            if self.target_direction is not None:
                self.active_direction = self.target_direction
                self.target_direction = None
                self.phase = "GREEN"
                self.phase_started_at = now

        return self.get_desired_signals()

    def get_desired_signals(self):
        """
        Return the requested signal configuration.
        Actual physical signals must be updated only after
        controller acknowledgement.
        """

        signals = {
            "NORTH": "RED",
            "SOUTH": "RED",
            "EAST": "RED",
            "WEST": "RED"
        }

        if self.phase == "GREEN":
            if self.active_direction == "NS":
                signals["NORTH"] = "GREEN"
                signals["SOUTH"] = "GREEN"

            elif self.active_direction == "EW":
                signals["EAST"] = "GREEN"
                signals["WEST"] = "GREEN"

        elif self.phase == "YELLOW":
            if self.active_direction == "NS":
                signals["NORTH"] = "YELLOW"
                signals["SOUTH"] = "YELLOW"

            elif self.active_direction == "EW":
                signals["EAST"] = "YELLOW"
                signals["WEST"] = "YELLOW"

        return signals

    def get_status(self):
        return {
            "phase": self.phase,
            "active_direction": self.active_direction,
            "target_direction": self.target_direction,
            "desired_signals": self.get_desired_signals()
        }
