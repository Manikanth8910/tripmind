import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_tripmind.db")

from app.core.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.db_models import TravelSearch  # noqa: E402


@pytest.fixture(scope="module")
def client():
    engine.dispose()
    db_file = Path("./test_tripmind.db")
    if db_file.exists():
        db_file.unlink()
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if db_file.exists():
        db_file.unlink()


def _future_date(days_ahead: int = 20, target_weekday: int | None = None) -> str:
    dt = datetime.now(timezone.utc).date() + timedelta(days=days_ahead)
    if target_weekday is not None:
        while dt.weekday() != target_weekday:
            dt += timedelta(days=1)
    return dt.strftime("%Y-%m-%d")


def test_1_train_search_hyderabad_to_mysore_respects_date_and_availability(client):
    # Tuesday (weekday=1): 12735 runs only Wed/Fri/Sun, so Tuesday should exclude 12735
    tue_date = _future_date(days_ahead=14, target_weekday=1)
    wed_date = _future_date(days_ahead=14, target_weekday=2)

    r_tue = client.post(
        "/api/railways/search",
        json={
            "source": "Hyderabad",
            "destination": "Mysore",
            "travel_date": tue_date,
            "travellers": 2,
            "preferred_class": "3A",
        },
    )
    assert r_tue.status_code == 200
    d_tue = r_tue.json()
    assert d_tue["travel_date"] == tue_date
    assert d_tue["travel_weekday"] == "Tue"
    assert d_tue["is_live"] is False
    tue_numbers = {j["train_number"] for j in d_tue["journeys"]}
    assert "12785" in tue_numbers
    assert "12735" not in tue_numbers
    for j in d_tue["journeys"]:
        assert "unavailable" in j["availability_status"].lower()
        assert j["is_bookable"] is False
        assert j["booking_url"] is None

    r_wed = client.post(
        "/api/railways/search",
        json={
            "source": "Hyderabad",
            "destination": "Mysore",
            "travel_date": wed_date,
            "travellers": 2,
            "preferred_class": "3A",
        },
    )
    assert r_wed.status_code == 200
    wed_numbers = {j["train_number"] for j in r_wed.json()["journeys"]}
    assert "12735" in wed_numbers


