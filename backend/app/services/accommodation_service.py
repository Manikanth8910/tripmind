from datetime import datetime, timezone
from typing import Any, Optional
import httpx2 as httpx
from sqlalchemy.orm import Session

from app.agents.accommodation_agent import accommodation_agent
from app.agents.destination_agent import destination_agent
from app.agents.memory_agent import memory_agent
from app.core.config import get_settings
from app.models.db_models import User

settings = get_settings()


def _parse_dates(check_in: str, check_out: str) -> int:
    try:
        d_in = datetime.strptime(check_in.strip()[:10], "%Y-%m-%d").date()
        d_out = datetime.strptime(check_out.strip()[:10], "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("Invalid check-in or check-out date format; expected YYYY-MM-DD.") from exc
    nights = (d_out - d_in).days
    if nights < 1:
        raise ValueError("Check-out date must be at least 1 night after check-in date.")
    return nights


class AccommodationDiscoveryService:
    """
    Phase 3 Module 4: Accommodation Discovery.
    Supports authorized external provider integration via env vars or clearly labelled
    Curated Demo Estimates with full date/room calculations & Hindsight preference ranking.
    """

    def search(
        self,
        db: Session,
        destination: str,
        check_in: str,
        check_out: str,
        guests: int = 2,
        rooms: int = 1,
        max_budget_per_night: Optional[float] = None,
        accommodation_type: str = "any",
        amenities: Optional[list[str]] = None,
        user: Optional[User] = None,
    ) -> dict[str, Any]:
        nights = _parse_dates(check_in, check_out)
        now_iso = datetime.now(timezone.utc).isoformat()
        live_stays: list[dict[str, Any]] = []
        data_source = "demo_estimate"
        is_live = False
        notice = (
            "Displaying curated accommodation estimates in labelled demo mode "
            "(live room inventory API credentials not configured)."
        )

        # Optional authorized live accommodation provider adapter
        if settings.HOTEL_PROVIDER_API_KEY and settings.HOTEL_PROVIDER_API_URL:
            try:
                with httpx.Client(timeout=10.0) as client:
                    resp = client.get(
                        settings.HOTEL_PROVIDER_API_URL,
                        params={
                            "destination": destination,
                            "check_in": check_in,
                            "check_out": check_out,
                            "guests": guests,
                            "rooms": rooms,
                        },
                        headers={"Authorization": f"Bearer {settings.HOTEL_PROVIDER_API_KEY}"},
                    )
                    resp.raise_for_status()
                    payload = resp.json()
                    for row in (payload.get("results") or payload.get("hotels") or []):
                        live_stays.append(
                            {
                                "name": row.get("name"),
                                "tier": row.get("tier", "balanced"),
                                "accommodation_type": row.get("type", "hotel"),
                                "location": row.get("location", destination),
                                "price_per_night": float(row.get("price_per_night", 0)),
                                "distance_to_station_km": float(row.get("distance_to_station_km", 2.0)),
                                "distance_to_attractions_km": float(row.get("distance_to_attractions_km", 1.2)),
                                "amenities": row.get("amenities", ["Wi-Fi"]),
                                "rating": float(row.get("rating", 4.3)),
                                "review_count": int(row.get("review_count", 100)),
                                "cancellation_policy": row.get("cancellation_policy", "See provider policy"),
                                "booking_url": row.get("booking_url"),
                                "highlights": row.get("highlights", []),
                                "is_live": True,
                                "data_source": "authorized_hotel_api",
                            }
                        )
                if live_stays:
                    data_source = "authorized_hotel_api"
                    is_live = True
                    notice = "Live accommodation rates retrieved from configured hotel provider."
            except Exception as exc:
                notice = f"Live accommodation provider error ({exc}); displaying clearly labelled estimates."

        dest_data = destination_agent.resolve_destination(
            db=db,
            destination_name=destination,
            interests=user.profile.interests if user and user.profile else None,
        )
        if live_stays:
            dest_data = {**dest_data, "accommodation_suggestions": live_stays}

        signals: dict[str, Any] = {}
        if user is not None:
            mem_ctx = memory_agent.recall_for_planning(
                db=db, user_id=user.id, origin=user.home_city or "India", destination=destination
            )
            signals = mem_ctx.get("signals") or {}

        pref_tier = (user.profile.accommodation_preference if user and user.profile else "balanced") or "balanced"
        selection = accommodation_agent.select_options(
            destination_data=dest_data,
            days=nights + 1,
            travellers=guests,
            preference=pref_tier,
            memory_signals=signals,
            rooms=rooms,
            max_budget_per_night=max_budget_per_night,
            preferred_amenities=amenities,
            accommodation_type=accommodation_type,
        )

        stays = []
        for s in selection["options"]:
            stays.append(
                {
                    **s,
                    "check_in": check_in,
                    "check_out": check_out,
                    "nights": nights,
                    "rooms": rooms,
                    "availability_status": (
                        "Live room availability"
                        if s.get("is_live")
                        else "Estimated nightly rate — live room confirmation unavailable"
                    ),
                    "last_updated": now_iso,
                }
            )

        cats = selection.get("categories", {})
        return {
            "destination": dest_data["name"],
            "check_in": check_in,
            "check_out": check_out,
            "nights": nights,
            "guests": guests,
            "rooms": rooms,
            "data_source": data_source,
            "is_live": is_live,
            "notice": notice,
            "last_updated": now_iso,
            "categories": {
                "budget_stay": cats.get("budget_stay"),
                "best_overall_stay": cats.get("best_overall_stay"),
                "comfort_stay": cats.get("comfort_stay"),
            },
            "stays": stays,
            "count": len(stays),
        }


accommodation_service = AccommodationDiscoveryService()
