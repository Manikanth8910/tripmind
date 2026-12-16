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


def _future_date(days_ahead: int = 24, target_weekday: int = 2) -> str:
    dt = datetime.now(timezone.utc).date() + timedelta(days=days_ahead)
    while dt.weekday() != target_weekday:
        dt += timedelta(days=1)
    return dt.strftime("%Y-%m-%d")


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


def test_1_ai_destination_discovery_and_smart_collections(client):
    headers = _register_and_headers(client, "p3_dest@tripmind.ai", "Kavya Nair")
    client.put(
        "/api/profile/travel-preferences",
        headers=headers,
        json={
            "home_city": "Hyderabad",
            "default_budget_inr": 15000,
            "preferred_trip_duration_days": 4,
            "interests": ["Nature", "Mountains", "Historical"],
        },
    )
    client.post(
        "/api/memory/retain",
        headers=headers,
        json={
            "content": "Enjoys peaceful nature retreats, mountain tea trails, and budget-friendly value.",
            "memory_type": "preference",
            "tags": ["nature", "mountains", "budget"],
        },
    )

    travel_date = _future_date(30)
    rec = client.get(
        f"/api/destinations/recommendations?origin=Hyderabad&travel_date={travel_date}&budget_per_person=15000&days=4&travellers_count=2",
        headers=headers,
    )
    assert rec.status_code == 200
    data = rec.json()
    assert data["count"] >= 8
    names = {d["name"] for d in data["destinations"]}
    assert {"Mysore", "Coorg", "Ooty", "Goa"}.issubset(names)

    first = data["destinations"][0]
    assert first["estimated_per_person_budget_inr"] > 0
    assert "Estimated" in first["budget_label"]
    assert first["recommended_duration"]
    assert first["recommendation_reason"]
    assert len(first["local_transportation"]) >= 1

    # Quick filters
    wknd = client.get(
        "/api/destinations/recommendations?origin=Hyderabad&quick_filter=weekend",
        headers=headers,
    )
    assert wknd.status_code == 200
    assert all(d["is_weekend_getaway"] for d in wknd.json()["destinations"])

    nat = client.get(
        "/api/destinations/recommendations?quick_filter=nature",
        headers=headers,
    )
    assert nat.status_code == 200
    assert len(nat.json()["destinations"]) >= 2


