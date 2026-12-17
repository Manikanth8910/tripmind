import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_tripmind.db")

from app.agents.recovery_agent import recovery_agent  # noqa: E402
from app.core.database import engine, run_schema_migrations  # noqa: E402
from app.main import app  # noqa: E402
from app.services.attraction_discovery_service import (  # noqa: E402
    AttractionDiscoveryService,
    _clean_wiki_markup,
    _name_similarity,
)
from app.services.destination_research_service import destination_research_service  # noqa: E402
from app.services.flight_service import resolve_airport_code  # noqa: E402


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


def test_place_sanitization_wikitext_stays_airports_and_dedupe():
    # 1. Wikitext thumb image prefixes & external links are stripped cleanly
    raw_overview = "[[File:Varkala.jpg|thumb|300px|right|Varkala beach]] If you're looking for cliffs, check out Varkala."
    cleaned = _clean_wiki_markup(raw_overview)
    assert "thumb|" not in cleaned.lower()
    assert "300px" not in cleaned.lower()
    assert "check out Varkala." in cleaned

    # 2. Temple phonetic/honorific alias similarity
    assert _name_similarity("Janardanaswamy Temple", "Shree Janardhana Swamy temple") >= 0.72

    # 3. Multiline Wikivoyage {{sleep}} templates yield real property names (never "{{sleep")
    region_profile = {
        "canonical_name": "Varkala",
        "latitude": 8.734,
        "longitude": 76.725,
        "overview": "Red laterite cliffs and serene Arabian Sea beaches in Kerala.",
        "wikivoyage_wikitext": (
            "== See ==\n"
            "* {{see | name=Papanasam Beach | lat=8.7337 | long=76.7048 | content=Main cliffside beach.}}\n"
            "== Buy ==\n"
            "* '''Summer Clothes''' cotton shirts near North Cliff.\n"
            "== Cope ==\n"
            "* '''Varkala Government Hospital''' emergency clinic.\n"
            "== Sleep ==\n"
            "* {{sleep\n| name=Clafouti Cliff Resort\n| price=3200\n}}\n"
            "* {{sleep | name=Zostel Varkala | price=1200}}\n"
        ),
    }
    stays = destination_research_service._extract_accommodation_options(region_profile, seeded_destination=None)
    assert len(stays) == 3
    names = [s["name"] for s in stays]
    assert all("{{" not in n for n in names)
    assert len({n.lower() for n in names}) == 3
    assert "Clafouti Cliff Resort" in names
    assert "Zostel Varkala" in names

    # 4. Wikivoyage candidate extraction rejects hospitals, colleges, railway stations, & Buy/Cope noise
    disc = AttractionDiscoveryService()
    wv_cands = disc._extract_wikivoyage_candidates(region_profile, "2026-12-17T00:00:00+00:00")
    wv_names = [c["name"].lower() for c in wv_cands]
    assert "papanasam beach" in wv_names
    assert not any("hospital" in n for n in wv_names)
    assert not any("summer clothes" in n for n in wv_names)

    # 5. Real commercial nearest airports (never invented VAR / ARA)
    varkala_code, _ = resolve_airport_code("Varkala")
    araku_code, _ = resolve_airport_code("Araku")
    assert varkala_code == "TRV"
    assert araku_code == "VTZ"


