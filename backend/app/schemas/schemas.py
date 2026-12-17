import re
from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


def _validate_strict_iso_date(v: Optional[str]) -> Optional[str]:
    if v is None:
        return v
    clean = str(v).strip()
    if not clean:
        return None
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", clean):
        raise ValueError("Date must follow YYYY-MM-DD with a valid 4-digit year.")
    try:
        dt = datetime.strptime(clean, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("Invalid calendar date.") from exc
    if dt.year < 2025 or dt.year > 2031:
        raise ValueError("Travel date year must be between 2025 and 2031.")
    return clean


# --- Auth & User ---
class RegisterRequest(BaseModel):
    email: EmailStr
    name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    home_city: str = Field(default="Hyderabad", max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class GoogleAuthStatusOut(BaseModel):
    enabled: bool
    mode: Literal["oauth_code", "google_identity_services", "not_configured"] = "not_configured"
    client_id: Optional[str] = None
    redirect_uris: list[str] = Field(default_factory=list)


class GoogleAuthUrlOut(BaseModel):
    authorization_url: str
    state: str
    redirect_uri: str


class GoogleAuthCallbackRequest(BaseModel):
    code: str = Field(min_length=4, max_length=2048)
    state: str = Field(min_length=8, max_length=4096)
    redirect_uri: Optional[str] = Field(default=None, max_length=500)


class GoogleIdTokenRequest(BaseModel):
    credential: str = Field(min_length=20, max_length=8192)


class TravelProfileUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    home_city: Optional[str] = Field(default=None, max_length=120)
    preferred_transportation: Optional[str] = None
    budget_preference: Optional[str] = None
    spending_preference: Optional[str] = None
    accommodation_preference: Optional[str] = None
    food_preferences: Optional[list[str]] = None
    interests: Optional[list[str]] = None
    comfort_preferences: Optional[list[str]] = None
    preferred_travel_pace: Optional[str] = None
    accessibility_requirements: Optional[str] = None
    preferred_departure_time: Optional[str] = None
    preferred_train_class: Optional[str] = None
    preferred_flight_cabin: Optional[str] = None
    preferred_airline: Optional[str] = None
    preferred_airlines: Optional[list[str]] = None
    max_journey_duration_hours: Optional[int] = Field(default=None, ge=1, le=72)
    direct_journey_only: Optional[bool] = None
    travel_party_type: Optional[str] = None
    default_budget_inr: Optional[float] = Field(default=None, gt=0)
    max_trip_budget_inr: Optional[float] = Field(default=None, gt=0)
    preferred_accommodation_budget_inr: Optional[float] = Field(default=None, gt=0)
    preferred_trip_duration_days: Optional[int] = Field(default=None, ge=1, le=30)
    preferred_seasons: Optional[list[str]] = None
    personalization_enabled: Optional[bool] = None


class TravelProfileOut(BaseModel):
    preferred_transportation: str
    budget_preference: str
    accommodation_preference: str
    food_preferences: list[str]
    interests: list[str]
    comfort_preferences: list[str]
    preferred_travel_pace: str
    accessibility_requirements: str
    preferred_departure_time: str = "any"
    preferred_train_class: str = "3A"
    preferred_flight_cabin: str = "economy"
    preferred_airline: str = ""
    preferred_airlines: list[str] = Field(default_factory=list)
    max_journey_duration_hours: Optional[int] = None
    direct_journey_only: bool = False
    travel_party_type: str = "friends"
    default_budget_inr: float = 15000.0
    max_trip_budget_inr: Optional[float] = None
    preferred_accommodation_budget_inr: Optional[float] = None
    preferred_trip_duration_days: int = 4
    preferred_seasons: list[str] = Field(default_factory=list)
    personalization_enabled: bool = True
    dismissed_inferred_traits: list[str] = Field(default_factory=list)
    corrected_inferred_traits: dict[str, Any] = Field(default_factory=dict)
    digital_twin_summary: dict[str, Any] = Field(default_factory=dict)

    @field_validator(
        "food_preferences",
        "interests",
        "comfort_preferences",
        "preferred_airlines",
        "preferred_seasons",
        "dismissed_inferred_traits",
        mode="before",
    )
    @classmethod
    def _none_to_list(cls, v: Any) -> list:
        return [] if v is None else list(v)

    @field_validator("corrected_inferred_traits", "digital_twin_summary", mode="before")
    @classmethod
    def _none_to_dict(cls, v: Any) -> dict:
        return {} if v is None else dict(v)

    @field_validator("preferred_flight_cabin", mode="before")
    @classmethod
    def _default_cabin(cls, v: Any) -> str:
        return "economy" if v is None else str(v)

    @field_validator("preferred_trip_duration_days", mode="before")
    @classmethod
    def _default_days(cls, v: Any) -> int:
        return 4 if v is None else int(v)

    @field_validator("personalization_enabled", mode="before")
    @classmethod
    def _default_pers(cls, v: Any) -> bool:
        return True if v is None else bool(v)

    model_config = {"from_attributes": True}


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    home_city: str
    auth_provider: str = "local"
    avatar_url: Optional[str] = None
    created_at: datetime
    profile: Optional[TravelProfileOut] = None

    @field_validator("auth_provider", mode="before")
    @classmethod
    def _default_auth_provider(cls, v: Any) -> str:
        return "local" if not v else str(v)

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Railway & Flight & Combined Travel Search ---
class RailwaySearchRequest(BaseModel):
    source: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=120)
    travel_date: str = Field(min_length=4, max_length=30)
    travellers: int = Field(default=1, ge=1, le=20)
    preferred_class: str = Field(default="3A")
    max_budget: Optional[float] = Field(default=None, gt=0)
    preferred_departure_time: str = Field(default="any")
    journey_type: Literal["all", "direct", "connecting"] = "all"


class BusSearchRequest(BaseModel):
    source: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=120)
    system: Optional[str] = Field(default=None, min_length=2, max_length=40)
    travel_date: Optional[str] = Field(default=None, min_length=4, max_length=30)
    departure_time: Optional[str] = Field(default=None, max_length=20)
    travellers: int = Field(default=1, ge=1, le=20)
    bus_type: str = Field(default="any")
    max_budget: Optional[float] = Field(default=None, gt=0)
    preferred_departure_time: str = Field(default="any")
    journey_type: Literal["all", "direct", "connecting"] = "all"
    include_live_transit: bool = False

    @field_validator("travel_date", mode="before")
    @classmethod
    def _val_bus_date(cls, v: Any) -> Optional[str]:
        if v is None or v == "":
            return None
        return _validate_strict_iso_date(v)

