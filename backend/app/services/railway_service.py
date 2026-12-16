import logging
from datetime import date, datetime, timezone
from typing import Any, Optional
import httpx

from app.core.config import get_settings
from app.services.geo_service import haversine_km, lookup_city

logger = logging.getLogger(__name__)
settings = get_settings()

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
ALL_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Realistic curated Indian Railways route templates (strictly labelled demo/simulated when no API key is configured)
CURATED_RAIL_ROUTES = [
    {
        "route_key": ("hyderabad", "mysore"),
        "journeys": [
            {
                "train_number": "12785",
                "train_name": "Kacheguda–Mysuru SF Express",
                "origin_station": "Kacheguda (KCG)",
                "origin_code": "KCG",
                "destination_station": "Mysuru Jn (MYS)",
                "destination_code": "MYS",
                "via": "Dharmavaram -> KSR Bengaluru",
                "departure_time": "19:05",
                "arrival_time": "09:40 (+1d)",
                "duration_minutes": 875,
                "duration_label": "14h 35m",
                "running_days": ALL_DAYS,
                "available_classes": ["SL", "3A", "2A", "1A"],
                "transfers": 0,
                "transfer_buffer_mins": 0,
                "fares": {"SL": 430, "3A": 1140, "2A": 1620, "1A": 2740, "CC": 920},
                "comfort_rating": 4.6,
                "delay_risk": "low",
                "highlights": ["Direct overnight corridor", "Zero transfers", "Morning Mysuru arrival"],
            },
            {
                "train_number": "12735",
                "train_name": "Secunderabad–Yesvantpur Garib Rath + Mysuru Shatabdi",
                "origin_station": "Secunderabad Jn (SC)",
                "origin_code": "SC",
                "destination_station": "Mysuru Jn (MYS)",
                "destination_code": "MYS",
                "via": "Yesvantpur / KSR Bengaluru (SBC)",
                "departure_time": "20:15",
                "arrival_time": "13:10 (+1d)",
                "duration_minutes": 1015,
                "duration_label": "16h 55m",
                "running_days": ["Wed", "Fri", "Sun"],
                "available_classes": ["3A", "CC"],
                "transfers": 1,
                "transfer_buffer_mins": 75,
                "fares": {"SL": 390, "3A": 910, "2A": 1490, "1A": 2480, "CC": 790},
                "comfort_rating": 4.0,
                "delay_risk": "moderate",
                "highlights": ["Lowest AC 3-Tier fare", "Runs Wed/Fri/Sun"],
            },
            {
                "train_number": "17603",
                "train_name": "Kacheguda–Yelahanka Express + Mysuru Intercity",
                "origin_station": "Kacheguda (KCG)",
                "origin_code": "KCG",
                "destination_station": "Mysuru Jn (MYS)",
                "destination_code": "MYS",
                "via": "Yelahanka Jn (YNK)",
                "departure_time": "21:05",
                "arrival_time": "14:25 (+1d)",
                "duration_minutes": 1040,
                "duration_label": "17h 20m",
                "running_days": ALL_DAYS,
                "available_classes": ["SL", "3A", "2A"],
                "transfers": 1,
                "transfer_buffer_mins": 65,
                "fares": {"SL": 380, "3A": 1020, "2A": 1460, "1A": 2520, "CC": 860},
                "comfort_rating": 3.9,
                "delay_risk": "moderate",
                "highlights": ["Daily evening departure", "Budget-friendly Sleeper"],
            },
        ],
    },
    {
        "route_key": ("hyderabad", "ooty"),
        "journeys": [
            {
                "train_number": "17230",
                "train_name": "Sabari Express + Nilgiri Mountain Rail",
                "origin_station": "Secunderabad Jn (SC)",
                "origin_code": "SC",
                "destination_station": "Udagamandalam (UAM)",
                "destination_code": "UAM",
                "via": "Coimbatore Jn (CBE) -> Mettupalayam (MTP)",
                "departure_time": "12:20",
                "arrival_time": "11:45 (+1d)",
                "duration_minutes": 1405,
                "duration_label": "23h 25m",
                "running_days": ALL_DAYS,
                "available_classes": ["SL", "3A", "2A"],
                "transfers": 2,
                "transfer_buffer_mins": 55,
                "fares": {"SL": 580, "3A": 1480, "2A": 2150, "1A": 3580, "CC": 1180},
                "comfort_rating": 3.8,
                "delay_risk": "moderate",
                "highlights": ["Iconic Nilgiri Toy Train leg", "Lowest rail fare"],
            },
            {
                "train_number": "12789",
                "train_name": "Kacheguda–Coimbatore SF + Direct Cab",
                "origin_station": "Kacheguda (KCG)",
                "origin_code": "KCG",
                "destination_station": "Coimbatore Jn (CBE) -> Ooty",
                "destination_code": "CBE",
                "via": "Direct hill transfer from Coimbatore",
                "departure_time": "17:45",
                "arrival_time": "10:55 (+1d)",
                "duration_minutes": 1030,
                "duration_label": "17h 10m",
                "running_days": ALL_DAYS,
                "available_classes": ["SL", "3A", "2A", "1A"],
                "transfers": 1,
                "transfer_buffer_mins": 90,
                "fares": {"SL": 720, "3A": 1820, "2A": 2590, "1A": 4120, "CC": 1490},
                "comfort_rating": 4.6,
                "delay_risk": "low",
                "highlights": ["Single smooth transfer", "6h faster than double-rail"],
            },
            {
                "train_number": "12647",
                "train_name": "Kongu Superfast + Mettupalayam Express",
                "origin_station": "Secunderabad Jn (SC)",
                "origin_code": "SC",
                "destination_station": "Mettupalayam (MTP) -> Ooty",
                "destination_code": "MTP",
                "via": "Erode Jn (ED)",
                "departure_time": "08:30",
                "arrival_time": "07:40 (+1d)",
                "duration_minutes": 1390,
                "duration_label": "23h 10m",
                "running_days": ALL_DAYS,
                "available_classes": ["SL", "3A", "2A"],
                "transfers": 2,
                "transfer_buffer_mins": 40,
                "fares": {"SL": 610, "3A": 1560, "2A": 2240, "1A": 3690, "CC": 1240},
                "comfort_rating": 3.5,
                "delay_risk": "high",
                "highlights": ["Tight 40m Erode connection", "Budget sleeper option"],
            },
        ],
    },
    {
        "route_key": ("hyderabad", "jaipur"),
        "journeys": [
            {
                "train_number": "12720",
                "train_name": "Hyderabad–Jaipur Superfast Express",
                "origin_station": "Hyderabad Deccan (HYB)",
                "origin_code": "HYB",
                "destination_station": "Jaipur Jn (JP)",
                "destination_code": "JP",
                "via": "Direct",
                "departure_time": "20:25",
                "arrival_time": "05:25 (+2d)",
                "duration_minutes": 1980,
                "duration_label": "33h 00m",
                "running_days": ["Mon", "Wed"],
                "available_classes": ["SL", "3A", "2A", "1A"],
                "transfers": 0,
                "transfer_buffer_mins": 0,
                "fares": {"SL": 740, "3A": 1920, "2A": 2760, "1A": 4650, "CC": 1650},
                "comfort_rating": 4.4,
                "delay_risk": "low",
                "highlights": ["Zero transfers", "Direct overnight arrival"],
            },
            {
                "train_number": "12975",
                "train_name": "Mysuru–Jaipur SF Express",
                "origin_station": "Kacheguda (KCG)",
                "origin_code": "KCG",
                "destination_station": "Jaipur Jn (JP)",
                "destination_code": "JP",
                "via": "Direct",
                "departure_time": "01:50",
                "arrival_time": "06:45 (+1d)",
                "duration_minutes": 1735,
                "duration_label": "28h 55m",
                "running_days": ALL_DAYS,
                "available_classes": ["SL", "3A", "2A", "1A"],
                "transfers": 0,
                "transfer_buffer_mins": 0,
                "fares": {"SL": 780, "3A": 1990, "2A": 2890, "1A": 4820, "CC": 1720},
                "comfort_rating": 4.5,
                "delay_risk": "low",
                "highlights": ["Fastest rail route", "Direct"],
            },
        ],
    },
    {
        "route_key": ("hyderabad", "goa"),
        "journeys": [
            {
                "train_number": "17039",
                "train_name": "Secunderabad–Vasco-da-Gama Express",
                "origin_station": "Secunderabad Jn (SC)",
                "origin_code": "SC",
                "destination_station": "Madgaon Jn (MAO)",
                "destination_code": "MAO",
                "via": "Hubballi -> Castle Rock (Dudhsagar)",
                "departure_time": "10:05",
                "arrival_time": "04:15 (+1d)",
                "duration_minutes": 1090,
                "duration_label": "18h 10m",
                "running_days": ALL_DAYS,
                "available_classes": ["SL", "3A", "2A"],
                "transfers": 0,
                "transfer_buffer_mins": 0,
                "fares": {"SL": 490, "3A": 1290, "2A": 1850, "1A": 3120, "CC": 1050},
                "comfort_rating": 4.5,
                "delay_risk": "low",
                "highlights": ["Passes Dudhsagar Falls", "Direct train"],
            },
        ],
    },
    {
        "route_key": ("hyderabad", "hampi"),
        "journeys": [
            {
                "train_number": "17225",
                "train_name": "Amaravati Express",
                "origin_station": "Secunderabad Jn (SC)",
                "origin_code": "SC",
                "destination_station": "Hosapete Jn (HPT)",
                "destination_code": "HPT",
                "via": "Guntakal Jn",
                "departure_time": "21:45",
                "arrival_time": "06:10 (+1d)",
                "duration_minutes": 505,
                "duration_label": "8h 25m",
                "running_days": ALL_DAYS,
                "available_classes": ["SL", "3A", "2A"],
                "transfers": 0,
                "transfer_buffer_mins": 0,
                "fares": {"SL": 310, "3A": 840, "2A": 1220, "1A": 2050, "CC": 720},
                "comfort_rating": 4.6,
                "delay_risk": "low",
                "highlights": ["Overnight direct", "Arrives right at sunrise"],
            },
        ],
    },
]


