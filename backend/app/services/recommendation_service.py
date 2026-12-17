import re
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.agents.memory_agent import memory_agent
from app.models.db_models import User
from app.services.llm_service import llm_service


def _format_human_time(val: Optional[str]) -> str:
    if not val:
        return "Unavailable"
    text = str(val).strip()
    if not text or text.lower() == "unavailable":
        return "Unavailable"
    day_note = ""
    match = re.search(r"\(\s*\+?(\d+)\s*d\s*\)|\+(\d+)\s*d\b", text, re.IGNORECASE)
    if match:
        offset = int(match.group(1) or match.group(2) or 0)
        day_note = " (next day)" if offset == 1 else (f" (+{offset} days)" if offset > 1 else "")
        text = re.sub(r"\(\s*\+?\d+\s*d\s*\)|\+\d+\s*d\b", "", text, flags=re.IGNORECASE).strip()
    hm = re.match(r"^(\d{1,2}):(\d{2})(?::\d{2})?$", text)
    if hm:
        h24, mins = int(hm.group(1)), hm.group(2)
        if 0 <= h24 <= 23:
            period = "PM" if h24 >= 12 else "AM"
            h12 = 12 if h24 % 12 == 0 else h24 % 12
            return f"{h12}:{mins} {period}{day_note}"
    return f"{text}{day_note}"


def _format_transfer_phrase(transfers: Any, mode: Optional[str]) -> str:
    try:
        n = int(transfers)
    except Exception:
        return str(transfers)
    if mode == "flight":
        if n == 0:
            return "nonstop"
        return "1 stop" if n == 1 else f"{n} stops"
    if n == 0:
        return "direct"
    return "1 transfer" if n == 1 else f"{n} transfers"


def _hhmm_to_minutes(val: str) -> int:
    try:
        clean = val.split(" ")[0].split("T")[-1][:5]
        h, m = clean.split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return 720


def _time_window_matches(hhmm: str, preferred_window: str) -> bool:
    if not preferred_window or preferred_window == "any":
        return True
    mins = _hhmm_to_minutes(hhmm)
    if preferred_window == "morning":
        return 5 * 60 <= mins < 12 * 60
    if preferred_window == "afternoon":
        return 12 * 60 <= mins < 17 * 60
    if preferred_window == "evening":
        return 17 * 60 <= mins < 21 * 60
    if preferred_window == "night":
        return mins >= 21 * 60 or mins < 5 * 60
    return True


def parse_instruction_overrides(instruction: Optional[str]) -> dict[str, Any]:
    """Extract explicit current-request intents that must override older inferred preferences."""
    if not instruction or not instruction.strip():
        return {}
    txt = instruction.lower()
    out: dict[str, Any] = {"raw_instruction": instruction.strip(), "overridden_inferred": []}

    if any(k in txt for k in ("comfortable", "comfort", "luxury", "premium", "first class", "business", "relaxing")):
        out["comfort_preference"] = "premium"
        out["override_budget_bias"] = True
        out["overridden_inferred"].append("budget_rail_bias")
    if any(k in txt for k in ("flexible budget", "budget is flexible", "no budget limit", "unlimited budget")):
        out["flexible_budget"] = True
        out["override_budget_bias"] = True
        if "budget_ceiling" not in out["overridden_inferred"]:
            out["overridden_inferred"].append("inferred_budget_ceiling")
    if any(k in txt for k in ("flight", "fly", "plane", "fastest", "quickest")):
        out["preferred_mode"] = "flight"
        out["override_train_bias"] = True
        out["overridden_inferred"].append("prefer_train")
    elif any(k in txt for k in ("bus", "volvo", "coach", "sleeper bus", "ksrtc", "tgsrtc", "apsrtc")):
        out["preferred_mode"] = "bus"
    elif any(k in txt for k in ("train", "rail", "sleeper", "vande bharat", "affordable train")):
        out["preferred_mode"] = "train"
    if any(k in txt for k in ("budget", "cheap", "cheapest", "affordable", "save money")) and not out.get("flexible_budget"):
        out["comfort_preference"] = "budget"
    if any(k in txt for k in ("direct", "non-stop", "nonstop", "no transfer")):
        out["direct_only"] = True
    if any(k in txt for k in ("family", "kids", "children", "parents")):
        out["travel_party_type"] = "family"
    elif any(k in txt for k in ("solo", "alone")):
        out["travel_party_type"] = "solo"
    elif any(k in txt for k in ("friends", "group")):
        out["travel_party_type"] = "friends"
    return out


