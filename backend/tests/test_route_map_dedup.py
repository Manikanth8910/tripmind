import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_tripmind.db")

from app.core.database import engine, run_schema_migrations  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    engine.dispose()
    db_file = Path("./test_tripmind.db")
    if db_file.exists():
        db_file.unlink()
    with TestClient(app) as c:
        run_schema_migrations()
        yield c
    engine.dispose()
    if db_file.exists():
        db_file.unlink()


def _future_date(days_ahead: int = 35) -> str:
    return (datetime.now(timezone.utc).date() + timedelta(days=days_ahead)).strftime("%Y-%m-%d")


def _register_and_headers(client: TestClient, email: str, name: str) -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "name": name,
            "password": "StrongPassword123",
            "home_city": "Hyderabad",
        },
    )
    assert reg.status_code == 201
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


def test_map_intelligence_deduplicates_scheduled_dining_and_trip_double_submit(client):
    headers = _register_and_headers(client, "mapdedup@tripmind.ai", "Kavya Menon")
    dep_date = _future_date(30)

    payload = {
        "origin": "Hyderabad",
        "destination": "Araku",
        "start_date": dep_date,
        "days": 3,
        "travellers_count": 2,
        "budget_per_person": 12000,
        "transportation_preference": "train",
        "accommodation_preference": "budget",
        "interests": ["Nature", "Waterfalls"],
        "travel_pace": "moderate",
        "selected_tier": "balanced",
        "use_hindsight": False,
    }
    first = client.post("/api/trips", headers=headers, json=payload)
    assert first.status_code == 201
    trip_id = first.json()["id"]

    # Rapid accidental second submit should return the same trip instead of creating a duplicate
    second = client.post("/api/trips", headers=headers, json=payload)
    assert second.status_code == 201
    assert second.json()["id"] == trip_id
    assert second.json().get("deduplicated") is True

    trips_resp = client.get("/api/trips", headers=headers)
    assert trips_resp.status_code == 200
    assert len(trips_resp.json()["trips"]) == 1

    map_resp = client.get(f"/api/trips/{trip_id}/map-intelligence", headers=headers)
    assert map_resp.status_code == 200
    mdata = map_resp.json()

    # Nearby restaurants must expose already_scheduled and have unique names
    rest_names = [r["name"].strip().lower() for r in mdata["nearby_restaurants"]]
    assert len(rest_names) == len(set(rest_names))
    assert any("already_scheduled" in r for r in mdata["nearby_restaurants"])

    # Scheduled restaurants (e.g. lunch/dinner in itinerary) must be flagged already_scheduled=True
    food_titles = [
        p["label"].lower() for p in mdata["itinerary_pins"] if p["category"] == "food"
    ]
    for r in mdata["nearby_restaurants"]:
        if any(r["name"].lower() in ft for ft in food_titles):
            assert r["already_scheduled"] is True

    attr_names = [a["name"].strip().lower() for a in mdata["nearby_attractions"]]
    assert len(attr_names) == len(set(attr_names))
