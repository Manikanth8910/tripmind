import logging
import re
from datetime import datetime, timezone
from typing import Any, Optional
import httpx

from app.core.config import get_settings
from app.services.geo_service import haversine_km, lookup_city
from app.services.railway_service import parse_and_validate_date

logger = logging.getLogger(__name__)
settings = get_settings()

AIRPORT_BY_IATA = {
    "HYD": "Rajiv Gandhi Intl Airport (HYD)",
    "MYQ": "Mysuru Airport (MYQ)",
    "BLR": "Kempegowda Intl Airport (BLR)",
    "CJB": "Coimbatore Intl Airport (CJB)",
    "JAI": "Jaipur Intl Airport (JAI)",
    "GOI": "Dabolim Goa Airport (GOI)",
    "COK": "Cochin Intl Airport (COK)",
    "KUU": "Kullu Manali Airport (KUU)",
    "UDR": "Maharana Pratap Airport (UDR)",
    "VDY": "Jindal Vijayanagar Airport (VDY)",
    "PNY": "Puducherry Airport (PNY)",
    "MAA": "Chennai Intl Airport (MAA)",
    "DEL": "Indira Gandhi Intl Airport (DEL)",
    "BOM": "Chhatrapati Shivaji Maharaj Intl Airport (BOM)",
    "CCU": "Netaji Subhas Chandra Bose Intl Airport (CCU)",
    "TRV": "Thiruvananthapuram Intl Airport (TRV)",
    "VTZ": "Visakhapatnam Airport (VTZ)",
    "IXM": "Madurai Airport (IXM)",
    "IXC": "Chandigarh Intl Airport (IXC)",
    "IXB": "Bagdogra Airport (IXB)",
    "DED": "Jolly Grant Dehradun Airport (DED)",
    "CCJ": "Calicut Intl Airport (CCJ)",
    "VNS": "Lal Bahadur Shastri Airport (VNS)",
    "SHL": "Shillong Airport (SHL)",
    "TVC": "Thiruvananthapuram Central Area (TRV)",
}

CABIN_MULTIPLIER = {
    "economy": 1.0,
    "premium_economy": 1.45,
    "business": 2.6,
    "first": 4.0,
}

# Demo flight templates (strictly labelled demo; never presented as live fares/bookability)
CURATED_DEMO_FLIGHTS: dict[tuple[str, str], list[dict[str, Any]]] = {
    ("HYD", "MYQ"): [
        {
            "airline_name": "Alliance Air",
            "airline_code": "9I",
            "flight_number": "9I-885",
            "departure_airport": "HYD",
            "arrival_airport": "MYQ",
            "departure_time": "09:40",
            "arrival_time": "11:25",
            "duration_minutes": 105,
            "duration_label": "1h 45m",
            "stops": 0,
            "layover_duration": None,
            "base_fare_inr": 4450,
            "baggage": "15 kg check-in · 7 kg cabin",
            "highlights": ["Nonstop regional flight", "Ideal morning arrival"],
        },
        {
            "airline_name": "IndiGo",
            "airline_code": "6E",
            "flight_number": "6E-6421 / 6E-7218",
            "departure_airport": "HYD",
            "arrival_airport": "MYQ",
            "departure_time": "06:30",
            "arrival_time": "10:15",
            "duration_minutes": 225,
            "duration_label": "3h 45m",
            "stops": 1,
            "layover_duration": "1h 15m in Bengaluru (BLR)",
            "base_fare_inr": 4950,
            "baggage": "15 kg check-in · 7 kg cabin",
            "highlights": ["1 short BLR hop", "Reliable trunk frequency"],
        },
        {
            "airline_name": "Air India",
            "airline_code": "AI",
            "flight_number": "AI-546 / AI-9512",
            "departure_airport": "HYD",
            "arrival_airport": "MYQ",
            "departure_time": "14:20",
            "arrival_time": "18:40",
            "duration_minutes": 260,
            "duration_label": "4h 20m",
            "stops": 1,
            "layover_duration": "1h 35m in Bengaluru (BLR)",
            "base_fare_inr": 5650,
            "baggage": "20 kg check-in · 7 kg cabin",
            "highlights": ["20 kg check-in allowance", "Afternoon departure"],
        },
    ],
    ("HYD", "CJB"): [
        {
            "airline_name": "IndiGo",
            "airline_code": "6E",
            "flight_number": "6E-6129",
            "departure_airport": "HYD",
            "arrival_airport": "CJB",
            "departure_time": "08:15",
            "arrival_time": "09:55",
            "duration_minutes": 100,
            "duration_label": "1h 40m",
            "stops": 0,
            "layover_duration": None,
            "base_fare_inr": 4650,
            "baggage": "15 kg check-in · 7 kg cabin",
            "highlights": ["Nonstop to Coimbatore (Ooty gateway)", "Morning arrival"],
        },
        {
            "airline_name": "Air India Express",
            "airline_code": "IX",
            "flight_number": "IX-1922",
            "departure_airport": "HYD",
            "arrival_airport": "CJB",
            "departure_time": "18:10",
            "arrival_time": "19:55",
            "duration_minutes": 105,
            "duration_label": "1h 45m",
            "stops": 0,
            "layover_duration": None,
            "base_fare_inr": 4380,
            "baggage": "15 kg check-in · 7 kg cabin",
            "highlights": ["Evening nonstop", "Lowest demo airfare"],
        },
    ],
}