class RecommendationService:
    """
    Phase 1 & Phase 2 Personalized Multi-Modal Recommendation Engine.
    Combines real retrieved trains/flights, explicit profile preferences,
    current explicit instructions/party size overrides, and recalled Hindsight memories
    through deterministic scoring, without ever fabricating fares or availability.
    """

    def resolve_user_preferences(
        self,
        user: Optional[User],
        overrides: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        profile = user.profile if user else None
        ov = dict(overrides or {})
        inst_ov = parse_instruction_overrides(ov.get("current_instruction"))

        adults = int(ov.get("adults") or 1)
        children = int(ov.get("children") or 0)
        travellers = adults + children

        party_type = (
            inst_ov.get("travel_party_type")
            or ov.get("travel_party_type")
            or (profile.travel_party_type if profile else "friends")
            or "friends"
        ).lower()
        # Current group context adapts solo habits when booking for family/children/group
        if not inst_ov.get("travel_party_type") and not ov.get("travel_party_type"):
            if children > 0 or travellers >= 3:
                party_type = "family"

        pref_airlines = [
            str(a).strip()
            for a in (ov.get("preferred_airlines") or (profile.preferred_airlines if profile else []) or [])
            if str(a).strip()
        ]
        single_airline = (ov.get("preferred_airline") or (profile.preferred_airline if profile else "") or "").strip()
        if single_airline and single_airline not in pref_airlines:
            pref_airlines.append(single_airline)

        return {
            "travel_budget": (
                ov.get("max_budget")
                if ov.get("max_budget") is not None
                else (profile.default_budget_inr if profile and profile.default_budget_inr else 15000.0)
            ),
            "flexible_budget": bool(inst_ov.get("flexible_budget", False)),
            "preferred_mode": (
                inst_ov.get("preferred_mode")
                or ov.get("preferred_mode")
                or (profile.preferred_transportation if profile else "any")
                or "any"
            ).lower(),
            "preferred_departure_time": (
                ov.get("preferred_departure_time")
                or (profile.preferred_departure_time if profile else "any")
                or "any"
            ).lower(),
            "preferred_train_class": (
                ov.get("preferred_train_class")
                or (profile.preferred_train_class if profile else "3A")
                or "3A"
            ).upper(),
            "preferred_flight_cabin": (
                ov.get("cabin_class")
                or (profile.preferred_flight_cabin if profile else "economy")
                or "economy"
            ).lower(),
            "preferred_bus_type": (ov.get("bus_type") or "any").lower(),
            "preferred_airline": single_airline,
            "preferred_airlines": pref_airlines,
            "comfort_preference": (
                inst_ov.get("comfort_preference")
                or ov.get("comfort_preference")
                or (profile.budget_preference if profile else "balanced")
                or "balanced"
            ).lower(),
            "max_duration_hours": (
                ov.get("max_duration_hours")
                if ov.get("max_duration_hours") is not None
                else (profile.max_journey_duration_hours if profile else None)
            ),
            "direct_only": bool(
                inst_ov.get("direct_only")
                if "direct_only" in inst_ov
                else (
                    ov.get("direct_only")
                    if ov.get("direct_only") is not None
                    else (profile.direct_journey_only if profile else False)
                )
            ),
            "travel_party_type": party_type,
            "travellers_count": travellers,
            "current_instruction": inst_ov.get("raw_instruction"),
            "override_budget_bias": bool(inst_ov.get("override_budget_bias", False)),
            "override_train_bias": bool(inst_ov.get("override_train_bias", False)),
            "overridden_inferred": inst_ov.get("overridden_inferred", []),
        }

    def _apply_instruction_resolutions(
        self,
        prefs: dict[str, Any],
        raw_signals: dict[str, Any],
    ) -> dict[str, Any]:
        """Resolve conflicts cleanly so current explicit requests override older inferred preferences."""
        resolved = dict(raw_signals)
        resolved["suppressed_signals"] = []

        if prefs.get("override_budget_bias") or prefs.get("flexible_budget"):
            if resolved.get("budget_conscious") or resolved.get("inferred_budget_ceiling_inr"):
                resolved["suppressed_signals"].append("Older budget constraint overridden by current flexible/comfort request")
            resolved["budget_conscious"] = False
            resolved["inferred_budget_ceiling_inr"] = None
            resolved["prefer_flight"] = True

        if prefs.get("override_train_bias") or prefs.get("preferred_mode") == "flight":
            if resolved.get("prefer_train"):
                resolved["suppressed_signals"].append("Older rail habit overridden by current flight preference")
            resolved["prefer_train"] = False

        if prefs.get("travel_party_type") == "family" and int(prefs.get("travellers_count") or 1) > 1:
            resolved["prefer_direct_journey"] = True
            resolved["avoid_night_travel"] = True

        return resolved

    def score_option(
        self,
        opt: dict[str, Any],
        prefs: dict[str, Any],
        memory_signals: dict[str, Any],
        min_fare: float,
        max_fare: float,
        min_duration: int,
        max_duration: int,
    ) -> dict[str, Any]:
        total_fare = opt.get("total_fare")
        budget_cap = float(prefs.get("travel_budget") or 15000.0)
        flexible_budget = bool(prefs.get("flexible_budget", False))
        dur_mins = int(opt.get("duration_minutes") or 0)
        transfers = int(
            opt.get("transfers")
            if opt.get("transfers") is not None
            else opt.get("stops", 0)
        )
        mode = opt.get("mode", "train")

        # 1. Affordability score (0-100)
        if total_fare is None:
            affordability = 42.0
            within_budget = None
        else:
            fare_val = float(total_fare)
            within_budget = True if flexible_budget else (fare_val <= budget_cap)
            if max_fare > min_fare:
                norm_fare = (fare_val - min_fare) / (max_fare - min_fare)
                affordability = 100.0 - norm_fare * 55.0
            else:
                affordability = 90.0
            if not within_budget:
                over_ratio = min(1.0, (fare_val - budget_cap) / max(1.0, budget_cap))
                affordability = max(8.0, affordability - (25.0 + over_ratio * 25.0))
            inferred_ceiling = memory_signals.get("inferred_budget_ceiling_inr")
            if inferred_ceiling and not flexible_budget:
                if fare_val <= inferred_ceiling:
                    affordability = min(100.0, affordability + 8.0)
                else:
                    affordability = max(8.0, affordability - 16.0)

        # 2. Duration score (0-100)
        if dur_mins <= 0:
            duration_score = 45.0
        else:
            if max_duration > min_duration:
                norm_dur = (dur_mins - min_duration) / (max_duration - min_duration)
                duration_score = 100.0 - norm_dur * 60.0
            else:
                duration_score = 88.0
            max_hrs = prefs.get("max_duration_hours")
            if max_hrs and dur_mins > int(max_hrs) * 60:
                duration_score = max(10.0, duration_score - 28.0)
            # If user explicitly prioritises comfort/premium with flexible budget, speed/time carries higher value
            if prefs.get("comfort_preference") == "premium" and dur_mins <= 180:
                duration_score = min(100.0, duration_score + 8.0)

        # 3. Transfer score (0-100)
        if transfers == 0:
            transfer_score = 100.0
        elif transfers == 1:
            transfer_score = 68.0
        else:
            transfer_score = 35.0
        if prefs.get("direct_only") and transfers > 0:
            transfer_score = max(10.0, transfer_score - 35.0)
        if (memory_signals.get("prefer_direct_journey") or memory_signals.get("avoid_long_transfers")) and transfers > 0:
            transfer_score = max(10.0, transfer_score - (24.0 if transfers >= 2 else 10.0))

        # 4. Convenience score (0-100)
        dep_mins = _hhmm_to_minutes(opt.get("departure_time", "10:00"))
        arr_mins = _hhmm_to_minutes(opt.get("arrival_time", "14:00"))
        convenience = 74.0
        is_night_dep = dep_mins >= 21 * 60 or dep_mins < 5 * 60
        if 6 * 60 <= dep_mins <= 21 * 60:
            convenience += 10.0
        elif is_night_dep:
            convenience -= 14.0
        if memory_signals.get("avoid_night_travel") and is_night_dep:
            convenience -= 18.0
        if 6 * 60 <= arr_mins <= 22 * 60:
            convenience += 6.0
        if transfers == 0:
            convenience += 8.0
        buf = int(opt.get("transfer_buffer_mins") or 0)
        if transfers > 0 and 0 < buf < 45:
            convenience -= 18.0
        if opt.get("is_live"):
            convenience += 4.0
        if mode == "flight" and opt.get("stops", 0) == 0:
            convenience += 6.0
        convenience = max(15.0, min(100.0, convenience))

        # 5. Preference + Hindsight Intelligence Match score (0-100)
        pref_score = 64.0
        pref_mode = prefs.get("preferred_mode", "any")
        if pref_mode in {"train", "flight", "bus"}:
            pref_score += 18.0 if mode == pref_mode else -10.0
        if _time_window_matches(opt.get("departure_time", ""), prefs.get("preferred_departure_time", "any")):
            pref_score += 8.0
        else:
            pref_score -= 6.0

        memory_influences: list[str] = []
        if mode == "train":
            sel_cls = str(opt.get("selected_class") or opt.get("cabin_or_class") or "").upper()
            if sel_cls == prefs.get("preferred_train_class", "3A"):
                pref_score += 8.0
            # Hindsight: budget-conscious train preference when duration is reasonable
            reasonable_dur = (dur_mins == 0) or (dur_mins <= (int(prefs.get("max_duration_hours") or 16) * 60))
            if memory_signals.get("prefer_train") and reasonable_dur:
                boost = 14.0 if memory_signals.get("budget_conscious") else 9.0
                pref_score += boost
                memory_influences.append("Matches retained rail travel affinity")
            if memory_signals.get("reject_long_trains") and dur_mins > 14 * 60:
                pref_score -= 14.0
                memory_influences.append("Penalised for exceeding comfortable train duration")
        elif mode == "bus":
            pref_bt = str(prefs.get("preferred_bus_type") or "any").lower()
            opt_bt = str(opt.get("bus_type_key") or opt.get("cabin_or_class") or "").lower()
            if pref_bt not in {"", "any", "all"} and (pref_bt == opt_bt or pref_bt in opt_bt):
                pref_score += 10.0
            if opt_bt in {"ac_sleeper", "volvo_semisleeper"}:
                pref_score += 4.0
                convenience = min(100.0, convenience + 4.0)
            if memory_signals.get("budget_conscious") and total_fare is not None and float(total_fare) <= 3500:
                pref_score += 8.0
                memory_influences.append("Aligned with value coach & road efficiency")
            if dur_mins > 14 * 60:
                convenience = max(15.0, convenience - 8.0)
        else:
            pref_airs = [a.lower() for a in (prefs.get("preferred_airlines") or [])]
            airline = str(opt.get("airline_name") or opt.get("carrier_name") or "").lower()
            if pref_airs and any(a in airline for a in pref_airs):
                pref_score += 12.0
            if memory_signals.get("prefer_flight") and int(opt.get("stops", 0)) == 0:
                pref_score += 15.0
                memory_influences.append("Boosted for recalled direct-flight comfort preference")
            if memory_signals.get("reject_expensive_flights") and total_fare is not None and float(total_fare) > 6500:
                pref_score -= 14.0
            if memory_signals.get("budget_conscious") and total_fare is not None and float(total_fare) > 3500 and not flexible_budget:
                pref_score -= 10.0

        if memory_signals.get("avoid_night_travel") and is_night_dep:
            pref_score -= 14.0
            memory_influences.append("Penalised for overnight departure (recalled preference)")

        if prefs.get("travel_party_type") == "family":
            if transfers == 0 and not is_night_dep:
                pref_score += 10.0
            elif is_night_dep or transfers >= 2:
                pref_score -= 10.0

        if prefs.get("comfort_preference") == "premium":
            if mode == "flight" and transfers == 0:
                pref_score += 12.0
            elif mode == "train" and str(opt.get("selected_class") or "").upper() in {"1A", "2A", "CC", "EC"}:
                pref_score += 8.0
            elif mode == "bus" and str(opt.get("bus_type_key") or "").lower() in {"ac_sleeper", "volvo_semisleeper"}:
                pref_score += 6.0
        elif prefs.get("comfort_preference") == "budget":
            if mode in {"train", "bus"} and total_fare is not None and float(total_fare) <= 2500:
                pref_score += 8.0

        pref_score = max(12.0, min(100.0, pref_score))

        # Category weighted totals (Hindsight influences weighting emphasis via pref_score & affordability/convenience)
        pref_weight_overall = 0.24 if memory_signals.get("memory_count", 0) > 0 else 0.15
        remaining = 1.0 - pref_weight_overall
        budget_total = (
            affordability * 0.48
            + transfer_score * 0.14
            + duration_score * 0.14
            + pref_score * 0.24
        )
        best_overall_total = (
            affordability * (0.28 * remaining / 0.85)
            + duration_score * (0.25 * remaining / 0.85)
            + convenience * (0.20 * remaining / 0.85)
            + transfer_score * (0.12 * remaining / 0.85)
            + pref_score * pref_weight_overall
        )
        comfort_total = (
            convenience * 0.34
            + transfer_score * 0.24
            + pref_score * 0.27
            + duration_score * 0.15
        )

        return {
            "option": opt,
            "within_budget": within_budget,
            "memory_influences": memory_influences,
            "score_breakdown": {
                "affordability": round(affordability, 1),
                "duration": round(duration_score, 1),
                "convenience": round(convenience, 1),
                "transfers": round(transfer_score, 1),
                "preference_match": round(pref_score, 1),
            },
            "category_scores": {
                "budget": round(budget_total, 1),
                "best_overall": round(best_overall_total, 1),
                "comfort": round(comfort_total, 1),
            },
        }

    def _score_collection(
        self,
        all_options: list[dict[str, Any]],
        prefs: dict[str, Any],
        signals: dict[str, Any],
    ) -> list[dict[str, Any]]:
        fares = [float(o["total_fare"]) for o in all_options if o.get("total_fare") is not None]
        durs = [int(o["duration_minutes"]) for o in all_options if int(o.get("duration_minutes") or 0) > 0]
        min_fare, max_fare = (min(fares), max(fares)) if fares else (0.0, 0.0)
        min_dur, max_dur = (min(durs), max(durs)) if durs else (0, 0)
        return [
            self.score_option(
                opt=o,
                prefs=prefs,
                memory_signals=signals,
                min_fare=min_fare,
                max_fare=max_fare,
                min_duration=min_dur,
                max_duration=max_dur,
            )
            for o in all_options
        ]

    def build_before_after_comparison(
        self,
        all_options: list[dict[str, Any]],
        prefs: dict[str, Any],
        active_signals: dict[str, Any],
        recalled_memories: list[dict[str, Any]],
        mem_ctx: dict[str, Any],
    ) -> dict[str, Any]:
        empty_signals = memory_agent.extract_signals([])
        baseline_scored = self._score_collection(all_options, prefs, empty_signals)
        personalised_scored = self._score_collection(all_options, prefs, active_signals)

        def _summarize(ranked_list: list[dict[str, Any]]) -> dict[str, Any]:
            top3 = []
            for item in ranked_list[:3]:
                o = item["option"]
                top3.append(
                    {
                        "id": o.get("id"),
                        "mode": o.get("mode"),
                        "carrier": o.get("carrier_name") or o.get("train_name") or o.get("airline_name"),
                        "identifier": o.get("identifier") or o.get("train_number") or o.get("flight_number"),
                        "total_fare": o.get("total_fare"),
                        "duration_label": o.get("duration_label"),
                        "departure_time": o.get("departure_time"),
                        "overall_score": item["category_scores"]["best_overall"],
                        "preference_score": item["score_breakdown"]["preference_match"],
                        "memory_influences": item.get("memory_influences", []),
                    }
                )
            best = top3[0] if top3 else None
            return {
                "best_overall": best,
                "ranking_top_3": top3,
            }

        base_ranked = sorted(baseline_scored, key=lambda x: x["category_scores"]["best_overall"], reverse=True)
        pers_ranked = sorted(personalised_scored, key=lambda x: x["category_scores"]["best_overall"], reverse=True)
        base_summary = _summarize(base_ranked)
        pers_summary = _summarize(pers_ranked)

        base_top = base_summary.get("best_overall") or {}
        pers_top = pers_summary.get("best_overall") or {}
        ranking_changed = bool(base_top.get("id") and pers_top.get("id") and base_top.get("id") != pers_top.get("id"))

        if mem_ctx.get("source_mode") == "personalization_disabled":
            explanation = "Personalisation is turned off in privacy settings; showing baseline ranking without Hindsight."
        elif not recalled_memories:
            explanation = "No prior Hindsight memories were recalled for this traveller yet, so baseline and personalised rankings match."
        elif ranking_changed:
            explanation = (
                f"Without Hindsight, {base_top.get('carrier')} ({base_top.get('mode')}, ₹{int(base_top.get('total_fare') or 0):,}) "
                f"ranked #1 generically. With Hindsight recalling {len(recalled_memories)} travel experience(s), "
                f"{pers_top.get('carrier')} ({pers_top.get('mode')}, ₹{int(pers_top.get('total_fare') or 0):,}) "
                f"moved to #1 ({'; '.join(active_signals.get('active_reasons') or ['matched learned behaviour'])})."
            )
        else:
            reasons = "; ".join(active_signals.get("active_reasons") or [])
            explanation = (
                f"With Hindsight active ({len(recalled_memories)} recalled memory/memories), "
                f"{pers_top.get('carrier')} ({pers_top.get('mode')}) remained #1 with preference alignment "
                f"{pers_top.get('preference_score')}% (vs {base_top.get('preference_score')}% baseline)"
                + (f" due to: {reasons}." if reasons else ".")
            )

        return {
            "memories_recalled_count": len(recalled_memories),
            "hindsight_status": mem_ctx.get("source_mode", "demo_memory"),
            "hindsight_error": mem_ctx.get("error"),
            "recalled_memories": recalled_memories[:5],
            "signals_applied": active_signals,
            "ranking_changed": ranking_changed,
            "without_hindsight": base_summary,
            "with_hindsight": pers_summary,
            "explanation": explanation,
        }

    def generate_recommendations(
        self,
        db: Session,
        user: Optional[User],
        origin: str,
        destination: str,
        trains: list[dict[str, Any]],
        flights: list[dict[str, Any]],
        buses: Optional[list[dict[str, Any]]] = None,
        preference_overrides: Optional[dict[str, Any]] = None,
        use_ai_explanations: bool = True,
        use_hindsight: bool = True,
    ) -> dict[str, Any]:
        prefs = self.resolve_user_preferences(user, preference_overrides)

        if user is not None and use_hindsight:
            mem_ctx = memory_agent.recall_for_planning(
                db=db,
                user_id=user.id,
                origin=origin,
                destination=destination,
                respect_personalization=True,
            )
            raw_signals = mem_ctx["signals"]
            recalled_memories = mem_ctx["memories"]
        else:
            mem_ctx = {
                "source_mode": "disabled" if not use_hindsight else "anonymous",
                "live_connected": False,
                "error": None,
                "memories": [],
            }
            raw_signals = memory_agent.extract_signals([])
            recalled_memories = []

        signals = self._apply_instruction_resolutions(prefs, raw_signals)

        all_options = [*trains, *flights, *(buses or [])]
        if not all_options:
            return {
                "preferences_applied": prefs,
                "hindsight_signals": signals,
                "personalisation_comparison": None,
                "recommendations": {},
                "comparison": None,
                "notice": "No bus, train, or flight options matched your search criteria.",
            }

        scored = self._score_collection(all_options, prefs, signals)

        categories_meta = {
            "budget": {
                "label": "Budget Explorer",
                "priority": "Lowest verified fare, budget compatibility, and minimal extra transfer cost.",
            },
            "best_overall": {
                "label": "Best Overall Explorer",
                "priority": "Optimal balance across fare, duration, schedule convenience, transfers, and recalled Hindsight preferences.",
            },
            "comfort": {
                "label": "Comfort Explorer",
                "priority": "Highest schedule convenience, fewest transfers, and strongest comfort alignment.",
            },
        }

        recommendations: dict[str, Any] = {}
        memory_context_str = (
            " | ".join(signals.get("active_reasons") or [])
            if recalled_memories
            else "No historical memories recalled; ranked from current preferences and retrieved availability."
        )

        for cat_key, meta in categories_meta.items():
            ranked = sorted(
                scored,
                key=lambda item: (
                    item["category_scores"][cat_key],
                    item["option"].get("is_live", False),
                ),
                reverse=True,
            )
            top = ranked[0]
            opt = top["option"]
            fare_str = (
                f"₹{int(opt['total_fare']):,}"
                if opt.get("total_fare") is not None
                else "Fare unavailable"
            )
            carrier = opt.get("carrier_name") or opt.get("train_name") or opt.get("airline_name")
            identifier = opt.get("identifier") or opt.get("train_number") or opt.get("flight_number")
            transfers = opt.get("transfers") if opt.get("transfers") is not None else opt.get("stops", 0)

            budget_note = (
                "Flexible budget override active."
                if prefs.get("flexible_budget")
                else (
                    "Fits within your travel budget."
                    if top["within_budget"] is True
                    else "Exceeds your target budget cap."
                    if top["within_budget"] is False
                    else "Budget compatibility unknown (live fare unavailable)."
                )
            )
            dep_readable = _format_human_time(opt.get("departure_time"))
            arr_readable = _format_human_time(opt.get("arrival_time"))
            transfer_readable = _format_transfer_phrase(transfers, opt.get("mode"))
            fallback_expl = (
                f"Selected {carrier} ({opt.get('mode', 'train').title()} {identifier}) for {meta['label']} "
                f"with {fare_str}, {opt.get('duration_label', 'Unavailable')} duration, "
                f"{dep_readable} to {arr_readable} ({transfer_readable}). "
                f"{budget_note} Availability: {opt.get('availability_status')}."
            )
            if top.get("memory_influences"):
                fallback_expl += f" Hindsight note: {'; '.join(top['memory_influences'])}."

            explanation = fallback_expl
            if use_ai_explanations:
                explanation, _ = llm_service.generate_text(
                    system_prompt=(
                        "You are TripMind's travel advisor. Explain in 2 concise sentences why this option "
                        "fits the category using ONLY the exact numbers, statuses, and Hindsight notes given. Never invent missing fares or availability."
                    ),
                    user_prompt=fallback_expl + f" Personalisation context: {memory_context_str}",
                    fallback_text=fallback_expl,
                    temperature=0.2,
                )

            recommendations[cat_key] = {
                "category": cat_key,
                "label": meta["label"],
                "priority": meta["priority"],
                "total_score": top["category_scores"][cat_key],
                "score_breakdown": top["score_breakdown"],
                "within_budget": top["within_budget"],
                "memory_influences": top.get("memory_influences", []),
                "explanation": explanation,
                "option": opt,
                "runner_up": ranked[1]["option"] if len(ranked) > 1 else None,
            }

        # Unified Train vs Flight comparison
        best_train = next(
            (
                item
                for item in sorted(
                    [s for s in scored if s["option"].get("mode") == "train"],
                    key=lambda x: x["category_scores"]["best_overall"],
                    reverse=True,
                )
            ),
            None,
        )
        best_flight = next(
            (
                item
                for item in sorted(
                    [s for s in scored if s["option"].get("mode") == "flight"],
                    key=lambda x: x["category_scores"]["best_overall"],
                    reverse=True,
                )
            ),
            None,
        )
        best_bus = next(
            (
                item
                for item in sorted(
                    [s for s in scored if s["option"].get("mode") == "bus"],
                    key=lambda x: x["category_scores"]["best_overall"],
                    reverse=True,
                )
            ),
            None,
        )

        def _fmt_side(scored_item: Optional[dict[str, Any]]) -> dict[str, Any]:
            if not scored_item:
                return {
                    "available": False,
                    "carrier": "No option retrieved",
                    "total_fare": "Unavailable",
                    "duration": "Unavailable",
                    "departure": "Unavailable",
                    "arrival": "Unavailable",
                    "transfers": "Unavailable",
                    "availability": "No matching options",
                    "convenience_score": "Unavailable",
                    "is_live": False,
                    "is_bookable": False,
                }
            o = scored_item["option"]
            return {
                "available": True,
                "option": o,
                "carrier": f"{o.get('carrier_name') or o.get('train_name') or o.get('airline_name')} ({o.get('identifier') or o.get('train_number') or o.get('flight_number')})",
                "total_fare": (
                    f"₹{int(o['total_fare']):,}"
                    if o.get("total_fare") is not None
                    else "Unavailable"
                ),
                "raw_fare": o.get("total_fare"),
                "duration": o.get("duration_label") or "Unavailable",
                "departure": o.get("departure_time") or "Unavailable",
                "arrival": o.get("arrival_time") or "Unavailable",
                "transfers": o.get("transfers") if o.get("transfers") is not None else o.get("stops", 0),
                "availability": o.get("availability_status") or "Live availability unavailable",
                "convenience_score": scored_item["score_breakdown"]["convenience"],
                "overall_score": scored_item["category_scores"]["best_overall"],
                "is_live": bool(o.get("is_live", False)),
                "is_bookable": bool(o.get("is_bookable", False)),
            }

        comparison = {
            "train": _fmt_side(best_train),
            "flight": _fmt_side(best_flight),
            "bus": _fmt_side(best_bus),
        }

        personalisation_comparison = (
            self.build_before_after_comparison(
                all_options=all_options,
                prefs=prefs,
                active_signals=signals,
                recalled_memories=recalled_memories,
                mem_ctx=mem_ctx,
            )
            if user is not None
            else None
        )

        return {
            "preferences_applied": prefs,
            "hindsight_signals": signals,
            "hindsight_status": mem_ctx.get("source_mode"),
            "hindsight_error": mem_ctx.get("error"),
            "recalled_memories_count": len(recalled_memories),
            "recalled_memories": recalled_memories[:5],
            "personalisation_comparison": personalisation_comparison,
            "recommendations": recommendations,
            "comparison": comparison,
            "scored_options": [
                {
                    "id": s["option"]["id"],
                    "mode": s["option"]["mode"],
                    "score_breakdown": s["score_breakdown"],
                    "category_scores": s["category_scores"],
                    "within_budget": s["within_budget"],
                    "memory_influences": s.get("memory_influences", []),
                }
                for s in scored
            ],
        }


recommendation_service = RecommendationService()
