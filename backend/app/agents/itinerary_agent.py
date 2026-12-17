import urllib.parse
from typing import Any, Optional

from app.services.geo_service import (
    estimate_travel_minutes,
    haversine_km,
    recommend_local_transport,
)
from app.services.itinerary_validation_service import itinerary_validation_service


def _mins_to_hhmm(mins: int) -> str:
    mins_clamped = max(0, min(23 * 60 + 59, int(mins)))
    h = mins_clamped // 60
    m = mins_clamped % 60
    return f"{h:02d}:{m:02d}"


def _parse_hhmm_mins(val: str) -> Optional[int]:
    try:
        clean = val.strip().split(" ")[0].split("T")[-1][:5]
        p = clean.split(":")
        return int(p[0]) * 60 + int(p[1])
    except Exception:
        return None


def _fits_opening_hours(opening_hours: str, start_m: int, end_m: int) -> bool:
    if not opening_hours or "-" not in opening_hours:
        return True
    o_str, c_str = opening_hours.split("-", 1)
    o_m = _parse_hhmm_mins(o_str)
    c_m = _parse_hhmm_mins(c_str)
    if o_m is None or c_m is None:
        return True
    return start_m >= o_m and end_m <= c_m


def _is_hill_terrain(dest_name: str, overview: str = "") -> bool:
    txt = f"{dest_name} {overview}".lower()
    return any(
        kw in txt
        for kw in (
            "ooty",
            "munnar",
            "manali",
            "coorg",
            "araku",
            "lambasingi",
            "shillong",
            "kodaikanal",
            "hill station",
            "eastern ghats",
            "western ghats",
            "valley",
        )
    )


def _nearest_neighbor_order(
    spots: list[dict[str, Any]],
    start_lat: float,
    start_lon: float,
) -> list[dict[str, Any]]:
    remaining = list(spots)
    ordered: list[dict[str, Any]] = []
    curr_lat, curr_lon = start_lat, start_lon
    while remaining:
        best_idx = min(
            range(len(remaining)),
            key=lambda i: (
                (
                    haversine_km(
                        curr_lat,
                        curr_lon,
                        float(remaining[i]["lat"]),
                        float(remaining[i]["lon"]),
                    )
                    if remaining[i].get("lat") is not None and remaining[i].get("lon") is not None
                    else 35.0
                )
                - float(remaining[i].get("match_score", remaining[i].get("personal_suitability_score", 50))) * 0.08
                - (5.0 if remaining[i].get("importance_tier") == "must_visit" else 0.0)
            ),
        )
        nxt = remaining.pop(best_idx)
        ordered.append(nxt)
        if nxt.get("lat") is not None and nxt.get("lon") is not None:
            curr_lat = float(nxt["lat"])
            curr_lon = float(nxt["lon"])
    return ordered


def _info_link(name: str, city: str, source_url: Optional[str] = None) -> str:
    if source_url:
        return source_url
    q = urllib.parse.quote_plus(f"{name} {city}".strip())
    return f"https://www.openstreetmap.org/search?query={q}"


def _build_source_meta(spot: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_name": spot.get("source_name") or "Travel Research",
        "source_url": spot.get("source_url"),
        "retrieved_at": spot.get("retrieved_at"),
        "verification_status": spot.get("verification_status", "verified"),
        "confidence_level": spot.get("confidence_level", "medium"),
        "rating": spot.get("rating"),
        "review_count": spot.get("review_count"),
        "importance_tier": spot.get("importance_tier"),
        "popularity_score": spot.get("popularity_score"),
        "quality_confidence_score": spot.get("quality_confidence_score"),
        "personal_suitability_score": spot.get("personal_suitability_score"),
        "recommendation_explanation": spot.get("recommendation_explanation"),
        "opening_hours_verified": bool(spot.get("opening_hours_verified", False)),
    }


