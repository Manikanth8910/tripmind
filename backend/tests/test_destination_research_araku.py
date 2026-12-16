import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_tripmind.db")

from app.core.database import engine, run_schema_migrations  # noqa: E402
from app.main import app  # noqa: E402
from app.services.attraction_discovery_service import AttractionDiscoveryService  # noqa: E402
from app.services.attraction_ranking_service import attraction_ranking_service  # noqa: E402
from app.services.geo_clustering_service import geo_clustering_service  # noqa: E402
from app.services.itinerary_coverage_service import itinerary_coverage_service  # noqa: E402
from app.services.review_analysis_service import review_analysis_service  # noqa: E402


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


def _mock_araku_region() -> dict:
    return {
        "query": "Araku",
        "canonical_name": "Araku Valley",
        "slug": "araku",
        "state": "Andhra Pradesh",
        "country": "India",
        "latitude": 18.323442,
        "longitude": 82.880582,
        "overview": "Hill station in the Eastern Ghats famous for coffee plantations, Borra Caves, waterfalls, and tribal heritage.",
        "best_time_to_visit": "November to February",
        "nearest_railway_station": "Araku Railway Station",
        "station_code": "ARA",
        "nearby_circuits": ["Koraput", "Lambasingi", "Visakhapatnam"],
        "local_transportation": ["APTDC buses, local cabs, and Visakhapatnam–Kirandul scenic rail"],
        "wikivoyage_title": "Araku Valley",
        "wikivoyage_wikitext": (
            "==Eat==\n* '''Bamboo Chicken''' is cooked inside bamboo.\n"
            "==Sleep==\n* Haritha Valley Resort\n* Ananthagiri Resorts\n* Dhimsa Resorts\n"
        ),
        "wikivoyage_url": "https://en.wikivoyage.org/wiki/Araku_Valley",
        "wikipedia_url": "https://en.wikipedia.org/wiki/Araku_Valley",
        "identification_sources": [
            {"provider": "Wikivoyage", "status": "live", "url": "https://en.wikivoyage.org/wiki/Araku_Valley"}
        ],
        "retrieved_at": "2026-12-16T18:00:00+00:00",
    }