class FlightSearchRequest(BaseModel):
    origin: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=120)
    departure_date: str = Field(min_length=4, max_length=30)
    return_date: Optional[str] = Field(default=None, max_length=30)
    adults: int = Field(default=1, ge=1, le=9)
    children: int = Field(default=0, ge=0, le=8)
    cabin_class: Literal["economy", "premium_economy", "business", "first"] = "economy"
    max_budget: Optional[float] = Field(default=None, gt=0)
    preferred_departure_time: str = Field(default="any")
    preferred_airlines: list[str] = Field(default_factory=list)
    max_connections: Optional[int] = Field(default=None, ge=0, le=3)


class CombinedTravelSearchRequest(BaseModel):
    origin: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=120)
    departure_date: str = Field(min_length=4, max_length=30)
    return_date: Optional[str] = Field(default=None, max_length=30)
    adults: int = Field(default=1, ge=1, le=9)
    children: int = Field(default=0, ge=0, le=8)
    preferred_class: str = Field(default="3A")
    cabin_class: Literal["economy", "premium_economy", "business", "first"] = "economy"
    max_budget: Optional[float] = Field(default=None, gt=0)
    preferred_departure_time: str = Field(default="any")
    preferred_airlines: list[str] = Field(default_factory=list)
    max_connections: Optional[int] = Field(default=None, ge=0, le=3)
    journey_type: Literal["all", "direct", "connecting"] = "all"
    modes: list[Literal["train", "flight", "bus"]] = Field(default_factory=lambda: ["train", "flight", "bus"])
    bus_type: str = Field(default="any")
    force_refresh: bool = False


