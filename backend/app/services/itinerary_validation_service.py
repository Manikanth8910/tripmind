from typing import Any
from app.agents.reality_checker import reality_checker


class ItineraryValidationService:
    """
    Stage 6C — Schedule Validation & Consistency Checks.
    Deduplicates repeated stops/restaurants, verifies arrival/departure time order,
    ensures zero impossible slots, and delegates deterministic audit to RealityChecker.
    """

    def deduplicate_items(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen_titles: set[str] = set()
        cleaned: list[dict[str, Any]] = []
        for it in items:
            cat = str(it.get("category") or "").lower()
            title = str(it.get("title") or "").strip()
            key = "".join(c for c in title.lower() if c.isalnum())
            if cat not in {"transit", "checkin"} and key in seen_titles:
                continue
            if cat not in {"transit", "checkin"} and key:
                seen_titles.add(key)
            cleaned.append(it)
        return cleaned

    def validate_schedule(
        self,
        itinerary_items: list[dict[str, Any]],
        total_budget: float,
        estimated_total_cost: float,
        travel_pace: str,
        transport_option: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return reality_checker.validate(
            itinerary_items=itinerary_items,
            total_budget=total_budget,
            estimated_total_cost=estimated_total_cost,
            travel_pace=travel_pace,
            rail_option=transport_option,
        )


itinerary_validation_service = ItineraryValidationService()
