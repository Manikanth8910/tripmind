from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, budget, dashboard, discovery, disruptions, groups, itinerary, memory, trips
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine, run_schema_migrations
from app.core.security import hash_password
from app.models.db_models import Destination, TravelProfile, User
from app.services.seed_data import SEED_DESTINATIONS

settings = get_settings()


def _seed_initial_data():
    db = SessionLocal()
    try:
        # Seed & keep destination categories synchronized idempotently
        existing_by_slug = {d.slug: d for d in db.query(Destination).all()}
        for dest_data in SEED_DESTINATIONS:
            existing = existing_by_slug.get(dest_data["slug"])
            if not existing:
                db.add(Destination(**dest_data))
            else:
                merged_cats = list(dict.fromkeys([*(existing.categories or []), *(dest_data.get("categories") or [])]))
                if merged_cats != (existing.categories or []):
                    existing.categories = merged_cats
                if dest_data.get("image_url") and existing.image_url != dest_data["image_url"]:
                    existing.image_url = dest_data["image_url"]
                if dest_data.get("gallery_urls") and existing.gallery_urls != dest_data["gallery_urls"]:
                    existing.gallery_urls = dest_data["gallery_urls"]

        # Seed a convenient demo account for immediate testing if not present
        demo_email = "demo@tripmind.ai"
        if not db.query(User).filter(User.email == demo_email).first():
            demo_user = User(
                email=demo_email,
                name="Aarav Sharma",
                hashed_password=hash_password("DemoPass123!"),
                home_city="Hyderabad",
            )
            db.add(demo_user)
            db.flush()
            db.add(
                TravelProfile(
                    user_id=demo_user.id,
                    preferred_transportation="train",
                    budget_preference="balanced",
                    accommodation_preference="boutique_hotel",
                    food_preferences=["South Indian", "Local Cafe"],
                    interests=["Nature", "Mountains", "Historical"],
                    comfort_preferences=["Walkable stays", "Low transfer friction"],
                    preferred_travel_pace="moderate",
                    accessibility_requirements="",
                )
            )
        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    run_schema_migrations()
    _seed_initial_data()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="TripMind: Self-Learning Multi-Agent Travel Intelligence Platform powered by Hindsight.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(discovery.router)
app.include_router(trips.router)
app.include_router(itinerary.router)
app.include_router(budget.router)
app.include_router(groups.router)
app.include_router(disruptions.router)
app.include_router(memory.router)


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "llm_mode": settings.llm_mode,
        "hindsight_mode": settings.hindsight_mode,
        "map_mode": settings.map_mode,
    }
