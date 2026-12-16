from typing import Any, Literal
from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.budget_agent import budget_agent
from app.agents.orchestrator import orchestrator
from app.agents.reality_checker import reality_checker
from app.api.deps import get_current_user, get_owned_trip
from app.core.database import get_db
from app.models.db_models import ItineraryItem, TravelFeedback, Trip, User
from app.schemas.schemas import (
    FeedbackCreateRequest,
    TripCreateRequest,
    TripUpdateRequest,
    WhatIfRequest,
)
from app.services.hindsight_service import hindsight_service
from app.services.itinerary_coverage_service import itinerary_coverage_service
from app.services.persistence_service import persistence_service

router = APIRouter(tags=["Trips & AI Planner"])


def _serialize_item(item: ItineraryItem) -> dict:
    return {
        "id": item.id,
        "trip_id": item.trip_id,
        "day_number": item.day_number,
        "order_index": item.order_index,
        "title": item.title,
        "category": item.category,
        "location_name": item.location_name,
        "latitude": item.latitude,
        "longitude": item.longitude,
        "start_time": item.start_time,
        "end_time": item.end_time,
        "opening_hours": item.opening_hours,
        "duration_mins": getattr(item, "duration_mins", 90) or 90,
        "distance_from_prev_km": item.distance_from_prev_km,
        "travel_duration_mins": item.travel_duration_mins,
        "transport_suggestion": getattr(item, "transport_suggestion", "Local taxi / auto") or "Local taxi / auto",
        "estimated_cost": item.estimated_cost,
        "info_url": getattr(item, "info_url", None),
        "notes": item.notes,
        "status": item.status,
        "source_meta": getattr(item, "source_meta", None) or {},
    }


def _serialize_trip(trip: Trip, include_items: bool = True) -> dict:
    data = {
        "id": trip.id,
        "user_id": trip.user_id,
        "title": trip.title,
        "origin": trip.origin,
        "destination": trip.destination,
        "start_date": trip.start_date,
        "end_date": trip.end_date,
        "days": trip.days,
        "travellers_count": trip.travellers_count,
        "budget_per_person": trip.budget_per_person,
        "total_budget": trip.total_budget,
        "transportation_preference": trip.transportation_preference,
        "accommodation_preference": trip.accommodation_preference,
        "interests": trip.interests or [],
        "travel_pace": trip.travel_pace,
        "status": trip.status,
        "selected_tier": trip.selected_tier,
        "plan_variants": trip.plan_variants or {},
        "recommended_transport": trip.recommended_transport or {},
        "recommended_accommodation": trip.recommended_accommodation or {},
        "budget_breakdown": trip.budget_breakdown or {},
        "reality_check": trip.reality_check or {},
        "memory_influence": trip.memory_influence or [],
        "reasoning_summary": trip.reasoning_summary or "",
        "search_id": trip.search_id,
        "selected_journey_id": trip.selected_journey_id,
        "selected_journey_snapshot": trip.selected_journey_snapshot or {},
        "recommendations_snapshot": trip.recommendations_snapshot or {},
        "destination_research": getattr(trip, "destination_research", None) or {},
        "coverage_report": getattr(trip, "coverage_report", None) or {},
        "created_at": trip.created_at.isoformat() if trip.created_at else None,
    }
    if include_items:
        data["itinerary_items"] = [_serialize_item(i) for i in trip.itinerary_items]
    return data


