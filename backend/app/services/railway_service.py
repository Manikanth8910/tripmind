import logging
from datetime import date, datetime, timezone
from typing import Any, Optional
import httpx

from app.core.config import get_settings
from app.services.geo_service import haversine_km, lookup_city
from app.services.rail_corridors import (
    ALL_DAYS,
    CURATED_RAIL_ROUTES,
    DESTINATION_RAIL_PROFILES,
)

logger = logging.getLogger(__name__)
settings = get_settings()

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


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


def _canonical_rail_key(place: str) -> str:
    txt = place.strip().lower()
    if "araku" in txt:
        return "araku"
    if "visakhapatnam" in txt or "vizag" in txt or txt == "vskp":
        return "visakhapatnam"
    if "mysuru" in txt or "mysore" in txt:
        return "mysore"
    if "bengaluru" in txt or "bangalore" in txt or txt in {"sbc", "ypr", "smvb"}:
        return "bengaluru"
    if "hyderabad" in txt or "secunderabad" in txt or "kacheguda" in txt or txt in {"sc", "hyb", "kcg"}:
        return "hyderabad"
    if "kolkata" in txt or "howrah" in txt or "sealdah" in txt or txt in {"hwh", "sdah"}:
        return "kolkata"
    if "chennai" in txt or txt in {"mas", "ms"}:
        return "chennai"
    if "delhi" in txt or txt in {"ndls", "nzm"}:
        return "delhi"
    if "mumbai" in txt or txt in {"csmt", "mmct", "bdts"}:
        return "mumbai"
    if "alappuzha" in txt or "alleppey" in txt:
        return "alleppey"
    return txt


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

        transfers_val = int(item.get("transfers") or 0)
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
                "via": str(item.get("via") or ("Direct" if transfers_val == 0 else "Connecting corridor")),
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
                "transfers": transfers_val,
                "transfer_buffer_mins": int(item.get("transfer_buffer_mins") or 0),
                "direct_rail_available": transfers_val == 0,
                "corridor_verified": True,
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


def _match_curated_corridor(source: str, destination: str) -> Optional[dict[str, Any]]:
    src_k = _canonical_rail_key(source)
    dst_k = _canonical_rail_key(destination)
    for entry in CURATED_RAIL_ROUTES:
        k_src, k_dst = entry["route_key"]
        src_aliases = {k_src, *entry.get("aliases_src", ())}
        dst_aliases = {k_dst, *entry.get("aliases_dst", ())}
        src_ok = src_k in src_aliases or any(a in src_k for a in src_aliases)
        dst_ok = dst_k in dst_aliases or any(a in dst_k for a in dst_aliases)
        if src_ok and dst_ok:
            return entry
    return None


