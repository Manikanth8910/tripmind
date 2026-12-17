from functools import lru_cache
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "TripMind API"
    APP_VERSION: str = "1.1.0"
    ENVIRONMENT: str = "development"
    SECRET_KEY: str = "tripmind-dev-secret-change-in-production-2026"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7

    # Database: PostgreSQL primary, SQLite automatic fallback
    DATABASE_URL: str = "sqlite:///./tripmind.db"

    # CORS
    FRONTEND_URL: str = "http://localhost:3000"
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    ALLOWED_ORIGIN_REGEX: Optional[str] = r"^https://[a-zA-Z0-9-]+\.vercel\.app$"

    # LLM Provider (Azure OpenAI or standard OpenAI)
    AZURE_OPENAI_API_KEY: Optional[str] = None
    AZURE_OPENAI_ENDPOINT: Optional[str] = None
    AZURE_OPENAI_DEPLOYMENT: str = "gpt-4o"
    AZURE_OPENAI_API_VERSION: str = "2024-08-01-preview"
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4o-mini"

    # Hindsight by Vectorize
    HINDSIGHT_API_KEY: Optional[str] = None
    HINDSIGHT_BASE_URL: str = "https://api.hindsight.vectorize.io"

    # Optional external integrations
    AZURE_MAPS_KEY: Optional[str] = None
    OPENWEATHER_API_KEY: Optional[str] = None
    GOOGLE_PLACES_API_KEY: Optional[str] = None
    GOOGLE_MAPS_API_KEY: Optional[str] = None
    INSTAGRAM_ACCESS_TOKEN: Optional[str] = None
    IG_ACCESS_TOKEN: Optional[str] = None
    DESTINATION_RESEARCH_CACHE_TTL_SECONDS: int = 86400

    # Railway Provider (Authorized PSP / Partner REST endpoint)
    RAILWAY_API_KEY: Optional[str] = None
    RAILWAY_API_URL: Optional[str] = None
    RAILWAY_API_HOST: Optional[str] = None
    RAILWAY_LIVE_STATUS_URL: Optional[str] = None

    # Bus Provider (Authorized RedBus / AbhiBus / GDS Partner endpoint)
    BUS_API_KEY: Optional[str] = None
    BUS_API_URL: Optional[str] = None
    BUS_API_HOST: Optional[str] = None

    # Flight Providers (Duffel, SerpApi Google Flights, or Aviationstack)
    DUFFEL_API_KEY: Optional[str] = None
    SERPAPI_API_KEY: Optional[str] = None
    AVIATIONSTACK_API_KEY: Optional[str] = None

    # Accommodation Provider (Optional Partner / RapidAPI Hotel endpoint)
    HOTEL_PROVIDER_API_KEY: Optional[str] = None
    HOTEL_PROVIDER_API_URL: Optional[str] = None

    # Google OAuth 2.0 Sign-In
    GOOGLE_CLIENT_ID: Optional[str] = None
    GOOGLE_CLIENT_SECRET: Optional[str] = None
    GOOGLE_REDIRECT_URI: Optional[str] = None

    # Search cache TTL (seconds)
    SEARCH_CACHE_TTL_SECONDS: int = 900

    @property
    def cors_origins(self) -> list[str]:
        origins = [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]
        if self.FRONTEND_URL and self.FRONTEND_URL not in origins:
            origins.append(self.FRONTEND_URL)
        return origins

    @property
    def llm_mode(self) -> str:
        if self.AZURE_OPENAI_API_KEY and self.AZURE_OPENAI_ENDPOINT:
            return "azure_openai"
        if self.OPENAI_API_KEY:
            return "openai"
        return "deterministic_fallback"

    @property
    def hindsight_mode(self) -> str:
        if self.HINDSIGHT_API_KEY and self.HINDSIGHT_BASE_URL:
            return "live_hindsight"
        return "demo_memory"

    @property
    def map_mode(self) -> str:
        if self.AZURE_MAPS_KEY:
            return "azure_maps"
        return "interactive_fallback"

    @property
    def railway_mode(self) -> str:
        if self.RAILWAY_API_KEY and self.RAILWAY_API_URL:
            return "authorized_rail_api"
        return "demo_mode"

    @property
    def bus_mode(self) -> str:
        if self.BUS_API_KEY and self.BUS_API_URL:
            return "authorized_bus_api"
        return "demo_mode"

    @property
    def flight_mode(self) -> str:
        if self.DUFFEL_API_KEY:
            return "duffel_api"
        if self.SERPAPI_API_KEY:
            return "serpapi_google_flights"
        if self.AVIATIONSTACK_API_KEY:
            return "aviationstack_api"
        return "demo_mode"

    @property
    def accommodation_mode(self) -> str:
        if self.HOTEL_PROVIDER_API_KEY and self.HOTEL_PROVIDER_API_URL:
            return "authorized_hotel_api"
        return "demo_estimate"

    @property
    def google_places_key(self) -> Optional[str]:
        return self.GOOGLE_PLACES_API_KEY or self.GOOGLE_MAPS_API_KEY

    @property
    def instagram_token(self) -> Optional[str]:
        return self.INSTAGRAM_ACCESS_TOKEN or self.IG_ACCESS_TOKEN

    @property
    def google_client_id_configured(self) -> bool:
        return bool(self.GOOGLE_CLIENT_ID and self.GOOGLE_CLIENT_ID.strip())

    @property
    def google_oauth_code_enabled(self) -> bool:
        return bool(
            self.google_client_id_configured
            and self.GOOGLE_CLIENT_SECRET
            and self.GOOGLE_CLIENT_SECRET.strip()
        )

    @property
    def google_oauth_enabled(self) -> bool:
        return self.google_client_id_configured

    @property
    def google_oauth_mode(self) -> str:
        if self.google_oauth_code_enabled:
            return "oauth_code"
        if self.google_client_id_configured:
            return "google_identity_services"
        return "not_configured"

    @property
    def google_auth_mode(self) -> str:
        if self.google_oauth_code_enabled:
            return "google_oauth_live"
        if self.google_client_id_configured:
            return "google_identity_services"
        return "not_configured"


@lru_cache
def get_settings() -> Settings:
    return Settings()
