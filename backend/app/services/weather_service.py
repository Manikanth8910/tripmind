import logging
import httpx
from app.core.config import get_settings
from app.services.geo_service import lookup_city

logger = logging.getLogger(__name__)
settings = get_settings()


async def get_weather_for_location(
    city_name: str, lat: float | None = None, lon: float | None = None
) -> dict:
    """
    Fetch weather from OpenWeatherMap (if OPENWEATHER_API_KEY set) or Open-Meteo,
    with deterministic seasonal fallback if offline or timed out.
    """
    if lat is None or lon is None:
        city = lookup_city(city_name)
        if city:
            lat, lon = city["lat"], city["lon"]

    if settings.OPENWEATHER_API_KEY and lat is not None and lon is not None:
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(
                    "https://api.openweathermap.org/data/2.5/weather",
                    params={
                        "lat": lat,
                        "lon": lon,
                        "appid": settings.OPENWEATHER_API_KEY,
                        "units": "metric",
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    return {
                        "temp_c": round(data["main"]["temp"], 1),
                        "condition": data["weather"][0]["description"].title(),
                        "humidity": data["main"]["humidity"],
                        "wind_kph": round(data.get("wind", {}).get("speed", 0) * 3.6, 1),
                        "source": "openweathermap_live",
                        "is_live": True,
                    }
        except Exception as exc:
            logger.warning("OpenWeatherMap lookup failed: %s", exc)

    if lat is not None and lon is not None:
        try:
            async with httpx.AsyncClient(timeout=3.5) as client:
                resp = await client.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={
                        "latitude": lat,
                        "longitude": lon,
                        "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                    },
                )
                if resp.status_code == 200:
                    cur = resp.json().get("current", {})
                    code = cur.get("weather_code", 0)
                    return {
                        "temp_c": round(cur.get("temperature_2m", 22.0), 1),
                        "condition": _wmo_to_label(code),
                        "humidity": cur.get("relative_humidity_2m", 60),
                        "wind_kph": round(cur.get("wind_speed_10m", 10.0), 1),
                        "source": "open_meteo_live",
                        "is_live": True,
                    }
        except Exception as exc:
            logger.info("Open-Meteo unavailable (%s); using seasonal fallback.", exc)

    return _seasonal_fallback(city_name)


def _wmo_to_label(code: int) -> str:
    if code == 0:
        return "Clear Sky"
    if code in (1, 2, 3):
        return "Partly Cloudy"
    if code in (45, 48):
        return "Misty / Fog"
    if code in (51, 53, 55, 61, 63, 65, 80, 81, 82):
        return "Light to Moderate Rain"
    if code >= 95:
        return "Thunderstorm Alert"
    return "Pleasant"


def _seasonal_fallback(city_name: str) -> dict:
    key = city_name.strip().lower()
    baselines = {
        "ooty": {"temp_c": 17.0, "condition": "Cool & Misty", "humidity": 74, "wind_kph": 11.0},
        "jaipur": {"temp_c": 23.0, "condition": "Clear & Sunny", "humidity": 42, "wind_kph": 9.0},
        "goa": {"temp_c": 29.0, "condition": "Warm Coastal Breeze", "humidity": 68, "wind_kph": 14.0},
        "munnar": {"temp_c": 19.0, "condition": "Mountain Mist", "humidity": 78, "wind_kph": 10.0},
        "manali": {"temp_c": 11.0, "condition": "Crisp Alpine Air", "humidity": 55, "wind_kph": 12.0},
        "hampi": {"temp_c": 27.0, "condition": "Dry & Sunny", "humidity": 46, "wind_kph": 11.0},
        "udaipur": {"temp_c": 24.0, "condition": "Clear Lakeside Breeze", "humidity": 44, "wind_kph": 8.0},
        "pondicherry": {"temp_c": 28.0, "condition": "Coastal Breeze", "humidity": 71, "wind_kph": 15.0},
    }
    base = baselines.get(
        key, {"temp_c": 24.0, "condition": "Moderate & Pleasant", "humidity": 58, "wind_kph": 10.0}
    )
    return {**base, "source": "seasonal_fallback", "is_live": False}
