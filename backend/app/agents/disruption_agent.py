from typing import Any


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


disruption_agent = DisruptionAgent()
