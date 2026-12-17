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


CITY_TERMINAL_CODES: dict[str, list[str]] = {
    "hyderabad": ["SC", "KCG", "HYB"],
    "bengaluru": ["SBC", "YPR", "SMVB"],
    "bangalore": ["SBC", "YPR", "SMVB"],
    "mysore": ["MYS"],
    "chennai": ["MAS", "MS", "TBM"],
    "delhi": ["NDLS", "NZM", "DLI"],
    "mumbai": ["CSMT", "MMCT", "LTT", "BDTS"],
    "kolkata": ["HWH", "SDAH", "KOAA"],
    "visakhapatnam": ["VSKP"],
    "araku": ["ARK"],
    "pune": ["PUNE"],
    "goa": ["MAO", "VSG"],
    "kochi": ["ERS", "ERN"],
    "aluva": ["AWY"],
    "coimbatore": ["CBE"],
    "jaipur": ["JP"],
    "varanasi": ["BSB"],
    "agartala": ["AGTL"],
    "kanyakumari": ["CAPE"],
}


def _estimate_fares_from_distance(distance_km: float, train_type: str = "") -> tuple[list[str], dict[str, int]]:
    dist = max(120.0, float(distance_km or 350.0))
    tl = (train_type or "").lower()
    if "vande bharat" in tl or "shatabdi" in tl:
        cc = max(650, int(dist * 2.15))
        ec = max(1250, int(dist * 4.05))
        return ["CC", "EC"], {"CC": cc, "EC": ec, "3A": cc}
    if "rajdhani" in tl or "tejas" in tl:
        a3 = max(1450, int(dist * 2.35))
        a2 = max(2100, int(dist * 3.35))
        a1 = max(3450, int(dist * 5.2))
        return ["3A", "2A", "1A"], {"3A": a3, "2A": a2, "1A": a1}
    if "passenger" in tl or "vistadome" in tl:
        sl = max(120, int(dist * 0.55))
        cc = max(380, int(dist * 1.45))
        return ["SL", "CC", "3A"], {"SL": sl, "CC": cc, "3A": max(480, cc)}
    mult = 1.08 if "superfast" in tl or "sf" in tl else 1.0
    sl = max(240, int(dist * 0.72 * mult))
    a3 = max(690, int(dist * 1.78 * mult))
    a2 = max(1050, int(dist * 2.58 * mult))
    a1 = max(1750, int(dist * 4.15 * mult))
    return ["SL", "3A", "2A", "1A"], {"SL": sl, "3A": a3, "2A": a2, "1A": a1}


def _resolve_station_candidates(client: httpx.Client, place: str, default_code: str, headers: dict[str, str], is_railradar: bool, base_url: str) -> list[str]:
    clean = place.strip()
    if clean.isalpha() and 2 <= len(clean) <= 5 and clean.isupper():
        return [clean]
    canon = _canonical_rail_key(clean)
    if canon in CITY_TERMINAL_CODES:
        return CITY_TERMINAL_CODES[canon]
    if is_railradar and len(clean) >= 2:
        try:
            r = client.get(f"{base_url}/stations/search", params={"q": clean}, headers=headers)
            if r.status_code == 200:
                rows = (r.json() or {}).get("data") or []
                codes = [str(row.get("code") or "").upper() for row in rows[:3] if row.get("code")]
                if codes:
                    return codes
        except Exception:
            pass
    return [default_code] if default_code else []