def test_recovery_weighted_formula_and_hard_budget_cap():
    class FakeTrip:
        travellers_count = 2
        total_budget = 16000.0
        budget_breakdown = {"total_estimated": 15200.0}
        recommended_transport = {"train_name": "Express", "transfers": 1}
        recommended_accommodation = {"name": "Central Stay"}
        user = None

    class FakeDisruption:
        disruption_type = "train_delay"
        affected_day = 1
        delay_minutes = 180
        extra_cost_estimate = 1800.0

    plans = recovery_agent.generate_plans(
        trip=FakeTrip(),
        disruption=FakeDisruption(),
        impact={},
        memory_signals={"avoid_long_transfers": True},
        recalled_memories=[],
    )
    assert len(plans) == 3
    for p in plans:
        sb = p["score_breakdown"]
        expected = round(
            0.35 * sb["time_suitability"]
            + 0.30 * sb["budget_suitability"]
            + 0.20 * sb["convenience"]
            + 0.15 * sb["preference_match"],
            2,
        )
        assert p["score"] == expected
    # Direct junction cab (+1800 -> 17000) and overnight rest (+2400 -> 17600) exceed 16000 hard cap!
    # Next Express Connection (+640 -> 15840) stays within cap and must be selected over infeasible options!
    infeasible = [p for p in plans if not p["feasible"]]
    feasible = [p for p in plans if p["feasible"]]
    assert len(infeasible) >= 1
    assert len(feasible) >= 1
    recommended = [p for p in plans if p["is_recommended"]]
    assert len(recommended) == 1
    assert recommended[0]["feasible"] is True


