import math
from typing import Any, Optional
import httpx2 as httpx
from app.core.config import get_settings
from app.services.seed_data import CITY_COORDINATES

settings = get_settings()


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance between two coordinates in kilometers."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def estimate_travel_minutes(distance_km: float, terrain: str = "urban") -> int:
    """Deterministic travel time estimate in minutes including realistic buffer."""
    if distance_km <= 0.3:
        return 8
    speed_kmh = 22.0 if terrain == "hill" else 28.0
    if distance_km > 40:
        speed_kmh = 48.0
    mins = int(math.ceil((distance_km / speed_kmh) * 60))
    return max(10, mins + 5)


def lookup_city(name: str) -> Optional[dict]:
    key = name.strip().lower()
    if key in CITY_COORDINATES:
        return CITY_COORDINATES[key]
    for city_key, info in CITY_COORDINATES.items():
        if city_key in key or key in city_key:
            return info
    return None


def get_map_provider_status() -> dict:
    return {
        "provider": "azure_maps" if settings.AZURE_MAPS_KEY else "interactive_fallback",
        "live_tiles_enabled": bool(settings.AZURE_MAPS_KEY),
        "note": (
            "Azure Maps key configured."
            if settings.AZURE_MAPS_KEY
            else "Running interactive coordinate atlas with great-circle distance & open-map links (AZURE_MAPS_KEY not configured)."
        ),
    }


def recommend_local_transport(
    distance_km: float,
    travellers: int = 2,
    budget_tier: str = "balanced",
    terrain: str = "urban",
) -> dict[str, Any]:
    """Recommend local transportation mode across public transit, taxi/auto, and rental options."""
    dist = max(0.2, float(distance_km))
    mins = estimate_travel_minutes(dist, terrain=terrain)
    cabs_needed = max(1, (travellers + 3) // 4)
    scooters_needed = max(1, (travellers + 1) // 2)

    options: list[dict[str, Any]] = []
    if dist <= 1.1:
        options.append(
            {
                "mode": "Walk",
                "estimated_fare_inr": 0,
                "estimated_duration_mins": max(5, int(round(dist * 13))),
                "recommended": True,
                "reason": "Short walkable hop — saves local transport spend and parking delays.",
            }
        )
    options.append(
        {
            "mode": "Public Transit (City Bus / Metro)",
            "estimated_fare_inr": int(round(max(20, dist * 7) * travellers)),
            "estimated_duration_mins": int(round(mins * 1.35)),
            "recommended": budget_tier == "budget" and dist > 1.1 and travellers <= 3,
            "reason": "Most economical option for solo/duo travellers along main corridors.",
        }
    )
    options.append(
        {
            "mode": "Auto-Rickshaw / App Cab",
            "estimated_fare_inr": int(round(max(70, (55 + dist * (28 if terrain == "hill" else 22)) * cabs_needed))),
            "estimated_duration_mins": mins,
            "recommended": (budget_tier != "budget" and dist > 1.1) or travellers >= 4,
            "reason": (
                "Cost-effective shared per-cab fare for groups."
                if travellers >= 3
                else "Direct door-to-door convenience."
            ),
        }
    )
    if dist >= 3.0 and terrain != "hill":
        options.append(
            {
                "mode": "Two-Wheeler / Compact Rental",
                "estimated_fare_inr": int(round(450 * scooters_needed)),
                "estimated_duration_mins": mins,
                "recommended": False,
                "reason": "Ideal half/full-day rental rate if visiting multiple dispersed stops.",
            }
        )

    best = next((o for o in options if o["recommended"]), options[0])
    return {
        "recommended_label": f"{best['mode']} ({dist} km · ~{best['estimated_duration_mins']}m)",
        "best_option": best,
        "options": options,
        "provenance": "Estimated using great-circle coordinate distance and local tariff bands.",
    }


def build_route_plan(
    waypoints: list[dict[str, Any]],
    travellers: int = 2,
    budget_tier: str = "balanced",
    terrain: str = "urban",
) -> dict[str, Any]:
    """Compute leg-by-leg route distances, travel times, and local transit options honestly."""
    valid = [
        w
        for w in waypoints
        if w.get("lat") is not None and w.get("lon") is not None
    ]
    legs: list[dict[str, Any]] = []
    total_km = 0.0
    total_mins = 0
    routing_source = "coordinate_haversine_estimate"

    # Optional live Azure Maps route matrix check when key configured (graceful fallback on failure)
    for idx in range(len(valid) - 1):
        a = valid[idx]
        b = valid[idx + 1]
        lat1, lon1 = float(a["lat"]), float(a["lon"])
        lat2, lon2 = float(b["lat"]), float(b["lon"])
        dist_km = haversine_km(lat1, lon1, lat2, lon2)
        dur_mins = estimate_travel_minutes(dist_km, terrain=terrain)

        if settings.AZURE_MAPS_KEY:
            try:
                with httpx.Client(timeout=4.0) as client:
                    resp = client.get(
                        "https://atlas.microsoft.com/route/directions/json",
                        params={
                            "api-version": "1.0",
                            "subscription-key": settings.AZURE_MAPS_KEY,
                            "query": f"{lat1},{lon1}:{lat2},{lon2}",
                        },
                    )
                    if resp.status_code == 200:
                        summary = (resp.json().get("routes") or [{}])[0].get("summary") or {}
                        if summary.get("lengthInMeters"):
                            dist_km = round(float(summary["lengthInMeters"]) / 1000.0, 2)
                            dur_mins = max(5, int(round(float(summary.get("travelTimeInSeconds", dur_mins * 60)) / 60)))
                            routing_source = "azure_maps_live"
            except Exception:
                pass

        rec = recommend_local_transport(
            dist_km, travellers=travellers, budget_tier=budget_tier, terrain=terrain
        )
        total_km += dist_km
        total_mins += dur_mins
        legs.append(
            {
                "leg_index": idx + 1,
                "from_label": a.get("label", f"Stop {idx + 1}"),
                "to_label": b.get("label", f"Stop {idx + 2}"),
                "distance_km": dist_km,
                "estimated_duration_mins": dur_mins,
                "recommended_transport": rec["recommended_label"],
                "transport_options": rec["options"],
                "directions_url": f"https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route={lat1}%2C{lon1}%3B{lat2}%2C{lon2}",
            }
        )

    return {
        "routing_source": routing_source,
        "total_distance_km": round(total_km, 2),
        "total_travel_mins": total_mins,
        "legs": legs,
    }
