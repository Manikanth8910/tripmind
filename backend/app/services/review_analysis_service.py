from typing import Any


def _has_any(text: str, terms: tuple[str, ...]) -> bool:
    return any(t in text for t in terms)


class ReviewAnalysisService:
    """
    Stage 3 — Visitor Review & Experience Intelligence.
    Analyses retrieved visitor reviews when available; otherwise extracts verifiable
    experience cues strictly from travel-guide sources without fabricating reviews.
    """

    def analyze_attraction(self, attraction: dict[str, Any]) -> dict[str, Any]:
        reviews: list[dict[str, Any]] = attraction.get("reviews") or []
        rating = attraction.get("rating")
        review_count = attraction.get("review_count")
        desc = str(attraction.get("description") or "").strip()

        review_texts = [
            str(r.get("text") or r.get("snippet") or "").strip()
            for r in reviews
            if str(r.get("text") or r.get("snippet") or "").strip()
        ]
        has_live_reviews = len(review_texts) > 0
        combined_text = (" ".join(review_texts) + " " + desc).lower().strip()

        if has_live_reviews:
            mode = "verified_reviews_analyzed"
            transparency = (
                f"Analysed {len(review_texts)} retrieved visitor review(s)"
                + (f" ({rating}★ across {review_count:,} reviews)." if rating and review_count else ".")
            )
        elif desc:
            mode = "editorial_source_signals_only"
            transparency = (
                "Live visitor star reviews unavailable (Google Places reviews not configured); "
                f"experience signals extracted only from {attraction.get('source_name', 'travel guide')} documentation."
            )
        else:
            mode = "reviews_unavailable"
            transparency = "Live visitor reviews unavailable; no review summary invented."

        # Extract experience attributes strictly from retrieved text
        scenic = _has_any(
            combined_text,
            ("scenic", "panoramic", "stunning", "stalactite", "enchanting", "views", "lush", "green", "mist", "clouds", "waterfall", "waterfall"),
        )
        quiet_hidden = _has_any(
            combined_text,
            ("less crowded", "unexplored", "quieter", "peaceful", "offbeat", "lesser-known", "serene"),
        )
        crowded = _has_any(
            combined_text,
            ("crowded", "overcrowded", "rush", "queue", "busy", "tourist trap", "wait line"),
        )
        family_friendly = _has_any(
            combined_text,
            ("well-lit", "accessible", "suitable for families", "all age groups", "beginners", "family", "garden", "museum"),
        )
        # Only flag true rough-access / safety caution for undeveloped or hazardous spots, not standard scenic treks
        severe_access_caution = _has_any(
            combined_text,
            ("not well developed", "local guidance", "access safely", "hazardous", "slippery rocks"),
        )
        moderate_terrain_note = _has_any(
            combined_text,
            ("trek", "trekking", "jeep", "steep steps", "rough road"),
        )
        caution_access = severe_access_caution
        seasonal_note = None
        if _has_any(combined_text, ("monsoon", "water flow")):
            seasonal_note = "Best scenic flow during monsoon and post-monsoon; trails may be slippery in heavy rain."
        elif _has_any(combined_text, ("winter", "fog", "clouds", "sunrise", "early morning")):
            seasonal_note = "Best experienced early morning or in cool winter months (Nov–Feb) for valley mist and views."

        cleanliness_signal = (
            "maintained"
            if _has_any(combined_text, ("well-maintained", "well maintained", "clean", "well-lit", "botanical"))
            else ("poor maintenance reported" if _has_any(combined_text, ("dirty", "litter", "unmaintained", "broken")) else "not reported in retrieved sources")
        )
        value_signal = (
            "good value"
            if (float(attraction.get("cost_inr") or 0) <= 150 or _has_any(combined_text, ("worth", "reasonable", "free")))
            else "moderate paid entry/guide cost"
        )

        complaints: list[str] = []
        if crowded:
            complaints.append("Peak-hour crowds noted in retrieved feedback.")
        if caution_access:
            complaints.append("Requires rough-road transit, steep steps, or local guide access.")
        if _has_any(combined_text, ("expensive", "overpriced")):
            complaints.append("Cost concerns noted in feedback.")

        positives: list[str] = []
        if scenic:
            positives.append("Strong scenic and landscape appeal")
        if family_friendly:
            positives.append("Accessible for families and mixed age groups")
        if quiet_hidden:
            positives.append("Peaceful atmosphere with lighter crowds")
        if _has_any(combined_text, ("tribal", "authentic", "coffee", "cultural", "heritage", "historic")):
            positives.append("Distinctive regional heritage and authentic local experience")

        if caution_access:
            profile = "accessibility_or_safety_caution"
        elif crowded and (rating is None or float(rating) >= 4.0):
            profile = "popular_frequently_crowded"
        elif quiet_hidden:
            profile = "hidden_gem_excellent_experience"
        elif seasonal_note:
            profile = "seasonal_dependent"
        elif rating is not None and float(rating) < 3.9 and positives:
            profile = "famous_mixed_feedback"
        else:
            profile = "well_regarded_destination"

        return {
            "review_analysis_mode": mode,
            "has_live_reviews": has_live_reviews,
            "rating": rating,
            "review_count": review_count,
            "reviews_analysed_count": len(review_texts),
            "transparency_note": transparency,
            "experience_profile": profile,
            "dimensions": {
                "overall_satisfaction": (
                    f"{rating}/5 based on {review_count:,} reviews"
                    if rating is not None and review_count
                    else ("Positive editorial consensus" if positives else "Unavailable")
                ),
                "scenic_beauty": "High" if scenic else "Documented",
                "cleanliness": cleanliness_signal,
                "accessibility": (
                    "Moderate/challenging (guide or rugged approach noted)"
                    if caution_access
                    else ("Accessible" if family_friendly else "Standard regional access")
                ),
                "crowd_levels": "High at peak times" if crowded else ("Low / quieter" if quiet_hidden else "Moderate / unverified"),
                "family_suitability": "Suitable" if (family_friendly and not caution_access) else ("Use caution" if caution_access else "General"),
                "adventure_suitability": "Strong" if attraction.get("category") in {"adventure", "waterfall", "viewpoint"} else "Moderate",
                "safety_concerns": "Local guide or careful footing advised" if caution_access else "No specific hazard flagged",
                "value_for_money": value_signal,
                "seasonal_limitations": seasonal_note or "Year-round access subject to local weather",
            },
            "recurring_positives": positives,
            "recurring_complaints": complaints,
            "is_crowded": crowded,
            "is_hidden_gem_experience": quiet_hidden,
            "has_access_caution": caution_access,
            "seasonal_note": seasonal_note,
        }

    def analyze_batch(self, attractions: list[dict[str, Any]]) -> list[dict[str, Any]]:
        enriched = []
        for a in attractions:
            rev = self.analyze_attraction(a)
            enriched.append({**a, "review_intelligence": rev})
        return enriched


review_analysis_service = ReviewAnalysisService()