def test_wave2_api_flows_discovery_proactive_outcome_and_sharing(client):
    # Register two users to verify permissioned Travel Memory Sharing across accounts
    r1 = client.post(
        "/api/auth/register",
        json={
            "email": "wave2_owner@tripmind.ai",
            "name": "Ananya Rao",
            "password": "StrongPassword123",
            "home_city": "Hyderabad",
        },
    )
    assert r1.status_code == 201
    h1 = {"Authorization": f"Bearer {r1.json()['access_token']}"}

    r2 = client.post(
        "/api/auth/register",
        json={
            "email": "wave2_friend@tripmind.ai",
            "name": "Kabir Mehta",
            "password": "StrongPassword123",
            "home_city": "Hyderabad",
        },
    )
    assert r2.status_code == 201
    h2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}

    # 1. Non-seeded destination search returns live-researched destination card cleanly
    rec_varkala = client.get(
        "/api/destinations/recommendations?origin=Hyderabad&search=Varkala&budget_per_person=18000&days=4",
        headers=h1,
    )
    assert rec_varkala.status_code == 200
    v_data = rec_varkala.json()
    assert v_data["count"] >= 1
    assert v_data["destinations"][0]["is_live_researched"] is True
    assert all("{{" not in s["name"] for s in v_data["destinations"][0]["accommodation_suggestions"])
    assert "thumb|" not in v_data["destinations"][0]["overview"].lower()

    # 2. Create trip & verify proactive alerts, GET /api/disruptions/{id}, and outcome learning
    t_res = client.post(
        "/api/trips",
        headers=h1,
        json={
            "origin": "Hyderabad",
            "destination": "Ooty",
            "start_date": "2027-02-10",
            "days": 4,
            "travellers_count": 2,
            "budget_per_person": 14000,
            "transportation_preference": "train",
            "accommodation_preference": "budget",
            "interests": ["Nature"],
            "travel_pace": "moderate",
            "selected_tier": "budget",
            "use_hindsight": True,
        },
    )
    assert t_res.status_code == 201
    trip_id = t_res.json()["id"]

    alerts_res = client.get(f"/api/trips/{trip_id}/proactive-alerts", headers=h1)
    assert alerts_res.status_code == 200
    assert "alerts" in alerts_res.json()

    dis = client.post(
        f"/api/trips/{trip_id}/disruptions",
        headers=h1,
        json={
            "disruption_type": "train_delay",
            "title": "Delay test for GET endpoint",
            "description": "Inbound train delayed by 120 mins.",
            "delay_minutes": 120,
            "extra_cost_estimate": 1500,
            "affected_day": 1,
            "is_simulated": True,
        },
    )
    assert dis.status_code == 201
    dis_id = dis.json()["id"]
    rec_dis = client.post(f"/api/disruptions/{dis_id}/recover", headers=h1)
    assert rec_dis.status_code == 200
    get_dis = client.get(f"/api/disruptions/{dis_id}", headers=h1)
    assert get_dis.status_code == 200
    assert "weighted_score" in get_dis.json()["recovery_plans"][0]

    # Log local transport expense then audit Planned vs Actual outcome + Hindsight learn
    client.post(
        f"/api/trips/{trip_id}/expenses",
        headers=h1,
        json={
            "category": "local_transport",
            "title": "Hill cabs",
            "estimated_amount": 1500,
            "actual_amount": 4200,
            "paid_by": "Ananya",
        },
    )
    out_get = client.get(f"/api/trips/{trip_id}/outcome-comparison", headers=h1)
    assert out_get.status_code == 200
    assert len(out_get.json()["rows"]) == 5
    out_learn = client.post(f"/api/trips/{trip_id}/outcome-comparison/learn", headers=h1)
    assert out_learn.status_code == 200
    assert out_learn.json()["retained_memory"] is not None

    # 3. Permission-Controlled Travel Memory Sharing between user 1 and user 2
    share_res = client.post(
        "/api/memory/share",
        headers=h1,
        json={
            "title": "Ooty Monsoon & Cliffside Insights",
            "destination": "Ooty",
            "permission_scope": ["stays", "food", "tips"],
            "stay_tips": ["Central stays near Botanical Gardens save daily cab fares"],
            "practical_tips": ["Book Toy Train morning slot cleanly in advance"],
            "estimated_actual_budget": 27500,
        },
    )
    assert share_res.status_code == 201
    code = share_res.json()["share_code"]

    shared_list = client.get(f"/api/memory/shared?share_code={code}", headers=h2)
    assert shared_list.status_code == 200
    assert shared_list.json()["count"] == 1

    imp = client.post(f"/api/memory/shared/{code}/import", headers=h2)
    assert imp.status_code == 200
    assert imp.json()["imported"] is True
    assert imp.json()["retained_memory"] is not None

    # 4. Feature 2 & 3: Itinerary Check-off Outcome Update, AI Co-Pilot, and Autonomous Proactive Fix
    trip_detail = client.get(f"/api/trips/{trip_id}", headers=h1)
    assert trip_detail.status_code == 200
    items = trip_detail.json()["itinerary_items"]
    sight_items = [i for i in items if i["category"] not in {"transit", "checkin"}]
    assert len(sight_items) >= 2

    chk_done = client.put(
        f"/api/itinerary/{sight_items[0]['id']}",
        headers=h1,
        json={"status": "completed"},
    )
    assert chk_done.status_code == 200
    assert chk_done.json()["item"]["status"] == "completed"

    chk_skip = client.put(
        f"/api/itinerary/{sight_items[1]['id']}",
        headers=h1,
        json={"status": "skipped"},
    )
    assert chk_skip.status_code == 200
    assert chk_skip.json()["item"]["status"] == "skipped"

    out_after = client.get(f"/api/trips/{trip_id}/outcome-comparison", headers=h1)
    assert out_after.status_code == 200
    sight_row = next(
        r for r in out_after.json()["rows"] if r["dimension"] == "Sightseeing & Activities"
    )
    assert "1 completed" in sight_row["actual_label"]
    assert "1 skipped" in sight_row["actual_label"]

    cop_res = client.post(
        f"/api/trips/{trip_id}/copilot",
        headers=h1,
        json={"instruction": "Make Day 2 more relaxed and add a hidden gem to Day 2"},
    )
    assert cop_res.status_code == 200
    assert len(cop_res.json()["changes_applied"]) >= 1
    assert "reality_check" in cop_res.json()

    pro_exp = client.post(
        f"/api/trips/{trip_id}/proactive-alerts/apply",
        headers=h1,
        json={"alert_id": "proactive-stay-proximity", "disruption_type": "unexpected_expense", "affected_day": 1},
    )
    assert pro_exp.status_code == 200
    assert pro_exp.json()["applied"] is True
    assert len(pro_exp.json()["changes_applied"]) >= 1

    pro_w = client.post(
        f"/api/trips/{trip_id}/proactive-alerts/apply",
        headers=h1,
        json={"alert_id": "proactive-weather", "disruption_type": "bad_weather", "affected_day": 1},
    )
    assert pro_w.status_code == 200
    assert pro_w.json()["applied"] is True
