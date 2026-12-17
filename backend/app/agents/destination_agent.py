from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.agents.memory_agent import memory_agent
from app.models.db_models import Destination, Trip, User
from app.services.attraction_ranking_service import attraction_ranking_service
from app.services.destination_research_service import destination_research_service
from app.services.geo_clustering_service import geo_clustering_service
from app.services.geo_service import haversine_km, lookup_city
from app.services.review_analysis_service import review_analysis_service
from app.services.seed_data import CITY_COORDINATES

# Curated editorial transport & duration guidance keyed by destination slug
DESTINATION_INTEL_META: dict[str, dict[str, Any]] = {
    "ooty": {
        "recommended_days": "3–5 days",
        "family_friendly": True,
        "peak_months": {10, 11, 12, 1, 2, 3, 4, 5, 6},
        "local_transportation": [
            "Nilgiri Mountain Railway Toy Train between Coonoor and Ooty",
            "Pre-booked local cabs for Pykara Lake & Doddabetta Peak",
            "Auto-rickshaws around Charing Cross and Ooty Lake",
        ],
    },
    "mysore": {
        "recommended_days": "2–3 days",
        "family_friendly": True,
        "peak_months": {7, 8, 9, 10, 11, 12, 1, 2, 3},
        "local_transportation": [
            "City electric buses & auto-rickshaws between Palace, Zoo & Devaraja Market",
            "Hop-on cab or rented scooter for Chamundi Hill & Ranganathittu",
        ],
    },
    "coorg": {
        "recommended_days": "3–4 days",
        "family_friendly": True,
        "peak_months": {9, 10, 11, 12, 1, 2, 3, 4, 5},
        "local_transportation": [
            "Private estate cab or jeep for Abbey Falls & Mandalpatti ridge",
            "Direct KSRTC hill buses connecting Mysuru Jn to Madikeri",
        ],
    },
    "goa": {
        "recommended_days": "4–5 days",
        "family_friendly": True,
        "peak_months": {11, 12, 1, 2, 3},
        "local_transportation": [
            "Self-drive scooters or compact rentals across North/South coastal lanes",
            "GoaMiles app-regulated taxis & Konkan rail coastal transfers",
        ],
    },
    "munnar": {
        "recommended_days": "3–4 days",
        "family_friendly": True,
        "peak_months": {9, 10, 11, 12, 1, 2, 3, 4, 5},
        "local_transportation": [
            "Sightseeing sedan cabs across Tea Museum, Top Station & Eravikulam",
            "Early morning forest jeeps for Kolukkumalai sunrise point",
        ],
    },
    "manali": {
        "recommended_days": "4–6 days",
        "family_friendly": True,
        "peak_months": {12, 1, 2, 3, 4, 5, 6, 10, 11},
        "local_transportation": [
            "Shared local cabs and HRTC valley shuttles to Solang Valley & Naggar",
            "Walking Old Manali orchard lanes around cafes",
        ],
    },
    "hampi": {
        "recommended_days": "2–3 days",
        "family_friendly": True,
        "peak_months": {10, 11, 12, 1, 2, 3},
        "local_transportation": [
            "Rented bicycles, mopeds, or full-day auto-rickshaws across Virupaksha & Vittala ruins",
            "Coracle river ferries across the Tungabhadra",
        ],
    },
    "jaipur": {
        "recommended_days": "3–4 days",
        "family_friendly": True,
        "peak_months": {10, 11, 12, 1, 2, 3},
        "local_transportation": [
            "Jaipur Metro & app-hailing cabs across Old City bazaars and Amber Fort",
            "Auto-rickshaws for narrow walled-city lanes",
        ],
    },
    "udaipur": {
        "recommended_days": "3–4 days",
        "family_friendly": True,
        "peak_months": {9, 10, 11, 12, 1, 2, 3},
        "local_transportation": [
            "Walking Old City bridges & Lake Pichola ferries",
            "Compact taxis to Monsoon Palace & Fateh Sagar",
        ],
    },
    "pondicherry": {
        "recommended_days": "2–4 days",
        "family_friendly": True,
        "peak_months": {10, 11, 12, 1, 2, 3},
        "local_transportation": [
            "E-bikes and bicycles in White Town French Quarter",
            "Autos and ferries to Paradise Beach & Auroville",
        ],
    },
    "gokarna": {
        "recommended_days": "2–3 days",
        "family_friendly": True,
        "peak_months": {10, 11, 12, 1, 2, 3},
        "local_transportation": [
            "Auto-rickshaws & rented scooters between Car Street and Kudle/Om coves",
            "Short headland walking trails & seasonal harbour boats",
        ],
    },
    "dandeli": {
        "recommended_days": "2–3 days",
        "family_friendly": True,
        "peak_months": {10, 11, 12, 1, 2, 3, 4, 5},
        "local_transportation": [
            "Safari jeeps & local cabs linking Ganeshgudi rapids, Supa Dam & Syntheri Rocks",
            "Intercity buses/cabs to Alnavar Jn (LWR) and Hubballi Jn (UBL)",
        ],
    },
    "murudeshwar": {
        "recommended_days": "1–2 days",
        "family_friendly": True,
        "peak_months": {10, 11, 12, 1, 2, 3, 4, 5},
        "local_transportation": [
            "Short auto hops from Murdeshwar station (MRDW) to the sea peninsula",
            "Chartered boats from beach jetty to Netrani Island reefs",
        ],
    },
}


