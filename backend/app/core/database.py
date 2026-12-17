import logging
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def _create_engine_with_fallback():
    db_url = settings.DATABASE_URL
    if db_url.startswith("postgres://"):
        db_url = "postgresql://" + db_url[len("postgres://") :]
    if db_url.startswith("sqlite"):
        return create_engine(
            db_url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )
    try:
        eng = create_engine(db_url, pool_pre_ping=True)
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        return eng
    except Exception as exc:
        logger.warning(
            "PostgreSQL connection failed (%s). Falling back to SQLite development database.",
            exc,
        )
        return create_engine(
            "sqlite:///./tripmind.db",
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )


engine = _create_engine_with_fallback()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def _exec_isolated_sql(sql_text: str, label: str) -> bool:
    try:
        with engine.begin() as conn:
            conn.execute(text(sql_text))
        return True
    except Exception as exc:
        logger.warning("Migration step '%s' skipped: %s", label, exc)
        return False


def run_schema_migrations() -> None:
    """Idempotently add columns to existing SQLite/PostgreSQL tables without losing data."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    alter_statements: list[tuple[str, str, str]] = [
        ("users", "auth_provider", "VARCHAR(30) DEFAULT 'local'"),
        ("users", "google_sub", "VARCHAR(255)"),
        ("users", "avatar_url", "VARCHAR(500)"),
        ("travel_profiles", "preferred_departure_time", "VARCHAR(40) DEFAULT 'any'"),
        ("travel_profiles", "preferred_train_class", "VARCHAR(20) DEFAULT '3A'"),
        ("travel_profiles", "preferred_flight_cabin", "VARCHAR(40) DEFAULT 'economy'"),
        ("travel_profiles", "preferred_airline", "VARCHAR(120) DEFAULT ''"),
        ("travel_profiles", "preferred_airlines", "JSON"),
        ("travel_profiles", "max_journey_duration_hours", "INTEGER"),
        ("travel_profiles", "direct_journey_only", "BOOLEAN DEFAULT FALSE"),
        ("travel_profiles", "travel_party_type", "VARCHAR(40) DEFAULT 'friends'"),
        ("travel_profiles", "default_budget_inr", "FLOAT DEFAULT 15000.0"),
        ("travel_profiles", "max_trip_budget_inr", "FLOAT"),
        ("travel_profiles", "preferred_accommodation_budget_inr", "FLOAT"),
        ("travel_profiles", "preferred_trip_duration_days", "INTEGER DEFAULT 4"),
        ("travel_profiles", "preferred_seasons", "JSON"),
        ("travel_profiles", "personalization_enabled", "BOOLEAN DEFAULT TRUE"),
        ("travel_profiles", "dismissed_inferred_traits", "JSON"),
        ("travel_profiles", "corrected_inferred_traits", "JSON"),
        ("trips", "search_id", "INTEGER"),
        ("trips", "selected_journey_id", "INTEGER"),
        ("trips", "selected_journey_snapshot", "JSON"),
        ("trips", "recommendations_snapshot", "JSON"),
        ("trips", "destination_research", "JSON"),
        ("trips", "coverage_report", "JSON"),
        ("trips", "is_multi_destination", "BOOLEAN DEFAULT FALSE"),
        ("trips", "return_to_origin", "BOOLEAN DEFAULT TRUE"),
        ("trips", "stops_plan", "JSON"),
        ("trips", "route_segments", "JSON"),
        ("trips", "route_summary", "JSON"),
        ("travel_feedback", "selected_journey_id", "INTEGER"),
        ("travel_feedback", "transport_satisfactory", "BOOLEAN"),
        ("travel_feedback", "duration_acceptable", "BOOLEAN"),
        ("travel_feedback", "fare_reasonable", "BOOLEAN"),
        ("travel_feedback", "accommodation_suitable", "BOOLEAN"),
        ("travel_feedback", "matched_preferences", "BOOLEAN"),
        ("travel_feedback", "would_choose_again", "BOOLEAN"),
        ("memory_records", "content_hash", "VARCHAR(64)"),
        ("memory_records", "category_label", "VARCHAR(80) DEFAULT 'Travel Experience'"),
        ("memory_records", "source_experience", "VARCHAR(200) DEFAULT ''"),
        ("memory_records", "confidence_score", "FLOAT DEFAULT 0.85"),
        ("memory_records", "hindsight_document_id", "VARCHAR(120)"),
        ("memory_records", "is_dismissed", "BOOLEAN DEFAULT FALSE"),
        ("memory_records", "corrected_value", "TEXT"),
        ("itinerary_items", "destination_name", "VARCHAR(150) DEFAULT ''"),
        ("itinerary_items", "duration_mins", "INTEGER DEFAULT 90"),
        ("itinerary_items", "transport_suggestion", "VARCHAR(160) DEFAULT 'Local taxi / auto'"),
        ("itinerary_items", "info_url", "VARCHAR(500)"),
        ("itinerary_items", "source_meta", "JSON"),
        ("expenses", "is_shared", "BOOLEAN DEFAULT TRUE"),
        ("expenses", "split_count", "INTEGER DEFAULT 1"),
        ("group_trips", "invite_code", "VARCHAR(24)"),
        ("group_trips", "selected_transport_option", "JSON"),
        ("group_trips", "recommended_destinations", "JSON"),
        ("group_members", "user_id", "INTEGER"),
        ("group_members", "role", "VARCHAR(30) DEFAULT 'member'"),
        ("group_members", "preferred_transport", "VARCHAR(40) DEFAULT 'train'"),
        ("recovery_plans", "score_breakdown", "JSON"),
    ]

    cols_by_table = {
        tbl: {c["name"] for c in inspector.get_columns(tbl)}
        for tbl in existing_tables
    }
    for table_name, col_name, col_def in alter_statements:
        if table_name not in existing_tables:
            continue
        if col_name not in cols_by_table.get(table_name, set()):
            if _exec_isolated_sql(
                f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}",
                f"add {table_name}.{col_name}",
            ):
                cols_by_table[table_name].add(col_name)
                logger.info("Migrated %s.%s", table_name, col_name)

    # Ensure travel_feedback.trip_id is nullable so standalone journey feedback works cleanly
    if "travel_feedback" in existing_tables:
        tf_cols = {c["name"]: c for c in inspector.get_columns("travel_feedback")}
        trip_col = tf_cols.get("trip_id")
        if trip_col and not trip_col.get("nullable", True):
            dialect = engine.dialect.name
            try:
                if dialect == "sqlite":
                    with engine.begin() as conn:
                        conn.execute(text("""
                            CREATE TABLE travel_feedback_migrated (
                                id INTEGER PRIMARY KEY,
                                trip_id INTEGER REFERENCES trips(id) ON DELETE CASCADE,
                                selected_journey_id INTEGER REFERENCES selected_journeys(id) ON DELETE SET NULL,
                                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                                rating INTEGER DEFAULT 5,
                                liked_aspects JSON,
                                disliked_aspects JSON,
                                transport_satisfactory BOOLEAN,
                                duration_acceptable BOOLEAN,
                                fare_reasonable BOOLEAN,
                                accommodation_suitable BOOLEAN,
                                matched_preferences BOOLEAN,
                                would_choose_again BOOLEAN,
                                notes TEXT DEFAULT '',
                                retained_to_hindsight BOOLEAN DEFAULT FALSE,
                                created_at DATETIME
                            )
                        """))
                        conn.execute(text("""
                            INSERT INTO travel_feedback_migrated (
                                id, trip_id, selected_journey_id, user_id, rating,
                                liked_aspects, disliked_aspects, transport_satisfactory,
                                duration_acceptable, fare_reasonable, accommodation_suitable,
                                matched_preferences, would_choose_again, notes,
                                retained_to_hindsight, created_at
                            )
                            SELECT
                                id, trip_id, selected_journey_id, user_id, rating,
                                liked_aspects, disliked_aspects, transport_satisfactory,
                                duration_acceptable, fare_reasonable, accommodation_suitable,
                                matched_preferences, would_choose_again, notes,
                                retained_to_hindsight, created_at
                            FROM travel_feedback
                        """))
                        conn.execute(text("DROP TABLE travel_feedback"))
                        conn.execute(text("ALTER TABLE travel_feedback_migrated RENAME TO travel_feedback"))
                    logger.info("Migrated travel_feedback.trip_id to nullable")
                else:
                    _exec_isolated_sql(
                        "ALTER TABLE travel_feedback ALTER COLUMN trip_id DROP NOT NULL",
                        "travel_feedback.trip_id nullable",
                    )
            except Exception as exc:
                logger.warning("Could not make travel_feedback.trip_id nullable: %s", exc)

    # Backfill NULL defaults on users, travel_profiles & trips columns (each isolated)
    if "users" in existing_tables:
        _exec_isolated_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_google_sub ON users (google_sub)",
            "index ix_users_google_sub",
        )
        _exec_isolated_sql(
            "UPDATE users SET auth_provider = 'local' WHERE auth_provider IS NULL",
            "backfill users.auth_provider",
        )

    if "trips" in existing_tables:
        for col_name, sql_default in (
            ("is_multi_destination", "FALSE"),
            ("return_to_origin", "TRUE"),
            ("stops_plan", "'[]'"),
            ("route_segments", "'[]'"),
            ("route_summary", "'{}'"),
        ):
            _exec_isolated_sql(
                f"UPDATE trips SET {col_name} = {sql_default} WHERE {col_name} IS NULL",
                f"backfill trips.{col_name}",
            )

    if "travel_profiles" in existing_tables:
        for col_name, sql_default in (
            ("preferred_flight_cabin", "'economy'"),
            ("preferred_airlines", "'[]'"),
            ("preferred_seasons", "'[]'"),
            ("dismissed_inferred_traits", "'[]'"),
            ("corrected_inferred_traits", "'{}'"),
            ("preferred_trip_duration_days", "4"),
            ("personalization_enabled", "TRUE"),
        ):
            _exec_isolated_sql(
                f"UPDATE travel_profiles SET {col_name} = {sql_default} WHERE {col_name} IS NULL",
                f"backfill travel_profiles.{col_name}",
            )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