def _mock_araku_discovery() -> dict:
    # Realistic normalized records reflecting real Wikivoyage/Wikidata/Nominatim coordinates
    raw = [
        {
            "name": "Borra Caves",
            "category": "adventure",
            "lat": 18.2811,
            "lon": 83.0394,
            "wikidata_id": "Q4946548",
            "duration_mins": 120,
            "cost_inr": 100,
            "description": "Million-year-old limestone stalactite caves; well-lit and suitable for families and all age groups.",
            "source_name": "Wikivoyage",
            "source_url": "https://en.wikivoyage.org/wiki/Araku_Valley",
            "verification_status": "verified",
            "section": "See",
        },
        {
            "name": "Katiki Waterfalls",
            "category": "waterfall",
            "lat": 18.2794,
            "lon": 82.9989,
            "duration_mins": 110,
            "cost_inr": 60,
            "description": "Scenic Gosthani cascade near Borra Caves reached via trek and forest jeep approach.",
            "source_name": "Wikidata",
            "source_url": "https://en.wikipedia.org/wiki/Katiki_Waterfalls",
            "verification_status": "verified",
            "section": "See",
        },
        {
            "name": "Ananthagiri Hills",
            "category": "nature",
            "lat": 18.2339,
            "lon": 83.0071,
            "wikidata_id": "Q4751475",
            "duration_mins": 90,
            "cost_inr": 50,
            "description": "Famous misty Eastern Ghats hill ridge lined with coffee plantations and scenic viewpoints.",
            "source_name": "Wikivoyage",
            "source_url": "https://en.wikivoyage.org/wiki/Araku_Valley",
            "verification_status": "verified",
            "section": "See",
        },
        {
            "name": "Padmapuram Gardens",
            "category": "nature",
            "lat": 18.3292,
            "lon": 82.8749,
            "wikidata_id": "Q7123862",
            "duration_mins": 90,
            "cost_inr": 60,
            "description": "Botanical garden in central Araku with tree-top huts, peaceful walking paths, suitable for families.",
            "source_name": "Wikivoyage",
            "source_url": "https://en.wikivoyage.org/wiki/Araku_Valley",
            "verification_status": "verified",
            "section": "See",
        },
        {
            "name": "Tribal Museum Araku",
            "category": "historical",
            "lat": 18.3264,
            "lon": 82.8758,
            "duration_mins": 85,
            "cost_inr": 60,
            "description": "Museum celebrating Eastern Ghats tribal heritage, traditional crafts, and Dhimsa dance culture.",
            "source_name": "OpenStreetMap Nominatim",
            "source_url": "https://www.openstreetmap.org",
            "verification_status": "verified",
            "section": "See",
        },
        {
            "name": "Araku Coffee Museum & Plantations",
            "category": "local_experience",
            "lat": 18.3256,
            "lon": 82.8772,
            "wikidata_id": "Q125388561",
            "duration_mins": 80,
            "cost_inr": 150,
            "description": "Organic tribal coffee plantations and museum tasting authentic single-origin Araku Arabica.",
            "source_name": "Wikivoyage",
            "source_url": "https://en.wikivoyage.org/wiki/Araku_Valley",
            "verification_status": "verified",
            "section": "Drink",
        },
        {
            "name": "Chaparai Waterfalls",
            "category": "waterfall",
            "lat": 18.3596,
            "lon": 82.7834,
            "duration_mins": 95,
            "cost_inr": 40,
            "description": "Natural rock-slide waterfall stream outside central Araku town surrounded by pine and hill scenery.",
            "source_name": "OpenStreetMap Nominatim",
            "source_url": "https://www.openstreetmap.org",
            "verification_status": "verified",
            "section": "See",
        },
        {
            "name": "Galikonda Viewpoint",
            "category": "viewpoint",
            "lat": 18.2681,
            "lon": 82.9765,
            "duration_mins": 60,
            "cost_inr": 20,
            "description": "One of the highest panoramic viewpoints in the Eastern Ghats overlooking misty valleys and rail tunnels.",
            "source_name": "Wikivoyage",
            "source_url": "https://en.wikivoyage.org/wiki/Araku_Valley",
            "verification_status": "verified",
            "section": "See",
        },
        {
            "name": "Duduma Waterfalls",
            "category": "waterfall",
            "lat": 18.5453,
            "lon": 82.4608,
            "wikidata_id": "Q5312103",
            "duration_mins": 140,
            "cost_inr": 80,
            "description": "Dramatic high waterfall on the Odisha–Andhra border, best in monsoon and post-monsoon, full day-trip range.",
            "source_name": "Wikivoyage",
            "source_url": "https://en.wikivoyage.org/wiki/Araku_Valley",
            "verification_status": "verified",
            "section": "Go next",
        },
        {
            "name": "Balda Caves",
            "category": "adventure",
            "lat": 18.3480,
            "lon": 82.9310,
            "duration_mins": 110,
            "cost_inr": 100,
            "description": "Lesser-known caves; not well developed for tourism and require local guidance to access safely.",
            "source_name": "Wikivoyage",
            "source_url": "https://en.wikivoyage.org/wiki/Araku_Valley",
            "verification_status": "verified",
            "section": "See",
        },
        {
            "name": "Kothapally Waterfalls",
            "category": "waterfall",
            "lat": 17.9912,
            "lon": 82.6151,
            "wikidata_id": "Q48724714",
            "duration_mins": 120,
            "cost_inr": 50,
            "description": "Relatively unexplored waterfall surrounded by hills, less crowded and peaceful during monsoon.",
            "source_name": "Wikivoyage",
            "source_url": "https://en.wikivoyage.org/wiki/Araku_Valley",
            "verification_status": "verified",
            "section": "See",
        },
    ]
    svc = AttractionDiscoveryService()
    norm, rej = svc.normalize_and_deduplicate(raw, (18.323442, 82.880582))
    rej.append(
        {
            "name": "Hallucinated Sky Palace",
            "category": "attraction",
            "reason": "Could not verify attraction existence or coordinates against live OpenStreetMap/Wikipedia providers.",
            "verification_status": "unverified_rejected",
        }
    )
    return {
        "attractions": norm,
        "unverified_rejected": rej,
        "provider_status": [
            {"provider": "Wikivoyage Travel Guide", "status": "live", "candidates_found": 9},
            {"provider": "Wikidata Knowledge Graph", "status": "live", "candidates_found": 5},
            {"provider": "Google Places API", "status": "not_configured", "candidates_found": 0, "note": "GOOGLE_PLACES_API_KEY not configured"},
        ],
        "retrieved_at": "2026-12-16T18:00:00+00:00",
    }