def _normalize_railradar_items(
    raw_items: list[dict[str, Any]],
    travel_date: str,
    weekday: str,
    travellers: int,
    preferred_class: str,
) -> list[dict[str, Any]]:
    now_iso = datetime.now(timezone.utc).isoformat()
    out: list[dict[str, Any]] = []
    seen_nums: set[str] = set()
    for idx, entry in enumerate(raw_items):
        if not isinstance(entry, dict):
            continue
        tr = entry.get("train") if isinstance(entry.get("train"), dict) else entry
        frm = entry.get("from") if isinstance(entry.get("from"), dict) else {}
        to = entry.get("to") if isinstance(entry.get("to"), dict) else {}

        train_no = str(tr.get("number") or tr.get("trainNumber") or "")
        train_name = str(tr.get("name") or tr.get("trainName") or "")
        if not train_no or not train_name or train_no in seen_nums:
            continue
        seen_nums.add(train_no)

        train_type = str(tr.get("type") or "")
        dist_km = float(entry.get("distance") or 0.0)
        dur_mins = int(entry.get("duration") or 0)
        dur_label = f"{dur_mins // 60}h {dur_mins % 60:02d}m" if dur_mins > 0 else "Unavailable"

        from_day = int(frm.get("day") or 1)
        to_day = int(to.get("day") or from_day)
        day_diff = max(0, to_day - from_day)
        dep_time = str(frm.get("departure") or "Unavailable")
        raw_arr = str(to.get("arrival") or "Unavailable")
        arr_time = f"{raw_arr} (+{day_diff}d)" if day_diff > 0 and raw_arr != "Unavailable" else raw_arr

        run_days_raw = tr.get("runDays") or []
        run_days_list = [str(d)[:3].title() for d in run_days_raw] if isinstance(run_days_raw, list) else ALL_DAYS

        avail_classes, fares = _estimate_fares_from_distance(dist_km, train_type)
        selected_cls = preferred_class if preferred_class in avail_classes else avail_classes[0]
        fare_pp = fares.get(selected_cls, next(iter(fares.values())))
        total_fare = round(fare_pp * travellers, 2)

        live_info = entry.get("live") if isinstance(entry.get("live"), dict) else {}
        live_delay = int(live_info.get("delayMinutes") or 0)
        live_type = str(live_info.get("type") or "")
        if live_type and live_type not in {"not-running", "none"} and live_delay > 0:
            avail_status = f"Live via RailRadar · Running +{live_delay}m late · Seats on IRCTC"
        else:
            avail_status = "Live RailRadar timetable verified · Check seat availability on IRCTC"

        halts = entry.get("totalHaltsBetween")
        highlights = [h for h in [
            train_type or "Indian Railways Live Timetable",
            f"{int(round(dist_km))} km route" if dist_km > 0 else None,
            f"{halts} intermediate halts" if isinstance(halts, int) else None,
            "Live RailRadar feed",
        ] if h]

        from_name = str(frm.get("name") or frm.get("code") or "")
        from_code = str(frm.get("code") or "")
        to_name = str(to.get("name") or to.get("code") or "")
        to_code = str(to.get("code") or "")

        out.append(
            {
                "id": f"railradar-{idx + 1}-{train_no}",
                "mode": "train",
                "train_number": train_no,
                "train_name": train_name,
                "origin_station": f"{from_name} ({from_code})" if from_code and from_code not in from_name else from_name,
                "origin_code": from_code,
                "destination_station": f"{to_name} ({to_code})" if to_code and to_code not in to_name else to_name,
                "destination_code": to_code,
                "via": "Direct Rail Corridor (RailRadar)",
                "travel_date": travel_date,
                "travel_weekday": weekday,
                "departure_time": dep_time,
                "arrival_time": arr_time,
                "duration_minutes": dur_mins,
                "duration_label": dur_label,
                "running_days": run_days_list,
                "available_classes": avail_classes,
                "selected_class": selected_cls,
                "fare_per_person": fare_pp,
                "total_fare": total_fare,
                "currency": "INR",
                "all_class_fares": fares,
                "transfers": 0,
                "transfer_buffer_mins": 0,
                "direct_rail_available": True,
                "corridor_verified": True,
                "availability": avail_status,
                "availability_status": avail_status,
                "comfort_rating": 4.6 if "rajdhani" in train_type.lower() or "vande" in train_type.lower() else 4.3,
                "delay_risk": "high" if live_delay >= 45 else ("moderate" if live_delay >= 15 else "low"),
                "highlights": highlights,
                "data_source": "railradar_api",
                "verification_status": "live",
                "is_live": True,
                "is_bookable": False,
                "booking_url": None,
                "last_updated": now_iso,
            }
        )
    return out


