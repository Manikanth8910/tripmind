from __future__ import annotations

import itertools
import re
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.agents.accommodation_agent import accommodation_agent
from app.agents.budget_agent import BudgetAgent
from app.agents.destination_agent import DESTINATION_INTEL_META, destination_agent
from app.agents.reality_checker import reality_checker
from app.models.db_models import Destination, ResearchedDestination
from app.services.geo_service import (
    estimate_travel_minutes,
    haversine_km,
    lookup_city,
    recommend_local_transport,
)
from app.services.itinerary_coverage_service import itinerary_coverage_service

_HILL_COAST_FOREST_KEYWORDS = (
    "ooty",
    "munnar",
    "manali",
    "coorg",
    "araku",
    "dandeli",
    "chikmagalur",
    "jog",
    "wayanad",
    "kodaikanal",
    "shimla",
    "darjeeling",
    "western ghats",
    "ghats",
)


def _mins_to_hhmm(mins: int) -> str:
    clamped = max(0, min(23 * 60 + 55, int(mins)))
    return f"{clamped // 60:02d}:{clamped % 60:02d}"


def _parse_hhmm(val: str) -> Optional[int]:
    try:
        clean = str(val).strip().split(" ")[0].split("T")[-1][:5]
        h, m = clean.split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return None


def _parse_recommended_days_range(label: str) -> int:
    nums = [int(x) for x in re.findall(r"\d+", str(label or ""))]
    if len(nums) >= 2:
        return max(1, min(7, round((nums[0] + nums[1]) / 2)))
    if len(nums) == 1:
        return max(1, min(7, nums[0]))
    return 2


def _terrain_for(dest_name: str, overview: str = "") -> str:
    blob = f"{dest_name} {overview}".lower()
    return "hill" if any(k in blob for k in _HILL_COAST_FOREST_KEYWORDS) else "urban"


