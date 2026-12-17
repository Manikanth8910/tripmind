from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.agents.disruption_agent import disruption_agent
from app.agents.impact_agent import impact_agent
from app.agents.orchestrator import orchestrator
from app.api.deps import get_current_user, get_owned_trip
from app.core.database import get_db
from app.models.db_models import Disruption, Expense, RecoveryPlan, TicketBooking, Trip, User
from app.schemas.schemas import (
    DisruptionCreateRequest,
    TicketBookingCreateRequest,
    TicketDelaySignalRequest,
)
from app.services.hindsight_service import hindsight_service
from app.services.ticket_monitor_service import (
    apply_delay_signal,
    check_ticket_delays,
    extract_recommended_ticket_fields,
    serialize_ticket,
)

router = APIRouter(tags=["Disruptions & Recovery Centre"])


def _serialize_plan(plan: RecoveryPlan) -> dict:
    sb = plan.score_breakdown or {}
    return {
        "id": plan.id,
        "disruption_id": plan.disruption_id,
        "strategy_name": plan.strategy_name,
        "summary": plan.summary,
        "additional_cost": plan.additional_cost,
        "time_impact_mins": plan.time_impact_mins,
        "convenience_score": plan.convenience_score,
        "transfers_count": plan.transfers_count,
        "preference_match_score": plan.preference_match_score,
        "weighted_score": sb.get("weighted_score", round(0.5 * plan.convenience_score + 0.5 * plan.preference_match_score, 2)),
        "feasible": sb.get("feasible", True),
        "within_budget": sb.get("within_budget", True),
        "budget_guard_reason": sb.get("budget_guard_reason"),
        "score_breakdown": sb,
        "itinerary_impact": plan.itinerary_impact,
        "actions": plan.actions or [],
        "memory_reasons": plan.memory_reasons or [],
        "is_recommended": plan.is_recommended,
        "is_selected": plan.is_selected,
    }


def _serialize_disruption(d: Disruption) -> dict:
    return {
        "id": d.id,
        "trip_id": d.trip_id,
        "disruption_type": d.disruption_type,
        "title": d.title,
        "description": d.description,
        "delay_minutes": d.delay_minutes,
        "extra_cost_estimate": d.extra_cost_estimate,
        "affected_day": d.affected_day,
        "is_simulated": d.is_simulated,
        "alert_source": d.alert_source,
        "severity": d.severity,
        "status": d.status,
        "classification": d.classification or {},
        "impact_analysis": d.impact_analysis or {},
        "recalled_memories": d.recalled_memories or [],
        "selected_plan_id": d.selected_plan_id,
        "recovery_plans": [_serialize_plan(p) for p in d.recovery_plans],
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


@router.get("/api/disruptions")
def list_disruptions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Disruption)
        .filter(Disruption.user_id == current_user.id)
        .order_by(Disruption.created_at.desc())
        .all()
    )
    return {"disruptions": [_serialize_disruption(d) for d in rows]}


