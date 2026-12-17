from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.agents.destination_agent import destination_agent
from app.api.deps import get_current_user, get_optional_current_user
from app.core.database import get_db
from app.models.db_models import Destination, SavedDestination, TravelSearch, User
from app.schemas.schemas import (
    AccommodationSearchRequest,
    BusSearchRequest,
    CombinedTravelSearchRequest,
    ConversationalTripParseRequest,
    FlightSearchRequest,
    NearbySpotsExpenseRequest,
    RailwaySearchRequest,
    RecommendationRequest,
    SelectJourneyRequest,
)
from app.services.accommodation_service import accommodation_service
from app.services.bus_service import (
    fetch_bus_systems,
    fetch_live_buses,
    fetch_transit_alerts,
    search_buses,
)
from app.services.flight_service import search_flights
from app.services.geo_service import get_map_provider_status
from app.services.hindsight_service import hindsight_service
from app.services.multi_destination_service import multi_destination_service
from app.services.persistence_service import persistence_service
from app.services.railway_service import search_railways
from app.services.recommendation_service import recommendation_service
from app.services.travel_search_service import travel_search_service
from app.services.weather_service import get_weather_for_location

router = APIRouter(tags=["Travel Discovery"])


@router.post("/api/railways/search")
def railway_search(
    payload: RailwaySearchRequest,
    sort_by: str = Query(default="recommended"),
    max_transfers: Optional[int] = Query(default=None),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = search_railways(
            source=payload.source,
            destination=payload.destination,
            travel_date=payload.travel_date,
            travellers=payload.travellers,
            preferred_class=payload.preferred_class,
            sort_by=sort_by,
            max_transfers=max_transfers,
            max_budget=payload.max_budget,
            preferred_departure_time=payload.preferred_departure_time,
            journey_type=payload.journey_type,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    if current_user is not None:
        saved_search = persistence_service.save_travel_search(
            db=db,
            user_id=current_user.id,
            search_type="train",
            origin=payload.source,
            destination=payload.destination,
            departure_date=payload.travel_date,
            return_date=None,
            adults=payload.travellers,
            children=0,
            preferences={
                "preferred_class": payload.preferred_class,
                "max_budget": payload.max_budget,
                "preferred_departure_time": payload.preferred_departure_time,
                "journey_type": payload.journey_type,
            },
            options_payloads=res["journeys"],
            data_sources={"rail_meta": {"data_source": res["data_source"]}},
            is_live=res["is_live"],
        )
        res["search_id"] = saved_search.id
        res["journeys"] = [
            persistence_service.serialize_option(opt)
            for opt in saved_search.transport_options
        ]
    return res


@router.get("/api/buses/systems")
def list_bus_systems(query: Optional[str] = Query(default=None)):
    systems = fetch_bus_systems(query=query)
    return {"systems": systems, "count": len(systems)}


@router.get("/api/buses/live")
def get_live_bus_positions(
    system: str = Query(min_length=2),
    route: Optional[str] = Query(default=None),
    limit: int = Query(default=12, ge=1, le=30),
):
    return fetch_live_buses(system=system, route=route, limit=limit)


@router.get("/api/buses/alerts")
def get_bus_transit_alerts(
    system: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    limit: int = Query(default=8, ge=1, le=25),
):
    alerts = fetch_transit_alerts(system=system, city=city, limit=limit)
    return {"alerts": alerts, "count": len(alerts)}


@router.post("/api/buses/search")
def bus_search(
    payload: BusSearchRequest,
    sort_by: str = Query(default="recommended"),
    max_transfers: Optional[int] = Query(default=None),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = search_buses(
            source=payload.source,
            destination=payload.destination,
            system=payload.system,
            departure_time=payload.departure_time,
            travel_date=payload.travel_date,
            travellers=payload.travellers,
            bus_type=payload.bus_type,
            sort_by=sort_by,
            max_transfers=max_transfers,
            max_budget=payload.max_budget,
            preferred_departure_time=payload.preferred_departure_time,
            journey_type=payload.journey_type,
            include_live_transit=payload.include_live_transit,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    options_list = res.get("buses") if res.get("buses") is not None else res.get("journeys", [])
    if current_user is not None and options_list:
        saved_search = persistence_service.save_travel_search(
            db=db,
            user_id=current_user.id,
            search_type="bus",
            origin=payload.source,
            destination=payload.destination,
            departure_date=res["travel_date"],
            return_date=None,
            adults=payload.travellers,
            children=0,
            preferences={
                "system": res.get("system_id") or payload.system,
                "bus_type": payload.bus_type,
                "max_budget": payload.max_budget,
                "preferred_departure_time": payload.preferred_departure_time,
                "journey_type": payload.journey_type,
            },
            options_payloads=options_list,
            data_sources={
                "bus_meta": {
                    "data_source": res["data_source"],
                    "system_id": res.get("system_id"),
                }
            },
            is_live=res["is_live"],
        )
        res["search_id"] = saved_search.id
        serialized = [
            persistence_service.serialize_option(opt)
            for opt in saved_search.transport_options
        ]
        res["buses"] = serialized
        res["journeys"] = serialized
    return res


@router.post("/api/flights/search")
def flight_search(
    payload: FlightSearchRequest,
    sort_by: str = Query(default="recommended"),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    try:
        res = search_flights(
            origin=payload.origin,
            destination=payload.destination,
            departure_date=payload.departure_date,
            return_date=payload.return_date,
            adults=payload.adults,
            children=payload.children,
            cabin_class=payload.cabin_class,
            max_budget=payload.max_budget,
            preferred_departure_time=payload.preferred_departure_time,
            preferred_airlines=payload.preferred_airlines,
            max_connections=payload.max_connections,
            sort_by=sort_by,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    if current_user is not None:
        saved_search = persistence_service.save_travel_search(
            db=db,
            user_id=current_user.id,
            search_type="flight",
            origin=payload.origin,
            destination=payload.destination,
            departure_date=payload.departure_date,
            return_date=payload.return_date,
            adults=payload.adults,
            children=payload.children,
            preferences={
                "cabin_class": payload.cabin_class,
                "max_budget": payload.max_budget,
                "preferred_departure_time": payload.preferred_departure_time,
                "preferred_airlines": payload.preferred_airlines,
                "max_connections": payload.max_connections,
            },
            options_payloads=res["flights"],
            data_sources={"flight_meta": {"data_source": res["data_source"]}},
            is_live=res["is_live"],
        )
        res["search_id"] = saved_search.id
        res["flights"] = [
            persistence_service.serialize_option(opt)
            for opt in saved_search.transport_options
        ]
    return res



@router.post("/api/travel/search")
def combined_travel_search(
    payload: CombinedTravelSearchRequest,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    try:
        return travel_search_service.search_combined(
            db=db,
            user_id=current_user.id if current_user else None,
            origin=payload.origin,
            destination=payload.destination,
            departure_date=payload.departure_date,
            return_date=payload.return_date,
            adults=payload.adults,
            children=payload.children,
            preferred_class=payload.preferred_class,
            cabin_class=payload.cabin_class,
            bus_type=payload.bus_type,
            max_budget=payload.max_budget,
            preferred_departure_time=payload.preferred_departure_time,
            preferred_airlines=payload.preferred_airlines,
            max_connections=payload.max_connections,
            journey_type=payload.journey_type,
            modes=list(payload.modes),
            force_refresh=payload.force_refresh,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.post("/api/travel/recommendations")
def generate_travel_recommendations(
    payload: RecommendationRequest,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    trains = []
    flights = []
    buses = []
    search_id = payload.search_id
    origin = payload.origin or ""
    destination = payload.destination or ""
    rail_meta = {}
    flight_meta = {}
    bus_meta = {}
    last_updated = None

    if search_id is not None:
        if current_user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to reference a saved search.",
            )
        search_row = persistence_service.get_owned_search(db, search_id, current_user.id)
        search_meta = persistence_service.serialize_search(search_row)
        if search_meta.get("is_expired"):
            # Revalidate transparently if cache expired
            refreshed = travel_search_service.search_combined(
                db=db,
                user_id=current_user.id,
                origin=search_row.origin,
                destination=search_row.destination,
                departure_date=search_row.departure_date,
                return_date=search_row.return_date,
                adults=search_row.adults,
                children=search_row.children,
                preferred_class=payload.preferred_class or "3A",
                cabin_class=payload.cabin_class,
                bus_type=payload.bus_type or "any",
                max_budget=payload.max_budget,
                modes=list(payload.modes) if payload.modes else None,
                force_refresh=True,
            )
            search_id = refreshed["search_id"]
            trains = refreshed["trains"]
            flights = refreshed["flights"]
            buses = refreshed.get("buses", [])
            rail_meta = refreshed["rail_meta"]
            flight_meta = refreshed["flight_meta"]
            bus_meta = refreshed.get("bus_meta", {})
            origin = refreshed["origin"]
            destination = refreshed["destination"]
            last_updated = refreshed["last_updated"]
        else:
            opts = [
                persistence_service.serialize_option(o)
                for o in search_row.transport_options
            ]
            trains = [o for o in opts if o["mode"] == "train"]
            flights = [o for o in opts if o["mode"] == "flight"]
            buses = [o for o in opts if o["mode"] == "bus"]
            ds = search_row.data_sources or {}
            rail_meta = ds.get("rail_meta", {})
            flight_meta = ds.get("flight_meta", {})
            bus_meta = ds.get("bus_meta", {})
            origin = search_row.origin
            destination = search_row.destination
            last_updated = ds.get("last_updated")
    else:
        if not payload.origin or not payload.destination or not payload.departure_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Provide either search_id or origin, destination, and departure_date.",
            )
        try:
            search_res = travel_search_service.search_combined(
                db=db,
                user_id=current_user.id if current_user else None,
                origin=payload.origin,
                destination=payload.destination,
                departure_date=payload.departure_date,
                return_date=payload.return_date,
                adults=payload.adults,
                children=payload.children,
                preferred_class=payload.preferred_class or "3A",
                cabin_class=payload.cabin_class,
                bus_type=payload.bus_type or "any",
                max_budget=payload.max_budget,
                preferred_departure_time=payload.preferred_departure_time or "any",
                preferred_airlines=payload.preferred_airlines,
                max_connections=payload.max_connections,
                modes=list(payload.modes) if payload.modes else None,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
        search_id = search_res["search_id"]
        trains = search_res["trains"]
        flights = search_res["flights"]
        buses = search_res.get("buses", [])
        rail_meta = search_res["rail_meta"]
        flight_meta = search_res["flight_meta"]
        bus_meta = search_res.get("bus_meta", {})
        origin = search_res["origin"]
        destination = search_res["destination"]
        last_updated = search_res["last_updated"]

    overrides = {
        "max_budget": payload.max_budget,
        "preferred_mode": payload.preferred_mode,
        "preferred_departure_time": payload.preferred_departure_time,
        "preferred_train_class": payload.preferred_train_class or payload.preferred_class,
        "cabin_class": payload.cabin_class,
        "bus_type": payload.bus_type,
        "preferred_airline": payload.preferred_airline,
        "preferred_airlines": payload.preferred_airlines,
        "comfort_preference": payload.comfort_preference,
        "max_duration_hours": payload.max_duration_hours,
        "direct_only": payload.direct_only,
        "travel_party_type": payload.travel_party_type,
        "adults": payload.adults,
        "children": payload.children,
        "current_instruction": payload.current_instruction,
    }
    rec = recommendation_service.generate_recommendations(
        db=db,
        user=current_user,
        origin=origin,
        destination=destination,
        trains=trains,
        flights=flights,
        buses=buses,
        preference_overrides=overrides,
        use_ai_explanations=payload.use_ai_explanations,
        use_hindsight=payload.use_hindsight,
    )
    return {
        "search_id": search_id,
        "origin": origin,
        "destination": destination,
        "trains": trains,
        "flights": flights,
        "buses": buses,
        "rail_meta": rail_meta,
        "flight_meta": flight_meta,
        "bus_meta": bus_meta,
        "last_updated": last_updated,
        **rec,
    }


@router.get("/api/recommendations/personalisation-comparison")
def get_personalisation_comparison(
    search_id: Optional[int] = Query(default=None),
    current_instruction: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Compare real Without Hindsight baseline ranking vs With Hindsight personalised ranking on stored search results."""
    if search_id is not None:
        search_row = persistence_service.get_owned_search(db, search_id, current_user.id)
    else:
        search_row = (
            db.query(TravelSearch)
            .filter(TravelSearch.user_id == current_user.id)
            .order_by(TravelSearch.created_at.desc())
            .first()
        )
        if not search_row:
            return {
                "has_search": False,
                "message": "Run a train + flight search first to compare Baseline vs Hindsight rankings.",
                "comparison": None,
            }

    opts = [persistence_service.serialize_option(o) for o in search_row.transport_options]
    trains = [o for o in opts if o["mode"] == "train"]
    flights = [o for o in opts if o["mode"] == "flight"]
    buses = [o for o in opts if o["mode"] == "bus"]
    rec = recommendation_service.generate_recommendations(
        db=db,
        user=current_user,
        origin=search_row.origin,
        destination=search_row.destination,
        trains=trains,
        flights=flights,
        buses=buses,
        preference_overrides={"current_instruction": current_instruction},
        use_ai_explanations=False,
        use_hindsight=True,
    )
    return {
        "has_search": True,
        "search_id": search_row.id,
        "origin": search_row.origin,
        "destination": search_row.destination,
        "departure_date": search_row.departure_date,
        "comparison": rec.get("personalisation_comparison"),
        "hindsight_status": rec.get("hindsight_status"),
    }


@router.post("/api/travel/select-journey", status_code=status.HTTP_201_CREATED)
def select_journey(
    payload: SelectJourneyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    saved = persistence_service.save_selected_journey(
        db=db,
        user_id=current_user.id,
        mode=payload.mode,
        option_snapshot=payload.option_snapshot,
        recommendation_category=payload.recommendation_category,
        search_id=payload.search_id,
        transport_option_id=payload.transport_option_id,
        recommendation_meta=payload.recommendation_meta,
    )

    # Retain meaningful, reusable preference insight into Hindsight
    snap = payload.option_snapshot or {}
    carrier = snap.get("carrier_name") or snap.get("train_name") or snap.get("airline_name") or payload.mode.title()
    origin = snap.get("origin") or snap.get("source") or "origin"
    dest = snap.get("destination") or "destination"
    fare = snap.get("total_fare")
    dur = snap.get("duration_label") or ""
    dep = snap.get("departure_time") or ""
    transfers = snap.get("transfers") if snap.get("transfers") is not None else snap.get("stops", 0)
    rejected = (payload.recommendation_meta or {}).get("rejected_alternatives") or []

    fare_part = f"at ₹{int(fare):,}" if fare is not None else "with provider schedule"
    if payload.mode == "train":
        transfer_text = "direct" if transfers == 0 else ("1 transfer" if transfers == 1 else f"{transfers} transfers")
        insight_text = (
            f"For {origin} to {dest}, traveller selected train {carrier} {fare_part} ({dur}, dep {dep}, "
            f"{transfer_text}, category {payload.recommendation_category})"
        )
        if rejected:
            insight_text += f" over alternatives ({', '.join(str(r) for r in rejected[:2])})"
        insight_text += " — favours affordable rail journeys when duration stays practical."
        tags = ["train", "budget" if (fare is not None and float(fare) <= 3500) else "rail", str(dest).lower()]
    elif payload.mode == "bus":
        transfer_text = "direct coach" if transfers == 0 else f"{transfers} transfer"
        insight_text = (
            f"For {origin} to {dest}, traveller selected bus {carrier} {fare_part} ({dur}, dep {dep}, "
            f"{transfer_text}, category {payload.recommendation_category})"
        )
        if rejected:
            insight_text += f" over alternatives ({', '.join(str(r) for r in rejected[:2])})"
        insight_text += " — comfortable intercity coach travel along road corridors."
        tags = ["bus", "coach", "budget" if (fare is not None and float(fare) <= 3500) else "road", str(dest).lower()]
    else:
        insight_text = (
            f"For {origin} to {dest}, traveller selected {'direct ' if transfers == 0 else ''}flight {carrier} "
            f"{fare_part} ({dur}, dep {dep}, category {payload.recommendation_category})"
        )
        if rejected:
            insight_text += f" instead of {', '.join(str(r) for r in rejected[:2])}"
        insight_text += " — values convenient, time-efficient flight connections."
        tags = ["flight", "direct" if transfers == 0 else "air", str(dest).lower()]

    retained = hindsight_service.retain(
        db=db,
        user_id=current_user.id,
        content=insight_text,
        memory_type="preference" if payload.recommendation_category in {"budget", "comfort"} else "experience",
        context="journey_selection",
        tags=tags,
        confidence_type="observed",
        metadata={
            "selected_journey_id": str(saved.id),
            "route": f"{origin} -> {dest}",
            "mode": payload.mode,
            "category": payload.recommendation_category,
            "fare": str(fare) if fare is not None else "unavailable",
        },
        source_experience=f"Selected {carrier} ({origin} → {dest})",
        respect_privacy=True,
    )

    out = persistence_service.serialize_selected_journey(saved)
    out["retained_memory"] = retained
    return out


@router.get("/api/travel/searches")
def list_user_searches(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    searches = persistence_service.get_user_recent_searches(db, current_user.id, limit=15)
    return {"searches": searches, "count": len(searches)}


@router.get("/api/travel/selected-journeys")
def list_selected_journeys(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    journeys = persistence_service.get_user_selected_journeys(db, current_user.id, limit=20)
    return {"selected_journeys": journeys, "count": len(journeys)}


@router.get("/api/destinations")
def list_destinations(
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    saved_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(lambda: None),
):
    destinations = db.query(Destination).order_by(Destination.name.asc()).all()
    results = []
    for d in destinations:
        if category and category.lower() != "all":
            cats_l = [c.lower() for c in (d.categories or [])]
            if category.lower() not in cats_l:
                continue
        if search:
            q = search.strip().lower()
            if q not in d.name.lower() and q not in d.state.lower() and q not in d.tagline.lower():
                continue
        results.append(
            {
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
                "categories": d.categories,
                "best_time_to_visit": d.best_time_to_visit,
                "avg_daily_budget_inr": d.avg_daily_budget_inr,
                "nearest_railway_station": d.nearest_railway_station,
                "station_code": d.station_code,
                "attractions": d.attractions,
                "hidden_gems": d.hidden_gems,
                "restaurants": d.restaurants,
                "local_experiences": d.local_experiences,
                "accommodation_suggestions": d.accommodation_suggestions,
                "weather_summary": d.weather_summary,
            }
        )
    return {"destinations": results, "count": len(results)}


@router.get("/api/destinations/research")
def research_destination_endpoint(
    destination: str = Query(..., min_length=2),
    interests: Optional[str] = Query(default=None),
    days: int = Query(default=4, ge=1, le=21),
    travellers_count: int = Query(default=2, ge=1, le=20),
    budget_per_person: float = Query(default=15000.0, gt=0),
    travel_date: Optional[str] = Query(default=None),
    force_refresh: bool = Query(default=False),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    from app.agents.memory_agent import memory_agent

    interest_list = (
        [i.strip() for i in interests.split(",") if i.strip()]
        if interests
        else ((current_user.profile.interests if current_user and current_user.profile else None) or [])
    )
    mem_signals: dict = {}
    if current_user is not None:
        mem_ctx = memory_agent.recall_for_planning(
            db=db,
            user_id=current_user.id,
            origin=current_user.home_city or "Hyderabad",
            destination=destination,
            respect_personalization=True,
        )
        mem_signals = mem_ctx.get("signals") or {}

    return destination_agent.resolve_destination(
        db=db,
        destination_name=destination,
        interests=interest_list,
        memory_signals=mem_signals,
        budget_per_person=budget_per_person,
        days=days,
        travellers_count=travellers_count,
        travel_date=travel_date,
        force_refresh=force_refresh,
    )


@router.get("/api/destinations/recommendations")
def recommend_destinations(
    origin: Optional[str] = Query(default=None),
    travel_date: Optional[str] = Query(default=None),
    budget_per_person: Optional[float] = Query(default=None, gt=0),
    travellers_count: Optional[int] = Query(default=None, ge=1, le=20),
    days: Optional[int] = Query(default=None, ge=1, le=30),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    quick_filter: Optional[str] = Query(default=None),
    accessibility_only: bool = Query(default=False),
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    return destination_agent.recommend_destinations(
        db=db,
        user=current_user,
        origin=origin,
        travel_date=travel_date,
        budget_per_person=budget_per_person,
        travellers_count=travellers_count,
        days=days,
        category=category,
        search=search,
        quick_filter=quick_filter,
        accessibility_only=accessibility_only,
    )


@router.get("/api/destinations/saved")
def get_saved_destinations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    saved = (
        db.query(SavedDestination)
        .filter(SavedDestination.user_id == current_user.id)
        .all()
    )
    return {"saved_destination_ids": [s.destination_id for s in saved]}


@router.post("/api/destinations/{destination_id}/save")
def toggle_save_destination(
    destination_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dest = db.query(Destination).filter(Destination.id == destination_id).first()
    if not dest:
        raise HTTPException(status_code=404, detail="Destination not found.")

    existing = (
        db.query(SavedDestination)
        .filter(
            SavedDestination.user_id == current_user.id,
            SavedDestination.destination_id == destination_id,
        )
        .first()
    )
    if existing:
        db.delete(existing)
        db.commit()
        return {"saved": False, "destination_id": destination_id}

    db.add(SavedDestination(user_id=current_user.id, destination_id=destination_id))
    db.commit()
    return {"saved": True, "destination_id": destination_id}


@router.get("/api/accommodations")
def list_accommodations(
    destination: Optional[str] = Query(default=None),
    tier: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(Destination)
    if destination:
        query = query.filter(Destination.name.ilike(f"%{destination.strip()}%"))
    items = []
    for dest in query.all():
        for stay in dest.accommodation_suggestions or []:
            if tier and stay.get("tier") != tier.lower():
                continue
            items.append(
                {
                    **stay,
                    "destination": dest.name,
                    "state": dest.state,
                }
            )
    return {"accommodations": items, "count": len(items)}


@router.post("/api/accommodations/search")
def search_accommodations(
    payload: AccommodationSearchRequest,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    try:
        return accommodation_service.search(
            db=db,
            destination=payload.destination,
            check_in=payload.check_in,
            check_out=payload.check_out,
            guests=payload.guests,
            rooms=payload.rooms,
            max_budget_per_night=payload.max_budget_per_night,
            accommodation_type=payload.accommodation_type,
            amenities=payload.amenities,
            user=current_user,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.get("/api/weather")
async def get_weather(city: str = Query(..., min_length=2)):
    return await get_weather_for_location(city)


@router.post("/api/travel/nearby-spots")
def discover_nearby_spots(
    payload: NearbySpotsExpenseRequest,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    merged_interests = payload.interests or (
        list((current_user.profile.interests if current_user and current_user.profile else []) or [])
    )
    return multi_destination_service.discover_nearby_spots_and_expenses(
        db=db,
        origin=payload.origin,
        destination=payload.destination,
        travellers_count=payload.travellers_count,
        days=payload.days,
        accommodation_preference=payload.accommodation_preference,
        interests=merged_interests,
        base_transport_cost=payload.base_transport_cost,
        base_trip_cost=payload.base_trip_cost,
        budget_cap=payload.budget_cap,
        included_spots=payload.included_spots,
        included_hubs=payload.included_hubs,
    )


@router.post("/api/travel/parse-prompt")
def parse_conversational_trip_prompt(
    payload: ConversationalTripParseRequest,
    current_user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    return multi_destination_service.parse_conversational_trip_request(
        db=db,
        prompt=payload.prompt,
        user=current_user,
    )


@router.get("/api/integrations/status")
def get_integrations_status():
    from app.core.config import get_settings

    settings = get_settings()
    return {
        "llm_mode": settings.llm_mode,
        "hindsight_mode": settings.hindsight_mode,
        "map_provider": get_map_provider_status(),
        "railway_mode": settings.railway_mode,
        "bus_mode": settings.bus_mode,
        "flight_mode": settings.flight_mode,
        "accommodation_mode": settings.accommodation_mode,
        "google_auth_mode": settings.google_auth_mode,
        "weather_mode": "openweathermap_live" if settings.OPENWEATHER_API_KEY else "open_meteo_with_seasonal_fallback",
    }
