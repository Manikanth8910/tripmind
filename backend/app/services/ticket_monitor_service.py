import logging
from datetime import date, datetime, timezone
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.agents.disruption_agent import disruption_agent
from app.agents.orchestrator import orchestrator
from app.core.config import get_settings
from app.models.db_models import Disruption, RecoveryPlan, TicketBooking, Trip, User
from app.services.railway_service import fetch_live_train_delay_status
from app.services.weather_service import get_weather_for_location

logger = logging.getLogger(__name__)
settings = get_settings()

SEVERE_WEATHER_KEYWORDS = (
    "storm",
    "thunder",
    "heavy rain",
    "cyclone",
    "gale",
    "squall",
    "dense fog",
    "blizzard",
)


def serialize_ticket(ticket: TicketBooking, trip_title: Optional[str] = None) -> dict[str, Any]:
    return {
        "id": ticket.id,
        "user_id": ticket.user_id,
        "trip_id": ticket.trip_id,
        "trip_title": trip_title or (ticket.trip.title if ticket.trip else None),
        "mode": ticket.mode,
        "carrier_name": ticket.carrier_name,
        "service_number": ticket.service_number,
        "booking_ref": ticket.booking_ref,
        "origin_station": ticket.origin_station,
        "destination_station": ticket.destination_station,
        "travel_date": ticket.travel_date,
        "scheduled_departure": ticket.scheduled_departure,
        "scheduled_arrival": ticket.scheduled_arrival,
        "seat_or_class": ticket.seat_or_class,
        "ticket_cost": round(float(ticket.ticket_cost or 0.0), 2),
        "booking_status": ticket.booking_status,
        "delay_minutes": int(ticket.delay_minutes or 0),
        "delay_reason": ticket.delay_reason or "",
        "delay_source": ticket.delay_source or "on_schedule",
        "is_simulated_delay": bool(ticket.is_simulated_delay),
        "disruption_id": ticket.disruption_id,
        "last_checked_at": ticket.last_checked_at.isoformat() if ticket.last_checked_at else None,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
    }


def _check_aviationstack_flight_delay(flight_number: str) -> dict[str, Any]:
    clean_iata = "".join(ch for ch in (flight_number or "") if ch.isalnum()).upper()
    if not clean_iata or not settings.AVIATIONSTACK_API_KEY:
        return {
            "checked": False,
            "is_live": False,
            "delay_minutes": 0,
            "status": "unchecked",
            "source": "demo_monitor",
            "note": "Configure AVIATIONSTACK_API_KEY for live airline delay telemetry.",
        }
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                "https://api.aviationstack.com/v1/flights",
                params={"access_key": settings.AVIATIONSTACK_API_KEY, "flight_iata": clean_iata, "limit": 1},
            )
            resp.raise_for_status()
            rows = resp.json().get("data") or []
        if not rows:
            return {
                "checked": True,
                "is_live": True,
                "delay_minutes": 0,
                "status": "on_time",
                "source": "live_flight_api",
                "note": f"No active delay posted for {clean_iata}.",
            }
        rec = rows[0]
        dep = rec.get("departure") or {}
        arr = rec.get("arrival") or {}
        delay_mins = max(int(dep.get("delay") or 0), int(arr.get("delay") or 0), 0)
        f_status = str(rec.get("flight_status") or "").lower()
        cancelled = f_status == "cancelled"
        status_val = "cancelled" if cancelled else ("delayed" if delay_mins >= 15 else "on_time")
        return {
            "checked": True,
            "is_live": True,
            "delay_minutes": delay_mins,
            "status": status_val,
            "source": "live_flight_api",
            "note": (
                f"Flight {clean_iata} cancelled by airline feed."
                if cancelled
                else f"Flight {clean_iata} delayed by {delay_mins} mins (Aviationstack)."
                if delay_mins >= 15
                else f"Flight {clean_iata} running on schedule."
            ),
        }
    except Exception as exc:
        logger.warning("Flight delay check failed for %s: %s", clean_iata, exc)
        return {
            "checked": False,
            "is_live": False,
            "delay_minutes": 0,
            "status": "provider_error",
            "source": "live_flight_api",
            "note": f"Flight status check failed ({exc}).",
        }


