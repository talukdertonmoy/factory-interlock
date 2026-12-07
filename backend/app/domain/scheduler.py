
from datetime import datetime, timezone

PRIORITY = {
    "EMERGENCY": 4,
    "TRUCK": 3,
    "FORKLIFT": 2,
    "EMPLOYEE_VEHICLE": 1
}

STARVATION_THRESHOLD = 30


def calculate_direction_score(vehicles, now=None):
    """
    Calculate the priority score for one direction.

    Formula:
    Score = 3Q + 5P + 0.1W + 2S

    Q = number of queued vehicles
    P = highest vehicle priority
    W = oldest vehicle waiting time, capped at 100 seconds
    S = starvation bonus (1 if waiting >= 30 seconds)
    """

    if not vehicles:
        return 0

    now = now or datetime.now(timezone.utc)

    queue_size = len(vehicles)

    highest_priority = max(
        PRIORITY[v.vehicle_type]
        for v in vehicles
    )

    wait_times = []

    for vehicle in vehicles:
        arrived_at = vehicle.arrived_at

        if arrived_at.tzinfo is None:
            arrived_at = arrived_at.replace(tzinfo=timezone.utc)

        wait_seconds = max(
            0,
            (now - arrived_at).total_seconds()
        )

        wait_times.append(wait_seconds)

    oldest_wait = min(max(wait_times), 100)

    starvation_bonus = (
        1 if oldest_wait >= STARVATION_THRESHOLD else 0
    )

    score = (
        3 * queue_size
        + 5 * highest_priority
        + 0.1 * oldest_wait
        + 2 * starvation_bonus
    )

    return round(score, 2)


def choose_direction(ns_score, ew_score):
    """
    Select the direction with the highest score.
    Deterministic tie-break: NS.
    """

    if ns_score == 0 and ew_score == 0:
        return None

    if ns_score >= ew_score:
        return "NS"

    return "EW"
