from typing import Any, Optional
from app.services.railway_service import search_railways


class RailwayAgent:
    """Agent 1: Railway discovery, comparison, and Hindsight-aware ranking."""

    def recommend(
        self,
        origin: str,
        destination: str,
        travel_date: str,
        travellers: int,
        preferred_class: str = "3A",
        memory_signals: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        signals = memory_signals or {}
        search_res = search_railways(
            source=origin,
            destination=destination,
            travel_date=travel_date,
            travellers=travellers,
            preferred_class=preferred_class,
        )
        journeys = search_res["journeys"]

        scored: list[tuple[float, dict[str, Any]]] = []
        for j in journeys:
            # Baseline preference favors lower fare & iconic scenic rail when no transfer aversion exists
            score = float(j["comfort_rating"]) * 12.0 + max(0.0, (2200 - j["fare_per_person"]) / 35.0)
            reasons = list(j["highlights"])

            if signals.get("avoid_long_transfers"):
                if j["transfers"] == 0 or (j["transfers"] == 1 and j["transfer_buffer_mins"] >= 50):
                    score += 45.0
                    reasons.append("Memory-aligned: minimizes transfers & avoids tight connections")
                else:
                    score -= 45.0
                    reasons.append("Penalized: multiple transfers conflict with past transfer dislike")

            if signals.get("avoid_long_transfers") and j["delay_risk"] == "low":
                score += 15.0

            enriched = {
                **j,
                "agent_score": round(score, 1),
                "agent_reasons": reasons,
            }
            scored.append((score, enriched))

        scored.sort(key=lambda item: item[0], reverse=True)
        ranked = [item[1] for item in scored]
        top_pick = ranked[0] if ranked else None

        return {
            "recommended": top_pick,
            "alternatives": ranked,
            "direct_rail_available": search_res.get("direct_rail_available", True),
            "rail_connectivity_note": search_res.get("rail_connectivity_note", ""),
            "nearest_railhead": search_res.get("nearest_railhead"),
            "data_source": search_res["data_source"],
            "verification_status": search_res["verification_status"],
            "notice": search_res["notice"],
        }


railway_agent = RailwayAgent()
