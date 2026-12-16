import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_tripmind.db")

from app.core.database import engine, run_schema_migrations  # noqa: E402
from app.main import app  # noqa: E402
from app.services.hindsight_service import hindsight_service  # noqa: E402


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


def test_1_and_10_personal_profile_preferences_and_relogin_persistence(client):
    headers_a = _register_and_headers(client, "phase2_user_a@tripmind.ai", "Aarav Mehta")

    # Initial sparse Digital Twin onboarding check
    twin_init = client.get("/api/travel-digital-twin", headers=headers_a)
    assert twin_init.status_code == 200
    assert twin_init.json()["digital_twin"]["sufficient_data"] is False
    assert twin_init.json()["digital_twin"]["onboarding_message"]

    # Update rich Phase 2 profile via /api/profile/travel-preferences
    upd = client.put(
        "/api/profile/travel-preferences",
        headers=headers_a,
        json={
            "preferred_transportation": "train",
            "spending_preference": "budget",
            "preferred_train_class": "3A",
            "preferred_flight_cabin": "economy",
            "preferred_airlines": ["IndiGo", "Akasa Air"],
            "preferred_departure_time": "morning",
            "max_journey_duration_hours": 14,
            "direct_journey_only": True,
            "default_budget_inr": 4500,
            "max_trip_budget_inr": 18000,
            "preferred_accommodation_budget_inr": 2500,
            "preferred_trip_duration_days": 5,
            "preferred_seasons": ["Winter", "Post-Monsoon"],
            "travel_party_type": "solo",
            "interests": [
                "Nature and mountains",
                "Historical places",
                "Food and local cuisine",
            ],
            "personalization_enabled": True,
        },
    )
    assert upd.status_code == 200
    pref_data = upd.json()["preferences"]
    assert pref_data["budget_preference"] == "budget"
    assert pref_data["preferred_flight_cabin"] == "economy"
    assert pref_data["preferred_airlines"] == ["IndiGo", "Akasa Air"]
    assert pref_data["max_trip_budget_inr"] == 18000
    assert pref_data["preferred_trip_duration_days"] == 5

    # Re-login and check persistence across sessions
    login = client.post(
        "/api/auth/login",
        json={"email": "phase2_user_a@tripmind.ai", "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    fresh_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    fetched = client.get("/api/profile/travel-preferences", headers=fresh_headers)
    assert fetched.status_code == 200
    f = fetched.json()
    assert f["preferred_transportation"] == "train"
    assert f["default_budget_inr"] == 4500
    assert "Nature and mountains" in f["interests"]
    assert f["personalization_enabled"] is True


def test_2_3_4_5_retain_recall_reflect_dedupe_and_user_isolation(client):
    headers_a = _register_and_headers(client, "phase2_mem_a@tripmind.ai", "Maya Nair")
    headers_b = _register_and_headers(client, "phase2_mem_b@tripmind.ai", "Vikram Singh")

    # User A retains meaningful travel preferences
    r1 = client.post(
        "/api/memory/retain",
        headers=headers_a,
        json={
            "content": "Traveller prefers affordable daytime train journeys below ₹5,000 when duration is reasonable.",
            "memory_type": "preference",
            "context": "hyderabad_mysore_learning",
            "tags": ["train", "budget", "affordable"],
            "confidence_type": "observed",
        },
    )
    assert r1.status_code == 201
    mem_a_id = r1.json()["id"]
    assert r1.json()["deduplicated"] is False

    # Duplicate guard prevents duplicate inserts
    r1_dup = client.post(
        "/api/memory/retain",
        headers=headers_a,
        json={
            "content": "  Traveller prefers affordable daytime train journeys below ₹5,000 when duration is reasonable. ",
            "memory_type": "preference",
            "tags": ["train"],
        },
    )
    assert r1_dup.status_code == 201
    assert r1_dup.json()["deduplicated"] is True
    assert r1_dup.json()["id"] == mem_a_id

    # User A retains second observation (overnight avoidance + nature affinity)
    r2 = client.post(
        "/api/memory/retain",
        headers=headers_a,
        json={
            "content": "User avoids inconvenient overnight flights and enjoys nature and beach coastal destinations.",
            "memory_type": "experience",
            "context": "feedback_synthesis",
            "tags": ["nature", "beach", "avoid_night"],
            "confidence_type": "observed",
        },
    )
    assert r2.status_code == 201

    # Recall retrieves relevant items for User A
    rec_a = client.post(
        "/api/memory/recall",
        headers=headers_a,
        json={"query": "train budget overnight nature"},
    )
    assert rec_a.status_code == 200
    assert len(rec_a.json()["memories"]) >= 2

    # Reflect synthesizes structured preference layers for User A
    refl_a = client.post(
        "/api/memory/reflect",
        headers=headers_a,
        json={"query": "How should TripMind tailor transport and destination choices?"},
    )
    assert refl_a.status_code == 200
    sp = refl_a.json()["structured_patterns"]
    assert "explicit_preferences" in sp
    assert "observed_behaviour" in sp
    assert "inferred_preferences" in sp
    assert len(sp["inferred_preferences"]) >= 1

    # User B has strict memory bank isolation and CANNOT see or delete User A's memories
    rec_b = client.post(
        "/api/memory/recall",
        headers=headers_b,
        json={"query": "train budget overnight nature"},
    )
    assert rec_b.status_code == 200
    assert len(rec_b.json()["memories"]) == 0
    assert rec_b.json()["bank_id"] != rec_a.json()["bank_id"]

    del_b = client.delete(f"/api/memory/{mem_a_id}", headers=headers_b)
    assert del_b.status_code == 404

    # Timeline & Digital Twin verify populated metrics for User A
    tl = client.get("/api/memory/timeline", headers=headers_a)
    assert tl.status_code == 200
    assert tl.json()["count"] >= 3

    twin_a = client.get("/api/travel-digital-twin", headers=headers_a)
    assert twin_a.status_code == 200
    assert twin_a.json()["digital_twin"]["sufficient_data"] is True
    assert twin_a.json()["digital_twin"]["budget_ceiling_inr"] == 5000.0


def test_6_and_7_hindsight_ranking_vs_baseline_and_explicit_override(client):
    headers = _register_and_headers(client, "phase2_rec@tripmind.ai", "Rohan Kulkarni")
    dep_date = _future_date(days_ahead=30, target_weekday=2)

    # First keep profile mode "either" and high budget so baseline prefers convenience/flight
    client.put(
        "/api/profile/travel-preferences",
        headers=headers,
        json={
            "preferred_transportation": "either",
            "spending_preference": "balanced",
            "default_budget_inr": 10000,
        },
    )

    # Retain consistent affordable train preferences
    client.post(
        "/api/memory/retain",
        headers=headers,
        json={
            "content": "Selected affordable daytime train below ₹3,000 over expensive flights when duration stays under 15 hours.",
            "memory_type": "preference",
            "tags": ["train", "budget", "affordable"],
        },
    )
    client.post(
        "/api/memory/retain",
        headers=headers,
        json={
            "content": "Consistently chooses affordable train options under ₹2,500 and avoids overnight departures.",
            "memory_type": "observation",
            "tags": ["train", "affordable"],
        },
    )

    # Compare Hyderabad -> Goa with Hindsight active
    rec_resp = client.post(
        "/api/travel/recommendations",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Goa",
            "departure_date": dep_date,
            "adults": 1,
            "use_ai_explanations": False,
            "use_hindsight": True,
        },
    )
    assert rec_resp.status_code == 200
    data = rec_resp.json()
    assert data["recalled_memories_count"] >= 2
    comp = data["personalisation_comparison"]
    assert comp is not None
    # Hindsight boosts train preference_score relative to baseline
    with_best = comp["with_hindsight"]["best_overall"]
    base_best = comp["without_hindsight"]["best_overall"]
    assert with_best["preference_score"] >= base_best["preference_score"] or comp["ranking_changed"]

    # Endpoint /api/recommendations/personalisation-comparison reproduces comparison on persisted search
    cmp_ep = client.get(
        f"/api/recommendations/personalisation-comparison?search_id={data['search_id']}",
        headers=headers,
    )
    assert cmp_ep.status_code == 200
    assert cmp_ep.json()["has_search"] is True
    assert cmp_ep.json()["comparison"]["memories_recalled_count"] >= 2

    # Explicit current instruction overrides older inferred budget/train preferences (Example 3)
    override_resp = client.post(
        "/api/travel/recommendations",
        headers=headers,
        json={
            "search_id": data["search_id"],
            "adults": 2,
            "children": 2,
            "use_ai_explanations": False,
            "use_hindsight": True,
            "current_instruction": "I want a comfortable direct flight journey this time. My budget is flexible.",
        },
    )
    assert override_resp.status_code == 200
    ov_data = override_resp.json()
    assert ov_data["preferences_applied"]["flexible_budget"] is True
    assert ov_data["preferences_applied"]["preferred_mode"] == "flight"
    assert ov_data["preferences_applied"]["travel_party_type"] == "family"
    assert len(ov_data["hindsight_signals"]["suppressed_signals"]) >= 1
    assert ov_data["recommendations"]["comfort"]["option"]["mode"] == "flight"


def test_8_failure_fallback_privacy_controls_and_trait_correction(client, monkeypatch):
    headers = _register_and_headers(client, "phase2_ctrl@tripmind.ai", "Ananya Rao")
    dep_date = _future_date(days_ahead=35, target_weekday=2)

    # Simulate Hindsight API timeout/failure -> must fallback cleanly WITHOUT faking live success
    broken_client = MagicMock()
    broken_client.create_bank.side_effect = TimeoutError("Simulated Hindsight timeout")
    broken_client.retain.side_effect = TimeoutError("Simulated Hindsight timeout")
    broken_client.recall.side_effect = TimeoutError("Simulated Hindsight timeout")
    broken_client.reflect.side_effect = TimeoutError("Simulated Hindsight timeout")
    monkeypatch.setattr(hindsight_service, "_get_live_client", lambda: broken_client)

    fail_ret = client.post(
        "/api/memory/retain",
        headers=headers,
        json={
            "content": "Prefers affordable trains under ₹4,000 when travelling solo.",
            "memory_type": "preference",
            "tags": ["train", "budget"],
        },
    )
    assert fail_ret.status_code == 201
    ret_body = fail_ret.json()
    assert ret_body["synced_to_hindsight"] is False
    assert "timeout" in (ret_body["live_sync_error"] or "").lower()
    assert ret_body["source_mode"] == "fallback_error"

    fail_rec = client.post(
        "/api/memory/recall",
        headers=headers,
        json={"query": "affordable trains"},
    )
    assert fail_rec.status_code == 200
    assert fail_rec.json()["live_connected"] is False
    assert fail_rec.json()["source_mode"] == "fallback_error"
    assert "timeout" in (fail_rec.json()["error"] or "").lower()
    assert len(fail_rec.json()["memories"]) >= 1

    # Correct an inferred trait and then dismiss it
    corr = client.post(
        "/api/memory/inferred-preferences",
        headers=headers,
        json={
            "trait_key": "inferred_budget_rail",
            "action": "correct",
            "corrected_value": "Prefers AC 2A daytime rail under ₹4,000",
        },
    )
    assert corr.status_code == 200
    assert "Prefers AC 2A" in corr.json()["corrected_inferred_traits"]["inferred_budget_rail"]

    dism = client.post(
        "/api/memory/inferred-preferences",
        headers=headers,
        json={"trait_key": "inferred_budget_rail", "action": "dismiss"},
    )
    assert dism.status_code == 200
    assert "inferred_budget_rail" in dism.json()["dismissed_inferred_traits"]

    # Pause personalization in privacy settings -> recall returns empty with personalization_disabled
    client.put(
        "/api/profile/travel-preferences",
        headers=headers,
        json={"personalization_enabled": False},
    )
    priv_rec = client.post(
        "/api/travel/recommendations",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Mysore",
            "departure_date": dep_date,
            "use_ai_explanations": False,
            "use_hindsight": True,
        },
    )
    assert priv_rec.status_code == 200
    assert priv_rec.json()["hindsight_status"] == "personalization_disabled"
    assert priv_rec.json()["recalled_memories_count"] == 0

    # Delete local memory reports honest deletion status
    mem_id = ret_body["id"]
    del_res = client.delete(f"/api/memory/{mem_id}", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["local_deleted"] is True
    assert del_res.json()["hindsight_deleted"] is False


def test_9_11_12_feedback_dashboard_and_phase2_two_journey_cycle(client):
    headers = _register_and_headers(client, "phase2_demo@tripmind.ai", "Sneha Iyer")
    dep_date = _future_date(days_ahead=40, target_weekday=2)

    # Set preferences as a new user
    client.put(
        "/api/profile/travel-preferences",
        headers=headers,
        json={
            "preferred_transportation": "either",
            "spending_preference": "budget",
            "default_budget_inr": 5000,
            "interests": ["Nature and mountains", "Beaches"],
        },
    )

    # Run complete Phase 2 two-journey cycle (Mysore -> retain selection + feedback -> Goa personalised)
    cycle = client.post(f"/api/memory/demo/phase2-cycle?journey_date={dep_date}", headers=headers)
    assert cycle.status_code == 200
    c = cycle.json()
    assert c["cycle"] == "RETAIN -> RECALL -> REFLECT -> IMPROVE"
    assert c["journey_1"]["route"] == "Hyderabad -> Mysore"
    assert c["journey_1"]["selected_train"] is not None
    assert c["journey_1"]["retained_selection"]["id"] is not None
    assert c["journey_1"]["retained_feedback"]["id"] is not None
    assert c["journey_2"]["route"] == "Hyderabad -> Goa"
    assert c["journey_2"]["personalisation_comparison"]["memories_recalled_count"] >= 2
    assert c["reflection"]["synthesis"]

    # Also test structured /api/travel-feedback endpoint without mutating explicit profile
    fb = client.post(
        "/api/travel-feedback",
        headers=headers,
        json={
            "rating": 5,
            "origin": "Hyderabad",
            "destination": "Goa",
            "mode": "train",
            "transport_satisfactory": True,
            "duration_acceptable": True,
            "fare_reasonable": True,
            "accommodation_suitable": True,
            "matched_preferences": True,
            "would_choose_again": True,
            "notes": "Coastal rail view was serene and well within budget.",
        },
    )
    assert fb.status_code == 201
    assert fb.json()["profile_untouched"] is True
    assert fb.json()["retained_memory"]["id"] is not None

    # Verify Dashboard reflects updated Digital Twin personality & learning events
    dash = client.get("/api/dashboard", headers=headers)
    assert dash.status_code == 200
    d = dash.json()
    assert d["stats"]["memories_retained"] >= 3
    assert d["digital_twin"]["travel_personality"] in {
        "Budget Explorer",
        "Nature Enthusiast",
        "Balanced Traveller",
    }
    assert d["digital_twin"]["travel_insights"]["average_travel_budget_inr"] > 0
    assert len(d["memory_learning_updates"]) >= 2