class ItineraryAgent:
    """
    Agent 4: Generates & edits research-backed, geographically clustered, chronologically validated day-wise itineraries.
    """

    SLOTS_BY_PACE = {
        "relaxed": [(570, 680), (765, 835), (895, 1015)],                 # 2 spots + lunch
        "moderate": [(510, 620), (650, 745), (775, 845), (885, 1005)],    # 3 spots + lunch (<= 4 pace limit)
        "packed": [(495, 595), (620, 710), (740, 810), (840, 935), (960, 1065)],
    }

    def generate_day_wise(
        self,
        destination_data: dict[str, Any],
        days: int,
        travel_pace: str,
        tier: str,
        stay_option: Optional[dict[str, Any]] = None,
        memory_signals: Optional[dict[str, Any]] = None,
        selected_transport_option: Optional[dict[str, Any]] = None,
        origin: str = "Origin",
        travellers_count: int = 2,
    ) -> list[dict[str, Any]]:
        signals = memory_signals or {}
        dest_name = destination_data.get("name", "Destination")
        dest_lat = float(destination_data.get("latitude", 11.41))
        dest_lon = float(destination_data.get("longitude", 76.70))
        stay_lat = (stay_option or {}).get("lat")
        stay_lon = (stay_option or {}).get("lon")
        if (
            stay_lat is not None
            and stay_lon is not None
            and haversine_km(dest_lat, dest_lon, float(stay_lat), float(stay_lon)) <= 35.0
        ):
            base_lat = float(stay_lat)
            base_lon = float(stay_lon)
        else:
            base_lat = dest_lat
            base_lon = dest_lon
        terrain = "hill" if _is_hill_terrain(dest_name, destination_data.get("overview", "")) else "urban"

        all_ranked_spots = list(destination_data.get("spots_ranked") or [])
        geo_clusters = list(destination_data.get("geo_clusters") or [])
        restaurants = list(destination_data.get("restaurants") or [])

        pace_key = travel_pace if travel_pace in self.SLOTS_BY_PACE else "moderate"
        if tier == "comfort" and pace_key == "packed":
            pace_key = "moderate"

        # Parse selected outbound transport arrival time so no Day 1 activity happens before arrival
        tr = selected_transport_option or {}
        carrier = tr.get("carrier_name") or tr.get("train_name") or tr.get("airline_name") or "Express Corridor"
        ident = tr.get("identifier") or tr.get("train_number") or tr.get("flight_number") or ""
        tr_mode = tr.get("mode", "train")
        tr_dep = str(tr.get("departure_time") or "06:45")
        tr_arr = str(tr.get("arrival_time") or "11:15")
        raw_arr_mins = _parse_hhmm_mins(tr_arr)
        is_overnight_arr = "+1d" in tr_arr.lower() or (
            raw_arr_mins is not None and (_parse_hhmm_mins(tr_dep) or 0) > raw_arr_mins
        )
        arr_mins = raw_arr_mins
        if arr_mins is None or arr_mins < 420 or arr_mins > 1200:
            arr_mins = 600 if is_overnight_arr else 675
        dep_mins = _parse_hhmm_mins(tr_dep) or 405

        checkin_start_m = max(480 if is_overnight_arr else 600, min(1140, arr_mins + 30))
        checkin_end_m = min(1230, checkin_start_m + 75)
        dist_stn = float((stay_option or {}).get("distance_to_station_km", 1.5))
        if dist_stn > 30:
            stn_mins = estimate_travel_minutes(min(dist_stn, 45.0), terrain=terrain)
        else:
            stn_mins = estimate_travel_minutes(dist_stn, terrain=terrain)
        checkin_tr = recommend_local_transport(
            dist_stn, travellers=travellers_count, budget_tier=tier, terrain=terrain
        )

        items: list[dict[str, Any]] = []
        used_spot_keys: set[str] = set()
        used_rest_idx = 0
        used_cluster_ids: set[int] = set()

        for day in range(1, days + 1):
            order_idx = 0

            if day == 1:
                # 1. Explicit Outbound Arrival / Transit slot coherently aligned with actual train/flight timings
                if is_overnight_arr and raw_arr_mins is not None:
                    out_start_m = max(300, raw_arr_mins)
                    out_end_m = max(out_start_m + 35, checkin_start_m - 15)
                    transit_title = f"Overnight Arrival Transfer: {carrier}"
                else:
                    out_start_m = min(dep_mins, max(330, checkin_start_m - 120))
                    out_end_m = max(out_start_m + 45, checkin_start_m - 15)
                    transit_title = f"Departure Journey: {carrier}"
                # Guarantee check-in never overlaps outbound arrival transfer
                checkin_start_m = max(checkin_start_m, out_end_m + 10)
                checkin_end_m = min(1320, checkin_start_m + 75)
                if "+" in str(ident) and tr_mode == "train":
                    service_tag = f" (Trains {ident})"
                elif tr_mode == "train" and ident:
                    service_tag = f" ({ident})" if str(ident).lower().startswith(("via ", "connecting")) else f" (Train {ident})"
                elif tr_mode == "flight" and ident:
                    service_tag = f" (Flight {ident})"
                elif tr_mode == "bus" and ident:
                    service_tag = f" (Coach {ident})"
                elif ident:
                    service_tag = f" ({ident})"
                else:
                    service_tag = ""

                legs = tr.get("legs") or []
                leg_summary = ""
                if legs:
                    leg_summary = " · ".join(
                        f"Leg {lg.get('leg_number', idx + 1)}: {lg.get('train_number', '')} {lg.get('train_name', '')} ({lg.get('from_code', '')} {lg.get('departure_time', '')} → {lg.get('to_code', '')} {lg.get('arrival_time', '')})"
                        for idx, lg in enumerate(legs)
                    )
                note_prefix = (
                    f"{leg_summary}."
                    if leg_summary
                    else f"Depart {origin} ({tr_dep}) arriving {dest_name} gateway ({tr_arr})."
                )
                note_text = f"{note_prefix} {tr.get('availability_status', '')}".strip()

                items.append(
                    {
                        "day_number": 1,
                        "order_index": order_idx,
                        "title": f"{transit_title}{service_tag}",
                        "category": "transit",
                        "location_name": destination_data.get("nearest_railway_station", f"{dest_name} Gateway"),
                        "latitude": dest_lat,
                        "longitude": dest_lon,
                        "start_time": _mins_to_hhmm(out_start_m),
                        "end_time": _mins_to_hhmm(out_end_m),
                        "opening_hours": "00:00-23:59",
                        "duration_mins": max(30, out_end_m - out_start_m),
                        "distance_from_prev_km": 0.0,
                        "travel_duration_mins": stn_mins,
                        "transport_suggestion": f"{tr_mode.title()} arrival at {tr_arr} -> {checkin_tr['recommended_label']}",
                        "estimated_cost": float(tr.get("total_fare") or 0.0),
                        "info_url": tr.get("booking_url") or _info_link(dest_name, "railway station"),
                        "notes": note_text,
                        "source_meta": {
                            "source_name": tr.get("data_source") or "Transport Discovery",
                            "verification_status": "live" if tr.get("is_live") else "estimate",
                        },
                    }
                )
                order_idx += 1

                # 2. Arrival & Hotel Check-in (respecting arrival buffer)
                items.append(
                    {
                        "day_number": 1,
                        "order_index": order_idx,
                        "title": f"Arrival & Check-in: {(stay_option or {}).get('name', dest_name + ' Stay')}",
                        "category": "checkin",
                        "location_name": (stay_option or {}).get("name", dest_name),
                        "latitude": base_lat,
                        "longitude": base_lon,
                        "start_time": _mins_to_hhmm(checkin_start_m),
                        "end_time": _mins_to_hhmm(checkin_end_m),
                        "opening_hours": "00:00-23:59",
                        "duration_mins": checkin_end_m - checkin_start_m,
                        "distance_from_prev_km": min(dist_stn, 25.0),
                        "travel_duration_mins": stn_mins,
                        "transport_suggestion": checkin_tr["recommended_label"],
                        "estimated_cost": float(checkin_tr["best_option"]["estimated_fare_inr"]),
                        "info_url": (stay_option or {}).get("booking_url")
                        or _info_link((stay_option or {}).get("name", dest_name), dest_name),
                        "notes": "Scheduled after carrier arrival buffer; settle in and refresh.",
                        "source_meta": {
                            "source_name": (stay_option or {}).get("data_source") or "Accommodation Discovery",
                            "verification_status": "estimate",
                        },
                    }
                )
                order_idx += 1

                # 3. Afternoon Sightseeing ONLY if check-in finishes early enough — prioritize nearby town-center must-visit landmarks first
                if all_ranked_spots and checkin_end_m <= 945:
                    tier_rank = {
                        "must_visit": 0,
                        "highly_recommended": 1,
                        "seasonal": 2,
                        "optional": 3,
                        "hidden_gem": 4,
                        "accessibility_caution": 5,
                    }
                    day1_candidates = sorted(
                        [
                            s
                            for s in all_ranked_spots
                            if s.get("name", "").lower() not in used_spot_keys
                            and s.get("lat") is not None
                            and float(s.get("distance_from_center_km") or 99.0) <= 6.0
                            and s.get("importance_tier") in {"must_visit", "highly_recommended"}
                            and s.get("category") != "food"
                        ]
                        or [
                            s
                            for s in all_ranked_spots
                            if s.get("name", "").lower() not in used_spot_keys
                            and s.get("lat") is not None
                            and float(s.get("distance_from_center_km") or 99.0) <= 12.0
                            and s.get("importance_tier") != "accessibility_caution"
                            and s.get("category") != "food"
                        ]
                        or [
                            s
                            for s in all_ranked_spots
                            if s.get("name", "").lower() not in used_spot_keys
                            and (
                                s.get("distance_from_center_km") is None
                                or float(s.get("distance_from_center_km") or 0) <= 18.0
                            )
                            and s.get("category") != "food"
                        ]
                        or [
                            s
                            for s in all_ranked_spots
                            if s.get("name", "").lower() not in used_spot_keys
                            and s.get("category") != "food"
                        ],
                        key=lambda s: (
                            tier_rank.get(str(s.get("importance_tier") or "optional"), 3),
                            -float(s.get("composite_rank_score") or 0.0),
                        ),
                    )
                    if day1_candidates:
                        first_spot = day1_candidates[0]
                        used_spot_keys.add(first_spot["name"].lower())
                        s_lat = float(first_spot.get("lat") or (base_lat + 0.008))
                        s_lon = float(first_spot.get("lon") or (base_lon + 0.008))
                        dist = haversine_km(base_lat, base_lon, s_lat, s_lon)
                        t_mins = estimate_travel_minutes(dist, terrain=terrain)
                        aft_start = max(875, checkin_end_m + max(25, t_mins + 5))
                        aft_end = min(1090, aft_start + min(115, int(first_spot.get("duration_mins") or 95)))
                        if aft_end - aft_start >= 60:
                            rec_tr = recommend_local_transport(
                                dist, travellers=travellers_count, budget_tier=tier, terrain=terrain
                            )
                            items.append(
                                {
                                    "day_number": 1,
                                    "order_index": order_idx,
                                    "title": first_spot["name"],
                                    "category": first_spot.get("category", "attraction"),
                                    "location_name": first_spot["name"],
                                    "latitude": s_lat,
                                    "longitude": s_lon,
                                    "start_time": _mins_to_hhmm(aft_start),
                                    "end_time": _mins_to_hhmm(aft_end),
                                    "opening_hours": first_spot.get("opening_hours") or "08:00-18:00",
                                    "duration_mins": aft_end - aft_start,
                                    "distance_from_prev_km": dist,
                                    "travel_duration_mins": t_mins,
                                    "transport_suggestion": rec_tr["recommended_label"],
                                    "estimated_cost": float(first_spot.get("cost_inr", 100)),
                                    "info_url": _info_link(first_spot["name"], dest_name, first_spot.get("source_url")),
                                    "notes": first_spot.get("description", ""),
                                    "source_meta": _build_source_meta(first_spot),
                                }
                            )
                continue

            if day == days:
                ret_dep_m = 780  # 13:00 return transit buffer window
                last_end_m = 450
                last_lat, last_lon = base_lat, base_lon

                # Morning local experience/attraction before checkout if nearby geolocated high-value stop exists (<= 12 km), prioritizing must-visits over hidden gems
                tier_rank_morning = {
                    "must_visit": 0,
                    "highly_recommended": 1,
                    "seasonal": 2,
                    "optional": 3,
                    "hidden_gem": 4,
                    "accessibility_caution": 5,
                }
                morning_candidates = sorted(
                    [
                        s
                        for s in all_ranked_spots
                        if s.get("name", "").lower() not in used_spot_keys
                        and s.get("category") != "food"
                        and s.get("importance_tier") != "accessibility_caution"
                        and s.get("lat") is not None
                        and float(s.get("distance_from_center_km") or 99.0) <= 12.0
                    ],
                    key=lambda s: (
                        tier_rank_morning.get(str(s.get("importance_tier") or "optional"), 3),
                        -float(s.get("composite_rank_score") or 0.0),
                    ),
                )
                if morning_candidates and pace_key != "relaxed":
                    mspot = morning_candidates[0]
                    used_spot_keys.add(mspot["name"].lower())
                    m_lat = float(mspot.get("lat") or base_lat)
                    m_lon = float(mspot.get("lon") or base_lon)
                    mdist = haversine_km(base_lat, base_lon, m_lat, m_lon)
                    mt_mins = estimate_travel_minutes(mdist, terrain=terrain)
                    m_tr = recommend_local_transport(
                        mdist, travellers=travellers_count, budget_tier=tier, terrain=terrain
                    )
                    items.append(
                        {
                            "day_number": day,
                            "order_index": order_idx,
                            "title": mspot["name"],
                            "category": mspot.get("category", "local_experience"),
                            "location_name": mspot["name"],
                            "latitude": m_lat,
                            "longitude": m_lon,
                            "start_time": "07:30",
                            "end_time": "08:45",
                            "opening_hours": mspot.get("opening_hours") or "07:00-18:00",
                            "duration_mins": 75,
                            "distance_from_prev_km": mdist,
                            "travel_duration_mins": mt_mins,
                            "transport_suggestion": m_tr["recommended_label"],
                            "estimated_cost": float(mspot.get("cost_inr", 80)),
                            "info_url": _info_link(mspot["name"], dest_name, mspot.get("source_url")),
                            "notes": mspot.get("description", ""),
                            "source_meta": _build_source_meta(mspot),
                        }
                    )
                    order_idx += 1
                    last_end_m = 525
                    last_lat, last_lon = m_lat, m_lon

                if restaurants:
                    rest = restaurants[used_rest_idx % len(restaurants)]
                    used_rest_idx += 1
                    r_oh = rest.get("opening_hours", "08:00-22:00")
                    r_lat = float(rest.get("lat", base_lat))
                    r_lon = float(rest.get("lon", base_lon))
                    b_dist = haversine_km(last_lat, last_lon, r_lat, r_lon)
                    if b_dist > 20:
                        r_lat, r_lon = base_lat, base_lon
                        b_dist = haversine_km(last_lat, last_lon, r_lat, r_lon)
                    b_t_mins = estimate_travel_minutes(b_dist, terrain=terrain)
                    b_start_m = max(last_end_m + b_t_mins + 5, 560 if _fits_opening_hours(r_oh, 560, 625) else 600)
                    b_end_m = min(ret_dep_m - 90 - max(10, stn_mins), b_start_m + 60)
                    b_tr = recommend_local_transport(
                        b_dist, travellers=travellers_count, budget_tier=tier, terrain=terrain
                    )
                    items.append(
                        {
                            "day_number": day,
                            "order_index": order_idx,
                            "title": f"Farewell Brunch at {rest['name']}",
                            "category": "food",
                            "location_name": rest["name"],
                            "latitude": r_lat,
                            "longitude": r_lon,
                            "start_time": _mins_to_hhmm(b_start_m),
                            "end_time": _mins_to_hhmm(max(b_start_m + 45, b_end_m)),
                            "opening_hours": r_oh,
                            "duration_mins": max(45, b_end_m - b_start_m),
                            "distance_from_prev_km": b_dist,
                            "travel_duration_mins": b_t_mins,
                            "transport_suggestion": b_tr["recommended_label"],
                            "estimated_cost": float(rest.get("avg_cost_inr", 300)),
                            "info_url": _info_link(rest["name"], dest_name),
                            "notes": rest.get("specialty", "Relaxed regional breakfast before hotel checkout."),
                            "source_meta": {"source_name": rest.get("source_name", "Regional Food Guide"), "verification_status": "verified"},
                        }
                    )
                    order_idx += 1

                # Explicit Return Journey Transfer & Departure
                items.append(
                    {
                        "day_number": day,
                        "order_index": order_idx,
                        "title": f"Return Journey Departure ({destination_data.get('nearest_railway_station', dest_name + ' Gateway')} → {origin})",
                        "category": "transit",
                        "location_name": destination_data.get("nearest_railway_station", f"{dest_name} Station"),
                        "latitude": dest_lat,
                        "longitude": dest_lon,
                        "start_time": _mins_to_hhmm(ret_dep_m - 90),
                        "end_time": _mins_to_hhmm(ret_dep_m),
                        "opening_hours": "00:00-23:59",
                        "duration_mins": 90,
                        "distance_from_prev_km": min(dist_stn, 25.0),
                        "travel_duration_mins": stn_mins,
                        "transport_suggestion": checkin_tr["recommended_label"],
                        "estimated_cost": float(tr.get("total_fare") or checkin_tr["best_option"]["estimated_fare_inr"]),
                        "info_url": tr.get("booking_url") or _info_link(dest_name, "railway station"),
                        "notes": f"Checkout & transfer 90 mins prior to {origin} return departure ({tr_mode}). Estimated schedule window.",
                        "source_meta": {"source_name": tr.get("data_source") or "Return Buffer", "verification_status": "estimate"},
                    }
                )
                continue

            # Middle sightseeing days (Days 2..N-1): dynamically pick the highest-value remaining geographical cluster
            day_spots: list[dict[str, Any]] = []
            scored_clusters: list[tuple[float, dict[str, Any], list[dict[str, Any]]]] = []
            for cl in geo_clusters:
                cid = int(cl.get("cluster_id") or 0)
                if cid in used_cluster_ids:
                    continue
                avail = [
                    x
                    for x in (cl.get("items") or [])
                    if x.get("name", "").lower() not in used_spot_keys
                    and x.get("category") != "food"
                    and x.get("importance_tier") != "accessibility_caution"
                ] or [
                    x
                    for x in (cl.get("items") or [])
                    if x.get("name", "").lower() not in used_spot_keys
                    and x.get("category") != "food"
                ]
                if not avail:
                    continue
                avail_best = sorted(
                    avail,
                    key=lambda a: (
                        0 if a.get("importance_tier") == "must_visit" else 1 if a.get("importance_tier") == "highly_recommended" else 2,
                        -float(a.get("composite_rank_score") or 0.0),
                    ),
                )
                high_top = max(float(a.get("composite_rank_score") or 0.0) for a in avail_best)
                avg_top3 = sum(float(a.get("composite_rank_score") or 0.0) for a in avail_best[:3]) / max(1, len(avail_best[:3]))
                must_avail = sum(1 for a in avail_best if a.get("importance_tier") == "must_visit")
                day_trip_pen = 8.0 if cl.get("zone_type") == "day_trip" else 0.0
                cl_score = high_top * 0.5 + avg_top3 * 0.5 + must_avail * 6.0 - day_trip_pen
                scored_clusters.append((cl_score, cl, avail))

            if scored_clusters:
                scored_clusters.sort(key=lambda pair: pair[0], reverse=True)
                _, chosen_cl, avail = scored_clusters[0]
                used_cluster_ids.add(int(chosen_cl.get("cluster_id") or 0))
                day_spots = avail

            # Fallback pool of unused ranked spots if clusters exhausted
            unused_pool = [
                s
                for s in all_ranked_spots
                if s.get("name", "").lower() not in used_spot_keys
                and s.get("category") != "food"
            ]
            combined_candidates = day_spots + [s for s in unused_pool if s not in day_spots]

            day_items, consumed_titles, used_rest_idx = self._build_clustered_day_items(
                destination_data=destination_data,
                day=day,
                pace_key=pace_key,
                tier=tier,
                cluster_spots=day_spots or unused_pool,
                fallback_spots=unused_pool,
                restaurants=restaurants,
                base_lat=base_lat,
                base_lon=base_lon,
                terrain=terrain,
                travellers_count=travellers_count,
                signals=signals,
                rest_idx=used_rest_idx,
            )
            used_spot_keys.update(consumed_titles)
            items.extend(day_items)

        return itinerary_validation_service.deduplicate_items(items)

    def _build_clustered_day_items(
        self,
        destination_data: dict[str, Any],
        day: int,
        pace_key: str,
        tier: str,
        cluster_spots: list[dict[str, Any]],
        fallback_spots: list[dict[str, Any]],
        restaurants: list[dict[str, Any]],
        base_lat: float,
        base_lon: float,
        terrain: str,
        travellers_count: int,
        signals: dict[str, Any],
        rest_idx: int = 0,
    ) -> tuple[list[dict[str, Any]], set[str], int]:
        dest_name = destination_data.get("name", "Destination")
        slots = self.SLOTS_BY_PACE.get(pace_key, self.SLOTS_BY_PACE["moderate"])
        prev_lat, prev_lon = base_lat, base_lon
        prev_end_m = 450
        day_items: list[dict[str, Any]] = []
        consumed: set[str] = set()
        order_idx = 0

        user_forced = [s for s in fallback_spots if s.get("user_included")]
        user_forced_names = {s.get("name") for s in user_forced}
        ordered_cluster = user_forced + [
            c for c in cluster_spots if c.get("name") not in user_forced_names
        ]
        pool = ordered_cluster + [
            s
            for s in fallback_spots
            if s.get("name") not in {c.get("name") for c in ordered_cluster}
        ]
        lunch_slot_idx = 2 if len(slots) >= 4 else 1

        for slot_i, (start_m, end_m) in enumerate(slots):
            # Lunch slot in middle of 3+ slot day
            if slot_i == lunch_slot_idx and len(slots) >= 3 and restaurants:
                rest = restaurants[rest_idx % len(restaurants)]
                rest_idx += 1
                r_lat = float(rest.get("lat", prev_lat))
                r_lon = float(rest.get("lon", prev_lon))
                dist = haversine_km(prev_lat, prev_lon, r_lat, r_lon)
                # Keep intra-day distance practical so lunch never triggers >35 km jump from distant valley stop
                if dist > 30:
                    r_lat, r_lon = prev_lat, prev_lon
                    dist = 0.8
                t_mins = estimate_travel_minutes(dist, terrain=terrain)
                adj_start = max(start_m, prev_end_m + t_mins + 5)
                adj_end = max(adj_start + 60, end_m)
                rec_tr = recommend_local_transport(
                    dist, travellers=travellers_count, budget_tier=tier, terrain=terrain
                )
                day_items.append(
                    {
                        "day_number": day,
                        "order_index": order_idx,
                        "title": f"Lunch: {rest['name']}",
                        "category": "food",
                        "location_name": rest["name"],
                        "latitude": r_lat,
                        "longitude": r_lon,
                        "start_time": _mins_to_hhmm(adj_start),
                        "end_time": _mins_to_hhmm(adj_end),
                        "opening_hours": rest.get("opening_hours", "08:00-22:00"),
                        "duration_mins": adj_end - adj_start,
                        "distance_from_prev_km": dist,
                        "travel_duration_mins": t_mins,
                        "transport_suggestion": rec_tr["recommended_label"],
                        "estimated_cost": float(rest.get("avg_cost_inr", 350)),
                        "info_url": _info_link(rest["name"], dest_name),
                        "notes": rest.get("specialty", ""),
                        "source_meta": {"source_name": rest.get("source_name", "Regional Food Guide"), "verification_status": "verified"},
                    }
                )
                prev_lat, prev_lon = r_lat, r_lon
                prev_end_m = adj_end
                order_idx += 1
                continue

            # Select best remaining spot keeping intra-day distance reasonable (<= 34 km from previous stop)
            chosen_spot = None
            for cand in pool:
                cname = cand.get("name", "")
                if not cname or cname.lower() in consumed:
                    continue
                clat = float(cand.get("lat") or prev_lat)
                clon = float(cand.get("lon") or prev_lon)
                if order_idx > 0 and not cand.get("user_included") and haversine_km(prev_lat, prev_lon, clat, clon) > 34.0:
                    continue
                if _fits_opening_hours(cand.get("opening_hours", "07:00-18:30"), start_m, end_m):
                    chosen_spot = cand
                    break

            if chosen_spot is None:
                for cand in pool:
                    cname = cand.get("name", "")
                    if not cname or cname.lower() in consumed:
                        continue
                    clat = float(cand.get("lat") or prev_lat)
                    clon = float(cand.get("lon") or prev_lon)
                    if order_idx > 0 and not cand.get("user_included") and haversine_km(prev_lat, prev_lon, clat, clon) > 34.0:
                        continue
                    chosen_spot = cand
                    break

            if chosen_spot is None:
                continue

            consumed.add(chosen_spot["name"].lower())
            s_lat = float(chosen_spot.get("lat") or prev_lat)
            s_lon = float(chosen_spot.get("lon") or prev_lon)
            dist = haversine_km(prev_lat, prev_lon, s_lat, s_lon)
            t_mins = estimate_travel_minutes(dist, terrain=terrain)

            oh = chosen_spot.get("opening_hours") or "07:00-18:30"
            adj_start_m = max(start_m, prev_end_m + t_mins + 5)
            adj_end_m = max(adj_start_m + 75, end_m)
            if "-" in oh:
                o_m = _parse_hhmm_mins(oh.split("-", 1)[0])
                c_m = _parse_hhmm_mins(oh.split("-", 1)[1])
                if o_m is not None and adj_start_m < o_m:
                    adj_start_m = max(o_m, prev_end_m + t_mins + 5)
                if c_m is not None and adj_end_m > c_m:
                    adj_end_m = c_m
                    if adj_end_m <= adj_start_m + 30:
                        adj_start_m = max(o_m or 480, prev_end_m + t_mins + 5)
                        adj_end_m = max(adj_start_m + 60, c_m)

            if adj_end_m > 1170:
                continue

            rec_tr = recommend_local_transport(
                dist, travellers=travellers_count, budget_tier=tier, terrain=terrain
            )
            hindsight_note = ""
            if chosen_spot.get("hindsight_reasons"):
                hindsight_note = f"{chosen_spot['hindsight_reasons'][0]} — "
            elif signals.get("prefer_nature") and chosen_spot.get("category") in {"nature", "waterfall"}:
                hindsight_note = "Personalized match · "

            day_items.append(
                {
                    "day_number": day,
                    "order_index": order_idx,
                    "title": chosen_spot["name"],
                    "category": chosen_spot.get("category", "attraction"),
                    "location_name": chosen_spot["name"],
                    "latitude": s_lat,
                    "longitude": s_lon,
                    "start_time": _mins_to_hhmm(adj_start_m),
                    "end_time": _mins_to_hhmm(adj_end_m),
                    "opening_hours": oh,
                    "duration_mins": max(30, adj_end_m - adj_start_m),
                    "distance_from_prev_km": dist,
                    "travel_duration_mins": t_mins,
                    "transport_suggestion": rec_tr["recommended_label"],
                    "estimated_cost": float(chosen_spot.get("cost_inr", 100)),
                    "info_url": _info_link(chosen_spot["name"], dest_name, chosen_spot.get("source_url")),
                    "notes": f"{hindsight_note}{chosen_spot.get('description', '')}".strip(),
                    "source_meta": _build_source_meta(chosen_spot),
                }
            )
            prev_lat, prev_lon = s_lat, s_lon
            prev_end_m = adj_end_m
            order_idx += 1

        return day_items, consumed, rest_idx

    def _build_single_day_items(
        self,
        destination_data: dict[str, Any],
        day: int,
        pace_key: str,
        tier: str,
        spots: list[dict[str, Any]],
        restaurants: list[dict[str, Any]],
        base_lat: float,
        base_lon: float,
        terrain: str,
        travellers_count: int,
        signals: dict[str, Any],
        spot_idx: int = 0,
        rest_idx: int = 0,
    ) -> tuple[list[dict[str, Any]], int, int]:
        rotated = spots[spot_idx:] + spots[:spot_idx]
        day_items, consumed, next_rest_idx = self._build_clustered_day_items(
            destination_data=destination_data,
            day=day,
            pace_key=pace_key,
            tier=tier,
            cluster_spots=rotated,
            fallback_spots=rotated,
            restaurants=restaurants,
            base_lat=base_lat,
            base_lon=base_lon,
            terrain=terrain,
            travellers_count=travellers_count,
            signals=signals,
            rest_idx=rest_idx,
        )
        return day_items, spot_idx + len(consumed), next_rest_idx

    def regenerate_day(
        self,
        destination_data: dict[str, Any],
        day_number: int,
        travel_pace: str = "moderate",
        tier: str = "balanced",
        stay_option: Optional[dict[str, Any]] = None,
        memory_signals: Optional[dict[str, Any]] = None,
        travellers_count: int = 2,
        exclude_titles: Optional[set[str]] = None,
    ) -> list[dict[str, Any]]:
        dest_name = destination_data.get("name", "Destination")
        base_lat = float((stay_option or destination_data).get("lat") or destination_data.get("latitude", 11.41))
        base_lon = float((stay_option or destination_data).get("lon") or destination_data.get("longitude", 76.70))
        terrain = "hill" if _is_hill_terrain(dest_name, destination_data.get("overview", "")) else "urban"
        all_spots = list(destination_data.get("spots_ranked") or [])
        excl = {t.lower() for t in (exclude_titles or set())}
        fresh_spots = [s for s in all_spots if s.get("name", "").lower() not in excl and s.get("category") != "food"] or all_spots
        ordered = _nearest_neighbor_order(fresh_spots, base_lat, base_lon)
        restaurants = list(destination_data.get("restaurants") or [])
        pace_key = travel_pace if travel_pace in self.SLOTS_BY_PACE else "moderate"

        day_items, _, _ = self._build_single_day_items(
            destination_data=destination_data,
            day=day_number,
            pace_key=pace_key,
            tier=tier,
            spots=ordered,
            restaurants=restaurants,
            base_lat=base_lat,
            base_lon=base_lon,
            terrain=terrain,
            travellers_count=travellers_count,
            signals=memory_signals or {},
            spot_idx=0,
            rest_idx=day_number,
        )
        return day_items


itinerary_agent = ItineraryAgent()
