from collections import Counter
from typing import Any


class GroupIntelligenceAgent:
    """Agent 7: Collaborative group preferences, conflict detection, shared budget & settlement math."""

    def analyze_group(
        self,
        destination: str,
        days: int,
        members: list[dict[str, Any]],
        privacy_safe_traits: list[str] | None = None,
    ) -> dict[str, Any]:
        if not members:
            return {
                "budget_summary": {
                    "min_individual_budget": 15000,
                    "max_individual_budget": 15000,
                    "average_budget": 15000,
                    "feasible_shared_budget": 15000,
                    "total_group_budget": 15000,
                },
                "common_interests": [],
                "conflicts": [],
                "preferred_transport_consensus": "train",
                "compromise_options": [],
                "privacy_safe_hindsight_traits": privacy_safe_traits or [],
            }

        budgets = [float(m.get("individual_budget", 15000)) for m in members]
        min_budget = min(budgets)
        max_budget = max(budgets)
        avg_budget = round(sum(budgets) / len(budgets), 2)
        total_group_budget = round(sum(budgets), 2)
        feasible_shared_budget = round(min_budget + (avg_budget - min_budget) * 0.25, 2)

        interest_counts = Counter()
        comfort_levels = set()
        stay_prefs = set()
        transport_counts = Counter()
        for m in members:
            for intr in m.get("interests", []):
                interest_counts[intr.strip().lower()] += 1
            comfort_levels.add(m.get("comfort_requirement", "moderate").lower())
            stay_prefs.add(m.get("accommodation_preference", "balanced").lower())
            transport_counts[(m.get("preferred_transport") or "train").lower()] += 1

        common_interests = [k for k, v in interest_counts.items() if v >= max(2, len(members) // 2)]
        all_interests = [k for k, _ in interest_counts.most_common()]
        transport_consensus = transport_counts.most_common(1)[0][0] if transport_counts else "train"
        if transport_consensus == "either" and len(transport_counts) > 1:
            non_either = [k for k, _ in transport_counts.most_common() if k != "either"]
            if non_either:
                transport_consensus = non_either[0]

        conflicts: list[dict[str, str]] = []
        if max_budget - min_budget >= 4000:
            low_names = [m["name"] for m in members if float(m["individual_budget"]) <= min_budget + 1000]
            high_names = [m["name"] for m in members if float(m["individual_budget"]) >= max_budget - 1000]
            conflicts.append(
                {
                    "type": "budget_gap",
                    "severity": "high",
                    "description": f"Budget spread of ₹{int(max_budget - min_budget):,} between {', '.join(low_names)} (₹{int(min_budget):,}) and {', '.join(high_names)} (₹{int(max_budget):,}).",
                    "resolution": f"Set core shared budget at ₹{int(feasible_shared_budget):,}/person and keep premium add-ons optional.",
                }
            )

        if "train" in transport_counts and "flight" in transport_counts:
            conflicts.append(
                {
                    "type": "transport_split",
                    "severity": "medium",
                    "description": "Group split between Train (value/scenic) and Flight (time-saving) preferences.",
                    "resolution": f"Book group core accommodation at {destination} while letting members choose daytime Express Rail or direct Economy flight.",
                }
            )

        if len(comfort_levels) > 1 and ("luxury" in comfort_levels or "high" in comfort_levels or "comfort" in comfort_levels) and ("budget" in comfort_levels or "basic" in comfort_levels):
            conflicts.append(
                {
                    "type": "comfort_vs_economy",
                    "severity": "medium",
                    "description": "Divergent accommodation & comfort expectations across group members.",
                    "resolution": "Select a central mid-range boutique stay with private rooms and shared lounge.",
                }
            )

        has_adventure = any(
            "adventure" in [i.lower() for i in m.get("interests", [])] or "trek" in " ".join(m.get("preferred_activities", [])).lower()
            for m in members
        )
        has_relaxed = any(
            "scenic" in [i.lower() for i in m.get("interests", [])] or "relaxed" in m.get("comfort_requirement", "").lower() or "relaxation" in [i.lower() for i in m.get("interests", [])]
            for m in members
        )
        if has_adventure and has_relaxed:
            conflicts.append(
                {
                    "type": "pace_and_activity_split",
                    "severity": "medium",
                    "description": "Some travellers want active trekking/adventure while others prefer relaxed scenic viewpoints.",
                    "resolution": "Pair morning split-track slots (short trek vs lakeside garden) and reunite for afternoon sightseeing & dinner.",
                }
            )

        compromise_options = [
            {
                "option_id": "opt_split_harmony",
                "title": "Split-Morning Harmony Plan",
                "estimated_cost_per_person": round(feasible_shared_budget, 2),
                "description": (
                    f"Central boutique stay in {destination} within ₹{int(feasible_shared_budget):,}/person. "
                    "Mornings feature parallel optional tracks (adventure trail vs botanical/lake stroll), reuniting for shared lunches."
                ),
                "satisfied_members": [
                    {
                        "name": m["name"],
                        "match_pct": 92 if float(m["individual_budget"]) >= feasible_shared_budget * 0.9 else 84,
                        "reason": f"Honors {', '.join(m.get('interests') or ['scenic'])} while capping shared spend near ₹{int(feasible_shared_budget):,}.",
                    }
                    for m in members
                ],
            },
            {
                "option_id": "opt_budget_anchor",
                "title": "Strict-Budget Anchor Plan",
                "estimated_cost_per_person": round(min_budget, 2),
                "description": (
                    f"Locks all core rail, stay, and meals strictly under ₹{int(min_budget):,}/person so zero travellers stretch financially."
                ),
                "satisfied_members": [
                    {
                        "name": m["name"],
                        "match_pct": 96 if float(m["individual_budget"]) <= min_budget + 1000 else 78,
                        "reason": "Guarantees zero budget overrun for every member.",
                    }
                    for m in members
                ],
            },
            {
                "option_id": "opt_comfort_central",
                "title": "Central Comfort & Zero-Friction Plan",
                "estimated_cost_per_person": round(avg_budget, 2),
                "description": (
                    f"Upgrades to a central resort/boutique stay near attractions in {destination} with shared private transfers."
                ),
                "satisfied_members": [
                    {
                        "name": m["name"],
                        "match_pct": 94 if m.get("comfort_requirement", "").lower() in {"high", "comfort", "luxury"} else 76,
                        "reason": "Maximizes comfort and eliminates multi-leg local commutes.",
                    }
                    for m in members
                ],
            },
        ]

        return {
            "destination": destination,
            "days": days,
            "member_count": len(members),
            "budget_summary": {
                "min_individual_budget": min_budget,
                "max_individual_budget": max_budget,
                "average_budget": avg_budget,
                "feasible_shared_budget": feasible_shared_budget,
                "total_group_budget": total_group_budget,
            },
            "preferred_transport_consensus": transport_consensus,
            "common_interests": common_interests or all_interests[:3],
            "all_interests": all_interests,
            "conflicts": conflicts,
            "compromise_options": compromise_options,
            "privacy_safe_hindsight_traits": privacy_safe_traits or [],
        }

    def calculate_group_budget_ledger(
        self,
        members: list[dict[str, Any]],
        expenses: list[Any],
        feasible_shared_budget_pp: float,
    ) -> dict[str, Any]:
        names = [m["name"] for m in members]
        if not names:
            return {
                "total_group_budget": 0.0,
                "shared_expenses_total": 0.0,
                "individual_expenses_total": 0.0,
                "total_recorded_expenses": 0.0,
                "member_balances": [],
                "settlement_transfers": [],
            }

        total_group_budget = round(sum(float(m.get("individual_budget", 0)) for m in members), 2)
        name_lookup = {n.strip().lower(): n for n in names}
        paid_by = {n: 0.0 for n in names}
        fair_share = {n: 0.0 for n in names}
        shared_total = 0.0
        individual_total = 0.0

        for exp in expenses:
            amt = float(getattr(exp, "amount", 0.0))
            raw_payer = str(getattr(exp, "paid_by_member", names[0])).strip()
            payer = name_lookup.get(raw_payer.lower(), raw_payer)
            split_type = getattr(exp, "split_type", "shared")
            raw_participants = getattr(exp, "participants", None) or []
            participants: list[str] = []
            for p in raw_participants:
                canon = name_lookup.get(str(p).strip().lower())
                if canon and canon not in participants:
                    participants.append(canon)
            if not participants:
                participants = names if split_type == "shared" else ([payer] if payer in paid_by else [names[0]])

            if payer in paid_by:
                paid_by[payer] += amt

            per_head = amt / max(1, len(participants))
            if split_type == "shared":
                shared_total += amt
            else:
                individual_total += amt
            for p in participants:
                fair_share[p] += per_head

        member_balances = []
        debtors: list[list[Any]] = []
        creditors: list[list[Any]] = []
        for m in members:
            n = m["name"]
            paid = round(paid_by[n], 2)
            share = round(fair_share[n], 2)
            net = round(paid - share, 2)  # positive = owed money back; negative = owes group
            pending = round(max(0.0, share - paid), 2)
            member_balances.append(
                {
                    "name": n,
                    "role": m.get("role", "member"),
                    "individual_budget": round(float(m.get("individual_budget", 0)), 2),
                    "target_contribution": round(feasible_shared_budget_pp, 2),
                    "paid": paid,
                    "fair_share": share,
                    "pending_contribution": pending,
                    "net_balance": net,
                }
            )
            if net < -0.01:
                debtors.append([n, round(-net, 2)])
            elif net > 0.01:
                creditors.append([n, round(net, 2)])

        # Compute clean minimal settlement transfers (greedy largest-debtor to largest-creditor)
        debtors.sort(key=lambda x: x[1], reverse=True)
        creditors.sort(key=lambda x: x[1], reverse=True)
        settlements: list[dict[str, Any]] = []
        i, j = 0, 0
        while i < len(debtors) and j < len(creditors):
            d_name, d_amt = debtors[i]
            c_name, c_amt = creditors[j]
            pay = round(min(d_amt, c_amt), 2)
            if pay >= 0.01:
                settlements.append({"from": d_name, "to": c_name, "amount": pay})
            debtors[i][1] = round(d_amt - pay, 2)
            creditors[j][1] = round(c_amt - pay, 2)
            if debtors[i][1] <= 0.01:
                i += 1
            if creditors[j][1] <= 0.01:
                j += 1

        return {
            "total_group_budget": total_group_budget,
            "shared_expenses_total": round(shared_total, 2),
            "individual_expenses_total": round(individual_total, 2),
            "total_recorded_expenses": round(shared_total + individual_total, 2),
            "member_balances": member_balances,
            "settlement_transfers": settlements,
        }


group_agent = GroupIntelligenceAgent()