def resolve_airport_code(city_or_code: str) -> tuple[str, str]:
    from app.services.seed_data import CITY_COORDINATES

    clean = city_or_code.strip()
    if len(clean) == 3 and clean.isalpha():
        code = clean.upper()
        if code in AIRPORT_BY_IATA:
            return code, AIRPORT_BY_IATA[code]
    city = lookup_city(clean)
    if city and city.get("airport"):
        code = city["airport"]
        return code, city.get("airport_name") or AIRPORT_BY_IATA.get(code, code)

    # Check partial token match in seeded CITY_COORDINATES before inventing a synthetic code
    low = clean.lower()
    for ckey, cinfo in CITY_COORDINATES.items():
        if ckey in low or low in ckey:
            code = cinfo.get("airport", "BLR")
            return code, cinfo.get("airport_name") or AIRPORT_BY_IATA.get(code, code)

    code = re.sub(r"[^A-Za-z]", "", clean).upper()[:3] or "BLR"
    return code, f"Nearest Regional Airport ({clean.title()})"


def _parse_iso_duration_mins(iso_dur: str) -> int:
    # e.g. PT2H15M
    hours = 0
    mins = 0
    m_h = re.search(r"(\d+)H", iso_dur or "")
    m_m = re.search(r"(\d+)M", iso_dur or "")
    if m_h:
        hours = int(m_h.group(1))
    if m_m:
        mins = int(m_m.group(1))
    return hours * 60 + mins


def _hhmm_to_minutes(val: str) -> int:
    try:
        t = val.split("T")[-1][:5]
        h, m = t.split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return 720


def _matches_time_window(time_str: str, window: str) -> bool:
    if not window or window == "any":
        return True
    mins = _hhmm_to_minutes(time_str)
    if window == "morning":
        return 5 * 60 <= mins < 12 * 60
    if window == "afternoon":
        return 12 * 60 <= mins < 17 * 60
    if window == "evening":
        return 17 * 60 <= mins < 21 * 60
    if window == "night":
        return mins >= 21 * 60 or mins < 5 * 60
    return True


