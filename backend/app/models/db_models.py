from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from app.core.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    name = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    home_city = Column(String(120), default="Hyderabad")
    auth_provider = Column(String(30), default="local")
    google_sub = Column(String(255), unique=True, index=True, nullable=True)
    avatar_url = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    profile = relationship(
        "TravelProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    trips = relationship("Trip", back_populates="user", cascade="all, delete-orphan")
    memories = relationship("MemoryRecord", back_populates="user", cascade="all, delete-orphan")
    learning_events = relationship(
        "LearningEvent", back_populates="user", cascade="all, delete-orphan"
    )
    saved_destinations = relationship(
        "SavedDestination", back_populates="user", cascade="all, delete-orphan"
    )


class TravelProfile(Base):
    __tablename__ = "travel_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    preferred_transportation = Column(String(80), default="train")
    budget_preference = Column(String(80), default="balanced")
    accommodation_preference = Column(String(80), default="boutique_hotel")
    food_preferences = Column(JSON, default=list)
    interests = Column(JSON, default=list)
    comfort_preferences = Column(JSON, default=list)
    preferred_travel_pace = Column(String(60), default="moderate")
    accessibility_requirements = Column(Text, default="")
    preferred_departure_time = Column(String(40), default="any")
    preferred_train_class = Column(String(20), default="3A")
    preferred_flight_cabin = Column(String(40), default="economy")
    preferred_airline = Column(String(120), default="")
    preferred_airlines = Column(JSON, default=list)
    max_journey_duration_hours = Column(Integer, nullable=True)
    direct_journey_only = Column(Boolean, default=False)
    travel_party_type = Column(String(40), default="friends")
    default_budget_inr = Column(Float, default=15000.0)
    max_trip_budget_inr = Column(Float, nullable=True)
    preferred_accommodation_budget_inr = Column(Float, nullable=True)
    preferred_trip_duration_days = Column(Integer, default=4)
    preferred_seasons = Column(JSON, default=list)
    personalization_enabled = Column(Boolean, default=True)
    dismissed_inferred_traits = Column(JSON, default=list)
    corrected_inferred_traits = Column(JSON, default=dict)
    digital_twin_summary = Column(JSON, default=dict)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="profile")


class Destination(Base):
    __tablename__ = "destinations"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(120), unique=True, index=True, nullable=False)
    name = Column(String(150), nullable=False)
    state = Column(String(120), nullable=False)
    country = Column(String(120), default="India")
    tagline = Column(String(255), nullable=False)
    overview = Column(Text, nullable=False)
    image_url = Column(String(500), nullable=False)
    gallery_urls = Column(JSON, default=list)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    categories = Column(JSON, default=list)
    best_time_to_visit = Column(String(180), nullable=False)
    avg_daily_budget_inr = Column(Integer, default=3500)
    nearest_railway_station = Column(String(180), nullable=False)
    station_code = Column(String(20), nullable=False)
    attractions = Column(JSON, default=list)
    hidden_gems = Column(JSON, default=list)
    restaurants = Column(JSON, default=list)
    local_experiences = Column(JSON, default=list)
    accommodation_suggestions = Column(JSON, default=list)
    weather_summary = Column(JSON, default=dict)


class SavedDestination(Base):
    __tablename__ = "saved_destinations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    destination_id = Column(Integer, ForeignKey("destinations.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    user = relationship("User", back_populates="saved_destinations")
    destination = relationship("Destination")


