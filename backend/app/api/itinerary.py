import re
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.agents.destination_agent import destination_agent
from app.agents.itinerary_agent import itinerary_agent
from app.agents.memory_agent import memory_agent
from app.agents.reality_checker import reality_checker
from app.api.deps import get_current_user, get_owned_trip
from app.api.trips import _serialize_item
from app.core.database import get_db
from app.models.db_models import ItineraryItem, Trip, User
from app.schemas.schemas import (
    ItineraryCopilotRequest,
    ItineraryItemCreate,
    ItineraryItemUpdate,
    ItineraryReorderRequest,
    ItineraryReplaceRequest,
    ProactiveAlertApplyRequest,
    RoutePlanRequest,
)
from app.services.geo_service import (
    build_route_plan,
    estimate_travel_minutes,
    haversine_km,
    lookup_city,
    recommend_local_transport,
)
from app.services.itinerary_coverage_service import itinerary_coverage_service

router = APIRouter(tags=["Itinerary & Map Intelligence"])


def _recompute_day_distances(db: Session, trip: Trip) -> None:
    stay = trip.recommended_accommodation or {}
    base_lat = float(stay.get("lat") or 11.41)
    base_lon = float(stay.get("lon") or 76.70)
    terrain = (
        "hill"
        if any(
            k in trip.destination.lower()
            for k in ("ooty", "munnar", "manali", "coorg", "araku", "lambasingi", "shillong", "kodaikanal")
        )
        else "urban"
    )

    by_day: dict[int, list[ItineraryItem]] = {}
    for it in trip.itinerary_items:
        by_day.setdefault(it.day_number, []).append(it)

    for _, items in by_day.items():
        items.sort(key=lambda x: (x.order_index, x.id))
        prev_lat, prev_lon = base_lat, base_lon
        for idx, it in enumerate(items):
            it.order_index = idx
            if it.category == "transit":
                if it.latitude is not None and it.longitude is not None:
                    prev_lat, prev_lon = float(it.latitude), float(it.longitude)
                continue
            if it.latitude is not None and it.longitude is not None and it.category != "checkin":
                dist = haversine_km(prev_lat, prev_lon, float(it.latitude), float(it.longitude))
                t_mins = estimate_travel_minutes(dist, terrain=terrain)
                rec = recommend_local_transport(
                    dist,
                    travellers=trip.travellers_count,
                    budget_tier=trip.selected_tier or "balanced",
                    terrain=terrain,
                )
                it.distance_from_prev_km = dist
                it.travel_duration_mins = t_mins
                it.transport_suggestion = rec["recommended_label"]
                prev_lat, prev_lon = float(it.latitude), float(it.longitude)


def _refresh_reality_check(db: Session, trip: Trip) -> dict:
    db.flush()
    db.refresh(trip)
    _recompute_day_distances(db, trip)
    db.flush()
    db.refresh(trip)
    items_dicts = [_serialize_item(i) for i in trip.itinerary_items]
    est_total = float((trip.budget_breakdown or {}).get("total_estimated", trip.total_budget))
    rc = reality_checker.validate(
        itinerary_items=items_dicts,
        total_budget=trip.total_budget,
        estimated_total_cost=est_total,
        travel_pace=trip.travel_pace,
        rail_option=trip.recommended_transport,
    )
    trip.reality_check = rc
    research = getattr(trip, "destination_research", None) or {}
    if research.get("attractions_ranked"):
        trip.coverage_report = itinerary_coverage_service.evaluate_coverage(
            research_payload=research,
            itinerary_items=items_dicts,
            days=trip.days,
            budget_per_person=trip.budget_per_person,
            travel_date=trip.start_date,
        )
    db.commit()
    return rc


