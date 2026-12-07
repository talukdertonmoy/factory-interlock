
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.database import get_db, SessionLocal
from app.models import Junction, VehicleQueue, VehicleEvent


def send_arrival(client, barrier, junction_id, vehicle_id, sequence_no):
    barrier.wait()

    return client.post(
        "/api/telemetry/events",
        json={
            "event_id": str(uuid4()),
            "junction_id": junction_id,
            "vehicle_id": vehicle_id,
            "vehicle_type": "TRUCK",
            "direction": "NS",
            "event_type": "VEHICLE_ARRIVED",
            "sequence_no": sequence_no,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


def test_concurrent_vehicle_arrivals():
    db = SessionLocal()

    try:
        junction = Junction(name=f"Concurrency-{uuid4()}")
        db.add(junction)
        db.commit()
        db.refresh(junction)
        junction_id = junction.id
    finally:
        db.close()

    barrier = Barrier(5)

    with TestClient(app) as client:
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [
                executor.submit(
                    send_arrival,
                    client,
                    barrier,
                    junction_id,
                    f"truck-{i}",
                    1,
                )
                for i in range(5)
            ]

            responses = [future.result() for future in futures]

    db = SessionLocal()

    try:
        queue_count = db.query(VehicleQueue).filter_by(
            junction_id=junction_id
        ).count()

        event_count = db.query(VehicleEvent).filter_by(
            junction_id=junction_id
        ).count()

        assert all(response.status_code == 200 for response in responses)
        assert queue_count == 5
        assert event_count == 5

    finally:
        db.close()

def create_test_junction():
    db = SessionLocal()
    try:
        junction = Junction(name=f"Validation-{uuid4()}")
        db.add(junction)
        db.commit()
        db.refresh(junction)
        return junction.id
    finally:
        db.close()


def make_event(event_id, junction_id, vehicle_id, event_type, sequence_no):
    return {
        "event_id": event_id,
        "junction_id": junction_id,
        "vehicle_id": vehicle_id,
        "vehicle_type": "TRUCK",
        "direction": "NS",
        "event_type": event_type,
        "sequence_no": sequence_no,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def test_duplicate_event_id_is_rejected():
    junction_id = create_test_junction()

    payload = make_event(
        f"duplicate-test-{uuid4()}",
        junction_id,
        "truck-duplicate",
        "VEHICLE_ARRIVED",
        1,
    )

    with TestClient(app) as client:
        first = client.post("/api/telemetry/events", json=payload)
        second = client.post("/api/telemetry/events", json=payload)

    assert first.status_code == 200
    assert second.status_code == 409

    db = SessionLocal()
    try:
        count = db.query(VehicleQueue).filter_by(
            junction_id=junction_id,
            vehicle_id="truck-duplicate",
        ).count()

        assert count == 1
    finally:
        db.close()


def test_out_of_order_sequence_is_rejected():
    junction_id = create_test_junction()

    with TestClient(app) as client:
        first = client.post(
            "/api/telemetry/events",
            json=make_event(
                f"sequence-test-{uuid4()}",
                junction_id,
                "truck-sequence",
                "VEHICLE_ARRIVED",
                2,
            ),
        )

        second = client.post(
            "/api/telemetry/events",
            json=make_event(
                f"sequence-test-{uuid4()}",
                junction_id,
                "truck-sequence",
                "VEHICLE_CLEARED",
                1,
            ),
        )

    assert first.status_code == 200
    assert second.status_code == 409

    db = SessionLocal()
    try:
        count = db.query(VehicleQueue).filter_by(
            junction_id=junction_id,
            vehicle_id="truck-sequence",
        ).count()

        assert count == 1
    finally:
        db.close()