def _fetch_duffel_flights(
    origin_code: str,
    dest_code: str,
    departure_date: str,
    return_date: Optional[str],
    adults: int,
    children: int,
    cabin_class: str,
) -> tuple[Optional[list[dict[str, Any]]], Optional[str]]:
    if not settings.DUFFEL_API_KEY:
        return None, None

    passengers = [{"type": "adult"} for _ in range(adults)] + [
        {"type": "child"} for _ in range(children)
    ]
    slices = [{"origin": origin_code, "destination": dest_code, "departure_date": departure_date}]
    if return_date:
        slices.append({"origin": dest_code, "destination": origin_code, "departure_date": return_date})

    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.post(
                "https://api.duffel.com/air/offer_requests",
                headers={
                    "Authorization": f"Bearer {settings.DUFFEL_API_KEY}",
                    "Duffel-Version": "v2",
                    "Content-Type": "application/json",
                },
                json={
                    "data": {
                        "slices": slices,
                        "passengers": passengers,
                        "cabin_class": cabin_class,
                    }
                },
            )
            resp.raise_for_status()
            data = resp.json().get("data", {})
    except httpx.TimeoutException:
        return None, "Duffel flight API timed out; showing clearly labelled demo mode."
    except Exception as exc:
        logger.warning("Duffel flight API failed: %s", exc)
        return None, f"Duffel flight API error ({exc}); showing demo fallback."

    offers = data.get("offers") or []
    now_iso = datetime.now(timezone.utc).isoformat()
    total_pax = max(1, adults + children)
    results: list[dict[str, Any]] = []

    for offer in offers[:20]:
        s0 = (offer.get("slices") or [{}])[0]
        segs = s0.get("segments") or []
        if not segs:
            continue
        first_seg = segs[0]
        last_seg = segs[-1]
        carrier = first_seg.get("marketing_carrier") or {}
        airline_name = carrier.get("name") or "Carrier"
        airline_code = carrier.get("iata_code") or ""
        flight_no = " / ".join(
            f"{(s.get('marketing_carrier') or {}).get('iata_code', '')}-{s.get('marketing_carrier_flight_number', '')}"
            for s in segs
        )
        dep_at = first_seg.get("departing_at", "")
        arr_at = last_seg.get("arriving_at", "")
        dur_mins = _parse_iso_duration_mins(s0.get("duration", ""))
        stops = max(0, len(segs) - 1)
        total_amount = float(offer.get("total_amount")) if offer.get("total_amount") else None
        currency = offer.get("total_currency") or "INR"
        bag_parts = []
        for p in (first_seg.get("passengers") or [])[:1]:
            for b in p.get("baggages") or []:
                bag_parts.append(f"{b.get('quantity', 1)}x {b.get('type', 'bag')}")

        results.append(
            {
                "id": f"duffel-{offer.get('id')}",
                "mode": "flight",
                "airline_name": airline_name,
                "airline_code": airline_code,
                "airline_logo": carrier.get("logo_symbol_url"),
                "flight_number": flight_no,
                "departure_airport": f"{(first_seg.get('origin') or {}).get('iata_code', origin_code)}",
                "arrival_airport": f"{(last_seg.get('destination') or {}).get('iata_code', dest_code)}",
                "origin_code": (first_seg.get("origin") or {}).get("iata_code", origin_code),
                "destination_code": (last_seg.get("destination") or {}).get("iata_code", dest_code),
                "departure_date": departure_date,
                "return_date": return_date,
                "departure_time": dep_at.split("T")[-1][:5] if "T" in dep_at else dep_at,
                "arrival_time": arr_at.split("T")[-1][:5] if "T" in arr_at else arr_at,
                "duration_minutes": dur_mins,
                "duration_label": f"{dur_mins // 60}h {dur_mins % 60:02d}m" if dur_mins else "Unavailable",
                "stops": stops,
                "transfers": stops,
                "layover_duration": f"{stops} stop(s)" if stops > 0 else None,
                "cabin_class": cabin_class,
                "fare_per_person": round(total_amount / total_pax, 2) if total_amount else None,
                "total_fare": total_amount,
                "currency": currency,
                "baggage_details": ", ".join(bag_parts) if bag_parts else "Check airline fare rules",
                "availability_status": "Live offer retrieved via Duffel",
                "is_live": True,
                "is_bookable": total_amount is not None,
                "verification_status": "live",
                "data_source": "duffel_api",
                "provider_reference": offer.get("id", ""),
                "booking_url": f"https://app.duffel.com/offers/{offer.get('id')}" if offer.get("id") else None,
                "last_updated": now_iso,
                "highlights": ["Direct flight" if stops == 0 else f"{stops} stop(s)", "Live Duffel offer"],
            }
        )
    return results, None