class Trip(Base):
    __tablename__ = "trips"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), nullable=False)
    origin = Column(String(150), nullable=False)
    destination = Column(String(150), nullable=False)
    start_date = Column(String(30), nullable=False)
    end_date = Column(String(30), nullable=False)
    days = Column(Integer, default=5)
    travellers_count = Column(Integer, default=1)
    budget_per_person = Column(Float, default=15000.0)
    total_budget = Column(Float, default=15000.0)
    transportation_preference = Column(String(80), default="train")
    accommodation_preference = Column(String(80), default="balanced")
    interests = Column(JSON, default=list)
    travel_pace = Column(String(60), default="moderate")
    status = Column(String(60), default="planned")
    selected_tier = Column(String(60), default="balanced")
    plan_variants = Column(JSON, default=dict)
    recommended_transport = Column(JSON, default=dict)
    recommended_accommodation = Column(JSON, default=dict)
    budget_breakdown = Column(JSON, default=dict)
    reality_check = Column(JSON, default=dict)
    memory_influence = Column(JSON, default=list)
    reasoning_summary = Column(Text, default="")
    search_id = Column(Integer, nullable=True)
    selected_journey_id = Column(Integer, nullable=True)
    selected_journey_snapshot = Column(JSON, default=dict)
    recommendations_snapshot = Column(JSON, default=dict)
    destination_research = Column(JSON, default=dict)
    coverage_report = Column(JSON, default=dict)
    is_multi_destination = Column(Boolean, default=False)
    return_to_origin = Column(Boolean, default=True)
    stops_plan = Column(JSON, default=list)
    route_segments = Column(JSON, default=list)
    route_summary = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="trips")
    itinerary_items = relationship(
        "ItineraryItem",
        back_populates="trip",
        cascade="all, delete-orphan",
        order_by="ItineraryItem.day_number, ItineraryItem.order_index",
    )
    expenses = relationship("Expense", back_populates="trip", cascade="all, delete-orphan")
    disruptions = relationship("Disruption", back_populates="trip", cascade="all, delete-orphan")
    feedbacks = relationship("TravelFeedback", back_populates="trip", cascade="all, delete-orphan")
    group_trips = relationship("GroupTrip", back_populates="trip", cascade="all, delete-orphan")
    booked_tickets = relationship(
        "TicketBooking",
        back_populates="trip",
        cascade="all, delete-orphan",
        order_by="TicketBooking.created_at.desc()",
    )


class ItineraryItem(Base):
    __tablename__ = "itinerary_items"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False)
    day_number = Column(Integer, nullable=False)
    order_index = Column(Integer, default=0)
    destination_name = Column(String(150), default="")
    title = Column(String(255), nullable=False)
    category = Column(String(80), default="attraction")
    location_name = Column(String(255), default="")
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    start_time = Column(String(20), default="09:00")
    end_time = Column(String(20), default="11:00")
    opening_hours = Column(String(40), default="08:00-18:00")
    duration_mins = Column(Integer, default=90)
    distance_from_prev_km = Column(Float, default=0.0)
    travel_duration_mins = Column(Integer, default=15)
    transport_suggestion = Column(String(160), default="Local taxi / auto")
    estimated_cost = Column(Float, default=0.0)
    info_url = Column(String(500), nullable=True)
    notes = Column(Text, default="")
    status = Column(String(50), default="scheduled")
    source_meta = Column(JSON, default=dict)

    trip = relationship("Trip", back_populates="itinerary_items")


class Expense(Base):
    __tablename__ = "expenses"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category = Column(String(80), nullable=False)
    title = Column(String(255), nullable=False)
    estimated_amount = Column(Float, default=0.0)
    actual_amount = Column(Float, nullable=False)
    paid_by = Column(String(120), default="Self")
    is_shared = Column(Boolean, default=True)
    split_count = Column(Integer, default=1)
    notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    trip = relationship("Trip", back_populates="expenses")


