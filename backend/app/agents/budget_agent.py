from typing import Any, Optional


PHASE3_BUDGET_CATEGORIES = [
    "train_tickets",
    "flight_tickets",
    "accommodation",
    "food",
    "local_transport",
    "activities",
    "shopping",
    "emergency",
    "other",
]


def _normalize_expense_category(raw: str, mode_hint: str = "train") -> str:
    c = (raw or "other").strip().lower()
    if c == "transportation":
        if mode_hint == "flight":
            return "flight_tickets"
        if mode_hint == "bus":
            return "other"
        return "train_tickets"
    if c == "miscellaneous":
        return "other"
    if c in PHASE3_BUDGET_CATEGORIES:
        return c
    return "other"


class BudgetAgent:
    """Agent 5: Deterministic budget allocation, 9-category reconciliation & What-If simulation."""

    MEAL_RATE_BY_TIER = {
        "budget": 420,
        "balanced": 600,
        "comfort": 1150,
    }
    LOCAL_TRANSPORT_DAY_RATE = {
        "budget": 320,
        "balanced": 580,
        "comfort": 1200,
    }

    def calculate_plan_budget(
        self,
        tier: str,
        days: int,
        travellers: int,
        total_budget: float,
        rail_option: Optional[dict[str, Any]],
        stay_option: Optional[dict[str, Any]],
        itinerary_items: list[dict[str, Any]],
        memory_signals: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        signals = memory_signals or {}
        mode_used = (rail_option or {}).get("mode", "train")

        one_way_fare = float((rail_option or {}).get("total_fare") or (1600 * travellers))
        transport_cost = round(one_way_fare * 2, 2)

        accommodation_cost = float(
            (stay_option or {}).get(
                "total_stay_cost",
                max(1, days - 1) * 2800 * max(1, (travellers + 1) // 2),
            )
        )
        food_cost = round(self.MEAL_RATE_BY_TIER.get(tier, 900) * days * travellers, 2)

        base_local = self.LOCAL_TRANSPORT_DAY_RATE.get(tier, 850) * days * max(1, (travellers + 2) // 3)
        local_multiplier = 1.0
        local_note = "Standard daily local cab/auto allocation."
        if signals.get("local_transport_overspend"):
            local_multiplier = 1.35
            local_note = (
                "Adjusted +35% based on Hindsight memory of previous local transport overspend."
            )
        if stay_option and float(stay_option.get("distance_to_attractions_km", 2.0)) <= 0.9:
            local_multiplier *= 0.85
            local_note += " Offset -15% due to central stay close to attractions."
        local_transport_cost = round(base_local * local_multiplier, 2)

        activity_cost = round(
            sum(
                float(item.get("estimated_cost", 0))
                for item in itinerary_items
                if item.get("category") not in {"transit", "checkin"}
            )
            * travellers,
            2,
        )

        subtotal = transport_cost + accommodation_cost + food_cost + local_transport_cost + activity_cost
        emergency_reserve = round(subtotal * 0.06, 2)
        total_estimated = round(subtotal + emergency_reserve, 2)
        per_person_estimated = round(total_estimated / max(1, travellers), 2)
        remaining = round(total_budget - total_estimated, 2)

        categories = {
            # Keep `transportation` key for Phase 1/2 compatibility AND populate explicit ticket category
            "transportation": transport_cost,
            "train_tickets": transport_cost if mode_used == "train" else 0.0,
            "flight_tickets": transport_cost if mode_used == "flight" else 0.0,
            "accommodation": accommodation_cost,
            "food": food_cost,
            "local_transport": local_transport_cost,
            "activities": activity_cost,
            "shopping": 0.0,
            "emergency": emergency_reserve,
            "other": transport_cost if mode_used == "bus" else 0.0,
            "miscellaneous": emergency_reserve,
        }

        return {
            "tier": tier,
            "currency": "INR",
            "travellers": travellers,
            "total_budget": round(total_budget, 2),
            "total_estimated": total_estimated,
            "per_person_estimated": per_person_estimated,
            "remaining_budget": remaining,
            "within_budget": total_estimated <= total_budget,
            "local_transport_note": local_note,
            "categories": categories,
        }

    def summarize_expenses(
        self,
        trip_budget: float,
        travellers: int,
        budget_breakdown: dict[str, Any],
        expenses: list[Any],
        mode_hint: str = "train",
    ) -> dict[str, Any]:
        planned_cats = dict((budget_breakdown or {}).get("categories") or {})
        custom_cats = dict((budget_breakdown or {}).get("custom_category_budgets") or {})

        estimated_by_cat = {c: 0.0 for c in PHASE3_BUDGET_CATEGORIES}
        for c in PHASE3_BUDGET_CATEGORIES:
            if c in custom_cats:
                estimated_by_cat[c] = float(custom_cats[c])
            elif c in planned_cats:
                estimated_by_cat[c] = float(planned_cats[c])
            elif c == "train_tickets" and mode_hint != "flight" and "transportation" in planned_cats:
                estimated_by_cat[c] = float(planned_cats["transportation"])
            elif c == "flight_tickets" and mode_hint == "flight" and "transportation" in planned_cats:
                estimated_by_cat[c] = float(planned_cats["transportation"])
            elif c == "emergency" and "miscellaneous" in planned_cats and "emergency" not in planned_cats:
                estimated_by_cat[c] = float(planned_cats["miscellaneous"])

        actual_by_cat = {c: 0.0 for c in PHASE3_BUDGET_CATEGORIES}
        shared_total = 0.0
        individual_total = 0.0
        paid_by_summary: dict[str, float] = {}

        for exp in expenses:
            cat = _normalize_expense_category(exp.category, mode_hint=mode_hint)
            amt = float(exp.actual_amount)
            actual_by_cat[cat] += amt
            if exp.estimated_amount and exp.estimated_amount > 0 and estimated_by_cat[cat] == 0:
                estimated_by_cat[cat] += float(exp.estimated_amount)
            if getattr(exp, "is_shared", True):
                shared_total += amt
            else:
                individual_total += amt
            payer = (exp.paid_by or "Self").strip()
            paid_by_summary[payer] = round(paid_by_summary.get(payer, 0.0) + amt, 2)

        total_estimated = round(sum(estimated_by_cat.values()), 2)
        total_actual = round(sum(actual_by_cat.values()), 2)
        remaining = round(trip_budget - total_actual, 2)

        category_breakdown = []
        overrun_warnings: list[str] = []
        if total_actual > trip_budget:
            overrun_warnings.append(
                f"Total actual spend (₹{int(total_actual):,}) exceeded overall trip budget (₹{int(trip_budget):,}) by ₹{int(total_actual - trip_budget):,}."
            )

        for cat in PHASE3_BUDGET_CATEGORIES:
            est = round(estimated_by_cat[cat], 2)
            act = round(actual_by_cat[cat], 2)
            share_pct = round((act / total_actual) * 100, 1) if total_actual > 0 else 0.0
            if est > 0 and act > est:
                overrun_warnings.append(
                    f"{cat.replace('_', ' ').title()}: spent ₹{int(act):,} vs ₹{int(est):,} budget (+₹{int(act - est):,})."
                )
            category_breakdown.append(
                {
                    "category": cat,
                    "estimated": est,
                    "actual": act,
                    "variance": round(act - est, 2),
                    "share_pct": share_pct,
                }
            )

        return {
            "total_budget": round(trip_budget, 2),
            "total_estimated": total_estimated,
            "total_actual": total_actual,
            "remaining_budget": remaining,
            "shared_expenses": round(shared_total, 2),
            "individual_expenses": round(individual_total, 2),
            "paid_by_summary": paid_by_summary,
            "per_person_budget": round(trip_budget / max(1, travellers), 2),
            "per_person_actual": round(total_actual / max(1, travellers), 2),
            "utilization_pct": round((total_actual / trip_budget) * 100, 1) if trip_budget > 0 else 0.0,
            "overrun_warnings": overrun_warnings,
            "category_breakdown": category_breakdown,
        }

    def simulate_what_if(
        self,
        trip: Any,
        items: list[Any],
        budget_delta: float = 0.0,
        extra_days: int = 0,
        transport_mode: Optional[str] = None,
        remove_activity_id: Optional[int] = None,
        closer_hotel: bool = False,
    ) -> dict[str, Any]:
        orig_breakdown = dict(trip.budget_breakdown or {})
        orig_cats = dict(orig_breakdown.get("categories") or {})
        orig_total = float(orig_breakdown.get("total_estimated", trip.total_budget))
        orig_tr = float(orig_cats.get("transportation", 0) or 0)
        bus_ticket_mirrored_in_other = (
            orig_tr > 0
            and float(orig_cats.get("train_tickets", 0) or 0) == 0.0
            and float(orig_cats.get("flight_tickets", 0) or 0) == 0.0
            and abs(float(orig_cats.get("other", 0) or 0) - orig_tr) < 0.01
        )

        new_cats = dict(orig_cats)
        new_days = max(1, trip.days + extra_days)
        new_budget = float(trip.total_budget) + budget_delta
        changes: list[str] = []

        if extra_days != 0:
            day_stay = (orig_cats.get("accommodation", 5000) / max(1, trip.days - 1))
            day_food = (orig_cats.get("food", 2000) / max(1, trip.days))
            day_local = (orig_cats.get("local_transport", 1200) / max(1, trip.days))
            new_cats["accommodation"] = round(max(0.0, new_cats.get("accommodation", 0) + day_stay * extra_days), 2)
            new_cats["food"] = round(max(0.0, new_cats.get("food", 0) + day_food * extra_days), 2)
            new_cats["local_transport"] = round(max(0.0, new_cats.get("local_transport", 0) + day_local * extra_days), 2)
            changes.append(f"Adjusted duration by {extra_days:+d} day(s) -> {new_days} days total.")

        if transport_mode:
            mode_l = transport_mode.lower()
            curr_tr = float(new_cats.get("transportation", 6000))
            if mode_l == "bus":
                new_cats["transportation"] = round(curr_tr * 0.78, 2)
                if bus_ticket_mirrored_in_other:
                    new_cats["other"] = new_cats["transportation"]
                changes.append("Switched intercity mode to Bus (-22% transit fare, longer travel duration).")
            elif mode_l == "flight":
                new_cats["transportation"] = round(curr_tr * 2.6, 2)
                if bus_ticket_mirrored_in_other:
                    new_cats["other"] = 0.0
                changes.append("Switched intercity mode to Flight (+160% transit fare, saves ~14 hours).")
            elif mode_l == "train":
                new_cats["transportation"] = round(curr_tr * 1.0, 2)
                if bus_ticket_mirrored_in_other:
                    new_cats["other"] = 0.0
                changes.append("Kept Express Rail corridor for best cost-to-comfort balance.")

        if remove_activity_id is not None:
            removed = [i for i in items if i.id == remove_activity_id]
            if removed:
                saved = float(removed[0].estimated_cost) * trip.travellers_count
                new_cats["activities"] = round(max(0.0, new_cats.get("activities", 0) - saved), 2)
                changes.append(f"Removed '{removed[0].title}' (-₹{int(saved)} activity cost).")

        if closer_hotel:
            new_cats["accommodation"] = round(new_cats.get("accommodation", 0) * 1.18, 2)
            new_cats["local_transport"] = round(new_cats.get("local_transport", 0) * 0.65, 2)
            changes.append(
                "Upgraded to hotel near attractions (+18% stay, -35% local cab expense & less transit fatigue)."
            )

        if budget_delta != 0:
            changes.append(f"Adjusted total budget cap by ₹{int(budget_delta):+d} -> ₹{int(new_budget):,}.")

        # Avoid double-counting transportation vs ticket sub-buckets (and bus ticket mirror in `other`)
        if "transportation" in new_cats and (
            "train_tickets" in new_cats or "flight_tickets" in new_cats or bus_ticket_mirrored_in_other
        ):
            extra_other = 0.0 if bus_ticket_mirrored_in_other else float(new_cats.get("other", 0))
            new_total = round(
                float(new_cats.get("transportation", 0))
                + float(new_cats.get("accommodation", 0))
                + float(new_cats.get("food", 0))
                + float(new_cats.get("local_transport", 0))
                + float(new_cats.get("activities", 0))
                + float(new_cats.get("shopping", 0))
                + float(new_cats.get("emergency", new_cats.get("miscellaneous", 0)))
                + extra_other,
                2,
            )
        else:
            new_total = round(sum(new_cats.values()), 2)

        return {
            "original": {
                "days": trip.days,
                "total_budget": round(trip.total_budget, 2),
                "total_estimated": round(orig_total, 2),
                "remaining_budget": round(trip.total_budget - orig_total, 2),
                "categories": orig_cats,
            },
            "simulated": {
                "days": new_days,
                "total_budget": round(new_budget, 2),
                "total_estimated": new_total,
                "remaining_budget": round(new_budget - new_total, 2),
                "within_budget": new_total <= new_budget,
                "categories": new_cats,
            },
            "delta_estimated": round(new_total - orig_total, 2),
            "changes_applied": changes or ["No parameter modifications applied."],
        }


budget_agent = BudgetAgent()