class RecommendationRequest(BaseModel):
    search_id: Optional[int] = None
    origin: Optional[str] = Field(default=None, min_length=2, max_length=120)
    destination: Optional[str] = Field(default=None, min_length=2, max_length=120)
    departure_date: Optional[str] = Field(default=None, min_length=4, max_length=30)
    return_date: Optional[str] = None
    adults: int = Field(default=1, ge=1, le=9)
    children: int = Field(default=0, ge=0, le=8)
    preferred_class: Optional[str] = None
    cabin_class: Literal["economy", "premium_economy", "business", "first"] = "economy"
    bus_type: Optional[str] = None
    modes: Optional[list[Literal["train", "flight", "bus"]]] = None
    max_budget: Optional[float] = Field(default=None, gt=0)
    preferred_mode: Optional[Literal["train", "flight", "bus", "any"]] = None
    preferred_departure_time: Optional[str] = None
    preferred_train_class: Optional[str] = None
    preferred_airline: Optional[str] = None
    preferred_airlines: list[str] = Field(default_factory=list)
    max_connections: Optional[int] = Field(default=None, ge=0, le=3)
    comfort_preference: Optional[str] = None
    max_duration_hours: Optional[int] = Field(default=None, ge=1, le=72)
    direct_only: Optional[bool] = None
    travel_party_type: Optional[Literal["family", "friends", "solo"]] = None
    use_ai_explanations: bool = True
    use_hindsight: bool = True
    current_instruction: Optional[str] = Field(default=None, max_length=500)


class SelectJourneyRequest(BaseModel):
    search_id: Optional[int] = None
    transport_option_id: Optional[int] = None
    mode: Literal["train", "flight", "bus"]
    recommendation_category: Literal["budget", "best_overall", "comfort", "custom"] = "custom"
    option_snapshot: dict[str, Any]
    recommendation_meta: dict[str, Any] = Field(default_factory=dict)


# --- Trips & Itinerary ---
class DestinationStopInput(BaseModel):
    destination: str = Field(min_length=2, max_length=150)
    days: int = Field(default=2, ge=1, le=21)
    stay_preference: Optional[str] = None
    notes: str = Field(default="", max_length=500)


class MultiDestRoutePreviewRequest(BaseModel):
    origin: str = Field(min_length=2, max_length=150)
    stops: list[DestinationStopInput] = Field(min_length=1, max_length=12)
    return_to_origin: bool = True
    travellers_count: int = Field(default=2, ge=1, le=20)
    budget_per_person: float = Field(default=15000.0, gt=0)
    start_date: Optional[str] = None
    accommodation_preference: str = Field(default="balanced")
    interests: list[str] = Field(default_factory=list)

    @field_validator("start_date", mode="before")
    @classmethod
    def _val_preview_date(cls, v: Any) -> Optional[str]:
        return _validate_strict_iso_date(v)


class TripStopsUpdateRequest(BaseModel):
    origin: Optional[str] = Field(default=None, min_length=2, max_length=150)
    stops: list[DestinationStopInput] = Field(min_length=1, max_length=12)
    return_to_origin: bool = True
    preserve_unaffected_stops: bool = True


class TripSegmentRegenerateRequest(BaseModel):
    stop_index: Optional[int] = Field(default=None, ge=0)
    destination: Optional[str] = None


