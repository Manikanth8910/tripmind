import re
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.db_models import TravelProfile
from app.services.hindsight_service import hindsight_service


class HindsightMemoryAgent:
    """Specialized agent connecting Hindsight memories and preference signals into trip planning and recommendations."""

    def recall_for_planning(
        self,
        db: Session,
        user_id: int,
        origin: str,
        destination: str,
        trip_id: Optional[int] = None,
        respect_personalization: bool = True,
    ) -> dict[str, Any]:
        query = (
            f"Traveller transport mode preference, budget ceiling, departure timing, comfort trade-offs, "
            f"feedback, and destination interests relevant for {origin} to {destination}."
        )
        recall_res = hindsight_service.recall(
            db=db,
            user_id=user_id,
            query=query,
            limit=10,
            trip_id=trip_id,
            respect_privacy=respect_personalization,
        )
        profile = db.query(TravelProfile).filter(TravelProfile.user_id == user_id).first()
        signals = self.extract_signals(recall_res["memories"], profile=profile)
        return {
            "source_mode": recall_res["source_mode"],
            "live_connected": recall_res.get("live_connected", False),
            "error": recall_res.get("error"),
            "memories": recall_res["memories"],
            "signals": signals,
        }

    def recall_for_recovery(
        self,
        db: Session,
        user_id: int,
        disruption_type: str,
        description: str,
        trip_id: Optional[int] = None,
    ) -> dict[str, Any]:
        query = (
            f"Recovery choice, minimum transfers, refund versus fastest alternative preferences during "
            f"{disruption_type}: {description}"
        )
        recall_res = hindsight_service.recall(
            db=db,
            user_id=user_id,
            query=query,
            limit=6,
            trip_id=trip_id,
        )
        profile = db.query(TravelProfile).filter(TravelProfile.user_id == user_id).first()
        signals = self.extract_signals(recall_res["memories"], profile=profile)
        return {
            "source_mode": recall_res["source_mode"],
            "live_connected": recall_res.get("live_connected", False),
            "error": recall_res.get("error"),
            "memories": recall_res["memories"],
            "signals": signals,
        }

    def extract_signals(
        self,
        memories: list[dict[str, Any]],
        profile: Optional[TravelProfile] = None,
    ) -> dict[str, Any]:
        dismissed = set((profile.dismissed_inferred_traits or []) if profile else [])
        joined = " ".join((m.get("content") or m.get("text") or "").lower() for m in memories)
        tags = {
            str(t).lower()
            for m in memories
            for t in (m.get("tags") or [])
        }

        ceiling: Optional[float] = None
        for m in memories:
            txt = m.get("content") or m.get("text") or ""
            for match in re.finditer(r"(?:below|under|max(?:imum)?|<=)\s*(?:₹|inr|rs\.?)?\s*([\d,]{3,7})", txt, re.I):
                try:
                    val = float(match.group(1).replace(",", ""))
                    if 300 <= val <= 500000:
                        ceiling = val if ceiling is None else min(ceiling, val)
                except ValueError:
                    pass

        prefer_train = (
            ("prefer_rail" not in dismissed and "inferred_budget_rail" not in dismissed)
            and ("train" in joined or "rail" in joined or "sleeper" in joined or "vande bharat" in joined)
        )
        prefer_flight = (
            "inferred_direct_comfort" not in dismissed
            and ("direct flight" in joined or "selected flight" in joined or "convenient direct" in joined or "chose flight" in joined)
        )
        avoid_night = (
            "inferred_avoid_overnight" not in dismissed
            and (
                "overnight" in joined
                or "avoid night" in joined
                or "no night" in joined
                or "avoid_night" in tags
                or "daytime" in joined
            )
        )
        budget_conscious = (
            "inferred_budget_rail" not in dismissed
            and (
                "budget" in joined
                or "affordable" in joined
                or "cheaper" in joined
                or "reasonable fare" in joined
                or ceiling is not None
            )
        )
        prefer_direct = (
            "inferred_direct_comfort" not in dismissed
            and ("direct" in joined or "non-stop" in joined or "minimal_transfers" in tags or "zero transfer" in joined)
        )
        nature_affinity = (
            "inferred_nature_destinations" not in dismissed
            and any(k in joined or k in tags for k in ("nature", "ooty", "mountain", "hills", "munnar", "scenic", "beach", "goa"))
        )

        # Negative / rejection signals from retained rejections or negative feedback
        reject_expensive_flights = "rejected flight" in joined or "fare too high" in joined or "expensive flight" in joined
        reject_long_trains = "duration too long" in joined or "avoid long train" in joined
        avoid_crowds = any(
            k in joined or k in tags
            for k in ("overcrowded", "crowded", "avoid crowd", "quiet", "peaceful", "offbeat", "less crowded")
        )
        prefer_coffee_or_local = any(
            k in joined or k in tags
            for k in ("coffee", "plantation", "local food", "local cuisine", "tribal", "heritage", "cultural")
        )

        active_reasons: list[str] = []
        if prefer_train and budget_conscious:
            active_reasons.append(
                f"Retained behaviour favours affordable train options" + (f" below ₹{int(ceiling):,}" if ceiling else "")
            )
        elif prefer_train:
            active_reasons.append("Historical selections show strong comfort with rail journeys")
        if prefer_flight:
            active_reasons.append("Retained preference for direct, time-efficient flights")
        if avoid_night:
            active_reasons.append("Past feedback avoids overnight or late-night departures")
        if prefer_direct:
            active_reasons.append("Past choices prioritize direct / single-leg routes")
        if nature_affinity or "waterfall" in joined:
            active_reasons.append("Retained affinity for nature, waterfalls, hill-station, or scenic trails")
        if avoid_crowds:
            active_reasons.append("Recalled feedback prefers quieter, less crowded experiences")

        return {
            "has_memories": bool(memories),
            "prefer_nature": nature_affinity or "botanical" in joined or "forest" in joined or "waterfall" in joined or "trail" in joined,
            "avoid_long_transfers": prefer_direct or "multi-leg" in joined or "transfer" in joined,
            "prefer_close_to_attractions": "close to attraction" in joined or "proximity" in joined or "within 1 km" in joined or "central stay" in joined,
            "local_transport_overspend": "local transport" in joined or "local_transport" in tags or "40%" in joined or "exceeded" in joined,
            "prefer_train": prefer_train,
            "prefer_flight": prefer_flight,
            "avoid_night_travel": avoid_night,
            "budget_conscious": budget_conscious,
            "inferred_budget_ceiling_inr": ceiling,
            "avoid_budget_overrun": "overrun" in joined or "exceeded" in joined,
            "prefer_direct_recovery": prefer_direct,
            "prefer_direct_journey": prefer_direct,
            "adventure_affinity": "trek" in joined or "adventure" in joined or "waterfall" in joined or "cave" in joined,
            "nature_affinity": nature_affinity or "waterfall" in joined,
            "avoid_crowds": avoid_crowds,
            "prefer_coffee_or_local": prefer_coffee_or_local,
            "reject_expensive_flights": reject_expensive_flights,
            "reject_long_trains": reject_long_trains,
            "tags": sorted(tags),
            "memory_count": len(memories),
            "active_reasons": active_reasons,
        }


memory_agent = HindsightMemoryAgent()