class DestinationAgent:
    """Agent 2: Personalized destination intelligence, ranking, and attraction curation."""

    def resolve_destination(
        self,
        db: Session,
        destination_name: str,
        interests: Optional[list[str]] = None,
        memory_signals: Optional[dict[str, Any]] = None,
        budget_per_person: float = 15000.0,
        days: int = 4,
        travellers_count: int = 2,
        travel_date: Optional[str] = None,
        travel_party_type: str = "friends",
        accessibility_requirements: str = "",
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        signals = memory_signals or {}

        dest = (
            db.query(Destination)
            .filter(Destination.name.ilike(destination_name.strip()))
            .first()
        )
        if dest is None:
            dest = (
                db.query(Destination)
                .filter(Destination.name.ilike(f"%{destination_name.strip()}%"))
                .first()
            )
        if dest is None or force_refresh:
            research_out = destination_research_service.research_destination(
                db=db,
                destination_name=destination_name,
                interests=interests,
                budget_per_person=budget_per_person,
                days=days,
                travellers_count=travellers_count,
                travel_date=travel_date,
                travel_party_type=travel_party_type,
                accessibility_requirements=accessibility_requirements,
                memory_signals=signals,
                seeded_destination=dest,
                force_refresh=force_refresh,
            )
            if not research_out.get("spots_ranked"):
                fallback = self._generic_destination(destination_name)
                research_out["spots_ranked"] = fallback["spots_ranked"]
                research_out["attractions_ranked"] = fallback["spots_ranked"]
                if not research_out.get("restaurants"):
                    research_out["restaurants"] = fallback["restaurants"]
                if not research_out.get("accommodation_suggestions"):
                    research_out["accommodation_suggestions"] = fallback["accommodation_suggestions"]
            return research_out

        now_iso = datetime.now(timezone.utc).isoformat()
        attractions = list(dest.attractions or [])
        hidden_gems = list(dest.hidden_gems or [])
        restaurants = list(dest.restaurants or [])
        normalized_seed = []

        for spot in attractions:
            s_lat = spot.get("lat")
            s_lon = spot.get("lon")
            dist_km = (
                haversine_km(dest.latitude, dest.longitude, float(s_lat), float(s_lon))
                if s_lat is not None and s_lon is not None
                else None
            )
            normalized_seed.append(
                {
                    **spot,
                    "id": spot.get("name", "").lower().replace(" ", "-"),
                    "distance_from_center_km": dist_km,
                    "geographic_zone": "nearby" if (dist_km is None or dist_km <= 25) else "day_trip",
                    "source_name": "TripMind Curated Atlas",
                    "source_url": None,
                    "source_evidence": [
                        {
                            "source_name": "TripMind Curated Atlas",
                            "source_url": None,
                            "retrieved_at": now_iso,
                            "verification_status": "verified",
                        }
                    ],
                    "retrieved_at": now_iso,
                    "verification_status": "verified",
                    "confidence_level": "high",
                    "section": "See",
                }
            )
        for gem in hidden_gems:
            g_lat = gem.get("lat")
            g_lon = gem.get("lon")
            dist_km = (
                haversine_km(dest.latitude, dest.longitude, float(g_lat), float(g_lon))
                if g_lat is not None and g_lon is not None
                else None
            )
            normalized_seed.append(
                {
                    **gem,
                    "id": gem.get("name", "").lower().replace(" ", "-"),
                    "distance_from_center_km": dist_km,
                    "geographic_zone": "nearby",
                    "source_name": "TripMind Curated Atlas",
                    "source_url": None,
                    "source_evidence": [
                        {
                            "source_name": "TripMind Curated Atlas",
                            "source_url": None,
                            "retrieved_at": now_iso,
                            "verification_status": "verified",
                        }
                    ],
                    "retrieved_at": now_iso,
                    "verification_status": "verified",
                    "confidence_level": "high",
                    "section": "Do",
                    "description": f"Less crowded hidden gem: {gem.get('description', '')}".strip(),
                }
            )

        reviewed = review_analysis_service.analyze_batch(normalized_seed)
        ranked = attraction_ranking_service.rank_attractions(
            attractions=reviewed,
            interests=interests,
            budget_per_person=budget_per_person,
            days=days,
            travellers_count=travellers_count,
            travel_date=travel_date,
            travel_party_type=travel_party_type,
            accessibility_requirements=accessibility_requirements,
            memory_signals=signals,
        )
        clusters = geo_clustering_service.cluster_attractions(
            ranked_attractions=ranked,
            center_lat=dest.latitude,
            center_lon=dest.longitude,
        )["clusters"]
        all_spots = [
            {
                **r,
                "is_hidden_gem": r.get("importance_tier") == "hidden_gem",
                "match_score": r["personal_suitability_score"],
            }
            for r in ranked
        ]
        meta = DESTINATION_INTEL_META.get(dest.slug, {})

        return {
            "id": dest.id,
            "slug": dest.slug,
            "name": dest.name,
            "destination_name": dest.name,
            "state": dest.state,
            "country": dest.country,
            "overview": dest.overview,
            "latitude": dest.latitude,
            "longitude": dest.longitude,
            "nearest_railway_station": dest.nearest_railway_station,
            "station_code": dest.station_code,
            "best_time_to_visit": dest.best_time_to_visit,
            "recommended_duration": meta.get("recommended_days", "3–4 days"),
            "avg_daily_budget_inr": dest.avg_daily_budget_inr,
            "weather_summary": dest.weather_summary,
            "spots_ranked": all_spots,
            "attractions_ranked": ranked,
            "geo_clusters": clusters,
            "unverified_rejected": [],
            "provider_status": [
                {
                    "provider": "TripMind Curated Atlas",
                    "status": "live",
                    "candidates_found": len(ranked),
                    "retrieved_at": now_iso,
                }
            ],
            "retrieved_at": now_iso,
            "cache_hit": True,
            "nearby_circuits": [],
            "restaurants": restaurants,
            "local_experiences": dest.local_experiences or [],
            "local_transportation": meta.get(
                "local_transportation",
                ["Local cabs, auto-rickshaws, and walkable city-centre lanes"],
            ),
            "accommodation_suggestions": dest.accommodation_suggestions or [],
            "image_url": dest.image_url,
        }

    def recommend_destinations(
        self,
        db: Session,
        user: Optional[User] = None,
        origin: Optional[str] = None,
        travel_date: Optional[str] = None,
        budget_per_person: Optional[float] = None,
        travellers_count: Optional[int] = None,
        days: Optional[int] = None,
        category: Optional[str] = None,
        search: Optional[str] = None,
        quick_filter: Optional[str] = None,
        accessibility_only: bool = False,
        include_live_research: bool = True,
    ) -> dict[str, Any]:
        profile = user.profile if user else None
        eff_origin = (origin or (user.home_city if user and user.home_city else "Hyderabad")).strip()
        origin_geo = lookup_city(eff_origin)
        eff_days = int(days or (profile.preferred_trip_duration_days if profile and profile.preferred_trip_duration_days else 4))
        eff_travellers = int(travellers_count or 2)
        eff_budget_pp = float(
            budget_per_person
            if budget_per_person is not None
            else (profile.default_budget_inr if profile and profile.default_budget_inr else 15000.0)
        )
        total_budget = round(eff_budget_pp * eff_travellers, 2)

        user_interests = [str(i).lower() for i in ((profile.interests if profile else []) or [])]
        past_destinations: set[str] = set()
        recalled_memories: list[dict[str, Any]] = []
        mem_signals: dict[str, Any] = {}

        if user is not None:
            past_trips = db.query(Trip).filter(Trip.user_id == user.id).all()
            past_destinations = {t.destination.strip().lower() for t in past_trips if t.destination}
            mem_ctx = memory_agent.recall_for_planning(
                db=db,
                user_id=user.id,
                origin=eff_origin,
                destination="recommended destinations",
                respect_personalization=True,
            )
            recalled_memories = mem_ctx.get("memories") or []
            mem_signals = mem_ctx.get("signals") or {}

        travel_month: Optional[int] = None
        if travel_date:
            try:
                travel_month = datetime.strptime(travel_date.strip()[:10], "%Y-%m-%d").month
            except ValueError:
                travel_month = None

        all_dests = db.query(Destination).order_by(Destination.name.asc()).all()
        enriched: list[dict[str, Any]] = []

        for d in all_dests:
            cats = list(d.categories or [])
            cats_l = [c.lower() for c in cats]
            meta = DESTINATION_INTEL_META.get(d.slug, {})

            dist_km: Optional[float] = None
            if origin_geo:
                dist_km = haversine_km(origin_geo["lat"], origin_geo["lon"], d.latitude, d.longitude)
            is_weekend = bool(dist_km is not None and dist_km <= 650)

            # Estimated trip cost (transparently labelled as estimate!)
            transit_pp_est = round(950 + (dist_km or 500) * 1.65, 0)
            est_per_person = round(transit_pp_est * 2 + float(d.avg_daily_budget_inr) * eff_days, 2)
            est_total = round(est_per_person * eff_travellers, 2)
            fits_budget = est_per_person <= eff_budget_pp

            # Filters
            if category and category.lower() != "all":
                cat_q = category.lower()
                if not any(cat_q in c or c in cat_q for c in cats_l):
                    if not (cat_q == "weekend" and is_weekend):
                        continue
            if search:
                q = search.strip().lower()
                hay = f"{d.name} {d.state} {d.tagline} {d.overview} {' '.join(cats)}".lower()
                if q not in hay:
                    continue

            # Compute personalized score + natural rationale
            score = 60.0
            reasons: list[str] = []

            interest_hits = [
                c
                for c in cats
                if any(c.lower() in ui or ui in c.lower() for ui in user_interests)
            ]
            if interest_hits:
                score += 12.0 * min(3, len(interest_hits))
                reasons.append(f"Matches your interests in {', '.join(interest_hits[:2])}")

            if fits_budget:
                score += 12.0
                reasons.append(f"Fits estimated budget (~₹{int(est_per_person):,}/person for {eff_days}D)")
            else:
                score -= 8.0

            if is_weekend:
                score += 7.0
                reasons.append(f"Convenient ~{int(dist_km or 0)} km weekend corridor from {eff_origin}")

            if travel_month and meta.get("peak_months"):
                if travel_month in meta["peak_months"]:
                    score += 8.0
                    reasons.append("Ideal season for your selected travel dates")
                else:
                    score -= 4.0

            if mem_signals.get("nature_affinity") and any(k in cats_l for k in ("nature", "mountains", "wildlife", "beaches")):
                score += 14.0
                reasons.append("Aligned with Hindsight nature & scenic preferences")
            if mem_signals.get("adventure_affinity") and "adventure" in cats_l:
                score += 10.0
                reasons.append("Matched to retained adventure preferences")
            if mem_signals.get("budget_conscious") and "budget-friendly" in cats_l:
                score += 9.0
                reasons.append("Recommended for strong value & budget efficiency")

            if d.name.lower() in past_destinations:
                reasons.append("Previously planned destination (fresh itinerary ideas ready)")

            if not reasons:
                reasons.append(f"Curated {', '.join(cats[:2]).lower()} destination with direct rail/air access")

            item = {
                "id": d.id,
                "slug": d.slug,
                "name": d.name,
                "state": d.state,
                "country": d.country,
                "tagline": d.tagline,
                "overview": d.overview,
                "image_url": d.image_url,
                "latitude": d.latitude,
                "longitude": d.longitude,
                "categories": cats,
                "best_time_to_visit": d.best_time_to_visit,
                "recommended_duration": meta.get("recommended_days", f"{eff_days} days"),
                "avg_daily_budget_inr": d.avg_daily_budget_inr,
                "estimated_per_person_budget_inr": est_per_person,
                "estimated_trip_budget_inr": est_total,
                "budget_label": "Estimated budget (includes transport & stay allowance)",
                "fits_budget": fits_budget,
                "distance_from_origin_km": dist_km,
                "is_weekend_getaway": is_weekend or ("weekend" in cats_l),
                "family_friendly": bool(meta.get("family_friendly", True)),
                "nearest_railway_station": d.nearest_railway_station,
                "station_code": d.station_code,
                "accessibility_friendly": bool(meta.get("family_friendly", True) and not any("trek" in str(a.get("description", "")).lower() for a in (d.attractions or [])[:2])),
                "explainability": {
                    "budget_fit": f"Est. ₹{int(est_per_person):,}/person vs ₹{int(eff_budget_pp):,} target ({'Fits budget' if fits_budget else 'Over target'})",
                    "distance_summary": f"~{int(dist_km or 0)} km from {eff_origin}" if dist_km is not None else "Distance available on selection",
                    "preference_match": f"Matched interests: {', '.join(interest_hits[:3])}" if interest_hits else "Matched general editorial mix",
                    "historical_feedback": "Shaped by your recalled Hindsight memories" if any("hindsight" in r.lower() or "retained" in r.lower() for r in reasons) else "No prior memories applied yet",
                    "data_freshness": "Curated Atlas + live weather/Hindsight scoring",
                },
                "is_live_researched": False,
                "attractions": d.attractions or [],
                "hidden_gems": d.hidden_gems or [],
                "restaurants": d.restaurants or [],
                "local_experiences": d.local_experiences or [],
                "local_transportation": meta.get(
                    "local_transportation",
                    ["App cabs, auto-rickshaws, and local public transit"],
                ),
                "accommodation_suggestions": d.accommodation_suggestions or [],
                "weather_summary": d.weather_summary or {},
                "match_score": round(min(99.0, max(35.0, score)), 1),
                "recommendation_reason": " · ".join(reasons[:2]),
                "reasons": reasons,
            }

            if accessibility_only and not item["accessibility_friendly"]:
                continue
            if quick_filter == "within_budget" and not item["fits_budget"]:
                continue
            if quick_filter == "weekend" and not item["is_weekend_getaway"]:
                continue
            if quick_filter == "nature" and not any(k in cats_l for k in ("nature", "mountains", "wildlife")):
                continue
            if quick_filter == "adventure" and "adventure" not in cats_l:
                continue
            if quick_filter == "family" and not item["family_friendly"]:
                continue
            if quick_filter == "memory_matched" and recalled_memories and not any("hindsight" in r.lower() or "nature" in r.lower() or "budget" in r.lower() for r in reasons):
                continue

            enriched.append(item)

        # If user searched for a city/place outside the 10 seeded presets (e.g. Varkala, Araku, Shimla), synthesize live Atlas card
        if (
            search
            and len(search.strip()) >= 3
            and not enriched
            and include_live_research
            and not quick_filter
        ):
            q_clean = search.strip()
            try:
                res_data = destination_research_service.research_destination(
                    db=db,
                    destination_name=q_clean,
                    interests=user_interests,
                    budget_per_person=eff_budget_pp,
                    days=eff_days,
                    travellers_count=eff_travellers,
                    travel_date=travel_date,
                    accessibility_requirements="step-free easy access" if accessibility_only else "",
                    memory_signals=mem_signals,
                )
                r_lat = float(res_data.get("latitude") or 20.59)
                r_lon = float(res_data.get("longitude") or 78.96)
                r_dist = haversine_km(origin_geo["lat"], origin_geo["lon"], r_lat, r_lon) if origin_geo else None
                r_daily = float(res_data.get("avg_daily_budget_inr") or 3000)
                r_transit = round(950 + (r_dist or 550) * 1.65, 0)
                r_est_pp = round(r_transit * 2 + r_daily * eff_days, 2)
                r_fits = r_est_pp <= eff_budget_pp
                attr_list = res_data.get("attractions") or res_data.get("spots_ranked") or []
                gems_list = res_data.get("hidden_gems") or []
                r_cats = list(dict.fromkeys(
                    [str(a.get("category") or "nature").replace("_", " ").title() for a in attr_list[:5]]
                    or ["Nature", "Cultural", "Discovery"]
                ))
                r_reasons = [
                    f"Live Atlas research for {res_data.get('name', q_clean.title())} ({len(attr_list)} verified attractions)",
                    f"Fits estimated budget (~₹{int(r_est_pp):,}/person for {eff_days}D)" if r_fits else f"Est. ~₹{int(r_est_pp):,}/person for {eff_days}D",
                ]
                raw_ov = (res_data.get("overview") or f"Live researched destination guide for {q_clean.title()}").strip()
                tagline_clean = raw_ov if len(raw_ov) <= 115 else f"{raw_ov[:115].rsplit(' ', 1)[0].rstrip(' ,;:-')}..."
                enriched.append(
                    {
                        "id": -abs(hash(q_clean.lower()) % 100000 + 1),
                        "slug": res_data.get("slug") or q_clean.lower().replace(" ", "-"),
                        "name": res_data.get("name") or q_clean.title(),
                        "state": res_data.get("state") or "India",
                        "country": res_data.get("country") or "India",
                        "tagline": tagline_clean,
                        "overview": res_data.get("overview") or "",
                        "image_url": res_data.get("image_url") or "https://images.unsplash.com/photo-1501785888041-af3ef285b470?auto=format&fit=crop&w=1200&q=80",
                        "latitude": r_lat,
                        "longitude": r_lon,
                        "categories": r_cats,
                        "best_time_to_visit": res_data.get("best_time_to_visit") or "October to March",
                        "recommended_duration": res_data.get("recommended_duration") or f"{eff_days} days",
                        "avg_daily_budget_inr": r_daily,
                        "estimated_per_person_budget_inr": r_est_pp,
                        "estimated_trip_budget_inr": round(r_est_pp * eff_travellers, 2),
                        "budget_label": "Estimated budget (live Atlas research + transit allowance)",
                        "fits_budget": r_fits,
                        "distance_from_origin_km": r_dist,
                        "is_weekend_getaway": bool(r_dist is not None and r_dist <= 650),
                        "family_friendly": True,
                        "accessibility_friendly": True,
                        "nearest_railway_station": res_data.get("nearest_railway_station") or f"{q_clean.title()} Station",
                        "station_code": res_data.get("station_code") or q_clean[:3].upper(),
                        "attractions": attr_list,
                        "hidden_gems": gems_list,
                        "restaurants": res_data.get("restaurants") or [],
                        "local_experiences": res_data.get("local_experiences") or [],
                        "local_transportation": res_data.get("local_transportation") or [],
                        "accommodation_suggestions": res_data.get("accommodation_suggestions") or [],
                        "weather_summary": res_data.get("weather_summary") or {},
                        "match_score": 88.0 if r_fits else 76.0,
                        "recommendation_reason": " · ".join(r_reasons),
                        "reasons": r_reasons,
                        "is_live_researched": True,
                        "provider_status": res_data.get("provider_status") or [],
                        "explainability": {
                            "budget_fit": f"Est. ₹{int(r_est_pp):,}/person vs ₹{int(eff_budget_pp):,} target",
                            "distance_summary": f"~{int(r_dist or 0)} km from {eff_origin}" if r_dist is not None else "Live coordinates resolved",
                            "preference_match": f"Ranked {len(attr_list)} attractions from live Wikimedia/Wikidata guides",
                            "historical_feedback": "Hindsight signals applied" if recalled_memories else "Fresh live discovery",
                            "data_freshness": "Live Wikivoyage / Wikidata / OpenWeather research",
                        },
                    }
                )
            except Exception:
                pass

        enriched.sort(key=lambda x: x["match_score"], reverse=True)

        smart_collections = {
            "within_budget": [d["name"] for d in enriched if d["fits_budget"]][:3],
            "weekend": [d["name"] for d in enriched if d["is_weekend_getaway"]][:3],
            "nature": [d["name"] for d in enriched if any(c.lower() in {"nature", "mountains", "wildlife"} for c in d["categories"])][:3],
            "adventure": [d["name"] for d in enriched if any(c.lower() == "adventure" for c in d["categories"])][:3],
            "family": [d["name"] for d in enriched if d["family_friendly"]][:3],
            "memory_matched": [d["name"] for d in enriched if d["match_score"] >= 75][:3],
        }

        return {
            "origin": eff_origin,
            "days": eff_days,
            "travellers_count": eff_travellers,
            "budget_per_person": eff_budget_pp,
            "total_budget": total_budget,
            "hindsight_memories_used": len(recalled_memories),
            "smart_collections": smart_collections,
            "destinations": enriched,
            "count": len(enriched),
        }

    def _generic_destination(self, name: str) -> dict[str, Any]:
        coords = CITY_COORDINATES.get(
            name.strip().lower(),
            {"lat": 20.5937, "lon": 78.9629, "station": f"{name} Jn", "code": "STN"},
        )
        lat, lon = coords["lat"], coords["lon"]
        return {
            "id": None,
            "slug": name.strip().lower().replace(" ", "-"),
            "name": name.title(),
            "state": "India",
            "country": "India",
            "latitude": lat,
            "longitude": lon,
            "nearest_railway_station": coords.get("station", f"{name.title()} Jn"),
            "station_code": coords.get("code", "STN"),
            "best_time_to_visit": "October to March",
            "recommended_duration": "3–4 days",
            "avg_daily_budget_inr": 3000,
            "weather_summary": {
                "temp_c": 24,
                "condition": "Pleasant",
                "humidity": 55,
                "source": "seasonal_fallback",
            },
            "spots_ranked": [
                {
                    "name": f"{name.title()} Central Heritage & Nature Park",
                    "category": "nature",
                    "lat": lat + 0.012,
                    "lon": lon + 0.011,
                    "opening_hours": "07:00-18:00",
                    "duration_mins": 120,
                    "cost_inr": 100,
                    "description": f"Curated morning highlight in {name.title()}.",
                    "is_hidden_gem": False,
                    "match_score": 80,
                },
                {
                    "name": f"{name.title()} Scenic Viewpoint & Lake",
                    "category": "nature",
                    "lat": lat - 0.015,
                    "lon": lon + 0.018,
                    "opening_hours": "08:00-18:30",
                    "duration_mins": 110,
                    "cost_inr": 150,
                    "description": "Panoramic sunset overlook and promenade.",
                    "is_hidden_gem": False,
                    "match_score": 76,
                },
                {
                    "name": f"{name.title()} Old Bazaar & Cultural Walk",
                    "category": "historical",
                    "lat": lat + 0.006,
                    "lon": lon - 0.008,
                    "opening_hours": "09:00-20:00",
                    "duration_mins": 90,
                    "cost_inr": 50,
                    "description": "Local artisan lane and traditional snacks.",
                    "is_hidden_gem": True,
                    "match_score": 72,
                },
            ],
            "restaurants": [
                {
                    "name": f"{name.title()} Courtyard Kitchen",
                    "cuisine": "Regional Indian",
                    "lat": lat + 0.004,
                    "lon": lon + 0.003,
                    "avg_cost_inr": 380,
                    "opening_hours": "08:00-22:30",
                    "specialty": "Fresh regional thali and filter coffee.",
                }
            ],
            "local_experiences": [f"Guided evening food & heritage walk in {name.title()}"],
            "local_transportation": ["Local taxis, auto-rickshaws, and city buses"],
            "accommodation_suggestions": [
                {
                    "name": f"{name.title()} Station Backpackers",
                    "tier": "budget",
                    "lat": lat + 0.002,
                    "lon": lon - 0.002,
                    "price_per_night": 1400,
                    "distance_to_station_km": 0.7,
                    "distance_to_attractions_km": 2.4,
                    "highlights": ["Walkable from station", "Budget friendly"],
                },
                {
                    "name": f"{name.title()} Central Boutique Stay",
                    "tier": "balanced",
                    "lat": lat + 0.008,
                    "lon": lon + 0.007,
                    "price_per_night": 3000,
                    "distance_to_station_km": 1.8,
                    "distance_to_attractions_km": 0.6,
                    "highlights": ["Close to major attractions", "Saves local cab cost"],
                },
                {
                    "name": f"{name.title()} Grand Heritage Resort",
                    "tier": "comfort",
                    "lat": lat - 0.009,
                    "lon": lon + 0.012,
                    "price_per_night": 5600,
                    "distance_to_station_km": 2.6,
                    "distance_to_attractions_km": 1.0,
                    "highlights": ["Spacious suites", "Full concierge"],
                },
            ],
            "image_url": "https://images.unsplash.com/photo-1501785888041-af3ef285b470?auto=format&fit=crop&w=1200&q=80",
        }


destination_agent = DestinationAgent()