class Disruption(Base):
    __tablename__ = "disruptions"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    disruption_type = Column(String(80), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    delay_minutes = Column(Integer, default=0)
    extra_cost_estimate = Column(Float, default=0.0)
    affected_day = Column(Integer, default=1)
    is_simulated = Column(Boolean, default=True)
    alert_source = Column(String(80), default="simulated_hackathon_alert")
    severity = Column(String(40), default="medium")
    status = Column(String(40), default="reported")
    classification = Column(JSON, default=dict)
    impact_analysis = Column(JSON, default=dict)
    recalled_memories = Column(JSON, default=list)
    selected_plan_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    trip = relationship("Trip", back_populates="disruptions")
    recovery_plans = relationship(
        "RecoveryPlan", back_populates="disruption", cascade="all, delete-orphan"
    )


class RecoveryPlan(Base):
    __tablename__ = "recovery_plans"

    id = Column(Integer, primary_key=True, index=True)
    disruption_id = Column(Integer, ForeignKey("disruptions.id", ondelete="CASCADE"), nullable=False)
    strategy_name = Column(String(180), nullable=False)
    summary = Column(Text, nullable=False)
    additional_cost = Column(Float, default=0.0)
    time_impact_mins = Column(Integer, default=0)
    convenience_score = Column(Integer, default=80)
    transfers_count = Column(Integer, default=0)
    preference_match_score = Column(Integer, default=80)
    score_breakdown = Column(JSON, default=dict)
    itinerary_impact = Column(Text, default="")
    actions = Column(JSON, default=list)
    memory_reasons = Column(JSON, default=list)
    is_recommended = Column(Boolean, default=False)
    is_selected = Column(Boolean, default=False)

    disruption = relationship("Disruption", back_populates="recovery_plans")


class GroupTrip(Base):
    __tablename__ = "group_trips"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="SET NULL"), nullable=True)
    invite_code = Column(String(24), unique=True, index=True, nullable=True)
    name = Column(String(200), nullable=False)
    origin = Column(String(150), default="Hyderabad")
    destination = Column(String(150), nullable=False)
    days = Column(Integer, default=5)
    analysis_result = Column(JSON, default=dict)
    compromise_options = Column(JSON, default=list)
    selected_transport_option = Column(JSON, default=dict)
    recommended_destinations = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    trip = relationship("Trip", back_populates="group_trips")
    members = relationship("GroupMember", back_populates="group", cascade="all, delete-orphan")
    votes = relationship("GroupVote", back_populates="group", cascade="all, delete-orphan")
    group_expenses = relationship("GroupExpense", back_populates="group", cascade="all, delete-orphan")