def parse_and_validate_date(travel_date: str) -> tuple[date, str]:
    """Validate YYYY-MM-DD date string and ensure it is today or in the future."""
    try:
        parsed = datetime.strptime(travel_date.strip(), "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(
            f"Invalid travel date '{travel_date}'. Expected YYYY-MM-DD format."
        ) from exc

    today = date.today()
    if parsed < today:
        raise ValueError(
            f"Travel date '{travel_date}' is in the past. Please choose {today.isoformat()} or a future date."
        )
    return parsed, WEEKDAYS[parsed.weekday()]


def _hhmm_to_minutes(val: str) -> int:
    try:
        clean = val.split(" ")[0].strip()
        parts = clean.split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return 720


def _matches_time_window(hhmm: str, window: str) -> bool:
    if not window or window == "any":
        return True
    mins = _hhmm_to_minutes(hhmm)
    if window == "morning":
        return 5 * 60 <= mins < 12 * 60
    if window == "afternoon":
        return 12 * 60 <= mins < 17 * 60
    if window == "evening":
        return 17 * 60 <= mins < 21 * 60
    if window == "night":
        return mins >= 21 * 60 or mins < 5 * 60
    return True


def _fetch_authorized_provider(
    source_code: str,
    dest_code: str,
    travel_date: str,
    travellers: int,
    preferred_class: str,
) -> tuple[Optional[list[dict[str, Any]]], Optional[str]]:
    """
    Query an authorized Indian Railways partner REST API when RAILWAY_API_KEY and RAILWAY_API_URL are configured.
    Never scrapes IRCTC. Returns (normalized_trains, error_message).
    """
    if not settings.RAILWAY_API_KEY or not settings.RAILWAY_API_URL:
        return None, None

    headers: dict[str, str] = {"Accept": "application/json"}
    if settings.RAILWAY_API_HOST:
        headers["X-RapidAPI-Key"] = settings.RAILWAY_API_KEY
        headers["X-RapidAPI-Host"] = settings.RAILWAY_API_HOST
    else:
        headers["Authorization"] = f"Bearer {settings.RAILWAY_API_KEY}"
        headers["X-API-Key"] = settings.RAILWAY_API_KEY

    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                settings.RAILWAY_API_URL,
                params={
                    "fromStationCode": source_code,
                    "toStationCode": dest_code,
                    "dateOfJourney": travel_date,
                    "class": preferred_class,
                },
                headers=headers,
            )
            resp.raise_for_status()
            payload = resp.json()
    except httpx.TimeoutException:
        logger.warning("Authorized railway API timed out for %s -> %s", source_code, dest_code)
        return None, "Authorized railway provider timed out; showing clearly labelled demo mode."
    except Exception as exc:
        logger.warning("Authorized railway API error: %s", exc)
        return None, f"Authorized railway provider unavailable ({exc}); showing demo fallback."

    raw_list = (
        payload.get("data")
        or payload.get("trains")
        or payload.get("journeys")
        or (payload if isinstance(payload, list) else [])
    )
    if not isinstance(raw_list, list) or len(raw_list) == 0:
        return [], None

    now_iso = datetime.now(timezone.utc).isoformat()
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_list):
        if not isinstance(item, dict):
            continue
        train_no = str(item.get("train_number") or item.get("trainNumber") or "")
        train_name = str(item.get("train_name") or item.get("trainName") or "")
        if not train_no or not train_name:
            continue

        fare_raw = item.get("fare") or item.get("fare_per_person")
        fare_pp = float(fare_raw) if isinstance(fare_raw, (int, float)) and fare_raw > 0 else None
        total_fare = round(fare_pp * travellers, 2) if fare_pp is not None else None
        avail = item.get("availability") or item.get("availability_status")
        avail_str = str(avail) if avail else "Live availability unavailable"

        dur_mins = int(item.get("duration_minutes") or 0)
        dur_label = str(item.get("duration_label") or item.get("duration") or "")
        if not dur_label and dur_mins > 0:
            dur_label = f"{dur_mins // 60}h {dur_mins % 60:02d}m"

        normalized.append(
            {
                "id": f"rail-live-{idx + 1}-{train_no}",
                "mode": "train",
                "train_number": train_no,
                "train_name": train_name,
                "origin_station": str(item.get("from_station_name") or item.get("origin_station") or source_code),
                "origin_code": str(item.get("from_station_code") or source_code),
                "destination_station": str(item.get("to_station_name") or item.get("destination_station") or dest_code),
                "destination_code": str(item.get("to_station_code") or dest_code),
                "via": str(item.get("via") or "Scheduled corridor"),
                "travel_date": travel_date,
                "departure_time": str(item.get("from_std") or item.get("departure_time") or "Unavailable"),
                "arrival_time": str(item.get("to_sta") or item.get("arrival_time") or "Unavailable"),
                "duration_minutes": dur_mins,
                "duration_label": dur_label or "Unavailable",
                "running_days": item.get("run_days") or item.get("running_days") or [],
                "available_classes": item.get("class_type") or item.get("available_classes") or [preferred_class],
                "selected_class": preferred_class,
                "fare_per_person": fare_pp,
                "total_fare": total_fare,
                "currency": "INR",
                "all_class_fares": {},
                "transfers": int(item.get("transfers") or 0),
                "transfer_buffer_mins": int(item.get("transfer_buffer_mins") or 0),
                "availability": avail_str,
                "availability_status": avail_str,
                "comfort_rating": float(item.get("comfort_rating") or 4.2),
                "delay_risk": str(item.get("delay_risk") or "unknown"),
                "highlights": list(item.get("highlights") or ["Authorized provider schedule"]),
                "data_source": "authorized_rail_api",
                "verification_status": "live",
                "is_live": True,
                "is_bookable": bool(avail and "unavailable" not in avail_str.lower() and fare_pp is not None),
                "booking_url": item.get("booking_url"),
                "last_updated": now_iso,
            }
        )
    return normalized, None