class TripCreateRequest(BaseModel):
    title: Optional[str] = None
    origin: str = Field(min_length=2, max_length=150)
    destination: str = Field(min_length=2, max_length=150)
    destinations: Optional[list[DestinationStopInput]] = None
    return_to_origin: bool = True
    start_date: str = Field(min_length=4, max_length=30)
    days: int = Field(default=5, ge=1, le=35)
    travellers_count: int = Field(default=1, ge=1, le=20)
    budget_per_person: float = Field(default=15000.0, gt=0)
    total_budget: Optional[float] = Field(default=None, gt=0)
    transportation_preference: str = Field(default="train")
    accommodation_preference: str = Field(default="balanced")
    interests: list[str] = Field(default_factory=list)
    travel_pace: str = Field(default="moderate")
    selected_tier: Literal["budget", "balanced", "comfort"] = "balanced"
    use_hindsight: bool = True
    search_id: Optional[int] = None
    selected_journey_id: Optional[int] = None
    selected_transport_option: Optional[dict[str, Any]] = None
    selected_accommodation_option: Optional[dict[str, Any]] = None
    recommendations_snapshot: Optional[dict[str, Any]] = None
    included_spots: list[str] = Field(default_factory=list)

    @field_validator("start_date")
    @classmethod
    def _val_trip_start_date(cls, v: str) -> str:
        checked = _validate_strict_iso_date(v)
        if not checked:
            raise ValueError("start_date is required (YYYY-MM-DD).")
        return checked


class NearbySpotsExpenseRequest(BaseModel):
    origin: str = Field(min_length=2, max_length=150)
    destination: str = Field(min_length=2, max_length=150)
    travellers_count: int = Field(default=2, ge=1, le=20)
    days: int = Field(default=4, ge=1, le=30)
    accommodation_preference: str = Field(default="balanced")
    interests: list[str] = Field(default_factory=list)
    base_transport_cost: Optional[float] = Field(default=None, ge=0)
    base_trip_cost: Optional[float] = Field(default=None, ge=0)
    budget_cap: Optional[float] = Field(default=None, gt=0)
    included_spots: list[str] = Field(default_factory=list)
    included_hubs: list[str] = Field(default_factory=list)


class ConversationalTripParseRequest(BaseModel):
    prompt: str = Field(min_length=4, max_length=1500)


class AccommodationSearchRequest(BaseModel):
    destination: str = Field(min_length=2, max_length=150)
    check_in: str = Field(min_length=4, max_length=30)
    check_out: str = Field(min_length=4, max_length=30)
    guests: int = Field(default=2, ge=1, le=20)
    rooms: int = Field(default=1, ge=1, le=10)
    max_budget_per_night: Optional[float] = Field(default=None, gt=0)
    accommodation_type: str = Field(default="any")
    amenities: list[str] = Field(default_factory=list)


class TripUpdateRequest(BaseModel):
    title: Optional[str] = None
    status: Optional[str] = None
    selected_tier: Optional[Literal["budget", "balanced", "comfort"]] = None
    travel_pace: Optional[str] = None
    return_to_origin: Optional[bool] = None


class ItineraryItemCreate(BaseModel):
    day_number: int = Field(ge=1, le=30)
    order_index: Optional[int] = None
    title: str = Field(min_length=2, max_length=255)
    category: str = Field(default="attraction")
    location_name: str = Field(default="")
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    start_time: str = Field(default="09:00")
    end_time: str = Field(default="11:00")
    opening_hours: str = Field(default="08:00-18:00")
    duration_mins: int = Field(default=90, ge=15, le=720)
    transport_suggestion: str = Field(default="Local taxi / auto")
    estimated_cost: float = Field(default=0.0, ge=0)
    info_url: Optional[str] = None
    notes: str = Field(default="")
    source_meta: Optional[dict[str, Any]] = None
    auto_place: bool = False


