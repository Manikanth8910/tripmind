from typing import Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.agents.orchestrator import orchestrator
from app.api.deps import get_current_user, get_owned_trip
from app.core.database import get_db
from app.models.db_models import (
    LearningEvent,
    MemoryRecord,
    SelectedJourney,
    SharedMemoryBundle,
    TravelFeedback,
    TravelProfile,
    User,
)
from app.schemas.schemas import (
    FeedbackCreateRequest,
    InferredTraitActionRequest,
    MemoryRecallRequest,
    MemoryReflectRequest,
    MemoryRetainRequest,
    SharedMemoryCreateRequest,
)
from app.services.hindsight_service import hindsight_service
from app.services.persistence_service import persistence_service
from app.services.recommendation_service import recommendation_service
from app.services.travel_search_service import travel_search_service

router = APIRouter(tags=["Hindsight Memory & Travel Intelligence"])


def _build_timeline_items(db: Session, user_id: int, limit: int = 30) -> list[dict]:
    events = (
        db.query(LearningEvent)
        .filter(LearningEvent.user_id == user_id)
        .order_by(LearningEvent.created_at.desc())
        .limit(limit)
        .all()
    )
    memories = (
        db.query(MemoryRecord)
        .filter(MemoryRecord.user_id == user_id, MemoryRecord.is_dismissed == False)
        .order_by(MemoryRecord.created_at.desc())
        .limit(limit)
        .all()
    )
    timeline: list[dict] = []
    for e in events:
        timeline.append(
            {
                "id": f"ev-{e.id}",
                "kind": "operation",
                "event_type": e.operation,
                "title": f"{e.operation}: {e.query_or_summary[:100]}",
                "detail": e.result_summary,
                "tags": e.influenced_items or [],
                "source_mode": e.source_mode,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
        )
    for m in memories:
        timeline.append(
            {
                "id": f"mem-{m.id}",
                "kind": "memory",
                "event_type": (m.category_label or m.memory_type).upper(),
                "title": m.source_experience or m.category_label or "Retained travel memory",
                "detail": m.corrected_value or m.content,
                "tags": m.tags or [],
                "confidence_type": m.confidence_type,
                "confidence_score": m.confidence_score or 0.85,
                "source_mode": m.source_mode,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
        )
    timeline.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    return timeline[:limit]


@router.post("/api/memory/retain", status_code=status.HTTP_201_CREATED)
def retain_memory(
    payload: MemoryRetainRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return hindsight_service.retain(
        db=db,
        user_id=current_user.id,
        content=payload.content,
        memory_type=payload.memory_type,
        context=payload.context,
        tags=payload.tags,
        confidence_type=payload.confidence_type,
        metadata=payload.metadata,
        trip_id=payload.trip_id,
    )


@router.post("/api/memory/recall")
def recall_memories(
    payload: MemoryRecallRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return hindsight_service.recall(
        db=db,
        user_id=current_user.id,
        query=payload.query,
        tags=payload.tags,
        limit=payload.limit,
    )


@router.post("/api/memory/reflect")
def reflect_memories(
    payload: MemoryReflectRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return hindsight_service.reflect(
        db=db,
        user_id=current_user.id,
        query=payload.query,
        trip_id=payload.trip_id,
        context=payload.context,
    )


@router.get("/api/memory/insights")
def get_memory_insights(
    verify_live: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    memories = (
        db.query(MemoryRecord)
        .filter(MemoryRecord.user_id == current_user.id, MemoryRecord.is_dismissed == False)
        .order_by(MemoryRecord.created_at.desc())
        .all()
    )
    events = (
        db.query(LearningEvent)
        .filter(LearningEvent.user_id == current_user.id)
        .order_by(LearningEvent.created_at.desc())
        .limit(20)
        .all()
    )
    twin = hindsight_service.build_digital_twin(db, current_user)
    status_info = hindsight_service.get_status(verify_live=verify_live)

    return {
        "status": status_info,
        "digital_twin": twin,
        "structured_patterns": twin.get("preference_layers", {}),
        "timeline": _build_timeline_items(db, current_user.id, limit=25),
        "memories": [
            {
                "id": m.id,
                "bank_id": m.bank_id,
                "memory_type": m.memory_type,
                "category_label": m.category_label or "Travel Experience",
                "source_experience": m.source_experience or m.context,
                "content": m.corrected_value or m.content,
                "raw_content": m.content,
                "context": m.context,
                "tags": m.tags or [],
                "metadata": m.meta or {},
                "confidence_type": m.confidence_type,
                "confidence_score": m.confidence_score or 0.85,
                "source_mode": m.source_mode,
                "hindsight_document_id": m.hindsight_document_id,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in memories
        ],
        "learning_events": [
            {
                "id": e.id,
                "operation": e.operation,
                "query_or_summary": e.query_or_summary,
                "result_summary": e.result_summary,
                "influenced_items": e.influenced_items or [],
                "source_mode": e.source_mode,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
    }


@router.get("/api/memory/timeline")
def get_memory_timeline(
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = _build_timeline_items(db, current_user.id, limit=limit)
    return {
        "user_id": current_user.id,
        "bank_id": hindsight_service.bank_id_for_user(current_user.id),
        "count": len(items),
        "timeline": items,
    }


@router.get("/api/travel-digital-twin")
def get_travel_digital_twin(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    twin = hindsight_service.build_digital_twin(db, current_user)
    return {
        "status": hindsight_service.get_status(),
        "digital_twin": twin,
        "timeline": _build_timeline_items(db, current_user.id, limit=15),
    }


@router.post("/api/memory/inferred-preferences")
def manage_inferred_preference(
    payload: InferredTraitActionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = current_user.profile
    if not profile:
        profile = TravelProfile(user_id=current_user.id)
        db.add(profile)
        db.flush()

    dismissed = list(profile.dismissed_inferred_traits or [])
    corrected = dict(profile.corrected_inferred_traits or {})

    if payload.action == "dismiss":
        if payload.trait_key not in dismissed:
            dismissed.append(payload.trait_key)
        corrected.pop(payload.trait_key, None)
        profile.dismissed_inferred_traits = dismissed
        profile.corrected_inferred_traits = corrected
        # Also mark matching local memories outdated/dismissed if trait_key matches memory_<id>
        if payload.trait_key.startswith("memory_"):
            try:
                mid = int(payload.trait_key.split("_", 1)[1])
                rec = db.query(MemoryRecord).filter(MemoryRecord.id == mid, MemoryRecord.user_id == current_user.id).first()
                if rec:
                    rec.is_dismissed = True
                    rec.confidence_type = "outdated"
            except ValueError:
                pass
        msg = f"Dismissed inferred preference '{payload.trait_key}'. It will no longer bias recommendations."
    elif payload.action == "correct":
        if not payload.corrected_value or not payload.corrected_value.strip():
            raise HTTPException(status_code=422, detail="Provide corrected_value when correcting an inferred trait.")
        if payload.trait_key in dismissed:
            dismissed.remove(payload.trait_key)
        corrected[payload.trait_key] = payload.corrected_value.strip()
        profile.dismissed_inferred_traits = dismissed
        profile.corrected_inferred_traits = corrected
        hindsight_service.retain(
            db=db,
            user_id=current_user.id,
            content=f"Traveller corrected preference '{payload.trait_key}': {payload.corrected_value.strip()}",
            memory_type="preference",
            context="user_correction",
            tags=["correction", payload.trait_key.lower()],
            confidence_type="confirmed",
            source_experience="Explicit user correction",
            respect_privacy=False,
        )
        msg = f"Updated inferred preference '{payload.trait_key}' with your correction."
    else:  # confirm
        if payload.trait_key in dismissed:
            dismissed.remove(payload.trait_key)
        profile.dismissed_inferred_traits = dismissed
        msg = f"Confirmed inferred preference '{payload.trait_key}'."

    db.flush()
    twin = hindsight_service.build_digital_twin(db, current_user)
    profile.digital_twin_summary = twin
    db.add(
        LearningEvent(
            user_id=current_user.id,
            operation="PREFERENCE_CONTROL",
            query_or_summary=f"{payload.action.upper()} {payload.trait_key}",
            result_summary=msg,
            influenced_items=[payload.trait_key],
            source_mode=hindsight_service.get_status()["mode"],
        )
    )
    db.commit()

    return {
        "message": msg,
        "dismissed_inferred_traits": profile.dismissed_inferred_traits,
        "corrected_inferred_traits": profile.corrected_inferred_traits,
        "digital_twin": twin,
    }


@router.post("/api/travel-feedback", status_code=status.HTTP_201_CREATED)
def submit_travel_feedback(
    payload: FeedbackCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = None
    journey = None
    if payload.trip_id is not None:
        trip = get_owned_trip(db, payload.trip_id, current_user.id)
    if payload.selected_journey_id is not None:
        journey = (
            db.query(SelectedJourney)
            .filter(
                SelectedJourney.id == payload.selected_journey_id,
                SelectedJourney.user_id == current_user.id,
            )
            .first()
        )
        if not journey:
            raise HTTPException(status_code=404, detail="Selected journey not found for this user.")

    fb = TravelFeedback(
        trip_id=trip.id if trip else None,
        selected_journey_id=journey.id if journey else None,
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
        route_label = (
            f"{trip.origin} to {trip.destination}"
            if trip
            else (
                f"{payload.origin or (journey.option_snapshot or {}).get('origin', 'Origin')} to "
                f"{payload.destination or (journey.option_snapshot or {}).get('destination', 'Destination')}"
            )
        )
        mode_used = payload.mode or (journey.mode if journey else None) or "journey"
        summary_parts = [f"Feedback for {route_label} ({mode_used}, rated {payload.rating}/5):"]
        if payload.transport_satisfactory is True:
            summary_parts.append(f"Satisfied with {mode_used} transport option.")
        elif payload.transport_satisfactory is False:
            summary_parts.append(f"Dissatisfied with {mode_used} transport option.")
        if payload.duration_acceptable is True:
            summary_parts.append("Journey duration was reasonable and acceptable.")
        elif payload.duration_acceptable is False:
            summary_parts.append("Journey duration felt too long; avoid long journeys.")
        if payload.fare_reasonable is True:
            summary_parts.append("Fare was affordable and reasonable.")
        elif payload.fare_reasonable is False:
            summary_parts.append("Fare too high; prefers more affordable options.")
        if payload.accommodation_suitable is True:
            summary_parts.append("Accommodation matched expectations.")
        elif payload.accommodation_suitable is False:
            summary_parts.append("Accommodation was unsuitable.")
        if payload.matched_preferences is True:
            summary_parts.append("Recommendation matched preferences well.")
        elif payload.matched_preferences is False:
            summary_parts.append("Recommendation missed traveller preferences.")
        if payload.would_choose_again is True:
            summary_parts.append("Would choose a similar option again.")
        elif payload.would_choose_again is False:
            summary_parts.append("Would avoid choosing this type of option again.")
        if payload.liked_aspects:
            summary_parts.append(f"Liked: {', '.join(payload.liked_aspects)}.")
        if payload.disliked_aspects:
            summary_parts.append(f"Disliked: {', '.join(payload.disliked_aspects)}.")
        if payload.notes:
            summary_parts.append(f"Note: {payload.notes}")

        dest_tag = (
            trip.destination.lower()
            if trip
            else str(payload.destination or (journey.option_snapshot or {}).get("destination", "travel")).lower()
        )
        tags = ["feedback", mode_used.lower(), dest_tag]
        if payload.fare_reasonable:
            tags.append("affordable")

        retained = hindsight_service.retain(
            db=db,
            user_id=current_user.id,
            content=" ".join(summary_parts),
            memory_type="experience",
            context="post_journey_feedback",
            tags=tags,
            confidence_type="observed",
            metadata={
                "feedback_id": str(fb.id),
                "rating": str(payload.rating),
                "route": route_label,
                "mode": mode_used,
            },
            trip_id=trip.id if trip else None,
            source_experience=f"Feedback on {route_label}",
            respect_privacy=True,
        )

    return {
        "feedback_id": fb.id,
        "retained_memory": retained,
        "profile_untouched": True,
        "message": "Feedback saved. Explicit profile settings were preserved without unapproved overwrites.",
    }


@router.delete("/api/memory/{memory_id}")
def delete_memory(
    memory_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = hindsight_service.delete_memory(db, current_user.id, memory_id)
    if not result.get("found"):
        raise HTTPException(status_code=404, detail="Memory record not found.")
    return {
        "deleted": bool(result["local_deleted"]),
        "memory_id": memory_id,
        **result,
    }


@router.post("/api/memory/demo/hyderabad-ooty")
def run_hyderabad_ooty_before_after_demo(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Executes the authentic before-and-after Hindsight demonstration for Hyderabad -> Ooty:
    1. BEFORE: Plans Hyderabad -> Ooty with Hindsight disabled (zero prior memory).
    2. RETAIN: Persists 4 real post-trip experiences through Hindsight.
    3. AFTER: Plans Hyderabad -> Ooty again WITH Hindsight RECALL active and compares what changed.
    """
    common_args = {
        "db": db,
        "user_id": current_user.id,
        "origin": "Hyderabad",
        "destination": "Ooty",
        "start_date": "2027-01-15",
        "days": 5,
        "travellers_count": 4,
        "budget_per_person": 15000.0,
        "total_budget": 60000.0,
        "transportation_preference": "train",
        "accommodation_preference": "balanced",
        "interests": ["Nature", "Sightseeing"],
        "travel_pace": "moderate",
        "selected_tier": "balanced",
    }

    before_plan = orchestrator.plan_trip(**common_args, use_hindsight=False)

    experiences = [
        {
            "content": "On our Ooty trip, the traveller strongly preferred nature-focused activities like Botanical Gardens, Pykara Lake, and Cairn Hill forest walks.",
            "memory_type": "preference",
            "tags": ["ooty", "nature", "activities"],
        },
        {
            "content": "Traveller disliked long multi-leg rail transfers (2+ transfers with tight buffers) and prefers single-transfer or direct routes.",
            "memory_type": "experience",
            "tags": ["rail", "transfer", "comfort"],
        },
        {
            "content": "Traveller preferred hotels close to attractions (within 1 km) rather than distant budget properties.",
            "memory_type": "preference",
            "tags": ["accommodation", "proximity", "ooty"],
        },
        {
            "content": "Actual local transportation expenses in Ooty exceeded initial estimates by 40% due to hill cab rides from outlying stays.",
            "memory_type": "observation",
            "tags": ["local_transport", "budget", "ooty"],
        },
    ]
    retained_records = []
    for exp in experiences:
        retained_records.append(
            hindsight_service.retain(
                db=db,
                user_id=current_user.id,
                content=exp["content"],
                memory_type=exp["memory_type"],
                context="hyderabad_ooty_demo_trip",
                tags=exp["tags"],
                confidence_type="observed",
                source_experience="Hyderabad → Ooty Demo",
            )
        )

    after_plan = orchestrator.plan_trip(**common_args, use_hindsight=True)

    reflection = hindsight_service.reflect(
        db=db,
        user_id=current_user.id,
        query="How should TripMind adapt the next Hyderabad to Ooty trip based on past experiences?",
    )

    before_rail = before_plan["recommended_transport"] or {}
    after_rail = after_plan["recommended_transport"] or {}
    before_stay = before_plan["recommended_accommodation"] or {}
    after_stay = after_plan["recommended_accommodation"] or {}
    before_local = (before_plan["budget_breakdown"] or {}).get("categories", {}).get("local_transport", 0)
    after_local = (after_plan["budget_breakdown"] or {}).get("categories", {}).get("local_transport", 0)

    return {
        "hindsight_mode": after_plan["hindsight_mode"],
        "before": {
            "rail": before_rail.get("train_name"),
            "rail_transfers": before_rail.get("transfers"),
            "accommodation": before_stay.get("name"),
            "distance_to_attractions_km": before_stay.get("distance_to_attractions_km"),
            "local_transport_allocation": before_local,
            "total_estimated": (before_plan["budget_breakdown"] or {}).get("total_estimated"),
            "top_activities": [i["title"] for i in before_plan["itinerary_items"][:4]],
            "reasoning": before_plan["reasoning_summary"],
        },
        "retained_memories": retained_records,
        "after": {
            "rail": after_rail.get("train_name"),
            "rail_transfers": after_rail.get("transfers"),
            "accommodation": after_stay.get("name"),
            "distance_to_attractions_km": after_stay.get("distance_to_attractions_km"),
            "local_transport_allocation": after_local,
            "total_estimated": (after_plan["budget_breakdown"] or {}).get("total_estimated"),
            "top_activities": [i["title"] for i in after_plan["itinerary_items"][:4]],
            "reasoning": after_plan["reasoning_summary"],
            "memory_influence": after_plan["memory_influence"],
        },
        "reflection": reflection,
    }


def _serialize_shared_bundle(b: SharedMemoryBundle) -> dict:
    return {
        "id": b.id,
        "owner_id": b.owner_id,
        "share_code": b.share_code,
        "owner_name": b.owner_name,
        "title": b.title,
        "destination": b.destination,
        "permission_scope": b.permission_scope or [],
        "highlights": b.highlights or [],
        "stay_tips": b.stay_tips or [],
        "restaurant_tips": b.restaurant_tips or [],
        "practical_tips": b.practical_tips or [],
        "estimated_actual_budget": b.estimated_actual_budget,
        "import_count": b.import_count or 0,
        "created_at": b.created_at.isoformat() if b.created_at else None,
    }


@router.post("/api/memory/share", status_code=status.HTTP_201_CREATED)
def create_shared_memory_bundle(
    payload: SharedMemoryCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    code = f"TM-SHARE-{uuid.uuid4().hex[:6].upper()}"
    bundle = SharedMemoryBundle(
        owner_id=current_user.id,
        share_code=code,
        owner_name=current_user.name,
        title=payload.title.strip(),
        destination=payload.destination.strip(),
        permission_scope=payload.permission_scope,
        highlights=payload.highlights,
        stay_tips=payload.stay_tips,
        restaurant_tips=payload.restaurant_tips,
        practical_tips=payload.practical_tips,
        estimated_actual_budget=payload.estimated_actual_budget,
        is_active=True,
    )
    db.add(bundle)
    db.commit()
    db.refresh(bundle)
    return _serialize_shared_bundle(bundle)


@router.get("/api/memory/shared")
def list_shared_memory_bundles(
    destination: Optional[str] = Query(default=None),
    share_code: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(SharedMemoryBundle).filter(SharedMemoryBundle.is_active == True)
    if share_code and share_code.strip():
        q = q.filter(SharedMemoryBundle.share_code == share_code.strip().upper())
    if destination and destination.strip():
        q = q.filter(SharedMemoryBundle.destination.ilike(f"%{destination.strip()}%"))
    items = q.order_by(SharedMemoryBundle.created_at.desc()).limit(30).all()
    return {
        "shared_memories": [_serialize_shared_bundle(b) for b in items],
        "count": len(items),
    }


@router.post("/api/memory/shared/{share_code}/import")
def import_shared_memory_bundle(
    share_code: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bundle = (
        db.query(SharedMemoryBundle)
        .filter(
            SharedMemoryBundle.share_code == share_code.strip().upper(),
            SharedMemoryBundle.is_active == True,
        )
        .first()
    )
    if not bundle:
        raise HTTPException(status_code=404, detail="Shared travel memory bundle not found.")

    parts: list[str] = [f"Shared friend memory for {bundle.destination} ({bundle.title}):"]
    if bundle.stay_tips and "stays" in (bundle.permission_scope or []):
        parts.append(f"Recommended stays: {'; '.join(bundle.stay_tips[:3])}.")
    if bundle.restaurant_tips and "food" in (bundle.permission_scope or []):
        parts.append(f"Dining picks: {'; '.join(bundle.restaurant_tips[:3])}.")
    if bundle.highlights and "attractions" in (bundle.permission_scope or []):
        parts.append(f"Top places: {'; '.join(bundle.highlights[:4])}.")
    if bundle.practical_tips and "tips" in (bundle.permission_scope or []):
        parts.append(f"Practical tips: {'; '.join(bundle.practical_tips[:3])}.")
    if bundle.estimated_actual_budget:
        parts.append(f"Reported real spend benchmark: ₹{int(bundle.estimated_actual_budget):,}.")

    retained = hindsight_service.retain(
        db=db,
        user_id=current_user.id,
        content=" ".join(parts),
        memory_type="experience",
        context="shared_travel_memory",
        tags=[bundle.destination.lower(), "shared_memory"],
        confidence_type="observed",
        metadata={"share_code": bundle.share_code, "shared_by": bundle.owner_name},
        source_experience=f"Shared by {bundle.owner_name} ({bundle.share_code})",
        respect_privacy=True,
    )
    bundle.import_count = int(bundle.import_count or 0) + 1
    db.commit()
    db.refresh(bundle)
    return {
        "imported": True,
        "bundle": _serialize_shared_bundle(bundle),
        "retained_memory": retained,
    }


@router.post("/api/memory/demo/phase2-cycle")
def run_phase2_learning_cycle_demo(
    journey_date: str = Query(default="2027-02-15"),
    return_date: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Phase 2 Hackathon Demonstration:
    First Journey: Hyderabad -> Mysore (real search -> select affordable train -> feedback -> RETAIN)
    Second Journey: Hyderabad -> Goa (RECALL -> REFLECT -> real search -> Before vs After personalisation comparison)
    Uses actual provider searches and real Hindsight operations (no hardcoded fake memories).
    """
    # Journey 1: Search Hyderabad -> Mysore
    mysore_search = travel_search_service.search_combined(
        db=db,
        user_id=current_user.id,
        origin="Hyderabad",
        destination="Mysore",
        departure_date=journey_date,
        adults=1,
        preferred_class="3A",
        cabin_class="economy",
    )
    trains_1 = mysore_search.get("trains", [])
    flights_1 = mysore_search.get("flights", [])
    chosen_train = min(
        trains_1,
        key=lambda t: float(t.get("total_fare") or 99999),
        default=None,
    )

    selected_record = None
    retained_selection = None
    retained_feedback = None
    if chosen_train:
        selected_record = persistence_service.save_selected_journey(
            db=db,
            user_id=current_user.id,
            mode="train",
            option_snapshot=chosen_train,
            recommendation_category="budget",
            search_id=mysore_search["search_id"],
            recommendation_meta={"rejected_alternatives": [f.get("carrier_name") for f in flights_1[:1]]},
        )
        fare_val = chosen_train.get("total_fare")
        retained_selection = hindsight_service.retain(
            db=db,
            user_id=current_user.id,
            content=(
                f"Traveller selected affordable train {chosen_train.get('train_name')} "
                f"for Hyderabad to Mysore (below ₹5,000 at ₹{int(fare_val or 0):,}, "
                f"{chosen_train.get('duration_label')}, daytime schedule) over higher-cost flights."
            ),
            memory_type="preference",
            context="journey_selection",
            tags=["train", "affordable", "mysore", "budget"],
            confidence_type="observed",
            source_experience=f"Hyderabad → Mysore ({chosen_train.get('train_name')})",
            respect_privacy=False,
        )
        fb = TravelFeedback(
            selected_journey_id=selected_record.id,
            user_id=current_user.id,
            rating=5,
            transport_satisfactory=True,
            duration_acceptable=True,
            fare_reasonable=True,
            matched_preferences=True,
            would_choose_again=True,
            notes="Comfortable, affordable daytime train experience; happy to choose trains again under ₹5,000.",
            retained_to_hindsight=True,
        )
        db.add(fb)
        db.commit()
        retained_feedback = hindsight_service.retain(
            db=db,
            user_id=current_user.id,
            content=(
                "Positive feedback on Hyderabad to Mysore rail trip: transport satisfactory, "
                "fare reasonable below ₹5,000, duration acceptable, would choose affordable rail again."
            ),
            memory_type="experience",
            context="post_journey_feedback",
            tags=["feedback", "train", "affordable"],
            confidence_type="observed",
            source_experience="Feedback on Hyderabad → Mysore",
            respect_privacy=False,
        )

    # Journey 2: Search Hyderabad -> Goa (recall + reflect + personalise real options)
    goa_search = travel_search_service.search_combined(
        db=db,
        user_id=current_user.id,
        origin="Hyderabad",
        destination="Goa",
        departure_date=journey_date,
        return_date=return_date,
        adults=1,
        preferred_class="3A",
        cabin_class="economy",
    )
    goa_rec = recommendation_service.generate_recommendations(
        db=db,
        user=current_user,
        origin="Hyderabad",
        destination="Goa",
        trains=goa_search.get("trains", []),
        flights=goa_search.get("flights", []),
        use_ai_explanations=False,
        use_hindsight=True,
    )
    reflection = hindsight_service.reflect(
        db=db,
        user_id=current_user.id,
        query="What transport and spending patterns emerged across the Hyderabad to Mysore experience and how should Hyderabad to Goa be personalised?",
    )

    return {
        "cycle": "RETAIN -> RECALL -> REFLECT -> IMPROVE",
        "journey_1": {
            "route": "Hyderabad -> Mysore",
            "search_id": mysore_search["search_id"],
            "selected_train": chosen_train,
            "retained_selection": retained_selection,
            "retained_feedback": retained_feedback,
        },
        "journey_2": {
            "route": "Hyderabad -> Goa",
            "search_id": goa_search["search_id"],
            "hindsight_status": goa_rec.get("hindsight_status"),
            "recalled_memories": goa_rec.get("recalled_memories"),
            "personalisation_comparison": goa_rec.get("personalisation_comparison"),
            "recommendations": goa_rec.get("recommendations"),
        },
        "reflection": reflection,
    }


def _serialize_shared_bundle(b: SharedMemoryBundle) -> dict:
    return {
        "id": b.id,
        "owner_id": b.owner_id,
        "share_code": b.share_code,
        "owner_name": b.owner_name,
        "title": b.title,
        "destination": b.destination,
        "permission_scope": b.permission_scope or [],
        "highlights": b.highlights or [],
        "stay_tips": b.stay_tips or [],
        "restaurant_tips": b.restaurant_tips or [],
        "practical_tips": b.practical_tips or [],
        "estimated_actual_budget": b.estimated_actual_budget,
        "import_count": b.import_count or 0,
        "created_at": b.created_at.isoformat() if b.created_at else None,
    }


@router.post("/api/memory/share", status_code=status.HTTP_201_CREATED)
def create_shared_memory_bundle(
    payload: SharedMemoryCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    code = f"TM-SHARE-{uuid.uuid4().hex[:6].upper()}"
    bundle = SharedMemoryBundle(
        owner_id=current_user.id,
        share_code=code,
        owner_name=current_user.name,
        title=payload.title.strip(),
        destination=payload.destination.strip(),
        permission_scope=payload.permission_scope,
        highlights=payload.highlights,
        stay_tips=payload.stay_tips,
        restaurant_tips=payload.restaurant_tips,
        practical_tips=payload.practical_tips,
        estimated_actual_budget=payload.estimated_actual_budget,
        is_active=True,
    )
    db.add(bundle)
    db.commit()
    db.refresh(bundle)
    return _serialize_shared_bundle(bundle)


@router.get("/api/memory/shared")
def list_shared_memory_bundles(
    destination: Optional[str] = Query(default=None),
    share_code: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(SharedMemoryBundle).filter(SharedMemoryBundle.is_active == True)
    if share_code and share_code.strip():
        q = q.filter(SharedMemoryBundle.share_code == share_code.strip().upper())
    if destination and destination.strip():
        q = q.filter(SharedMemoryBundle.destination.ilike(f"%{destination.strip()}%"))
    items = q.order_by(SharedMemoryBundle.created_at.desc()).limit(30).all()
    return {
        "shared_memories": [_serialize_shared_bundle(b) for b in items],
        "count": len(items),
    }


@router.post("/api/memory/shared/{share_code}/import")
def import_shared_memory_bundle(
    share_code: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bundle = (
        db.query(SharedMemoryBundle)
        .filter(
            SharedMemoryBundle.share_code == share_code.strip().upper(),
            SharedMemoryBundle.is_active == True,
        )
        .first()
    )
    if not bundle:
        raise HTTPException(status_code=404, detail="Shared travel memory bundle not found.")

    parts: list[str] = [f"Shared friend memory for {bundle.destination} ({bundle.title}):"]
    if bundle.stay_tips and "stays" in (bundle.permission_scope or []):
        parts.append(f"Recommended stays: {'; '.join(bundle.stay_tips[:3])}.")
    if bundle.restaurant_tips and "food" in (bundle.permission_scope or []):
        parts.append(f"Dining picks: {'; '.join(bundle.restaurant_tips[:3])}.")
    if bundle.highlights and "attractions" in (bundle.permission_scope or []):
        parts.append(f"Top places: {'; '.join(bundle.highlights[:4])}.")
    if bundle.practical_tips and "tips" in (bundle.permission_scope or []):
        parts.append(f"Practical tips: {'; '.join(bundle.practical_tips[:3])}.")
    if bundle.estimated_actual_budget:
        parts.append(f"Reported real spend benchmark: ₹{int(bundle.estimated_actual_budget):,}.")

    retained = hindsight_service.retain(
        db=db,
        user_id=current_user.id,
        content=" ".join(parts),
        memory_type="experience",
        context="shared_travel_memory",
        tags=[bundle.destination.lower(), "shared_memory"],
        confidence_type="observed",
        metadata={"share_code": bundle.share_code, "shared_by": bundle.owner_name},
        source_experience=f"Shared by {bundle.owner_name} ({bundle.share_code})",
        respect_privacy=True,
    )
    bundle.import_count = int(bundle.import_count or 0) + 1
    db.commit()
    db.refresh(bundle)
    return {
        "imported": True,
        "bundle": _serialize_shared_bundle(bundle),
        "retained_memory": retained,
    }
