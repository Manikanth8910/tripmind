import logging
from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.services.bus_service import search_buses
from app.services.flight_service import search_flights
from app.services.persistence_service import persistence_service
from app.services.railway_service import search_railways

logger = logging.getLogger(__name__)


class TravelSearchService:
    """Unified combined Railway + Flight search orchestration with TTL-aware DB caching."""

    def search_combined(
        self,
        db: Session,
        user_id: Optional[int],
        origin: str,
        destination: str,
        departure_date: str,
        return_date: Optional[str] = None,
        adults: int = 1,
        children: int = 0,
        preferred_class: str = "3A",
        cabin_class: str = "economy",
        bus_type: str = "any",
        max_budget: Optional[float] = None,
        preferred_departure_time: str = "any",
        preferred_airlines: Optional[list[str]] = None,
        max_connections: Optional[int] = None,
        journey_type: str = "all",
        modes: Optional[list[str]] = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        active_modes = [m.lower() for m in (modes or ["train", "flight", "bus"]) if m.lower() in {"train", "flight", "bus"}]
        if not active_modes:
            active_modes = ["train", "flight", "bus"]

        total_passengers = adults + children
        pref_fingerprint = {
            "preferred_class": preferred_class.upper(),
            "cabin_class": cabin_class.lower(),
            "bus_type": bus_type.lower(),
            "max_budget": max_budget,
            "preferred_departure_time": preferred_departure_time,
            "preferred_airlines": sorted([a.strip().lower() for a in (preferred_airlines or []) if a.strip()]),
            "max_connections": max_connections,
            "journey_type": journey_type,
            "modes": sorted(active_modes),
        }

        if not force_refresh and user_id is not None:
            cached = persistence_service.find_fresh_cached_search(
                db=db,
                user_id=user_id,
                search_type="combined",
                origin=origin,
                destination=destination,
                departure_date=departure_date,
                return_date=return_date,
                passenger_count=total_passengers,
                preferences=pref_fingerprint,
            )
            if cached is not None:
                serialized_opts = [
                    persistence_service.serialize_option(opt)
                    for opt in cached.transport_options
                ]
                trains = [o for o in serialized_opts if o["mode"] == "train"]
                flights = [o for o in serialized_opts if o["mode"] == "flight"]
                buses = [o for o in serialized_opts if o["mode"] == "bus"]
                ds = cached.data_sources or {}
                return {
                    "search_id": cached.id,
                    "cached": True,
                    "origin": cached.origin,
                    "destination": cached.destination,
                    "departure_date": cached.departure_date,
                    "return_date": cached.return_date,
                    "adults": cached.adults,
                    "children": cached.children,
                    "passenger_count": cached.passenger_count,
                    "trains": trains,
                    "flights": flights,
                    "buses": buses,
                    "rail_meta": ds.get("rail_meta", {}),
                    "flight_meta": ds.get("flight_meta", {}),
                    "bus_meta": ds.get("bus_meta", {}),
                    "is_live": cached.is_live,
                    "last_updated": ds.get("last_updated") or (
                        cached.created_at.isoformat() if cached.created_at else None
                    ),
                    "expires_at": cached.expires_at.isoformat() if cached.expires_at else None,
                }

        trains: list[dict[str, Any]] = []
        flights: list[dict[str, Any]] = []
        buses: list[dict[str, Any]] = []
        rail_meta: dict[str, Any] = {"included": False}
        flight_meta: dict[str, Any] = {"included": False}
        bus_meta: dict[str, Any] = {"included": False}

        if "train" in active_modes:
            max_tx = max_connections if journey_type != "direct" else 0
            rail_res = search_railways(
                source=origin,
                destination=destination,
                travel_date=departure_date,
                travellers=total_passengers,
                preferred_class=preferred_class,
                max_transfers=max_tx,
                max_budget=max_budget,
                preferred_departure_time=preferred_departure_time,
                journey_type=journey_type,
            )
            trains = rail_res["journeys"]
            rail_meta = {
                "included": True,
                "data_source": rail_res["data_source"],
                "verification_status": rail_res["verification_status"],
                "is_live": rail_res["is_live"],
                "last_updated": rail_res["last_updated"],
                "provider_error": rail_res.get("provider_error"),
                "direct_rail_available": rail_res.get("direct_rail_available", True),
                "rail_connectivity_note": rail_res.get("rail_connectivity_note", ""),
                "nearest_railhead": rail_res.get("nearest_railhead"),
                "notice": rail_res["notice"],
                "count": len(trains),
            }

        if "flight" in active_modes:
            flight_res = search_flights(
                origin=origin,
                destination=destination,
                departure_date=departure_date,
                return_date=return_date,
                adults=adults,
                children=children,
                cabin_class=cabin_class,
                max_budget=max_budget,
                preferred_departure_time=preferred_departure_time,
                preferred_airlines=preferred_airlines,
                max_connections=0 if journey_type == "direct" else max_connections,
            )
            flights = flight_res["flights"]
            flight_meta = {
                "included": True,
                "origin_airport": flight_res["origin_airport"],
                "destination_airport": flight_res["destination_airport"],
                "data_source": flight_res["data_source"],
                "verification_status": flight_res["verification_status"],
                "is_live": flight_res["is_live"],
                "last_updated": flight_res["last_updated"],
                "provider_error": flight_res.get("provider_error"),
                "notice": flight_res["notice"],
                "count": len(flights),
            }

        if "bus" in active_modes:
            bus_res = search_buses(
                source=origin,
                destination=destination,
                travel_date=departure_date,
                travellers=total_passengers,
                bus_type=bus_type,
                max_budget=max_budget,
                preferred_departure_time=preferred_departure_time,
                journey_type="direct" if max_connections == 0 else journey_type,
            )
            buses = bus_res["buses"]
            bus_meta = {
                "included": True,
                "data_source": bus_res["data_source"],
                "verification_status": bus_res["verification_status"],
                "is_live": bus_res["is_live"],
                "last_updated": bus_res["last_updated"],
                "provider_error": bus_res.get("provider_error"),
                "connectivity_note": bus_res.get("connectivity_note", ""),
                "notice": bus_res["notice"],
                "count": len(buses),
            }

        now_iso = datetime.now(timezone.utc).isoformat()
        combined_live = bool(rail_meta.get("is_live") or flight_meta.get("is_live") or bus_meta.get("is_live"))
        data_sources = {
            "rail_meta": rail_meta,
            "flight_meta": flight_meta,
            "bus_meta": bus_meta,
            "last_updated": now_iso,
        }

        persisted_search = persistence_service.save_travel_search(
            db=db,
            user_id=user_id,
            search_type="combined",
            origin=origin,
            destination=destination,
            departure_date=departure_date,
            return_date=return_date,
            adults=adults,
            children=children,
            preferences=pref_fingerprint,
            options_payloads=[*trains, *flights, *buses],
            data_sources=data_sources,
            is_live=combined_live,
        )

        # Attach persisted DB option IDs back onto normalized results
        serialized_opts = [
            persistence_service.serialize_option(opt)
            for opt in persisted_search.transport_options
        ]
        persisted_trains = [o for o in serialized_opts if o["mode"] == "train"]
        persisted_flights = [o for o in serialized_opts if o["mode"] == "flight"]
        persisted_buses = [o for o in serialized_opts if o["mode"] == "bus"]

        return {
            "search_id": persisted_search.id,
            "cached": False,
            "origin": persisted_search.origin,
            "destination": persisted_search.destination,
            "departure_date": persisted_search.departure_date,
            "return_date": persisted_search.return_date,
            "adults": persisted_search.adults,
            "children": persisted_search.children,
            "passenger_count": persisted_search.passenger_count,
            "trains": persisted_trains,
            "flights": persisted_flights,
            "buses": persisted_buses,
            "rail_meta": rail_meta,
            "flight_meta": flight_meta,
            "bus_meta": bus_meta,
            "is_live": combined_live,
            "last_updated": now_iso,
            "expires_at": (
                persisted_search.expires_at.isoformat()
                if persisted_search.expires_at
                else None
            ),
        }


travel_search_service = TravelSearchService()