class ItineraryItemUpdate(BaseModel):
    day_number: Optional[int] = Field(default=None, ge=1, le=30)
    order_index: Optional[int] = Field(default=None, ge=0)
    title: Optional[str] = None
    category: Optional[str] = None
    location_name: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    opening_hours: Optional[str] = None
    duration_mins: Optional[int] = Field(default=None, ge=15, le=720)
    transport_suggestion: Optional[str] = None
    estimated_cost: Optional[float] = Field(default=None, ge=0)
    info_url: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = None


class ItineraryReorderRequest(BaseModel):
    items: list[dict[str, Any]]  # [{"id": int, "day_number": int, "order_index": int}]


class ItineraryReplaceRequest(BaseModel):
    replacement_title: Optional[str] = None
    category: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    estimated_cost: Optional[float] = Field(default=None, ge=0)
    opening_hours: Optional[str] = None
    notes: Optional[str] = None


class RoutePlanRequest(BaseModel):
    waypoints: list[dict[str, Any]]  # [{"label": str, "lat": float, "lon": float, "category": str}]
    origin_label: Optional[str] = None
    destination_label: Optional[str] = None
    travellers_count: int = Field(default=2, ge=1, le=20)
    budget_tier: str = Field(default="balanced")
    terrain: str = Field(default="urban")


class WhatIfRequest(BaseModel):
    budget_delta: float = 0.0
    extra_days: int = 0
    transport_mode: Optional[str] = None
    remove_activity_id: Optional[int] = None
    closer_hotel: bool = False
    question: Optional[str] = None


# --- Expenses & Feedback ---
class ExpenseCreateRequest(BaseModel):
    category: Literal[
        "train_tickets",
        "flight_tickets",
        "transportation",
        "accommodation",
        "food",
        "local_transport",
        "activities",
        "shopping",
        "emergency",
        "other",
        "miscellaneous",
    ]
    title: str = Field(min_length=2, max_length=255)
    estimated_amount: float = Field(default=0.0, ge=0)
    actual_amount: float = Field(ge=0)
    paid_by: str = Field(default="Self", max_length=120)
    is_shared: bool = True
    split_count: int = Field(default=1, ge=1, le=30)
    notes: str = Field(default="")


class ExpenseUpdateRequest(BaseModel):
    category: Optional[
        Literal[
            "train_tickets",
            "flight_tickets",
            "transportation",
            "accommodation",
            "food",
            "local_transport",
            "activities",
            "shopping",
            "emergency",
            "other",
            "miscellaneous",
        ]
    ] = None
    title: Optional[str] = Field(default=None, min_length=2, max_length=255)
    estimated_amount: Optional[float] = Field(default=None, ge=0)
    actual_amount: Optional[float] = Field(default=None, ge=0)
    paid_by: Optional[str] = Field(default=None, max_length=120)
    is_shared: Optional[bool] = None
    split_count: Optional[int] = Field(default=None, ge=1, le=30)
    notes: Optional[str] = None


class BudgetConfigRequest(BaseModel):
    total_budget: Optional[float] = Field(default=None, gt=0)
    category_budgets: dict[str, float] = Field(default_factory=dict)


class FeedbackCreateRequest(BaseModel):
    rating: int = Field(default=5, ge=1, le=5)
    trip_id: Optional[int] = None
    selected_journey_id: Optional[int] = None
    origin: Optional[str] = None
    destination: Optional[str] = None
    mode: Optional[str] = None
    provider_reference: Optional[str] = None
    transport_satisfactory: Optional[bool] = None
    duration_acceptable: Optional[bool] = None
    fare_reasonable: Optional[bool] = None
    accommodation_suitable: Optional[bool] = None
    matched_preferences: Optional[bool] = None
    would_choose_again: Optional[bool] = None
    liked_aspects: list[str] = Field(default_factory=list)
    disliked_aspects: list[str] = Field(default_factory=list)
    notes: str = Field(default="")
    retain_to_hindsight: bool = True


