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


def _future_date(days_ahead: int = 28) -> str:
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


def test_1_route_preview_and_optimization_suggestion_preserves_user_order(client):
    headers = _register_and_headers(client, "multi1@tripmind.ai", "Ananya Rao")
    dep_date = _future_date(25)

    # Deliberately sub-optimal zig-zag circuit vs Dandeli -> Gokarna -> Murudeshwar
    resp = client.post(
        "/api/trips/route-preview",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "stops": [
                {"destination": "Murudeshwar", "days": 1},
                {"destination": "Dandeli", "days": 2},
                {"destination": "Gokarna", "days": 2},
            ],
            "return_to_origin": True,
            "travellers_count": 2,
            "budget_per_person": 18000,
            "start_date": dep_date,
        },
    )
    assert resp.status_code == 200
    data = resp.json()

    # Exact user-selected order is preserved cleanly
    assert [s["destination"] for s in data["stops"]] == ["Murudeshwar", "Dandeli", "Gokarna"]
    assert len(data["route_segments"]) == 4  # Hyd -> Murudeshwar -> Dandeli -> Gokarna -> Hyd
    assert data["route_segments"][-1]["is_return_leg"] is True
    assert all(seg["is_estimate"] is True for seg in data["route_segments"])
    assert data["total_distance_km"] > 0
    assert data["total_travel_hours"] > 0
    assert len(data["impractical_warnings"]) >= 1  # >550km long leg / tight 1-day warning

    # Optimization suggests shorter order without mutating stops
    assert len(data["suggested_optimized_order"]) == 3
    if not data["is_already_optimal"]:
        assert data["optimization_saves_km"] > 0
        assert data["optimized_distance_km"] < data["total_distance_km"]

    # Also test one-way (finish at last destination)
    one_way = client.post(
        "/api/trips/route-preview",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "stops": [
                {"destination": "Gokarna", "days": 2},
                {"destination": "Murudeshwar", "days": 1},
                {"destination": "Dandeli", "days": 2},
            ],
            "return_to_origin": False,
            "travellers_count": 2,
            "budget_per_person": 18000,
            "start_date": dep_date,
        },
    )
    assert one_way.status_code == 200
    ow_data = one_way.json()
    assert len(ow_data["route_segments"]) == 3
    assert all(not seg["is_return_leg"] for seg in ow_data["route_segments"])


def test_2_create_multi_destination_trip_itinerary_map_and_budget_no_double_counting(client):
    headers = _register_and_headers(client, "multi2@tripmind.ai", "Rohan Kulkarni")
    dep_date = _future_date(32)

    create_resp = client.post(
        "/api/trips",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Gokarna → Murudeshwar → Dandeli",
            "destinations": [
                {"destination": "Gokarna", "days": 2, "stay_preference": "balanced", "notes": "Coast & cliff walks"},
                {"destination": "Murudeshwar", "days": 1, "stay_preference": "balanced"},
                {"destination": "Dandeli", "days": 2, "stay_preference": "comfort", "notes": "Kali river rapids"},
            ],
            "return_to_origin": True,
            "start_date": dep_date,
            "days": 5,
            "travellers_count": 2,
            "budget_per_person": 22000,
            "transportation_preference": "train",
            "accommodation_preference": "balanced",
            "interests": ["Beaches", "Nature", "Adventure"],
            "travel_pace": "moderate",
            "selected_tier": "balanced",
            "use_hindsight": True,
        },
    )
    assert create_resp.status_code == 201
    trip = create_resp.json()
    trip_id = trip["id"]

    assert trip["is_multi_destination"] is True
    assert trip["days"] == 5
    assert [s["destination"] for s in trip["stops_plan"]] == ["Gokarna", "Murudeshwar", "Dandeli"]
    assert trip["stops_plan"][0]["day_range"] == [1, 2]
    assert trip["stops_plan"][1]["day_range"] == [3, 3]
    assert trip["stops_plan"][2]["day_range"] == [4, 5]
    assert len(trip["route_segments"]) == 4

    # Verify combined itinerary covers all 3 destinations + intercity transitions without double-counted transit fees
    items = trip["itinerary_items"]
    dests_seen = {i["destination_name"] for i in items}
    assert {"Gokarna", "Murudeshwar", "Dandeli"}.issubset(dests_seen)
    titles = [i["title"] for i in items]
    assert any("Travel from Gokarna to Murudeshwar" in t for t in titles)
    assert any("Travel from Murudeshwar to Dandeli" in t for t in titles)
    transfer_items = [i for i in items if i["category"] == "transit"]
    assert all(float(i["estimated_cost"]) == 0.0 for i in transfer_items)

    # Verify arithmetic integrity: per-destination sum + intercity + emergency == total_estimated (no double counting!)
    bb = trip["budget_breakdown"]
    per_dest = bb["per_destination_costs"]
    assert len(per_dest) == 3
    sum_per_dest = sum(float(c["total"]) for c in per_dest)
    intercity = float(bb["intercity_transport_total"])
    emergency = float(bb["categories"]["emergency"])
    assert sum_per_dest + intercity + emergency == pytest.approx(float(bb["total_estimated"]), abs=2.0)

    # Budget Studio API exposes multi-destination breakdown
    bud = client.get(f"/api/trips/{trip_id}/budget", headers=headers)
    assert bud.status_code == 200
    b_data = bud.json()
    assert b_data["is_multi_destination"] is True
    assert len(b_data["per_destination_costs"]) == 3
    assert b_data["daily_average_spend"] > 0

    # Map Intelligence API exposes ordered multi-stop segments
    mp = client.get(f"/api/trips/{trip_id}/map-intelligence", headers=headers)
    assert mp.status_code == 200
    m_data = mp.json()
    assert m_data["is_multi_destination"] is True
    assert len(m_data["stops_plan"]) == 3
    assert len(m_data["route_segments"]) == 4

    # My Trips persistence check across fresh list GET
    lst = client.get("/api/trips", headers=headers)
    assert lst.status_code == 200
    found = next(t for t in lst.json()["trips"] if t["id"] == trip_id)
    assert found["is_multi_destination"] is True
    assert len(found["stops_plan"]) == 3


