from typing import Any


class RecoveryAgent:
    """Agent 10: Generates and scores multi-strategy recovery alternatives using Hindsight signals."""

    def generate_plans(
        self,
        trip: Any,
        disruption: Any,
        impact: dict[str, Any],
        memory_signals: dict[str, Any],
        recalled_memories: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        d_type = disruption.disruption_type
        travellers = max(1, trip.travellers_count)
        dest_name = str(getattr(trip, "destination", "your destination") or "your destination")
        is_ooty = "ooty" in dest_name.lower()
        memory_texts = [m.get("text", "") for m in recalled_memories[:3]]
        prefer_convenience = memory_signals.get("avoid_long_transfers") or memory_signals.get(
            "prefer_convenience_on_disruption"
        )

        if d_type in {"train_delay", "train_cancellation", "missed_connection"}:
            junction_note = (
                "from Coimbatore/Mettupalayam straight to your hotel, preserving Day 1 afternoon nature sightseeing."
                if is_ooty
                else f"from the regional junction straight to your {dest_name} hotel, preserving Day 1 sightseeing."
            )
            afternoon_spot = "Botanical Garden" if is_ooty else f"primary {dest_name}"
            morning_leg = "morning heritage Toy Train" if is_ooty else f"early morning {dest_name} regional link"
            plans = [
                {
                    "strategy_name": "Direct Junction Cab + Afternoon Resequence",
                    "summary": f"Bypass the delayed connecting leg with a direct cab {junction_note}",
                    "additional_cost": round(1800.0 if travellers <= 4 else 2600.0, 2),
                    "time_impact_mins": -45,
                    "convenience_score": 94,
                    "transfers_count": 0,
                    "preference_match_score": 95 if prefer_convenience else 82,
                    "itinerary_impact": f"Shifts Day 1 check-in by +60m and keeps afternoon {afternoon_spot} visit intact.",
                    "actions": [
                        {"type": "notify_hotel", "detail": "Send automated late check-in notice (+60 mins)"},
                        {"type": "book_cab", "detail": f"Book direct AC cab from junction to {dest_name} stay (0 extra transfers)"},
                        {"type": "shift_day1", "detail": "Shift Day 1 afternoon activity start by +45 mins"},
                    ],
                    "memory_reasons": (
                        ["Matches Hindsight memory: traveller dislikes multi-leg transfers and values direct convenience."]
                        if prefer_convenience
                        else ["Fastest door-to-door recovery preserving Day 1 schedule."]
                    ),
                },
                {
                    "strategy_name": "Wait for Next Express Connection + Shift Day 1 to Day 2",
                    "summary": (
                        "Take the next scheduled rail/bus departure at minimal fare and move missed Day 1 afternoon spot to Day 2 morning."
                    ),
                    "additional_cost": round(320.0 * travellers, 2),
                    "time_impact_mins": 180,
                    "convenience_score": 66,
                    "transfers_count": 2,
                    "preference_match_score": 58 if prefer_convenience else 86,
                    "itinerary_impact": "Adds 3 hours transit wait; Day 1 evening becomes rest-only, Day 2 becomes fuller.",
                    "actions": [
                        {"type": "rebook_rail", "detail": "Board next connecting passenger train / state coach"},
                        {"type": "resequence", "detail": "Defer Day 1 sightseeing item to Day 2 afternoon"},
                    ],
                    "memory_reasons": (
                        ["Lower match: requires 2 transfers and longer station wait."]
                        if prefer_convenience
                        else ["Most economical option keeping rail budget intact."]
                    ),
                },
                {
                    "strategy_name": f"Overnight Junction Rest + Morning {dest_name} Transfer",
                    "summary": (
                        f"Check into a station-adjacent transit room tonight and catch the {morning_leg} fresh."
                    ),
                    "additional_cost": round(2400.0, 2),
                    "time_impact_mins": 420,
                    "convenience_score": 78,
                    "transfers_count": 1,
                    "preference_match_score": 74,
                    "itinerary_impact": f"Compresses Day 1 arrival; preserves fresh morning {dest_name} connection.",
                    "actions": [
                        {"type": "transit_stay", "detail": "Book 1-night transit room near junction"},
                        {"type": "morning_rail", "detail": f"Board 07:10 AM {morning_leg}"},
                    ],
                    "memory_reasons": memory_texts[:1] or ["Balances comfort with scenic rail experience."],
                },
            ]
        elif d_type in {"bad_weather", "attraction_closure"}:
            plans = [
                {
                    "strategy_name": "Indoor Heritage & Tea-Tasting Swap",
                    "summary": "Replace exposed outdoor spots on the affected day with sheltered tea factory tastings, heritage cafes, and museum stops.",
                    "additional_cost": round(350.0 * travellers, 2),
                    "time_impact_mins": 0,
                    "convenience_score": 90,
                    "transfers_count": 0,
                    "preference_match_score": 91,
                    "itinerary_impact": "Zero lost sightseeing time; keeps schedule relaxed and dry.",
                    "actions": [
                        {"type": "swap_activity", "detail": "Replace outdoor peak visit with Covered Tea Estate & Museum"},
                    ],
                    "memory_reasons": memory_texts[:1] or ["Preserves trip pace without weather exposure."],
                },
                {
                    "strategy_name": "Swap Affected Day with Clear-Forecast Day",
                    "summary": "Rotate outdoor peak visits to the following day while shifting today to a light market & cafe loop.",
                    "additional_cost": 0.0,
                    "time_impact_mins": 0,
                    "convenience_score": 84,
                    "transfers_count": 0,
                    "preference_match_score": 88,
                    "itinerary_impact": "Swaps Day schedules at zero extra cost.",
                    "actions": [
                        {"type": "swap_days", "detail": "Swap outdoor attraction slot to next clear-weather day"},
                    ],
                    "memory_reasons": ["Zero-cost adjustment protecting outdoor highlights."],
                },
            ]
        else:
            plans = [
                {
                    "strategy_name": "Central Boutique Relocation / Buffer Rebalance",
                    "summary": "Switch to a verified central stay close to primary attractions or absorb variance from trip contingency.",
                    "additional_cost": round(max(1200.0, float(disruption.extra_cost_estimate or 1500.0)), 2),
                    "time_impact_mins": 15,
                    "convenience_score": 91,
                    "transfers_count": 0,
                    "preference_match_score": 92 if memory_signals.get("prefer_close_to_attractions") else 83,
                    "itinerary_impact": "Keeps all core sightseeing activities untouched.",
                    "actions": [
                        {"type": "reallocate_budget", "detail": "Apply contingency reserve & update stay/activity slot"},
                    ],
                    "memory_reasons": (
                        ["Matches Hindsight preference for accommodation close to attractions."]
                        if memory_signals.get("prefer_close_to_attractions")
                        else ["Maintains itinerary continuity with minimal friction."]
                    ),
                },
                {
                    "strategy_name": "Budget-Neutral Activity Trim",
                    "summary": "Drop one high-cost optional activity to offset unexpected disruption expenses without exceeding budget.",
                    "additional_cost": 0.0,
                    "time_impact_mins": 0,
                    "convenience_score": 76,
                    "transfers_count": 0,
                    "preference_match_score": 79,
                    "itinerary_impact": "Removes 1 optional paid stop to protect total budget cap.",
                    "actions": [
                        {"type": "trim_activity", "detail": "Remove lowest-priority paid stop to keep total spend under budget"},
                    ],
                    "memory_reasons": ["Protects per-person budget target."],
                },
            ]

        # Apply explicit weighted recovery optimization: S = 0.35T + 0.30B + 0.20C + 0.15P
        # Enforce hard trip/traveller budget cap before recommending an option
        bb = getattr(trip, "budget_breakdown", None) or {}
        trip_total_budget = float(getattr(trip, "total_budget", 0) or 0)
        base_estimated = float(bb.get("total_estimated") or (trip_total_budget * 0.85))
        user_obj = getattr(trip, "user", None)
        user_prof = getattr(user_obj, "profile", None) if user_obj else None
        prof_cap = getattr(user_prof, "max_trip_budget_inr", None) if user_prof else None
        hard_cap = float(prof_cap) if prof_cap is not None and trip_total_budget <= 0 else (
            min(trip_total_budget, float(prof_cap)) if (prof_cap and trip_total_budget > 0) else trip_total_budget
        )
        remaining_headroom = max(0.0, hard_cap - base_estimated)

        for p in plans:
            add_cost = float(p.get("additional_cost") or 0.0)
            time_mins = int(p.get("time_impact_mins") or 0)
            conv_score = float(p.get("convenience_score") or 80)
            pref_score = float(p.get("preference_match_score") or 80)

            # T: Time suitability (0-100) — negative/zero time impact stays near 94-98, long waits decay
            time_score = round(max(18.0, min(98.0, 92.0 - max(0, time_mins) * 0.15)), 1)
            # B: Budget suitability (0-100) + Hard Constraint Check
            projected_total = base_estimated + add_cost
            within_cap = (hard_cap <= 0) or (add_cost <= 0) or (projected_total <= hard_cap)
            if add_cost <= 0:
                budget_score = 98.0
            elif hard_cap > 0:
                overage = max(0.0, projected_total - hard_cap)
                if overage > 0:
                    budget_score = round(max(12.0, 48.0 - (overage / max(1.0, hard_cap)) * 120.0), 1)
                else:
                    ratio_used = add_cost / max(1.0, max(remaining_headroom, hard_cap * 0.12))
                    budget_score = round(max(55.0, min(95.0, 94.0 - ratio_used * 22.0)), 1)
            else:
                budget_score = 78.0

            weighted_score = round(
                0.35 * time_score + 0.30 * budget_score + 0.20 * conv_score + 0.15 * pref_score,
                2,
            )
            guard_reason = None
            if not within_cap:
                guard_reason = (
                    f"Exceeds hard budget cap of ₹{int(hard_cap):,} "
                    f"(projected ₹{int(projected_total):,} with +₹{int(add_cost):,} recovery cost)."
                )
                p["memory_reasons"] = [*(p.get("memory_reasons") or []), guard_reason]

            p["score"] = weighted_score
            p["within_budget"] = within_cap
            p["feasible"] = within_cap
            p["budget_guard_reason"] = guard_reason
            p["score_breakdown"] = {
                "formula": "S = 0.35T + 0.30B + 0.20C + 0.15P",
                "weighted_score": weighted_score,
                "time_suitability": time_score,
                "budget_suitability": budget_score,
                "convenience": round(conv_score, 1),
                "preference_match": round(pref_score, 1),
                "within_budget": within_cap,
                "feasible": within_cap,
                "hard_budget_cap": round(hard_cap, 2) if hard_cap > 0 else None,
                "projected_total_spend": round(projected_total, 2),
                "budget_guard_reason": guard_reason,
            }

        feasible_indices = [idx for idx, p in enumerate(plans) if p["feasible"]]
        if feasible_indices:
            best_idx = max(feasible_indices, key=lambda idx: (plans[idx]["score"], plans[idx]["preference_match_score"]))
        else:
            best_idx = min(range(len(plans)), key=lambda idx: (plans[idx]["additional_cost"], -plans[idx]["score"]))
        for idx, p in enumerate(plans):
            p["is_recommended"] = idx == best_idx
        return plans


recovery_agent = RecoveryAgent()