def test_2_flight_search_hyderabad_to_mysore_demo_and_live_normalization(client):
    dep_date = _future_date(days_ahead=20)
    r = client.post(
        "/api/flights/search",
        json={
            "origin": "Hyderabad",
            "destination": "Mysore",
            "departure_date": dep_date,
            "adults": 2,
            "children": 1,
            "cabin_class": "economy",
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["origin_code"] == "HYD"
    assert data["destination_code"] == "MYQ"
    assert data["departure_date"] == dep_date
    assert data["is_live"] is False
    assert len(data["flights"]) >= 2
    for f in data["flights"]:
        assert f["is_bookable"] is False
        assert f["booking_url"] is None
        assert "unavailable" in f["availability_status"].lower()

    # Mock live Duffel offer response to verify live normalization + valid booking link
    fake_duffel_resp = {
        "data": {
            "offers": [
                {
                    "id": "off_123",
                    "total_amount": "9200.00",
                    "total_currency": "INR",
                    "slices": [
                        {
                            "duration": "PT1H45M",
                            "segments": [
                                {
                                    "origin": {"iata_code": "HYD"},
                                    "destination": {"iata_code": "MYQ"},
                                    "departing_at": f"{dep_date}T09:15:00",
                                    "arriving_at": f"{dep_date}T11:00:00",
                                    "marketing_carrier": {
                                        "name": "Alliance Air",
                                        "iata_code": "9I",
                                        "logo_symbol_url": "https://example.com/logo.png",
                                    },
                                    "marketing_carrier_flight_number": "885",
                                    "passengers": [{"baggages": [{"type": "checked", "quantity": 1}]}],
                                }
                            ],
                        }
                    ],
                }
            ]
        }
    }

    class FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return fake_duffel_resp

    with patch("app.services.flight_service.settings.DUFFEL_API_KEY", "duffel_test_abc"), patch(
        "httpx.Client.post", return_value=FakeResp()
    ):
        r_live = client.post(
            "/api/flights/search",
            json={
                "origin": "Hyderabad",
                "destination": "Mysore",
                "departure_date": dep_date,
                "adults": 2,
                "cabin_class": "economy",
            },
        )
        assert r_live.status_code == 200
        d_live = r_live.json()
        assert d_live["is_live"] is True
        assert d_live["data_source"] == "duffel_api"
        assert d_live["flights"][0]["is_bookable"] is True
        assert d_live["flights"][0]["booking_url"].startswith("https://app.duffel.com/offers/")
        assert d_live["flights"][0]["total_fare"] == 9200.0


def test_3_recommendations_categories_and_comparison(client):
    dep_date = _future_date(days_ahead=21, target_weekday=2)
    r = client.post(
        "/api/travel/recommendations",
        json={
            "origin": "Hyderabad",
            "destination": "Mysore",
            "departure_date": dep_date,
            "adults": 2,
            "max_budget": 12000,
            "preferred_mode": "any",
            "use_ai_explanations": False,
        },
    )
    assert r.status_code == 200
    data = r.json()
    recs = data["recommendations"]
    assert set(recs.keys()) == {"budget", "best_overall", "comfort"}

    budget_opt = recs["budget"]["option"]
    comfort_opt = recs["comfort"]["option"]
    # Budget Explorer should select the cheaper rail option over expensive air options
    assert budget_opt["total_fare"] <= comfort_opt["total_fare"] or budget_opt["mode"] == "train"
    # Comfort Explorer prioritizes convenience & nonstop/direct score
    assert recs["comfort"]["score_breakdown"]["convenience"] >= 70
    for cat in recs.values():
        assert len(cat["explanation"]) > 20
        assert cat["option"]["is_bookable"] is False

    cmp = data["comparison"]
    assert cmp["train"]["available"] is True
    assert cmp["flight"]["available"] is True
    assert cmp["train"]["total_fare"] != "₹0"
    assert cmp["flight"]["total_fare"] != "₹0"


def test_4_database_persistence_across_sessions_and_restart(client):
    # Register user A
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "phase1_persist@tripmind.ai",
            "name": "Karthik Rao",
            "password": "StrongPassword123",
            "home_city": "Hyderabad",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    dep_date = _future_date(days_ahead=25, target_weekday=2)

    # Combined search -> persists TravelSearch & TransportOptions
    s_res = client.post(
        "/api/travel/search",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Mysore",
            "departure_date": dep_date,
            "adults": 2,
            "children": 0,
            "preferred_class": "3A",
            "cabin_class": "economy",
        },
    )
    assert s_res.status_code == 200
    s_data = s_res.json()
    search_id = s_data["search_id"]
    assert search_id is not None
    chosen_train = s_data["trains"][0]

    # Select journey -> persists SelectedJourney
    sel_res = client.post(
        "/api/travel/select-journey",
        headers=headers,
        json={
            "search_id": search_id,
            "transport_option_id": chosen_train["db_option_id"],
            "mode": "train",
            "recommendation_category": "budget",
            "option_snapshot": chosen_train,
        },
    )
    assert sel_res.status_code == 201
    sel_id = sel_res.json()["id"]

    # Create trip linked to persisted search and selected journey
    trip_res = client.post(
        "/api/trips",
        headers=headers,
        json={
            "origin": "Hyderabad",
            "destination": "Mysore",
            "start_date": dep_date,
            "days": 4,
            "travellers_count": 2,
            "budget_per_person": 12000,
            "search_id": search_id,
            "selected_journey_id": sel_id,
            "selected_transport_option": chosen_train,
        },
    )
    assert trip_res.status_code == 201
    trip_id = trip_res.json()["id"]
    assert trip_res.json()["selected_journey_id"] == sel_id

    # Re-login (simulate logout & login again) + fresh TestClient (simulate backend restart)
    with TestClient(app) as restarted_client:
        login = restarted_client.post(
            "/api/auth/login",
            json={"email": "phase1_persist@tripmind.ai", "password": "StrongPassword123"},
        )
        assert login.status_code == 200
        new_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        trips_list = restarted_client.get("/api/trips", headers=new_headers)
        assert trips_list.status_code == 200
        assert any(t["id"] == trip_id for t in trips_list.json()["trips"])

        dash = restarted_client.get("/api/dashboard", headers=new_headers)
        assert dash.status_code == 200
        d_json = dash.json()
        assert d_json["stats"]["total_trips_planned"] >= 1
        assert d_json["stats"]["recent_searches_count"] >= 1
        assert d_json["stats"]["saved_journeys_count"] >= 1

        # Verify another user cannot access user A's private trip or search
        reg2 = restarted_client.post(
            "/api/auth/register",
            json={
                "email": "other_user@tripmind.ai",
                "name": "Other Traveller",
                "password": "StrongPassword123",
            },
        )
        other_headers = {"Authorization": f"Bearer {reg2.json()['access_token']}"}
        assert restarted_client.get(f"/api/trips/{trip_id}", headers=other_headers).status_code == 404


def test_5_error_handling_validation_timeouts_and_expired_cache(client):
    dep_date = _future_date(days_ahead=30)

    # 1. Invalid dates (past date & malformed date)
    past_rail = client.post(
        "/api/railways/search",
        json={"source": "Hyderabad", "destination": "Mysore", "travel_date": "2020-01-01", "travellers": 2},
    )
    assert past_rail.status_code == 422

    bad_fmt = client.post(
        "/api/flights/search",
        json={"origin": "Hyderabad", "destination": "Mysore", "departure_date": "15-01-2027", "adults": 1},
    )
    assert bad_fmt.status_code == 422

    # 2. Invalid passenger count
    bad_pax = client.post(
        "/api/flights/search",
        json={"origin": "Hyderabad", "destination": "Mysore", "departure_date": dep_date, "adults": 0},
    )
    assert bad_pax.status_code == 422

    # 3. No trains / No flights found with strict filters
    no_trains = client.post(
        "/api/railways/search",
        json={
            "source": "Hyderabad",
            "destination": "Mysore",
            "travel_date": dep_date,
            "travellers": 2,
            "max_budget": 10,
        },
    )
    assert no_trains.status_code == 200
    assert no_trains.json()["journeys"] == []

    no_flights = client.post(
        "/api/flights/search",
        json={
            "origin": "Hyderabad",
            "destination": "Mysore",
            "departure_date": dep_date,
            "adults": 1,
            "preferred_airlines": ["NonExistentAirlineXYZ"],
        },
    )
    assert no_flights.status_code == 200
    assert no_flights.json()["flights"] == []

    # 4. Provider timeout handling falls back gracefully with explicit error message
    with patch("app.services.flight_service.settings.DUFFEL_API_KEY", "duffel_test_timeout"), patch(
        "httpx.Client.post", side_effect=httpx.TimeoutException("Timed out")
    ):
        r_to = client.post(
            "/api/flights/search",
            json={"origin": "Hyderabad", "destination": "Mysore", "departure_date": dep_date, "adults": 1},
        )
        assert r_to.status_code == 200
        assert r_to.json()["is_live"] is False
        assert "timed out" in (r_to.json()["provider_error"] or "").lower()

    # 5. Expired cache triggers automatic revalidation on recommendations
    login = client.post(
        "/api/auth/login",
        json={"email": "phase1_persist@tripmind.ai", "password": "StrongPassword123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    searches = client.get("/api/travel/searches", headers=headers).json()["searches"]
    s_id = searches[0]["id"]

    db = SessionLocal()
    try:
        row = db.query(TravelSearch).filter(TravelSearch.id == s_id).first()
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()
    finally:
        db.close()

    reval = client.post(
        "/api/travel/recommendations",
        headers=headers,
        json={"search_id": s_id, "use_ai_explanations": False},
    )
    assert reval.status_code == 200
    assert reval.json()["search_id"] != s_id  # Refreshed into new search snapshot

    # 6. Database write error handled cleanly without silent corrupted state
    with patch("app.services.persistence_service.Session.commit", side_effect=RuntimeError("DB write error")):
        db_err = client.post(
            "/api/travel/select-journey",
            headers=headers,
            json={
                "mode": "train",
                "recommendation_category": "budget",
                "option_snapshot": {"id": "x", "total_fare": 1000},
            },
        )
        assert db_err.status_code == 500
        assert "database error" in db_err.json()["detail"].lower()



def test_6_honest_connecting_corridors_araku_coorg_munnar_and_no_fabricated_trains(client):
    dep_date = _future_date(days_ahead=14, target_weekday=2)  # Wednesday

    # 1. Hyderabad -> Araku has NO direct train; must explain Visakhapatnam (VSKP) 2-leg routing
    araku = client.post(
        "/api/railways/search",
        json={
            "source": "Hyderabad",
            "destination": "Araku",
            "travel_date": dep_date,
            "travellers": 2,
            "preferred_class": "3A",
        },
    )
    assert araku.status_code == 200
    a_data = araku.json()
    assert a_data["direct_rail_available"] is False
    assert "visakhapatnam" in a_data["rail_connectivity_note"].lower()
    assert len(a_data["journeys"]) >= 2
    for j in a_data["journeys"]:
        assert j["transfers"] >= 1
        assert "17405" not in j["train_number"]
        assert "12791" not in j["train_number"]
        assert "economy connector" not in j["train_name"].lower()
        assert len(j.get("legs") or []) == 2
        assert j["legs"][0]["to_code"] == "VSKP"
        assert j["legs"][1]["to_code"] == "ARK"

    # Filtering direct-only for Hyderabad -> Araku returns no fabricated direct trains
    araku_direct = client.post(
        "/api/railways/search",
        json={
            "source": "Hyderabad",
            "destination": "Araku",
            "travel_date": dep_date,
            "travellers": 2,
            "journey_type": "direct",
        },
    )
    assert araku_direct.status_code == 200
    assert araku_direct.json()["journeys"] == []

    # 2. Coorg & Munnar have NO railway stations; must link honest gateway hubs (MYS / AWY)
    coorg = client.post(
        "/api/railways/search",
        json={"source": "Hyderabad", "destination": "Coorg", "travel_date": dep_date, "travellers": 2},
    ).json()
    assert coorg["direct_rail_available"] is False
    assert "no railway station" in coorg["rail_connectivity_note"].lower()
    assert coorg["journeys"][0]["train_number"] == "12785"
    assert coorg["journeys"][0]["transfers"] == 1

    munnar = client.post(
        "/api/railways/search",
        json={"source": "Hyderabad", "destination": "Munnar", "travel_date": dep_date, "travellers": 2},
    ).json()
    assert munnar["direct_rail_available"] is False
    assert "aluva" in munnar["rail_connectivity_note"].lower()
    assert munnar["journeys"][0]["train_number"] == "17230"

    # 3. Uncurated pair never invents fake 5-digit IRCTC numbers
    uncurated = client.post(
        "/api/railways/search",
        json={"source": "Pune", "destination": "Shillong", "travel_date": dep_date, "travellers": 1},
    ).json()
    assert uncurated["direct_rail_available"] is False
    assert uncurated["journeys"][0]["transfers"] >= 1
    assert uncurated["journeys"][0]["train_number"] not in {"12791", "17405"}