def test_3_edit_stops_reorder_preserve_and_regenerate_segment(client):
    headers = _register_and_headers(client, "multi3@tripmind.ai", "Meera Shetty")
    other_headers = _register_and_headers(client, "multi3_other@tripmind.ai", "Unauthorized User")
    dep_date = _future_date(40)

    create_resp = client.post(
        "/api/trips",
        headers=headers,
        json={
            "origin": "Bengaluru",
            "destination": "Gokarna → Dandeli",
            "destinations": [
                {"destination": "Gokarna", "days": 2},
                {"destination": "Dandeli", "days": 2},
            ],
            "return_to_origin": True,
            "start_date": dep_date,
            "days": 4,
            "travellers_count": 2,
            "budget_per_person": 16000,
        },
    )
    assert create_resp.status_code == 201
    trip = create_resp.json()
    trip_id = trip["id"]

    # Customize one non-transit Gokarna item so we verify preservation when unaffected
    gokarna_act = next(
        i for i in trip["itinerary_items"]
        if i["destination_name"] == "Gokarna" and i["category"] not in {"transit", "checkin"}
    )
    custom_note = "Preserved custom sunset picnic note"
    upd_item = client.put(
        f"/api/itinerary/{gokarna_act['id']}",
        headers=headers,
        json={"notes": custom_note},
    )
    assert upd_item.status_code == 200

    # Other user must be blocked from mutating stops
    forbid = client.put(
        f"/api/trips/{trip_id}/stops",
        headers=other_headers,
        json={
            "stops": [{"destination": "Gokarna", "days": 2}],
            "return_to_origin": True,
        },
    )
    assert forbid.status_code in (403, 404)

    # Add Murudeshwar as 3rd stop while keeping Gokarna (2D) & Dandeli (2D)
    sync_resp = client.put(
        f"/api/trips/{trip_id}/stops",
        headers=headers,
        json={
            "origin": "Bengaluru",
            "stops": [
                {"destination": "Gokarna", "days": 2},
                {"destination": "Dandeli", "days": 2},
                {"destination": "Murudeshwar", "days": 2},
            ],
            "return_to_origin": False,
            "preserve_unaffected_stops": True,
        },
    )
    assert sync_resp.status_code == 200
    synced = sync_resp.json()
    assert synced["days"] == 6
    assert [s["destination"] for s in synced["stops_plan"]] == ["Gokarna", "Dandeli", "Murudeshwar"]
    assert synced["return_to_origin"] is False
    assert len(synced["route_segments"]) == 3
    assert any(i.get("notes") == custom_note for i in synced["itinerary_items"])

    # Regenerate ONLY Dandeli segment (index 1) and confirm Gokarna's custom item survives
    regen = client.post(
        f"/api/trips/{trip_id}/regenerate-segment",
        headers=headers,
        json={"stop_index": 1, "destination": "Dandeli"},
    )
    assert regen.status_code == 200
    r_data = regen.json()
    assert any(i.get("notes") == custom_note for i in r_data["itinerary_items"])
    assert any(i["destination_name"] == "Dandeli" for i in r_data["itinerary_items"])


def test_4_single_destination_remains_unaffected(client):
    headers = _register_and_headers(client, "single4@tripmind.ai", "Vikram Desai")
    dep_date = _future_date(20)

    resp = client.post(
        "/api/trips",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Ooty",
            "start_date": dep_date,
            "days": 4,
            "travellers_count": 2,
            "budget_per_person": 14000,
        },
    )
    assert resp.status_code == 201
    trip = resp.json()
    assert trip["is_multi_destination"] is False
    assert trip["stops_plan"] == []
    assert trip["route_segments"] == []
    assert trip["days"] == 4
    assert len(trip["itinerary_items"]) >= 6

    sw = client.post(
        f"/api/trips/{trip['id']}/select-plan",
        headers=headers,
        json={"tier": "comfort"},
    )
    assert sw.status_code == 200
    assert sw.json()["selected_tier"] == "comfort"
