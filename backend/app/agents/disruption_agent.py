from typing import Any, Optional


class DisruptionAgent:
    """Agent 8: Classifies reported travel disruptions and estimates severity & urgency."""

    SEVERITY_MAP = {
        "train_cancellation": "critical",
        "missed_connection": "high",
        "hotel_unavailable": "high",
        "train_delay": "medium",
        "bad_weather": "medium",
        "attraction_closure": "low",
        "unexpected_expense": "medium",
        "itinerary_change": "low",
    }

    def classify(
        self,
        disruption_type: str,
        title: str,
        description: str,
        delay_minutes: int = 0,
        extra_cost_estimate: float = 0.0,
        affected_day: int = 1,
    ) -> dict[str, Any]:
        severity = self.SEVERITY_MAP.get(disruption_type, "medium")
        if delay_minutes >= 240:
            severity = "critical"
        elif delay_minutes >= 120 and severity == "medium":
            severity = "high"

        domain = "transit"
        if disruption_type in {"hotel_unavailable"}:
            domain = "lodging"
        elif disruption_type in {"bad_weather", "attraction_closure"}:
            domain = "destination_activity"
        elif disruption_type in {"unexpected_expense"}:
            domain = "budget"

        return {
            "disruption_type": disruption_type,
            "domain": domain,
            "severity": severity,
            "delay_minutes": delay_minutes,
            "extra_cost_estimate": extra_cost_estimate,
            "affected_day": affected_day,
            "requires_rebooking": disruption_type in {"train_cancellation", "missed_connection", "hotel_unavailable"},
            "summary": f"[{severity.upper()}] {title}: {description[:180]}",
        }

    def scan_proactive_risks(
        self,
        trip: Any,
        itinerary_items: list[Any],
        weather_summary: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """
        Proactively detects emerging weather, tight rail-transfer, distant-stay budget,
        and opening-hour conflicts BEFORE the traveller needs to file an emergency disruption.
        """
        alerts: list[dict[str, Any]] = []
        weather = weather_summary or {}
        cond = str(weather.get("condition") or "").lower()
        wind_kph = float(weather.get("wind_kph") or 0)
        is_live_w = bool(weather.get("is_live"))

        outdoor_items = [
            i for i in itinerary_items
            if str(i.category or "").lower() in {"nature", "adventure", "waterfall", "viewpoint"}
        ]
        indoor_items = [
            i for i in itinerary_items
            if str(i.category or "").lower() in {"historical", "food", "local_experience", "shopping"}
        ]

        # 1. Weather impact risk on outdoor stops
        is_bad_weather = any(w in cond for w in ("rain", "storm", "thunder", "heavy", "drizzle", "shower")) or wind_kph >= 28
        if is_bad_weather and outdoor_items:
            top_out = outdoor_items[0]
            alt_in = indoor_items[0].title if indoor_items else "covered heritage museum or local cafe loop"
            alerts.append(
                {
                    "id": "proactive-weather",
                    "disruption_type": "bad_weather",
                    "severity": "medium",
                    "affected_day": int(top_out.day_number or 1),
                    "title": f"Weather Advisory for {trip.destination}: {weather.get('condition', 'Wet weather')}",
                    "description": (
                        f"{'Live OpenWeatherMap telemetry' if is_live_w else 'Seasonal forecast'} notes "
                        f"{weather.get('condition')} ({weather.get('temp_c', 22)}°C). "
                        f"Outdoor Day {top_out.day_number} stop '{top_out.title}' could be impacted."
                    ),
                    "recommendation": f"Swap Day {top_out.day_number} outdoor trail with indoor option ({alt_in}) or shift to clear morning window.",
                    "data_source": weather.get("source") or "weather_service",
                    "is_live": is_live_w,
                }
            )

        # 2. Rail transfer risk (tight junction buffer <= 55m with transfers)
        rail = getattr(trip, "recommended_transport", None) or {}
        transfers = int(rail.get("transfers") or 0)
        buffer_m = int(rail.get("transfer_buffer_mins") or 90)
        if transfers > 0 and buffer_m <= 55:
            alerts.append(
                {
                    "id": "proactive-rail-buffer",
                    "disruption_type": "missed_connection",
                    "severity": "high",
                    "affected_day": 1,
                    "title": f"Tight Junction Buffer ({buffer_m}m) on {rail.get('train_name', 'Inbound Rail')}",
                    "description": (
                        f"Selected corridor involves {transfers} transfer(s) with only a {buffer_m}-minute junction layover. "
                        f"Moderate express delays could break the onward hill/local connection."
                    ),
                    "recommendation": "Keep a direct junction cab backup plan ready in Rescue Centre or switch to single-transfer/direct corridor.",
                    "data_source": rail.get("data_source") or "railway_analysis",
                    "is_live": bool(rail.get("is_live", False)),
                }
            )

        # 3. Stay distance / local transport budget risk
        stay = getattr(trip, "recommended_accommodation", None) or {}
        dist_attr = float(stay.get("distance_to_attractions_km") or 0.0)
        if dist_attr >= 2.3:
            alerts.append(
                {
                    "id": "proactive-stay-distance",
                    "disruption_type": "unexpected_expense",
                    "severity": "low",
                    "affected_day": 2,
                    "title": f"Outlying Stay Distance ({dist_attr} km from Central Attractions)",
                    "description": (
                        f"{stay.get('name', 'Selected accommodation')} sits {dist_attr} km from core sightseeing clusters, "
                        f"which historically increases daily cab/auto spending."
                    ),
                    "recommendation": "Buffer +25-35% in local transport or swap to a stay within 1 km via What-If Simulator.",
                    "data_source": "accommodation_proximity_audit",
                    "is_live": False,
                }
            )

        # 4. Schedule conflict / timing risks from Reality Checker
        rc = getattr(trip, "reality_check", None) or {}
        for idx, warn in enumerate((rc.get("warnings") or [])[:2]):
            if warn.get("severity") in {"high", "critical", "medium"}:
                alerts.append(
                    {
                        "id": f"proactive-rc-{idx}",
                        "disruption_type": "itinerary_change",
                        "severity": str(warn.get("severity") or "medium"),
                        "affected_day": int(warn.get("day") or 1),
                        "title": f"Schedule Conflict Detected (Day {warn.get('day') or 1})",
                        "description": str(warn.get("message") or "Activity spacing needs rebalancing."),
                        "recommendation": (
                            (rc.get("suggested_corrections") or ["Trim or space conflicting slots cleanly in Itinerary."])[0]
                        ),
                        "data_source": "reality_checker",
                        "is_live": False,
                    }
                )

        return {
            "trip_id": trip.id,
            "destination": trip.destination,
            "alerts_count": len(alerts),
            "alerts": alerts,
            "weather_checked": weather,
            "status": "attention_recommended" if alerts else "clear",
        }


disruption_agent = DisruptionAgent()
