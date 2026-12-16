from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.db_models import TravelProfile, User
from app.schemas.schemas import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    TravelProfileUpdate,
    UserOut,
)
from app.services.hindsight_service import hindsight_service

router = APIRouter(tags=["Authentication & Profile"])


@router.post("/api/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email already exists.",
        )

    user = User(
        email=payload.email.lower(),
        name=payload.name.strip(),
        hashed_password=hash_password(payload.password),
        home_city=payload.home_city.strip() or "Hyderabad",
    )
    db.add(user)
    db.flush()

    profile = TravelProfile(
        user_id=user.id,
        preferred_transportation="train",
        budget_preference="balanced",
        accommodation_preference="boutique_hotel",
        food_preferences=["South Indian", "Local Cuisine"],
        interests=["Nature", "Scenic", "Food"],
        comfort_preferences=["Clean private rooms", "Low transfer friction"],
        preferred_travel_pace="moderate",
        accessibility_requirements="",
    )
    db.add(profile)
    db.commit()
    db.refresh(user)

    profile.digital_twin_summary = hindsight_service.build_digital_twin(db, user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if user.profile:
        user.profile.digital_twin_summary = hindsight_service.build_digital_twin(db, user)
        db.commit()
        db.refresh(user)
    token = create_access_token(user.id)
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.get("/api/users/me", response_model=UserOut)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.profile:
        current_user.profile.digital_twin_summary = hindsight_service.build_digital_twin(
            db, current_user
        )
        db.commit()
        db.refresh(current_user)
    return current_user


def _serialize_travel_preferences(current_user: User, db: Session) -> dict:
    twin = hindsight_service.build_digital_twin(db, current_user)
    profile = current_user.profile
    return {
        "user_id": current_user.id,
        "name": current_user.name,
        "home_city": current_user.home_city,
        "preferred_transportation": profile.preferred_transportation if profile else "train",
        "budget_preference": profile.budget_preference if profile else "balanced",
        "spending_preference": profile.budget_preference if profile else "balanced",
        "accommodation_preference": profile.accommodation_preference if profile else "boutique_hotel",
        "food_preferences": profile.food_preferences if profile else [],
        "interests": profile.interests if profile else [],
        "comfort_preferences": profile.comfort_preferences if profile else [],
        "preferred_travel_pace": profile.preferred_travel_pace if profile else "moderate",
        "accessibility_requirements": profile.accessibility_requirements if profile else "",
        "preferred_departure_time": (profile.preferred_departure_time or "any") if profile else "any",
        "preferred_train_class": (profile.preferred_train_class or "3A") if profile else "3A",
        "preferred_flight_cabin": (profile.preferred_flight_cabin or "economy") if profile else "economy",
        "preferred_airline": (profile.preferred_airline or "") if profile else "",
        "preferred_airlines": (profile.preferred_airlines or []) if profile else [],
        "max_journey_duration_hours": profile.max_journey_duration_hours if profile else None,
        "direct_journey_only": bool(profile.direct_journey_only) if profile else False,
        "travel_party_type": (profile.travel_party_type or "friends") if profile else "friends",
        "default_budget_inr": (profile.default_budget_inr or 15000.0) if profile else 15000.0,
        "max_trip_budget_inr": profile.max_trip_budget_inr if profile else None,
        "preferred_accommodation_budget_inr": profile.preferred_accommodation_budget_inr if profile else None,
        "preferred_trip_duration_days": (profile.preferred_trip_duration_days or 4) if profile else 4,
        "preferred_seasons": (profile.preferred_seasons or []) if profile else [],
        "personalization_enabled": (
            True if (not profile or profile.personalization_enabled is None) else bool(profile.personalization_enabled)
        ),
        "dismissed_inferred_traits": (profile.dismissed_inferred_traits or []) if profile else [],
        "corrected_inferred_traits": (profile.corrected_inferred_traits or {}) if profile else {},
        "digital_twin": twin,
    }


def _apply_travel_preferences_update(
    payload: TravelProfileUpdate,
    current_user: User,
    db: Session,
) -> dict:
    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.home_city is not None:
        current_user.home_city = payload.home_city.strip()

    profile = current_user.profile
    if not profile:
        profile = TravelProfile(user_id=current_user.id)
        db.add(profile)

    if payload.spending_preference is not None and payload.budget_preference is None:
        sp = payload.spending_preference.strip().lower()
        profile.budget_preference = "balanced" if sp == "moderate" else sp

    for field in (
        "preferred_transportation",
        "budget_preference",
        "accommodation_preference",
        "food_preferences",
        "interests",
        "comfort_preferences",
        "preferred_travel_pace",
        "accessibility_requirements",
        "preferred_departure_time",
        "preferred_train_class",
        "preferred_flight_cabin",
        "preferred_airline",
        "preferred_airlines",
        "max_journey_duration_hours",
        "direct_journey_only",
        "travel_party_type",
        "default_budget_inr",
        "max_trip_budget_inr",
        "preferred_accommodation_budget_inr",
        "preferred_trip_duration_days",
        "preferred_seasons",
        "personalization_enabled",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(profile, field, val)

    db.flush()
    twin = hindsight_service.build_digital_twin(db, current_user)
    profile.digital_twin_summary = twin
    db.commit()
    db.refresh(current_user)

    return {
        "message": "Travel preferences & Digital Twin updated.",
        "user": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "home_city": current_user.home_city,
        },
        "preferences": _serialize_travel_preferences(current_user, db),
        "digital_twin": twin,
    }


@router.get("/api/users/me/preferences")
@router.get("/api/profile/travel-preferences")
def get_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _serialize_travel_preferences(current_user, db)


@router.put("/api/users/me/preferences")
@router.put("/api/profile/travel-preferences")
def update_preferences(
    payload: TravelProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _apply_travel_preferences_update(payload, current_user, db)