# --- Group Intelligence ---
def _strip_required(v: Any, label: str, min_len: int = 1) -> str:
    clean = str(v or "").strip()
    if len(clean) < min_len:
        raise ValueError(f"{label} must be at least {min_len} character(s).")
    return clean


class GroupMemberInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    individual_budget: float = Field(gt=0, le=10_000_000)
    preferred_transport: str = Field(default="train")
    role: Literal["admin", "member"] = "member"
    interests: list[str] = Field(default_factory=list)
    accommodation_preference: str = Field(default="balanced")
    comfort_requirement: str = Field(default="moderate")
    preferred_activities: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _val_name(cls, v: str) -> str:
        return _strip_required(v, "Member name", 1)


class GroupMemberUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    role: Optional[Literal["admin", "member"]] = None
    individual_budget: Optional[float] = Field(default=None, gt=0, le=10_000_000)
    preferred_transport: Optional[str] = None
    accommodation_preference: Optional[str] = None
    comfort_requirement: Optional[str] = None
    interests: Optional[list[str]] = None

    @field_validator("name")
    @classmethod
    def _val_upd_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _strip_required(v, "Member name", 1)


class GroupJoinRequest(BaseModel):
    invite_code: str = Field(min_length=4, max_length=24)
    individual_budget: float = Field(default=15000.0, gt=0, le=10_000_000)
    preferred_transport: str = Field(default="train")
    interests: list[str] = Field(default_factory=list)
    accommodation_preference: str = Field(default="balanced")
    comfort_requirement: str = Field(default="moderate")
    preferred_activities: list[str] = Field(default_factory=list)

    @field_validator("invite_code")
    @classmethod
    def _val_code(cls, v: str) -> str:
        return _strip_required(v, "Invite code", 4).upper()


class GroupExpenseCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    category: str = Field(default="other")
    amount: float = Field(gt=0, le=10_000_000)
    paid_by_member: str = Field(min_length=1, max_length=120)
    split_type: Literal["shared", "individual"] = "shared"
    participants: list[str] = Field(default_factory=list)
    notes: str = Field(default="")

    @field_validator("title")
    @classmethod
    def _val_title(cls, v: str) -> str:
        return _strip_required(v, "Expense title", 2)

    @field_validator("paid_by_member")
    @classmethod
    def _val_payer(cls, v: str) -> str:
        return _strip_required(v, "Payer name", 1)


class GroupCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    origin: str = Field(default="Hyderabad", max_length=150)
    destination: str = Field(min_length=2, max_length=150)
    days: int = Field(default=5, ge=1, le=35)
    trip_id: Optional[int] = None
    members: list[GroupMemberInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def _val_group(self) -> "GroupCreateRequest":
        self.name = _strip_required(self.name, "Group name", 2)
        self.origin = _strip_required(self.origin, "Origin", 2)
        self.destination = _strip_required(self.destination, "Destination", 2)
        if self.origin.lower() == self.destination.lower():
            raise ValueError("Origin and destination must be different cities.")
        seen: set[str] = set()
        for m in self.members:
            key = m.name.lower()
            if key in seen:
                raise ValueError(f"Duplicate participant name '{m.name}' is not allowed.")
            seen.add(key)
        return self


class GroupVoteRequest(BaseModel):
    member_name: str = Field(min_length=1, max_length=120)
    option_id: str = Field(min_length=1, max_length=80)

    @field_validator("member_name")
    @classmethod
    def _val_voter(cls, v: str) -> str:
        return _strip_required(v, "Voter name", 1)

    @field_validator("option_id")
    @classmethod
    def _val_opt(cls, v: str) -> str:
        return _strip_required(v, "Option ID", 1)


class GroupCreateTripRequest(BaseModel):
    start_date: Optional[str] = None
    option_id: Optional[str] = None

    @field_validator("start_date", mode="before")
    @classmethod
    def _val_group_trip_date(cls, v: Any) -> Optional[str]:
        return _validate_strict_iso_date(v)


# --- Disruptions & Recovery ---
class DisruptionCreateRequest(BaseModel):
    disruption_type: Literal[
        "train_delay",
        "train_cancellation",
        "missed_connection",
        "bad_weather",
        "hotel_unavailable",
        "attraction_closure",
        "unexpected_expense",
        "itinerary_change",
    ]
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=5)
    delay_minutes: int = Field(default=0, ge=0, le=2880)
    extra_cost_estimate: float = Field(default=0.0, ge=0)
    affected_day: int = Field(default=1, ge=1, le=30)
    is_simulated: bool = True


