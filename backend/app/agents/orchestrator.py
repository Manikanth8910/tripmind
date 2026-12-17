from datetime import datetime, timedelta
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.agents.accommodation_agent import accommodation_agent
from app.agents.budget_agent import budget_agent
from app.agents.destination_agent import destination_agent
from app.agents.disruption_agent import disruption_agent
from app.agents.impact_agent import impact_agent
from app.agents.itinerary_agent import itinerary_agent
from app.agents.memory_agent import memory_agent
from app.agents.railway_agent import railway_agent
from app.agents.reality_checker import reality_checker
from app.agents.recovery_agent import recovery_agent
from app.services.itinerary_coverage_service import itinerary_coverage_service
from app.services.llm_service import llm_service
from app.services.multi_destination_service import multi_destination_service


class TripMindOrchestrator:
    """
    Central AI Orchestrator coordinating specialized agents and deterministic validation engines.
    """

    def plan_trip(
        self,
        db: Session,
        user_id: int,
        origin: str,
        destination: str,
        start_date: str,
        days: int,
        travellers_count: int,
        budget_per_person: float,
        total_budget: Optional[float],
        transportation_preference: str,
        accommodation_preference: str,
        interests: list[str],
        travel_pace: str,
        selected_tier: str = "balanced",
        use_hindsight: bool = True,
        selected_transport_option: Optional[dict[str, Any]] = None,
        selected_accommodation_option: Optional[dict[str, Any]] = None,
        destinations: Optional[list[dict[str, Any]]] = None,
        return_to_origin: bool = True,
        included_spots: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        computed_total_budget = round(
            total_budget if total_budget is not None else budget_per_person * travellers_count, 2
        )
        effective_stops = [
            s for s in (destinations or []) if str(s.get("destination") or "").strip()
        ]
        recall_dest_label = (
            ", ".join(s["destination"] for s in effective_stops)
            if effective_stops
            else destination
        )

        # 1. Hindsight Memory Agent: RECALL relevant memories before planning
        if use_hindsight:
            memory_ctx = memory_agent.recall_for_planning(
                db=db, user_id=user_id, origin=origin, destination=recall_dest_label
            )
        else:
            memory_ctx = {
                "source_mode": "disabled",
                "memories": [],
                "signals": memory_agent.extract_signals([]),
            }

        signals = memory_ctx["signals"]
        recalled_memories = memory_ctx["memories"]

        if len(effective_stops) >= 2:
            multi_plan = multi_destination_service.plan_multi_destination_trip(
                db=db,
                origin=origin,
                stops=effective_stops,
                return_to_origin=return_to_origin,
                start_date=start_date,
                travellers_count=travellers_count,
                budget_per_person=budget_per_person,
                total_budget=computed_total_budget,
                transportation_preference=transportation_preference,
                accommodation_preference=accommodation_preference,
                interests=interests,
                travel_pace=travel_pace,
                selected_tier=selected_tier,
                memory_signals=signals,
                recalled_memories=recalled_memories,
                selected_transport_option=selected_transport_option,
            )
            try:
                dt = datetime.strptime(start_date, "%Y-%m-%d")
                end_date = (dt + timedelta(days=max(0, multi_plan["days"] - 1))).strftime("%Y-%m-%d")
            except Exception:
                end_date = start_date
            active_v = multi_plan["plan_variants"].get(selected_tier, multi_plan["plan_variants"]["balanced"])
            mem_inf = self._explain_memory_influence(
                recalled_memories=recalled_memories,
                signals=signals,
                active_plan=active_v,
            )
            circuit_desc = " → ".join(s["destination"] for s in multi_plan["stops_plan"])
            fallback_summary = (
                f"{active_v['label']} for {travellers_count} travellers across {circuit_desc} "
                f"({multi_plan['days']} days, {multi_plan['route_summary']['total_distance_km']} km total route) "
                f"at ₹{int(multi_plan['budget_breakdown']['total_estimated']):,} total estimated spend."
            )
            reasoning_summary, llm_mode = llm_service.generate_text(
                system_prompt="You are TripMind's Lead Travel Architect. Summarize this multi-destination circuit in 2 concise sentences.",
                user_prompt=fallback_summary,
                fallback_text=fallback_summary,
            )
            multi_plan["end_date"] = end_date
            multi_plan["memory_influence"] = mem_inf
            multi_plan["hindsight_mode"] = memory_ctx["source_mode"]
            multi_plan["llm_mode"] = llm_mode
            multi_plan["reasoning_summary"] = reasoning_summary
            return multi_plan

        if len(effective_stops) == 1:
            destination = str(effective_stops[0]["destination"]).strip()
            days = max(1, int(effective_stops[0].get("days") or days))

        # 2. Destination Agent (Full multi-source research + review & ranking pipeline)
        dest_data = destination_agent.resolve_destination(
            db=db,
            destination_name=destination,
            interests=interests,
            memory_signals=signals,
            budget_per_person=budget_per_person,
            days=days,
            travellers_count=travellers_count,
            travel_date=start_date,
        )

        # Boost explicitly included nearby tourist spots selected during route planning
        if included_spots:
            inc_set = {s.strip().lower() for s in included_spots if s and s.strip()}
            spots_list = list(dest_data.get("spots_ranked") or [])
            for sp in spots_list:
                if str(sp.get("name") or "").strip().lower() in inc_set:
                    sp["importance_tier"] = "must_visit"
                    sp["composite_rank_score"] = float(sp.get("composite_rank_score") or 75.0) + 60.0
                    sp["user_included"] = True
            spots_list.sort(
                key=lambda sp: (
                    0 if sp.get("user_included") else 1,
                    -float(sp.get("composite_rank_score") or 0.0),
                )
            )
            dest_data["spots_ranked"] = spots_list
            for cl in dest_data.get("geo_clusters") or []:
                for item in cl.get("items") or []:
                    if str(item.get("name") or "").strip().lower() in inc_set:
                        item["importance_tier"] = "must_visit"
                        item["composite_rank_score"] = float(item.get("composite_rank_score") or 75.0) + 60.0
                        item["user_included"] = True

        # 3. Railway Agent
        rail_class = {"budget": "SL", "balanced": "3A", "comfort": "2A"}.get(selected_tier, "3A")
        rail_data = railway_agent.recommend(
            origin=origin,
            destination=destination,
            travel_date=start_date,
            travellers=travellers_count,
            preferred_class=rail_class,
            memory_signals=signals,
        )

        # 4. Accommodation Agent
        stay_data = accommodation_agent.select_options(
            destination_data=dest_data,
            days=days,
            travellers=travellers_count,
            preference=accommodation_preference,
            memory_signals=signals,
        )

        # 5. Generate 3 tiers: Budget Explorer, Balanced Explorer, Comfort Explorer
        plan_variants: dict[str, Any] = {}
        tier_configs = {
            "budget": {"label": "Budget Explorer", "rail_idx": -1, "pace": travel_pace},
            "balanced": {"label": "Balanced Explorer", "rail_idx": 0, "pace": travel_pace},
            "comfort": {"label": "Comfort Explorer", "rail_idx": 0, "pace": "relaxed" if travel_pace == "relaxed" else "moderate"},
        }

        rail_alts = rail_data.get("alternatives") or []
        for tier_key, cfg in tier_configs.items():
            if selected_transport_option and (
                tier_key == selected_tier
                or selected_transport_option.get("mode") in {"flight", "bus"}
            ):
                rail_for_tier = {
                    **selected_transport_option,
                    "train_name": selected_transport_option.get("train_name")
                    or selected_transport_option.get("carrier_name")
                    or selected_transport_option.get("airline_name"),
                    "train_number": selected_transport_option.get("train_number")
                    or selected_transport_option.get("flight_number")
                    or selected_transport_option.get("identifier"),
                    "total_fare": selected_transport_option.get("total_fare") or 0.0,
                }
            elif tier_key == "budget" and rail_alts:
                # Pick lowest fare rail for Budget Explorer unless transfer aversion strongly overrides
                rail_for_tier = min(rail_alts, key=lambda r: r["fare_per_person"] or 10**9)
            else:
                rail_for_tier = rail_data.get("recommended")

            if selected_accommodation_option and (tier_key == selected_tier or selected_accommodation_option.get("tier") == tier_key):
                stay_for_tier = selected_accommodation_option
            elif tier_key == "balanced" and stay_data.get("recommended"):
                stay_for_tier = stay_data["recommended"]
            else:
                stay_for_tier = stay_data["by_tier"].get(tier_key) or stay_data.get("recommended")

            tier_items = itinerary_agent.generate_day_wise(
                destination_data=dest_data,
                days=days,
                travel_pace=cfg["pace"],
                tier=tier_key,
                stay_option=stay_for_tier,
                memory_signals=signals,
                selected_transport_option=rail_for_tier,
                origin=origin,
                travellers_count=travellers_count,
            )

            tier_budget = budget_agent.calculate_plan_budget(
                tier=tier_key,
                days=days,
                travellers=travellers_count,
                total_budget=computed_total_budget,
                rail_option=rail_for_tier,
                stay_option=stay_for_tier,
                itinerary_items=tier_items,
                memory_signals=signals,
            )

            tier_reality = reality_checker.validate(
                itinerary_items=tier_items,
                total_budget=computed_total_budget,
                estimated_total_cost=tier_budget["total_estimated"],
                travel_pace=cfg["pace"],
                rail_option=rail_for_tier,
            )

            plan_variants[tier_key] = {
                "tier": tier_key,
                "label": cfg["label"],
                "recommended_transport": rail_for_tier,
                "recommended_accommodation": stay_for_tier,
                "budget_breakdown": tier_budget,
                "reality_check": tier_reality,
                "itinerary_items": tier_items,
            }

        active_plan = plan_variants.get(selected_tier, plan_variants["balanced"])

        # Coverage audit (Stage 5 & Stage 7): track included vs excluded attractions with transparent reasons
        coverage_report = itinerary_coverage_service.evaluate_coverage(
            research_payload=dest_data,
            itinerary_items=active_plan["itinerary_items"],
            days=days,
            budget_per_person=budget_per_person,
            travel_date=start_date,
            memory_signals=signals,
        )
        destination_research_summary = {
            "destination_name": dest_data.get("destination_name") or dest_data.get("name"),
            "state": dest_data.get("state"),
            "country": dest_data.get("country"),
            "overview": dest_data.get("overview", ""),
            "latitude": dest_data.get("latitude"),
            "longitude": dest_data.get("longitude"),
            "nearest_railway_station": dest_data.get("nearest_railway_station"),
            "station_code": dest_data.get("station_code"),
            "best_time_to_visit": dest_data.get("best_time_to_visit"),
            "retrieved_at": dest_data.get("retrieved_at"),
            "cache_hit": dest_data.get("cache_hit", False),
            "provider_status": dest_data.get("provider_status", []),
            "identification_sources": dest_data.get("identification_sources", []),
            "nearby_circuits": dest_data.get("nearby_circuits", []),
            "local_transportation": dest_data.get("local_transportation", []),
            "weather_summary": dest_data.get("weather_summary", {}),
            "attractions_ranked": dest_data.get("attractions_ranked", []),
            "unverified_rejected": dest_data.get("unverified_rejected", []),
        }

        # Build explicit reasoning summary & memory influence explanations
        memory_influence = self._explain_memory_influence(
            recalled_memories=recalled_memories,
            signals=signals,
            active_plan=active_plan,
        )

        fallback_summary = self._build_fallback_reasoning(
            origin=origin,
            destination=destination,
            days=days,
            travellers=travellers_count,
            active_plan=active_plan,
            memory_influence=memory_influence,
        )
        reasoning_summary, llm_mode = llm_service.generate_text(
            system_prompt="You are TripMind's Lead Travel Architect. Summarize why this itinerary and budget allocation work well in 2 concise sentences.",
            user_prompt=f"Origin: {origin}, Destination: {destination}, Days: {days}, Plan: {active_plan['label']}, Stay: {(active_plan['recommended_accommodation'] or {}).get('name')}, Memory influences: {memory_influence}",
            fallback_text=fallback_summary,
        )

        try:
            dt = datetime.strptime(start_date, "%Y-%m-%d")
            end_date = (dt + timedelta(days=max(0, days - 1))).strftime("%Y-%m-%d")
        except Exception:
            end_date = start_date

        return {
            "title": f"{origin.title()} to {destination.title()} ({days}D)",
            "end_date": end_date,
            "total_budget": computed_total_budget,
            "selected_tier": selected_tier,
            "plan_variants": plan_variants,
            "recommended_transport": active_plan["recommended_transport"],
            "recommended_accommodation": active_plan["recommended_accommodation"],
            "budget_breakdown": active_plan["budget_breakdown"],
            "reality_check": active_plan["reality_check"],
            "itinerary_items": active_plan["itinerary_items"],
            "memory_influence": memory_influence,
            "hindsight_mode": memory_ctx["source_mode"],
            "llm_mode": llm_mode,
            "reasoning_summary": reasoning_summary,
            "destination_research": destination_research_summary,
            "coverage_report": coverage_report,
            "destination_meta": {
                "name": dest_data["name"],
                "latitude": dest_data["latitude"],
                "longitude": dest_data["longitude"],
                "restaurants": dest_data["restaurants"],
                "local_experiences": dest_data["local_experiences"],
            },
        }

    def run_disruption_recovery(
        self,
        db: Session,
        trip: Any,
        itinerary_items: list[Any],
        disruption: Any,
    ) -> dict[str, Any]:
        # Step 1: Detect & classify
        classification = disruption_agent.classify(
            disruption_type=disruption.disruption_type,
            title=disruption.title,
            description=disruption.description,
            delay_minutes=disruption.delay_minutes,
            extra_cost_estimate=disruption.extra_cost_estimate,
            affected_day=disruption.affected_day,
        )
        # Step 2: Impact Analysis
        impact = impact_agent.analyze(
            trip=trip, itinerary_items=itinerary_items, disruption=disruption
        )
        # Step 3: Recall Hindsight memory
        mem_ctx = memory_agent.recall_for_recovery(
            db=db,
            user_id=trip.user_id,
            disruption_type=disruption.disruption_type,
            description=disruption.description,
            trip_id=trip.id,
        )
        # Step 4 & 5: Generate & compare recovery strategies
        plans = recovery_agent.generate_plans(
            trip=trip,
            disruption=disruption,
            impact=impact,
            memory_signals=mem_ctx["signals"],
            recalled_memories=mem_ctx["memories"],
        )
        return {
            "classification": classification,
            "impact_analysis": impact,
            "recalled_memories": mem_ctx["memories"],
            "memory_mode": mem_ctx["source_mode"],
            "recovery_plans": plans,
        }

    def _explain_memory_influence(
        self,
        recalled_memories: list[dict[str, Any]],
        signals: dict[str, Any],
        active_plan: dict[str, Any],
    ) -> list[dict[str, Any]]:
        influences: list[dict[str, Any]] = []
        if not recalled_memories:
            return influences

        stay = active_plan.get("recommended_accommodation") or {}
        rail = active_plan.get("recommended_transport") or {}

        if signals.get("prefer_nature"):
            influences.append(
                {
                    "dimension": "Activities & Sightseeing",
                    "change": "Prioritized nature reserves, botanical gardens, and hidden forest walks at the top of Days 1–3.",
                    "memory_source": next(
                        (m["text"] for m in recalled_memories if "nature" in m["text"].lower()),
                        recalled_memories[0]["text"],
                    ),
                }
            )
        if signals.get("avoid_long_transfers"):
            influences.append(
                {
                    "dimension": "Railway Routing",
                    "change": f"Selected {rail.get('train_name', 'single-transfer corridor')} ({rail.get('transfers', 1)} transfer) and filtered out 2-transfer tight connections.",
                    "memory_source": next(
                        (m["text"] for m in recalled_memories if "transfer" in m["text"].lower()),
                        recalled_memories[0]["text"],
                    ),
                }
            )
        if signals.get("prefer_close_to_attractions") or signals.get("local_transport_overspend"):
            influences.append(
                {
                    "dimension": "Accommodation & Local Transit Budget",
                    "change": f"Selected {stay.get('name', 'central stay')} ({stay.get('distance_to_attractions_km', 0.7)} km from attractions) and added +35% local transport buffer.",
                    "memory_source": next(
                        (
                            m["text"]
                            for m in recalled_memories
                            if "attraction" in m["text"].lower() or "local transport" in m["text"].lower()
                        ),
                        recalled_memories[0]["text"],
                    ),
                }
            )
        if not influences:
            influences.append(
                {
                    "dimension": "Personalization",
                    "change": "Calibrated itinerary pacing and activity mix from recalled traveller experiences.",
                    "memory_source": recalled_memories[0]["text"],
                }
            )
        return influences

    def _build_fallback_reasoning(
        self,
        origin: str,
        destination: str,
        days: int,
        travellers: int,
        active_plan: dict[str, Any],
        memory_influence: list[dict[str, Any]],
    ) -> str:
        stay_name = (active_plan.get("recommended_accommodation") or {}).get("name", "central stay")
        rail_name = (active_plan.get("recommended_transport") or {}).get("train_name", "express rail")
        est = int((active_plan.get("budget_breakdown") or {}).get("total_estimated", 0))
        traveller_word = "traveller" if travellers == 1 else "travellers"
        adj_word = "adjustment" if len(memory_influence) == 1 else "adjustments"
        mem_note = (
            f" Personalized using {len(memory_influence)} Hindsight memory {adj_word}."
            if memory_influence
            else " Generated with baseline traveller profile (no prior Hindsight memories)."
        )
        return (
            f"{active_plan['label']} for {travellers} {traveller_word} from {origin} to {destination} ({days} days): "
            f"pairs {rail_name} with {stay_name} at ₹{est:,} total estimated spend.{mem_note}"
        )


orchestrator = TripMindOrchestrator()
