import os
import sys
from pathlib import Path

# Ensure backend app is importable and uses isolated test SQLite DB
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
os.environ["DATABASE_URL"] = "sqlite:///./test_tripmind.db"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    test_db = Path("./test_tripmind.db")
    if test_db.exists():
        test_db.unlink()
    with TestClient(app) as c:
        yield c
    if test_db.exists():
        test_db.unlink()


def test_health_and_discovery_endpoints(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    dests = client.get("/api/destinations")
    assert dests.status_code == 200
    assert dests.json()["count"] >= 6

    rail = client.post(
        "/api/railways/search",
        json={
            "source": "Hyderabad",
            "destination": "Ooty",
            "travel_date": "2027-01-15",
            "travellers": 4,
            "preferred_class": "3A",
        },
    )
    assert rail.status_code == 200
    data = rail.json()
    assert data["verification_status"] == "simulated"
    assert len(data["journeys"]) >= 2


def test_full_user_journey_and_hindsight_learning(client):
    # 1. Register user
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "e2e_traveller@tripmind.ai",
            "name": "Priya Nair",
            "password": "StrongPassword123",
            "home_city": "Hyderabad",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Update traveller profile
    pref = client.put(
        "/api/users/me/preferences",
        headers=headers,
        json={
            "preferred_transportation": "train",
            "budget_preference": "balanced",
            "interests": ["Nature", "Mountains"],
            "preferred_travel_pace": "moderate",
        },
    )
    assert pref.status_code == 200
    assert "digital_twin" in pref.json()

    # 3-7. Create Hyderabad -> Ooty trip, 4 travellers, ₹15,000/person, 5 days
    trip_res = client.post(
        "/api/trips",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Ooty",
            "start_date": "2027-01-15",
            "days": 5,
            "travellers_count": 4,
            "budget_per_person": 15000,
            "transportation_preference": "train",
            "accommodation_preference": "balanced",
            "interests": ["Nature", "Mountains"],
            "travel_pace": "moderate",
            "selected_tier": "balanced",
            "use_hindsight": True,
        },
    )
    assert trip_res.status_code == 201
    trip = trip_res.json()
    trip_id = trip["id"]
    assert trip["total_budget"] == 60000.0
    assert set(trip["plan_variants"].keys()) == {"budget", "balanced", "comfort"}
    assert len(trip["itinerary_items"]) >= 8

    # 8. Travel Reality Checker
    rc = client.post(f"/api/trips/{trip_id}/reality-check", headers=headers)
    assert rc.status_code == 200
    assert rc.json()["overall_score"] >= 50

    # Add an impossible overlapping Day 1 storm of activities to verify Reality Checker catches conflicts
    for idx in range(5):
        client.post(
            f"/api/trips/{trip_id}/itinerary",
            headers=headers,
            json={
                "day_number": 2,
                "title": f"Extra Stop {idx}",
                "category": "attraction",
                "start_time": "09:00",
                "end_time": "10:00",
                "opening_hours": "10:00-17:00",
                "estimated_cost": 500,
            },
        )
    rc2 = client.post(f"/api/trips/{trip_id}/reality-check", headers=headers)
    assert rc2.status_code == 200
    assert len(rc2.json()["warnings"]) >= 2

    # 9-12. Report simulated train delay -> analyze -> recover -> select plan
    dis = client.post(
        f"/api/trips/{trip_id}/disruptions",
        headers=headers,
        json={
            "disruption_type": "train_delay",
            "title": "Sabari Express delayed by 160 mins",
            "description": "Inbound train delayed near Erode, risking missed Mettupalayam toy train connection.",
            "delay_minutes": 160,
            "extra_cost_estimate": 1800,
            "affected_day": 1,
            "is_simulated": True,
        },
    )
    assert dis.status_code == 201
    dis_id = dis.json()["id"]

    ana = client.post(f"/api/disruptions/{dis_id}/analyze", headers=headers)
    assert ana.status_code == 200
    assert ana.json()["impact_analysis"]["affected_rail"]["connection_broken"] is True

    rec = client.post(f"/api/disruptions/{dis_id}/recover", headers=headers)
    assert rec.status_code == 200
    plans = rec.json()["recovery_plans"]
    assert len(plans) >= 2
    chosen_plan_id = plans[0]["id"]

    sel = client.post(f"/api/recovery-plans/{chosen_plan_id}/select", headers=headers)
    assert sel.status_code == 200
    assert sel.json()["disruption"]["status"] == "resolved"

    # 13-14. Record actual local transport overspend + feedback -> automatically retains in Hindsight
    exp = client.post(
        f"/api/trips/{trip_id}/expenses",
        headers=headers,
        json={
            "category": "local_transport",
            "title": "Ooty hill cabs & autos",
            "estimated_amount": 3500,
            "actual_amount": 6800,
            "paid_by": "Priya",
        },
    )
    assert exp.status_code == 201
    assert exp.json()["retained_memory"] is not None

    fb = client.post(
        f"/api/trips/{trip_id}/feedback",
        headers=headers,
        json={
            "rating": 5,
            "liked_aspects": ["Nature reserves", "Hotels close to attractions"],
            "disliked_aspects": ["Long multi-leg rail transfers"],
            "notes": "Loved Botanical Gardens and central stay; disliked 2 transfers.",
            "retain_to_hindsight": True,
        },
    )
    assert fb.status_code == 200

    # 15-18. Run Before-vs-After Hindsight Demo and verify real adaptation
    demo = client.post("/api/memory/demo/hyderabad-ooty", headers=headers)
    assert demo.status_code == 200
    demo_data = demo.json()
    assert demo_data["after"]["local_transport_allocation"] > demo_data["before"]["local_transport_allocation"]
    assert len(demo_data["after"]["memory_influence"]) >= 2

    # Group Intelligence test
    grp = client.post(
        "/api/groups",
        headers=headers,
        json={
            "name": "Nilgiri Squad",
            "origin": "Hyderabad",
            "destination": "Ooty",
            "days": 5,
            "members": [
                {"name": "Person A", "individual_budget": 18000, "interests": ["Adventure"], "comfort_requirement": "moderate", "preferred_activities": ["Trekking"]},
                {"name": "Person B", "individual_budget": 15000, "interests": ["Scenic"], "comfort_requirement": "relaxed", "preferred_activities": ["Lakes"]},
                {"name": "Person C", "individual_budget": 22000, "interests": ["Scenic"], "comfort_requirement": "comfort", "preferred_activities": ["Resorts"]},
                {"name": "Person D", "individual_budget": 11000, "interests": ["Nature"], "comfort_requirement": "budget", "preferred_activities": ["Gardens"]},
            ],
        },
    )
    assert grp.status_code == 201
    assert len(grp.json()["analysis_result"]["conflicts"]) >= 2


def test_error_handling_and_edge_cases(client):
    # Unauthenticated trip access blocked
    assert client.get("/api/trips").status_code == 401
    # Invalid login rejected
    bad_login = client.post("/api/auth/login", json={"email": "nobody@tripmind.ai", "password": "wrong"})
    assert bad_login.status_code == 401
    # Invalid trip input rejected
    reg = client.post(
        "/api/auth/register",
        json={"email": "edge@tripmind.ai", "name": "Edge Tester", "password": "Password123"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    bad_trip = client.post(
        "/api/trips",
        headers=headers,
        json={"origin": "A", "destination": "B", "start_date": "2027-01-15", "budget_per_person": -100},
    )
    assert bad_trip.status_code == 422
