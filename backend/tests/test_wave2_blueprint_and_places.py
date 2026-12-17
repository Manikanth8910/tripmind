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


def test_nearby_spots_corridor_and_dynamic_expense_calculation(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Spots QA Traveller",
            "email": "spotsqa@example.com",
            "password": "Password123!",
            "home_city": "Hyderabad",
        },
    )
    assert reg.status_code in (200, 201, 409)
    if reg.status_code == 409:
        login = client.post(
            "/api/auth/login",
            json={"email": "spotsqa@example.com", "password": "Password123!"},
        )
        token = login.json()["access_token"]
    else:
        token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Baseline discovery for Hyderabad -> Ooty
    base_res = client.post(
        "/api/travel/nearby-spots",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Ooty",
            "travellers_count": 2,
            "days": 4,
            "budget_cap": 30000,
        },
    )
    assert base_res.status_code == 200
    base_data = base_res.json()
    assert base_data["route_overview"]["distance_km"] > 400
    assert len(base_data["destination_spots"]) >= 4
    assert len(base_data["corridor_hubs"]) >= 3

    # Verify Mysore appears as an en-route/nearby corridor hub with detour cost
    hub_names = [h["name"] for h in base_data["corridor_hubs"]]
    assert "Mysore" in hub_names

    spot_pick = base_data["destination_spots"][-1]
    hub_pick = base_data["corridor_hubs"][0]
    assert spot_pick["extra_expense_total"] >= 0
    assert hub_pick["extra_expense_total"] > 0

    # 2. Toggling included spot & hub dynamically increases expense summary
    inc_res = client.post(
        "/api/travel/nearby-spots",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Ooty",
            "travellers_count": 2,
            "days": 4,
            "budget_cap": 30000,
            "included_spots": [spot_pick["name"]],
            "included_hubs": [hub_pick["name"]],
        },
    )
    assert inc_res.status_code == 200
    dyn = inc_res.json()["dynamic_summary"]
    assert dyn["added_spots_cost"] == pytest.approx(spot_pick["extra_expense_total"], abs=1.0)
    assert dyn["added_hubs_cost"] == pytest.approx(hub_pick["extra_expense_total"], abs=1.0)
    assert dyn["new_total_cost"] > dyn["base_total_cost"]
    assert dyn["extra_days_added"] == hub_pick["extra_days"]

    # 3. Creating a trip with included_spots prioritizes & includes that spot in itinerary
    trip_create = client.post(
        "/api/trips",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Ooty",
            "start_date": "2027-02-10",
            "days": 3,
            "travellers_count": 2,
            "budget_per_person": 15000,
            "included_spots": [spot_pick["name"]],
        },
    )
    assert trip_create.status_code == 201
    titles = [it["title"].lower() for it in trip_create.json()["itinerary_items"]]
    assert any(spot_pick["name"].lower() in t for t in titles)


