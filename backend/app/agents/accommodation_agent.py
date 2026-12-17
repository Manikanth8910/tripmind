from typing import Any, Optional
from app.services.geo_service import recommend_local_transport


_TIER_TYPE_MAP = {
    "budget": "hostel",
    "balanced": "boutique",
    "comfort": "resort",
}

_TIER_AMENITIES = {
    "budget": ["Wi-Fi", "Lockers", "Common Lounge", "Walking Tours"],
    "balanced": ["Wi-Fi", "Breakfast", "Walkable Location", "24h Reception"],
    "comfort": ["Wi-Fi", "Breakfast", "Spa & Pool", "Airport Transfer", "Parking"],
}

_TIER_RATINGS = {
    "budget": (4.2, 310, "Flexible check-in · Free cancellation up to 24h (estimate)"),
    "balanced": (4.6, 540, "Free cancellation up to 48h prior to check-in (estimate)"),
    "comfort": (4.8, 720, "Refundable rate available · Late checkout option (estimate)"),
}


class AccommodationAgent:
    """Agent 3: Selects & ranks accommodations by tier, amenities, budget, station & attraction proximity."""

    def select_options(
        self,
        destination_data: dict[str, Any],
        days: int,
        travellers: int,
        preference: str = "balanced",
        memory_signals: Optional[dict[str, Any]] = None,
        rooms: Optional[int] = None,
        max_budget_per_night: Optional[float] = None,
        preferred_amenities: Optional[list[str]] = None,
        accommodation_type: Optional[str] = None,
    ) -> dict[str, Any]:
        signals = memory_signals or {}
        stays = list(destination_data.get("accommodation_suggestions") or [])
        rooms_needed = rooms if rooms is not None else max(1, (travellers + 1) // 2)
        nights = max(1, days - 1)
        req_amenities = {a.strip().lower() for a in (preferred_amenities or []) if a.strip()}
        pref_type = (accommodation_type or "any").strip().lower()
        dest_name = destination_data.get("name", "Destination")

        ranked = []
        for stay in stays:
            tier = stay.get("tier", "balanced").lower()
            s_type = stay.get("accommodation_type") or _TIER_TYPE_MAP.get(tier, "hotel")
            amenities = list(stay.get("amenities") or _TIER_AMENITIES.get(tier, ["Wi-Fi"]))
            default_rating, default_reviews, default_cancel = _TIER_RATINGS.get(tier, (4.4, 220, "Standard policy"))
            nightly = float(stay["price_per_night"])

            if max_budget_per_night is not None and nightly > max_budget_per_night:
                # Keep options ranked but flag budget miss rather than returning empty silently if everything slightly above
                budget_penalty = 24.0
                within_nightly = False
            else:
                budget_penalty = 0.0
                within_nightly = True

            if pref_type not in {"", "any"} and pref_type not in s_type.lower() and pref_type != tier:
                type_bonus = -10.0
            else:
                type_bonus = 8.0 if pref_type != "any" else 0.0

            amenity_hits = len(req_amenities & {a.lower() for a in amenities})

            score = 52.0 + max(0.0, (4500 - nightly) / 200.0) - budget_penalty + type_bonus + amenity_hits * 6.0
            reasons = list(stay.get("highlights", []))
            dist_attr = float(stay.get("distance_to_attractions_km", 2.0))
            dist_stn = float(stay.get("distance_to_station_km", 2.0))

            if tier == preference and signals.get("has_memories"):
                score += 14.0

            if signals.get("prefer_close_to_attractions") or signals.get("local_transport_overspend"):
                if dist_attr <= 1.0:
                    score += 48.0
                    reasons.append(
                        "Memory-aligned: within 1 km of key attractions, reducing local cab overspend"
                    )
                else:
                    score -= 15.0
            else:
                if dist_stn <= 1.0:
                    score += 22.0

            total_stay_cost = int(nightly * nights * rooms_needed)
            commute_rec = recommend_local_transport(
                max(0.3, dist_attr), travellers=travellers, budget_tier=tier
            )
            one_way_commute = float(
                (commute_rec.get("best_option") or {}).get("estimated_fare_inr") or 0.0
            )
            additional_local_transport_cost = (
                0 if dist_attr <= 1.2 else int(round(one_way_commute * 2.0 * max(1, days)))
            )
            effective_stay_cost = int(total_stay_cost + additional_local_transport_cost)
            ranked.append(
                {
                    **stay,
                    "location": stay.get("location") or f"Central {dest_name}",
                    "accommodation_type": s_type,
                    "amenities": amenities,
                    "rating": float(stay.get("rating") or default_rating),
                    "review_count": int(stay.get("review_count") or default_reviews),
                    "cancellation_policy": stay.get("cancellation_policy") or default_cancel,
                    "distance_from_attractions_km": dist_attr,
                    "nights": nights,
                    "rooms_needed": rooms_needed,
                    "within_budget": within_nightly,
                    "price_per_night": int(nightly),
                    "total_stay_cost": total_stay_cost,
                    "total_estimated_stay_cost": total_stay_cost,
                    "additional_local_transport_cost": additional_local_transport_cost,
                    "effective_accommodation_cost": effective_stay_cost,
                    "cost_per_person": round(total_stay_cost / max(1, travellers), 2),
                    "effective_cost_per_person": round(effective_stay_cost / max(1, travellers), 2),
                    "is_live": bool(stay.get("is_live", False)),
                    "data_source": stay.get("data_source") or "demo_estimate",
                    "booking_url": stay.get("booking_url"),
                    "agent_score": round(score, 1),
                    "agent_reasons": reasons,
                }
            )

        ranked.sort(key=lambda x: x["agent_score"], reverse=True)

        # Ensure budget_stay, best_overall_stay, and comfort_stay are distinct properties when >= 3 options exist
        by_tier: dict[str, Any] = {}
        used_names: set[str] = set()

        def _pick_distinct(candidates: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
            for c in candidates:
                cname = (c.get("name") or "").strip().lower()
                if cname and cname not in used_names:
                    used_names.add(cname)
                    return c
            return candidates[0] if candidates else None

        budget_cands = [s for s in ranked if s.get("tier") == "budget"] or sorted(ranked, key=lambda x: x["price_per_night"])
        comfort_cands = [s for s in ranked if s.get("tier") == "comfort"] or sorted(ranked, key=lambda x: (-x["rating"], -x["price_per_night"]))
        balanced_cands = [s for s in ranked if s.get("tier") == "balanced"] or [s for s in ranked if s.get("within_budget", True)] or ranked

        by_tier["budget"] = _pick_distinct(budget_cands)
        by_tier["balanced"] = _pick_distinct(balanced_cands)
        by_tier["comfort"] = _pick_distinct(comfort_cands)

        best_overall = (
            by_tier.get("balanced")
            or next((s for s in ranked if s.get("within_budget", True) and (s.get("name") or "").strip().lower() not in used_names), None)
            or (ranked[0] if ranked else None)
        )

        # Annotate transparent accessibility metadata on each option
        for s in ranked:
            amenities_l = " ".join(str(a).lower() for a in (s.get("amenities") or []))
            dist_a = float(s.get("distance_from_attractions_km") or 2.0)
            acc_tags: list[str] = []
            if any(k in amenities_l for k in ("elevator", "lift", "wheelchair", "ground", "accessible")):
                acc_tags.append("Step-free access noted")
            elif dist_a <= 1.0:
                acc_tags.append("Central flat/walkable hub")
            else:
                acc_tags.append("Standard access (verify elevator/ramps)")
            s.setdefault("accessibility_notes", acc_tags)

        return {
            "recommended": ranked[0] if ranked else None,
            "options": ranked,
            "by_tier": by_tier,
            "categories": {
                "budget_stay": by_tier.get("budget") or (min(ranked, key=lambda x: x["price_per_night"]) if ranked else None),
                "best_overall_stay": best_overall,
                "comfort_stay": by_tier.get("comfort") or (max(ranked, key=lambda x: x["rating"]) if ranked else None),
            },
        }


accommodation_agent = AccommodationAgent()
