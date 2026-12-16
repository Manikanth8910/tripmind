from typing import Any


class ImpactAnalysisAgent:
    """Agent 9: Deterministically maps a disruption onto railway legs, check-ins, itinerary items, and budget."""

    def analyze(
        self,
        trip: Any,
        itinerary_items: list[Any],
        disruption: Any,
    ) -> dict[str, Any]:
        affected_day = int(disruption.affected_day or 1)
        delay_mins = int(disruption.delay_minutes or 0)
        d_type = disruption.disruption_type

        day_items = [i for i in itinerary_items if i.day_number == affected_day]
        affected_activities: list[dict[str, Any]] = []
        affected_hotel = None
        affected_rail = None
        onward_impact = []

        if d_type in {"train_delay", "train_cancellation", "missed_connection"}:
            rail = trip.recommended_transport or {}
            transfer_buf = int(rail.get("transfer_buffer_mins", 55))
            missed_conn = d_type in {"missed_connection", "train_cancellation"} or (
                rail.get("transfers", 0) > 0 and delay_mins > transfer_buf
            )
            affected_rail = {
                "train_name": rail.get("train_name", "Primary Rail Corridor"),
                "train_number": rail.get("train_number", "N/A"),
                "delay_minutes": delay_mins,
                "connection_broken": missed_conn,
                "note": (
                    f"Delay of {delay_mins}m exceeds {transfer_buf}m junction buffer -> onward Toy Train/connecting leg missed."
                    if missed_conn
                    else f"Arrival shifted by {delay_mins} mins."
                ),
            }
            if affected_day == 1:
                affected_hotel = {
                    "hotel": (trip.recommended_accommodation or {}).get("name", "Booked Stay"),
                    "impact": f"Check-in delayed by ~{max(60, delay_mins)} mins; notify front desk for late hold.",
                }
            for item in day_items:
                if item.category != "checkin" and (delay_mins >= 90 or d_type != "train_delay"):
                    affected_activities.append(
                        {
                            "id": item.id,
                            "title": item.title,
                            "original_time": f"{item.start_time}-{item.end_time}",
                            "impact": "Likely missed or shifted due to late arrival; move to Day 2/3 or trim.",
                        }
                    )
            if missed_conn:
                onward_impact.append("Onward hill transfer requires direct cab or next-slot train rebooking.")

        elif d_type in {"bad_weather", "attraction_closure"}:
            for item in day_items:
                if item.category in {"nature", "adventure", "attraction"}:
                    affected_activities.append(
                        {
                            "id": item.id,
                            "title": item.title,
                            "original_time": f"{item.start_time}-{item.end_time}",
                            "impact": f"Impacted by {d_type.replace('_', ' ')}; replace with indoor/covered heritage or tea-tasting alternative.",
                        }
                    )
        elif d_type == "hotel_unavailable":
            affected_hotel = {
                "hotel": (trip.recommended_accommodation or {}).get("name", "Booked Stay"),
                "impact": "Original lodging unavailable; immediate comparable relocation near attractions needed.",
            }
        elif d_type == "unexpected_expense":
            onward_impact.append(
                f"Unplanned cost of ₹{int(disruption.extra_cost_estimate):,} reduces remaining budget cushion."
            )
        else:
            for item in day_items[:2]:
                affected_activities.append(
                    {
                        "id": item.id,
                        "title": item.title,
                        "original_time": f"{item.start_time}-{item.end_time}",
                        "impact": "Needs schedule rebalancing.",
                    }
                )

        budget_remaining = float(
            (trip.budget_breakdown or {}).get("remaining_budget", trip.total_budget * 0.15)
        )
        new_remaining = round(budget_remaining - float(disruption.extra_cost_estimate or 0), 2)

        return {
            "affected_day": affected_day,
            "affected_rail": affected_rail,
            "affected_hotel": affected_hotel,
            "affected_activities": affected_activities,
            "affected_restaurants": [
                {"id": i.id, "title": i.title}
                for i in day_items
                if i.category == "food" and delay_mins >= 120
            ],
            "budget_impact": {
                "current_remaining_budget": budget_remaining,
                "estimated_extra_cost": float(disruption.extra_cost_estimate or 0),
                "projected_remaining_budget": new_remaining,
            },
            "onward_arrangements": onward_impact,
        }


impact_agent = ImpactAnalysisAgent()