@router.post("/api/trips/{trip_id}/disruptions", status_code=status.HTTP_201_CREATED)
def report_disruption(
    trip_id: int,
    payload: DisruptionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    cls_res = disruption_agent.classify(
        disruption_type=payload.disruption_type,
        title=payload.title,
        description=payload.description,
        delay_minutes=payload.delay_minutes,
        extra_cost_estimate=payload.extra_cost_estimate,
        affected_day=payload.affected_day,
    )
    disruption = Disruption(
        trip_id=trip.id,
        user_id=current_user.id,
        disruption_type=payload.disruption_type,
        title=payload.title.strip(),
        description=payload.description.strip(),
        delay_minutes=payload.delay_minutes,
        extra_cost_estimate=payload.extra_cost_estimate,
        affected_day=payload.affected_day,
        is_simulated=payload.is_simulated,
        alert_source="simulated_hackathon_alert" if payload.is_simulated else "verified_live_alert",
        severity=cls_res["severity"],
        status="reported",
        classification=cls_res,
    )
    db.add(disruption)
    db.commit()
    db.refresh(disruption)
    return _serialize_disruption(disruption)


@router.get("/api/disruptions/{disruption_id}")
def get_disruption(
    disruption_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    disruption = (
        db.query(Disruption)
        .filter(Disruption.id == disruption_id, Disruption.user_id == current_user.id)
        .first()
    )
    if not disruption:
        raise HTTPException(status_code=404, detail="Disruption not found.")
    return _serialize_disruption(disruption)


@router.post("/api/disruptions/{disruption_id}/analyze")
def analyze_disruption(
    disruption_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    disruption = (
        db.query(Disruption)
        .filter(Disruption.id == disruption_id, Disruption.user_id == current_user.id)
        .first()
    )
    if not disruption:
        raise HTTPException(status_code=404, detail="Disruption not found.")
    trip = get_owned_trip(db, disruption.trip_id, current_user.id)

    impact = impact_agent.analyze(
        trip=trip, itinerary_items=trip.itinerary_items, disruption=disruption
    )
    disruption.impact_analysis = impact
    disruption.status = "analyzed"
    db.commit()
    db.refresh(disruption)
    return _serialize_disruption(disruption)


@router.post("/api/disruptions/{disruption_id}/recover")
def recover_disruption(
    disruption_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    disruption = (
        db.query(Disruption)
        .filter(Disruption.id == disruption_id, Disruption.user_id == current_user.id)
        .first()
    )
    if not disruption:
        raise HTTPException(status_code=404, detail="Disruption not found.")
    trip = get_owned_trip(db, disruption.trip_id, current_user.id)

    res = orchestrator.run_disruption_recovery(
        db=db,
        trip=trip,
        itinerary_items=trip.itinerary_items,
        disruption=disruption,
    )
    disruption.classification = res["classification"]
    disruption.impact_analysis = res["impact_analysis"]
    disruption.recalled_memories = res["recalled_memories"]
    disruption.status = "recovery_ready"

    db.query(RecoveryPlan).filter(RecoveryPlan.disruption_id == disruption.id).delete()
    for p in res["recovery_plans"]:
        db.add(
            RecoveryPlan(
                disruption_id=disruption.id,
                strategy_name=p["strategy_name"],
                summary=p["summary"],
                additional_cost=p["additional_cost"],
                time_impact_mins=p["time_impact_mins"],
                convenience_score=p["convenience_score"],
                transfers_count=p["transfers_count"],
                preference_match_score=p["preference_match_score"],
                score_breakdown=p.get("score_breakdown") or {},
                itinerary_impact=p["itinerary_impact"],
                actions=p["actions"],
                memory_reasons=p["memory_reasons"],
                is_recommended=p["is_recommended"],
                is_selected=False,
            )
        )
    db.commit()
    db.refresh(disruption)
    data = _serialize_disruption(disruption)
    data["memory_mode"] = res["memory_mode"]
    return data


@router.get("/api/disruptions/{disruption_id}/plans")
def get_recovery_plans(
    disruption_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    disruption = (
        db.query(Disruption)
        .filter(Disruption.id == disruption_id, Disruption.user_id == current_user.id)
        .first()
    )
    if not disruption:
        raise HTTPException(status_code=404, detail="Disruption not found.")
    return {
        "disruption": _serialize_disruption(disruption),
        "plans": [_serialize_plan(p) for p in disruption.recovery_plans],
    }


@router.post("/api/recovery-plans/{plan_id}/select")
def select_recovery_plan(
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = db.query(RecoveryPlan).filter(RecoveryPlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Recovery plan not found.")

    disruption = (
        db.query(Disruption)
        .filter(Disruption.id == plan.disruption_id, Disruption.user_id == current_user.id)
        .first()
    )
    if not disruption:
        raise HTTPException(status_code=404, detail="Disruption not found or unauthorized.")

    trip = get_owned_trip(db, disruption.trip_id, current_user.id)

    for p in disruption.recovery_plans:
        p.is_selected = p.id == plan.id
    disruption.selected_plan_id = plan.id
    disruption.status = "resolved"

    # Update itinerary items on the affected day to reflect recovery adjustment
    affected_day = disruption.affected_day or 1
    for item in trip.itinerary_items:
        if item.day_number == affected_day and item.category != "checkin":
            item.notes = f"[Recovered via {plan.strategy_name}] {item.notes}".strip()
            if plan.time_impact_mins < 0 or "shift" in plan.strategy_name.lower():
                item.status = "rescheduled"

    # Record recovery expense if additional cost > 0
    if plan.additional_cost > 0:
        db.add(
            Expense(
                trip_id=trip.id,
                user_id=current_user.id,
                category="local_transport" if "cab" in plan.strategy_name.lower() else "miscellaneous",
                title=f"Recovery: {plan.strategy_name}",
                estimated_amount=0.0,
                actual_amount=plan.additional_cost,
                paid_by="Self",
                notes=f"Approved recovery for disruption: {disruption.title}",
            )
        )
        # Update trip budget breakdown remaining budget
        bb = dict(trip.budget_breakdown or {})
        bb["total_estimated"] = round(float(bb.get("total_estimated", 0)) + plan.additional_cost, 2)
        bb["remaining_budget"] = round(trip.total_budget - bb["total_estimated"], 2)
        trip.budget_breakdown = bb

    db.commit()

    # Retain recovery decision in Hindsight so future trips & disruptions learn from it
    retained = hindsight_service.retain(
        db=db,
        user_id=current_user.id,
        content=(
            f"During {trip.origin} to {trip.destination} ({disruption.disruption_type}), "
            f"traveller approved recovery '{plan.strategy_name}' (transfers: {plan.transfers_count}, "
            f"extra cost: ₹{int(plan.additional_cost)})."
        ),
        memory_type="recovery",
        context="disruption_recovery",
        tags=["recovery", disruption.disruption_type, trip.destination.lower()],
        confidence_type="observed",
        metadata={"disruption_id": str(disruption.id), "plan_id": str(plan.id)},
        trip_id=trip.id,
    )

    db.refresh(disruption)
    return {
        "message": f"Recovery plan '{plan.strategy_name}' applied to itinerary and budget.",
        "disruption": _serialize_disruption(disruption),
        "retained_memory": retained,
    }


@router.get("/api/bookings")
def list_ticket_bookings(
    trip_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(TicketBooking).filter(TicketBooking.user_id == current_user.id)
    if trip_id is not None:
        get_owned_trip(db, trip_id, current_user.id)
        q = q.filter(TicketBooking.trip_id == trip_id)
    rows = q.order_by(TicketBooking.travel_date.asc(), TicketBooking.created_at.desc()).all()
    serialized = [serialize_ticket(t) for t in rows]
    delayed_count = sum(
        1 for t in serialized if t["booking_status"] in {"delayed", "cancelled"} or t["delay_minutes"] > 0
    )
    return {
        "tickets": serialized,
        "monitored_count": len(serialized),
        "delayed_count": delayed_count,
    }


@router.post("/api/trips/{trip_id}/bookings", status_code=status.HTTP_201_CREATED)
async def create_ticket_booking(
    trip_id: int,
    payload: TicketBookingCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = get_owned_trip(db, trip_id, current_user.id)
    defaults = extract_recommended_ticket_fields(trip, payload.mode) if (
        payload.use_recommended or not payload.carrier_name.strip()
    ) else {}

    carrier = payload.carrier_name.strip() or defaults.get("carrier_name", "")
    if len(carrier) < 2:
        raise HTTPException(
            status_code=400,
            detail="Carrier / transport / hotel name is required (at least 2 characters).",
        )

    travel_date = payload.travel_date or defaults.get("travel_date") or trip.start_date
    ticket = TicketBooking(
        user_id=current_user.id,
        trip_id=trip.id,
        mode=defaults.get("mode", payload.mode) if payload.use_recommended else payload.mode,
        carrier_name=carrier,
        service_number=(payload.service_number.strip() or defaults.get("service_number", "")),
        booking_ref=payload.booking_ref.strip().upper(),
        origin_station=(payload.origin_station.strip() or defaults.get("origin_station", trip.origin)),
        destination_station=(payload.destination_station.strip() or defaults.get("destination_station", trip.destination)),
        travel_date=travel_date,
        scheduled_departure=(payload.scheduled_departure.strip() or defaults.get("scheduled_departure", "")),
        scheduled_arrival=(payload.scheduled_arrival.strip() or defaults.get("scheduled_arrival", "")),
        seat_or_class=(payload.seat_or_class.strip() or defaults.get("seat_or_class", "")),
        ticket_cost=float(payload.ticket_cost or defaults.get("ticket_cost") or 0.0),
        booking_status="confirmed",
        delay_minutes=0,
        delay_source="on_schedule",
        is_simulated_delay=False,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    # Immediately run delay/weather monitoring on this trip's bookings
    monitor = await check_ticket_delays(db, current_user, trip_id=trip.id)
    db.refresh(ticket)
    return {
        "ticket": serialize_ticket(ticket, trip_title=trip.title),
        "monitor": monitor,
    }


@router.post("/api/bookings/check-delays")
async def run_ticket_delay_check(
    trip_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if trip_id is not None:
        get_owned_trip(db, trip_id, current_user.id)
    return await check_ticket_delays(db, current_user, trip_id=trip_id)


@router.post("/api/bookings/{booking_id}/delay-signal")
def trigger_ticket_delay_signal(
    booking_id: int,
    payload: TicketDelaySignalRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = (
        db.query(TicketBooking)
        .filter(TicketBooking.id == booking_id, TicketBooking.user_id == current_user.id)
        .first()
    )
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket booking not found.")

    source_tag = "simulated_delay_feed" if payload.is_simulated else "verified_live_delay_feed"
    res = apply_delay_signal(
        db,
        current_user,
        ticket,
        status_val=payload.status,
        delay_minutes=payload.delay_minutes,
        reason=payload.reason,
        source=source_tag,
        is_simulated=payload.is_simulated,
        affected_day=payload.affected_day,
    )
    disruption_serialized = None
    if res.get("disruption_id"):
        dis_obj = (
            db.query(Disruption)
            .filter(Disruption.id == res["disruption_id"], Disruption.user_id == current_user.id)
            .first()
        )
        if dis_obj:
            disruption_serialized = _serialize_disruption(dis_obj)
    return {
        **res,
        "disruption": disruption_serialized,
    }


@router.delete("/api/bookings/{booking_id}")
def delete_ticket_booking(
    booking_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = (
        db.query(TicketBooking)
        .filter(TicketBooking.id == booking_id, TicketBooking.user_id == current_user.id)
        .first()
    )
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket booking not found.")
    db.delete(ticket)
    db.commit()
    return {"message": "Ticket booking removed from monitor.", "booking_id": booking_id}