def _fetch_authorized_provider(
    source: str,
    destination: str,
    source_code: str,
    dest_code: str,
    travel_date: str,
    weekday: str,
    travellers: int,
    preferred_class: str,
) -> tuple[Optional[list[dict[str, Any]]], Optional[str], str]:
    """
    Query RailRadar (api.railradar.in/v1) or another authorized Indian Railways REST API
    when RAILWAY_API_KEY and RAILWAY_API_URL are configured. Never scrapes IRCTC.
    Returns (normalized_trains, error_message, data_source).
    """
    if not settings.RAILWAY_API_KEY or not settings.RAILWAY_API_URL:
        return None, None, "simulated_irctc_demo"

    api_url = settings.RAILWAY_API_URL.rstrip("/")
    is_railradar = "railradar" in api_url.lower()

    headers: dict[str, str] = {"Accept": "application/json"}
    if settings.RAILWAY_API_HOST:
        headers["X-RapidAPI-Key"] = settings.RAILWAY_API_KEY
        headers["X-RapidAPI-Host"] = settings.RAILWAY_API_HOST
    else:
        headers["Authorization"] = f"Bearer {settings.RAILWAY_API_KEY}"
        headers["X-Api-Key"] = settings.RAILWAY_API_KEY

    if is_railradar:
        base_v1 = api_url if api_url.endswith("/v1") else f"{api_url}/v1"
        raw_railradar_trains: list[dict[str, Any]] = []
        try:
            with httpx.Client(timeout=8.0) as client:
                src_codes = _resolve_station_candidates(client, source, source_code, headers, True, base_v1)
                dst_codes = _resolve_station_candidates(client, destination, dest_code, headers, True, base_v1)
                pairs: list[tuple[str, str]] = []
                for sc in src_codes[:3]:
                    for dc in dst_codes[:2]:
                        if sc != dc and (sc, dc) not in pairs:
                            pairs.append((sc, dc))
                for sc, dc in pairs[:4]:
                    resp = client.get(
                        f"{base_v1}/trains/between/{sc}/{dc}",
                        params={"date": travel_date, "live": "true"},
                        headers=headers,
                    )
                    if resp.status_code == 404:
                        continue
                    resp.raise_for_status()
                    body = resp.json() or {}
                    trains = ((body.get("data") or {}).get("trains")) or []
                    if isinstance(trains, list) and trains:
                        raw_railradar_trains.extend(trains)
        except httpx.TimeoutException:
            logger.warning("RailRadar API timed out for %s -> %s", source, destination)
            return None, "RailRadar live provider timed out; showing verified fallback corridors.", "simulated_irctc_demo"
        except Exception as exc:
            logger.warning("RailRadar API error: %s", exc)
            return None, f"RailRadar provider error ({exc}); showing verified fallback corridors.", "simulated_irctc_demo"

        normalized = _normalize_railradar_items(
            raw_railradar_trains,
            travel_date=travel_date,
            weekday=weekday,
            travellers=travellers,
            preferred_class=preferred_class,
        )
        return normalized, None, "railradar_api"

    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                api_url,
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
        return None, "Authorized railway provider timed out; showing clearly labelled demo mode.", "simulated_irctc_demo"
    except Exception as exc:
        logger.warning("Authorized railway API error: %s", exc)
        return None, f"Authorized railway provider unavailable ({exc}); showing demo fallback.", "simulated_irctc_demo"

    raw_list = (
        payload.get("data")
        or payload.get("trains")
        or payload.get("journeys")
        or (payload if isinstance(payload, list) else [])
    )
    if not isinstance(raw_list, list) or len(raw_list) == 0:
        return [], None, "authorized_rail_api"

    now_iso = datetime.now(timezone.utc).isoformat()
    normalized: list[dict[str, Any]] = []
    for idx, raw_item in enumerate(raw_list):
        if not isinstance(raw_item, dict):
            continue
        item = dict(raw_item)
        if isinstance(raw_item.get("train_base"), dict):
            item = {**raw_item, **raw_item["train_base"]}
        train_no = str(
            item.get("train_number")
            or item.get("trainNumber")
            or item.get("trainNo")
            or item.get("train_no")
            or ""
        )
        train_name = str(
            item.get("train_name")
            or item.get("trainName")
            or ""
        )
        if not train_no or not train_name:
            continue

        fare_raw = item.get("fare") or item.get("fare_per_person")
        fare_pp = float(fare_raw) if isinstance(fare_raw, (int, float)) and fare_raw > 0 else None
        total_fare = round(fare_pp * travellers, 2) if fare_pp is not None else None
        avail = item.get("availability") or item.get("availability_status") or item.get("current_status")
        avail_str = str(avail) if avail else "Live availability unavailable"

        dur_mins = int(item.get("duration_minutes") or 0)
        dur_label = str(item.get("duration_label") or item.get("duration") or item.get("travel_time") or "")
        if not dur_label and dur_mins > 0:
            dur_label = f"{dur_mins // 60}h {dur_mins % 60:02d}m"

        run_days_raw = item.get("run_days") or item.get("running_days") or []
        if isinstance(run_days_raw, dict):
            run_days_list = [str(k)[:3].title() for k, v in run_days_raw.items() if v]
        elif isinstance(run_days_raw, list):
            run_days_list = [str(d) for d in run_days_raw]
        else:
            run_days_list = []

        transfers_val = int(item.get("transfers") or 0)
        normalized.append(
            {
                "id": f"rail-live-{idx + 1}-{train_no}",
                "mode": "train",
                "train_number": train_no,
                "train_name": train_name,
                "origin_station": str(
                    item.get("from_station_name")
                    or item.get("from_stn_name")
                    or item.get("origin_station")
                    or source_code
                ),
                "origin_code": str(item.get("from_station_code") or item.get("from_stn_code") or source_code),
                "destination_station": str(
                    item.get("to_station_name")
                    or item.get("to_stn_name")
                    or item.get("destination_station")
                    or dest_code
                ),
                "destination_code": str(item.get("to_station_code") or item.get("to_stn_code") or dest_code),
                "via": str(item.get("via") or ("Direct" if transfers_val == 0 else "Connecting corridor")),
                "travel_date": travel_date,
                "departure_time": str(
                    item.get("from_std")
                    or item.get("from_time")
                    or item.get("depTime")
                    or item.get("departure_time")
                    or "Unavailable"
                ),
                "arrival_time": str(
                    item.get("to_sta")
                    or item.get("to_time")
                    or item.get("arrTime")
                    or item.get("arrival_time")
                    or "Unavailable"
                ),
                "duration_minutes": dur_mins,
                "duration_label": dur_label or "Unavailable",
                "running_days": run_days_list,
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
    return normalized, None, "authorized_rail_api"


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
    live_options, provider_error, live_source = _fetch_authorized_provider(
        source=source,
        destination=destination,
        source_code=src_code,
        dest_code=dst_code,
        travel_date=travel_date,
        weekday=weekday,
        travellers=travellers,
        preferred_class=cls_key,
    )

    direct_rail_available = True
    rail_connectivity_note = ""

    if live_options is not None and len(live_options) > 0:
        options = live_options
        data_source = live_source
        verification_status = "live"
        is_live = True
        direct_rail_available = any(o.get("transfers", 0) == 0 for o in options)
        provider_label = "RailRadar Live API" if live_source == "railradar_api" else "authorized railway provider"
        notice = (
            f"Live timetables verified via {provider_label} for {travel_date} ({weekday}). "
            "Check IRCTC portal for live quota/RAC seat counts before payment."
        )
    else:
        corridor = _match_curated_corridor(source, destination)
        if corridor is not None:
            matched = corridor["journeys"]
            direct_rail_available = bool(corridor.get("direct_rail_available", True))
            rail_connectivity_note = corridor.get("rail_connectivity_note", "")
        elif live_options is not None:
            matched, direct_rail_available, rail_connectivity_note = _build_honest_gateway_fallback(
                source, destination
            )
            rail_connectivity_note = (
                rail_connectivity_note
                or f"Live RailRadar found no direct mainline train between {source} and {destination}; showing railhead transfer guidance."
            )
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


def fetch_live_train_delay_status(train_number: str, travel_date: str) -> dict[str, Any]:
    """
    Query authorized live train running status if RAILWAY_API_KEY and RAILWAY_LIVE_STATUS_URL
    are configured. Returns an honest unchecked status when keys are absent.
    """
    clean_no = "".join(ch for ch in (train_number or "") if ch.isdigit()) or (train_number or "").strip()
    if not clean_no or not settings.RAILWAY_API_KEY or not settings.RAILWAY_LIVE_STATUS_URL:
        return {
            "checked": False,
            "is_live": False,
            "delay_minutes": 0,
            "status": "unchecked",
            "source": "demo_monitor",
            "note": "Configure RAILWAY_API_KEY + RAILWAY_LIVE_STATUS_URL for live NTES/IRCTC running delay telemetry.",
        }

    headers: dict[str, str] = {"Accept": "application/json"}
    if settings.RAILWAY_API_HOST:
        headers["X-RapidAPI-Key"] = settings.RAILWAY_API_KEY
        headers["X-RapidAPI-Host"] = settings.RAILWAY_API_HOST
    else:
        headers["Authorization"] = f"Bearer {settings.RAILWAY_API_KEY}"
        headers["X-Api-Key"] = settings.RAILWAY_API_KEY

    live_base = settings.RAILWAY_LIVE_STATUS_URL.rstrip("/")
    is_railradar = "railradar" in live_base.lower()

    try:
        with httpx.Client(timeout=8.0) as client:
            if is_railradar:
                url = (
                    f"{live_base}/trains/{clean_no}/live"
                    if not live_base.endswith("/trains")
                    else f"{live_base}/{clean_no}/live"
                )
                params = {"date": travel_date} if travel_date else {}
                resp = client.get(url, params=params, headers=headers)
            else:
                resp = client.get(
                    live_base,
                    params={"trainNo": clean_no, "startDay": "0", "date": travel_date},
                    headers=headers,
                )
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        logger.warning("Live train status API error for %s: %s", clean_no, exc)
        return {
            "checked": False,
            "is_live": False,
            "delay_minutes": 0,
            "status": "provider_error",
            "source": "live_rail_api",
            "note": f"Live train status check failed ({exc}).",
        }

    data = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(data, dict):
        data = {}
    delay_raw = (
        data.get("delayMinutes")
        if data.get("delayMinutes") is not None
        else data.get("delay")
        or data.get("delay_minutes")
        or data.get("late_mins")
        or data.get("delayInMinutes")
        or 0
    )
    try:
        delay_mins = max(0, int(float(delay_raw)))
    except Exception:
        delay_mins = 0
    status_str = str(data.get("status", "")).lower()
    cancelled = bool(data.get("is_cancelled") or data.get("cancelled") or "cancel" in status_str)
    status_val = "cancelled" if cancelled else ("delayed" if delay_mins >= 15 else "on_time")
    curr_loc = (data.get("currentLocation") or {}).get("stationName") if isinstance(data.get("currentLocation"), dict) else None
    next_halt = (data.get("nextHalt") or {}).get("stationName") if isinstance(data.get("nextHalt"), dict) else None
    loc_summary = f" (Current: {curr_loc}, Next: {next_halt})" if curr_loc else ""
    note = str(data.get("current_location_info") or data.get("title") or data.get("status_note") or "")
    return {
        "checked": True,
        "is_live": True,
        "delay_minutes": delay_mins,
        "status": status_val,
        "source": "railradar_live_api" if is_railradar else "live_rail_api",
        "note": note or (
            f"Train #{clean_no} cancelled on live feed{loc_summary}"
            if cancelled
            else f"Train #{clean_no} running +{delay_mins}m late{loc_summary}"
            if delay_mins >= 15
            else f"Train #{clean_no} running on schedule{loc_summary}"
        ),
    }