def search_railways(
    source: str,
    destination: str,
    travel_date: str,
    travellers: int = 1,
    preferred_class: str = "3A",
    sort_by: str = "recommended",
    max_transfers: Optional[int] = None,
    max_budget: Optional[float] = None,
    preferred_departure_time: str = "any",
    journey_type: str = "all",
) -> dict[str, Any]:
    """
    Date-specific modular railway discovery.
    Queries configured authorized provider if available; otherwise serves clearly labelled demo mode
    without fabricating live seat availability.
    """
    if travellers < 1 or travellers > 20:
        raise ValueError("Passenger count must be between 1 and 20.")

    _, weekday = parse_and_validate_date(travel_date)
    src_l = source.strip().lower()
    dst_l = destination.strip().lower()
    cls_key = (
        preferred_class.upper()
        if preferred_class.upper() in {"SL", "3A", "2A", "1A", "CC"}
        else "3A"
    )

    src_city = lookup_city(source)
    dst_city = lookup_city(destination)
    src_code = src_city["code"] if src_city else source[:3].upper()
    dst_code = dst_city["code"] if dst_city else destination[:3].upper()

    now_iso = datetime.now(timezone.utc).isoformat()
    live_options, provider_error = _fetch_authorized_provider(
        source_code=src_code,
        dest_code=dst_code,
        travel_date=travel_date,
        travellers=travellers,
        preferred_class=cls_key,
    )

    if live_options is not None:
        options = live_options
        data_source = "authorized_rail_api"
        verification_status = "live"
        is_live = True
        notice = (
            f"Live railway schedules retrieved from authorized provider for {travel_date} ({weekday})."
            if options
            else f"No live trains found between {source} and {destination} on {travel_date}."
        )
    else:
        matched = None
        for entry in CURATED_RAIL_ROUTES:
            k_src, k_dst = entry["route_key"]
            if (k_src in src_l or (src_l == "mysuru" and k_src == "mysore")) and (
                k_dst in dst_l or (dst_l == "mysuru" and k_dst == "mysore")
            ):
                matched = entry["journeys"]
                break

        if matched is None:
            matched = _synthesize_route(source, destination)

        options = []
        skipped_non_running = 0
        for idx, j in enumerate(matched):
            running_days = j.get("running_days") or ALL_DAYS
            if weekday not in running_days:
                skipped_non_running += 1
                continue

            avail_classes = j.get("available_classes") or ["SL", "3A", "2A"]
            selected_cls = cls_key if cls_key in avail_classes else avail_classes[0]
            fare_pp = j["fares"].get(selected_cls, j["fares"].get("3A"))
            total_fare = fare_pp * travellers if fare_pp is not None else None

            options.append(
                {
                    "id": f"rail-{idx + 1}-{j['train_number']}",
                    "mode": "train",
                    "train_number": j["train_number"],
                    "train_name": j["train_name"],
                    "origin_station": j["origin_station"],
                    "origin_code": j.get("origin_code", src_code),
                    "destination_station": j["destination_station"],
                    "destination_code": j.get("destination_code", dst_code),
                    "via": j["via"],
                    "travel_date": travel_date,
                    "travel_weekday": weekday,
                    "departure_time": j["departure_time"],
                    "arrival_time": j["arrival_time"],
                    "duration_minutes": j["duration_minutes"],
                    "duration_label": j["duration_label"],
                    "running_days": running_days,
                    "available_classes": avail_classes,
                    "selected_class": selected_cls,
                    "fare_per_person": fare_pp,
                    "total_fare": total_fare,
                    "currency": "INR",
                    "all_class_fares": j["fares"],
                    "transfers": j["transfers"],
                    "transfer_buffer_mins": j["transfer_buffer_mins"],
                    "availability": "Live availability unavailable (Demo Mode)",
                    "availability_status": "Live availability unavailable",
                    "comfort_rating": j["comfort_rating"],
                    "delay_risk": j["delay_risk"],
                    "highlights": j["highlights"],
                    "data_source": "simulated_irctc_demo",
                    "verification_status": "simulated",
                    "is_live": False,
                    "is_bookable": False,
                    "booking_url": None,
                    "last_updated": now_iso,
                }
            )

        data_source = "simulated_irctc_demo"
        verification_status = "simulated"
        is_live = False
        notice = provider_error or (
            f"Demo mode active for {travel_date} ({weekday}): RAILWAY_API_KEY / RAILWAY_API_URL not configured. "
            "No live IRCTC scraping performed; live seat availability is unavailable."
        )
        if skipped_non_running > 0:
            notice += f" ({skipped_non_running} train(s) excluded because they do not operate on {weekday}.)"

    # Apply filters cleanly
    filtered: list[dict[str, Any]] = []
    for opt in options:
        if max_transfers is not None and opt["transfers"] > max_transfers:
            continue
        if journey_type == "direct" and opt["transfers"] > 0:
            continue
        if journey_type == "connecting" and opt["transfers"] == 0:
            continue
        if max_budget is not None and opt["total_fare"] is not None and opt["total_fare"] > max_budget:
            continue
        if not _matches_time_window(opt["departure_time"], preferred_departure_time):
            continue
        filtered.append(opt)

    # Sort
    if sort_by in {"cheapest", "lowest_fare"}:
        filtered.sort(key=lambda x: (x["fare_per_person"] is None, x["fare_per_person"] or 10**9))
    elif sort_by in {"fastest", "duration"}:
        filtered.sort(key=lambda x: x["duration_minutes"])
    elif sort_by == "departure_time":
        filtered.sort(key=lambda x: _hhmm_to_minutes(x["departure_time"]))
    elif sort_by == "arrival_time":
        filtered.sort(key=lambda x: _hhmm_to_minutes(x["arrival_time"]))
    elif sort_by == "fewest_transfers":
        filtered.sort(key=lambda x: (x["transfers"], x["duration_minutes"]))
    else:
        filtered.sort(
            key=lambda x: (
                -x["comfort_rating"],
                x["transfers"],
                x["fare_per_person"] or 10**9,
            )
        )

    return {
        "source": source,
        "destination": destination,
        "travel_date": travel_date,
        "travel_weekday": weekday,
        "travellers": travellers,
        "preferred_class": cls_key,
        "data_source": data_source,
        "verification_status": verification_status,
        "is_live": is_live,
        "last_updated": now_iso,
        "provider_error": provider_error,
        "notice": notice,
        "journeys": filtered,
    }


