from datetime import datetime
from typing import Any, Optional


def _norm_title(title: str) -> str:
    return "".join(ch for ch in title.lower() if ch.isalnum() or ch.isspace()).strip()


class ItineraryCoverageService:
    """
    Stages 5 & 7 — Destination Coverage Check & Itinerary Coverage Audit.
    Tracks all verified places discovered, separates included vs excluded stops
    with explicit documented reasons, and recalculates cleanly on itinerary edits.
    """

    def evaluate_coverage(
        self,
        research_payload: dict[str, Any],
        itinerary_items: list[dict[str, Any]],
        days: int = 4,
        budget_per_person: float = 15000.0,
        travel_date: Optional[str] = None,
        travel_party_type: str = "friends",
        accessibility_requirements: str = "",
        memory_signals: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        ranked = list(research_payload.get("attractions_ranked") or [])
        unverified = list(research_payload.get("unverified_rejected") or [])
        signals = memory_signals or {}

        travel_month: Optional[int] = None
        if travel_date:
            try:
                travel_month = datetime.strptime(travel_date.strip()[:10], "%Y-%m-%d").month
            except Exception:
                travel_month = None

        scheduled_by_name: dict[str, int] = {}
        scheduled_categories: dict[str, int] = {}
        for it in itinerary_items:
            if it.get("category") in {"transit", "checkin"}:
                continue
            t = _norm_title(str(it.get("title") or ""))
            if t:
                scheduled_by_name[t] = int(it.get("day_number") or 1)
            cat = str(it.get("category") or "").lower()
            scheduled_categories[cat] = scheduled_categories.get(cat, 0) + 1

        included_places: list[dict[str, Any]] = []
        excluded_places: list[dict[str, Any]] = []
        must_visit_identified = 0
        must_visit_included = 0
        optional_included = 0

        needs_easy_access = bool(accessibility_requirements.strip()) or travel_party_type.lower() == "family"
        daily_activity_cap = (budget_per_person / max(1, days)) * 0.45

        for attr in ranked:
            aname = str(attr.get("name") or "")
            anorm = _norm_title(aname)
            tier = attr.get("importance_tier", "optional")
            if tier == "must_visit":
                must_visit_identified += 1

            # Check if included in scheduled itinerary items (strict match so similar generic suffixes like "Temple" don't collide)
            matched_day: Optional[int] = None
            anorm_tokens = {w for w in anorm.split() if len(w) > 2}
            for stitle, dnum in scheduled_by_name.items():
                st_tokens = {w for w in stitle.split() if len(w) > 2}
                union_sz = max(1, len(anorm_tokens | st_tokens))
                jaccard = len(anorm_tokens & st_tokens) / union_sz if (anorm_tokens and st_tokens) else 0.0
                if (
                    anorm == stitle
                    or (len(anorm) >= 6 and (anorm in stitle or stitle in anorm))
                    or jaccard >= 0.72
                ):
                    matched_day = dnum
                    break

            rev = attr.get("review_intelligence") or {}
            entry_payload = {
                "id": attr.get("id"),
                "name": aname,
                "category": attr.get("category"),
                "importance_tier": tier,
                "lat": attr.get("lat"),
                "lon": attr.get("lon"),
                "distance_from_center_km": attr.get("distance_from_center_km"),
                "geographic_zone": attr.get("geographic_zone"),
                "duration_mins": attr.get("duration_mins", 90),
                "cost_inr": attr.get("cost_inr", 0),
                "opening_hours": attr.get("opening_hours"),
                "rating": attr.get("rating"),
                "review_count": attr.get("review_count"),
                "popularity_score": attr.get("popularity_score"),
                "quality_confidence_score": attr.get("quality_confidence_score"),
                "personal_suitability_score": attr.get("personal_suitability_score"),
                "composite_rank_score": attr.get("composite_rank_score"),
                "recommendation_explanation": attr.get("recommendation_explanation"),
                "description": attr.get("description"),
                "source_name": attr.get("source_name"),
                "source_url": attr.get("source_url"),
                "source_evidence": attr.get("source_evidence", []),
                "retrieved_at": attr.get("retrieved_at"),
                "verification_status": attr.get("verification_status", "verified"),
                "confidence_level": attr.get("confidence_level", "medium"),
                "review_summary": rev.get("transparency_note"),
                "reviews_analysed": rev.get("has_live_reviews", False),
            }

            if matched_day is not None:
                if tier == "must_visit":
                    must_visit_included += 1
                if tier in {"optional", "hidden_gem"}:
                    optional_included += 1
                included_places.append({**entry_payload, "scheduled_day": matched_day})
            else:
                reason_code, reason_text = self._determine_exclusion_reason(
                    attr=attr,
                    days=days,
                    travel_month=travel_month,
                    daily_activity_cap=daily_activity_cap,
                    needs_easy_access=needs_easy_access,
                    scheduled_categories=scheduled_categories,
                    signals=signals,
                )
                excluded_places.append(
                    {
                        **entry_payload,
                        "exclusion_code": reason_code,
                        "exclusion_reason": reason_text,
                        "suggested_day": min(days, max(2, days - 1)) if days >= 3 else 1,
                    }
                )

        # Build Destination Highlights (top important & unique spots) + Other Worth Considering (excluded high-value spots)
        highlights = [
            {
                **(next((inc for inc in included_places if inc["name"] == a["name"]), None)
                   or next((exc for exc in excluded_places if exc["name"] == a["name"]), None)
                   or {}),
                "included_in_itinerary": any(inc["name"] == a["name"] for inc in included_places),
            }
            for a in ranked[:8]
        ]
        other_worth_considering = [
            exc
            for exc in excluded_places
            if exc["exclusion_code"] not in {"unverified_information"}
        ][:10]

        why_these_places = self._build_why_narrative(
            research_payload=research_payload,
            included_places=included_places,
            excluded_places=excluded_places,
            signals=signals,
            days=days,
        )

        return {
            "total_verified_discovered": len(ranked),
            "must_visit_identified": must_visit_identified,
            "must_visit_included": must_visit_included,
            "optional_experiences_included": optional_included,
            "excluded_count": len(excluded_places),
            "unverified_rejected_count": len(unverified),
            "important_places_considered": {
                "included": included_places,
                "excluded": excluded_places,
            },
            "destination_highlights": highlights,
            "other_worth_considering": other_worth_considering,
            "unverified_rejected": unverified,
            "why_these_places": why_these_places,
        }

    @staticmethod
    def _determine_exclusion_reason(
        attr: dict[str, Any],
        days: int,
        travel_month: Optional[int],
        daily_activity_cap: float,
        needs_easy_access: bool,
        scheduled_categories: dict[str, int],
        signals: dict[str, Any],
    ) -> tuple[str, str]:
        rev = attr.get("review_intelligence") or {}
        dist_km = attr.get("distance_from_center_km")
        zone = attr.get("geographic_zone", "nearby")
        cat = str(attr.get("category") or "attraction").lower()
        cost = float(attr.get("cost_inr") or 0.0)

        if attr.get("verification_status") in {"unverified_rejected", "ai_suggested_unverified"}:
            return "unverified_information", "Could not verify location or details from live map/tourism providers."
        if rev.get("has_access_caution") and needs_easy_access:
            return "inaccessible_route", "Requires rough-road transit or local guide access incompatible with family/accessibility filter."
        if rev.get("is_crowded") and signals.get("avoid_crowds"):
            return "user_preference_mismatch", "Deprioritized due to recalled Hindsight preference against crowded attractions."
        if cat == "waterfall" and travel_month in {4, 5}:
            return "seasonal_limitation", "Pre-monsoon dry months may show reduced waterfall flow; ranked below reliable all-season attractions."
        if zone in {"day_trip", "extended_excursion"} and dist_km is not None and dist_km > 42:
            return (
                "excessive_travel_time",
                f"Located ~{dist_km} km out as an extended day-trip circuit; left optional so core valley days stay uncrowded.",
            )
        if cost > daily_activity_cap and cost > 200:
            return "budget_limitation", f"Estimated cost (₹{int(cost):,}) exceeds your daily activity target for a balanced budget."
        if scheduled_categories.get(cat, 0) >= 3 and cat in {"viewpoint", "waterfall"}:
            return "duplicate_experience", f"Your itinerary already schedules multiple {cat} stops; preserved for manual addition."
        if float(attr.get("personal_suitability_score") or 50) < 52:
            return "user_preference_mismatch", "Lower relevance to your selected trip interests than the scheduled stops."
        return (
            "insufficient_trip_duration",
            f"Did not fit without overcrowding your {days}-day schedule (Day 1 arrival & return buffers prioritized).",
        )

    @staticmethod
    def _build_why_narrative(
        research_payload: dict[str, Any],
        included_places: list[dict[str, Any]],
        excluded_places: list[dict[str, Any]],
        signals: dict[str, Any],
        days: int,
    ) -> dict[str, Any]:
        providers = [
            p["provider"]
            for p in (research_payload.get("provider_status") or [])
            if p.get("status") in {"live", "openai", "azure_openai"}
        ]
        dest_name = research_payload.get("destination_name", "the destination")
        has_live_reviews = any(p.get("reviews_analysed") for p in included_places)

        points: list[str] = [
            f"Researched {len(research_payload.get('attractions_ranked') or [])} verified places across {dest_name}'s wider tourist circuit using {', '.join(providers) or 'destination knowledge providers'}.",
            (
                "Used live Google Places ratings & visitor reviews alongside open travel guides."
                if has_live_reviews
                else "Used documented experience cues from Wikivoyage/Wikipedia/OpenStreetMap; live star ratings & review feeds were unavailable because Google Places API is not configured."
            ),
            f"Grouped stops into compact geographical circuits across your {days}-day schedule to avoid cross-valley backtracking.",
        ]
        if signals.get("has_memories") and signals.get("active_reasons"):
            points.append(f"Hindsight personalization applied: {'; '.join(signals['active_reasons'][:2])}.")
        else:
            points.append("No prior Hindsight preferences detected for crowds/terrain — ranked from your explicit trip interests and route feasibility.")
        if excluded_places:
            points.append(
                f"{len(excluded_places)} additional discovered place(s) remain listed below with explicit reasons so you can swap or add any stop in one click."
            )

        return {
            "summary": points[0],
            "factors": points,
            "providers_used": providers,
            "live_reviews_available": has_live_reviews,
            "hindsight_applied": bool(signals.get("has_memories") and signals.get("active_reasons")),
        }


itinerary_coverage_service = ItineraryCoverageService()