@router.post("/api/trips/{trip_id}/itinerary", status_code=status.HTTP_201_CREATED)
def add_itinerary_item(
    trip_id: int,
    payload: ItineraryItemCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    day_items = [i for i in trip.itinerary_items if i.day_number == payload.day_number]
    day_items.sort(key=lambda x: (x.order_index, x.id))
    order_idx = payload.order_index if payload.order_index is not None else len(day_items)

    lat = payload.latitude
    lon = payload.longitude
    if lat is None or lon is None:
        stay = trip.recommended_accommodation or {}
        lat = stay.get("lat", 11.41)
        lon = stay.get("lon", 76.70)

    dist = 0.8
    if day_items and day_items[-1].latitude and day_items[-1].longitude:
        dist = haversine_km(day_items[-1].latitude, day_items[-1].longitude, lat, lon)
    t_mins = estimate_travel_minutes(dist)
    rec = recommend_local_transport(dist, travellers=trip.travellers_count, budget_tier=trip.selected_tier or "balanced")

    start_time = payload.start_time
    end_time = payload.end_time
    if payload.auto_place and day_items:
        anchor_prev = next(
            (i for i in reversed(day_items) if i.category != "transit" or i.day_number != trip.days),
            day_items[-1],
        )
        try:
            ph, pm = (int(x) for x in anchor_prev.end_time.split(":")[:2])
            s_mins = ph * 60 + pm + max(20, t_mins + 5)
            if s_mins >= 1110:
                s_mins = 540
            e_mins = min(1185, s_mins + payload.duration_mins)
            start_time = f"{s_mins // 60:02d}:{s_mins % 60:02d}"
            end_time = f"{e_mins // 60:02d}:{e_mins % 60:02d}"
        except Exception:
            pass
        ret_idx = next(
            (i.order_index for i in day_items if "Return Journey" in i.title),
            None,
        )
        if ret_idx is not None and order_idx >= ret_idx:
            order_idx = ret_idx

    resolved_meta = payload.source_meta or {}
    if not resolved_meta and getattr(trip, "destination_research", None):
        matched_attr = next(
            (
                a
                for a in (trip.destination_research.get("attractions_ranked") or [])
                if a.get("name", "").lower() == payload.title.strip().lower()
            ),
            None,
        )
        if matched_attr:
            resolved_meta = {
                "source_name": matched_attr.get("source_name"),
                "source_url": matched_attr.get("source_url"),
                "retrieved_at": matched_attr.get("retrieved_at"),
                "verification_status": matched_attr.get("verification_status"),
                "confidence_level": matched_attr.get("confidence_level"),
                "rating": matched_attr.get("rating"),
                "review_count": matched_attr.get("review_count"),
            }

    stop_dest_for_add = trip.destination
    for sp in (getattr(trip, "stops_plan", None) or []):
        dr = sp.get("day_range") or []
        if len(dr) == 2 and dr[0] <= payload.day_number <= dr[1]:
            stop_dest_for_add = sp.get("destination") or stop_dest_for_add
            break

    item = ItineraryItem(
        trip_id=trip.id,
        day_number=payload.day_number,
        order_index=order_idx,
        destination_name=stop_dest_for_add,
        title=payload.title.strip(),
        category=payload.category,
        location_name=payload.location_name or payload.title.strip(),
        latitude=lat,
        longitude=lon,
        start_time=start_time,
        end_time=end_time,
        opening_hours=payload.opening_hours,
        duration_mins=payload.duration_mins,
        distance_from_prev_km=dist,
        travel_duration_mins=t_mins,
        transport_suggestion=payload.transport_suggestion or rec["recommended_label"],
        estimated_cost=payload.estimated_cost,
        info_url=payload.info_url,
        notes=payload.notes,
        source_meta=resolved_meta,
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    rc_add = _refresh_reality_check(db, trip)
    db.refresh(trip)
    return {
        "item": _serialize_item(item),
        "reality_check": rc_add,
        "coverage_report": getattr(trip, "coverage_report", None) or {},
    }


@router.put("/api/itinerary/{item_id}")
def update_itinerary_item(
    item_id: int,
    payload: ItineraryItemUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(ItineraryItem).filter(ItineraryItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Itinerary item not found.")
    trip = get_owned_trip(db, item.trip_id, current_user.id)

    for field in (
        "day_number",
        "order_index",
        "title",
        "category",
        "location_name",
        "start_time",
        "end_time",
        "opening_hours",
        "duration_mins",
        "transport_suggestion",
        "estimated_cost",
        "info_url",
        "notes",
        "status",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(item, field, val)

    db.commit()
    db.refresh(item)
    rc_upd = _refresh_reality_check(db, trip)
    db.refresh(trip)
    return {
        "item": _serialize_item(item),
        "reality_check": rc_upd,
        "coverage_report": getattr(trip, "coverage_report", None) or {},
    }


@router.post("/api/trips/{trip_id}/itinerary/reorder")
def reorder_itinerary(
    trip_id: int,
    payload: ItineraryReorderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    by_id = {it.id: it for it in trip.itinerary_items}
    for entry in payload.items:
        it = by_id.get(int(entry.get("id", -1)))
        if not it:
            continue
        if entry.get("day_number") is not None:
            it.day_number = int(entry["day_number"])
        if entry.get("order_index") is not None:
            it.order_index = int(entry["order_index"])

    rc_reord = _refresh_reality_check(db, trip)
    db.refresh(trip)
    return {
        "reordered": True,
        "itinerary_items": [_serialize_item(i) for i in trip.itinerary_items],
        "reality_check": rc_reord,
        "coverage_report": getattr(trip, "coverage_report", None) or {},
    }


@router.post("/api/itinerary/{item_id}/replace")
def replace_itinerary_item(
    item_id: int,
    payload: ItineraryReplaceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(ItineraryItem).filter(ItineraryItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Itinerary item not found.")
    trip = get_owned_trip(db, item.trip_id, current_user.id)

    dest_data = destination_agent.resolve_destination(
        db=db,
        destination_name=trip.destination,
        interests=trip.interests or [],
    )
    existing_titles = {it.title.lower() for it in trip.itinerary_items}

    if payload.replacement_title:
        item.title = payload.replacement_title.strip()
        item.location_name = payload.replacement_title.strip()
        if payload.category:
            item.category = payload.category
        if payload.latitude is not None:
            item.latitude = payload.latitude
        if payload.longitude is not None:
            item.longitude = payload.longitude
        if payload.estimated_cost is not None:
            item.estimated_cost = payload.estimated_cost
        if payload.opening_hours:
            item.opening_hours = payload.opening_hours
        if payload.notes is not None:
            item.notes = payload.notes
    else:
        candidates = [
            s
            for s in (dest_data.get("spots_ranked") or [])
            if s.get("name", "").lower() not in existing_titles
        ] or (dest_data.get("spots_ranked") or [])
        nxt = next((c for c in candidates if c.get("name", "").lower() != item.title.lower()), None)
        if not nxt:
            raise HTTPException(status_code=404, detail="No alternative attractions available to swap.")
        item.title = nxt["name"]
        item.location_name = nxt["name"]
        item.category = nxt.get("category", item.category)
        item.latitude = nxt.get("lat", item.latitude)
        item.longitude = nxt.get("lon", item.longitude)
        item.opening_hours = nxt.get("opening_hours", item.opening_hours)
        item.estimated_cost = float(nxt.get("cost_inr", item.estimated_cost))
        item.info_url = nxt.get("source_url") or item.info_url
        item.notes = nxt.get("description", "Swapped to alternative destination attraction.")
        item.source_meta = {
            "source_name": nxt.get("source_name") or "Travel Research",
            "source_url": nxt.get("source_url"),
            "retrieved_at": nxt.get("retrieved_at"),
            "verification_status": nxt.get("verification_status", "verified"),
            "confidence_level": nxt.get("confidence_level", "medium"),
            "rating": nxt.get("rating"),
            "review_count": nxt.get("review_count"),
            "importance_tier": nxt.get("importance_tier"),
        }

    rc_repl = _refresh_reality_check(db, trip)
    db.refresh(item)
    db.refresh(trip)
    return {
        "item": _serialize_item(item),
        "reality_check": rc_repl,
        "coverage_report": getattr(trip, "coverage_report", None) or {},
    }


@router.post("/api/trips/{trip_id}/itinerary/days/{day_number}/regenerate")
def regenerate_itinerary_day(
    trip_id: int,
    day_number: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    if day_number < 1 or day_number > trip.days:
        raise HTTPException(status_code=422, detail=f"Day number must be between 1 and {trip.days}.")

    target_stop_dest = trip.destination
    for sp in (getattr(trip, "stops_plan", None) or []):
        dr = sp.get("day_range") or []
        if len(dr) == 2 and dr[0] <= day_number <= dr[1]:
            target_stop_dest = sp.get("destination") or target_stop_dest
            break

    mem_ctx = memory_agent.recall_for_planning(
        db=db, user_id=current_user.id, origin=trip.origin, destination=target_stop_dest
    )
    signals = mem_ctx.get("signals") or {}
    dest_data = destination_agent.resolve_destination(
        db=db,
        destination_name=target_stop_dest,
        interests=trip.interests or [],
        memory_signals=signals,
    )

    other_day_titles = {
        it.title
        for it in trip.itinerary_items
        if it.day_number != day_number
    }

    # Preserve departure/checkin or return transit anchors on day 1 / final day while refreshing sightseeing
    locked_items = [
        it
        for it in trip.itinerary_items
        if it.day_number == day_number and it.category in {"checkin", "transit"}
    ]
    for it in list(trip.itinerary_items):
        if it.day_number == day_number and it.category not in {"checkin", "transit"}:
            db.delete(it)
    db.flush()

    new_items = itinerary_agent.regenerate_day(
        destination_data=dest_data,
        day_number=day_number,
        travel_pace=trip.travel_pace,
        tier=trip.selected_tier,
        stay_option=trip.recommended_accommodation,
        memory_signals=signals,
        travellers_count=trip.travellers_count,
        exclude_titles=other_day_titles,
    )
    if day_number == 1 or day_number == trip.days:
        # Keep only one refreshed sightseeing or lunch highlight so anchors stay conflict-free
        new_items = [x for x in new_items if x["category"] not in {"checkin", "transit"}][:1]
        if day_number == 1 and new_items:
            new_items[0]["start_time"] = "15:00"
            new_items[0]["end_time"] = "17:00"
        elif day_number == trip.days and new_items:
            new_items[0]["start_time"] = "09:00"
            new_items[0]["end_time"] = "10:15"

    offset = len(locked_items)
    for idx, item_data in enumerate(new_items):
        db.add(
            ItineraryItem(
                trip_id=trip.id,
                day_number=day_number,
                order_index=offset + idx,
                destination_name=target_stop_dest,
                title=item_data["title"],
                category=item_data.get("category", "attraction"),
                location_name=item_data.get("location_name", ""),
                latitude=item_data.get("latitude"),
                longitude=item_data.get("longitude"),
                start_time=item_data.get("start_time", "09:00"),
                end_time=item_data.get("end_time", "11:00"),
                opening_hours=item_data.get("opening_hours", "08:00-18:00"),
                duration_mins=item_data.get("duration_mins", 90),
                distance_from_prev_km=item_data.get("distance_from_prev_km", 0.0),
                travel_duration_mins=item_data.get("travel_duration_mins", 15),
                transport_suggestion=item_data.get("transport_suggestion", "Local taxi / auto"),
                estimated_cost=item_data.get("estimated_cost", 0.0),
                info_url=item_data.get("info_url"),
                notes=item_data.get("notes", ""),
                source_meta=item_data.get("source_meta") or {},
            )
        )

    rc_regen = _refresh_reality_check(db, trip)
    db.refresh(trip)
    return {
        "day_number": day_number,
        "regenerated": True,
        "itinerary_items": [_serialize_item(i) for i in trip.itinerary_items],
        "reality_check": rc_regen,
        "coverage_report": getattr(trip, "coverage_report", None) or {},
    }


@router.delete("/api/itinerary/{item_id}")
def delete_itinerary_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.query(ItineraryItem).filter(ItineraryItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Itinerary item not found.")
    trip = get_owned_trip(db, item.trip_id, current_user.id)
    db.delete(item)
    db.commit()
    rc_del = _refresh_reality_check(db, trip)
    db.refresh(trip)
    return {
        "deleted": True,
        "item_id": item_id,
        "reality_check": rc_del,
        "coverage_report": getattr(trip, "coverage_report", None) or {},
    }


@router.get("/api/trips/{trip_id}/map-intelligence")
def get_trip_map_intelligence(
    trip_id: int,
    day: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    stops_plan = list(getattr(trip, "stops_plan", None) or [])
    route_segments = list(getattr(trip, "route_segments", None) or [])
    target_dest_for_map = trip.destination
    if stops_plan:
        if day is not None:
            for sp in stops_plan:
                dr = sp.get("day_range") or []
                if len(dr) == 2 and dr[0] <= day <= dr[1]:
                    target_dest_for_map = sp.get("destination") or target_dest_for_map
                    break
        else:
            target_dest_for_map = stops_plan[0].get("destination") or target_dest_for_map
    dest_data = destination_agent.resolve_destination(
        db=db,
        destination_name=target_dest_for_map,
        interests=trip.interests or [],
    )
    city_geo = lookup_city(target_dest_for_map) or {}
    terrain = (
        "hill"
        if any(
            k in trip.destination.lower()
            for k in ("ooty", "munnar", "manali", "coorg", "araku", "lambasingi", "shillong", "kodaikanal")
        )
        else "urban"
    )

    gateways = [
        {
            "id": "gw-station",
            "label": f"Railway Station: {dest_data.get('nearest_railway_station')}",
            "category": "station",
            "lat": dest_data.get("latitude"),
            "lon": dest_data.get("longitude"),
        }
    ]
    if city_geo.get("airport_name"):
        gateways.append(
            {
                "id": "gw-airport",
                "label": f"Airport: {city_geo['airport_name']} ({city_geo.get('airport', '')})",
                "category": "airport",
                "lat": float(dest_data.get("latitude", 11.41)) + 0.018,
                "lon": float(dest_data.get("longitude", 76.70)) - 0.016,
            }
        )

    stay = trip.recommended_accommodation or {}
    stay_pin = (
        {
            "id": "hotel-base",
            "label": f"Stay: {stay.get('name', 'Accommodation')}",
            "category": "hotel",
            "lat": stay.get("lat"),
            "lon": stay.get("lon"),
        }
        if stay.get("lat") and stay.get("lon")
        else None
    )

    itinerary_pins = []
    for item in trip.itinerary_items:
        if day is not None and item.day_number != day:
            continue
        if item.latitude is not None and item.longitude is not None:
            itinerary_pins.append(
                {
                    "id": str(item.id),
                    "label": item.title,
                    "category": item.category,
                    "lat": item.latitude,
                    "lon": item.longitude,
                    "day": item.day_number,
                    "time": f"{item.start_time}–{item.end_time}",
                    "notes": item.notes,
                    "transport_suggestion": getattr(item, "transport_suggestion", ""),
                }
            )

    waypoints_for_route = [p for p in ([stay_pin] + itinerary_pins) if p and p.get("lat") and p.get("lon")]
    route_plan = build_route_plan(
        waypoints=waypoints_for_route,
        travellers=trip.travellers_count,
        budget_tier=trip.selected_tier or "balanced",
        terrain=terrain,
    )

    def _norm_spot_text(val: Optional[str]) -> str:
        t = (val or "").strip().lower()
        for prefix in (
            "lunch:",
            "dinner:",
            "brunch:",
            "breakfast at ",
            "farewell brunch at ",
            "arrival & check-in:",
            "stay:",
        ):
            if t.startswith(prefix):
                t = t[len(prefix) :].strip()
        return " ".join("".join(ch if ch.isalnum() else " " for ch in t).split())

    scheduled_stems: list[str] = []
    scheduled_coords: list[tuple[float, float]] = []
    for it in trip.itinerary_items:
        for txt in (it.title, it.location_name):
            st = _norm_spot_text(txt)
            if st and len(st) >= 4:
                scheduled_stems.append(st)
        if (
            it.category not in {"transit", "checkin"}
            and it.latitude is not None
            and it.longitude is not None
        ):
            scheduled_coords.append((float(it.latitude), float(it.longitude)))

    def _is_already_scheduled(name: str, lat: Optional[float], lon: Optional[float]) -> bool:
        stem = _norm_spot_text(name)
        if stem and any(stem == s or stem in s or s in stem for s in scheduled_stems):
            return True
        if lat is not None and lon is not None:
            for s_lat, s_lon in scheduled_coords:
                if haversine_km(s_lat, s_lon, float(lat), float(lon)) < 0.06:
                    return True
        return False

    seen_attr_stems: set[str] = set()
    nearby_attractions = []
    for s in (dest_data.get("spots_ranked") or []):
        st = _norm_spot_text(s.get("name"))
        if not st or st in seen_attr_stems:
            continue
        seen_attr_stems.add(st)
        nearby_attractions.append(
            {
                "name": s["name"],
                "category": s.get("category", "attraction"),
                "lat": s.get("lat"),
                "lon": s.get("lon"),
                "cost_inr": s.get("cost_inr", 0),
                "already_scheduled": _is_already_scheduled(s["name"], s.get("lat"), s.get("lon")),
                "distance_from_stay_km": (
                    haversine_km(float(stay["lat"]), float(stay["lon"]), float(s["lat"]), float(s["lon"]))
                    if stay.get("lat") and stay.get("lon") and s.get("lat") and s.get("lon")
                    else None
                ),
            }
        )

    seen_rest_stems: set[str] = set()
    nearby_restaurants = []
    for r in (dest_data.get("restaurants") or []):
        st = _norm_spot_text(r.get("name"))
        if not st or st in seen_rest_stems:
            continue
        seen_rest_stems.add(st)
        nearby_restaurants.append(
            {
                "name": r["name"],
                "cuisine": r.get("cuisine", ""),
                "lat": r.get("lat"),
                "lon": r.get("lon"),
                "avg_cost_inr": r.get("avg_cost_inr", 350),
                "already_scheduled": _is_already_scheduled(r["name"], r.get("lat"), r.get("lon")),
                "distance_from_stay_km": (
                    haversine_km(float(stay["lat"]), float(stay["lon"]), float(r["lat"]), float(r["lon"]))
                    if stay.get("lat") and stay.get("lon") and r.get("lat") and r.get("lon")
                    else None
                ),
            }
        )

    return {
        "trip_id": trip.id,
        "origin": trip.origin,
        "destination": trip.destination,
        "is_multi_destination": bool(getattr(trip, "is_multi_destination", False)),
        "return_to_origin": bool(True if getattr(trip, "return_to_origin", None) is None else trip.return_to_origin),
        "stops_plan": stops_plan,
        "route_segments": route_segments,
        "route_summary": getattr(trip, "route_summary", None) or {},
        "gateways": gateways,
        "accommodation": stay_pin,
        "itinerary_pins": itinerary_pins,
        "nearby_attractions": nearby_attractions,
        "nearby_restaurants": nearby_restaurants,
        "route_plan": route_plan,
    }


@router.post("/api/map/route-plan")
def compute_map_route_plan(payload: RoutePlanRequest):
    return build_route_plan(
        waypoints=payload.waypoints,
        travellers=payload.travellers_count,
        budget_tier=payload.budget_tier,
        terrain=payload.terrain,
    )


def _hhmm_to_mins_safe(val: str, fallback: int = 540) -> int:
    try:
        parts = str(val).strip().split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return fallback


def _mins_to_hhmm_safe(total: int) -> str:
    clamped = max(0, min(23 * 60 + 55, total))
    return f"{clamped // 60:02d}:{clamped % 60:02d}"


def _resolve_day_time_overlaps(trip: Trip, day_number: int) -> list[str]:
    day_items = [i for i in trip.itinerary_items if i.day_number == day_number]
    day_items.sort(key=lambda x: (x.order_index, _hhmm_to_mins_safe(x.start_time), x.id))
    fixes: list[str] = []
    prev_end: Optional[int] = None
    for it in day_items:
        s_m = _hhmm_to_mins_safe(it.start_time, 540)
        dur = max(30, int(it.duration_mins or 75))
        e_m = _hhmm_to_mins_safe(it.end_time, s_m + dur)
        if e_m <= s_m:
            e_m = min(1350, s_m + dur)
        if prev_end is not None and s_m < prev_end + 10:
            new_start = min(1300, prev_end + 15)
            new_end = min(1360, new_start + dur)
            fixes.append(f"Shifted '{it.title}' on Day {day_number} to {_mins_to_hhmm_safe(new_start)}–{_mins_to_hhmm_safe(new_end)}")
            it.start_time = _mins_to_hhmm_safe(new_start)
            it.end_time = _mins_to_hhmm_safe(new_end)
            prev_end = new_end
        else:
            prev_end = e_m
    return fixes


def _swap_outdoor_for_indoor(db: Session, trip: Trip, day_number: int) -> Optional[str]:
    day_items = [i for i in trip.itinerary_items if i.day_number == day_number]
    outdoor = next(
        (i for i in day_items if str(i.category or "").lower() in {"nature", "adventure", "waterfall", "viewpoint"}),
        None,
    )
    if outdoor is None:
        return None
    dest_data = destination_agent.resolve_destination(
        db=db,
        destination_name=trip.destination,
        interests=trip.interests or [],
    )
    existing_titles = {it.title.lower() for it in trip.itinerary_items}
    sheltered = [
        s
        for s in (dest_data.get("spots_ranked") or [])
        if str(s.get("category") or "").lower() in {"historical", "local_experience", "shopping", "food"}
        and s.get("name", "").lower() not in existing_titles
    ]
    if sheltered:
        nxt = sheltered[0]
        old_title = outdoor.title
        outdoor.title = nxt["name"]
        outdoor.location_name = nxt["name"]
        outdoor.category = nxt.get("category", "historical")
        outdoor.latitude = nxt.get("lat", outdoor.latitude)
        outdoor.longitude = nxt.get("lon", outdoor.longitude)
        outdoor.estimated_cost = float(nxt.get("cost_inr", outdoor.estimated_cost))
        outdoor.notes = f"Swapped from '{old_title}' for sheltered indoor experience: {nxt.get('description', '')}"[:240]
        return f"Replaced outdoor '{old_title}' with sheltered '{nxt['name']}' on Day {day_number}"
    old_title = outdoor.title
    outdoor.title = f"{trip.destination} Heritage & Cafe Afternoon"
    outdoor.category = "local_experience"
    outdoor.notes = f"Moved indoors from '{old_title}' for sheltered comfort and regional craft exploration."
    return f"Swapped outdoor '{old_title}' with sheltered local experience on Day {day_number}"


@router.post("/api/trips/{trip_id}/copilot")
def run_itinerary_copilot(
    trip_id: int,
    payload: ItineraryCopilotRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Natural-language Co-Pilot for mutating a saved itinerary deterministically with Reality Checker validation.
    Examples: 'Make Day 2 more relaxed', 'Swap outdoor on Day 1 for indoor cafe',
    'Keep paid stops under ₹200', 'Fix timing overlaps', 'Add a sunset viewpoint to Day 2'.
    """
    trip = get_owned_trip(db, trip_id, current_user.id)
    text = payload.instruction.strip()
    low = text.lower()
    changes: list[str] = []

    day_match = re.search(r"\bday\s*(\d+)\b", low)
    target_day = int(day_match.group(1)) if day_match else None
    if target_day is not None:
        target_day = max(1, min(trip.days, target_day))

    # 1. Resolve timing overlaps / spacing fixes
    if any(k in low for k in ("overlap", "conflict", "fix", "timing", "spacing", "schedule", "gap")):
        scan_days = [target_day] if target_day else list(range(1, trip.days + 1))
        for d in scan_days:
            changes.extend(_resolve_day_time_overlaps(trip, d))

    # 2. Indoor / weather / cafe swap
    if any(k in low for k in ("indoor", "rain", "weather", "cafe", "coffee", "museum", "shelter", "swap")):
        use_day = target_day or 1
        swapped = _swap_outdoor_for_indoor(db, trip, use_day)
        if not swapped and target_day is None:
            for d in range(1, trip.days + 1):
                swapped = _swap_outdoor_for_indoor(db, trip, d)
                if swapped:
                    break
        if swapped:
            changes.append(swapped)

    # 3. Budget / cheaper / under ₹X trim
    cap_m = re.search(r"(?:under|below|max|less than)\s*₹?\s*(\d{2,5})", low)
    if cap_m or any(k in low for k in ("cheaper", "budget", "trim cost", "save money", "free")):
        cap = float(cap_m.group(1)) if cap_m else 250.0
        priciest = sorted(
            [
                i
                for i in trip.itinerary_items
                if i.category not in {"transit", "checkin", "food"}
                and (target_day is None or i.day_number == target_day)
                and float(i.estimated_cost or 0) > cap
            ],
            key=lambda x: float(x.estimated_cost or 0),
            reverse=True,
        )
        for rem in priciest[:2]:
            changes.append(f"Removed pricey stop '{rem.title}' (₹{int(rem.estimated_cost)} > ₹{int(cap)}) on Day {rem.day_number}")
            db.delete(rem)

    # 4. Fatigue recovery / move stops to tomorrow OR relax schedule density
    if any(k in low for k in ("tomorrow", "next day", "tired", "fatigue", "move ", "postpone")):
        src_day = target_day or 1
        next_day = min(trip.days, src_day + 1)
        count_m = 2 if any(w in low for w in ("two", "2", "couple")) else 1
        movable = sorted(
            [
                i
                for i in trip.itinerary_items
                if i.day_number == src_day
                and i.category not in {"transit", "checkin", "food"}
                and str(i.status or "planned").lower() != "completed"
            ],
            key=lambda x: x.order_index,
        )
        if next_day > src_day and movable:
            existing_next = [i for i in trip.itinerary_items if i.day_number == next_day]
            base_idx = len(existing_next)
            for idx_m, mv in enumerate(movable[:count_m]):
                mv.day_number = next_day
                mv.order_index = base_idx + idx_m
                mv.notes = f"Moved from Day {src_day} per Co-Pilot rest adjustment. {mv.notes or ''}".strip()[:240]
                changes.append(f"Moved '{mv.title}' from Day {src_day} to Day {next_day}")
            changes.extend(_resolve_day_time_overlaps(trip, src_day))
            changes.extend(_resolve_day_time_overlaps(trip, next_day))
        elif movable:
            for mv in movable[:count_m]:
                mv.status = "skipped"
                changes.append(f"Marked '{mv.title}' on Day {src_day} as skipped (final day)")
        trip.travel_pace = "relaxed"

    if any(k in low for k in ("relax", "lighter", "slow", "less packed", "fewer", "reduce", "pace")):
        use_day = target_day or (2 if trip.days >= 2 else 1)
        removable = [
            i
            for i in trip.itinerary_items
            if i.day_number == use_day and i.category not in {"transit", "checkin", "food"}
        ]
        if len(removable) > 1:
            removable.sort(key=lambda x: x.order_index, reverse=True)
            drop = removable[0]
            changes.append(f"Dropped '{drop.title}' on Day {use_day} to create a more relaxed pace")
            db.delete(drop)
        trip.travel_pace = "relaxed"
        changes.extend(_resolve_day_time_overlaps(trip, use_day))

    # 5. Add a place / hidden gem / sunset viewpoint / food experience
    if any(k in low for k in ("add ", "include ", "sunset", "hidden gem", "viewpoint", "breakfast", "dinner")):
        use_day = target_day or (min(trip.days, 2) if trip.days >= 2 else 1)
        dest_data = destination_agent.resolve_destination(
            db=db, destination_name=trip.destination, interests=trip.interests or []
        )
        existing_titles = {it.title.lower() for it in trip.itinerary_items}
        cands = [
            s
            for s in (dest_data.get("spots_ranked") or [])
            if s.get("name", "").lower() not in existing_titles
        ]
        if "hidden" in low:
            cands.sort(key=lambda x: 0 if x.get("is_hidden_gem") else 1)
        elif "sunset" in low or "viewpoint" in low:
            cands.sort(key=lambda x: 0 if x.get("category") in {"viewpoint", "nature"} else 1)
        if cands:
            pick = cands[0]
            day_items = [i for i in trip.itinerary_items if i.day_number == use_day]
            new_item = ItineraryItem(
                trip_id=trip.id,
                day_number=use_day,
                order_index=len(day_items),
                title=pick["name"],
                category=pick.get("category", "attraction"),
                location_name=pick["name"],
                latitude=pick.get("lat"),
                longitude=pick.get("lon"),
                start_time="16:30" if "sunset" in low else "15:00",
                end_time="18:00" if "sunset" in low else "16:30",
                opening_hours=pick.get("opening_hours") or "07:00-18:30",
                duration_mins=int(pick.get("duration_mins") or 90),
                estimated_cost=float(pick.get("cost_inr") or 0),
                notes=pick.get("description") or f"Added by Co-Pilot for '{text}'",
                source_meta={
                    "source_name": pick.get("source_name") or "TripMind Co-Pilot",
                    "verification_status": pick.get("verification_status", "verified"),
                },
            )
            db.add(new_item)
            changes.append(f"Added '{pick['name']}' to Day {use_day}")

    # Default helpful fallback: resolve overlaps + clarify if instruction matched no structural rule
    if not changes:
        for d in range(1, trip.days + 1):
            changes.extend(_resolve_day_time_overlaps(trip, d))
        if not changes:
            changes.append(f"Audited itinerary against '{text}': timeline is already conflict-free and balanced.")

    rc = _refresh_reality_check(db, trip)
    db.refresh(trip)
    return {
        "instruction": text,
        "changes_applied": changes,
        "summary": "; ".join(changes),
        "reality_check": rc,
        "coverage_report": getattr(trip, "coverage_report", None) or {},
    }


@router.post("/api/trips/{trip_id}/proactive-alerts/apply")
def apply_proactive_alert_fix(
    trip_id: int,
    payload: ProactiveAlertApplyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    d_type = payload.disruption_type.lower()
    day_num = max(1, min(trip.days, int(payload.affected_day or 1)))
    changes: list[str] = []

    if d_type == "bad_weather":
        msg = _swap_outdoor_for_indoor(db, trip, day_num)
        if msg:
            changes.append(msg)
    elif d_type in {"itinerary_change", "schedule_conflict"}:
        changes.extend(_resolve_day_time_overlaps(trip, day_num))
    elif d_type == "unexpected_expense":
        bb = dict(trip.budget_breakdown or {})
        cats = dict(bb.get("categories") or {})
        old_local = float(cats.get("local_transport") or 0)
        add_buf = round(max(450.0, old_local * 0.25), 2)
        cats["local_transport"] = round(old_local + add_buf, 2)
        bb["categories"] = cats
        bb["total_estimated"] = round(float(bb.get("total_estimated") or 0) + add_buf, 2)
        bb["remaining_budget"] = round(float(trip.total_budget or 0) - bb["total_estimated"], 2)
        bb["local_transport_note"] = (
            f"{bb.get('local_transport_note', '')} · Proactive +₹{int(add_buf):,} proximity cushion added."
        ).strip(" ·")
        trip.budget_breakdown = bb
        changes.append(f"Added proactive +₹{int(add_buf):,} local-transport cushion for outlying stay distance")
    elif d_type == "missed_connection":
        changes.extend(_resolve_day_time_overlaps(trip, 1))
        changes.append("Prepared Day 1 direct junction cab fallback buffer on transfer window")

    if not changes:
        changes.extend(_resolve_day_time_overlaps(trip, day_num))
        if not changes:
            changes.append(f"Validated Day {day_num} timings and buffers cleanly.")

    rc = _refresh_reality_check(db, trip)
    db.refresh(trip)
    return {
        "applied": True,
        "alert_id": payload.alert_id,
        "changes_applied": changes,
        "reality_check": rc,
    }