def test_conversational_intake_option_a_vs_b_effective_stay_and_copilot_tomorrow(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Vision QA User",
            "email": "visionqa@example.com",
            "password": "Password123!",
            "home_city": "Hyderabad",
        },
    )
    assert reg.status_code in (200, 201, 409)
    if reg.status_code == 409:
        login = client.post(
            "/api/auth/login",
            json={"email": "visionqa@example.com", "password": "Password123!"},
        )
        token = login.json()["access_token"]
    else:
        token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Stage 1 Conversational NL Intake + Missing-Only Clarifier
    parse_res = client.post(
        "/api/travel/parse-prompt",
        headers=headers,
        json={
            "prompt": (
                "Plan a 7-day trip from Hyderabad to Ooty, Mysore and Coorg "
                "with 3 friends, within ₹15,000 per person. We prefer trains, nature, "
                "adventure and comfortable accommodation."
            )
        },
    )
    assert parse_res.status_code == 200
    pdata = parse_res.json()
    ex = pdata["extracted"]
    assert ex["origin"] == "Hyderabad"
    assert [d["destination"] for d in ex["destinations"]] == ["Ooty", "Mysore", "Coorg"]
    assert sum(d["days"] for d in ex["destinations"]) == 7
    assert ex["travellers_count"] == 4
    assert ex["budget_per_person"] == pytest.approx(15000.0)
    assert ex["transportation_preference"] == "train"
    assert ex["accommodation_preference"] == "comfort"
    assert "Nature" in ex["interests"] and "Adventure" in ex["interests"]
    q_keys = [q["key"] for q in pdata["missing_questions"]]
    assert "dates" in q_keys
    assert "accommodation_preference" not in q_keys  # Not re-asked because already supplied!

    # 2. Stage 2 Route Preview Option A vs Option B Pacing Trade-Off
    preview_res = client.post(
        "/api/trips/route-preview",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "stops": ex["destinations"],
            "return_to_origin": True,
            "travellers_count": 4,
            "budget_per_person": 15000,
        },
    )
    assert preview_res.status_code == 200
    alts = preview_res.json()["route_alternatives"]
    assert alts["option_a"]["stop_count"] == 3
    assert alts["option_b"]["stop_count"] == 2
    assert alts["option_b"]["saved_km"] > 0

    # 3. Stage 5 Effective Accommodation Cost = Room Cost + Additional Local Transport Cost
    stay_res = client.post(
        "/api/accommodations/search",
        headers=headers,
        json={
            "destination": "Ooty",
            "check_in": "2027-02-10",
            "check_out": "2027-02-13",
            "guests": 4,
            "rooms": 2,
        },
    )
    assert stay_res.status_code == 200
    first_stay = stay_res.json()["stays"][0]
    assert first_stay["effective_accommodation_cost"] == (
        first_stay["total_estimated_stay_cost"] + first_stay["additional_local_transport_cost"]
    )

    # 4. Co-Pilot Fatigue / Move-to-Tomorrow Execution Flow
    t_res = client.post(
        "/api/trips",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Ooty",
            "start_date": "2027-02-10",
            "days": 3,
            "travellers_count": 4,
            "budget_per_person": 15000,
        },
    )
    assert t_res.status_code == 201
    tid = t_res.json()["id"]
    cop = client.post(
        f"/api/trips/{tid}/copilot",
        headers=headers,
        json={"instruction": "I'm tired, skip the next attraction on Day 1 and move it to tomorrow"},
    )
    assert cop.status_code == 200
    assert len(cop.json()["changes_applied"]) >= 1

    # 5. Strict 4-digit year/date bounds validation rejects extreme years cleanly (422)
    bad_trip_date = client.post(
        "/api/trips",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Ooty",
            "start_date": "275760-09-09",
            "days": 3,
            "travellers_count": 2,
            "budget_per_person": 15000,
        },
    )
    assert bad_trip_date.status_code == 422

    bad_preview_date = client.post(
        "/api/trips/route-preview",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "stops": [{"destination": "Ooty", "days": 2}],
            "start_date": "909000-01-01",
        },
    )
    assert bad_preview_date.status_code == 422


