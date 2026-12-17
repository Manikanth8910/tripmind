from datetime import datetime
from typing import Any, Optional


_WINTER_MONTHS = {11, 12, 1, 2}
_MONSOON_MONTHS = {6, 7, 8, 9}
_SUMMER_PEAK_HILLS = {4, 5}


class AttractionRankingService:
    """
    Stage 4 — Transparent Multi-Signal Attraction Ranking.
    Computes three separated scores (popularity, quality/confidence, personal suitability)
    alongside full calculation breakdowns and Hindsight influence without opaque match percentages.
    """

    def rank_attractions(
        self,
        attractions: list[dict[str, Any]],
        interests: Optional[list[str]] = None,
        budget_per_person: float = 15000.0,
        days: int = 4,
        travellers_count: int = 2,
        travel_date: Optional[str] = None,
        travel_party_type: str = "friends",
        accessibility_requirements: str = "",
        memory_signals: Optional[dict[str, Any]] = None,
    ) -> list[dict[str, Any]]:
        interests_l = {i.strip().lower() for i in (interests or []) if i.strip()}
        signals = memory_signals or {}
        travel_month: Optional[int] = None
        if travel_date:
            try:
                travel_month = datetime.strptime(travel_date.strip()[:10], "%Y-%m-%d").month
            except Exception:
                travel_month = None

        ranked: list[dict[str, Any]] = []
        for attr in attractions:
            rev = attr.get("review_intelligence") or {}
            dims = rev.get("dimensions") or {}
            evidence = attr.get("source_evidence") or []
            dist_km = attr.get("distance_from_center_km")
            zone = attr.get("geographic_zone", "nearby")
            cat = str(attr.get("category") or "attraction").lower()
            desc_l = f"{attr.get('name', '')} {attr.get('description', '')}".lower()

            # 1. Popularity / Significance Score (0-100) — independent of personal suitability
            pop_factors: list[str] = []
            pop_score = 35.0
            src_count = len(evidence)
            pop_score += min(28.0, src_count * 12.0)
            pop_factors.append(f"+{int(min(28, src_count * 12))} corroborated across {src_count} verified source(s)")

            if attr.get("wikidata_id"):
                pop_score += 10.0
                pop_factors.append("+10 encyclopedic Wikidata entry")
            if attr.get("rating") is not None:
                r_bonus = max(0.0, (float(attr["rating"]) - 3.5) * 14.0)
                pop_score += r_bonus
                pop_factors.append(f"+{round(r_bonus, 1)} live provider rating ({attr['rating']}★)")
            if attr.get("review_count") and int(attr["review_count"]) > 100:
                pop_score += 8.0
                pop_factors.append(f"+8 high review volume ({attr['review_count']:,} reviews)")
            if attr.get("section", "").lower() in {"see", "do"}:
                pop_score += 8.0
                pop_factors.append("+8 featured in primary Wikivoyage sightseeing guide")
            if attr.get("section", "").lower() in {"see", "do"} and any(
                kw in desc_l for kw in ("major attraction", "famous", "highest", "popular", "well-known", "oldest", "widely known", "beach", "cliff", "tunnel", "fort", "waterfalls", "caves")
            ):
                pop_score += 14.0
                pop_factors.append("+14 flagship regional landmark prominence")
            if dist_km is not None and dist_km > 15 and attr.get("section", "").lower() not in {"see", "do"}:
                pop_score -= 10.0
                pop_factors.append(f"-10 distant secondary entry ({dist_km} km from center)")
            if cat in {"waterfall", "historical", "viewpoint", "local_experience", "adventure", "nature"}:
                pop_score += 5.0
                pop_factors.append(f"+5 signature {cat.replace('_', ' ')} category")
            pop_score = round(min(99.0, max(15.0, pop_score)), 1)

            # 2. Quality & Verification Confidence Score (0-100)
            qual_factors: list[str] = []
            qual_score = 45.0
            if attr.get("verification_status") == "verified":
                qual_score += 20.0
                qual_factors.append("+20 provider verified")
            if attr.get("lat") is not None and attr.get("lon") is not None:
                qual_score += 15.0
                qual_factors.append("+15 exact GPS coordinates resolved")
            if rev.get("recurring_positives"):
                qual_score += min(15.0, len(rev["recurring_positives"]) * 6.0)
                qual_factors.append(f"+{min(15, len(rev['recurring_positives']) * 6)} positive experiential cues")
            if rev.get("has_access_caution"):
                qual_score -= 10.0
                qual_factors.append("-10 access/terrain caution noted")
            if rev.get("is_crowded"):
                qual_score -= 5.0
                qual_factors.append("-5 peak-hour crowding noted")
            qual_score = round(min(99.0, max(20.0, qual_score)), 1)

            # 3. Personal Suitability Score (0-100) — tailored to explicit profile, dates, & Hindsight
            suit_factors: list[str] = []
            suit_score = 48.0

            # Interest alignment
            matched_interests: list[str] = []
            if interests_l:
                interest_map = {
                    "nature": {"nature", "waterfall", "viewpoint", "coffee", "forest", "hill", "garden", "lake", "beach", "cliff"},
                    "beaches": {"beach", "cliff", "coast", "coastal", "backwater", "island", "bay"},
                    "mountains": {"viewpoint", "hill", "peak", "waterfall", "trek", "clouds", "valley"},
                    "historical": {"historical", "museum", "temple", "heritage", "tribal", "cave", "caves", "fort", "tunnel"},
                    "cultural": {"historical", "local_experience", "museum", "tribal", "shopping"},
                    "adventure": {"adventure", "waterfall", "cave", "caves", "trek", "camp", "peak"},
                    "food": {"food", "local_experience", "coffee"},
                    "local experiences": {"local_experience", "food", "shopping", "coffee", "tribal", "museum"},
                    "local cuisine": {"food", "local_experience"},
                    "photography": {"viewpoint", "waterfall", "nature", "sunrise", "sunset", "bridge", "clouds", "beach", "cliff"},
                    "relaxation": {"nature", "garden", "coffee", "viewpoint", "beach"},
                }
                for ui in interests_l:
                    targets = interest_map.get(ui, {ui})
                    if cat in targets or any(t in desc_l for t in targets):
                        matched_interests.append(ui.title())
                if matched_interests:
                    bonus = min(26.0, 12.0 + len(matched_interests) * 7.0)
                    suit_score += bonus
                    suit_factors.append(f"+{int(bonus)} matches interests ({', '.join(matched_interests[:3])})")

            # Hindsight memory signals (only applied if actually recalled)
            hindsight_notes: list[str] = []
            if signals.get("has_memories"):
                if signals.get("prefer_nature") and cat in {"nature", "waterfall", "viewpoint", "local_experience"}:
                    suit_score += 12.0
                    hindsight_notes.append("Boosted by recalled nature/scenic enjoyment in Hindsight")
                    suit_factors.append("+12 Hindsight nature affinity")
                if signals.get("avoid_crowds") and rev.get("is_crowded"):
                    suit_score -= 16.0
                    hindsight_notes.append("Downgraded because recalled memory indicates dislike of crowded attractions")
                    suit_factors.append("-16 Hindsight crowd-aversion penalty")
                elif signals.get("avoid_crowds") and rev.get("is_hidden_gem_experience"):
                    suit_score += 14.0
                    hindsight_notes.append("Elevated quieter hidden gem due to Hindsight crowd preference")
                    suit_factors.append("+14 Hindsight quiet-spot preference")
                if signals.get("prefer_coffee_or_local") and cat in {"local_experience", "food"}:
                    suit_score += 10.0
                    hindsight_notes.append("Matches recalled authentic local/coffee preference")
                    suit_factors.append("+10 Hindsight local culture match")

            # Seasonal suitability check
            if travel_month is not None:
                if cat == "waterfall" and travel_month in _MONSOON_MONTHS | {10, 11}:
                    suit_score += 6.0
                    suit_factors.append("+6 good seasonal water flow window")
                elif cat == "waterfall" and travel_month in {4, 5}:
                    suit_score -= 8.0
                    suit_factors.append("-8 pre-monsoon dry-season waterfall warning")
                if any(k in desc_l for k in ("winter", "fog", "sea of clouds")) and travel_month in _WINTER_MONTHS:
                    suit_score += 8.0
                    suit_factors.append("+8 peak winter mist & viewpoint season")

            # Geographic / trip-duration feasibility
            if zone == "extended_excursion" or (dist_km is not None and dist_km > 65):
                if days <= 3:
                    suit_score -= 18.0
                    suit_factors.append(f"-18 long {int(dist_km or 70)} km transfer for {days}D trip")
                else:
                    suit_score -= 6.0
                    suit_factors.append(f"-6 day-trip excursion distance ({int(dist_km or 70)} km)")
            elif zone == "day_trip" and days <= 2:
                suit_score -= 12.0
                suit_factors.append("-12 tight schedule for day-trip circuit")
            elif dist_km is not None and dist_km <= 15:
                suit_score += 6.0
                suit_factors.append("+6 close to destination center")

            # Family / accessibility constraints
            needs_easy_access = bool(accessibility_requirements.strip()) or travel_party_type.lower() == "family"
            if rev.get("has_access_caution") and needs_easy_access:
                suit_score -= 15.0
                suit_factors.append("-15 rough terrain / access caution for family or accessibility needs")

            # Budget check (entry fee relative to per-day activity share)
            entry_cost = float(attr.get("cost_inr") or 0.0)
            daily_cap = budget_per_person / max(1, days)
            if entry_cost > daily_cap * 0.45:
                suit_score -= 10.0
                suit_factors.append("-10 high entry/activity cost relative to budget")

            suit_score = round(min(99.0, max(10.0, suit_score)), 1)

            # Tier determination combining popularity, quality, and suitability transparently
            if rev.get("has_access_caution"):
                tier = "accessibility_caution"
            elif rev.get("is_hidden_gem_experience") and suit_score >= 60 and pop_score < 68:
                tier = "hidden_gem"
            elif pop_score >= 68 and qual_score >= 70 and suit_score >= 60:
                tier = "must_visit"
            elif (pop_score >= 58 or suit_score >= 70) and qual_score >= 60:
                tier = "highly_recommended"
            elif rev.get("seasonal_note") and travel_month in {4, 5}:
                tier = "seasonal"
            else:
                tier = "optional"

            why_parts = []
            if matched_interests:
                why_parts.append(f"Aligns with your interest in {', '.join(matched_interests[:2])}")
            if hindsight_notes:
                why_parts.append(hindsight_notes[0])
            if dims.get("overall_satisfaction") and dims["overall_satisfaction"] != "Unavailable":
                why_parts.append(dims["overall_satisfaction"])
            if dist_km is not None:
                why_parts.append(f"{dist_km} km from center ({zone.replace('_', ' ')})")

            # Deterministic composite ranking for scheduling — prioritize famous landmarks unless crowds are disliked
            tier_bonus = 0.0
            if not signals.get("avoid_crowds"):
                if tier == "must_visit":
                    tier_bonus = 6.0
                elif tier == "hidden_gem":
                    tier_bonus = -3.0
            composite_score = round(pop_score * 0.46 + qual_score * 0.18 + suit_score * 0.36 + tier_bonus, 2)

            ranked.append(
                {
                    **attr,
                    "importance_tier": tier,
                    "popularity_score": pop_score,
                    "quality_confidence_score": qual_score,
                    "personal_suitability_score": suit_score,
                    "composite_rank_score": composite_score,
                    "score_documentation": {
                        "popularity_calculation": pop_factors,
                        "quality_calculation": qual_factors,
                        "suitability_calculation": suit_factors,
                        "formula": "composite = 0.46*popularity + 0.18*quality_confidence + 0.36*personal_suitability + tier_priority_adjustment",
                    },
                    "recommendation_explanation": " · ".join(why_parts) or "Verified regional attraction.",
                    "hindsight_reasons": hindsight_notes,
                    "matched_interests": matched_interests,
                }
            )

        ranked.sort(key=lambda x: x["composite_rank_score"], reverse=True)
        return ranked


attraction_ranking_service = AttractionRankingService()