def test_1_deduplication_merges_aliases_and_rejects_unverified():
    svc = AttractionDiscoveryService()
    raw = [
        {
            "name": "Borra Caves",
            "lat": 18.2811,
            "lon": 83.0394,
            "wikidata_id": "Q4946548",
            "source_name": "Wikivoyage",
            "description": "Iconic limestone caves.",
            "verification_status": "verified",
        },
        {
            "name": "Borra Caves",
            "lat": 18.1667,
            "lon": 83.0000,
            "wikidata_id": "Q4946548",
            "source_name": "Wikidata",
            "description": "Older entry with broader station coordinate.",
            "verification_status": "verified",
        },
        {
            "name": "Katiki falls",
            "lat": 18.2794,
            "lon": 82.9989,
            "source_name": "Wikidata",
            "verification_status": "verified",
        },
        {
            "name": "Katiki Waterfalls",
            "lat": 18.2799,
            "lon": 82.9992,
            "source_name": "OpenStreetMap",
            "description": "Waterfall reached from Borra circuit.",
            "verification_status": "verified",
        },
        {
            "name": "Unverified Imaginary Fort",
            "lat": None,
            "lon": None,
            "source_name": "Custom",
            "category": "historical",
        },
    ]
    merged, rejected = svc.normalize_and_deduplicate(raw, (18.3234, 82.8806))
    names = [m["name"] for m in merged]
    assert len(merged) == 2
    assert "Borra Caves" in names
    assert any("katiki" in n.lower() for n in names)
    borra = next(m for m in merged if m["name"] == "Borra Caves")
    assert {e["source_name"] for e in borra["source_evidence"]} == {"Wikivoyage", "Wikidata"}
    assert len(rejected) == 1
    assert rejected[0]["name"] == "Unverified Imaginary Fort"


def test_2_review_intelligence_and_honest_missing_reviews():
    analyzed = review_analysis_service.analyze_batch(
        [
            {
                "name": "Popular Spot Without Live API Reviews",
                "description": "Well-lit cave formations, often crowded on weekends, suitable for families.",
                "source_name": "Wikivoyage",
            },
            {
                "name": "Place With Real Google Reviews",
                "rating": 4.7,
                "review_count": 320,
                "reviews": [{"text": "Stunning waterfall, peaceful and clean in the morning!"}],
                "source_name": "Google Places",
            },
        ]
    )
    a0, a1 = analyzed[0]["review_intelligence"], analyzed[1]["review_intelligence"]
    assert a0["has_live_reviews"] is False
    assert a0["review_analysis_mode"] == "editorial_source_signals_only"
    assert a0["is_crowded"] is True
    assert a1["has_live_reviews"] is True
    assert a1["review_analysis_mode"] == "verified_reviews_analyzed"
    assert a1["reviews_analysed_count"] == 1


def test_3_ranking_hindsight_clustering_and_coverage():
    disc = _mock_araku_discovery()
    reviewed = review_analysis_service.analyze_batch(disc["attractions"])
    # Compare personal suitability with Hindsight crowd-aversion & waterfall preference
    ranked_pref = attraction_ranking_service.rank_attractions(
        attractions=reviewed,
        interests=["Nature", "Historical", "Adventure", "Local experiences"],
        budget_per_person=15000,
        days=4,
        travel_date="2027-01-15",
        memory_signals={"has_memories": True, "prefer_nature": True, "avoid_crowds": True, "prefer_coffee_or_local": True},
    )
    # Scores remain separated and documented
    first = ranked_pref[0]
    assert set(first["score_documentation"].keys()) >= {"popularity_calculation", "quality_calculation", "suitability_calculation"}
    assert first["popularity_score"] != first["personal_suitability_score"] or first["importance_tier"]

    # Clustering keeps central Araku apart from Borra/Katiki/Ananthagiri corridor and Duduma day-trip
    clusters = geo_clustering_service.cluster_attractions(
        ranked_attractions=ranked_pref,
        center_lat=18.323442,
        center_lon=82.880582,
    )["clusters"]
    assert len(clusters) >= 2

    # Coverage report tracks exclusions and reasons
    cov = itinerary_coverage_service.evaluate_coverage(
        research_payload={
            "destination_name": "Araku Valley",
            "attractions_ranked": ranked_pref,
            "unverified_rejected": disc["unverified_rejected"],
            "provider_status": disc["provider_status"],
        },
        itinerary_items=[
            {"day_number": 1, "title": "Padmapuram Gardens", "category": "nature"},
            {"day_number": 2, "title": "Borra Caves", "category": "adventure"},
            {"day_number": 2, "title": "Katiki Waterfalls", "category": "waterfall"},
        ],
        days=4,
        travel_date="2027-01-15",
    )
    assert cov["total_verified_discovered"] == len(ranked_pref)
    assert cov["unverified_rejected_count"] == 1
    assert len(cov["important_places_considered"]["included"]) == 3
    assert len(cov["important_places_considered"]["excluded"]) >= 5
    duduma = next(e for e in cov["important_places_considered"]["excluded"] if e["name"] == "Duduma Waterfalls")
    assert duduma["exclusion_code"] == "excessive_travel_time"