def test_booked_ticket_delay_alerts_and_live_rail_status(client, monkeypatch):
    from datetime import date, timedelta
    from app.services import ticket_monitor_service

    # Register fresh traveller & plan a trip
    auth_res = client.post(
        "/api/auth/register",
        json={
            "email": "ticket_watch@tripmind.ai",
            "name": "Karthik Nair",
            "password": "Password123!",
            "home_city": "Hyderabad",
        },
    )
    assert auth_res.status_code == 201
    headers = {"Authorization": f"Bearer {auth_res.json()['access_token']}"}

    near_date = (date.today() + timedelta(days=1)).strftime("%Y-%m-%d")
    trip_res = client.post(
        "/api/trips",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Mysore",
            "start_date": near_date,
            "days": 3,
            "travellers_count": 2,
            "budget_per_person": 14000,
        },
    )
    assert trip_res.status_code == 201
    trip = trip_res.json()
    tid = trip["id"]

    # Confirm booking the recommended ticket for the planned trip (no live delay yet)
    async def _calm_weather(city, lat=None, lon=None):
        return {"condition": "Clear Sky", "temp_c": 24, "wind_kph": 10, "is_live": True, "source": "openweathermap_live"}

    monkeypatch.setattr(ticket_monitor_service, "get_weather_for_location", _calm_weather)
    monkeypatch.setattr(
        ticket_monitor_service,
        "fetch_live_train_delay_status",
        lambda tr_no, dt: {"checked": False, "is_live": False, "delay_minutes": 0, "status": "unchecked"},
    )

    book_res = client.post(
        f"/api/trips/{tid}/bookings",
        headers=headers,
        json={"use_recommended": True, "mode": "train", "booking_ref": "PNR84920144"},
    )
    assert book_res.status_code == 201
    booking = book_res.json()["ticket"]
    bid = booking["id"]
    assert booking["booking_ref"] == "PNR84920144"
    assert booking["booking_status"] == "confirmed"
    assert booking["delay_minutes"] == 0

    # Verify severe live OpenWeatherMap alert within 48h automatically flags delay & generates recovery plans
    async def _storm_weather(city, lat=None, lon=None):
        return {"condition": "Severe Thunderstorm & Heavy Rain", "temp_c": 21, "wind_kph": 48, "is_live": True, "source": "openweathermap_live"}

    monkeypatch.setattr(ticket_monitor_service, "get_weather_for_location", _storm_weather)
    scan_res = client.post(f"/api/bookings/check-delays?trip_id={tid}", headers=headers)
    assert scan_res.status_code == 200
    sdata = scan_res.json()
    assert sdata["delayed_count"] == 1
    assert len(sdata["newly_alerted"]) == 1
    alerted = sdata["newly_alerted"][0]
    assert alerted["booking_status"] == "delayed"
    assert alerted["delay_minutes"] >= 45
    assert alerted["disruption_id"] is not None

    # Repeat scan should not duplicate disruptions when status/delay unchanged
    scan_again = client.post(f"/api/bookings/check-delays?trip_id={tid}", headers=headers)
    assert scan_again.status_code == 200
    assert len(scan_again.json()["newly_alerted"]) == 0

    # Explicit delay signal (+150m) escalates disruption and shows up in /api/dashboard & /api/trips/{id}
    sig = client.post(
        f"/api/bookings/{bid}/delay-signal",
        headers=headers,
        json={
            "status": "delayed",
            "delay_minutes": 150,
            "reason": "Signal failure near Kurnool delaying inbound Express by 150 mins",
            "is_simulated": True,
            "affected_day": 1,
        },
    )
    assert sig.status_code == 200
    s_json = sig.json()
    assert s_json["ticket"]["delay_minutes"] == 150
    assert s_json["disruption"]["severity"] == "high"
    assert len(s_json["disruption"]["recovery_plans"]) >= 2

    dash = client.get("/api/dashboard", headers=headers)
    assert dash.status_code == 200
    djson = dash.json()
    assert djson["stats"]["booked_tickets_count"] == 1
    assert djson["stats"]["delayed_tickets_count"] == 1
    assert djson["delayed_tickets"][0]["booking_ref"] == "PNR84920144"

    trip_get = client.get(f"/api/trips/{tid}", headers=headers)
    assert trip_get.status_code == 200
    assert len(trip_get.json()["booked_tickets"]) == 1
    assert trip_get.json()["booked_tickets"][0]["delay_minutes"] == 150

    # Clear alert back to on-time
    clr = client.post(
        f"/api/bookings/{bid}/delay-signal",
        headers=headers,
        json={"status": "on_time", "delay_minutes": 0, "reason": ""},
    )
    assert clr.status_code == 200
    assert clr.json()["ticket"]["booking_status"] == "confirmed"
    assert clr.json()["ticket"]["delay_minutes"] == 0


def test_railradar_provider_integration_and_live_status(client, monkeypatch):
    from datetime import date, timedelta
    from app.core.config import get_settings
    from app.services import railway_service

    settings = get_settings()
    monkeypatch.setattr(settings, "RAILWAY_API_KEY", "rg_test_key_123456")
    monkeypatch.setattr(settings, "RAILWAY_API_URL", "https://api.railradar.in/v1")
    monkeypatch.setattr(settings, "RAILWAY_LIVE_STATUS_URL", "https://api.railradar.in/v1/trains")

    class _FakeResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

        def json(self):
            return self._payload

    def _fake_get(self, url, params=None, headers=None):
        if "/trains/between/SC/MYS" in url:
            return _FakeResp(200, {"success": True, "data": {"trains": []}})
        if "/trains/between/KCG/MYS" in url:
            return _FakeResp(
                200,
                {
                    "success": True,
                    "data": {
                        "trains": [
                            {
                                "train": {
                                    "number": "12785",
                                    "name": "Ashokapuram SF Express",
                                    "type": "Superfast Express",
                                    "runDays": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
                                },
                                "from": {"code": "KCG", "name": "Kacheguda", "departure": "19:05", "day": 1},
                                "to": {"code": "MYS", "name": "Mysuru Jn", "arrival": "09:30", "day": 2},
                                "distance": 764.1,
                                "duration": 865,
                                "totalHaltsBetween": 19,
                                "live": {"type": "running", "delayMinutes": 0},
                            }
                        ]
                    },
                },
            )
        if "/trains/12785/live" in url:
            return _FakeResp(
                200,
                {
                    "success": True,
                    "data": {
                        "trainNumber": "12785",
                        "trainName": "Ashokapuram SF Express",
                        "status": "running",
                        "delayMinutes": 95,
                        "currentLocation": {"stationName": "Dharmavaram Jn"},
                        "nextHalt": {"stationName": "Hindupur"},
                    },
                },
            )
        return _FakeResp(200, {"success": True, "data": {"trains": []}})

    monkeypatch.setattr(railway_service.httpx.Client, "get", _fake_get)

    future_date = (date.today() + timedelta(days=5)).strftime("%Y-%m-%d")
    search_res = client.post(
        "/api/railways/search",
        json={
            "source": "Hyderabad",
            "destination": "Mysore",
            "travel_date": future_date,
            "travellers": 2,
            "preferred_class": "3A",
        },
    )
    assert search_res.status_code == 200
    sjson = search_res.json()
    assert sjson["is_live"] is True
    assert sjson["data_source"] == "railradar_api"
    assert len(sjson["journeys"]) == 1
    assert sjson["journeys"][0]["train_number"] == "12785"
    assert sjson["journeys"][0]["departure_time"] == "19:05"
    assert "(+1d)" in sjson["journeys"][0]["arrival_time"]
    assert sjson["journeys"][0]["fare_per_person"] > 0

    live_status = railway_service.fetch_live_train_delay_status("12785", future_date)
    assert live_status["checked"] is True
    assert live_status["is_live"] is True
    assert live_status["status"] == "delayed"
    assert live_status["delay_minutes"] == 95
    assert "Dharmavaram" in live_status["note"]


