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


def _future_date(days_ahead: int = 30) -> str:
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


def test_1_bus_search_curated_corridor_and_honest_demo_status(client):
    travel_date = _future_date(24)

    status_resp = client.get("/api/integrations/status")
    assert status_resp.status_code == 200
    assert "bus_mode" in status_resp.json()

    resp = client.post(
        "/api/buses/search",
        json={
            "source": "Hyderabad",
            "destination": "Mysore",
            "travel_date": travel_date,
            "travellers": 2,
            "bus_type": "any",
            "preferred_departure_time": "any",
            "journey_type": "all",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["verification_status"] == "demo"
    assert data["is_live"] is False
    assert data["data_source"] == "demo_bus_corridors"
    assert len(data["buses"]) >= 1

    first = data["buses"][0]
    assert first["mode"] == "bus"
    assert first["is_bookable"] is False
    assert "Live seat availability unavailable" in first["availability_status"]
    assert first["service_number"]
    assert first["operator_name"]
    assert first["total_fare"] > 0

    sleeper_resp = client.post(
        "/api/buses/search",
        json={
            "source": "Hyderabad",
            "destination": "Mysore",
            "travel_date": travel_date,
            "travellers": 2,
            "bus_type": "ac_sleeper",
        },
    )
    assert sleeper_resp.status_code == 200
    sleepers = sleeper_resp.json()["buses"]
    assert len(sleepers) >= 1
    assert all(b["bus_type_key"] == "ac_sleeper" for b in sleepers)


def test_2_recommendations_bus_only_research_mode(client):
    headers = _register_and_headers(client, "bus_only@tripmind.ai", "Karthik Nair")
    dep_date = _future_date(26)

    resp = client.post(
        "/api/travel/recommendations",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Mysore",
            "departure_date": dep_date,
            "adults": 2,
            "children": 0,
            "bus_type": "any",
            "preferred_mode": "bus",
            "modes": ["bus"],
            "force_refresh": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["rail_meta"]["included"] is False
    assert data["flight_meta"]["included"] is False
    assert data["bus_meta"]["included"] is True
    assert data["trains"] == []
    assert data["flights"] == []
    assert len(data["buses"]) >= 1

    recs = data["recommendations"]
    assert recs["budget"]["option"]["mode"] == "bus"
    assert recs["best_overall"]["option"]["mode"] == "bus"
    assert recs["comfort"]["option"]["mode"] == "bus"

    cmp_block = data["comparison"]
    assert cmp_block["bus"] is not None
    assert cmp_block["bus"]["available"] is True
    assert cmp_block["bus"]["total_fare"] is not None
    assert cmp_block["train"]["available"] is False
    assert cmp_block["flight"]["available"] is False


def test_3_compare_and_book_all_three_modes(client):
    headers = _register_and_headers(client, "bus_all@tripmind.ai", "Meera Krishnan")
    dep_date = _future_date(28)

    resp = client.post(
        "/api/travel/recommendations",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Mysore",
            "departure_date": dep_date,
            "adults": 1,
            "children": 0,
            "preferred_class": "3A",
            "cabin_class": "economy",
            "bus_type": "any",
            "preferred_mode": "any",
            "modes": ["train", "flight", "bus"],
            "force_refresh": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["rail_meta"]["included"] is True
    assert data["flight_meta"]["included"] is True
    assert data["bus_meta"]["included"] is True
    assert len(data["trains"]) >= 1
    assert len(data["flights"]) >= 1
    assert len(data["buses"]) >= 1

    cmp_block = data["comparison"]
    for mode_key in ("train", "flight", "bus"):
        assert cmp_block[mode_key] is not None
        assert cmp_block[mode_key]["total_fare"] is not None
        assert cmp_block[mode_key]["duration"]
        assert cmp_block[mode_key]["departure"]
        assert cmp_block[mode_key]["arrival"]
        assert cmp_block[mode_key]["convenience_score"] is not None


def test_4_select_bus_journey_and_persist_trip_with_clean_budget(client):
    headers = _register_and_headers(client, "bus_trip@tripmind.ai", "Rohan Verma")
    dep_date = _future_date(32)

    rec_resp = client.post(
        "/api/travel/recommendations",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Mysore",
            "departure_date": dep_date,
            "adults": 2,
            "children": 0,
            "preferred_mode": "bus",
            "modes": ["bus"],
            "force_refresh": True,
        },
    )
    assert rec_resp.status_code == 200
    rec_data = rec_resp.json()
    best_bus = rec_data["recommendations"]["best_overall"]["option"]

    sel_resp = client.post(
        "/api/travel/select-journey",
        headers=headers,
        json={
            "search_id": rec_data["search_id"],
            "mode": "bus",
            "recommendation_category": "best_overall",
            "option_snapshot": best_bus,
        },
    )
    assert sel_resp.status_code == 201
    selected_id = sel_resp.json()["id"]

    trip_resp = client.post(
        "/api/trips",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Mysore",
            "start_date": dep_date,
            "days": 3,
            "travellers_count": 2,
            "budget_per_person": 15000,
            "transportation_preference": "bus",
            "accommodation_preference": "mid",
            "interests": ["Historical", "Nature"],
            "travel_pace": "moderate",
            "selected_tier": "balanced",
            "use_hindsight": True,
            "search_id": rec_data["search_id"],
            "selected_journey_id": selected_id,
            "selected_transport_option": best_bus,
        },
    )
    assert trip_resp.status_code == 201
    trip = trip_resp.json()
    assert trip["recommended_transport"]["mode"] == "bus"

    bd = trip["budget_breakdown"]
    cats = bd["categories"]
    assert cats["transportation"] > 0
    assert cats["train_tickets"] == 0.0
    assert cats["flight_tickets"] == 0.0
    assert cats["other"] == cats["transportation"]
    assert abs(
        (
            cats["transportation"]
            + cats["accommodation"]
            + cats["food"]
            + cats["local_transport"]
            + cats["activities"]
            + cats["shopping"]
            + cats["emergency"]
        )
        - bd["total_estimated"]
    ) <= 5.0

    day1_transit = [
        item for item in trip["itinerary_items"] if item["day_number"] == 1 and item["category"] == "transit"
    ]
    assert len(day1_transit) >= 1
    assert "(Coach " in day1_transit[0]["title"]
    assert "Bus arrival at" in day1_transit[0]["transport_suggestion"]

    # What-If simulator on a bus trip must not double-count `other`
    what_if_resp = client.post(
        f"/api/trips/{trip['id']}/what-if",
        headers=headers,
        json={"budget_delta": 2000, "extra_days": 0},
    )
    assert what_if_resp.status_code == 200
    assert abs(what_if_resp.json()["simulated"]["total_estimated"] - bd["total_estimated"]) <= 5.0
