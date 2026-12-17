import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.db_models import ResearchedDestination
from app.services.attraction_discovery_service import attraction_discovery_service
from app.services.attraction_ranking_service import attraction_ranking_service
from app.services.geo_clustering_service import geo_clustering_service
from app.services.review_analysis_service import review_analysis_service
from app.services.weather_service import get_weather_for_location

logger = logging.getLogger(__name__)
settings = get_settings()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _fetch_weather_sync(city_name: str, lat: float, lon: float) -> dict[str, Any]:
    try:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop and loop.is_running():
            # Inside active event loop (rare in sync thread): use OpenWeatherMap HTTP directly cleanly
            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(
                    lambda: asyncio.run(get_weather_for_location(city_name, lat=lat, lon=lon))
                ).result(timeout=6)
        return asyncio.run(get_weather_for_location(city_name, lat=lat, lon=lon))
    except Exception:
        return {
            "temp_c": 22.0,
            "condition": "Seasonal moderate",
            "humidity": 60,
            "source": "seasonal_fallback",
            "is_live": False,
        }


class DestinationResearchService:
    """
    Central Destination Intelligence Pipeline combining:
      Stage A: Geographic Region Identification
      Stage B: Multi-Source Attraction Discovery
      Stage C: Normalization & Deduplication
      Stage 3: Visitor Review Intelligence
      Stage 4: Multi-Signal Attraction Ranking (Popularity, Quality, Suitability)
      Stage 6A: Geographical Clustering
    With persistent SQLAlchemy cache (ResearchedDestination) and transparent provenance.
    """

    def research_destination(
        self,
        db: Session,
        destination_name: str,
        interests: Optional[list[str]] = None,
        budget_per_person: float = 15000.0,
        days: int = 4,
        travellers_count: int = 2,
        travel_date: Optional[str] = None,
        travel_party_type: str = "friends",
        accessibility_requirements: str = "",
        memory_signals: Optional[dict[str, Any]] = None,
        seeded_destination: Optional[Any] = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        slug = re.sub(r"[^a-z0-9]+", "-", destination_name.strip().lower()).strip("-")
        now = _utc_now()
        cached_row: Optional[ResearchedDestination] = None
        if not force_refresh:
            cached_row = (
                db.query(ResearchedDestination)
                .filter(ResearchedDestination.slug == slug)
                .first()
            )
            if cached_row and not (cached_row.attractions or []):
                cached_row = None
            # Invalidate poisoned legacy cache rows containing raw wikitext or non-attraction artifacts
            if cached_row is not None:
                rp_chk = cached_row.region_profile or {}
                ov_chk = str(rp_chk.get("overview") or "")
                stays_chk = rp_chk.get("accommodation_suggestions") or []
                attrs_chk = cached_row.attractions or []
                has_poisoned_markup = (
                    "thumb|" in ov_chk.lower()
                    or "| alt=" in " ".join(str(x) for x in rp_chk.get("local_transportation", [])).lower()
                    or any("{{" in str(s.get("name", "")) for s in stays_chk)
                    or any(
                        bad in str(a.get("name", "")).lower()
                        for a in attrs_chk
                        for bad in ("hospital", "medical mission", "summer clothes", "railway station")
                    )
                )
                if has_poisoned_markup:
                    cached_row = None
            if cached_row and cached_row.expires_at:
                exp = cached_row.expires_at
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
                if exp <= now:
                    cached_row = None

        if cached_row is not None:
            region_profile = dict(cached_row.region_profile or {})
            attractions_raw = list(cached_row.attractions or [])
            hidden_raw = list(cached_row.hidden_gems or [])
            restaurants = list(cached_row.restaurants or [])
            local_experiences = list(cached_row.local_experiences or [])
            unverified_rejected = list(region_profile.get("unverified_rejected") or [])
            provider_status = list(cached_row.providers_used or [])
            weather_summary = region_profile.get("weather_summary") or {}
            cache_hit = True
            retrieved_at = (
                cached_row.retrieval_timestamp.isoformat()
                if cached_row.retrieval_timestamp
                else now.isoformat()
            )
        else:
            cache_hit = False
            region_profile = attraction_discovery_service.identify_destination_region(
                destination_name
            )
            # If destination is in seeded DB table, enrich region profile & coordinates without overriding external discovery
            if seeded_destination is not None:
                region_profile.setdefault("state", seeded_destination.state)
                if seeded_destination.nearest_railway_station:
                    region_profile["nearest_railway_station"] = seeded_destination.nearest_railway_station
                if seeded_destination.station_code:
                    region_profile["station_code"] = seeded_destination.station_code

            lat = float(region_profile["latitude"])
            lon = float(region_profile["longitude"])
            weather_summary = _fetch_weather_sync(region_profile["canonical_name"], lat, lon)
            region_profile["weather_summary"] = weather_summary

            discovery = attraction_discovery_service.discover_attractions(
                region_profile=region_profile,
                interests=interests or [],
            )
            attractions_raw = list(discovery["attractions"])
            unverified_rejected = list(discovery["unverified_rejected"])
            provider_status = list(discovery["provider_status"])
            retrieved_at = discovery["retrieved_at"]

            # Merge seeded attractions if DB record exists so curated metadata & live research both benefit
            if seeded_destination is not None:
                seed_extras = [
                    {
                        "name": s["name"],
                        "category": s.get("category", "attraction"),
                        "lat": s.get("lat", lat),
                        "lon": s.get("lon", lon),
                        "opening_hours": s.get("opening_hours"),
                        "duration_mins": s.get("duration_mins", 90),
                        "cost_inr": s.get("cost_inr", 100),
                        "description": s.get("description", ""),
                        "source_name": "TripMind Curated Atlas",
                        "source_url": None,
                        "retrieved_at": retrieved_at,
                        "verification_status": "verified",
                        "confidence_level": "high",
                    }
                    for s in [*(seeded_destination.attractions or []), *(seeded_destination.hidden_gems or [])]
                ]
                attractions_raw, more_rej = attraction_discovery_service.normalize_and_deduplicate(
                    raw_candidates=[*attractions_raw, *seed_extras],
                    region_center=(lat, lon),
                )
                unverified_rejected.extend(more_rej)

            hidden_raw = [
                a
                for a in attractions_raw
                if any(
                    kw in f"{a.get('description', '')} {a.get('name', '')}".lower()
                    for kw in ("lesser-known", "unexplored", "less crowded", "offbeat", "quieter", "hidden")
                )
            ]
            restaurants = self._extract_food_and_cafes(
                attractions_raw=attractions_raw,
                region_profile=region_profile,
                seeded_destination=seeded_destination,
            )
            local_experiences = self._extract_local_experiences(
                attractions_raw=attractions_raw,
                region_profile=region_profile,
                seeded_destination=seeded_destination,
            )

            region_profile["unverified_rejected"] = unverified_rejected
            stays = self._extract_accommodation_options(
                region_profile=region_profile,
                seeded_destination=seeded_destination,
            )
            region_profile["accommodation_suggestions"] = stays

            # Persist in SQLAlchemy cache table ONLY when verified attractions were discovered (avoid caching transient offline failures)
            store_profile = {k: v for k, v in region_profile.items() if k != "wikivoyage_wikitext"}
            ttl = int(settings.DESTINATION_RESEARCH_CACHE_TTL_SECONDS or 86400)
            exp_dt = now + timedelta(seconds=ttl)
            if attractions_raw:
                try:
                    existing = (
                        db.query(ResearchedDestination)
                        .filter(ResearchedDestination.slug == slug)
                        .first()
                    )
                    if existing is None:
                        db.add(
                            ResearchedDestination(
                                slug=slug,
                                destination_name=region_profile["canonical_name"],
                                state=region_profile.get("state", ""),
                                country=region_profile.get("country", "India"),
                                latitude=lat,
                                longitude=lon,
                                region_profile=store_profile,
                                attractions=attractions_raw,
                                hidden_gems=hidden_raw,
                                restaurants=restaurants,
                                local_experiences=local_experiences,
                                nearby_excursions=region_profile.get("nearby_circuits", []),
                                providers_used=provider_status,
                                retrieval_timestamp=now,
                                expires_at=exp_dt,
                            )
                        )
                    else:
                        existing.destination_name = region_profile["canonical_name"]
                        existing.state = region_profile.get("state", "")
                        existing.country = region_profile.get("country", "India")
                        existing.latitude = lat
                        existing.longitude = lon
                        existing.region_profile = store_profile
                        existing.attractions = attractions_raw
                        existing.hidden_gems = hidden_raw
                        existing.restaurants = restaurants
                        existing.local_experiences = local_experiences
                        existing.nearby_excursions = region_profile.get("nearby_circuits", [])
                        existing.providers_used = provider_status
                        existing.retrieval_timestamp = now
                        existing.expires_at = exp_dt
                    db.commit()
                except Exception as exc:
                    db.rollback()
                    logger.warning("Could not persist researched destination cache for %s: %s", slug, exc)

        # Stage 3: Visitor Review Intelligence
        attractions_reviewed = review_analysis_service.analyze_batch(attractions_raw)

        # Stage 4: Multi-Signal Personal Ranking (recomputed live for current user & Hindsight)
        attractions_ranked = attraction_ranking_service.rank_attractions(
            attractions=attractions_reviewed,
            interests=interests,
            budget_per_person=budget_per_person,
            days=days,
            travellers_count=travellers_count,
            travel_date=travel_date,
            travel_party_type=travel_party_type,
            accessibility_requirements=accessibility_requirements,
            memory_signals=memory_signals,
        )

        # Stage 6A: Geo-clustering for day-circuit optimization
        lat = float(region_profile["latitude"])
        lon = float(region_profile["longitude"])
        clusters_res = geo_clustering_service.cluster_attractions(
            ranked_attractions=attractions_ranked,
            center_lat=lat,
            center_lon=lon,
        )

        # Compatibility fields for existing DestinationAgent & AccommodationAgent
        spots_for_itinerary = [
            {
                **a,
                "opening_hours": a.get("opening_hours") or "07:00-18:00",
                "opening_hours_verified": bool(a.get("opening_hours")),
                "match_score": a["personal_suitability_score"],
                "is_hidden_gem": a["importance_tier"] == "hidden_gem",
            }
            for a in attractions_ranked
        ]

        stays = region_profile.get("accommodation_suggestions") or self._extract_accommodation_options(
            region_profile=region_profile, seeded_destination=seeded_destination
        )
        # Separate public attractions & hidden gems cleanly for API consumers while preserving ranked lists
        ranked_hidden = [s for s in spots_for_itinerary if s.get("is_hidden_gem")]
        ranked_main = [s for s in spots_for_itinerary if not s.get("is_hidden_gem")]
        accessible_spots_count = sum(
            1
            for s in spots_for_itinerary
            if not (s.get("review_intelligence") or {}).get("has_access_caution")
        )

        return {
            "id": seeded_destination.id if seeded_destination else None,
            "slug": slug,
            "name": region_profile.get("canonical_name") or destination_name.title(),
            "destination_name": region_profile.get("canonical_name") or destination_name.title(),
            "state": region_profile.get("state") or "Regional Destination",
            "country": region_profile.get("country") or "India",
            "latitude": lat,
            "longitude": lon,
            "overview": region_profile.get("overview", ""),
            "nearest_railway_station": region_profile.get("nearest_railway_station") or f"{destination_name.title()} Station",
            "station_code": region_profile.get("station_code") or destination_name[:3].upper(),
            "best_time_to_visit": region_profile.get("best_time_to_visit") or "October to March",
            "recommended_duration": f"{max(3, min(5, days))}–{max(4, min(6, days + 1))} days",
            "avg_daily_budget_inr": seeded_destination.avg_daily_budget_inr if seeded_destination else 3000,
            "weather_summary": weather_summary,
            "nearby_circuits": region_profile.get("nearby_circuits", []),
            "local_transportation": region_profile.get("local_transportation", []),
            "accommodation_suggestions": stays,
            "restaurants": restaurants,
            "local_experiences": local_experiences,
            "image_url": (
                seeded_destination.image_url
                if seeded_destination
                else self._select_contextual_hero_image(region_profile)
            ),
            # Research Pipeline Structured Artifacts + Unified Attraction Lists
            "attractions": ranked_main[:16] if ranked_main else spots_for_itinerary[:12],
            "hidden_gems": ranked_hidden[:8],
            "accessible_spots_count": accessible_spots_count,
            "cache_hit": cache_hit,
            "retrieved_at": retrieved_at,
            "provider_status": provider_status,
            "identification_sources": region_profile.get("identification_sources", []),
            "attractions_ranked": attractions_ranked,
            "geo_clusters": clusters_res["clusters"],
            "unverified_rejected": unverified_rejected,
            "spots_ranked": spots_for_itinerary,
        }

    def _infer_cuisine_label(self, dest_name: str, region_profile: dict[str, Any], text_blob: str = "") -> str:
        blob = f"{dest_name} {region_profile.get('state', '')} {region_profile.get('overview', '')} {text_blob}".lower()
        if any(k in blob for k in ("beach", "cliff", "kerala", "coastal", "sea", "konkan", "varkala", "goa", "pondicherry")):
            return "Coastal Seafood & Local Cafe"
        if any(k in blob for k in ("tribal", "araku", "bamboo chicken")):
            return "Regional & Tribal Cuisine"
        if any(k in blob for k in ("himachal", "manali", "shimla", "darjeeling", "himalayan")):
            return "Himalayan & Cafe Dining"
        if any(k in blob for k in ("rajasthan", "jaipur", "udaipur", "haveli")):
            return "Heritage Regional Dining"
        if any(k in blob for k in ("hills", "coffee", "tea", "ooty", "munnar", "coorg")):
            return "Estate Kitchen & Local Cafe"
        return f"{region_profile.get('state') or 'Regional'} Indian Dining"

    @staticmethod
    def _truncate_clean(text: str, limit: int = 160) -> str:
        cleaned = re.sub(r"\s+", " ", (text or "").strip())
        if len(cleaned) <= limit:
            return cleaned
        cut = cleaned[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
        return f"{cut}..." if cut else f"{cleaned[:limit]}..."

    def _extract_food_and_cafes(
        self,
        attractions_raw: list[dict[str, Any]],
        region_profile: dict[str, Any],
        seeded_destination: Optional[Any],
    ) -> list[dict[str, Any]]:
        if seeded_destination and seeded_destination.restaurants:
            return list(seeded_destination.restaurants)

        lat, lon = float(region_profile["latitude"]), float(region_profile["longitude"])
        dest_name = region_profile["canonical_name"]
        foods: list[dict[str, Any]] = []
        seen_food_names: set[str] = set()

        for idx, a in enumerate(attractions_raw):
            name_raw = str(a.get("name") or "").strip()
            name_l = name_raw.lower()
            desc_l = str(a.get("description") or "").lower()
            is_actual_eatery = a.get("category") == "food" or any(
                k in name_l for k in ("coffee house", "bamboo chicken", "kitchen", "restaurant", "cafe", "dining", "bistro", "bakery", "eatery", "tiffin", "lounge")
            )
            is_scenic_landmark = any(
                k in name_l
                for k in (
                    "waterfall",
                    "hills",
                    "caves",
                    "peak",
                    "garden",
                    "museum",
                    "reservoir",
                    "beach",
                    "cliff",
                    "lake",
                    "temple",
                    "fort",
                    "railway",
                    "station",
                    "hospital",
                    "college",
                )
            )
            if is_actual_eatery and not is_scenic_landmark:
                # Rename bare dish entries cleanly so itinerary never schedules "Lunch: Bamboo Chicken"
                display_name = (
                    f"{dest_name} Traditional Bamboo Chicken Kitchen"
                    if name_l in {"bamboo chicken", "araku bamboo chicken"}
                    else name_raw
                )
                if display_name.lower() in seen_food_names:
                    continue
                a_lat, a_lon = a.get("lat"), a.get("lon")
                use_lat = float(a_lat) if a_lat is not None else lat + 0.0025 * ((idx % 4) + 1)
                use_lon = float(a_lon) if a_lon is not None else lon + 0.0025 * ((idx % 3) + 1)
                # Clamp dining spot within 5 km central town radius if outside
                from app.services.geo_service import haversine_km
                if haversine_km(lat, lon, use_lat, use_lon) > 6.0:
                    use_lat = lat + 0.004 * ((idx % 3) + 1)
                    use_lon = lon + 0.003 * ((idx % 3) + 1)
                seen_food_names.add(display_name.lower())
                foods.append(
                    {
                        "name": display_name,
                        "cuisine": self._infer_cuisine_label(dest_name, region_profile, f"{name_raw} {desc_l}"),
                        "lat": use_lat,
                        "lon": use_lon,
                        "avg_cost_inr": int(a.get("cost_inr") or 340),
                        "opening_hours": a.get("opening_hours") or "09:00-22:00",
                        "specialty": self._truncate_clean(
                            a.get("description") or f"Popular dining & regional flavors in {dest_name}.",
                            155,
                        ),
                        "source_name": a.get("source_name", "Travel Guide"),
                    }
                )
        wv_txt = region_profile.get("wikivoyage_wikitext") or ""
        if "bamboo chicken" in wv_txt.lower() and not any("bamboo chicken" in f["name"].lower() for f in foods):
            foods.append(
                {
                    "name": f"{dest_name} Traditional Bamboo Chicken Kitchen",
                    "cuisine": "Regional & Tribal Grill",
                    "lat": lat + 0.004,
                    "lon": lon + 0.004,
                    "avg_cost_inr": 350,
                    "opening_hours": "11:00-21:30",
                    "specialty": "Bamboo-smoked chicken documented in Wikivoyage Eat guide for the region.",
                    "source_name": "Wikivoyage",
                }
            )
        if "coffee house" in wv_txt.lower() and not any("coffee house" in f["name"].lower() for f in foods):
            foods.append(
                {
                    "name": f"{dest_name} Coffee House & Cafe",
                    "cuisine": "Local Coffee & South Indian",
                    "lat": lat - 0.003,
                    "lon": lon + 0.003,
                    "avg_cost_inr": 240,
                    "opening_hours": "08:00-21:00",
                    "specialty": "Fresh estate-brewed regional coffee and tiffin documented in Wikivoyage Drink section.",
                    "source_name": "Wikivoyage",
                }
            )
        if not foods:
            foods.append(
                {
                    "name": f"{dest_name} Central Town Kitchen",
                    "cuisine": self._infer_cuisine_label(dest_name, region_profile),
                    "lat": lat + 0.004,
                    "lon": lon + 0.003,
                    "avg_cost_inr": 360,
                    "opening_hours": "08:30-22:00",
                    "specialty": f"Local regional meals and fresh cafe fare near {dest_name} center (estimate).",
                    "source_name": "Regional estimate",
                }
            )
        return foods[:6]

    def _extract_local_experiences(
        self,
        attractions_raw: list[dict[str, Any]],
        region_profile: dict[str, Any],
        seeded_destination: Optional[Any],
    ) -> list[str]:
        if seeded_destination and seeded_destination.local_experiences:
            return list(seeded_destination.local_experiences)
        exps = [
            f"{a['name']} ({a.get('source_name', 'Verified guide')})"
            for a in attractions_raw
            if a.get("category") in {"local_experience", "shopping", "food"}
        ]
        return exps[:6] or [f"Local artisanal & scenic trail exploration in {region_profile['canonical_name']}"]

    def _extract_accommodation_options(
        self,
        region_profile: dict[str, Any],
        seeded_destination: Optional[Any],
    ) -> list[dict[str, Any]]:
        if seeded_destination and seeded_destination.accommodation_suggestions:
            return list(seeded_destination.accommodation_suggestions)

        lat, lon = float(region_profile["latitude"]), float(region_profile["longitude"])
        dest = region_profile["canonical_name"]
        wv_txt = region_profile.get("wikivoyage_wikitext") or ""

        # Extract real stay names cleanly from BOTH {{sleep|name=...}} templates (single/multiline) & prose bullets
        sleep_names: list[str] = []
        seen_sleep: set[str] = set()
        sleep_m = re.search(r"==\s*Sleep\s*==(.+?)(?=\n==[^=]|$)", wv_txt, re.DOTALL | re.IGNORECASE)
        if sleep_m:
            sleep_sec = sleep_m.group(1)
            # 1. Structured {{sleep|...}} templates
            for tpl_m in re.finditer(r"\{\{sleep\s*\|(.*?)\}\}", sleep_sec, re.DOTALL | re.IGNORECASE):
                body = tpl_m.group(1)
                nm_m = re.search(r"(?:^|\|)\s*name\s*=\s*([^|\n}]+)", body, re.IGNORECASE)
                if nm_m:
                    raw_nm = re.sub(r"\[\[([^|\]]+\|)?([^\]]+)\]\]", r"\2", nm_m.group(1))
                    clean_nm = re.sub(r"'''?", "", raw_nm).strip(" .,:;-|")
                    if 3 < len(clean_nm) < 65 and "{{" not in clean_nm and clean_nm.lower() not in seen_sleep:
                        seen_sleep.add(clean_nm.lower())
                        sleep_names.append(clean_nm)

            # 2. Strip templates before scanning plain markdown bullets
            sleep_plain = re.sub(r"\{\{.*?\}\}", "", sleep_sec, flags=re.DOTALL)
            for ln in sleep_plain.splitlines():
                ln_s = ln.strip()
                if ln_s.startswith("*"):
                    bold_m = re.search(r"'''([^']{4,65})'''", ln_s)
                    candidate = bold_m.group(1) if bold_m else re.split(r"[,:(–—]", ln_s.lstrip("*").strip())[0]
                    candidate = re.sub(r"\[\[([^|\]]+\|)?([^\]]+)\]\]", r"\2", candidate)
                    candidate = re.sub(r"https?://\S+", "", candidate).strip(" .,:;-|{}")
                    if (
                        3 < len(candidate) < 60
                        and "{{" not in candidate
                        and "alt=" not in candidate.lower()
                        and "budget" not in candidate.lower()
                        and "splurge" not in candidate.lower()
                        and candidate.lower() not in seen_sleep
                    ):
                        seen_sleep.add(candidate.lower())
                        sleep_names.append(candidate)

        is_coastal = any(k in f"{dest} {region_profile.get('overview', '')}".lower() for k in ("beach", "cliff", "coastal", "varkala", "goa", "pondicherry"))
        fallback_budget = f"{dest} Cliffside Hostel & Guesthouse" if is_coastal else f"{dest} Backcountry Homestay"
        fallback_balanced = f"{dest} Central Boutique Stay" if is_coastal else f"{dest} Valley Boutique Retreat"
        fallback_comfort = f"{dest} Seafront Heritage Resort" if is_coastal else f"{dest} Hill Heritage Resort"

        budget_name = sleep_names[0] if len(sleep_names) >= 1 else fallback_budget
        balanced_name = sleep_names[1] if len(sleep_names) >= 2 else fallback_balanced
        comfort_name = sleep_names[2] if len(sleep_names) >= 3 else fallback_comfort

        # Guarantee all 3 tier names are unique
        if balanced_name.lower() == budget_name.lower():
            balanced_name = fallback_balanced
        if comfort_name.lower() in {budget_name.lower(), balanced_name.lower()}:
            comfort_name = fallback_comfort

        return [
            {
                "name": budget_name,
                "tier": "budget",
                "lat": lat + 0.003,
                "lon": lon - 0.003,
                "price_per_night": 1400,
                "distance_to_station_km": 0.9,
                "distance_to_attractions_km": 2.1,
                "highlights": [
                    "Wikivoyage Sleep listing · rates are seasonal estimates" if len(sleep_names) >= 1 else "Estimated tier rate · live hotel rates unavailable",
                    "Budget friendly",
                ],
                "amenities": ["Free Wi-Fi", "24h Check-in", "Locker Storage"],
                "data_source": "wikivoyage_sleep_estimate" if len(sleep_names) >= 1 else "demo_estimate",
            },
            {
                "name": balanced_name,
                "tier": "balanced",
                "lat": lat + 0.008,
                "lon": lon + 0.006,
                "price_per_night": 3000,
                "distance_to_station_km": 1.6,
                "distance_to_attractions_km": 0.8,
                "highlights": [
                    "Wikivoyage Sleep listing · rates are seasonal estimates" if len(sleep_names) >= 2 else "Estimated tier rate · live hotel rates unavailable",
                    "Convenient central access",
                ],
                "amenities": ["Free Wi-Fi", "Breakfast Included", "Step-free ground rooms"],
                "data_source": "wikivoyage_sleep_estimate" if len(sleep_names) >= 2 else "demo_estimate",
            },
            {
                "name": comfort_name,
                "tier": "comfort",
                "lat": lat - 0.011,
                "lon": lon + 0.014,
                "price_per_night": 5400,
                "distance_to_station_km": 2.8,
                "distance_to_attractions_km": 1.4,
                "highlights": [
                    "Wikivoyage Sleep listing · rates are seasonal estimates" if len(sleep_names) >= 3 else "Estimated tier rate · live hotel rates unavailable",
                    "Spacious scenic setting",
                ],
                "amenities": ["Free Wi-Fi", "Breakfast Included", "Elevator / Accessible rooms", "Travel Desk"],
                "data_source": "wikivoyage_sleep_estimate" if len(sleep_names) >= 3 else "demo_estimate",
            },
        ]

    @staticmethod
    def _select_contextual_hero_image(region_profile: dict[str, Any]) -> str:
        blob = f"{region_profile.get('canonical_name', '')} {region_profile.get('state', '')} {region_profile.get('overview', '')}".lower()
        if any(k in blob for k in ("beach", "cliff", "coastal", "sea", "island", "backwater", "varkala", "gokarna", "alleppey")):
            return "https://images.unsplash.com/photo-1610817201767-793a9130ce07?auto=format&fit=crop&w=1200&q=80"
        if any(k in blob for k in ("palace", "fort", "temple", "heritage", "haveli", "varanasi", "ghat", "museum")):
            return "https://images.unsplash.com/photo-1542314831-068cd1dbfeeb?auto=format&fit=crop&w=1200&q=80"
        if any(k in blob for k in ("tea", "estate", "plantation", "hills", "valley", "coffee", "waterfall", "araku", "shimla", "darjeeling")):
            return "https://images.unsplash.com/photo-1506744038136-46273834b3fb?auto=format&fit=crop&w=1200&q=80"
        return "https://images.unsplash.com/photo-1501785888041-af3ef285b470?auto=format&fit=crop&w=1200&q=80"


destination_research_service = DestinationResearchService()