def apply_delay_signal(
    db: Session,
    user: User,
    ticket: TicketBooking,
    *,
    status_val: str,
    delay_minutes: int,
    reason: str,
    source: str,
    is_simulated: bool,
    affected_day: int = 1,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    ticket.last_checked_at = now

    if status_val == "on_time" and delay_minutes == 0:
        ticket.booking_status = "confirmed"
        ticket.delay_minutes = 0
        ticket.delay_reason = ""
        ticket.delay_source = "on_schedule"
        ticket.is_simulated_delay = False
        if ticket.disruption_id:
            existing_dis = (
                db.query(Disruption)
                .filter(Disruption.id == ticket.disruption_id, Disruption.user_id == user.id)
                .first()
            )
            if existing_dis and existing_dis.status != "resolved":
                existing_dis.status = "resolved"
        db.commit()
        db.refresh(ticket)
        return {"ticket": serialize_ticket(ticket), "disruption_id": ticket.disruption_id}

    effective_delay = max(15, int(delay_minutes or 0)) if status_val == "delayed" else int(delay_minutes or 0)
    ticket.booking_status = "cancelled" if status_val == "cancelled" else "delayed"
    ticket.delay_minutes = effective_delay
    ticket.delay_reason = reason.strip() or (
        f"{ticket.carrier_name} ({ticket.service_number or ticket.mode.upper()}) reported a "
        + ("service cancellation" if status_val == "cancelled" else f"{effective_delay}-minute delay")
    )
    ticket.delay_source = source
    ticket.is_simulated_delay = is_simulated

    disruption_obj: Optional[Disruption] = None
    if ticket.trip_id:
        trip = (
            db.query(Trip)
            .filter(Trip.id == ticket.trip_id, Trip.user_id == user.id)
            .first()
        )
        if trip:
            if status_val == "cancelled":
                dtype = "hotel_unavailable" if ticket.mode == "hotel" else "train_cancellation"
            elif ticket.mode == "hotel":
                dtype = "hotel_unavailable"
            else:
                dtype = "train_delay"

            ref_tag = f" [PNR {ticket.booking_ref}]" if ticket.booking_ref else ""
            svc_tag = f" #{ticket.service_number}" if ticket.service_number else ""
            dis_title = (
                f"Ticket Cancelled: {ticket.carrier_name}{svc_tag}{ref_tag}"
                if status_val == "cancelled"
                else f"Delay Alert (+{effective_delay}m): {ticket.carrier_name}{svc_tag}{ref_tag}"
            )
            extra_est = round(float(ticket.ticket_cost or 0) * 0.35 + (1800.0 if effective_delay >= 120 else 600.0), 2)
            cls_res = disruption_agent.classify(
                disruption_type=dtype,
                title=dis_title,
                description=ticket.delay_reason,
                delay_minutes=effective_delay,
                extra_cost_estimate=extra_est,
                affected_day=affected_day,
            )

            existing = None
            if ticket.disruption_id:
                existing = (
                    db.query(Disruption)
                    .filter(
                        Disruption.id == ticket.disruption_id,
                        Disruption.user_id == user.id,
                    )
                    .first()
                )
            if existing and existing.status != "resolved":
                disruption_obj = existing
                disruption_obj.disruption_type = dtype
                disruption_obj.title = dis_title
                disruption_obj.description = ticket.delay_reason
                disruption_obj.delay_minutes = effective_delay
                disruption_obj.extra_cost_estimate = extra_est
                disruption_obj.affected_day = affected_day
                disruption_obj.is_simulated = is_simulated
                disruption_obj.alert_source = source
                disruption_obj.severity = cls_res["severity"]
            else:
                disruption_obj = Disruption(
                    trip_id=trip.id,
                    user_id=user.id,
                    disruption_type=dtype,
                    title=dis_title,
                    description=ticket.delay_reason,
                    delay_minutes=effective_delay,
                    extra_cost_estimate=extra_est,
                    affected_day=affected_day,
                    is_simulated=is_simulated,
                    alert_source=source,
                    severity=cls_res["severity"],
                    status="reported",
                    classification=cls_res,
                )
                db.add(disruption_obj)
                db.flush()

            res = orchestrator.run_disruption_recovery(
                db=db,
                trip=trip,
                itinerary_items=trip.itinerary_items,
                disruption=disruption_obj,
            )
            disruption_obj.classification = res["classification"]
            disruption_obj.impact_analysis = res["impact_analysis"]
            disruption_obj.recalled_memories = res["recalled_memories"]
            disruption_obj.status = "recovery_ready"

            db.query(RecoveryPlan).filter(RecoveryPlan.disruption_id == disruption_obj.id).delete()
            for p in res["recovery_plans"]:
                db.add(
                    RecoveryPlan(
                        disruption_id=disruption_obj.id,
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
            ticket.disruption_id = disruption_obj.id

    db.commit()
    db.refresh(ticket)
    return {
        "ticket": serialize_ticket(ticket),
        "disruption_id": disruption_obj.id if disruption_obj else ticket.disruption_id,
    }


def extract_recommended_ticket_fields(trip: Trip, mode: str) -> dict[str, Any]:
    snap = trip.selected_journey_snapshot or {}
    rec = trip.recommended_transport or {}
    stay = trip.recommended_accommodation or {}
    if mode == "hotel":
        return {
            "mode": "hotel",
            "carrier_name": stay.get("name") or f"Central Stay in {trip.destination}",
            "service_number": "STAY",
            "origin_station": trip.destination,
            "destination_station": trip.destination,
            "travel_date": trip.start_date,
            "scheduled_departure": "13:00",
            "scheduled_arrival": "11:00",
            "seat_or_class": stay.get("category") or trip.accommodation_preference or "Deluxe",
            "ticket_cost": round(float(stay.get("price_per_night") or 2200) * max(1, (trip.days or 2) - 1), 2),
        }

    src = snap if snap and (snap.get("train_number") or snap.get("flight_number")) else rec
    actual_mode = "flight" if (src.get("flight_number") or src.get("airline_name") or mode == "flight") else mode
    return {
        "mode": actual_mode,
        "carrier_name": (
            src.get("carrier_name")
            or src.get("airline_name")
            or src.get("train_name")
            or f"{trip.origin}–{trip.destination} Express"
        ),
        "service_number": str(src.get("flight_number") or src.get("train_number") or ""),
        "origin_station": str(src.get("origin_station") or src.get("origin_airport") or trip.origin),
        "destination_station": str(src.get("destination_station") or src.get("arrival_airport") or trip.destination),
        "travel_date": trip.start_date,
        "scheduled_departure": str(src.get("departure_time") or ""),
        "scheduled_arrival": str(src.get("arrival_time") or ""),
        "seat_or_class": str(src.get("selected_class") or src.get("cabin_class") or ("Economy" if actual_mode == "flight" else "3A")),
        "ticket_cost": round(float(src.get("total_fare") or 0.0), 2),
    }


async def check_ticket_delays(
    db: Session,
    user: User,
    trip_id: Optional[int] = None,
) -> dict[str, Any]:
    q = db.query(TicketBooking).filter(TicketBooking.user_id == user.id)
    if trip_id is not None:
        q = q.filter(TicketBooking.trip_id == trip_id)
    tickets = q.order_by(TicketBooking.travel_date.asc(), TicketBooking.created_at.desc()).all()

    now = datetime.now(timezone.utc)
    today = date.today()
    newly_alerted: list[dict[str, Any]] = []
    weather_cache: dict[str, dict[str, Any]] = {}

    for ticket in tickets:
        live_res: Optional[dict[str, Any]] = None
        if ticket.mode == "train" and ticket.service_number:
            live_res = fetch_live_train_delay_status(ticket.service_number, ticket.travel_date)
        elif ticket.mode == "flight" and ticket.service_number:
            live_res = _check_aviationstack_flight_delay(ticket.service_number)

        if live_res and live_res.get("checked") and live_res.get("is_live"):
            st = str(live_res.get("status") or "on_time")
            dmins = int(live_res.get("delay_minutes") or 0)
            target_status = "cancelled" if st == "cancelled" else ("delayed" if dmins >= 15 else "confirmed")
            already_handled = (
                ticket.disruption_id is not None
                and ticket.booking_status == target_status
                and int(ticket.delay_minutes or 0) >= dmins
            )
            if (st in {"delayed", "cancelled"} or dmins >= 15) and not already_handled:
                out = apply_delay_signal(
                    db,
                    user,
                    ticket,
                    status_val="cancelled" if st == "cancelled" else "delayed",
                    delay_minutes=dmins,
                    reason=str(live_res.get("note") or ""),
                    source=str(live_res.get("source") or "live_operator_api"),
                    is_simulated=False,
                )
                newly_alerted.append(out["ticket"])
                continue

        # Also inspect OpenWeatherMap telemetry when ticket travels within 48 hours and no active delay set
        if not ticket.is_simulated_delay and ticket.booking_status != "cancelled":
            days_until: Optional[int] = None
            try:
                days_until = (datetime.strptime(ticket.travel_date, "%Y-%m-%d").date() - today).days
            except Exception:
                days_until = None

            if days_until is not None and 0 <= days_until <= 2:
                city = (ticket.destination_station or (ticket.trip.destination if ticket.trip else "")).split("(")[0].strip()
                if city:
                    if city not in weather_cache:
                        weather_cache[city] = await get_weather_for_location(city)
                    w = weather_cache[city]
                    cond = str(w.get("condition") or "").lower()
                    wind = float(w.get("wind_kph") or 0)
                    if bool(w.get("is_live")) and (any(k in cond for k in SEVERE_WEATHER_KEYWORDS) or wind >= 38):
                        est_delay = 90 if wind >= 45 or "storm" in cond or "cyclone" in cond else 45
                        if int(ticket.delay_minutes or 0) < est_delay:
                            out = apply_delay_signal(
                                db,
                                user,
                                ticket,
                                status_val="delayed",
                                delay_minutes=est_delay,
                                reason=f"Live OpenWeatherMap severe weather alert at {city}: {w.get('condition')} ({wind} km/h wind) — likely transit delay.",
                                source="live_weather_advisory",
                                is_simulated=False,
                            )
                            newly_alerted.append(out["ticket"])
                            continue

        ticket.last_checked_at = now

    db.commit()
    serialized = [serialize_ticket(t) for t in tickets]
    delayed = [t for t in serialized if t["booking_status"] in {"delayed", "cancelled"} or t["delay_minutes"] > 0]
    return {
        "tickets": serialized,
        "monitored_count": len(serialized),
        "delayed_count": len(delayed),
        "newly_alerted": newly_alerted,
        "live_monitor": {
            "rail_live": bool(settings.RAILWAY_API_KEY and settings.RAILWAY_LIVE_STATUS_URL),
            "flight_live": bool(settings.AVIATIONSTACK_API_KEY),
            "weather_live": bool(settings.OPENWEATHER_API_KEY),
        },
    }
