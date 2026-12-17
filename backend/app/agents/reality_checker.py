from collections import defaultdict
from typing import Any, Optional
from app.services.geo_service import estimate_travel_minutes, haversine_km


def _parse_hhmm(val: str) -> Optional[int]:
    try:
        parts = val.strip().split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return None


class RealityCheckerAgent:
    """
    Agent 6: Deterministic Travel Reality Checker.
    Validates distances, transit durations, opening hours, overlaps, daily activity limits,
    rail connection buffers, and budget feasibility without relying on LLM arithmetic.
    """

    PACE_LIMITS = {"relaxed": 3, "moderate": 4, "packed": 5}

    def validate(
        self,
        itinerary_items: list[dict[str, Any]],
        total_budget: float,
        estimated_total_cost: float,
        travel_pace: str = "moderate",
        rail_option: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        warnings: list[dict[str, Any]] = []
        suggestions: list[str] = []

        time_penalties = 0
        geo_penalties = 0
        budget_penalties = 0

        # 1. Budget feasibility
        budget_feasible = estimated_total_cost <= total_budget
        if not budget_feasible:
            over_by = round(estimated_total_cost - total_budget, 2)
            budget_penalties += min(45, int((over_by / max(1.0, total_budget)) * 100) + 15)
            warnings.append(
                {
                    "type": "budget_overrun",
                    "severity": "high",
                    "day": None,
                    "message": f"Estimated cost (₹{int(estimated_total_cost):,}) exceeds budget (₹{int(total_budget):,}) by ₹{int(over_by):,}.",
                }
            )
            suggestions.append(
                "Switch to the Budget Explorer tier or trim paid add-on activities to stay within budget."
            )

        # 2. Rail transfer buffer check
        if rail_option and rail_option.get("transfers", 0) > 0:
            buf = int(rail_option.get("transfer_buffer_mins", 60))
            if buf < 45:
                time_penalties += 15
                warnings.append(
                    {
                        "type": "tight_rail_transfer",
                        "severity": "medium",
                        "day": 1,
                        "message": f"Train transfer buffer is only {buf} mins; high risk of missed connection if inbound train delays.",
                    }
                )
                suggestions.append("Choose a rail itinerary with >=60 mins junction buffer or fewer transfers.")

        # 3. Group items by day & validate chronologically
        by_day: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for item in itinerary_items:
            by_day[int(item.get("day_number", 1))].append(item)

        max_daily_limit = self.PACE_LIMITS.get(travel_pace, 4)

        for day, day_items in sorted(by_day.items()):
            day_items.sort(key=lambda x: (_parse_hhmm(x.get("start_time", "09:00")) or 0, x.get("order_index", 0)))

            # Daily overload check
            sightseeing_count = sum(
                1 for i in day_items if i.get("category") not in {"checkin", "transit"}
            )
            if len(day_items) > 5 or sightseeing_count > max_daily_limit:
                time_penalties += 18
                warnings.append(
                    {
                        "type": "daily_overload",
                        "severity": "high" if len(day_items) > 5 else "medium",
                        "day": day,
                        "message": f"Day {day} schedules {len(day_items)} stops ({sightseeing_count} activities), exceeding realistic {travel_pace} pace limit ({max_daily_limit}).",
                    }
                )
                suggestions.append(
                    f"Move 1–2 lower-priority stops from Day {day} to another day or relax afternoon slots."
                )

            prev_item = None
            for item in day_items:
                st = _parse_hhmm(item.get("start_time", ""))
                et = _parse_hhmm(item.get("end_time", ""))
                title = item.get("title", "Activity")

                if st is not None and et is not None and et <= st:
                    time_penalties += 12
                    warnings.append(
                        {
                            "type": "invalid_time_range",
                            "severity": "high",
                            "day": day,
                            "message": f"Day {day}: '{title}' end time ({item.get('end_time')}) is not after start time ({item.get('start_time')}).",
                        }
                    )

                # Opening hours check
                oh = item.get("opening_hours", "08:00-18:00")
                if "-" in oh and st is not None and et is not None:
                    o_str, c_str = oh.split("-", 1)
                    o_min = _parse_hhmm(o_str)
                    c_min = _parse_hhmm(c_str)
                    if o_min is not None and c_min is not None:
                        if st < o_min or et > c_min:
                            time_penalties += 14
                            warnings.append(
                                {
                                    "type": "opening_hours_conflict",
                                    "severity": "high",
                                    "day": day,
                                    "message": f"Day {day}: '{title}' ({item.get('start_time')}–{item.get('end_time')}) falls outside opening hours ({oh}).",
                                }
                            )
                            suggestions.append(f"Reschedule '{title}' on Day {day} inside {oh}.")

                # Consecutive overlap & geographical transit check
                if prev_item is not None:
                    prev_et = _parse_hhmm(prev_item.get("end_time", ""))
                    if prev_et is not None and st is not None:
                        gap = st - prev_et
                        if gap < 0:
                            time_penalties += 20
                            warnings.append(
                                {
                                    "type": "activity_overlap",
                                    "severity": "high",
                                    "day": day,
                                    "message": f"Day {day}: '{title}' starts at {item.get('start_time')} before '{prev_item.get('title')}' ends at {prev_item.get('end_time')}.",
                                }
                            )
                            suggestions.append(
                                f"Shift '{title}' start time on Day {day} after {prev_item.get('end_time')} plus transit buffer."
                            )
                        else:
                            # Compute actual transit time needed (skip intra-day hop check when item itself is an inter-city transit leg)
                            is_intercity_leg = bool(
                                item.get("category") == "transit"
                                or (item.get("source_meta") or {}).get("is_intercity_leg")
                                or str(item.get("title", "")).startswith(("Travel from", "Inter-City Transfer"))
                            )
                            lat1 = prev_item.get("latitude")
                            lon1 = prev_item.get("longitude")
                            lat2 = item.get("latitude")
                            lon2 = item.get("longitude")
                            if not is_intercity_leg and None not in (lat1, lon1, lat2, lon2):
                                dist_km = haversine_km(float(lat1), float(lon1), float(lat2), float(lon2))
                                needed_mins = estimate_travel_minutes(dist_km)
                                if dist_km > 35:
                                    geo_penalties += 15
                                    warnings.append(
                                        {
                                            "type": "long_intra_day_distance",
                                            "severity": "medium",
                                            "day": day,
                                            "message": f"Day {day}: {dist_km} km hop between '{prev_item.get('title')}' and '{title}' may cause fatigue.",
                                        }
                                    )
                                if gap < needed_mins:
                                    geo_penalties += 16
                                    warnings.append(
                                        {
                                            "type": "insufficient_transit_buffer",
                                            "severity": "medium",
                                            "day": day,
                                            "message": f"Day {day}: Only {gap} mins between '{prev_item.get('title')}' and '{title}', but {dist_km} km transit needs ~{needed_mins} mins.",
                                        }
                                    )
                                    suggestions.append(
                                        f"Add at least {needed_mins - gap} mins transit gap before '{title}' on Day {day}."
                                    )

                prev_item = item

        budget_score = max(10, 100 - budget_penalties)
        time_score = max(10, 100 - time_penalties)
        geo_score = max(10, 100 - geo_penalties)
        overall_score = round((budget_score * 0.35 + time_score * 0.35 + geo_score * 0.30))

        if not suggestions:
            suggestions.append("Schedule passes all distance, opening-hour, pacing, and budget checks.")

        return {
            "overall_score": overall_score,
            "budget_feasibility": {"score": budget_score, "feasible": budget_feasible},
            "time_feasibility": {"score": time_score, "feasible": time_score >= 70},
            "geographical_feasibility": {"score": geo_score, "feasible": geo_score >= 70},
            "warnings": warnings,
            "suggested_corrections": list(dict.fromkeys(suggestions)),
        }


reality_checker = RealityCheckerAgent()