def _build_honest_gateway_fallback(
    source: str,
    destination: str,
) -> tuple[list[dict[str, Any]], bool, str]:
    """
    Honest fallback when an exact origin->destination timetable entry is not curated.
    Never invents fake 5-digit IRCTC train numbers or fake direct trains.
    """
    src_k = _canonical_rail_key(source)
    dst_k = _canonical_rail_key(destination)
    src_city = lookup_city(src_k) or lookup_city(source)
    dst_city = lookup_city(dst_k) or lookup_city(destination)
    dst_profile = DESTINATION_RAIL_PROFILES.get(dst_k, {})

    if src_city and dst_city:
        dist = max(
            120.0,
            haversine_km(src_city["lat"], src_city["lon"], dst_city["lat"], dst_city["lon"]),
        )
        src_station = f"{src_city['station']} ({src_city['code']})"
        src_code = src_city["code"]
        dst_code = dst_profile.get("code") or dst_city["code"]
        nearest_railhead = dst_profile.get("nearest_railhead") or f"{dst_city['station']} ({dst_code})"
    else:
        dist = 650.0
        src_station = f"{source.strip().title()} Jn"
        src_code = source.strip()[:3].upper()
        dst_code = dst_profile.get("code") or destination.strip()[:3].upper()
        nearest_railhead = dst_profile.get("nearest_railhead") or f"{destination.strip().title()} Gateway ({dst_code})"

    est_mins = int((dist / 54.0) * 60) + 90
    base_sl = max(320, int(dist * 0.72))
    base_3a = max(840, int(dist * 1.78))
    base_2a = max(1240, int(dist * 2.58))

    connectivity_note = dst_profile.get("direct_mainline_note") or (
        f"No direct mainline train is verified between {source.strip()} and {destination.strip()} in the curated offline timetable. "
        f"Nearest railhead: {nearest_railhead}. Configure RAILWAY_API_KEY / RAILWAY_API_URL for live point-to-point schedules."
    )

    via_label = f"Connect via {nearest_railhead}"
    option = {
        "train_number": f"Via {dst_code}",
        "train_name": f"Connecting Rail Estimate via {nearest_railhead}",
        "origin_station": src_station,
        "origin_code": src_code,
        "destination_station": nearest_railhead,
        "destination_code": dst_code,
        "via": via_label,
        "departure_time": "Unavailable",
        "arrival_time": "Unavailable",
        "duration_minutes": est_mins,
        "duration_label": f"~{est_mins // 60}h {est_mins % 60:02d}m (est.)",
        "running_days": ALL_DAYS,
        "available_classes": ["SL", "3A", "2A"],
        "transfers": 1,
        "transfer_buffer_mins": 60,
        "fares": {
            "SL": base_sl,
            "3A": base_3a,
            "2A": base_2a,
            "1A": int(base_2a * 1.6),
            "CC": int(base_3a * 0.85),
        },
        "comfort_rating": 3.8,
        "delay_risk": "moderate",
        "direct_rail_available": False,
        "rail_connectivity_note": connectivity_note,
        "highlights": [
            "No direct train verified offline",
            f"Nearest railhead: {nearest_railhead}",
            "Configure RAILWAY_API_KEY for live IRCTC timetables",
        ],
    }
    return [option], False, connectivity_note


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
    Queries configured authorized provider if available; otherwise serves verified real-world
    corridors and multi-leg junction connections in clearly labelled demo mode, never fabricating
    fake direct trains or fake IRCTC train numbers.
    """
    if travellers < 1 or travellers > 20:
        raise ValueError("Passenger count must be between 1 and 20.")

    _, weekday = parse_and_validate_date(travel_date)
    src_k = _canonical_rail_key(source)
    dst_k = _canonical_rail_key(destination)
    cls_key = (
        preferred_class.upper()
        if preferred_class.upper() in {"SL", "3A", "2A", "1A", "CC"}
        else "3A"
    )

    src_city = lookup_city(src_k) or lookup_city(source)
    dst_city = lookup_city(dst_k) or lookup_city(destination)
    src_code = src_city["code"] if src_city else source.strip()[:3].upper()
    dst_code = dst_city["code"] if dst_city else destination.strip()[:3].upper()

    dst_profile = DESTINATION_RAIL_PROFILES.get(dst_k, {})
    now_iso = datetime.now(timezone.utc).isoformat()
    live_options, provider_error = _fetch_authorized_provider(
        source_code=src_code,
        dest_code=dst_code,
        travel_date=travel_date,
        travellers=travellers,
        preferred_class=cls_key,
    )

    direct_rail_available = True
    rail_connectivity_note = ""

    if live_options is not None:
        options = live_options
        data_source = "authorized_rail_api"
        verification_status = "live"
        is_live = True
        direct_rail_available = any(o.get("transfers", 0) == 0 for o in options)
        notice = (
            f"Live railway schedules retrieved from authorized provider for {travel_date} ({weekday})."
            if options
            else f"No live direct trains found between {source} and {destination} on {travel_date}."
        )
    else:
        corridor = _match_curated_corridor(source, destination)
        if corridor is not None:
            matched = corridor["journeys"]
            direct_rail_available = bool(corridor.get("direct_rail_available", True))
            rail_connectivity_note = corridor.get("rail_connectivity_note", "")
        else:
            matched, direct_rail_available, rail_connectivity_note = _build_honest_gateway_fallback(
                source, destination
            )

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
            if fare_pp is None and j["fares"]:
                fare_pp = next(iter(j["fares"].values()))
            total_fare = fare_pp * travellers if fare_pp is not None else None

            opt_direct = j.get("direct_rail_available", direct_rail_available and j["transfers"] == 0)
            options.append(
                {
                    "id": f"rail-{idx + 1}-{j['train_number'].replace(' ', '')}",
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
                    "direct_rail_available": opt_direct,
                    "rail_connectivity_note": j.get("rail_connectivity_note") or rail_connectivity_note,
                    "nearest_railhead": dst_profile.get("nearest_railhead"),
                    "legs": j.get("legs") or [],
                    "corridor_verified": True,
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
        base_notice = provider_error or (
            f"Demo mode active for {travel_date} ({weekday}): RAILWAY_API_KEY / RAILWAY_API_URL not configured. "
            "Schedules reflect researched corridors; live seat availability is unavailable."
        )
        if rail_connectivity_note:
            notice = f"{rail_connectivity_note} {base_notice}"
        else:
            notice = base_notice
        if skipped_non_running > 0:
            notice += f" ({skipped_non_running} service(s) excluded because they do not run on {weekday}.)"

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
        "direct_rail_available": direct_rail_available,
        "rail_connectivity_note": rail_connectivity_note,
        "nearest_railhead": dst_profile.get("nearest_railhead"),
        "data_source": data_source,
        "verification_status": verification_status,
        "is_live": is_live,
        "last_updated": now_iso,
        "provider_error": provider_error,
        "notice": notice,
        "journeys": filtered,
    }