def _fetch_serpapi_flights(
    origin_code: str,
    dest_code: str,
    departure_date: str,
    return_date: Optional[str],
    adults: int,
    children: int,
    cabin_class: str,
) -> tuple[Optional[list[dict[str, Any]]], Optional[str]]:
    if not settings.SERPAPI_API_KEY:
        return None, None

    travel_class_map = {"economy": 1, "premium_economy": 2, "business": 3, "first": 4}
    params: dict[str, Any] = {
        "engine": "google_flights",
        "departure_id": origin_code,
        "arrival_id": dest_code,
        "outbound_date": departure_date,
        "adults": adults,
        "children": children,
        "travel_class": travel_class_map.get(cabin_class, 1),
        "currency": "INR",
        "type": 1 if return_date else 2,
        "api_key": settings.SERPAPI_API_KEY,
    }
    if return_date:
        params["return_date"] = return_date

    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.get("https://serpapi.com/search.json", params=params)
            resp.raise_for_status()
            payload = resp.json()
    except httpx.TimeoutException:
        return None, "SerpApi Google Flights timed out; showing clearly labelled demo mode."
    except Exception as exc:
        logger.warning("SerpApi Google Flights failed: %s", exc)
        return None, f"SerpApi Google Flights error ({exc}); showing demo fallback."

    groups = (payload.get("best_flights") or []) + (payload.get("other_flights") or [])
    now_iso = datetime.now(timezone.utc).isoformat()
    total_pax = max(1, adults + children)
    results: list[dict[str, Any]] = []

    for idx, entry in enumerate(groups[:20]):
        segs = entry.get("flights") or []
        if not segs:
            continue
        first_seg = segs[0]
        last_seg = segs[-1]
        layovers = entry.get("layovers") or []
        layover_str = (
            ", ".join(f"{l.get('duration', 0)}m in {l.get('id', '')}" for l in layovers)
            if layovers
            else None
        )
        price_val = entry.get("price")
        total_fare = float(price_val) if isinstance(price_val, (int, float)) else None
        dur_mins = int(entry.get("total_duration") or 0)
        stops = max(0, len(segs) - 1)
        dep_time = (first_seg.get("departure_airport") or {}).get("time", "")
        arr_time = (last_seg.get("arrival_airport") or {}).get("time", "")

        results.append(
            {
                "id": f"serp-{idx + 1}-{first_seg.get('flight_number', idx)}",
                "mode": "flight",
                "airline_name": first_seg.get("airline") or "Airline",
                "airline_code": str(first_seg.get("flight_number") or "").split(" ")[0],
                "airline_logo": entry.get("airline_logo") or first_seg.get("airline_logo"),
                "flight_number": " / ".join(s.get("flight_number", "") for s in segs),
                "departure_airport": (first_seg.get("departure_airport") or {}).get("id", origin_code),
                "arrival_airport": (last_seg.get("arrival_airport") or {}).get("id", dest_code),
                "origin_code": origin_code,
                "destination_code": dest_code,
                "departure_date": departure_date,
                "return_date": return_date,
                "departure_time": dep_time.split(" ")[-1] if dep_time else "Unavailable",
                "arrival_time": arr_time.split(" ")[-1] if arr_time else "Unavailable",
                "duration_minutes": dur_mins,
                "duration_label": f"{dur_mins // 60}h {dur_mins % 60:02d}m" if dur_mins else "Unavailable",
                "stops": stops,
                "transfers": stops,
                "layover_duration": layover_str,
                "cabin_class": cabin_class,
                "fare_per_person": round(total_fare / total_pax, 2) if total_fare is not None else None,
                "total_fare": total_fare,
                "currency": "INR",
                "baggage_details": "See airline fare rules",
                "availability_status": "Live schedule & fare retrieved via Google Flights",
                "is_live": True,
                "is_bookable": total_fare is not None,
                "verification_status": "live",
                "data_source": "serpapi_google_flights",
                "provider_reference": entry.get("booking_token", ""),
                "booking_url": (payload.get("search_metadata") or {}).get("google_flights_url"),
                "last_updated": now_iso,
                "highlights": ["Nonstop" if stops == 0 else f"{stops} stop(s)", "Live Google Flights"],
            }
        )
    return results, None


