from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.db_models import (
    Destination,
    Disruption,
    Expense,
    LearningEvent,
    MemoryRecord,
    SavedDestination,
    TicketBooking,
    Trip,
    User,
)
from app.services.hindsight_service import hindsight_service
from app.services.persistence_service import persistence_service
from app.services.ticket_monitor_service import serialize_ticket

router = APIRouter(tags=["Dashboard"])


@router.get("/api/dashboard")
def get_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trips = (
        db.query(Trip)
        .filter(Trip.user_id == current_user.id)
        .order_by(Trip.created_at.desc())
        .all()
    )
    expenses = db.query(Expense).filter(Expense.user_id == current_user.id).all()
    disruptions = (
        db.query(Disruption)
        .filter(Disruption.user_id == current_user.id)
        .order_by(Disruption.created_at.desc())
        .all()
    )
    learning_events = (
        db.query(LearningEvent)
        .filter(LearningEvent.user_id == current_user.id)
        .order_by(LearningEvent.created_at.desc())
        .limit(6)
        .all()
    )
    memories = (
        db.query(MemoryRecord)
        .filter(MemoryRecord.user_id == current_user.id, MemoryRecord.is_dismissed == False)
        .order_by(MemoryRecord.created_at.desc())
        .limit(6)
        .all()
    )

    total_actual_spend = round(sum(e.actual_amount for e in expenses), 2)
    total_planned_budget = round(sum(t.total_budget for t in trips), 2)
    active_disruptions = [d for d in disruptions if d.status != "resolved"]

    saved_ids = {
        s.destination_id
        for s in db.query(SavedDestination)
        .filter(SavedDestination.user_id == current_user.id)
        .all()
    }
    destinations = db.query(Destination).limit(6).all()
    user_interests = {
        i.lower() for i in ((current_user.profile.interests if current_user.profile else None) or [])
    }

    recommended_destinations = []
    for dest in destinations:
        cats = {c.lower() for c in (dest.categories or [])}
        match_count = len(cats & user_interests)
        recommended_destinations.append(
            {
                "id": dest.id,
                "slug": dest.slug,
                "name": dest.name,
                "state": dest.state,
                "tagline": dest.tagline,
                "image_url": dest.image_url,
                "categories": dest.categories,
                "avg_daily_budget_inr": dest.avg_daily_budget_inr,
                "is_saved": dest.id in saved_ids,
                "match_score": 70 + match_count * 10,
            }
        )
    recommended_destinations.sort(key=lambda x: x["match_score"], reverse=True)

    twin = hindsight_service.build_digital_twin(db, current_user)
    ai_insights = twin.get("learned_patterns") or [
        "Plan your first journey or log travel expenses to activate Hindsight pattern synthesis."
    ]
    recent_searches = persistence_service.get_user_recent_searches(db, current_user.id, limit=6)
    saved_journeys = persistence_service.get_user_selected_journeys(db, current_user.id, limit=6)
    booked_tickets = (
        db.query(TicketBooking)
        .filter(TicketBooking.user_id == current_user.id)
        .order_by(TicketBooking.travel_date.asc(), TicketBooking.created_at.desc())
        .all()
    )
    delayed_tickets = [
        serialize_ticket(t)
        for t in booked_tickets
        if t.booking_status in {"delayed", "cancelled"} or int(t.delay_minutes or 0) > 0
    ]

    return {
        "user": {
            "id": current_user.id,
            "name": current_user.name,
            "home_city": current_user.home_city,
        },
        "stats": {
            "total_trips_planned": len(trips),
            "upcoming_trips_count": sum(1 for t in trips if t.status in {"planned", "active"}),
            "total_planned_budget": total_planned_budget,
            "total_actual_spend": total_actual_spend,
            "active_disruptions_count": len(active_disruptions),
            "memories_retained": twin["stats"]["total_memories"],
            "recent_searches_count": len(recent_searches),
            "saved_journeys_count": len(saved_journeys),
            "booked_tickets_count": len(booked_tickets),
            "delayed_tickets_count": len(delayed_tickets),
        },
        "delayed_tickets": delayed_tickets[:6],
        "upcoming_trips": [
            {
                "id": t.id,
                "title": t.title,
                "origin": t.origin,
                "destination": t.destination,
                "start_date": t.start_date,
                "end_date": t.end_date,
                "days": t.days,
                "travellers_count": t.travellers_count,
                "total_budget": t.total_budget,
                "selected_tier": t.selected_tier,
                "status": t.status,
                "feasibility_score": (t.reality_check or {}).get("overall_score", 90),
                "selected_journey_snapshot": t.selected_journey_snapshot or {},
            }
            for t in trips[:5]
        ],
        "recent_searches": recent_searches,
        "saved_journeys": saved_journeys,
        "active_disruptions": [
            {
                "id": d.id,
                "trip_id": d.trip_id,
                "title": d.title,
                "disruption_type": d.disruption_type,
                "severity": d.severity,
                "status": d.status,
                "is_simulated": d.is_simulated,
            }
            for d in active_disruptions[:4]
        ],
        "recommended_destinations": recommended_destinations[:4],
        "ai_insights": ai_insights,
        "digital_twin": twin,
        "recent_memories": [
            {
                "id": m.id,
                "content": m.content,
                "memory_type": m.memory_type,
                "source_mode": m.source_mode,
                "created_at": m.created_at.isoformat(),
            }
            for m in memories
        ],
        "memory_learning_updates": [
            {
                "id": ev.id,
                "operation": ev.operation,
                "query_or_summary": ev.query_or_summary,
                "result_summary": ev.result_summary,
                "source_mode": ev.source_mode,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in learning_events
        ],
    }