# --- Memory (Hindsight) ---
class MemoryRetainRequest(BaseModel):
    content: str = Field(min_length=3)
    memory_type: Literal["experience", "preference", "observation", "recovery"] = "experience"
    context: str = Field(default="manual_entry")
    tags: list[str] = Field(default_factory=list)
    confidence_type: Literal["confirmed", "observed", "inferred"] = "observed"
    metadata: dict[str, Any] = Field(default_factory=dict)
    trip_id: Optional[int] = None


class MemoryRecallRequest(BaseModel):
    query: str = Field(min_length=2)
    tags: Optional[list[str]] = None
    limit: int = Field(default=8, ge=1, le=30)


class MemoryReflectRequest(BaseModel):
    query: str = Field(min_length=2)
    trip_id: Optional[int] = None
    context: Optional[str] = None


class InferredTraitActionRequest(BaseModel):
    trait_key: str = Field(min_length=2, max_length=120)
    action: Literal["confirm", "correct", "dismiss"]
    corrected_value: Optional[str] = Field(default=None, max_length=300)


class SharedMemoryCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    destination: str = Field(min_length=2, max_length=150)
    permission_scope: list[str] = Field(
        default_factory=lambda: ["attractions", "stays", "food", "tips"]
    )
    highlights: list[str] = Field(default_factory=list)
    stay_tips: list[str] = Field(default_factory=list)
    restaurant_tips: list[str] = Field(default_factory=list)
    practical_tips: list[str] = Field(default_factory=list)
    estimated_actual_budget: Optional[float] = Field(default=None, gt=0)
    trip_id: Optional[int] = None


class ItineraryCopilotRequest(BaseModel):
    instruction: str = Field(min_length=3, max_length=400)


class ProactiveAlertApplyRequest(BaseModel):
    alert_id: str = Field(min_length=2, max_length=100)
    disruption_type: str = Field(min_length=2, max_length=80)
    affected_day: int = Field(default=1, ge=1, le=30)


class TicketBookingCreateRequest(BaseModel):
    use_recommended: bool = False
    mode: Literal["train", "flight", "bus", "hotel"] = "train"
    carrier_name: str = Field(default="", max_length=180)
    service_number: str = Field(default="", max_length=80)
    booking_ref: str = Field(default="", max_length=80)
    origin_station: str = Field(default="", max_length=180)
    destination_station: str = Field(default="", max_length=180)
    travel_date: Optional[str] = None
    scheduled_departure: str = Field(default="", max_length=40)
    scheduled_arrival: str = Field(default="", max_length=40)
    seat_or_class: str = Field(default="", max_length=60)
    ticket_cost: float = Field(default=0.0, ge=0, le=10_000_000)

    @field_validator("travel_date", mode="before")
    @classmethod
    def _val_booking_date(cls, v: Any) -> Optional[str]:
        return _validate_strict_iso_date(v)


class TicketDelaySignalRequest(BaseModel):
    status: Literal["delayed", "cancelled", "on_time"] = "delayed"
    delay_minutes: int = Field(default=120, ge=0, le=2880)
    reason: str = Field(default="", max_length=500)
    is_simulated: bool = True
    affected_day: int = Field(default=1, ge=1, le=35)
