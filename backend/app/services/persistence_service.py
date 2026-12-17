import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.db_models import SelectedJourney, TransportOption, TravelSearch

logger = logging.getLogger(__name__)
settings = get_settings()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class PersistenceService:
    """Module 4: Durable database persistence for travel searches, transport options, and selected journeys."""

    def serialize_option(self, opt: TransportOption) -> dict[str, Any]:
        raw = dict(opt.raw_payload or {})
        now = _utcnow()
        expires = _ensure_aware(opt.expires_at)
        is_expired = bool(expires and expires <= now)
        return {
            "id": raw.get("external_id") or f"{opt.mode}-{opt.id}",
            "db_option_id": opt.id,
            "search_id": opt.search_id,
            "mode": opt.mode,
            "provider": opt.provider,
            "identifier": opt.identifier,
            "carrier_name": opt.carrier_name,
            "origin_code": opt.origin_code,
            "origin_name": opt.origin_name,
            "destination_code": opt.destination_code,
            "destination_name": opt.destination_name,
            "departure_time": opt.departure_time,
            "arrival_time": opt.arrival_time,
            "duration_minutes": opt.duration_minutes,
            "duration_label": opt.duration_label,
            "transfers": opt.transfers,
            "stops": opt.transfers,
            "layover_duration": opt.layover_duration,
            "running_days": opt.running_days or [],
            "available_classes": opt.available_classes or [],
            "cabin_or_class": opt.cabin_or_class,
            "fare_per_person": opt.fare_per_person,
            "total_fare": opt.total_fare,
            "currency": opt.currency,
            "availability_status": (
                "Expired availability — refresh search"
                if is_expired
                else opt.availability_status
            ),
            "is_live": opt.is_live,
            "is_bookable": bool(opt.is_bookable and not is_expired),
            "is_expired": is_expired,
            "provider_reference": opt.provider_reference,
            "booking_url": opt.booking_url,
            "last_updated": (
                _ensure_aware(opt.last_updated).isoformat()
                if opt.last_updated
                else None
            ),
            "expires_at": expires.isoformat() if expires else None,
            **{
                k: v
                for k, v in raw.items()
                if k
                not in {
                    "external_id",
                    "db_option_id",
                    "search_id",
                }
            },
        }

    def serialize_search(self, search: TravelSearch) -> dict[str, Any]:
        now = _utcnow()
        expires = _ensure_aware(search.expires_at)
        return {
            "id": search.id,
            "user_id": search.user_id,
            "search_type": search.search_type,
            "origin": search.origin,
            "destination": search.destination,
            "departure_date": search.departure_date,
            "return_date": search.return_date,
            "adults": search.adults,
            "children": search.children,
            "passenger_count": search.passenger_count,
            "search_preferences": search.search_preferences or {},
            "data_sources": search.data_sources or {},
            "is_live": search.is_live,
            "is_expired": bool(expires and expires <= now),
            "expires_at": expires.isoformat() if expires else None,
            "created_at": (
                _ensure_aware(search.created_at).isoformat()
                if search.created_at
                else None
            ),
        }

    def serialize_selected_journey(self, sj: SelectedJourney) -> dict[str, Any]:
        return {
            "id": sj.id,
            "user_id": sj.user_id,
            "search_id": sj.search_id,
            "transport_option_id": sj.transport_option_id,
            "trip_id": sj.trip_id,
            "mode": sj.mode,
            "recommendation_category": sj.recommendation_category,
            "selected_fare": sj.selected_fare,
            "currency": sj.currency,
            "option_snapshot": sj.option_snapshot or {},
            "recommendation_meta": sj.recommendation_meta or {},
            "selected_at": (
                _ensure_aware(sj.selected_at).isoformat() if sj.selected_at else None
            ),
        }

    def find_fresh_cached_search(
        self,
        db: Session,
        user_id: Optional[int],
        search_type: str,
        origin: str,
        destination: str,
        departure_date: str,
        return_date: Optional[str],
        passenger_count: int,
        preferences: dict[str, Any],
    ) -> Optional[TravelSearch]:
        now = _utcnow()
        candidates = (
            db.query(TravelSearch)
            .filter(
                TravelSearch.user_id == user_id,
                TravelSearch.search_type == search_type,
                TravelSearch.departure_date == departure_date,
                TravelSearch.passenger_count == passenger_count,
                TravelSearch.expires_at > now,
            )
            .order_by(TravelSearch.created_at.desc())
            .limit(8)
            .all()
        )
        o_norm = origin.strip().lower()
        d_norm = destination.strip().lower()
        for c in candidates:
            if (
                c.origin.strip().lower() == o_norm
                and c.destination.strip().lower() == d_norm
                and (c.return_date or None) == (return_date or None)
                and (c.search_preferences or {}) == (preferences or {})
            ):
                # Bypass legacy unverified train caches created before verified multi-leg rail routing
                has_stale_train = any(
                    opt.mode == "train" and not (opt.raw_payload or {}).get("corridor_verified")
                    for opt in (c.transport_options or [])
                )
                if has_stale_train:
                    continue
                return c
        return None

    def save_travel_search(
        self,
        db: Session,
        user_id: Optional[int],
        search_type: str,
        origin: str,
        destination: str,
        departure_date: str,
        return_date: Optional[str],
        adults: int,
        children: int,
        preferences: dict[str, Any],
        options_payloads: list[dict[str, Any]],
        data_sources: dict[str, Any],
        is_live: bool,
        ttl_seconds: Optional[int] = None,
    ) -> TravelSearch:
        now = _utcnow()
        ttl = ttl_seconds if ttl_seconds is not None else settings.SEARCH_CACHE_TTL_SECONDS
        expires_at = now + timedelta(seconds=max(60, ttl))

        try:
            search = TravelSearch(
                user_id=user_id,
                search_type=search_type,
                origin=origin.strip(),
                destination=destination.strip(),
                departure_date=departure_date,
                return_date=return_date,
                adults=adults,
                children=children,
                passenger_count=adults + children,
                search_preferences=preferences,
                data_sources=data_sources,
                is_live=is_live,
                expires_at=expires_at,
                created_at=now,
            )
            db.add(search)
            db.flush()

            for opt_data in options_payloads:
                raw_copy = dict(opt_data)
                ext_id = str(raw_copy.get("id") or "")
                raw_copy["external_id"] = ext_id

                last_updated = now
                if opt_data.get("last_updated"):
                    try:
                        last_updated = datetime.fromisoformat(
                            str(opt_data["last_updated"]).replace("Z", "+00:00")
                        )
                    except Exception:
                        last_updated = now

                opt = TransportOption(
                    search_id=search.id,
                    mode=opt_data.get("mode", "train"),
                    provider=str(opt_data.get("data_source") or opt_data.get("provider") or "demo"),
                    identifier=str(
                        opt_data.get("train_number")
                        or opt_data.get("flight_number")
                        or opt_data.get("bus_number")
                        or opt_data.get("identifier")
                        or "N/A"
                    ),
                    carrier_name=str(
                        opt_data.get("train_name")
                        or opt_data.get("airline_name")
                        or opt_data.get("operator_name")
                        or opt_data.get("carrier_name")
                        or "Carrier"
                    ),
                    origin_code=str(opt_data.get("origin_code") or ""),
                    origin_name=str(
                        opt_data.get("origin_station")
                        or opt_data.get("departure_airport")
                        or opt_data.get("origin_name")
                        or origin
                    ),
                    destination_code=str(opt_data.get("destination_code") or ""),
                    destination_name=str(
                        opt_data.get("destination_station")
                        or opt_data.get("arrival_airport")
                        or opt_data.get("destination_name")
                        or destination
                    ),
                    departure_time=str(opt_data.get("departure_time") or "00:00"),
                    arrival_time=str(opt_data.get("arrival_time") or "00:00"),
                    duration_minutes=int(opt_data.get("duration_minutes") or 0),
                    duration_label=str(opt_data.get("duration_label") or ""),
                    transfers=int(
                        opt_data.get("transfers")
                        if opt_data.get("transfers") is not None
                        else opt_data.get("stops", 0)
                    ),
                    layover_duration=opt_data.get("layover_duration"),
                    running_days=opt_data.get("running_days") or [],
                    available_classes=opt_data.get("available_classes") or [],
                    cabin_or_class=str(
                        opt_data.get("selected_class")
                        or opt_data.get("cabin_class")
                        or opt_data.get("cabin_or_class")
                        or ""
                    ),
                    fare_per_person=opt_data.get("fare_per_person"),
                    total_fare=opt_data.get("total_fare"),
                    currency=str(opt_data.get("currency") or "INR"),
                    availability_status=str(
                        opt_data.get("availability_status")
                        or opt_data.get("availability")
                        or "Live availability unavailable"
                    ),
                    is_live=bool(opt_data.get("is_live", False)),
                    is_bookable=bool(opt_data.get("is_bookable", False)),
                    provider_reference=str(
                        opt_data.get("provider_reference") or ext_id
                    ),
                    booking_url=opt_data.get("booking_url"),
                    last_updated=last_updated,
                    expires_at=expires_at,
                    raw_payload=raw_copy,
                )
                db.add(opt)

            db.commit()
            db.refresh(search)
            return search
        except Exception as exc:
            db.rollback()
            logger.exception("Database error while saving travel search: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database error while persisting search results.",
            ) from exc

    def get_owned_search(
        self, db: Session, search_id: int, user_id: int
    ) -> TravelSearch:
        search = db.query(TravelSearch).filter(TravelSearch.id == search_id).first()
        if not search or (search.user_id is not None and search.user_id != user_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Travel search {search_id} not found or access denied.",
            )
        return search

    def get_user_recent_searches(
        self, db: Session, user_id: int, limit: int = 10
    ) -> list[dict[str, Any]]:
        rows = (
            db.query(TravelSearch)
            .filter(TravelSearch.user_id == user_id)
            .order_by(TravelSearch.created_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                **self.serialize_search(s),
                "options_count": len(s.transport_options),
            }
            for s in rows
        ]

    def save_selected_journey(
        self,
        db: Session,
        user_id: int,
        mode: str,
        option_snapshot: dict[str, Any],
        recommendation_category: str = "custom",
        search_id: Optional[int] = None,
        transport_option_id: Optional[int] = None,
        trip_id: Optional[int] = None,
        recommendation_meta: Optional[dict[str, Any]] = None,
    ) -> SelectedJourney:
        if search_id is not None:
            self.get_owned_search(db, search_id, user_id)

        if transport_option_id is not None:
            opt = (
                db.query(TransportOption)
                .filter(TransportOption.id == transport_option_id)
                .first()
            )
            if opt and opt.search and opt.search.user_id not in (None, user_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied to transport option.",
                )

        try:
            sj = SelectedJourney(
                user_id=user_id,
                search_id=search_id,
                transport_option_id=transport_option_id,
                trip_id=trip_id,
                mode=mode,
                recommendation_category=recommendation_category,
                selected_fare=option_snapshot.get("total_fare"),
                currency=str(option_snapshot.get("currency") or "INR"),
                option_snapshot=option_snapshot,
                recommendation_meta=recommendation_meta or {},
                selected_at=_utcnow(),
            )
            db.add(sj)
            db.commit()
            db.refresh(sj)
            return sj
        except HTTPException:
            raise
        except Exception as exc:
            db.rollback()
            logger.exception("Failed to persist selected journey: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database error while saving selected journey.",
            ) from exc

    def get_owned_selected_journey(
        self, db: Session, journey_id: int, user_id: int
    ) -> SelectedJourney:
        sj = (
            db.query(SelectedJourney)
            .filter(
                SelectedJourney.id == journey_id,
                SelectedJourney.user_id == user_id,
            )
            .first()
        )
        if not sj:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Selected journey {journey_id} not found or access denied.",
            )
        return sj

    def get_user_selected_journeys(
        self, db: Session, user_id: int, limit: int = 15
    ) -> list[dict[str, Any]]:
        rows = (
            db.query(SelectedJourney)
            .filter(SelectedJourney.user_id == user_id)
            .order_by(SelectedJourney.selected_at.desc())
            .limit(limit)
            .all()
        )
        return [self.serialize_selected_journey(sj) for sj in rows]


persistence_service = PersistenceService()