def test_4_araku_end_to_end_trip_generation_and_coverage_recalculation(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "araku_e2e@tripmind.ai",
            "name": "Ananya Reddy",
            "password": "StrongPassword123",
            "home_city": "Hyderabad",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Retain Hindsight memory about waterfall & coffee trails
    client.post(
        "/api/memory/retain",
        headers=headers,
        json={
            "content": "Loved waterfalls, coffee plantation walks, and quieter viewpoints in past hill trips.",
            "memory_type": "experience",
            "tags": ["waterfall", "coffee", "nature"],
        },
    )

    with (
        patch(
            "app.services.attraction_discovery_service.AttractionDiscoveryService.identify_destination_region",
            return_value=_mock_araku_region(),
        ),
        patch(
            "app.services.attraction_discovery_service.AttractionDiscoveryService.discover_attractions",
            return_value=_mock_araku_discovery(),
        ),
    ):
        trip_res = client.post(
            "/api/trips",
            headers=headers,
            json={
                "origin": "Hyderabad",
                "destination": "Araku",
                "start_date": "2027-01-15",
                "days": 4,
                "travellers_count": 2,
                "budget_per_person": 15000,
                "interests": ["Nature", "Historical", "Adventure", "Local experiences"],
                "travel_pace": "moderate",
                "selected_tier": "balanced",
                "use_hindsight": True,
            },
        )
    assert trip_res.status_code == 201
    trip = trip_res.json()
    trip_id = trip["id"]

    # Confirm NOT generic fallback attractions
    titles = [it["title"] for it in trip["itinerary_items"]]
    assert not any("Central Heritage & Nature Park" in t for t in titles)
    assert not any("Old Bazaar & Cultural Walk" in t for t in titles)

    # Confirm real Araku attractions appear across 4 days cleanly without duplicates
    non_anchor_titles = [
        it["title"]
        for it in trip["itinerary_items"]
        if it["category"] not in {"transit", "checkin"} and not it["title"].startswith(("Lunch:", "Farewell Brunch"))
    ]
    assert len(non_anchor_titles) >= 4
    assert len(non_anchor_titles) == len(set(t.lower() for t in non_anchor_titles))
    assert any("Borra Caves" in t or "Padmapuram" in t or "Katiki" in t or "Coffee" in t for t in non_anchor_titles)

    # Coverage report & destination research persisted
    cov = trip["coverage_report"]
    assert cov["total_verified_discovered"] >= 10
    assert cov["unverified_rejected_count"] == 1
    assert len(cov["destination_highlights"]) >= 6
    assert len(cov["other_worth_considering"]) >= 1
    assert cov["why_these_places"]["live_reviews_available"] is False

    # Adding an excluded attraction dynamically recalculates Reality Checker AND Coverage Report
    excluded_candidate = cov["important_places_considered"]["excluded"][0]
    add_res = client.post(
        f"/api/trips/{trip_id}/itinerary",
        headers=headers,
        json={
            "day_number": 2,
            "title": excluded_candidate["name"],
            "category": excluded_candidate["category"],
            "latitude": excluded_candidate["lat"],
            "longitude": excluded_candidate["lon"],
            "estimated_cost": excluded_candidate["cost_inr"],
            "auto_place": True,
        },
    )
    assert add_res.status_code == 201
    add_body = add_res.json()
    assert "reality_check" in add_body
    new_included = {p["name"] for p in add_body["coverage_report"]["important_places_considered"]["included"]}
    assert excluded_candidate["name"] in new_included



def test_5_legacy_generic_trip_auto_upgrades_on_fetch(client):
    from app.core.database import SessionLocal
    from app.models.db_models import ItineraryItem, ResearchedDestination, Trip

    reg = client.post(
        "/api/auth/register",
        json={
            "email": "legacy_upgrade@tripmind.ai",
            "name": "Ravi Teja",
            "password": "StrongPassword123",
            "home_city": "Hyderabad",
        },
    )
    assert reg.status_code == 201
    token_data = reg.json()
    headers = {"Authorization": f"Bearer {token_data['access_token']}"}
    user_id = token_data["user"]["id"]

    with SessionLocal() as db:
        db.query(ResearchedDestination).filter(ResearchedDestination.slug == "araku").delete()
        legacy_trip = Trip(
            user_id=user_id,
            title="Hyderabad to Araku (3D)",
            origin="Hyderabad",
            destination="Araku",
            start_date="2027-01-20",
            end_date="2027-01-22",
            days=3,
            travellers_count=2,
            budget_per_person=10000.0,
            total_budget=20000.0,
            transportation_preference="train",
            accommodation_preference="budget",
            interests=["Nature", "Waterfalls"],
            travel_pace="balanced",
            status="planned",
            selected_tier="budget",
            plan_variants={},
            recommended_transport={"mode": "train", "name": "Hyderabad–Araku Economy Connector"},
            recommended_accommodation={"name": "Araku Station Backpackers", "nightly_rate": 1400},
            budget_breakdown={"total": 12902},
            reality_check={},
            memory_influence={},
            reasoning_summary="",
            destination_research=None,
            coverage_report=None,
        )
        db.add(legacy_trip)
        db.flush()
        db.add_all(
            [
                ItineraryItem(
                    trip_id=legacy_trip.id,
                    day_number=1,
                    order_index=0,
                    title="Araku Old Bazaar & Cultural Walk",
                    category="historical",
                    location_name="Araku Old Bazaar & Cultural Walk",
                    start_time="14:45",
                    end_time="16:30",
                    duration_mins=105,
                    estimated_cost=50.0,
                ),
                ItineraryItem(
                    trip_id=legacy_trip.id,
                    day_number=2,
                    order_index=1,
                    title="Araku Central Heritage & Nature Park",
                    category="nature",
                    location_name="Araku Central Heritage & Nature Park",
                    start_time="09:00",
                    end_time="11:00",
                    duration_mins=120,
                    estimated_cost=100.0,
                ),
                ItineraryItem(
                    trip_id=legacy_trip.id,
                    day_number=2,
                    order_index=2,
                    title="Lunch: Araku Courtyard Kitchen",
                    category="food",
                    location_name="Araku Courtyard Kitchen",
                    start_time="13:00",
                    end_time="14:00",
                    duration_mins=60,
                    estimated_cost=380.0,
                ),
                ItineraryItem(
                    trip_id=legacy_trip.id,
                    day_number=2,
                    order_index=3,
                    title="Araku Scenic Viewpoint & Lake",
                    category="nature",
                    location_name="Araku Scenic Viewpoint & Lake",
                    start_time="15:00",
                    end_time="17:15",
                    duration_mins=135,
                    estimated_cost=150.0,
                ),
            ]
        )
        db.commit()
        trip_id = legacy_trip.id

    with patch.object(
        AttractionDiscoveryService,
        "identify_destination_region",
        return_value=_mock_araku_region(),
    ), patch.object(
        AttractionDiscoveryService,
        "discover_attractions",
        return_value=_mock_araku_discovery(),
    ):
        res = client.get(f"/api/trips/{trip_id}", headers=headers)

    assert res.status_code == 200
    upgraded = res.json()
    titles = [it["title"] for it in upgraded["itinerary_items"]]
    for placeholder in (
        "Central Heritage & Nature Park",
        "Scenic Viewpoint & Lake",
        "Old Bazaar & Cultural Walk",
        "Courtyard Kitchen",
    ):
        assert not any(placeholder in t for t in titles), f"Legacy placeholder remained: {titles}"

    famous = {
        "Borra Caves",
        "Katiki Waterfalls",
        "Padmapuram Gardens",
        "Araku Tribal Museum",
        "Ananthagiri Hills",
        "Araku Valley Coffee Plantations",
        "Chaparai Waterfalls",
    }
    matched_famous = [f for f in famous if any(f in t for t in titles)]
    assert len(matched_famous) >= 3, f"Expected >=3 famous Araku attractions, got {titles}"
    assert len((upgraded.get("destination_research") or {}).get("attractions_ranked") or []) >= 6
    assert (upgraded.get("coverage_report") or {}).get("must_visit_identified", 0) >= 1

    # Persisted on re-fetch without placeholders
    res2 = client.get(f"/api/trips/{trip_id}", headers=headers)
    assert res2.status_code == 200
    assert [it["title"] for it in res2.json()["itinerary_items"]] == titles