@router.post("/api/trips", status_code=status.HTTP_201_CREATED)
def create_trip(
    payload: TripCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    selected_journey = None
    selected_transport_opt = payload.selected_transport_option
    if payload.selected_journey_id is not None:
        selected_journey = persistence_service.get_owned_selected_journey(
            db, payload.selected_journey_id, current_user.id
        )
        if not selected_transport_opt:
            selected_transport_opt = selected_journey.option_snapshot or {}

    if payload.search_id is not None:
        persistence_service.get_owned_search(db, payload.search_id, current_user.id)

    plan = orchestrator.plan_trip(
        db=db,
        user_id=current_user.id,
        origin=payload.origin,
        destination=payload.destination,
        start_date=payload.start_date,
        days=payload.days,
        travellers_count=payload.travellers_count,
        budget_per_person=payload.budget_per_person,
        total_budget=payload.total_budget,
        transportation_preference=payload.transportation_preference,
        accommodation_preference=payload.accommodation_preference,
        interests=payload.interests,
        travel_pace=payload.travel_pace,
        selected_tier=payload.selected_tier,
        use_hindsight=payload.use_hindsight,
        selected_transport_option=selected_transport_opt,
        selected_accommodation_option=payload.selected_accommodation_option,
    )

    trip = Trip(
        user_id=current_user.id,
        title=payload.title or plan["title"],
        origin=payload.origin.strip(),
        destination=payload.destination.strip(),
        start_date=payload.start_date,
        end_date=plan["end_date"],
        days=payload.days,
        travellers_count=payload.travellers_count,
        budget_per_person=payload.budget_per_person,
        total_budget=plan["total_budget"],
        transportation_preference=payload.transportation_preference,
        accommodation_preference=payload.accommodation_preference,
        interests=payload.interests,
        travel_pace=payload.travel_pace,
        status="planned",
        selected_tier=plan["selected_tier"],
        plan_variants=plan["plan_variants"],
        recommended_transport=plan["recommended_transport"],
        recommended_accommodation=plan["recommended_accommodation"],
        budget_breakdown=plan["budget_breakdown"],
        reality_check=plan["reality_check"],
        memory_influence=plan["memory_influence"],
        reasoning_summary=plan["reasoning_summary"],
        search_id=payload.search_id or (selected_journey.search_id if selected_journey else None),
        selected_journey_id=payload.selected_journey_id,
        selected_journey_snapshot=selected_transport_opt or {},
        recommendations_snapshot=payload.recommendations_snapshot or {},
        destination_research=plan.get("destination_research") or {},
        coverage_report=plan.get("coverage_report") or {},
    )
    db.add(trip)
    db.flush()

    if selected_journey is not None:
        selected_journey.trip_id = trip.id

    for idx, item_data in enumerate(plan["itinerary_items"]):
        db.add(_build_itinerary_item(trip.id, item_data, idx))

    db.commit()
    db.refresh(trip)

    res = _serialize_trip(trip)
    res["hindsight_mode"] = plan["hindsight_mode"]
    res["llm_mode"] = plan["llm_mode"]
    return res


@router.get("/api/trips")
def list_trips(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trips = (
        db.query(Trip)
        .filter(Trip.user_id == current_user.id)
        .order_by(Trip.created_at.desc())
        .all()
    )
    return {"trips": [_serialize_trip(t, include_items=False) for t in trips], "count": len(trips)}


_LEGACY_GENERIC_ITEM_MARKERS = (
    "Central Heritage & Nature Park",
    "Scenic Viewpoint & Lake",
    "Old Bazaar & Cultural Walk",
    "Courtyard Kitchen",
)


def _has_legacy_generic_items(trip: Trip) -> bool:
    return any(
        marker in (item.title or "")
        for item in (trip.itinerary_items or [])
        for marker in _LEGACY_GENERIC_ITEM_MARKERS
    )


def _build_itinerary_item(trip_id: int, item_data: dict[str, Any], idx: int) -> ItineraryItem:
    return ItineraryItem(
        trip_id=trip_id,
        day_number=item_data["day_number"],
        order_index=item_data.get("order_index", idx),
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


def _sync_or_upgrade_trip_research(
    db: Session,
    trip: Trip,
    user_id: int,
    force_refresh: bool = False,
) -> None:
    from app.agents.destination_agent import destination_agent
    from app.agents.memory_agent import memory_agent

    mem_ctx = memory_agent.recall_for_planning(
        db=db, user_id=user_id, origin=trip.origin, destination=trip.destination
    )
    has_legacy = _has_legacy_generic_items(trip)

    if force_refresh or not has_legacy:
        dest_data = destination_agent.resolve_destination(
            db=db,
            destination_name=trip.destination,
            interests=trip.interests or [],
            memory_signals=mem_ctx.get("signals") or {},
            budget_per_person=trip.budget_per_person,
            days=trip.days,
            travellers_count=trip.travellers_count,
            travel_date=trip.start_date,
            force_refresh=force_refresh,
        )

    if has_legacy:
        selected_transport = (
            trip.selected_journey_snapshot
            if getattr(trip, "selected_journey_snapshot", None)
            else (trip.recommended_transport if getattr(trip, "recommended_transport", None) else None)
        )
        selected_accommodation = (
            trip.recommended_accommodation
            if getattr(trip, "recommended_accommodation", None)
            else None
        )
        # Drop stale country-centroid stay coordinates so upgraded trips use researched destination stays
        if selected_accommodation and (
            abs(float(selected_accommodation.get("lat") or 0) - 20.5937) < 0.15
            and abs(float(selected_accommodation.get("lon") or 0) - 78.9629) < 0.15
        ):
            selected_accommodation = None
        plan = orchestrator.plan_trip(
            db=db,
            user_id=user_id,
            origin=trip.origin,
            destination=trip.destination,
            start_date=trip.start_date,
            days=trip.days,
            travellers_count=trip.travellers_count,
            budget_per_person=trip.budget_per_person,
            total_budget=trip.total_budget,
            transportation_preference=trip.transportation_preference,
            accommodation_preference=trip.accommodation_preference,
            interests=list(trip.interests or []),
            travel_pace=trip.travel_pace,
            selected_tier=trip.selected_tier or "balanced",
            use_hindsight=True,
            selected_transport_option=selected_transport,
            selected_accommodation_option=selected_accommodation,
        )
        trip.plan_variants = plan["plan_variants"]
        trip.recommended_accommodation = plan["recommended_accommodation"]
        trip.budget_breakdown = plan["budget_breakdown"]
        trip.reality_check = plan["reality_check"]
        trip.memory_influence = plan["memory_influence"]
        trip.reasoning_summary = plan["reasoning_summary"]
        trip.destination_research = plan.get("destination_research") or {}
        trip.coverage_report = plan.get("coverage_report") or {}
        db.query(ItineraryItem).filter(ItineraryItem.trip_id == trip.id).delete(synchronize_session=False)
        for idx, item_data in enumerate(plan["itinerary_items"]):
            db.add(_build_itinerary_item(trip.id, item_data, idx))
        db.commit()
        db.refresh(trip)
        return

    research_summary = {
        "destination_name": dest_data.get("destination_name") or dest_data.get("name"),
        "state": dest_data.get("state"),
        "country": dest_data.get("country"),
        "overview": dest_data.get("overview", ""),
        "latitude": dest_data.get("latitude"),
        "longitude": dest_data.get("longitude"),
        "nearest_railway_station": dest_data.get("nearest_railway_station"),
        "station_code": dest_data.get("station_code"),
        "best_time_to_visit": dest_data.get("best_time_to_visit"),
        "retrieved_at": dest_data.get("retrieved_at"),
        "cache_hit": dest_data.get("cache_hit", False),
        "provider_status": dest_data.get("provider_status", []),
        "identification_sources": dest_data.get("identification_sources", []),
        "nearby_circuits": dest_data.get("nearby_circuits", []),
        "local_transportation": dest_data.get("local_transportation", []),
        "weather_summary": dest_data.get("weather_summary", {}),
        "attractions_ranked": dest_data.get("attractions_ranked", []),
        "unverified_rejected": dest_data.get("unverified_rejected", []),
    }
    items_dicts = [_serialize_item(i) for i in trip.itinerary_items]
    cov = itinerary_coverage_service.evaluate_coverage(
        research_payload=dest_data,
        itinerary_items=items_dicts,
        days=trip.days,
        budget_per_person=trip.budget_per_person,
        travel_date=trip.start_date,
        memory_signals=mem_ctx.get("signals") or {},
    )
    trip.destination_research = research_summary
    trip.coverage_report = cov
    db.commit()
    db.refresh(trip)


@router.get("/api/trips/{trip_id}")
def get_trip(
    trip_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    has_legacy = _has_legacy_generic_items(trip)
    has_research = bool(getattr(trip, "destination_research", None))
    if has_legacy or not has_research:
        try:
            _sync_or_upgrade_trip_research(db, trip, current_user.id, force_refresh=False)
        except Exception as exc:
            import logging

            logging.getLogger(__name__).warning("Auto research upgrade skipped for trip %s: %s", trip_id, exc)
    return _serialize_trip(trip)


@router.put("/api/trips/{trip_id}")
def update_trip(
    trip_id: int,
    payload: TripUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    if payload.title is not None:
        trip.title = payload.title
    if payload.status is not None:
        trip.status = payload.status
    if payload.travel_pace is not None:
        trip.travel_pace = payload.travel_pace
    if payload.selected_tier is not None and payload.selected_tier in (trip.plan_variants or {}):
        _apply_tier_variant(db, trip, payload.selected_tier)
    db.commit()
    db.refresh(trip)
    return _serialize_trip(trip)


@router.delete("/api/trips/{trip_id}")
def delete_trip(
    trip_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    db.delete(trip)
    db.commit()
    return {"deleted": True, "trip_id": trip_id}


def _apply_tier_variant(db: Session, trip: Trip, tier: str) -> None:
    variant = (trip.plan_variants or {}).get(tier)
    if not variant:
        return
    trip.selected_tier = tier
    trip.recommended_transport = variant.get("recommended_transport", {})
    trip.recommended_accommodation = variant.get("recommended_accommodation", {})
    trip.budget_breakdown = variant.get("budget_breakdown", {})
    trip.reality_check = variant.get("reality_check", {})

    # Replace itinerary items with the selected tier's schedule
    db.query(ItineraryItem).filter(ItineraryItem.trip_id == trip.id).delete()
    for idx, item_data in enumerate(variant.get("itinerary_items", [])):
        db.add(
            ItineraryItem(
                trip_id=trip.id,
                day_number=item_data["day_number"],
                order_index=item_data.get("order_index", idx),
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
    if getattr(trip, "destination_research", None):
        trip.coverage_report = itinerary_coverage_service.evaluate_coverage(
            research_payload=trip.destination_research,
            itinerary_items=variant.get("itinerary_items", []),
            days=trip.days,
            budget_per_person=trip.budget_per_person,
            travel_date=trip.start_date,
        )


@router.post("/api/trips/{trip_id}/select-plan")
def select_plan_tier(
    trip_id: int,
    tier: Literal["budget", "balanced", "comfort"] = Body(..., embed=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    if tier not in (trip.plan_variants or {}):
        raise HTTPException(status_code=400, detail=f"Plan tier '{tier}' not found for this trip.")
    _apply_tier_variant(db, trip, tier)
    db.commit()
    db.refresh(trip)
    return _serialize_trip(trip)


@router.post("/api/trips/{trip_id}/reality-check")
def run_reality_check(
    trip_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    items_dicts = [_serialize_item(i) for i in trip.itinerary_items]
    est_total = float((trip.budget_breakdown or {}).get("total_estimated", trip.total_budget))
    result = reality_checker.validate(
        itinerary_items=items_dicts,
        total_budget=trip.total_budget,
        estimated_total_cost=est_total,
        travel_pace=trip.travel_pace,
        rail_option=trip.recommended_transport,
    )
    trip.reality_check = result
    db.commit()
    return result


@router.post("/api/trips/{trip_id}/research-refresh")
def refresh_trip_destination_research(
    trip_id: int,
    force_refresh: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    _sync_or_upgrade_trip_research(db, trip, current_user.id, force_refresh=force_refresh)
    return _serialize_trip(trip)


@router.post("/api/trips/{trip_id}/what-if")
def simulate_what_if(
    trip_id: int,
    payload: WhatIfRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    return budget_agent.simulate_what_if(
        trip=trip,
        items=trip.itinerary_items,
        budget_delta=payload.budget_delta,
        extra_days=payload.extra_days,
        transport_mode=payload.transport_mode,
        remove_activity_id=payload.remove_activity_id,
        closer_hotel=payload.closer_hotel,
    )


@router.post("/api/trips/{trip_id}/feedback")
def submit_feedback(
    trip_id: int,
    payload: FeedbackCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    fb = TravelFeedback(
        trip_id=trip.id,
        selected_journey_id=payload.selected_journey_id,
        user_id=current_user.id,
        rating=payload.rating,
        liked_aspects=payload.liked_aspects,
        disliked_aspects=payload.disliked_aspects,
        transport_satisfactory=payload.transport_satisfactory,
        duration_acceptable=payload.duration_acceptable,
        fare_reasonable=payload.fare_reasonable,
        accommodation_suitable=payload.accommodation_suitable,
        matched_preferences=payload.matched_preferences,
        would_choose_again=payload.would_choose_again,
        notes=payload.notes,
        retained_to_hindsight=payload.retain_to_hindsight,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)

    retained = None
    if payload.retain_to_hindsight:
        summary_parts = [f"Trip {trip.origin} to {trip.destination} rated {payload.rating}/5."]
        if payload.transport_satisfactory is not None:
            summary_parts.append(
                "Transport option was satisfactory." if payload.transport_satisfactory else "Transport option was unsatisfactory."
            )
        if payload.fare_reasonable is not None:
            summary_parts.append("Fare felt reasonable." if payload.fare_reasonable else "Fare felt too high.")
        if payload.duration_acceptable is not None:
            summary_parts.append("Journey duration was acceptable." if payload.duration_acceptable else "Journey duration felt too long.")
        if payload.liked_aspects:
            summary_parts.append(f"Liked: {', '.join(payload.liked_aspects)}.")
        if payload.disliked_aspects:
            summary_parts.append(f"Disliked: {', '.join(payload.disliked_aspects)}.")
        if payload.notes:
            summary_parts.append(f"Traveller note: {payload.notes}")
        retained = hindsight_service.retain(
            db=db,
            user_id=current_user.id,
            content=" ".join(summary_parts),
            memory_type="experience",
            context="post_trip_feedback",
            tags=[trip.destination.lower(), "feedback"],
            confidence_type="observed",
            metadata={"trip_id": str(trip.id), "rating": str(payload.rating)},
            trip_id=trip.id,
            source_experience=f"Trip feedback: {trip.origin} -> {trip.destination}",
            respect_privacy=True,
        )

    return {"feedback_id": fb.id, "retained_memory": retained}