def test_bus_intelligence_reclaim_city_search_and_validation(client, monkeypatch):
    from datetime import date, timedelta
    from app.services import bus_service

    class _FakeBusResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

        def json(self):
            return self._payload

    def _fake_get(self, url, params=None, headers=None):
        if url.endswith("/systems"):
            return _FakeBusResp(
                200,
                {
                    "systems": [
                        {
                            "id": "ksrtc",
                            "name": "KSRTC + NWKRTC + KKRTC intercity (Karnataka state transport)",
                            "state": "Karnataka",
                            "kind": "state",
                            "live_buses": False,
                            "timetable_tools": True,
                            "alerts": True,
                            "map": "https://maps.reclaim.city/ksrtc/",
                        }
                    ]
                },
            )
        if url.endswith("/plan"):
            return _FakeBusResp(
                200,
                {
                    "system": "ksrtc",
                    "from": {"name": "Bengaluru", "lat": 12.9767, "lon": 77.5713},
                    "to": {
                        "name": "Mysuru",
                        "lat": 12.3086,
                        "lon": 76.6533,
                        "warning": "'Mysore' was not found as such; the nearest name is 'Mysuru'.",
                    },
                    "options": [
                        {
                            "label": "Best",
                            "leave": "17:30",
                            "arrive": "20:00",
                            "total_min": 150,
                            "walk_min": 0,
                            "wait_min": 0,
                            "ride_min": 150,
                            "changes": 0,
                            "legs": [
                                {
                                    "bus": "BNG-MRC",
                                    "towards": "Madikeri",
                                    "board": "Bengaluru",
                                    "board_at": "17:30",
                                    "alight": "Mysuru",
                                    "arrive_at": "20:00",
                                    "stops": 1,
                                    "every_min": 45,
                                    "other_routes_same_stretch": ["BNG-MYS-EXP"],
                                }
                            ],
                        }
                    ],
                },
            )
        if url.endswith("/alerts"):
            return _FakeBusResp(200, {"features": []})
        return _FakeBusResp(200, {})

    monkeypatch.setattr(bus_service, "_SYSTEMS_CACHE", {"fetched_at": 0.0, "systems": []})
    monkeypatch.setattr(bus_service.httpx.Client, "get", _fake_get)

    sys_res = client.get("/api/buses/systems")
    assert sys_res.status_code == 200
    assert sys_res.json()["count"] == 1

    bad_same = client.post(
        "/api/buses/search",
        json={"source": "Bengaluru", "destination": "Bangalore", "travellers": 2},
    )
    assert bad_same.status_code == 422

    future_d = (date.today() + timedelta(days=5)).strftime("%Y-%m-%d")
    res = client.post(
        "/api/buses/search?sort_by=duration",
        json={
            "source": "Bengaluru",
            "destination": "Mysore",
            "system": "auto",
            "travel_date": future_d,
            "travellers": 2,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["system_id"] == "ksrtc"
    assert body["is_live"] is True
    assert len(body["stop_warnings"]) >= 1
    assert len(body["journeys"]) == 1
    j = body["journeys"][0]
    assert j["mode"] == "bus"
    assert j["bus_number"] == "BNG-MRC"
    assert j["duration_minutes"] == 150
    assert j["total_fare"] > 0

    # Authenticated user can save a bus journey to SelectedJourney cleanly
    reg = client.post(
        "/api/auth/register",
        json={"email": "bus_tester@tripmind.ai", "name": "Bus Traveller", "password": "Password123!"},
    )
    hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    sel = client.post(
        "/api/travel/select-journey",
        headers=hdr,
        json={"mode": "bus", "recommendation_category": "custom", "option_snapshot": j},
    )
    assert sel.status_code == 201
    assert sel.json()["mode"] == "bus"