def _fetch_aviationstack_flights(
    origin_code: str,
    dest_code: str,
    departure_date: str,
    return_date: Optional[str],
    cabin_class: str,
) -> tuple[Optional[list[dict[str, Any]]], Optional[str]]:
    if not settings.AVIATIONSTACK_API_KEY:
        return None, None

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                "https://api.aviationstack.com/v1/flights",
                params={
                    "access_key": settings.AVIATIONSTACK_API_KEY,
                    "dep_iata": origin_code,
                    "arr_iata": dest_code,
                    "limit": 15,
                },
            )
            resp.raise_for_status()
            data = resp.json().get("data") or []
    except httpx.TimeoutException:
        return None, "Aviationstack API timed out; showing clearly labelled demo mode."
    except Exception as exc:
        logger.warning("Aviationstack API failed: %s", exc)
        return None, f"Aviationstack API error ({exc}); showing demo fallback."

    now_iso = datetime.now(timezone.utc).isoformat()
    results: list[dict[str, Any]] = []
    for idx, f in enumerate(data):
        airline = f.get("airline") or {}
        flight = f.get("flight") or {}
        dep = f.get("departure") or {}
        arr = f.get("arrival") or {}
        dep_sched = dep.get("scheduled") or ""
        arr_sched = arr.get("scheduled") or ""

        dur_mins = 0
        try:
            dt1 = datetime.fromisoformat(dep_sched.replace("Z", "+00:00"))
            dt2 = datetime.fromisoformat(arr_sched.replace("Z", "+00:00"))
            dur_mins = max(0, int((dt2 - dt1).total_seconds() // 60))
        except Exception:
            dur_mins = 0

        results.append(
            {
                "id": f"av-{idx + 1}-{flight.get('iata', idx)}",
                "mode": "flight",
                "airline_name": airline.get("name") or "Carrier",
                "airline_code": airline.get("iata") or "",
                "airline_logo": None,
                "flight_number": flight.get("iata") or flight.get("number") or "N/A",
                "departure_airport": dep.get("iata") or origin_code,
                "arrival_airport": arr.get("iata") or dest_code,
                "origin_code": origin_code,
                "destination_code": dest_code,
                "departure_date": departure_date,
                "return_date": return_date,
                "departure_time": dep_sched.split("T")[-1][:5] if "T" in dep_sched else "Unavailable",
                "arrival_time": arr_sched.split("T")[-1][:5] if "T" in arr_sched else "Unavailable",
                "duration_minutes": dur_mins,
                "duration_label": f"{dur_mins // 60}h {dur_mins % 60:02d}m" if dur_mins else "Unavailable",
                "stops": 0,
                "transfers": 0,
                "layover_duration": None,
                "cabin_class": cabin_class,
                "fare_per_person": None,
                "total_fare": None,
                "currency": "INR",
                "baggage_details": "Unavailable via Aviationstack schedule feed",
                "availability_status": "Live schedule only — fare & seat availability unavailable",
                "is_live": True,
                "is_bookable": False,
                "verification_status": "live",
                "data_source": "aviationstack_api",
                "provider_reference": str(flight.get("iata") or ""),
                "booking_url": None,
                "last_updated": now_iso,
                "highlights": ["Live schedule feed", "Fare unavailable from schedule provider"],
            }
        )
    return results, None


def _synthesize_demo_flights(
    origin: str,
    destination: str,
    origin_code: str,
    dest_code: str,
) -> list[dict[str, Any]]:
    o_city = lookup_city(origin)
    d_city = lookup_city(destination)
    dist = 650.0
    if o_city and d_city:
        dist = max(250.0, haversine_km(o_city["lat"], o_city["lon"], d_city["lat"], d_city["lon"]))
    direct_mins = max(65, int((dist / 680.0) * 60) + 30)
    conn_mins = direct_mins + 115
    base_fare = max(3200, int(dist * 5.2) + 1200)

    return [
        {
            "airline_name": "IndiGo",
            "airline_code": "6E",
            "flight_number": f"6E-{2400 + (len(origin) * 17 + len(destination)) % 700}",
            "departure_airport": origin_code,
            "arrival_airport": dest_code,
            "departure_time": "08:25",
            "arrival_time": f"{(8 + direct_mins // 60) % 24:02d}:{(25 + direct_mins % 60) % 60:02d}",
            "duration_minutes": direct_mins,
            "duration_label": f"{direct_mins // 60}h {direct_mins % 60:02d}m",
            "stops": 0,
            "layover_duration": None,
            "base_fare_inr": base_fare,
            "baggage": "15 kg check-in · 7 kg cabin",
            "highlights": ["Nonstop demo corridor", "Morning departure"],
        },
        {
            "airline_name": "Air India",
            "airline_code": "AI",
            "flight_number": f"AI-{510 + len(origin) % 90}",
            "departure_airport": origin_code,
            "arrival_airport": dest_code,
            "departure_time": "16:15",
            "arrival_time": f"{(16 + conn_mins // 60) % 24:02d}:{(15 + conn_mins % 60) % 60:02d}",
            "duration_minutes": conn_mins,
            "duration_label": f"{conn_mins // 60}h {conn_mins % 60:02d}m",
            "stops": 1,
            "layover_duration": "1h 30m connecting layover",
            "base_fare_inr": int(base_fare * 0.92),
            "baggage": "20 kg check-in · 7 kg cabin",
            "highlights": ["1 stop", "20 kg baggage allowance"],
        },
    ]


def search_flights(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: Optional[str] = None,
    adults: int = 1,
    children: int = 0,
    cabin_class: str = "economy",
    max_budget: Optional[float] = None,
    preferred_departure_time: str = "any",
    preferred_airlines: Optional[list[str]] = None,
    max_connections: Optional[int] = None,
    sort_by: str = "recommended",
) -> dict[str, Any]:
    """
    Modular flight discovery service with response normalization and explicit live/demo transparency.
    """
    if adults < 1 or adults > 9:
        raise ValueError("Adults count must be between 1 and 9.")
    if children < 0 or children > 8:
        raise ValueError("Children count must be between 0 and 8.")

    dep_dt, weekday = parse_and_validate_date(departure_date)
    if return_date:
        ret_dt, _ = parse_and_validate_date(return_date)
        if ret_dt < dep_dt:
            raise ValueError("Return date cannot be earlier than departure date.")

    cabin = cabin_class.lower() if cabin_class.lower() in CABIN_MULTIPLIER else "economy"
    origin_code, origin_airport_name = resolve_airport_code(origin)
    dest_code, dest_airport_name = resolve_airport_code(destination)
    total_pax = adults + children
    now_iso = datetime.now(timezone.utc).isoformat()

    live_flights: Optional[list[dict[str, Any]]] = None
    provider_error: Optional[str] = None
    provider_used = "demo_flight_dataset"

    if settings.DUFFEL_API_KEY:
        live_flights, provider_error = _fetch_duffel_flights(
            origin_code, dest_code, departure_date, return_date, adults, children, cabin
        )
        if live_flights is not None:
            provider_used = "duffel_api"
    elif settings.SERPAPI_API_KEY:
        live_flights, provider_error = _fetch_serpapi_flights(
            origin_code, dest_code, departure_date, return_date, adults, children, cabin
        )
        if live_flights is not None:
            provider_used = "serpapi_google_flights"
    elif settings.AVIATIONSTACK_API_KEY:
        live_flights, provider_error = _fetch_aviationstack_flights(
            origin_code, dest_code, departure_date, return_date, cabin
        )
        if live_flights is not None:
            provider_used = "aviationstack_api"

    if live_flights is not None:
        options = live_flights
        is_live = True
        verification_status = "live"
        notice = (
            f"Live flight data retrieved via {provider_used} for {departure_date}."
            if options
            else f"No live flights found from {origin_code} to {dest_code} on {departure_date}."
        )
    else:
        templates = CURATED_DEMO_FLIGHTS.get((origin_code, dest_code))
        if templates is None:
            templates = _synthesize_demo_flights(origin, destination, origin_code, dest_code)

        mult = CABIN_MULTIPLIER[cabin]
        round_trip_mult = 1.9 if return_date else 1.0
        options = []
        for idx, t in enumerate(templates):
            fare_pp = round(t["base_fare_inr"] * mult * round_trip_mult)
            total_fare = fare_pp * total_pax
            options.append(
                {
                    "id": f"flight-demo-{idx + 1}-{t['flight_number']}",
                    "mode": "flight",
                    "airline_name": t["airline_name"],
                    "airline_code": t["airline_code"],
                    "airline_logo": None,
                    "flight_number": t["flight_number"],
                    "departure_airport": AIRPORT_BY_IATA.get(t["departure_airport"], t["departure_airport"]),
                    "arrival_airport": AIRPORT_BY_IATA.get(t["arrival_airport"], t["arrival_airport"]),
                    "origin_code": t["departure_airport"],
                    "destination_code": t["arrival_airport"],
                    "departure_date": departure_date,
                    "return_date": return_date,
                    "departure_time": t["departure_time"],
                    "arrival_time": t["arrival_time"],
                    "duration_minutes": t["duration_minutes"],
                    "duration_label": t["duration_label"],
                    "stops": t["stops"],
                    "transfers": t["stops"],
                    "layover_duration": t["layover_duration"],
                    "cabin_class": cabin,
                    "fare_per_person": fare_pp,
                    "total_fare": total_fare,
                    "currency": "INR",
                    "baggage_details": t["baggage"],
                    "availability_status": "Live availability unavailable (Demo Mode)",
                    "is_live": False,
                    "is_bookable": False,
                    "verification_status": "demo",
                    "data_source": "demo_flight_dataset",
                    "provider_reference": f"DEMO-{origin_code}-{dest_code}-{idx + 1}",
                    "booking_url": None,
                    "last_updated": now_iso,
                    "highlights": t["highlights"],
                }
            )
        is_live = False
        verification_status = "demo"
        notice = provider_error or (
            f"Demo flight mode active for {origin_code} → {dest_code} on {departure_date} ({weekday}): "
            "No live flight API credentials configured (DUFFEL_API_KEY, SERPAPI_API_KEY, or AVIATIONSTACK_API_KEY). "
            "Live fares and availability are unavailable."
        )

    # Apply filters
    airlines_filter = [a.strip().lower() for a in (preferred_airlines or []) if a.strip()]
    filtered: list[dict[str, Any]] = []
    for opt in options:
        if max_connections is not None and opt["stops"] > max_connections:
            continue
        if max_budget is not None and opt["total_fare"] is not None and opt["total_fare"] > max_budget:
            continue
        if not _matches_time_window(opt["departure_time"], preferred_departure_time):
            continue
        if airlines_filter:
            airline_l = opt["airline_name"].lower()
            code_l = (opt.get("airline_code") or "").lower()
            if not any(a in airline_l or a == code_l for a in airlines_filter):
                continue
        filtered.append(opt)

    if sort_by in {"lowest_fare", "cheapest"}:
        filtered.sort(key=lambda x: (x["total_fare"] is None, x["total_fare"] or 10**9))
    elif sort_by in {"fastest", "duration"}:
        filtered.sort(key=lambda x: (x["duration_minutes"] == 0, x["duration_minutes"]))
    elif sort_by == "departure_time":
        filtered.sort(key=lambda x: _hhmm_to_minutes(x["departure_time"]))
    elif sort_by in {"fewest_stops", "fewest_transfers"}:
        filtered.sort(key=lambda x: (x["stops"], x["duration_minutes"]))
    else:
        filtered.sort(
            key=lambda x: (
                x["stops"],
                x["total_fare"] is None,
                x["total_fare"] or 10**9,
                x["duration_minutes"],
            )
        )

    return {
        "origin": origin,
        "destination": destination,
        "origin_airport": origin_airport_name,
        "origin_code": origin_code,
        "destination_airport": dest_airport_name,
        "destination_code": dest_code,
        "departure_date": departure_date,
        "return_date": return_date,
        "adults": adults,
        "children": children,
        "cabin_class": cabin,
        "data_source": provider_used,
        "verification_status": verification_status,
        "is_live": is_live,
        "last_updated": now_iso,
        "provider_error": provider_error,
        "notice": notice,
        "flights": filtered,
    }