def _synthesize_route(source: str, destination: str) -> list[dict[str, Any]]:
    src_city = lookup_city(source)
    dst_city = lookup_city(destination)
    if src_city and dst_city:
        dist = max(
            120.0,
            haversine_km(src_city["lat"], src_city["lon"], dst_city["lat"], dst_city["lon"]),
        )
        src_station = f"{src_city['station']} ({src_city['code']})"
        src_code = src_city["code"]
        dst_station = f"{dst_city['station']} ({dst_city['code']})"
        dst_code = dst_city["code"]
    else:
        dist = 650.0
        src_station = f"{source.title()} Jn"
        src_code = source[:3].upper()
        dst_station = f"{destination.title()} Central"
        dst_code = destination[:3].upper()

    direct_mins = int((dist / 58.0) * 60)
    indirect_mins = int(direct_mins * 1.25)

    def _compute_arrival(dep_hhmm: str, mins: int) -> str:
        dh, dm = (int(x) for x in dep_hhmm.split(":"))
        total = dh * 60 + dm + mins
        day_shift = total // (24 * 60)
        rem = total % (24 * 60)
        base = f"{rem // 60:02d}:{rem % 60:02d}"
        return f"{base} (+{day_shift}d)" if day_shift > 0 else base

    base_sl = max(250, int(dist * 0.65))
    base_3a = max(680, int(dist * 1.65))
    base_2a = max(1050, int(dist * 2.45))

    return [
        {
            "train_number": "12791",
            "train_name": f"{source.title()}–{destination.title()} Superfast Express",
            "origin_station": src_station,
            "origin_code": src_code,
            "destination_station": dst_station,
            "destination_code": dst_code,
            "via": "Direct Express Corridor",
            "departure_time": "18:15",
            "arrival_time": _compute_arrival("18:15", direct_mins),
            "duration_minutes": direct_mins,
            "duration_label": f"{direct_mins // 60}h {direct_mins % 60:02d}m",
            "running_days": ALL_DAYS,
            "available_classes": ["SL", "3A", "2A", "1A"],
            "transfers": 0,
            "transfer_buffer_mins": 0,
            "fares": {
                "SL": base_sl,
                "3A": base_3a,
                "2A": base_2a,
                "1A": int(base_2a * 1.65),
                "CC": int(base_3a * 0.85),
            },
            "comfort_rating": 4.5,
            "delay_risk": "low",
            "highlights": ["Direct connection", "Minimal transfer friction"],
        },
        {
            "train_number": "17405",
            "train_name": f"{source.title()}–{destination.title()} Economy Connector",
            "origin_station": src_station,
            "origin_code": src_code,
            "destination_station": dst_station,
            "destination_code": dst_code,
            "via": "1 Junction Transfer",
            "departure_time": "11:10",
            "arrival_time": _compute_arrival("11:10", indirect_mins),
            "duration_minutes": indirect_mins,
            "duration_label": f"{indirect_mins // 60}h {indirect_mins % 60:02d}m",
            "running_days": ALL_DAYS,
            "available_classes": ["SL", "3A", "2A"],
            "transfers": 1,
            "transfer_buffer_mins": 65,
            "fares": {
                "SL": int(base_sl * 0.85),
                "3A": int(base_3a * 0.88),
                "2A": int(base_2a * 0.9),
                "1A": int(base_2a * 1.5),
                "CC": int(base_3a * 0.78),
            },
            "comfort_rating": 3.7,
            "delay_risk": "moderate",
            "highlights": ["Lower demo fare", "1 planned transfer"],
        },
    ]