def test_2_accommodation_discovery_categories_and_validation(client):
    headers = _register_and_headers(client, "p3_stay@tripmind.ai", "Aditya Rao")
    ci = _future_date(20)
    co = _future_date(23)

    # Invalid check-out before check-in rejected cleanly
    bad = client.post(
        "/api/accommodations/search",
        headers=headers,
        json={"destination": "Mysore", "check_in": co, "check_out": ci, "guests": 2, "rooms": 1},
    )
    assert bad.status_code == 422

    res = client.post(
        "/api/accommodations/search",
        headers=headers,
        json={
            "destination": "Mysore",
            "check_in": ci,
            "check_out": co,
            "guests": 2,
            "rooms": 1,
            "accommodation_type": "any",
            "amenities": ["Breakfast"],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["nights"] >= 1
    assert body["data_source"] in {"demo_estimate", "authorized_hotel_api"}
    assert body["categories"]["budget_stay"] is not None
    assert body["categories"]["best_overall_stay"] is not None
    assert body["categories"]["comfort_stay"] is not None
    stay = body["stays"][0]
    assert stay["total_estimated_stay_cost"] == stay["price_per_night"] * body["nights"] * body["rooms"]
    assert stay["rating"] > 0
    assert stay["cancellation_policy"]


def test_3_and_4_itinerary_generation_editing_and_map_intelligence(client):
    headers = _register_and_headers(client, "p3_itin@tripmind.ai", "Diya Menon")
    start_d = _future_date(28, target_weekday=2)
    co_d = _future_date(32, target_weekday=6)

    stays = client.post(
        "/api/accommodations/search",
        headers=headers,
        json={"destination": "Ooty", "check_in": start_d, "check_out": co_d, "guests": 2, "rooms": 1},
    ).json()
    chosen_stay = stays["categories"]["best_overall_stay"]

    trip_res = client.post(
        "/api/trips",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Ooty",
            "start_date": start_d,
            "days": 4,
            "travellers_count": 2,
            "budget_per_person": 16000,
            "transportation_preference": "train",
            "selected_tier": "balanced",
            "selected_transport_option": {
                "mode": "train",
                "carrier_name": "Kacheguda Nilgiri Connect",
                "identifier": "12789",
                "departure_time": "06:30",
                "arrival_time": "14:00",
                "total_fare": 2400,
                "availability_status": "Estimated fare",
            },
            "selected_accommodation_option": chosen_stay,
        },
    )
    assert trip_res.status_code == 201
    trip = trip_res.json()
    trip_id = trip["id"]
    assert trip["recommended_accommodation"]["name"] == chosen_stay["name"]

    items = trip["itinerary_items"]
    day1 = [i for i in items if i["day_number"] == 1]
    assert any("Departure Journey" in i["title"] for i in day1)
    assert any("Check-in" in i["title"] for i in day1)
    # Check-in scheduled strictly after 14:00 arrival (+25m = 14:25)
    checkin_item = next(i for i in day1 if i["category"] == "checkin")
    assert checkin_item["start_time"] >= "14:25"
    # No Day 1 attraction before arrival
    day1_spots = [i for i in day1 if i["category"] not in {"transit", "checkin"}]
    assert all(sp["start_time"] >= checkin_item["end_time"] for sp in day1_spots)

    # Return journey exists on final day
    day_last = [i for i in items if i["day_number"] == 4]
    assert any("Return Journey Departure" in i["title"] for i in day_last)

    # Every activity has duration & transport suggestion
    day2 = [i for i in items if i["day_number"] == 2]
    assert len(day2) >= 2
    assert day2[0]["transport_suggestion"]
    assert day2[0]["duration_mins"] > 0

    # Reorder Day 2 items
    reord = client.post(
        f"/api/trips/{trip_id}/itinerary/reorder",
        headers=headers,
        json={
            "items": [
                {"id": day2[-1]["id"], "day_number": 2, "order_index": 0},
                {"id": day2[0]["id"], "day_number": 2, "order_index": 1},
            ]
        },
    )
    assert reord.status_code == 200
    assert reord.json()["reordered"] is True

    # Replace an attraction cleanly
    spot_to_replace = next(i for i in day2 if i["category"] not in {"checkin", "transit"})
    orig_title = spot_to_replace["title"]
    repl = client.post(
        f"/api/itinerary/{spot_to_replace['id']}/replace",
        headers=headers,
        json={},
    )
    assert repl.status_code == 200
    assert repl.json()["item"]["title"] != orig_title

    # Regenerate Day 2 & preserve other days
    regen = client.post(
        f"/api/trips/{trip_id}/itinerary/days/2/regenerate",
        headers=headers,
    )
    assert regen.status_code == 200
    assert regen.json()["regenerated"] is True
    assert regen.json()["reality_check"]["overall_score"] > 0

    # Map Intelligence endpoint returns gateways, accommodation, day-wise pins, nearby & route legs
    map_res = client.get(f"/api/trips/{trip_id}/map-intelligence?day=2", headers=headers)
    assert map_res.status_code == 200
    mp = map_res.json()
    assert len(mp["gateways"]) >= 1
    assert mp["accommodation"] is not None
    assert len(mp["nearby_attractions"]) >= 2
    assert len(mp["nearby_restaurants"]) >= 1
    assert len(mp["route_plan"]["legs"]) >= 1
    assert len(mp["route_plan"]["legs"][0]["transport_options"]) >= 2


def test_5_smart_group_travel_invites_roles_settlements_and_trip(client):
    owner_hdr = _register_and_headers(client, "p3_grp_owner@tripmind.ai", "Arjun Verma")
    joiner_hdr = _register_and_headers(client, "p3_grp_joiner@tripmind.ai", "Meera Nair")
    outsider_hdr = _register_and_headers(client, "p3_grp_outsider@tripmind.ai", "Stranger")

    grp_res = client.post(
        "/api/groups",
        headers=owner_hdr,
        json={
            "name": "Coorg Estate Trip",
            "origin": "Hyderabad",
            "destination": "Coorg",
            "days": 4,
            "members": [
                {
                    "name": "Arjun Verma",
                    "individual_budget": 18000,
                    "preferred_transport": "train",
                    "role": "admin",
                    "interests": ["Nature", "Adventure"],
                    "comfort_requirement": "moderate",
                },
                {
                    "name": "Kabir Joshi",
                    "individual_budget": 12000,
                    "preferred_transport": "flight",
                    "interests": ["Nature", "Relaxation"],
                    "comfort_requirement": "budget",
                },
            ],
        },
    )
    assert grp_res.status_code == 201
    grp = grp_res.json()
    gid = grp["id"]
    invite_code = grp["invite_code"]
    assert invite_code.startswith("TM-")
    assert len(grp["recommended_destinations"]) >= 1
    assert any(c["type"] == "transport_split" for c in grp["analysis_result"]["conflicts"])

    # Outsider cannot inspect private group
    assert client.get(f"/api/groups/{gid}", headers=outsider_hdr).status_code == 403

    # Joiner joins via invitation code cleanly
    joined = client.post(
        "/api/groups/join",
        headers=joiner_hdr,
        json={
            "invite_code": invite_code,
            "individual_budget": 14000,
            "preferred_transport": "train",
            "interests": ["Nature", "Food"],
        },
    )
    assert joined.status_code == 200
    assert len(joined.json()["members"]) == 3

    # Non-admin member cannot promote/add members
    denied = client.post(
        f"/api/groups/{gid}/members",
        headers=joiner_hdr,
        json={"name": "Fake", "individual_budget": 10000},
    )
    assert denied.status_code == 403

    # Log shared & individual expenses and check settlement transfers
    exp1 = client.post(
        f"/api/groups/{gid}/expenses",
        headers=owner_hdr,
        json={
            "title": "Coffee Estate Homestay Deposit",
            "category": "accommodation",
            "amount": 9000,
            "paid_by_member": "Arjun Verma",
            "split_type": "shared",
        },
    )
    assert exp1.status_code == 201
    ledger = exp1.json()["budget_ledger"]
    assert ledger["shared_expenses_total"] == 9000.0
    assert len(ledger["settlement_transfers"]) == 2
    assert all(st["to"] == "Arjun Verma" and st["amount"] == 3000.0 for st in ledger["settlement_transfers"])

    # Generate balanced group itinerary directly from group consensus
    gtrip = client.post(f"/api/groups/{gid}/create-trip", headers=owner_hdr)
    assert gtrip.status_code == 201
    assert gtrip.json()["trip"]["destination"] == "Coorg"
    assert gtrip.json()["trip"]["travellers_count"] == 3


def test_6_advanced_budget_manager_9_categories_crud_and_overruns(client):
    headers = _register_and_headers(client, "p3_budget@tripmind.ai", "Sneha Reddy")
    start_d = _future_date(26)
    trip = client.post(
        "/api/trips",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Mysore",
            "start_date": start_d,
            "days": 3,
            "travellers_count": 2,
            "budget_per_person": 10000,
        },
    ).json()
    tid = trip["id"]

    # Configure overall + category-wise budgets
    cfg = client.put(
        f"/api/trips/{tid}/budget-config",
        headers=headers,
        json={
            "total_budget": 15000,
            "category_budgets": {"train_tickets": 4000, "emergency": 1000, "food": 2500},
        },
    )
    assert cfg.status_code == 200
    assert cfg.json()["summary"]["total_budget"] == 15000.0
    cats = {r["category"]: r for r in cfg.json()["summary"]["category_breakdown"]}
    assert "train_tickets" in cats and "flight_tickets" in cats and "emergency" in cats and "other" in cats

    # Add shared expense triggering category overrun warning
    add = client.post(
        f"/api/trips/{tid}/expenses",
        headers=headers,
        json={
            "category": "food",
            "title": "Royal Mysore Tasting Dinners",
            "actual_amount": 3800,
            "paid_by": "Sneha",
            "is_shared": True,
            "split_count": 2,
        },
    )
    assert add.status_code == 201
    s = add.json()["summary"]
    assert s["total_actual"] == 3800.0
    assert s["paid_by_summary"]["Sneha"] == 3800.0
    assert any("Food" in w for w in s["overrun_warnings"])
    assert add.json()["retained_memory"] is not None

    exp_id = add.json()["expense"]["id"]

    # Edit incorrect expense
    upd = client.put(
        f"/api/expenses/{exp_id}",
        headers=headers,
        json={"actual_amount": 2100, "paid_by": "Rahul"},
    )
    assert upd.status_code == 200
    assert upd.json()["summary"]["total_actual"] == 2100.0
    assert upd.json()["summary"]["paid_by_summary"]["Rahul"] == 2100.0

    # Delete incorrect expense
    d = client.delete(f"/api/expenses/{exp_id}", headers=headers)
    assert d.status_code == 200
    assert d.json()["summary"]["total_actual"] == 0.0