class GroupMember(Base):
    __tablename__ = "group_members"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("group_trips.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    role = Column(String(30), default="member")  # admin | member
    name = Column(String(120), nullable=False)
    individual_budget = Column(Float, default=15000.0)
    preferred_transport = Column(String(40), default="train")
    interests = Column(JSON, default=list)
    accommodation_preference = Column(String(80), default="balanced")
    comfort_requirement = Column(String(80), default="moderate")
    preferred_activities = Column(JSON, default=list)

    group = relationship("GroupTrip", back_populates="members")


class GroupExpense(Base):
    __tablename__ = "group_expenses"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("group_trips.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), nullable=False)
    category = Column(String(80), default="other")
    amount = Column(Float, nullable=False)
    paid_by_member = Column(String(120), nullable=False)
    split_type = Column(String(30), default="shared")  # shared | individual
    participants = Column(JSON, default=list)
    notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    group = relationship("GroupTrip", back_populates="group_expenses")


class GroupVote(Base):
    __tablename__ = "group_votes"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("group_trips.id", ondelete="CASCADE"), nullable=False)
    member_name = Column(String(120), nullable=False)
    option_id = Column(String(80), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    group = relationship("GroupTrip", back_populates="votes")


class TravelFeedback(Base):
    __tablename__ = "travel_feedback"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=True)
    selected_journey_id = Column(Integer, ForeignKey("selected_journeys.id", ondelete="SET NULL"), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    rating = Column(Integer, default=5)
    liked_aspects = Column(JSON, default=list)
    disliked_aspects = Column(JSON, default=list)
    transport_satisfactory = Column(Boolean, nullable=True)
    duration_acceptable = Column(Boolean, nullable=True)
    fare_reasonable = Column(Boolean, nullable=True)
    accommodation_suitable = Column(Boolean, nullable=True)
    matched_preferences = Column(Boolean, nullable=True)
    would_choose_again = Column(Boolean, nullable=True)
    notes = Column(Text, default="")
    retained_to_hindsight = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    trip = relationship("Trip", back_populates="feedbacks")


class MemoryRecord(Base):
    __tablename__ = "memory_records"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    bank_id = Column(String(120), nullable=False, index=True)
    memory_type = Column(String(60), default="experience")  # experience | preference | observation | recovery
    content = Column(Text, nullable=False)
    content_hash = Column(String(64), nullable=True, index=True)
    context = Column(String(200), default="trip_learning")
    category_label = Column(String(80), default="Travel Experience")
    source_experience = Column(String(200), default="")
    tags = Column(JSON, default=list)
    meta = Column(JSON, default=dict)
    confidence_type = Column(String(40), default="observed")  # confirmed | observed | inferred | outdated
    confidence_score = Column(Float, default=0.85)
    source_mode = Column(String(40), default="demo_memory")  # live_hindsight | demo_memory | fallback_error
    hindsight_operation_id = Column(String(120), nullable=True)
    hindsight_document_id = Column(String(120), nullable=True, index=True)
    is_dismissed = Column(Boolean, default=False)
    corrected_value = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    user = relationship("User", back_populates="memories")


class LearningEvent(Base):
    __tablename__ = "learning_events"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    trip_id = Column(Integer, nullable=True)
    operation = Column(String(30), nullable=False)  # RETAIN | RECALL | REFLECT
    query_or_summary = Column(Text, nullable=False)
    result_summary = Column(Text, nullable=False)
    influenced_items = Column(JSON, default=list)
    source_mode = Column(String(40), default="demo_memory")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    user = relationship("User", back_populates="learning_events")


class TravelSearch(Base):
    __tablename__ = "travel_searches"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    search_type = Column(String(30), default="combined")  # train | flight | combined
    origin = Column(String(150), nullable=False)
    destination = Column(String(150), nullable=False)
    departure_date = Column(String(30), nullable=False)
    return_date = Column(String(30), nullable=True)
    adults = Column(Integer, default=1)
    children = Column(Integer, default=0)
    passenger_count = Column(Integer, default=1)
    search_preferences = Column(JSON, default=dict)
    data_sources = Column(JSON, default=dict)
    is_live = Column(Boolean, default=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    transport_options = relationship(
        "TransportOption",
        back_populates="search",
        cascade="all, delete-orphan",
    )


class TransportOption(Base):
    __tablename__ = "transport_options"

    id = Column(Integer, primary_key=True, index=True)
    search_id = Column(Integer, ForeignKey("travel_searches.id", ondelete="CASCADE"), nullable=False, index=True)
    mode = Column(String(20), nullable=False)  # train | flight
    provider = Column(String(80), nullable=False)
    identifier = Column(String(80), nullable=False)  # train number or flight number
    carrier_name = Column(String(180), nullable=False)
    origin_code = Column(String(40), default="")
    origin_name = Column(String(180), default="")
    destination_code = Column(String(40), default="")
    destination_name = Column(String(180), default="")
    departure_time = Column(String(60), nullable=False)
    arrival_time = Column(String(60), nullable=False)
    duration_minutes = Column(Integer, default=0)
    duration_label = Column(String(60), default="")
    transfers = Column(Integer, default=0)
    layover_duration = Column(String(80), nullable=True)
    running_days = Column(JSON, default=list)
    available_classes = Column(JSON, default=list)
    cabin_or_class = Column(String(60), default="")
    fare_per_person = Column(Float, nullable=True)
    total_fare = Column(Float, nullable=True)
    currency = Column(String(10), default="INR")
    availability_status = Column(String(180), default="Live availability unavailable")
    is_live = Column(Boolean, default=False)
    is_bookable = Column(Boolean, default=False)
    provider_reference = Column(String(180), default="")
    booking_url = Column(String(600), nullable=True)
    last_updated = Column(DateTime(timezone=True), default=utcnow)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    raw_payload = Column(JSON, default=dict)

    search = relationship("TravelSearch", back_populates="transport_options")


class SelectedJourney(Base):
    __tablename__ = "selected_journeys"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    search_id = Column(Integer, ForeignKey("travel_searches.id", ondelete="SET NULL"), nullable=True)
    transport_option_id = Column(Integer, ForeignKey("transport_options.id", ondelete="SET NULL"), nullable=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="SET NULL"), nullable=True)
    mode = Column(String(20), nullable=False)  # train | flight
    recommendation_category = Column(String(40), default="custom")  # budget | best_overall | comfort | custom
    selected_fare = Column(Float, nullable=True)
    currency = Column(String(10), default="INR")
    option_snapshot = Column(JSON, default=dict)
    recommendation_meta = Column(JSON, default=dict)
    selected_at = Column(DateTime(timezone=True), default=utcnow)


class ResearchedDestination(Base):
    __tablename__ = "researched_destinations"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(160), unique=True, index=True, nullable=False)
    destination_name = Column(String(180), nullable=False)
    state = Column(String(120), default="")
    country = Column(String(120), default="India")
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    region_profile = Column(JSON, default=dict)
    attractions = Column(JSON, default=list)
    hidden_gems = Column(JSON, default=list)
    restaurants = Column(JSON, default=list)
    local_experiences = Column(JSON, default=list)
    nearby_excursions = Column(JSON, default=list)
    providers_used = Column(JSON, default=list)
    retrieval_timestamp = Column(DateTime(timezone=True), default=utcnow)
    expires_at = Column(DateTime(timezone=True), nullable=True)


class SharedMemoryBundle(Base):
    __tablename__ = "shared_memory_bundles"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    share_code = Column(String(32), unique=True, index=True, nullable=False)
    owner_name = Column(String(120), default="TripMind Traveller")
    title = Column(String(200), nullable=False)
    destination = Column(String(150), nullable=False, index=True)
    permission_scope = Column(JSON, default=lambda: ["attractions", "stays", "food", "tips"])
    highlights = Column(JSON, default=list)
    stay_tips = Column(JSON, default=list)
    restaurant_tips = Column(JSON, default=list)
    practical_tips = Column(JSON, default=list)
    estimated_actual_budget = Column(Float, nullable=True)
    import_count = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class TicketBooking(Base):
    __tablename__ = "ticket_bookings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    trip_id = Column(Integer, ForeignKey("trips.id", ondelete="CASCADE"), nullable=True, index=True)
    mode = Column(String(30), default="train")  # train | flight | bus | hotel
    carrier_name = Column(String(180), nullable=False)
    service_number = Column(String(80), default="")
    booking_ref = Column(String(80), default="")  # PNR or confirmation ID
    origin_station = Column(String(180), default="")
    destination_station = Column(String(180), default="")
    travel_date = Column(String(30), nullable=False)
    scheduled_departure = Column(String(40), default="")
    scheduled_arrival = Column(String(40), default="")
    seat_or_class = Column(String(60), default="")
    ticket_cost = Column(Float, default=0.0)
    booking_status = Column(String(30), default="confirmed")  # confirmed | delayed | cancelled
    delay_minutes = Column(Integer, default=0)
    delay_reason = Column(Text, default="")
    delay_source = Column(String(80), default="on_schedule")
    is_simulated_delay = Column(Boolean, default=False)
    disruption_id = Column(Integer, ForeignKey("disruptions.id", ondelete="SET NULL"), nullable=True)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    trip = relationship("Trip", back_populates="booked_tickets")