class MultiDestinationService:
    """
    Coordinates multi-stop circuit routing, route sequence suggestions, per-destination previews,
    unified day-wise timeline synthesis, zero-double-counting combined budgets, and stop regeneration.
    """

    def resolve_place_coords(self, db: Session, name: str) -> dict[str, Any]:
        clean = name.strip()
        dest_row = (
            db.query(Destination)
            .filter(Destination.name.ilike(clean))
            .first()
        )
        if dest_row is None:
            dest_row = (
                db.query(Destination)
                .filter(Destination.name.ilike(f"%{clean}%"))
                .first()
            )
        if dest_row is not None:
            return {
                "name": dest_row.name,
                "lat": float(dest_row.latitude),
                "lon": float(dest_row.longitude),
                "state": dest_row.state,
                "country": dest_row.country,
                "nearest_railway_station": dest_row.nearest_railway_station,
                "station_code": dest_row.station_code,
                "avg_daily_budget_inr": int(dest_row.avg_daily_budget_inr or 3000),
                "image_url": dest_row.image_url,
                "seeded": True,
            }

        city = lookup_city(clean)
        if city:
            return {
                "name": clean.title(),
                "lat": float(city["lat"]),
                "lon": float(city["lon"]),
                "state": "India",
                "country": "India",
                "nearest_railway_station": city.get("station", f"{clean.title()} Station"),
                "station_code": city.get("code", clean[:3].upper()),
                "avg_daily_budget_inr": 2900,
                "image_url": None,
                "seeded": False,
            }

        slug = re.sub(r"[^a-z0-9]+", "-", clean.lower()).strip("-")
        cached = (
            db.query(ResearchedDestination)
            .filter(ResearchedDestination.slug == slug)
            .first()
        )
        if cached is not None:
            return {
                "name": cached.destination_name or clean.title(),
                "lat": float(cached.latitude),
                "lon": float(cached.longitude),
                "state": cached.state or "India",
                "country": cached.country or "India",
                "nearest_railway_station": (cached.region_profile or {}).get(
                    "nearest_railway_station", f"{clean.title()} Station"
                ),
                "station_code": (cached.region_profile or {}).get("station_code", clean[:3].upper()),
                "avg_daily_budget_inr": 3000,
                "image_url": None,
                "seeded": False,
            }

        # Fallback to live research identification if unknown offline
        try:
            res = destination_agent.resolve_destination(db=db, destination_name=clean)
            return {
                "name": res.get("name") or clean.title(),
                "lat": float(res.get("latitude") or 15.0),
                "lon": float(res.get("longitude") or 75.5),
                "state": res.get("state") or "India",
                "country": res.get("country") or "India",
                "nearest_railway_station": res.get("nearest_railway_station") or f"{clean.title()} Station",
                "station_code": res.get("station_code") or clean[:3].upper(),
                "avg_daily_budget_inr": int(res.get("avg_daily_budget_inr") or 3000),
                "image_url": res.get("image_url"),
                "seeded": False,
            }
        except Exception:
            return {
                "name": clean.title(),
                "lat": 14.8,
                "lon": 74.6,
                "state": "India",
                "country": "India",
                "nearest_railway_station": f"{clean.title()} Station",
                "station_code": clean[:3].upper(),
                "avg_daily_budget_inr": 2900,
                "image_url": None,
                "seeded": False,
            }

    def estimate_intercity_leg(
        self,
        leg_index: int,
        from_name: str,
        to_name: str,
        from_coords: dict[str, Any],
        to_coords: dict[str, Any],
        travellers: int = 2,
        is_return_leg: bool = False,
    ) -> dict[str, Any]:
        gc_km = haversine_km(
            float(from_coords["lat"]),
            float(from_coords["lon"]),
            float(to_coords["lat"]),
            float(to_coords["lon"]),
        )
        # Apply realistic Indian road/rail winding multiplier (1.22x great-circle)
        est_km = round(max(12.0, gc_km * 1.22), 1)
        if est_km <= 80:
            avg_speed = 38.0
            buffer_h = 0.25
        elif est_km <= 220:
            avg_speed = 44.0
            buffer_h = 0.35
        elif est_km <= 450:
            avg_speed = 52.0
            buffer_h = 0.5
        else:
            avg_speed = 58.0
            buffer_h = 0.75

        est_hours = round(max(0.6, est_km / avg_speed + buffer_h), 1)
        if est_km <= 185:
            mode = "road_or_local_rail"
            mode_label = "Cab / Intercity Coach or Coastal Rail (Estimate)"
            # Shared vehicle OR per-pax highway coach mix
            vehicles = max(1, (travellers + 3) // 4)
            est_fare_total = round(max(850.0, est_km * 16.5 * vehicles), 2)
        elif est_km <= 440:
            mode = "regional_rail_or_coach"
            mode_label = "Express Rail / Overnight Sleeper Coach (Estimate)"
            est_fare_total = round(max(450.0, est_km * 2.35) * travellers, 2)
        else:
            mode = "mainline_rail_or_air"
            mode_label = "Overnight Mail/Express Rail or Regional Flight (Estimate)"
            est_fare_total = round(max(780.0, est_km * 2.15) * travellers, 2)

        return {
            "leg_index": leg_index,
            "from_name": from_name,
            "to_name": to_name,
            "from_lat": round(float(from_coords["lat"]), 5),
            "from_lon": round(float(from_coords["lon"]), 5),
            "to_lat": round(float(to_coords["lat"]), 5),
            "to_lon": round(float(to_coords["lon"]), 5),
            "distance_km": est_km,
            "estimated_hours": est_hours,
            "recommended_mode": mode,
            "mode_label": mode_label,
            "estimated_fare_total": est_fare_total,
            "is_estimate": True,
            "is_return_leg": is_return_leg,
            "is_long_transit_warning": bool(est_hours >= 7.5 or est_km >= 420),
            "provider_note": "Estimated route geometry & fare band (not a live carrier timetable).",
        }

    def compute_route_and_optimization(
        self,
        origin_name: str,
        origin_coords: dict[str, Any],
        stop_metas: list[dict[str, Any]],
        return_to_origin: bool = True,
        travellers: int = 2,
    ) -> dict[str, Any]:
        """Compute current ordered route metrics and optimal stop sequence without mutating caller order."""
        if not stop_metas:
            return {
                "route_segments": [],
                "total_distance_km": 0.0,
                "total_travel_hours": 0.0,
                "suggested_optimized_order": [],
                "optimized_distance_km": 0.0,
                "optimized_travel_hours": 0.0,
                "optimization_saves_km": 0.0,
                "optimization_saves_hours": 0.0,
                "is_already_optimal": True,
                "impractical_warnings": [],
            }

        def _score_sequence(seq: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], float, float]:
            segs: list[dict[str, Any]] = []
            prev_n = origin_name
            prev_c = origin_coords
            for i, s in enumerate(seq):
                leg = self.estimate_intercity_leg(
                    leg_index=i,
                    from_name=prev_n,
                    to_name=s["name"],
                    from_coords=prev_c,
                    to_coords=s["coords"],
                    travellers=travellers,
                    is_return_leg=False,
                )
                segs.append(leg)
                prev_n = s["name"]
                prev_c = s["coords"]
            if return_to_origin and seq:
                ret_leg = self.estimate_intercity_leg(
                    leg_index=len(segs),
                    from_name=prev_n,
                    to_name=origin_name,
                    from_coords=prev_c,
                    to_coords=origin_coords,
                    travellers=travellers,
                    is_return_leg=True,
                )
                segs.append(ret_leg)
            tot_km = round(sum(l["distance_km"] for l in segs), 1)
            tot_h = round(sum(l["estimated_hours"] for l in segs), 1)
            return segs, tot_km, tot_h

        current_segs, current_km, current_h = _score_sequence(stop_metas)

        # Optimize sequence starting from origin_coords
        n = len(stop_metas)
        best_seq = list(stop_metas)
        best_km = current_km
        best_h = current_h

        if 2 <= n <= 7:
            for perm in itertools.permutations(stop_metas):
                _, p_km, p_h = _score_sequence(list(perm))
                if p_km + 0.5 < best_km:
                    best_km = p_km
                    best_h = p_h
                    best_seq = list(perm)
        elif n > 7:
            rem = list(stop_metas)
            nn_seq: list[dict[str, Any]] = []
            cur_c = origin_coords
            while rem:
                nxt_idx = min(
                    range(len(rem)),
                    key=lambda idx: haversine_km(
                        float(cur_c["lat"]),
                        float(cur_c["lon"]),
                        float(rem[idx]["coords"]["lat"]),
                        float(rem[idx]["coords"]["lon"]),
                    ),
                )
                chosen = rem.pop(nxt_idx)
                nn_seq.append(chosen)
                cur_c = chosen["coords"]
            _, best_km, best_h = _score_sequence(nn_seq)
            best_seq = nn_seq

        saves_km = round(max(0.0, current_km - best_km), 1)
        saves_hours = round(max(0.0, current_h - best_h), 1)
        suggested_names = [s["name"] for s in best_seq]
        current_names = [s["name"] for s in stop_metas]
        already_optimal = (suggested_names == current_names) or saves_km < 12.0

        warnings: list[str] = []
        for idx, seg in enumerate(current_segs):
            if seg["is_long_transit_warning"]:
                warnings.append(
                    f"Long transit leg ({seg['from_name']} → {seg['to_name']}: ~{seg['distance_km']} km, ~{seg['estimated_hours']}h est.). Consider overnight rail/flight or an intermediate halt."
                )
            if not seg["is_return_leg"] and idx < len(stop_metas):
                s_days = int(stop_metas[idx].get("days") or 1)
                if s_days == 1 and seg["estimated_hours"] >= 4.5:
                    warnings.append(
                        f"Tight pace at {stop_metas[idx]['name']}: ~{seg['estimated_hours']}h transit arrives on a 1-day stay, leaving limited local sightseeing time."
                    )

        return {
            "route_segments": current_segs,
            "total_distance_km": current_km,
            "total_travel_hours": current_h,
            "suggested_optimized_order": current_names if already_optimal else suggested_names,
            "optimized_distance_km": current_km if already_optimal else best_km,
            "optimized_travel_hours": current_h if already_optimal else best_h,
            "optimization_saves_km": 0.0 if already_optimal else saves_km,
            "optimization_saves_hours": 0.0 if already_optimal else saves_hours,
            "is_already_optimal": already_optimal,
            "impractical_warnings": warnings,
        }

    def build_route_preview(
        self,
        db: Session,
        origin: str,
        stops: list[dict[str, Any]],
        return_to_origin: bool = True,
        travellers_count: int = 2,
        budget_per_person: float = 15000.0,
        start_date: Optional[str] = None,
        accommodation_preference: str = "balanced",
        interests: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        origin_clean = origin.strip() or "Hyderabad"
        origin_coords = self.resolve_place_coords(db, origin_clean)
        stop_metas: list[dict[str, Any]] = []
        stop_previews: list[dict[str, Any]] = []

        for idx, st in enumerate(stops):
            dest_raw = str(st.get("destination") or "").strip()
            days_alloc = max(1, int(st.get("days") or 2))
            stay_pref = st.get("stay_preference") or accommodation_preference
            notes = str(st.get("notes") or "")

            res = destination_agent.resolve_destination(
                db=db,
                destination_name=dest_raw,
                interests=interests or [],
                budget_per_person=budget_per_person,
                days=days_alloc,
                travellers_count=travellers_count,
                travel_date=start_date,
            )
            stay_opts = accommodation_agent.select_options(
                destination_data=res,
                days=max(2, days_alloc + 1),
                travellers=travellers_count,
                preference=stay_pref,
            )
            slug = re.sub(r"[^a-z0-9]+", "-", (res.get("name") or dest_raw).lower()).strip("-")
            rec_range = (
                DESTINATION_INTEL_META.get(slug, {}).get("recommended_days")
                or res.get("recommended_duration")
                or "2–3 days"
            )
            suggested_days = _parse_recommended_days_range(rec_range)
            coords = {
                "lat": float(res.get("latitude") or 15.0),
                "lon": float(res.get("longitude") or 75.5),
            }
            canonical_name = res.get("name") or dest_raw.title()
            stop_metas.append(
                {
                    "name": canonical_name,
                    "days": days_alloc,
                    "coords": coords,
                }
            )
            best_stay = (stay_opts.get("by_tier") or {}).get(stay_pref) or stay_opts.get("recommended") or {}
            avg_daily = int(res.get("avg_daily_budget_inr") or 2900)
            stop_previews.append(
                {
                    "stop_index": idx,
                    "destination": canonical_name,
                    "state": res.get("state") or "India",
                    "country": res.get("country") or "India",
                    "days": days_alloc,
                    "suggested_days": suggested_days,
                    "recommended_duration": rec_range,
                    "latitude": coords["lat"],
                    "longitude": coords["lon"],
                    "nearest_railway_station": res.get("nearest_railway_station") or f"{canonical_name} Station",
                    "station_code": res.get("station_code") or canonical_name[:3].upper(),
                    "image_url": res.get("image_url"),
                    "overview": res.get("overview") or f"Explore key highlights, food, and local routes in {canonical_name}.",
                    "best_time_to_visit": res.get("best_time_to_visit") or "October to March",
                    "stay_preference": stay_pref,
                    "notes": notes,
                    "recommended_accommodation": best_stay,
                    "accommodation_options": stay_opts.get("options") or [],
                    "top_attractions": (res.get("spots_ranked") or [])[:6],
                    "local_experiences": (res.get("local_experiences") or [])[:4],
                    "local_transportation": (res.get("local_transportation") or [])[:3],
                    "estimated_daily_budget_inr": avg_daily,
                    "estimated_stop_total_inr": round(avg_daily * days_alloc * travellers_count, 2),
                }
            )

        route_info = self.compute_route_and_optimization(
            origin_name=origin_coords.get("name") or origin_clean.title(),
            origin_coords=origin_coords,
            stop_metas=stop_metas,
            return_to_origin=return_to_origin,
            travellers=travellers_count,
        )

        # Suggest nearby companion destinations not already in stops
        selected_lower = {s["destination"].strip().lower() for s in stop_previews}
        if stop_previews:
            avg_lat = sum(s["latitude"] for s in stop_previews) / len(stop_previews)
            avg_lon = sum(s["longitude"] for s in stop_previews) / len(stop_previews)
        else:
            avg_lat, avg_lon = float(origin_coords["lat"]), float(origin_coords["lon"])

        companions: list[dict[str, Any]] = []
        for d in db.query(Destination).all():
            if d.name.strip().lower() in selected_lower:
                continue
            dist_from_circuit = haversine_km(avg_lat, avg_lon, d.latitude, d.longitude)
            companions.append(
                {
                    "name": d.name,
                    "state": d.state,
                    "tagline": d.tagline,
                    "distance_from_circuit_km": round(dist_from_circuit * 1.22, 1),
                    "recommended_days": (DESTINATION_INTEL_META.get(d.slug, {}).get("recommended_days") or "2–3 days"),
                    "avg_daily_budget_inr": d.avg_daily_budget_inr,
                    "categories": (d.categories or [])[:3],
                    "image_url": d.image_url,
                }
            )
        companions.sort(key=lambda c: c["distance_from_circuit_km"])

        total_days = sum(s["days"] for s in stop_previews)
        intercity_fare_est = round(sum(l["estimated_fare_total"] for l in route_info["route_segments"]), 2)
        stay_and_local_est = round(sum(s["estimated_stop_total_inr"] for s in stop_previews), 2)

        return {
            "origin": origin_coords.get("name") or origin_clean.title(),
            "origin_coords": {
                "lat": round(float(origin_coords["lat"]), 5),
                "lon": round(float(origin_coords["lon"]), 5),
            },
            "return_to_origin": return_to_origin,
            "total_days": total_days,
            "stops": stop_previews,
            "recommended_companion_destinations": companions[:4],
            "estimated_intercity_transport_total": intercity_fare_est,
            "estimated_combined_trip_total": round(intercity_fare_est + stay_and_local_est, 2),
            **route_info,
        }

    def generate_stop_items(
        self,
        stop_index: int,
        total_stops: int,
        stop_name: str,
        start_day: int,
        stop_days: int,
        dest_data: dict[str, Any],
        stay_option: dict[str, Any],
        tier: str,
        travel_pace: str,
        travellers_count: int,
        inbound_segment: Optional[dict[str, Any]],
        outbound_segment: Optional[dict[str, Any]],
        selected_transport_option: Optional[dict[str, Any]] = None,
        return_to_origin: bool = True,
        origin_name: str = "Origin",
        exclude_titles: Optional[set[str]] = None,
    ) -> list[dict[str, Any]]:
        """Generate geographically ordered, conflict-free daily items for one stop across [start_day..start_day+stop_days-1]."""
        used = {t.lower() for t in (exclude_titles or set())}
        dest_lat = float(dest_data.get("latitude") or 15.0)
        dest_lon = float(dest_data.get("longitude") or 75.0)
        stay_lat = float((stay_option or {}).get("lat") or dest_lat)
        stay_lon = float((stay_option or {}).get("lon") or dest_lon)
        stay_name = (stay_option or {}).get("name") or f"{stop_name} Stay"
        terrain = _terrain_for(stop_name, dest_data.get("overview", ""))

        spots = [
            s
            for s in (dest_data.get("spots_ranked") or [])
            if str(s.get("name", "")).lower() not in used
        ]
        restaurants = list(dest_data.get("restaurants") or [])
        rest_idx = 0
        items: list[dict[str, Any]] = []

        pace_cap = {"relaxed": 2, "moderate": 3, "packed": 4}.get(travel_pace, 3)
        if tier == "comfort" and pace_cap > 3:
            pace_cap = 3

        def _next_spot() -> Optional[dict[str, Any]]:
            for idx, s in enumerate(spots):
                if str(s.get("name", "")).lower() not in used:
                    used.add(str(s.get("name", "")).lower())
                    return spots.pop(idx)
            return None

        def _append_sightseeing_block(
            day_num: int,
            order_idx: int,
            slot_start: int,
            slot_end: int,
            prev_lat: float,
            prev_lon: float,
        ) -> tuple[int, float, float, Optional[dict[str, Any]]]:
            spot = _next_spot()
            if not spot:
                return order_idx, prev_lat, prev_lon, None
            s_lat = spot.get("lat")
            s_lon = spot.get("lon")
            dist_km = (
                haversine_km(prev_lat, prev_lon, float(s_lat), float(s_lon))
                if s_lat is not None and s_lon is not None
                else 1.8
            )
            t_mins = estimate_travel_minutes(dist_km, terrain=terrain)
            rec = recommend_local_transport(
                dist_km, travellers=travellers_count, budget_tier=tier, terrain=terrain
            )
            return (
                order_idx + 1,
                float(s_lat) if s_lat is not None else prev_lat,
                float(s_lon) if s_lon is not None else prev_lon,
                {
                    "day_number": day_num,
                    "order_index": order_idx,
                    "destination_name": stop_name,
                    "title": spot["name"],
                    "category": spot.get("category", "attraction"),
                    "location_name": spot["name"],
                    "latitude": s_lat,
                    "longitude": s_lon,
                    "start_time": _mins_to_hhmm(slot_start),
                    "end_time": _mins_to_hhmm(slot_end),
                    "opening_hours": spot.get("opening_hours") or "07:00-18:30",
                    "duration_mins": max(30, slot_end - slot_start),
                    "distance_from_prev_km": dist_km,
                    "travel_duration_mins": t_mins,
                    "transport_suggestion": rec["recommended_label"],
                    "estimated_cost": float(spot.get("cost_inr") or 0),
                    "info_url": spot.get("source_url"),
                    "notes": spot.get("description") or f"Recommended highlight in {stop_name}.",
                    "source_meta": {
                        "destination_name": stop_name,
                        "stop_index": stop_index,
                        "source_name": spot.get("source_name") or "TripMind Destination Research",
                        "source_url": spot.get("source_url"),
                        "verification_status": spot.get("verification_status", "verified"),
                        "confidence_level": spot.get("confidence_level", "medium"),
                        "rating": spot.get("rating"),
                        "review_count": spot.get("review_count"),
                        "importance_tier": spot.get("importance_tier"),
                    },
                },
            )

        for offset in range(stop_days):
            day_num = start_day + offset
            order_idx = 0
            cur_lat, cur_lon = stay_lat, stay_lon
            is_first_day_of_stop = offset == 0
            is_last_day_of_trip = (stop_index == total_stops - 1) and (offset == stop_days - 1)

            if is_first_day_of_stop:
                if stop_index == 0:
                    # Arrival from origin to Stop 0
                    tr = selected_transport_option or {}
                    carrier = (
                        tr.get("carrier_name")
                        or tr.get("train_name")
                        or tr.get("airline_name")
                        or (inbound_segment or {}).get("mode_label")
                        or "Outbound Corridor"
                    )
                    arr_start = 540  # 09:00
                    arr_end = 640    # 10:40
                    if tr.get("arrival_time"):
                        p_arr = _parse_hhmm(str(tr["arrival_time"]))
                        if p_arr is not None and 360 <= p_arr <= 1080:
                            arr_end = max(570, p_arr)
                            arr_start = max(360, arr_end - 90)
                    items.append(
                        {
                            "day_number": day_num,
                            "order_index": order_idx,
                            "destination_name": stop_name,
                            "title": f"Arrival Leg: {origin_name} → {stop_name} ({carrier})",
                            "category": "transit",
                            "location_name": dest_data.get("nearest_railway_station") or f"{stop_name} Gateway",
                            "latitude": dest_lat,
                            "longitude": dest_lon,
                            "start_time": _mins_to_hhmm(arr_start),
                            "end_time": _mins_to_hhmm(arr_end),
                            "opening_hours": "00:00-23:59",
                            "duration_mins": max(30, arr_end - arr_start),
                            "distance_from_prev_km": float((inbound_segment or {}).get("distance_km") or 0),
                            "travel_duration_mins": int(round(float((inbound_segment or {}).get("estimated_hours") or 2.0) * 60)),
                            "transport_suggestion": carrier,
                            "estimated_cost": 0.0,  # Avoid double-counting with budget categories.transportation
                            "notes": f"Inter-city transit from {origin_name} to {stop_name}. Fares included in combined transport budget.",
                            "source_meta": {"destination_name": stop_name, "stop_index": stop_index, "is_intercity_leg": True},
                        }
                    )
                    order_idx += 1
                    chk_start = min(1200, arr_end + 25)
                else:
                    # Travel from previous stop into this stop
                    seg = inbound_segment or {}
                    from_nm = seg.get("from_name", "Previous Stop")
                    seg_hrs = float(seg.get("estimated_hours", 3.0))
                    seg_km = float(seg.get("distance_km", 120.0))
                    tr_dur_m = max(45, min(540, int(round(seg_hrs * 60))))

                    # Check-out from previous stop morning
                    items.append(
                        {
                            "day_number": day_num,
                            "order_index": order_idx,
                            "destination_name": stop_name,
                            "title": f"Morning Check-out from {from_nm}",
                            "category": "checkin",
                            "location_name": from_nm,
                            "latitude": seg.get("from_lat", dest_lat),
                            "longitude": seg.get("from_lon", dest_lon),
                            "start_time": "08:00",
                            "end_time": "08:35",
                            "opening_hours": "00:00-23:59",
                            "duration_mins": 35,
                            "distance_from_prev_km": 0.0,
                            "travel_duration_mins": 10,
                            "transport_suggestion": "Hotel reception & luggage prep",
                            "estimated_cost": 0.0,
                            "notes": f"Depart {from_nm} for {stop_name}.",
                            "source_meta": {"destination_name": stop_name, "stop_index": stop_index},
                        }
                    )
                    order_idx += 1
                    leg_start = 525  # 08:45
                    leg_end = min(1140, leg_start + tr_dur_m)
                    items.append(
                        {
                            "day_number": day_num,
                            "order_index": order_idx,
                            "destination_name": stop_name,
                            "title": f"Travel from {from_nm} to {stop_name}",
                            "category": "transit",
                            "location_name": f"{from_nm} → {stop_name}",
                            "latitude": dest_lat,
                            "longitude": dest_lon,
                            "start_time": _mins_to_hhmm(leg_start),
                            "end_time": _mins_to_hhmm(leg_end),
                            "opening_hours": "00:00-23:59",
                            "duration_mins": max(30, leg_end - leg_start),
                            "distance_from_prev_km": seg_km,
                            "travel_duration_mins": tr_dur_m,
                            "transport_suggestion": seg.get("mode_label") or "Intercity Cab / Coach",
                            "estimated_cost": 0.0,  # Included once in intercity_transport_total
                            "notes": f"Est. ~{seg_km} km · ~{seg_hrs}h via {seg.get('mode_label', 'road/rail')} (fare counted in Inter-City Transport).",
                            "source_meta": {"destination_name": stop_name, "stop_index": stop_index, "is_intercity_leg": True},
                        }
                    )
                    order_idx += 1
                    chk_start = min(1215, leg_end + 15)

                chk_end = min(1290, chk_start + 55)
                items.append(
                    {
                        "day_number": day_num,
                        "order_index": order_idx,
                        "destination_name": stop_name,
                        "title": f"Check-in: {stay_name}",
                        "category": "checkin",
                        "location_name": stay_name,
                        "latitude": stay_lat,
                        "longitude": stay_lon,
                        "start_time": _mins_to_hhmm(chk_start),
                        "end_time": _mins_to_hhmm(chk_end),
                        "opening_hours": "00:00-23:59",
                        "duration_mins": max(35, chk_end - chk_start),
                        "distance_from_prev_km": haversine_km(dest_lat, dest_lon, stay_lat, stay_lon),
                        "travel_duration_mins": estimate_travel_minutes(
                            haversine_km(dest_lat, dest_lon, stay_lat, stay_lon), terrain=terrain
                        ),
                        "transport_suggestion": "Local auto / cab to stay",
                        "estimated_cost": 0.0,
                        "notes": f"Settle in at {stay_name} ({stop_name}).",
                        "source_meta": {"destination_name": stop_name, "stop_index": stop_index},
                    }
                )
                order_idx += 1

                # Add afternoon attraction ONLY if arrival check-in wraps up early enough for unhurried exploration
                if chk_end <= 1020 and not (is_last_day_of_trip and chk_end >= 960):
                    slot_s = max(870, chk_end + 25)
                    slot_e = min(1110, slot_s + 115)
                    order_idx, cur_lat, cur_lon, built = _append_sightseeing_block(
                        day_num, order_idx, slot_s, slot_e, cur_lat, cur_lon
                    )
                    if built:
                        items.append(built)
                elif is_last_day_of_trip and chk_end <= 1080:
                    pass  # Return leg follows check-in if 1-day final stop
            else:
                # Full exploration day OR final departure day at this stop
                morning_end = 675 if is_last_day_of_trip else 645
                order_idx, cur_lat, cur_lon, built1 = _append_sightseeing_block(
                    day_num, order_idx, 540, morning_end, cur_lat, cur_lon
                )
                if built1:
                    items.append(built1)

                if not is_last_day_of_trip and pace_cap >= 3:
                    order_idx, cur_lat, cur_lon, built2 = _append_sightseeing_block(
                        day_num, order_idx, 675, 765, cur_lat, cur_lon
                    )
                    if built2:
                        items.append(built2)

                # Local lunch block
                rest = restaurants[rest_idx % len(restaurants)] if restaurants else None
                rest_idx += 1
                lunch_start = 785 if not is_last_day_of_trip else 720
                lunch_end = lunch_start + 60
                r_lat = (rest or {}).get("lat", cur_lat)
                r_lon = (rest or {}).get("lon", cur_lon)
                r_dist = haversine_km(cur_lat, cur_lon, float(r_lat), float(r_lon))
                items.append(
                    {
                        "day_number": day_num,
                        "order_index": order_idx,
                        "destination_name": stop_name,
                        "title": f"Lunch: {(rest or {}).get('name', stop_name + ' Kitchen')}",
                        "category": "food",
                        "location_name": (rest or {}).get("name", f"{stop_name} Town Centre"),
                        "latitude": r_lat,
                        "longitude": r_lon,
                        "start_time": _mins_to_hhmm(lunch_start),
                        "end_time": _mins_to_hhmm(lunch_end),
                        "opening_hours": (rest or {}).get("opening_hours") or "07:30-22:30",
                        "duration_mins": 60,
                        "distance_from_prev_km": r_dist,
                        "travel_duration_mins": estimate_travel_minutes(r_dist, terrain=terrain),
                        "transport_suggestion": "Walk / local auto",
                        "estimated_cost": float((rest or {}).get("avg_cost_inr") or 350),
                        "notes": (rest or {}).get("specialty") or f"Regional dining in {stop_name}.",
                        "source_meta": {"destination_name": stop_name, "stop_index": stop_index},
                    }
                )
                order_idx += 1
                cur_lat, cur_lon = float(r_lat), float(r_lon)

                if not is_last_day_of_trip:
                    order_idx, cur_lat, cur_lon, built3 = _append_sightseeing_block(
                        day_num, order_idx, 885, 1005, cur_lat, cur_lon
                    )
                    if built3:
                        items.append(built3)

            if is_last_day_of_trip:
                ret_start = max(900, (_parse_hhmm(items[-1]["end_time"]) or 860) + 30) if items else 930
                ret_end = min(1320, ret_start + 90)
                ret_seg = outbound_segment or {}
                ret_title = (
                    f"Return Journey: {stop_name} → {origin_name}"
                    if return_to_origin
                    else f"Trip Wrap-up & Departure from {stop_name}"
                )
                ret_notes = (
                    f"Check-out from {stay_name} and depart for {origin_name} (~{ret_seg.get('distance_km', '')} km, ~{ret_seg.get('estimated_hours', '')}h est.)."
                    if return_to_origin
                    else f"Final check-out in {stop_name}; journey concludes at final destination."
                )
                items.append(
                    {
                        "day_number": day_num,
                        "order_index": order_idx,
                        "destination_name": stop_name,
                        "title": ret_title,
                        "category": "transit",
                        "location_name": dest_data.get("nearest_railway_station") or stop_name,
                        "latitude": dest_lat,
                        "longitude": dest_lon,
                        "start_time": _mins_to_hhmm(ret_start),
                        "end_time": _mins_to_hhmm(ret_end),
                        "opening_hours": "00:00-23:59",
                        "duration_mins": max(30, ret_end - ret_start),
                        "distance_from_prev_km": 0.0,
                        "travel_duration_mins": 25,
                        "transport_suggestion": ret_seg.get("mode_label") or "Departure Transfer",
                        "estimated_cost": 0.0,
                        "notes": ret_notes,
                        "source_meta": {
                            "destination_name": stop_name,
                            "stop_index": stop_index,
                            "is_intercity_leg": True,
                            "is_return_leg": bool(return_to_origin),
                        },
                    }
                )

        return items

    def plan_multi_destination_trip(
        self,
        db: Session,
        origin: str,
        stops: list[dict[str, Any]],
        return_to_origin: bool,
        start_date: str,
        travellers_count: int,
        budget_per_person: float,
        total_budget: Optional[float],
        transportation_preference: str,
        accommodation_preference: str,
        interests: list[str],
        travel_pace: str,
        selected_tier: str,
        memory_signals: dict[str, Any],
        recalled_memories: list[dict[str, Any]],
        selected_transport_option: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        origin_clean = origin.strip() or "Hyderabad"
        origin_coords = self.resolve_place_coords(db, origin_clean)
        computed_total_budget = round(
            total_budget if total_budget is not None else budget_per_person * travellers_count, 2
        )

        # 1. Resolve research & stay options for every stop
        resolved_stops: list[dict[str, Any]] = []
        stop_metas: list[dict[str, Any]] = []
        all_ranked_attractions: list[dict[str, Any]] = []
        all_restaurants: list[dict[str, Any]] = []
        all_experiences: list[str] = []
        provider_status_all: list[dict[str, Any]] = []

        cursor_day = 1
        for idx, st in enumerate(stops):
            dest_name = str(st.get("destination") or "").strip()
            s_days = max(1, int(st.get("days") or 2))
            s_pref = st.get("stay_preference") or accommodation_preference
            s_notes = str(st.get("notes") or "")

            dest_data = destination_agent.resolve_destination(
                db=db,
                destination_name=dest_name,
                interests=interests,
                memory_signals=memory_signals,
                budget_per_person=budget_per_person,
                days=s_days,
                travellers_count=travellers_count,
                travel_date=start_date,
            )
            canonical_name = dest_data.get("name") or dest_name.title()
            stay_opts = accommodation_agent.select_options(
                destination_data=dest_data,
                days=max(2, s_days + 1),
                travellers=travellers_count,
                preference=s_pref,
                memory_signals=memory_signals,
            )
            c_lat = float(dest_data.get("latitude") or 15.0)
            c_lon = float(dest_data.get("longitude") or 75.0)
            day_range = [cursor_day, cursor_day + s_days - 1]
            cursor_day += s_days

            stop_metas.append(
                {"name": canonical_name, "days": s_days, "coords": {"lat": c_lat, "lon": c_lon}}
            )
            resolved_stops.append(
                {
                    "stop_index": idx,
                    "destination": canonical_name,
                    "days": s_days,
                    "day_range": day_range,
                    "stay_preference": s_pref,
                    "notes": s_notes,
                    "dest_data": dest_data,
                    "stay_opts": stay_opts,
                }
            )
            for a in (dest_data.get("attractions_ranked") or [])[:8]:
                all_ranked_attractions.append({**a, "destination_name": canonical_name})
            all_restaurants.extend(dest_data.get("restaurants") or [])
            all_experiences.extend(dest_data.get("local_experiences") or [])
            provider_status_all.extend(dest_data.get("provider_status") or [])

        total_days = sum(s["days"] for s in resolved_stops)
        route_info = self.compute_route_and_optimization(
            origin_name=origin_coords.get("name") or origin_clean.title(),
            origin_coords=origin_coords,
            stop_metas=stop_metas,
            return_to_origin=return_to_origin,
            travellers=travellers_count,
        )
        route_segments = route_info["route_segments"]

        # 2. Compute 3 tiers across the combined multi-stop journey without double-counting
        plan_variants: dict[str, Any] = {}
        tier_configs = {
            "budget": {"label": "Budget Explorer", "pace": travel_pace, "transport_mult": 0.85},
            "balanced": {"label": "Balanced Explorer", "pace": travel_pace, "transport_mult": 1.0},
            "comfort": {"label": "Comfort Explorer", "pace": "relaxed" if travel_pace == "relaxed" else "moderate", "transport_mult": 1.28},
        }
        mode_used = (selected_transport_option or {}).get("mode", transportation_preference or "train")
        if mode_used == "any":
            mode_used = "train"

        for tier, cfg in tier_configs.items():
            combined_items: list[dict[str, Any]] = []
            per_dest_costs: list[dict[str, Any]] = []

            # Intercity fare across all route legs (overriding outbound/return leg if user picked explicit carrier)
            base_intercity = sum(seg["estimated_fare_total"] for seg in route_segments)
            if selected_transport_option and selected_transport_option.get("total_fare"):
                sel_fare = float(selected_transport_option["total_fare"])
                leg0_base = route_segments[0]["estimated_fare_total"] if route_segments else 0.0
                ret_base = (
                    route_segments[-1]["estimated_fare_total"]
                    if (return_to_origin and len(route_segments) > 1 and route_segments[-1].get("is_return_leg"))
                    else 0.0
                )
                other_legs = max(0.0, base_intercity - leg0_base - ret_base)
                intercity_cost = round(
                    (sel_fare * (2 if return_to_origin else 1)) + other_legs, 2
                )
            else:
                intercity_cost = round(base_intercity * cfg["transport_mult"], 2)

            acc_total = 0.0
            food_total = 0.0
            local_total = 0.0
            act_total = 0.0

            meal_rate = BudgetAgent.MEAL_RATE_BY_TIER.get(tier, 600)
            local_rate = BudgetAgent.LOCAL_TRANSPORT_DAY_RATE.get(tier, 580)
            rooms = max(1, (travellers_count + 1) // 2)
            vehicles = max(1, (travellers_count + 2) // 3)

            for idx, rs in enumerate(resolved_stops):
                stop_days = rs["days"]
                by_tier_stays = rs["stay_opts"].get("by_tier") or {}
                stay = (
                    by_tier_stays.get(tier)
                    or by_tier_stays.get(rs["stay_preference"])
                    or rs["stay_opts"].get("recommended")
                    or {}
                )
                nightly = float(stay.get("price_per_night") or 2600)
                nights_at_stop = stop_days if idx < len(resolved_stops) - 1 else max(1, stop_days - 1)
                stop_acc = round(nightly * nights_at_stop * rooms, 2)
                stop_food = round(meal_rate * stop_days * travellers_count, 2)

                local_mult = 1.35 if memory_signals.get("local_transport_overspend") else 1.0
                if stay and float(stay.get("distance_to_attractions_km", 2.0)) <= 0.9:
                    local_mult *= 0.85
                stop_local = round(local_rate * stop_days * vehicles * local_mult, 2)

                in_seg = route_segments[idx] if idx < len(route_segments) else None
                out_seg = route_segments[-1] if (idx == len(resolved_stops) - 1 and route_segments) else None
                stop_items = self.generate_stop_items(
                    stop_index=idx,
                    total_stops=len(resolved_stops),
                    stop_name=rs["destination"],
                    start_day=rs["day_range"][0],
                    stop_days=stop_days,
                    dest_data=rs["dest_data"],
                    stay_option=stay,
                    tier=tier,
                    travel_pace=cfg["pace"],
                    travellers_count=travellers_count,
                    inbound_segment=in_seg,
                    outbound_segment=out_seg,
                    selected_transport_option=selected_transport_option if idx == 0 else None,
                    return_to_origin=return_to_origin,
                    origin_name=origin_clean.title(),
                )
                combined_items.extend(stop_items)

                stop_act = round(
                    sum(
                        float(it.get("estimated_cost") or 0)
                        for it in stop_items
                        if it.get("category") not in {"transit", "checkin"}
                    )
                    * travellers_count,
                    2,
                )
                stop_sum = round(stop_acc + stop_food + stop_local + stop_act, 2)

                acc_total += stop_acc
                food_total += stop_food
                local_total += stop_local
                act_total += stop_act

                per_dest_costs.append(
                    {
                        "stop_index": idx,
                        "destination": rs["destination"],
                        "days": stop_days,
                        "day_range": rs["day_range"],
                        "accommodation": stop_acc,
                        "food": stop_food,
                        "local_transport": stop_local,
                        "activities": stop_act,
                        "total": stop_sum,
                        "stay_name": stay.get("name"),
                    }
                )

            subtotal = round(intercity_cost + acc_total + food_total + local_total + act_total, 2)
            emergency = round(subtotal * 0.06, 2)
            total_estimated = round(subtotal + emergency, 2)
            per_person_estimated = round(total_estimated / max(1, travellers_count), 2)
            daily_avg = round(total_estimated / max(1, total_days), 2)

            categories = {
                "transportation": intercity_cost,
                "train_tickets": intercity_cost if mode_used != "flight" else 0.0,
                "flight_tickets": intercity_cost if mode_used == "flight" else 0.0,
                "accommodation": round(acc_total, 2),
                "food": round(food_total, 2),
                "local_transport": round(local_total, 2),
                "activities": round(act_total, 2),
                "shopping": 0.0,
                "emergency": emergency,
                "other": 0.0,
                "miscellaneous": emergency,
            }

            budget_breakdown = {
                "tier": tier,
                "currency": "INR",
                "travellers": travellers_count,
                "total_budget": computed_total_budget,
                "total_estimated": total_estimated,
                "per_person_estimated": per_person_estimated,
                "daily_average_spend": daily_avg,
                "remaining_budget": round(computed_total_budget - total_estimated, 2),
                "within_budget": total_estimated <= computed_total_budget,
                "intercity_transport_total": intercity_cost,
                "per_destination_costs": per_dest_costs,
                "local_transport_note": f"Summed across {len(resolved_stops)} destination stop(s) with no double counting.",
                "categories": categories,
            }

            rep_stay = (resolved_stops[0]["stay_opts"].get("by_tier") or {}).get(tier) or resolved_stops[0]["stay_opts"].get("recommended") or {}
            first_leg = route_segments[0] if route_segments else {}
            synth_transport = selected_transport_option or {
                "mode": mode_used,
                "train_name": f"{origin_clean.title()}–{resolved_stops[0]['destination']} Circuit Connector",
                "carrier_name": first_leg.get("mode_label") or "Multi-Stop Rail & Road Circuit",
                "train_number": resolved_stops[0]["dest_data"].get("station_code", "IRC"),
                "origin_station": origin_clean.title(),
                "destination_station": resolved_stops[-1]["destination"],
                "departure_time": "08:30",
                "arrival_time": "12:00",
                "duration_label": f"{route_info['total_travel_hours']}h total route",
                "transfers": max(0, len(route_segments) - 1),
                "total_fare": intercity_cost,
                "is_live": False,
                "availability_status": "Multi-destination route estimate",
            }

            rc = reality_checker.validate(
                itinerary_items=combined_items,
                total_budget=computed_total_budget,
                estimated_total_cost=total_estimated,
                travel_pace=cfg["pace"],
                rail_option=synth_transport,
            )

            plan_variants[tier] = {
                "tier": tier,
                "label": cfg["label"],
                "recommended_transport": synth_transport,
                "recommended_accommodation": rep_stay,
                "budget_breakdown": budget_breakdown,
                "reality_check": rc,
                "itinerary_items": combined_items,
            }

        active_plan = plan_variants.get(selected_tier, plan_variants["balanced"])

        # Build persisted stops_plan using active tier costs/stays
        active_per_dest = {
            c["stop_index"]: c
            for c in active_plan["budget_breakdown"].get("per_destination_costs", [])
        }
        stops_plan: list[dict[str, Any]] = []
        for idx, rs in enumerate(resolved_stops):
            d_data = rs["dest_data"]
            stay_pick = (rs["stay_opts"].get("by_tier") or {}).get(selected_tier) or rs["stay_opts"].get("recommended") or {}
            stops_plan.append(
                {
                    "stop_index": idx,
                    "destination": rs["destination"],
                    "state": d_data.get("state") or "India",
                    "country": d_data.get("country") or "India",
                    "days": rs["days"],
                    "day_range": rs["day_range"],
                    "latitude": float(d_data.get("latitude") or 15.0),
                    "longitude": float(d_data.get("longitude") or 75.0),
                    "nearest_railway_station": d_data.get("nearest_railway_station") or "",
                    "station_code": d_data.get("station_code") or "",
                    "stay_preference": rs["stay_preference"],
                    "notes": rs["notes"],
                    "recommended_accommodation": stay_pick,
                    "top_attractions": [a["name"] for a in (d_data.get("spots_ranked") or [])[:5]],
                    "local_experiences": (d_data.get("local_experiences") or [])[:3],
                    "local_transportation": (d_data.get("local_transportation") or [])[:3],
                    "estimated_cost_breakdown": active_per_dest.get(idx, {}),
                    "image_url": d_data.get("image_url"),
                }
            )

        # Unified multi-stop destination research + coverage report
        unified_research = {
            "destination_name": " → ".join(s["destination"] for s in stops_plan),
            "is_multi_destination": True,
            "state": ", ".join(dict.fromkeys(s["state"] for s in stops_plan if s.get("state"))),
            "country": stops_plan[0]["country"] if stops_plan else "India",
            "overview": f"Multi-destination circuit spanning {', '.join(s['destination'] for s in stops_plan)} ({route_info['total_distance_km']} km total distance).",
            "latitude": stops_plan[0]["latitude"] if stops_plan else 15.0,
            "longitude": stops_plan[0]["longitude"] if stops_plan else 75.0,
            "nearest_railway_station": stops_plan[0]["nearest_railway_station"] if stops_plan else "",
            "station_code": stops_plan[0]["station_code"] if stops_plan else "",
            "best_time_to_visit": "October to May",
            "provider_status": provider_status_all[:6],
            "attractions_ranked": all_ranked_attractions,
            "local_transportation": list(dict.fromkeys(x for s in stops_plan for x in s.get("local_transportation", [])))[:5],
            "stops_summary": [
                {
                    "destination": s["destination"],
                    "days": s["days"],
                    "day_range": s["day_range"],
                    "top_attractions": s["top_attractions"],
                }
                for s in stops_plan
            ],
        }
        coverage_report = itinerary_coverage_service.evaluate_coverage(
            research_payload=unified_research,
            itinerary_items=active_plan["itinerary_items"],
            days=total_days,
            budget_per_person=budget_per_person,
            travel_date=start_date,
            memory_signals=memory_signals,
        )

        # Build concise route summary
        route_summary = {
            "total_distance_km": route_info["total_distance_km"],
            "total_travel_hours": route_info["total_travel_hours"],
            "return_to_origin": return_to_origin,
            "ordered_stops": [s["destination"] for s in stops_plan],
            "suggested_optimized_order": route_info["suggested_optimized_order"],
            "optimized_distance_km": route_info["optimized_distance_km"],
            "optimized_travel_hours": route_info["optimized_travel_hours"],
            "optimization_saves_km": route_info["optimization_saves_km"],
            "optimization_saves_hours": route_info["optimization_saves_hours"],
            "is_already_optimal": route_info["is_already_optimal"],
            "impractical_warnings": route_info["impractical_warnings"],
            "per_destination_costs": active_plan["budget_breakdown"]["per_destination_costs"],
            "intercity_transport_total": active_plan["budget_breakdown"]["intercity_transport_total"],
        }

        stops_chain_title = " → ".join(s["destination"] for s in stops_plan)
        return {
            "title": f"{origin_clean.title()} → {stops_chain_title} ({total_days}D Circuit)",
            "destination": " → ".join(s["destination"] for s in stops_plan),
            "days": total_days,
            "total_budget": computed_total_budget,
            "selected_tier": selected_tier,
            "is_multi_destination": True,
            "return_to_origin": return_to_origin,
            "stops_plan": stops_plan,
            "route_segments": route_segments,
            "route_summary": route_summary,
            "plan_variants": plan_variants,
            "recommended_transport": active_plan["recommended_transport"],
            "recommended_accommodation": active_plan["recommended_accommodation"],
            "budget_breakdown": active_plan["budget_breakdown"],
            "reality_check": active_plan["reality_check"],
            "itinerary_items": active_plan["itinerary_items"],
            "destination_research": unified_research,
            "coverage_report": coverage_report,
            "destination_meta": {
                "name": stops_chain_title,
                "latitude": stops_plan[0]["latitude"] if stops_plan else 15.0,
                "longitude": stops_plan[0]["longitude"] if stops_plan else 75.0,
                "restaurants": all_restaurants[:8],
                "local_experiences": list(dict.fromkeys(all_experiences))[:8],
            },
        }

    def sync_updated_stops_for_trip(
        self,
        db: Session,
        trip: Any,
        new_origin: str,
        new_stops: list[dict[str, Any]],
        return_to_origin: bool,
        preserve_unaffected_stops: bool = True,
        force_regen_stop_index: Optional[int] = None,
    ) -> dict[str, Any]:
        """Synchronize added/removed/reordered/resized stops while preserving unaffected stops where possible."""
        from datetime import datetime, timedelta
        from app.agents.memory_agent import memory_agent

        mem_ctx = memory_agent.recall_for_planning(
            db=db,
            user_id=trip.user_id,
            origin=new_origin,
            destination=", ".join(str(s.get("destination", "")) for s in new_stops),
        )
        signals = mem_ctx.get("signals") or {}
        memories = mem_ctx.get("memories") or []

        old_stops = list(getattr(trip, "stops_plan", None) or [])
        old_by_name: dict[str, dict[str, Any]] = {
            str(s.get("destination", "")).strip().lower(): s for s in old_stops
        }
        old_items_by_dest: dict[str, list[dict[str, Any]]] = {}
        for it in (trip.itinerary_items or []):
            d_lbl = (
                getattr(it, "destination_name", None)
                or (getattr(it, "source_meta", None) or {}).get("destination_name")
                or trip.destination
                or ""
            ).strip().lower()
            old_items_by_dest.setdefault(d_lbl, []).append(
                {
                    "day_number": it.day_number,
                    "order_index": it.order_index,
                    "destination_name": getattr(it, "destination_name", "") or trip.destination,
                    "title": it.title,
                    "category": it.category,
                    "location_name": it.location_name,
                    "latitude": it.latitude,
                    "longitude": it.longitude,
                    "start_time": it.start_time,
                    "end_time": it.end_time,
                    "opening_hours": it.opening_hours,
                    "duration_mins": getattr(it, "duration_mins", 90) or 90,
                    "distance_from_prev_km": it.distance_from_prev_km,
                    "travel_duration_mins": it.travel_duration_mins,
                    "transport_suggestion": getattr(it, "transport_suggestion", "Local taxi / auto"),
                    "estimated_cost": it.estimated_cost,
                    "info_url": getattr(it, "info_url", None),
                    "notes": it.notes,
                    "status": it.status,
                    "source_meta": getattr(it, "source_meta", None) or {},
                }
            )

        tier = trip.selected_tier or "balanced"
        # Recompute full fresh multi-destination baseline (plan_variants, stays, research, route_segments)
        fresh = self.plan_multi_destination_trip(
            db=db,
            origin=new_origin,
            stops=new_stops,
            return_to_origin=return_to_origin,
            start_date=trip.start_date,
            travellers_count=trip.travellers_count,
            budget_per_person=trip.budget_per_person,
            total_budget=trip.total_budget,
            transportation_preference=trip.transportation_preference,
            accommodation_preference=trip.accommodation_preference,
            interests=list(trip.interests or []),
            travel_pace=trip.travel_pace,
            selected_tier=tier,
            memory_signals=signals,
            recalled_memories=memories,
            selected_transport_option=getattr(trip, "selected_journey_snapshot", None) or None,
        )

        final_items: list[dict[str, Any]] = []
        fresh_items = fresh["itinerary_items"]
        new_stops_plan = fresh["stops_plan"]

        for idx, sp in enumerate(new_stops_plan):
            dest_name = sp["destination"]
            d_key = dest_name.strip().lower()
            new_dr = sp["day_range"]
            fresh_for_stop = [
                it
                for it in fresh_items
                if (it.get("destination_name") or "").strip().lower() == d_key
                and new_dr[0] <= int(it["day_number"]) <= new_dr[1]
            ]

            old_sp = old_by_name.get(d_key)
            old_items = old_items_by_dest.get(d_key, [])
            can_preserve = (
                preserve_unaffected_stops
                and force_regen_stop_index != idx
                and old_sp is not None
                and int(old_sp.get("days", 0)) == int(sp["days"])
                and len(old_items) > 0
            )
            if can_preserve:
                old_dr = old_sp.get("day_range") or [1, int(old_sp.get("days", 1))]
                day_shift = int(new_dr[0]) - int(old_dr[0])
                old_idx = int(old_sp.get("stop_index", -1))
                old_prev = old_stops[old_idx - 1]["destination"].lower() if old_idx > 0 else "__origin__"
                new_prev = new_stops_plan[idx - 1]["destination"].lower() if idx > 0 else "__origin__"
                was_last = old_idx == len(old_stops) - 1
                is_last = idx == len(new_stops_plan) - 1

                if old_prev == new_prev and was_last == is_last:
                    for oi in old_items:
                        copied = dict(oi)
                        copied["day_number"] = max(1, int(oi["day_number"]) + day_shift)
                        sm = dict(copied.get("source_meta") or {})
                        sm["stop_index"] = idx
                        sm["destination_name"] = dest_name
                        copied["source_meta"] = sm
                        copied["destination_name"] = dest_name
                        final_items.append(copied)
                    continue
                else:
                    # Preserve local sightseeing/food items; take updated transit/checkin anchors on boundary days
                    kept_activities = [
                        dict(oi, day_number=max(1, int(oi["day_number"]) + day_shift), destination_name=dest_name)
                        for oi in old_items
                        if str(oi.get("category", "")).lower() not in {"transit", "checkin"}
                    ]
                    new_anchors = [
                        it
                        for it in fresh_for_stop
                        if str(it.get("category", "")).lower() in {"transit", "checkin"}
                    ]
                    merged_stop = [*new_anchors, *kept_activities]
                    merged_stop.sort(key=lambda x: (int(x["day_number"]), _parse_hhmm(str(x.get("start_time", "09:00"))) or 0))
                    final_items.extend(merged_stop)
                    continue

            final_items.extend(fresh_for_stop)

        try:
            dt = datetime.strptime(trip.start_date, "%Y-%m-%d")
            end_date = (dt + timedelta(days=max(0, fresh["days"] - 1))).strftime("%Y-%m-%d")
        except Exception:
            end_date = trip.start_date

        # Recompute reality check & activity budget reflection after merging preserved items
        active_rc = reality_checker.validate(
            itinerary_items=final_items,
            total_budget=float(trip.total_budget),
            estimated_total_cost=float(fresh["budget_breakdown"]["total_estimated"]),
            travel_pace=trip.travel_pace,
            rail_option=fresh["recommended_transport"],
        )
        fresh["reality_check"] = active_rc
        fresh["plan_variants"][tier]["itinerary_items"] = final_items
        fresh["plan_variants"][tier]["reality_check"] = active_rc
        fresh["itinerary_items"] = final_items
        fresh["end_date"] = end_date
        return fresh


multi_destination_service = MultiDestinationService()
