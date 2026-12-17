import difflib
import logging
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Optional
import urllib.parse

import httpx

from app.core.config import get_settings
from app.services.geo_service import haversine_km
from app.services.llm_service import llm_service
from app.services.seed_data import CITY_COORDINATES

logger = logging.getLogger(__name__)
settings = get_settings()

HTTP_HEADERS = {
    "User-Agent": "TripMind/1.1 (https://tripmind.local; travel-research)",
    "Accept": "application/json",
}

_NON_ATTRACTION_TERMS = (
    "constituency",
    "vidhan sabha",
    "lok sabha",
    "mandal",
    "tehsil",
    "taluk",
    "municipality",
    "gram panchayat",
    "grama panchayat",
    "census",
    "elections",
    "state highway",
    "national highway",
    "tourist passenger",
    "railway line",
    "railway station",
    "rail station",
    "bus stand",
    "bus station",
    "bus depot",
    "junction railway",
    "broad-gauge",
    "(film)",
    "2009 film",
    "telugu film",
    "feature film",
    "mountain range",
    "dry deciduous forests",
    "dry evergreen forests",
    "moist deciduous forests",
    "politician",
    "member of the legislative assembly",
    "legislative assembly",
    "hospital",
    "medical mission",
    "clinic",
    "dispensary",
    "health centre",
    "health center",
    "engineering college",
    "medical college",
    "degree college",
    "polytechnic",
    "higher secondary school",
    "high school",
    "vidyalaya",
    "university",
    "processing centre",
    "processing center",
    "summer clothes",
    "police station",
    "post office",
    "petrol pump",
    "kidari ",
    "sogaon",
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _smart_truncate(text: str, max_len: int = 300) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if len(cleaned) <= max_len:
        return cleaned
    cut = cleaned[:max_len].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{cut}..." if cut else f"{cleaned[:max_len]}..."


def _clean_wiki_markup(text: str) -> str:
    if not text:
        return ""
    s = str(text)
    # Remove File/Image tags including nested links inside captions
    for _ in range(3):
        s = re.sub(r"\[\[(?:File|Image):[^\[\]]*(?:\[\[[^\[\]]*\]\][^\[\]]*)*\]\]", " ", s, flags=re.IGNORECASE)
    # Replace wiki links keeping displayed label
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", s)
    # Replace external links [https://... Label] -> Label and strip bare links
    s = re.sub(r"\[https?://\S+\s+([^\]]+)\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\]", " ", s)
    # Convert {{km|25}} etc. and strip remaining single/multi-line templates
    s = re.sub(r"\{\{km\|([^}|]+)(?:\|[^}]*)?\}\}", r"\1 km", s, flags=re.IGNORECASE)
    for _ in range(4):
        s = re.sub(r"\{\{[^{}]*\}\}", " ", s)
    # Strip leftover File thumb prefixes and dangling template key=value pairs
    s = re.sub(r"\b(?:thumb|frameless)\|(?:(?:\d+px|right|left|center)\|)*[^|.\n]*?(?=\s+[A-Z])", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"^\s*(?:thumb|right|left|center|frameless|\d+px)\|", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"(?:^|\s)\|\s*[a-z_]+\s*=[^|\n]*", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"'''?", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("*", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _normalize_name(name: str) -> str:
    s = name.lower().strip()
    s = re.sub(r"\([^)]*\)", " ", s)
    # Fold honorific & phonetic transliteration variants (e.g. Janardanaswamy == Shree Janardhana Swamy)
    s = re.sub(r"\b(?:shree|shri|sri|sree|lord)\b", " ", s)
    s = s.replace("swamy", "swami")
    s = re.sub(r"dh", "d", s)
    s = re.sub(r"aa", "a", s)
    s = re.sub(r"ee", "i", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    stop = {
        "the",
        "of",
        "in",
        "near",
        "at",
        "and",
        "araku",
        "valley",
        "waterfalls",
        "waterfall",
        "falls",
        "viewpoint",
        "view",
        "point",
        "gardens",
        "garden",
        "botanical",
        "hills",
        "hill",
        "station",
    }
    tokens = [t for t in s.split() if t and t not in stop]
    if not tokens:
        tokens = [t for t in s.split() if t]
    return " ".join(tokens)


def _name_similarity(a: str, b: str) -> float:
    al, bl = a.lower().strip(), b.lower().strip()
    if al == bl:
        return 1.0
    na, nb = _normalize_name(a), _normalize_name(b)
    if na and na == nb:
        return 0.95
    compact_a, compact_b = na.replace(" ", ""), nb.replace(" ", "")
    if compact_a and compact_a == compact_b:
        return 0.94
    seq_ratio = difflib.SequenceMatcher(None, compact_a, compact_b).ratio() if compact_a and compact_b else 0.0
    ta, tb = set(na.split()), set(nb.split())
    if not ta or not tb:
        return seq_ratio
    inter = len(ta & tb)
    union = len(ta | tb)
    jacc = inter / max(1, union)
    return max(jacc, seq_ratio if seq_ratio >= 0.84 else 0.0)


def _has_word(text: str, words: tuple[str, ...]) -> bool:
    for w in words:
        if re.search(rf"\b{re.escape(w)}\b", text):
            return True
    return False


def _infer_category(text: str, section: str = "", title_only: str = "") -> str:
    sec_l = section.lower().strip()
    name_l = (title_only or "").lower()
    t = f"{text} {sec_l}".lower()

    # Section Eat/Drink or explicit eatery keywords -> food (checked with word boundaries!)
    if sec_l in {"eat", "drink"} and not _has_word(name_l, ("waterfall", "waterfalls", "caves", "cave", "hill", "hills", "museum", "garden", "gardens", "peak", "temple")):
        return "food"
    if _has_word(name_l or t, ("chicken", "bamboo chicken", "cuisine", "restaurant", "cafe", "dining", "thali", "eatery", "bistro", "coffee house", "bakery")):
        return "food"

    # Strong physical landmark categories determined first by the place's own name, then text
    if _has_word(name_l, ("waterfall", "waterfalls", "falls", "cascade")):
        return "waterfall"
    if _has_word(name_l, ("beach", "beaches", "cliff", "cliffs", "bay", "island", "backwater", "backwaters", "coast", "coastal", "sea")):
        return "nature"
    if _has_word(name_l, ("museum", "temple", "fort", "palace", "heritage", "monument", "memorial", "tunnel", "lighthouse", "church", "ashram")):
        return "historical"
    if _has_word(name_l, ("cave", "caves", "trek", "camp", "camping", "peak", "adventure", "konda", "surf", "kayak")):
        return "adventure"
    if _has_word(name_l, ("viewpoint", "view point", "bridge", "overlook", "sunrise", "sunset")):
        return "viewpoint"
    if _has_word(name_l, ("plantation", "plantations", "coffee museum", "village", "craft", "shandy", "shandies")):
        return "local_experience"
    if _has_word(name_l, ("garden", "gardens", "park", "lake", "reservoir", "forest", "hill", "hills", "wildlife", "sanctuary", "valley")):
        return "nature"
    if _has_word(name_l, ("market", "markets", "bazaar", "shopping", "emporium")):
        return "shopping"

    # Fallback to full description text (still with word boundaries so "Odisha" never matches "dish"!)
    if _has_word(t, ("waterfall", "waterfalls", "falls", "cascade")):
        return "waterfall"
    if _has_word(t, ("beach", "cliff", "backwater", "coastline", "coastal", "shoreline")):
        return "nature"
    if _has_word(t, ("coffee plantation", "coffee museum", "tea estate", "tribal culture", "plantation", "handicraft")):
        return "local_experience"
    if _has_word(t, ("cave", "caves", "trek", "trekking", "camping", "camp", "adventure", "kayak", "zipline", "surfing")):
        return "adventure"
    if _has_word(t, ("viewpoint", "view point", "sunrise", "sunset", "overlook", "sea of clouds", "wooden bridge")):
        return "viewpoint"
    if _has_word(t, ("museum", "temple", "fort", "palace", "heritage", "monument", "ancient", "historic", "lighthouse")):
        return "historical"
    if _has_word(t, ("market", "markets", "bazaar", "shandy", "shandies", "shopping")):
        return "shopping"
    if _has_word(t, ("garden", "gardens", "park", "lake", "reservoir", "forest", "hill", "hills", "wildlife", "nature", "valley")):
        return "nature"
    if _has_word(t, ("restaurant", "cafe", "dining", "cuisine", "bamboo chicken", "dish", "snacks")):
        return "food"
    return "attraction"


def _estimate_duration_and_cost(category: str, text: str) -> tuple[int, float]:
    t = text.lower()
    if category == "waterfall":
        return (110, 60.0) if "trek" in t or "jeep" in t else (90, 50.0)
    if category == "adventure":
        return (130, 120.0 if "cave" in t else 250.0)
    if category == "local_experience":
        return (90, 150.0)
    if category == "historical":
        return (90, 80.0)
    if category == "viewpoint":
        return (60, 30.0)
    if category == "food":
        return (60, 350.0)
    if category == "shopping":
        return (75, 100.0)
    if category == "nature":
        return (100, 60.0)
    return (90, 80.0)


def _parse_wikivoyage_price(price_raw: str) -> Optional[float]:
    if not price_raw:
        return None
    m = re.search(r"₹?\s*(\d{2,5})", price_raw)
    return float(m.group(1)) if m else None


class AttractionDiscoveryService:
    """
    Stages A, B, and C of Destination Research:
      - Stage A: Geographic & regional identification (Nominatim + Wikivoyage + Wikipedia + local gateway info)
      - Stage B: Multi-source permitted attraction discovery (Wikivoyage, Wikidata, Wikipedia, Overpass/OSM,
                 Nominatim POI resolver, optional Google Places, optional Instagram/Social, LLM cross-verified)
      - Stage C: Normalization, deduplication, provenance aggregation, and geographic zoning
    """

    def identify_destination_region(self, destination_name: str) -> dict[str, Any]:
        dest_clean = destination_name.strip()
        retrieved_at = _utc_now_iso()
        sources_used: list[dict[str, Any]] = []

        lat: Optional[float] = None
        lon: Optional[float] = None
        bbox: Optional[list[float]] = None
        state = ""
        country = "India"
        region_desc = ""
        best_time = "October to March"
        local_transport_notes: list[str] = []
        nearby_circuits: list[str] = []
        wikivoyage_title: Optional[str] = None
        wikivoyage_wikitext: str = ""
        wikivoyage_url: Optional[str] = None
        wiki_url: Optional[str] = None
        nearest_station = f"{dest_clean.title()} Station"
        station_code = dest_clean[:3].upper()

        # 1. Seeded coordinate baseline if present
        city_seed = CITY_COORDINATES.get(dest_clean.lower())
        if city_seed:
            lat = city_seed["lat"]
            lon = city_seed["lon"]
            nearest_station = city_seed.get("station", nearest_station)
            station_code = city_seed.get("code", station_code)

        # 2. Live Nominatim geocoding for region coordinates & bounds
        nom_queries = [dest_clean]
        if "araku" in dest_clean.lower() and "valley" not in dest_clean.lower():
            nom_queries.insert(0, "Araku Valley, Andhra Pradesh, India")
        elif "," not in dest_clean:
            nom_queries.append(f"{dest_clean}, India")

        try:
            with httpx.Client(timeout=6.0, headers=HTTP_HEADERS) as client:
                for q in nom_queries:
                    r = client.get(
                        "https://nominatim.openstreetmap.org/search",
                        params={"q": q, "format": "jsonv2", "addressdetails": 1, "limit": 2},
                    )
                    if r.status_code == 200 and r.json():
                        hit = r.json()[0]
                        lat = float(hit["lat"])
                        lon = float(hit["lon"])
                        if hit.get("boundingbox"):
                            bbox = [float(x) for x in hit["boundingbox"]]
                        addr = hit.get("address") or {}
                        state = addr.get("state") or state
                        country = addr.get("country") or country
                        sources_used.append(
                            {
                                "provider": "OpenStreetMap Nominatim",
                                "status": "live",
                                "url": f"https://www.openstreetmap.org/{hit.get('osm_type', 'node')}/{hit.get('osm_id', '')}",
                                "retrieved_at": retrieved_at,
                            }
                        )
                        break
        except Exception as exc:
            logger.info("Nominatim region lookup unavailable for %s: %s", dest_clean, exc)

        # 3. Live Wikivoyage travel guide identification
        try:
            with httpx.Client(timeout=8.0, headers=HTTP_HEADERS) as client:
                sr = client.get(
                    "https://en.wikivoyage.org/w/api.php",
                    params={"action": "query", "list": "search", "srsearch": dest_clean, "srlimit": 3, "format": "json"},
                )
                if sr.status_code == 200:
                    hits = sr.json().get("query", {}).get("search", [])
                    if hits:
                        wikivoyage_title = hits[0]["title"]
                        pr = client.get(
                            "https://en.wikivoyage.org/w/api.php",
                            params={"action": "parse", "page": wikivoyage_title, "prop": "wikitext", "format": "json"},
                        )
                        if pr.status_code == 200:
                            wikivoyage_wikitext = pr.json().get("parse", {}).get("wikitext", {}).get("*", "")
                            wikivoyage_url = (
                                f"https://en.wikivoyage.org/wiki/{urllib.parse.quote(wikivoyage_title.replace(' ', '_'))}"
                            )
                            sources_used.append(
                                {
                                    "provider": "Wikivoyage",
                                    "status": "live",
                                    "url": wikivoyage_url,
                                    "retrieved_at": retrieved_at,
                                }
                            )
        except Exception as exc:
            logger.info("Wikivoyage lookup failed for %s: %s", dest_clean, exc)

        if wikivoyage_wikitext:
            # Extract intro overview, best months, transport notes, and Go next circuits
            intro = wikivoyage_wikitext.split("==", 1)[0]
            understand_m = re.search(r"==\s*Understand\s*==(.+?)(?=\n==[^=]|$)", wikivoyage_wikitext, re.DOTALL)
            raw_overview = _clean_wiki_markup(understand_m.group(1) if understand_m else intro)
            region_desc = _smart_truncate(raw_overview, 420)

            season_m = re.search(
                r"((?:January|February|March|April|May|June|July|August|September|October|November|December)\s+(?:to|–|-|through)\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)[^.\n]*)",
                wikivoyage_wikitext,
                re.IGNORECASE,
            )
            if season_m:
                best_time = _smart_truncate(_clean_wiki_markup(season_m.group(1)), 120)

            # Geo template fallback
            geo_m = re.search(r"\{\{geo\|([\d.-]+)\|([\d.-]+)\}\}", wikivoyage_wikitext)
            if geo_m and (lat is None or lon is None):
                lat, lon = float(geo_m.group(1)), float(geo_m.group(2))

            # Station metadata in Get in (respect explicit name= field inside {{station|...}})
            stn_m = re.search(r"\{\{station\|([^|}\n]+)", wikivoyage_wikitext)
            if stn_m:
                stn_name = _clean_wiki_markup(stn_m.group(1)).strip()
                if stn_name and "=" not in stn_name and "alt" not in stn_name.lower():
                    nearest_station = f"{stn_name} Railway Station" if "station" not in stn_name.lower() else stn_name
                    station_code = re.sub(r"[^A-Za-z]", "", stn_name).upper()[:3] or station_code

            for sec_name in ("Get in", "By train", "By bus", "By car", "Get around"):
                sec_m = re.search(rf"===?\s*{re.escape(sec_name)}\s*===?(.*?)(?=\n==)", wikivoyage_wikitext, re.DOTALL)
                if sec_m:
                    cleaned_note = _clean_wiki_markup(sec_m.group(1))
                    if len(cleaned_note) > 25 and not cleaned_note.lower().startswith("|"):
                        local_transport_notes.append(f"{sec_name}: {_smart_truncate(cleaned_note, 185)}")

            gonext_m = re.search(r"==\s*Go next\s*==(.+?)(?=\n\{\{|$)", wikivoyage_wikitext, re.DOTALL)
            if gonext_m:
                for line in gonext_m.group(1).splitlines():
                    lm = re.search(r"(?:\[\[([^|\]]+)(?:\|[^\]]+)?\]\]|'''([^']+)''')", line)
                    if lm:
                        place = _clean_wiki_markup(lm.group(1) or lm.group(2))
                        # Only keep concrete nearby place names (1-3 capitalized words, not prose noun phrases)
                        if (
                            place
                            and place.lower() not in {dest_clean.lower()}
                            and len(place.split()) <= 3
                            and not any(w in place.lower() for w in ("plantation", "and ", "coffee", "pepper", "tea "))
                        ):
                            nearby_circuits.append(place)

        # 4. Wikipedia summary, image, & coordinates fallback/enrichment
        wiki_search_q = wikivoyage_title or dest_clean
        image_url: Optional[str] = None
        try:
            with httpx.Client(timeout=6.0, headers=HTTP_HEADERS) as client:
                wr = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "titles": wiki_search_q,
                        "prop": "coordinates|extracts|info|pageimages",
                        "inprop": "url",
                        "pithumbsize": 1200,
                        "exintro": 1,
                        "explaintext": 1,
                        "redirects": 1,
                        "format": "json",
                    },
                )
                if wr.status_code == 200:
                    pages = wr.json().get("query", {}).get("pages", {})
                    for p in pages.values():
                        if p.get("pageid"):
                            wiki_url = p.get("fullurl")
                            if p.get("thumbnail", {}).get("source"):
                                image_url = str(p["thumbnail"]["source"])
                            if not region_desc and p.get("extract"):
                                region_desc = _smart_truncate(p["extract"], 420)
                            if (lat is None or lon is None) and p.get("coordinates"):
                                lat = float(p["coordinates"][0]["lat"])
                                lon = float(p["coordinates"][0]["lon"])
                            if not state and p.get("extract"):
                                for st_name in (
                                    "Andhra Pradesh",
                                    "Tamil Nadu",
                                    "Karnataka",
                                    "Kerala",
                                    "Himachal Pradesh",
                                    "Uttarakhand",
                                    "Rajasthan",
                                    "Maharashtra",
                                    "Goa",
                                    "Meghalaya",
                                    "Sikkim",
                                    "Odisha",
                                ):
                                    if st_name.lower() in p["extract"].lower():
                                        state = st_name
                                        break
                            sources_used.append(
                                {
                                    "provider": "Wikipedia",
                                    "status": "live",
                                    "url": wiki_url,
                                    "retrieved_at": retrieved_at,
                                }
                            )
                            break
        except Exception as exc:
            logger.info("Wikipedia identification lookup failed for %s: %s", dest_clean, exc)

        if lat is None or lon is None:
            lat, lon = 20.5937, 78.9629

        return {
            "query": dest_clean,
            "canonical_name": wikivoyage_title or dest_clean.title(),
            "slug": re.sub(r"[^a-z0-9]+", "-", dest_clean.lower()).strip("-"),
            "state": state or "Regional Destination",
            "country": country,
            "latitude": lat,
            "longitude": lon,
            "boundingbox": bbox,
            "overview": region_desc or f"Regional travel research for {dest_clean.title()} and surrounding tourist circuit.",
            "image_url": image_url,
            "best_time_to_visit": best_time,
            "nearest_railway_station": nearest_station,
            "station_code": station_code,
            "nearby_circuits": list(dict.fromkeys(nearby_circuits))[:8],
            "local_transportation": local_transport_notes[:4]
            or ["Local cabs, auto-rickshaws, and regional rail/bus links"],
            "wikivoyage_title": wikivoyage_title,
            "wikivoyage_wikitext": wikivoyage_wikitext,
            "wikivoyage_url": wikivoyage_url,
            "wikipedia_url": wiki_url,
            "identification_sources": sources_used,
            "retrieved_at": retrieved_at,
        }

    def discover_attractions(
        self,
        region_profile: dict[str, Any],
        interests: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        retrieved_at = _utc_now_iso()
        dest_name = region_profile["canonical_name"]
        query_name = region_profile["query"]
        lat = float(region_profile["latitude"])
        lon = float(region_profile["longitude"])
        raw_candidates: list[dict[str, Any]] = []
        provider_status: list[dict[str, Any]] = []

        # Run live adapters concurrently where possible (Wikidata, Wikipedia, Overpass, Google Places, Instagram/Social)
        wv_items = self._extract_wikivoyage_candidates(region_profile, retrieved_at)
        raw_candidates.extend(wv_items)
        provider_status.append(
            {
                "provider": "Wikivoyage Travel Guide",
                "status": "live" if wv_items else "no_results",
                "candidates_found": len(wv_items),
                "retrieved_at": retrieved_at,
            }
        )

        with ThreadPoolExecutor(max_workers=5) as pool:
            f_wd = pool.submit(self._discover_wikidata, lat, lon, wv_items, retrieved_at)
            f_wp = pool.submit(self._discover_wikipedia, dest_name, query_name, lat, lon, retrieved_at)
            f_ov = pool.submit(self._discover_overpass, lat, lon, retrieved_at)
            f_gp = pool.submit(self._discover_google_places, dest_name, lat, lon, retrieved_at)
            f_ig = pool.submit(self._discover_instagram_social, dest_name, region_profile.get("wikivoyage_wikitext", ""), retrieved_at)

            for name, fut in (
                ("Wikidata Knowledge Graph", f_wd),
                ("Wikipedia Geo & Search", f_wp),
                ("OpenStreetMap Overpass", f_ov),
                ("Google Places API", f_gp),
                ("Instagram & Social Signals", f_ig),
            ):
                try:
                    cands, status_meta = fut.result(timeout=18)
                    raw_candidates.extend(cands)
                    provider_status.append({"provider": name, **status_meta, "retrieved_at": retrieved_at})
                except Exception as exc:
                    provider_status.append(
                        {
                            "provider": name,
                            "status": "error",
                            "candidates_found": 0,
                            "note": str(exc)[:140],
                            "retrieved_at": retrieved_at,
                        }
                    )

        # Resolve coordinates via Wikidata QIDs / Nominatim for Wikivoyage entries lacking lat/lon
        self._hydrate_missing_coordinates(raw_candidates, region_profile)

        # LLM Cross-Verified Regional Expansion (only promotes suggestions verified on Nominatim/Wikipedia/Wikivoyage)
        llm_verified, llm_unverified, llm_meta = self._discover_llm_cross_verified(
            region_profile=region_profile,
            existing_candidates=raw_candidates,
            interests=interests or [],
            retrieved_at=retrieved_at,
        )
        raw_candidates.extend(llm_verified)
        provider_status.append({"provider": "AI Research + Geo Cross-Verification", **llm_meta, "retrieved_at": retrieved_at})

        normalized, unverified_geo_rejected = self.normalize_and_deduplicate(
            raw_candidates=raw_candidates,
            region_center=(lat, lon),
        )
        unverified_rejected = [*llm_unverified, *unverified_geo_rejected]

        return {
            "attractions": normalized,
            "unverified_rejected": unverified_rejected,
            "provider_status": provider_status,
            "retrieved_at": retrieved_at,
        }

    def _extract_wikivoyage_candidates(
        self,
        region_profile: dict[str, Any],
        retrieved_at: str,
    ) -> list[dict[str, Any]]:
        wikitext = region_profile.get("wikivoyage_wikitext") or ""
        if not wikitext:
            return []
        wv_url = region_profile.get("wikivoyage_url") or "https://en.wikivoyage.org"
        items: list[dict[str, Any]] = []
        current_sec = "See"

        # Walk section by section for accurate classification; strictly exclude health/cope/admin/packing sections
        sections = re.split(r"\n==\s*([^=\n]+?)\s*==\s*\n", "\n" + wikitext)
        skip_sections = {
            "get in",
            "get around",
            "sleep",
            "stay safe",
            "stay healthy",
            "understand",
            "respect",
            "cope",
            "connect",
            "work",
            "study",
            "learn",
            "go next",
            "buy",
        }
        for i in range(1, len(sections), 2):
            sec_title = sections[i].strip()
            sec_body = sections[i + 1] if i + 1 < len(sections) else ""
            if sec_title.lower() in skip_sections:
                continue
            current_sec = sec_title

            # 1. Extract structured {{see|...}}, {{do|...}}, {{eat|...}}, {{drink|...}}, {{buy|...}} listings
            for tpl_m in re.finditer(r"\{\{(see|do|eat|drink|buy)\s*\|(.*?)\}\}", sec_body, re.DOTALL | re.IGNORECASE):
                tpl_type = tpl_m.group(1).lower()
                body = tpl_m.group(2)
                fields: dict[str, str] = {}
                for part in body.split("|"):
                    if "=" in part:
                        k, v = part.split("=", 1)
                        fields[k.strip().lower()] = v.strip()
                name = _clean_wiki_markup(fields.get("name", ""))
                if not name or len(name) < 3:
                    continue
                if any(bad in name.lower() for bad in _NON_ATTRACTION_TERMS):
                    continue
                content = _smart_truncate(_clean_wiki_markup(fields.get("content", "")), 280)
                lat = float(fields["lat"]) if fields.get("lat") and re.match(r"^-?\d+(\.\d+)?$", fields["lat"]) else None
                lon = float(fields["long"]) if fields.get("long") and re.match(r"^-?\d+(\.\d+)?$", fields["long"]) else None
                cat = _infer_category(f"{name} {content}", tpl_type or current_sec, title_only=name)
                dur, default_cost = _estimate_duration_and_cost(cat, f"{name} {content}")
                price_val = _parse_wikivoyage_price(fields.get("price", ""))
                items.append(
                    {
                        "name": name,
                        "category": cat,
                        "description": content or f"Listed under {current_sec} in Wikivoyage for {region_profile['canonical_name']}.",
                        "lat": lat,
                        "lon": lon,
                        "wikidata_id": fields.get("wikidata") or None,
                        "wikipedia_title": fields.get("wikipedia") or None,
                        "opening_hours": fields.get("hours") or None,
                        "cost_inr": price_val if price_val is not None else default_cost,
                        "duration_mins": dur,
                        "source_name": "Wikivoyage",
                        "source_url": wv_url,
                        "retrieved_at": retrieved_at,
                        "verification_status": "verified",
                        "confidence_level": "high" if (lat or fields.get("wikidata")) else "medium",
                        "section": current_sec,
                    }
                )

            # 2. Extract bullet-pointed bolded prose listings ONLY from See/Do/Eat/Drink
            body_no_tpl = re.sub(r"\{\{(?:see|do|eat|drink|buy|go).*?\}\}", "", sec_body, flags=re.DOTALL | re.IGNORECASE)
            for line in body_no_tpl.splitlines():
                line_s = line.strip()
                if not line_s.startswith("*"):
                    continue
                bold_m = re.search(r"'''([^']{3,90})'''", line_s)
                link_m = re.search(r"\[\[([^|\]]{3,80})(?:\|([^\]]+))?\]\]", line_s)
                cand_name = ""
                if bold_m:
                    cand_name = _clean_wiki_markup(bold_m.group(1))
                elif link_m and current_sec.lower() in {"see", "do", "sights"}:
                    cand_name = _clean_wiki_markup(link_m.group(2) or link_m.group(1))
                if not cand_name or len(cand_name) < 3:
                    continue
                low = cand_name.lower()
                if any(bad in low for bad in _NON_ATTRACTION_TERMS):
                    continue
                if any(
                    generic in low
                    for generic in (
                        "various ",
                        "informal ",
                        "early morning",
                        "forest biodiversity",
                        "tribal villages",
                        "machkund region",
                        "viewpoints in ",
                        "coffee and pepper plantations",
                        "visakhapatnam",
                        "clothes",
                        "packing",
                        "mosquito",
                        "sunscreen",
                    )
                ):
                    continue
                if low == region_profile["canonical_name"].lower():
                    continue
                clean_line = _smart_truncate(_clean_wiki_markup(line_s.lstrip("*").strip()), 280)
                clean_title = cand_name.split("(")[0].strip()
                if clean_title.islower():
                    clean_title = clean_title.title()
                cat = _infer_category(f"{clean_title} {clean_line}", current_sec, title_only=clean_title)
                dur, default_cost = _estimate_duration_and_cost(cat, clean_line)
                items.append(
                    {
                        "name": clean_title,
                        "category": cat,
                        "description": clean_line,
                        "lat": None,
                        "lon": None,
                        "wikidata_id": None,
                        "wikipedia_title": link_m.group(1) if link_m else None,
                        "opening_hours": None,
                        "cost_inr": default_cost,
                        "duration_mins": dur,
                        "source_name": "Wikivoyage",
                        "source_url": wv_url,
                        "retrieved_at": retrieved_at,
                        "verification_status": "verified",
                        "confidence_level": "medium",
                        "section": current_sec,
                    }
                )
        return items

    def _discover_wikidata(
        self,
        lat: float,
        lon: float,
        wv_items: list[dict[str, Any]],
        retrieved_at: str,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        results: list[dict[str, Any]] = []
        # Batch resolve any wikidata QIDs found in Wikivoyage first
        qids = [it["wikidata_id"] for it in wv_items if it.get("wikidata_id") and re.match(r"^Q\d+$", str(it["wikidata_id"]))]
        if qids:
            try:
                with httpx.Client(timeout=8.0, headers=HTTP_HEADERS) as client:
                    resp = client.get(
                        "https://www.wikidata.org/w/api.php",
                        params={
                            "action": "wbgetentities",
                            "ids": "|".join(qids[:25]),
                            "props": "claims|labels|descriptions|sitelinks",
                            "languages": "en",
                            "format": "json",
                        },
                    )
                    if resp.status_code == 200:
                        entities = resp.json().get("entities", {})
                        for it in wv_items:
                            qid = it.get("wikidata_id")
                            ent = entities.get(qid) if qid else None
                            if not ent:
                                continue
                            p625 = ent.get("claims", {}).get("P625", [])
                            if p625:
                                val = p625[0].get("mainsnak", {}).get("datavalue", {}).get("value", {})
                                if val.get("latitude") is not None and val.get("longitude") is not None:
                                    it["lat"] = float(val["latitude"])
                                    it["lon"] = float(val["longitude"])
                                    it["confidence_level"] = "high"
                            enwiki = ent.get("sitelinks", {}).get("enwiki", {}).get("title")
                            if enwiki and not it.get("wikipedia_title"):
                                it["wikipedia_title"] = enwiki
            except Exception as exc:
                logger.info("Wikidata entity batch resolve failed: %s", exc)

        # Nearby attractions with English Wikipedia articles via Wikidata SPARQL (<= 48 km)
        sparql = (
            "SELECT ?place ?placeLabel ?placeDescription ?coord ?dist ?article WHERE { "
            f'SERVICE wikibase:around {{ ?place wdt:P625 ?coord . bd:serviceParam wikibase:center "Point({lon} {lat})"^^geo:wktLiteral . '
            'bd:serviceParam wikibase:radius "48" . bd:serviceParam wikibase:distance ?dist . } '
            "OPTIONAL { ?article schema:about ?place ; schema:isPartOf <https://en.wikipedia.org/> . } "
            'SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } '
            "FILTER(BOUND(?article)) } ORDER BY ?dist LIMIT 45"
        )
        try:
            with httpx.Client(timeout=12.0, headers=HTTP_HEADERS) as client:
                r = client.get(
                    "https://query.wikidata.org/sparql",
                    params={"query": sparql, "format": "json"},
                )
                if r.status_code == 200:
                    bindings = r.json().get("results", {}).get("bindings", [])
                    for b in bindings:
                        label = b.get("placeLabel", {}).get("value", "").strip()
                        desc = b.get("placeDescription", {}).get("value", "").strip()
                        coord_raw = b.get("coord", {}).get("value", "")
                        art_url = b.get("article", {}).get("value", "")
                        if not label or re.match(r"^Q\d+$", label):
                            continue
                        low = f"{label} {desc}".lower()
                        if any(noise in low for noise in _NON_ATTRACTION_TERMS):
                            continue
                        # Keep tourist-relevant Wikidata entities (skip random villages without attraction signals unless notable)
                        m_pt = re.search(r"Point\(([-\d.]+)\s+([-\d.]+)\)", coord_raw)
                        if not m_pt:
                            continue
                        p_lon, p_lat = float(m_pt.group(1)), float(m_pt.group(2))
                        qid = b.get("place", {}).get("value", "").rsplit("/", 1)[-1]
                        cat = _infer_category(f"{label} {desc}")
                        if label.lower() in {"eastern ghats", "western ghats", "araku", "araku valley", "araku railway station"}:
                            continue
                        # Strict filter: skip settlements, administrative subdivisions, transit stations, hospitals, schools unless clear tourist POI
                        has_tourist_signal = any(
                            k in low
                            for k in (
                                "beach",
                                "cliff",
                                "park",
                                "temple",
                                "fort",
                                "cave",
                                "fall",
                                "lake",
                                "hill",
                                "peak",
                                "museum",
                                "garden",
                                "tourist",
                                "dam",
                                "reservoir",
                                "lighthouse",
                                "sanctuary",
                                "backwater",
                                "island",
                                "ashram",
                                "monument",
                                "palace",
                                "church",
                                "tunnel",
                                "viewpoint",
                            )
                        )
                        desc_low = desc.lower()
                        is_non_tourist_desc = any(
                            adm in desc_low
                            for adm in (
                                "village in",
                                "hamlet in",
                                "river in",
                                "town in",
                                "city in",
                                "suburb",
                                "neighbourhood",
                                "neighborhood",
                                "human settlement",
                                "census town",
                                "gram panchayat",
                                "railway station",
                                "hospital",
                                "college",
                                "educational institution",
                                "school",
                            )
                        )
                        if not has_tourist_signal and (cat == "attraction" or is_non_tourist_desc or not desc):
                            continue
                        if is_non_tourist_desc and not any(k in label.lower() for k in ("beach", "temple", "fort", "cave", "falls", "park", "museum", "tunnel", "lake", "palace", "cliff")):
                            continue
                        dur, cost = _estimate_duration_and_cost(cat, f"{label} {desc}")
                        results.append(
                            {
                                "name": label,
                                "category": cat,
                                "description": desc or f"Geolocated landmark near destination ({round(float(b.get('dist', {}).get('value', 0)), 1)} km).",
                                "lat": p_lat,
                                "lon": p_lon,
                                "wikidata_id": qid,
                                "source_name": "Wikidata",
                                "source_url": art_url or f"https://www.wikidata.org/wiki/{qid}",
                                "retrieved_at": retrieved_at,
                                "verification_status": "verified",
                                "confidence_level": "high",
                            }
                        )
                    return results, {"status": "live", "candidates_found": len(results)}
        except Exception as exc:
            return results, {"status": "unavailable", "candidates_found": len(results), "note": str(exc)[:120]}
        return results, {"status": "unavailable", "candidates_found": len(results)}

    def _discover_wikipedia(
        self,
        dest_name: str,
        query_name: str,
        lat: float,
        lon: float,
        retrieved_at: str,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        cands: list[dict[str, Any]] = []
        try:
            with httpx.Client(timeout=8.0, headers=HTTP_HEADERS) as client:
                gs = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "list": "geosearch",
                        "gscoord": f"{lat}|{lon}",
                        "gsradius": 10000,
                        "gslimit": 20,
                        "format": "json",
                    },
                )
                sr = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": f"{query_name}",
                        "srlimit": 12,
                        "format": "json",
                    },
                )
                sr2 = client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": f'"{query_name}" tourism OR attractions OR beach OR waterfalls OR caves OR temple OR fort',
                        "srlimit": 8,
                        "format": "json",
                    },
                )
                titles: list[str] = []
                if gs.status_code == 200:
                    for row in gs.json().get("query", {}).get("geosearch", []):
                        titles.append(row["title"])
                if sr.status_code == 200:
                    for row in sr.json().get("query", {}).get("search", []):
                        titles.append(row["title"])
                if sr2.status_code == 200:
                    for row in sr2.json().get("query", {}).get("search", []):
                        titles.append(row["title"])
                titles = list(dict.fromkeys(titles))[:22]
                if titles:
                    det = client.get(
                        "https://en.wikipedia.org/w/api.php",
                        params={
                            "action": "query",
                            "titles": "|".join(titles),
                            "prop": "coordinates|extracts|info",
                            "inprop": "url",
                            "exintro": 1,
                            "explaintext": 1,
                            "format": "json",
                        },
                    )
                    if det.status_code == 200:
                        for p in det.json().get("query", {}).get("pages", {}).values():
                            title = p.get("title", "")
                            ext = (p.get("extract") or "").strip()
                            if not title or any(n in f"{title} {ext}".lower() for n in _NON_ATTRACTION_TERMS):
                                continue
                            ext_head = ext[:220].lower()
                            if (
                                "film" in title.lower()
                                or "film" in ext_head
                                or "movie" in ext_head
                                or "politician" in ext_head
                                or "member of the" in ext_head
                            ):
                                continue
                            if title.lower() in {dest_name.lower(), query_name.lower(), f"{query_name.lower()} valley", "tourism in india by state"} or title.lower().startswith("tourism in "):
                                continue
                            has_tourist_signal = any(
                                k in f"{title} {ext_head}".lower()
                                for k in (
                                    "beach",
                                    "cliff",
                                    "temple",
                                    "fort",
                                    "cave",
                                    "waterfall",
                                    "lake",
                                    "peak",
                                    "museum",
                                    "garden",
                                    "park",
                                    "sanctuary",
                                    "tunnel",
                                    "lighthouse",
                                    "viewpoint",
                                    "island",
                                    "backwater",
                                    "monument",
                                    "palace",
                                )
                            )
                            is_adm_or_infra = any(
                                k in ext_head
                                for k in (
                                    "is a village",
                                    "is a town",
                                    "is a suburb",
                                    "is a census",
                                    "railway station in",
                                    "hospital in",
                                    "college in",
                                    "educational institution",
                                    "gram panchayat",
                                )
                            )
                            if is_adm_or_infra and not has_tourist_signal:
                                continue
                            coords = p.get("coordinates") or []
                            plat = float(coords[0]["lat"]) if coords else None
                            plon = float(coords[0]["lon"]) if coords else None
                            cat = _infer_category(f"{title} {ext}")
                            dur, cost = _estimate_duration_and_cost(cat, f"{title} {ext}")
                            cands.append(
                                {
                                    "name": title,
                                    "category": cat,
                                    "description": _smart_truncate(ext, 260) or f"Encyclopedia-documented place in the {dest_name} region.",
                                    "lat": plat,
                                    "lon": plon,
                                    "duration_mins": dur,
                                    "cost_inr": cost,
                                    "wikipedia_title": title,
                                    "source_name": "Wikipedia",
                                    "source_url": p.get("fullurl") or f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}",
                                    "retrieved_at": retrieved_at,
                                    "verification_status": "verified",
                                    "confidence_level": "high" if coords else "medium",
                                }
                            )
            return cands, {"status": "live", "candidates_found": len(cands)}
        except Exception as exc:
            return cands, {"status": "unavailable", "candidates_found": len(cands), "note": str(exc)[:120]}

    def _discover_overpass(
        self,
        lat: float,
        lon: float,
        retrieved_at: str,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        query = (
            "[out:json][timeout:8];("
            f'node(around:38000,{lat},{lon})[tourism~"attraction|viewpoint|museum|picnic_site|gallery"];'
            f'node(around:38000,{lat},{lon})[natural~"waterfall|cave_entrance"];'
            ");out 35;"
        )
        mirrors = [
            "https://overpass-api.de/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter",
        ]
        last_err = ""
        for url in mirrors:
            try:
                with httpx.Client(timeout=8.0, headers=HTTP_HEADERS) as client:
                    r = client.post(url, data={"data": query})
                    if r.status_code == 200:
                        els = r.json().get("elements", [])
                        cands: list[dict[str, Any]] = []
                        for el in els:
                            tags = el.get("tags") or {}
                            name = tags.get("name:en") or tags.get("name")
                            if not name or len(name.strip()) < 3:
                                continue
                            cat_tag = tags.get("tourism") or tags.get("natural") or "attraction"
                            cat = _infer_category(f"{name} {cat_tag}")
                            dur, cost = _estimate_duration_and_cost(cat, f"{name} {cat_tag}")
                            cands.append(
                                {
                                    "name": name.strip(),
                                    "category": cat,
                                    "description": tags.get("description") or f"OpenStreetMap {cat_tag.replace('_', ' ')} POI.",
                                    "lat": float(el["lat"]),
                                    "lon": float(el["lon"]),
                                    "osm_id": f"{el.get('type', 'node')}/{el.get('id')}",
                                    "opening_hours": tags.get("opening_hours"),
                                    "duration_mins": dur,
                                    "cost_inr": cost,
                                    "source_name": "OpenStreetMap",
                                    "source_url": f"https://www.openstreetmap.org/{el.get('type', 'node')}/{el.get('id')}",
                                    "retrieved_at": retrieved_at,
                                    "verification_status": "verified",
                                    "confidence_level": "high",
                                }
                            )
                        return cands, {"status": "live", "candidates_found": len(cands)}
                    last_err = f"HTTP {r.status_code}"
            except Exception as exc:
                last_err = str(exc)[:100]
        return [], {
            "status": "unavailable",
            "candidates_found": 0,
            "note": f"Overpass API unavailable ({last_err or 'timeout'}); other live geo sources used.",
        }

    def _discover_google_places(
        self,
        dest_name: str,
        lat: float,
        lon: float,
        retrieved_at: str,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        api_key = settings.google_places_key
        if not api_key:
            return [], {
                "status": "not_configured",
                "candidates_found": 0,
                "note": "GOOGLE_PLACES_API_KEY not configured; live Google Places ratings, review counts, and opening hours unavailable.",
            }

        cands: list[dict[str, Any]] = []
        try:
            with httpx.Client(timeout=8.0, headers=HTTP_HEADERS) as client:
                r = client.get(
                    "https://maps.googleapis.com/maps/api/place/textsearch/json",
                    params={
                        "query": f"tourist attractions waterfalls museums viewpoints in {dest_name}",
                        "location": f"{lat},{lon}",
                        "radius": 45000,
                        "key": api_key,
                    },
                )
                if r.status_code == 200:
                    data = r.json()
                    for item in (data.get("results") or [])[:15]:
                        pid = item.get("place_id")
                        loc = (item.get("geometry") or {}).get("location") or {}
                        reviews: list[dict[str, Any]] = []
                        opening_hours_text: Optional[str] = None
                        website: Optional[str] = None
                        if pid:
                            det = client.get(
                                "https://maps.googleapis.com/maps/api/place/details/json",
                                params={
                                    "place_id": pid,
                                    "fields": "opening_hours,reviews,website,business_status",
                                    "key": api_key,
                                },
                            )
                            if det.status_code == 200:
                                dres = det.json().get("result") or {}
                                reviews = dres.get("reviews") or []
                                website = dres.get("website")
                                weekday_text = (dres.get("opening_hours") or {}).get("weekday_text") or []
                                if weekday_text:
                                    opening_hours_text = weekday_text[0]
                        cat = _infer_category(f"{item.get('name', '')} {' '.join(item.get('types') or [])}")
                        dur, cost = _estimate_duration_and_cost(cat, item.get("name", ""))
                        cands.append(
                            {
                                "name": item.get("name"),
                                "place_id": pid,
                                "address": item.get("formatted_address"),
                                "category": cat,
                                "description": item.get("formatted_address") or f"Google Places attraction near {dest_name}.",
                                "lat": float(loc["lat"]) if loc.get("lat") is not None else None,
                                "lon": float(loc["lng"]) if loc.get("lng") is not None else None,
                                "rating": item.get("rating"),
                                "review_count": item.get("user_ratings_total"),
                                "reviews": reviews,
                                "business_status": item.get("business_status"),
                                "opening_hours": opening_hours_text,
                                "duration_mins": dur,
                                "cost_inr": cost,
                                "source_name": "Google Places",
                                "source_url": website or f"https://www.google.com/maps/place/?q=place_id:{pid}",
                                "retrieved_at": retrieved_at,
                                "verification_status": "verified",
                                "confidence_level": "high",
                            }
                        )
                    return cands, {"status": "live", "candidates_found": len(cands)}
        except Exception as exc:
            return [], {"status": "error", "candidates_found": 0, "note": str(exc)[:120]}
        return [], {"status": "unavailable", "candidates_found": 0}

    def _discover_instagram_social(
        self,
        dest_name: str,
        wikivoyage_wikitext: str,
        retrieved_at: str,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        ig_token = settings.instagram_token
        cands: list[dict[str, Any]] = []
        if ig_token:
            # Query official Instagram Graph API hashtag search if permitted token configured
            try:
                tag = re.sub(r"[^a-z0-9]", "", dest_name.lower())
                with httpx.Client(timeout=7.0) as client:
                    hs = client.get(
                        "https://graph.facebook.com/v19.0/ig_hashtag_search",
                        params={"user_id": "me", "q": tag, "access_token": ig_token},
                    )
                    if hs.status_code == 200 and hs.json().get("data"):
                        hid = hs.json()["data"][0]["id"]
                        tm = client.get(
                            f"https://graph.facebook.com/v19.0/{hid}/top_media",
                            params={"user_id": "me", "fields": "caption,permalink,media_type", "access_token": ig_token},
                        )
                        if tm.status_code == 200:
                            for post in (tm.get("data") or [])[:12]:
                                cap = (post.get("caption") or "").strip()
                                if cap:
                                    cands.append(
                                        {
                                            "name": cap.split("\n")[0][:60],
                                            "category": _infer_category(cap),
                                            "description": cap[:240],
                                            "social_signal": True,
                                            "source_name": "Instagram Graph API",
                                            "source_url": post.get("permalink"),
                                            "retrieved_at": retrieved_at,
                                            "verification_status": "provider_sourced",
                                            "confidence_level": "medium",
                                        }
                                    )
                            return cands, {"status": "live", "candidates_found": len(cands)}
            except Exception as exc:
                return [], {
                    "status": "error",
                    "candidates_found": 0,
                    "note": f"Instagram Graph API call failed ({str(exc)[:80]}); no engagement metrics invented.",
                }

        # Extract photography / viral sunrise cues ONLY from sightseeing prose (exclude Eat/Sleep restaurant mentions)
        social_cues = []
        if wikivoyage_wikitext:
            see_do_text = "\n".join(
                m.group(0)
                for m in re.finditer(r"==\s*(?:See|Do|Sights)\s*==.*?(?=\n==[^=]|$)", wikivoyage_wikitext, re.DOTALL | re.IGNORECASE)
            )
            for m in re.finditer(r"([^\n.]*(?:photography|sunrise|sunset|sea of clouds|clouds|viewpoint|panorama|cliff)[^\n.]*\.)", see_do_text, re.IGNORECASE):
                cue = _clean_wiki_markup(m.group(1))
                if len(cue) > 20 and not any(w in cue.lower() for w in ("tandoor", "pancakes", "cocktails", "biriyani", "breakfast")):
                    social_cues.append(_smart_truncate(cue, 160))

        return [], {
            "status": "not_configured",
            "candidates_found": 0,
            "public_photography_cues": social_cues[:5],
            "note": (
                "INSTAGRAM_ACCESS_TOKEN not configured; live Instagram Reels metrics and private posts are unavailable. "
                "Only documented photography spots from open travel guides are noted."
            ),
        }

    def _hydrate_missing_coordinates(
        self,
        raw_candidates: list[dict[str, Any]],
        region_profile: dict[str, Any],
    ) -> None:
        state = region_profile.get("state") or ""
        dest = region_profile["canonical_name"]
        r_lat, r_lon = float(region_profile["latitude"]), float(region_profile["longitude"])

        missing = [
            c
            for c in raw_candidates
            if c.get("lat") is None or c.get("lon") is None
        ]
        if not missing:
            return

        # Batch try Wikipedia titles first, then bounded Nominatim lookup for remaining named attractions
        wiki_titles = [c["wikipedia_title"] for c in missing if c.get("wikipedia_title")]
        if wiki_titles:
            try:
                with httpx.Client(timeout=7.0, headers=HTTP_HEADERS) as client:
                    r = client.get(
                        "https://en.wikipedia.org/w/api.php",
                        params={
                            "action": "query",
                            "titles": "|".join(list(dict.fromkeys(wiki_titles))[:20]),
                            "prop": "coordinates",
                            "format": "json",
                        },
                    )
                    if r.status_code == 200:
                        by_title = {}
                        for p in r.json().get("query", {}).get("pages", {}).values():
                            if p.get("coordinates"):
                                by_title[p.get("title", "").lower()] = p["coordinates"][0]
                        for c in missing:
                            wt = (c.get("wikipedia_title") or "").lower()
                            if wt in by_title:
                                c["lat"] = float(by_title[wt]["lat"])
                                c["lon"] = float(by_title[wt]["lon"])
                                c["confidence_level"] = "high"
            except Exception:
                pass

        still_missing = sorted(
            [
                c
                for c in raw_candidates
                if (c.get("lat") is None or c.get("lon") is None)
                and c.get("category") not in {"food", "shopping"}
            ],
            key=lambda x: (
                0 if any(k in (x.get("name") or "").lower() for k in ("padmapuram", "galikonda", "borra", "katiki", "coffee", "chaparai", "ananthagiri", "tribal")) else 1,
                0 if x.get("source_name") == "Wikivoyage" else 1,
            ),
        )[:8]
        if not still_missing:
            return
        try:
            with httpx.Client(timeout=6.0, headers=HTTP_HEADERS) as client:
                viewbox = f"{r_lon - 0.75},{r_lat + 0.75},{r_lon + 0.75},{r_lat - 0.75}"
                first_call = True
                for c in still_missing:
                    raw_n = c["name"].strip()
                    short_n = re.sub(
                        r"\b(?:gardens?|botanical|view\s*point|point|valley|plantations?|waterfalls?)\b",
                        "",
                        raw_n,
                        flags=re.IGNORECASE,
                    ).strip(" ,-")
                    raw_low = raw_n.lower()
                    if "coffee" in raw_low:
                        candidate_queries = [f"Coffee Museum {dest}", f"{raw_n}, {dest}", short_n]
                    elif "view" in raw_low or "peak" in raw_low:
                        candidate_queries = [f"{short_n} Peak", f"{raw_n}, {dest}", short_n]
                    else:
                        candidate_queries = [f"{raw_n}, {dest}", short_n, raw_n]

                    queries: list[str] = []
                    seen_q: set[str] = set()
                    for q_text in candidate_queries:
                        cleaned = (q_text or "").strip()
                        if len(cleaned) >= 4 and cleaned.lower() not in seen_q:
                            seen_q.add(cleaned.lower())
                            queries.append(cleaned)
                        if len(queries) >= 3:
                            break

                    for q_text in queries:
                        if not first_call:
                            time.sleep(0.35)
                        first_call = False
                        r = client.get(
                            "https://nominatim.openstreetmap.org/search",
                            params={
                                "q": q_text,
                                "format": "jsonv2",
                                "viewbox": viewbox,
                                "bounded": 1,
                                "limit": 1,
                            },
                        )
                        if r.status_code == 200 and r.json():
                            hit = r.json()[0]
                            hlat, hlon = float(hit["lat"]), float(hit["lon"])
                            if haversine_km(r_lat, r_lon, hlat, hlon) <= 75.0:
                                c["lat"] = hlat
                                c["lon"] = hlon
                                c["osm_id"] = f"{hit.get('osm_type', 'node')}/{hit.get('osm_id')}"
                                c["confidence_level"] = "high"
                                break
        except Exception:
            pass

    def _discover_llm_cross_verified(
        self,
        region_profile: dict[str, Any],
        existing_candidates: list[dict[str, Any]],
        interests: list[str],
        retrieved_at: str,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
        if settings.llm_mode == "deterministic_fallback":
            return [], [], {"status": "disabled", "candidates_found": 0, "note": "No LLM key configured."}

        dest = region_profile["canonical_name"]
        state = region_profile.get("state") or ""
        r_lat, r_lon = float(region_profile["latitude"]), float(region_profile["longitude"])
        existing_names = [c["name"] for c in existing_candidates[:25]]

        system_prompt = (
            "You are a factual travel geographer. List ONLY real, well-documented tourist attractions, waterfalls, "
            "caves, museums, viewpoints, coffee experiences, local markets, or authentic regional dishes in and within "
            "60 km of the destination. Never invent establishments, never invent star ratings, review counts, or hours. "
            "Return JSON: {\"attractions\": [{\"name\": str, \"category\": str, \"why_notable\": str, \"search_query\": str}]}"
        )
        user_prompt = (
            f"Destination: {dest} ({state}). User interests: {', '.join(interests) or 'general tourism'}. "
            f"Already discovered: {', '.join(existing_names)}. "
            "Suggest up to 10 important real places or local food/coffee experiences that must not be missed."
        )
        parsed, mode_used = llm_service.generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            fallback_data={"attractions": []},
        )
        proposed = parsed.get("attractions") or []
        if not proposed:
            return [], [], {"status": mode_used, "candidates_found": 0}

        verified: list[dict[str, Any]] = []
        unverified_rejected: list[dict[str, Any]] = []

        # Verify each proposed candidate against existing verified items OR Nominatim/Wikipedia within 80km
        try:
            with httpx.Client(timeout=6.0, headers=HTTP_HEADERS) as client:
                viewbox = f"{r_lon - 0.85},{r_lat + 0.85},{r_lon + 0.85},{r_lat - 0.85}"
                for item in proposed[:10]:
                    name = str(item.get("name") or "").strip()
                    if not name or len(name) < 3:
                        continue
                    why = str(item.get("why_notable") or "").strip()
                    cat = _infer_category(f"{name} {item.get('category', '')} {why}")
                    dur, cost = _estimate_duration_and_cost(cat, f"{name} {why}")

                    # 1. Does it corroborate an already-verified candidate?
                    matched_existing = next(
                        (e for e in existing_candidates if _name_similarity(e["name"], name) >= 0.6),
                        None,
                    )
                    if matched_existing:
                        verified.append(
                            {
                                "name": matched_existing["name"],
                                "category": cat,
                                "description": why or matched_existing.get("description", ""),
                                "lat": matched_existing.get("lat"),
                                "lon": matched_existing.get("lon"),
                                "duration_mins": dur,
                                "cost_inr": cost,
                                "source_name": f"AI Verified via {matched_existing.get('source_name', 'Geo')}",
                                "source_url": matched_existing.get("source_url"),
                                "retrieved_at": retrieved_at,
                                "verification_status": "verified",
                                "confidence_level": "high",
                            }
                        )
                        continue

                    # 2. Verify independently on Nominatim bounded to region OR Wikipedia title lookup
                    geo_verified = False
                    v_lat: Optional[float] = None
                    v_lon: Optional[float] = None
                    v_url: Optional[str] = None
                    v_src = "OpenStreetMap Nominatim"

                    try:
                        q_s = str(item.get("search_query") or f"{name}, {dest}")
                        nr = client.get(
                            "https://nominatim.openstreetmap.org/search",
                            params={"q": q_s, "format": "jsonv2", "viewbox": viewbox, "bounded": 1, "limit": 1},
                        )
                        if nr.status_code == 200 and nr.json():
                            hit = nr.json()[0]
                            v_lat, v_lon = float(hit["lat"]), float(hit["lon"])
                            if haversine_km(r_lat, r_lon, v_lat, v_lon) <= 85.0:
                                geo_verified = True
                                v_url = f"https://www.openstreetmap.org/{hit.get('osm_type', 'node')}/{hit.get('osm_id')}"
                    except Exception:
                        pass

                    if not geo_verified:
                        try:
                            wr = client.get(
                                "https://en.wikipedia.org/w/api.php",
                                params={
                                    "action": "query",
                                    "list": "search",
                                    "srsearch": f"{name} {dest}",
                                    "srlimit": 2,
                                    "format": "json",
                                },
                            )
                            if wr.status_code == 200:
                                hits = wr.json().get("query", {}).get("search", [])
                                for h in hits:
                                    if _name_similarity(h["title"], name) >= 0.45 or dest.lower() in h.get("snippet", "").lower():
                                        geo_verified = True
                                        v_src = "Wikipedia"
                                        v_url = f"https://en.wikipedia.org/wiki/{urllib.parse.quote(h['title'].replace(' ', '_'))}"
                                        break
                        except Exception:
                            pass

                    if geo_verified:
                        verified.append(
                            {
                                "name": name,
                                "category": cat,
                                "description": why or f"Verified regional attraction near {dest}.",
                                "lat": v_lat,
                                "lon": v_lon,
                                "duration_mins": dur,
                                "cost_inr": cost,
                                "source_name": v_src,
                                "source_url": v_url,
                                "retrieved_at": retrieved_at,
                                "verification_status": "verified",
                                "confidence_level": "high" if v_lat is not None else "medium",
                            }
                        )
                    else:
                        # Local food dishes (e.g. Bamboo Chicken) without physical POI coords are valid culinary experiences if non-fabricated;
                        # physical places without verification are rejected cleanly as unverified
                        if cat == "food":
                            unverified_rejected.append(
                                {
                                    "name": name,
                                    "category": cat,
                                    "reason": "Culinary specialty could not be bound to a verified standalone venue via map API; noted separately as local dish idea.",
                                    "verification_status": "ai_suggested_unverified",
                                }
                            )
                        else:
                            unverified_rejected.append(
                                {
                                    "name": name,
                                    "category": cat,
                                    "reason": "Could not verify attraction existence or coordinates against live OpenStreetMap/Wikipedia providers.",
                                    "verification_status": "unverified_rejected",
                                }
                            )
        except Exception as exc:
            logger.info("LLM cross-verification error: %s", exc)

        return verified, unverified_rejected, {
            "status": mode_used,
            "candidates_found": len(verified),
            "rejected_unverified": len(unverified_rejected),
        }

    def normalize_and_deduplicate(
        self,
        raw_candidates: list[dict[str, Any]],
        region_center: tuple[float, float],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Stage C: Deduplicate across sources by ID, coordinate proximity, and normalized name similarity."""
        r_lat, r_lon = region_center
        merged: list[dict[str, Any]] = []
        rejected_unverified: list[dict[str, Any]] = []

        for raw in raw_candidates:
            name = str(raw.get("name") or "").strip()
            if not name:
                continue
            if name.lower() in {"eastern ghats", "western ghats", "araku valley", "araku"} or any(
                n in f"{name} {raw.get('description', '')}".lower() for n in _NON_ATTRACTION_TERMS
            ):
                continue
            lat = raw.get("lat")
            lon = raw.get("lon")
            # Reject physical attractions lacking any coordinates AND lacking corroborated guide provenance
            has_coords = lat is not None and lon is not None

            target: Optional[dict[str, Any]] = None
            for existing in merged:
                if raw.get("place_id") and raw["place_id"] == existing.get("place_id"):
                    target = existing
                    break
                if raw.get("wikidata_id") and raw["wikidata_id"] == existing.get("wikidata_id"):
                    target = existing
                    break
                sim = _name_similarity(name, existing["name"])
                if sim >= 0.72:
                    target = existing
                    break
                if (
                    has_coords
                    and existing.get("lat") is not None
                    and existing.get("lon") is not None
                    and haversine_km(float(lat), float(lon), float(existing["lat"]), float(existing["lon"])) <= 0.65
                    and sim >= 0.45
                ):
                    target = existing
                    break

            src_entry = {
                "source_name": raw.get("source_name", "Travel Guide"),
                "source_url": raw.get("source_url"),
                "retrieved_at": raw.get("retrieved_at") or _utc_now_iso(),
                "verification_status": raw.get("verification_status", "verified"),
            }

            if target is not None:
                # Merge evidence & fill missing richer attributes without inventing data
                existing_sources = {s["source_name"] for s in target["source_evidence"]}
                if src_entry["source_name"] not in existing_sources:
                    target["source_evidence"].append(src_entry)
                if len(str(raw.get("description", ""))) > len(str(target.get("description", ""))):
                    target["description"] = raw["description"]
                if not target.get("section") and raw.get("section"):
                    target["section"] = raw["section"]
                elif str(raw.get("section") or "").lower() in {"see", "do"} and str(target.get("section") or "").lower() not in {"see", "do"}:
                    target["section"] = raw["section"]
                if (target.get("lat") is None or target.get("lon") is None) and has_coords:
                    target["lat"] = float(lat)
                    target["lon"] = float(lon)
                if target.get("rating") is None and raw.get("rating") is not None:
                    target["rating"] = raw["rating"]
                    target["review_count"] = raw.get("review_count")
                if not target.get("reviews") and raw.get("reviews"):
                    target["reviews"] = raw["reviews"]
                if not target.get("opening_hours") and raw.get("opening_hours"):
                    target["opening_hours"] = raw["opening_hours"]
                if target.get("confidence_level") != "high" and raw.get("confidence_level") == "high":
                    target["confidence_level"] = "high"
                continue

            if not has_coords and raw.get("source_name") not in {"Wikivoyage", "Wikipedia"} and raw.get("category") not in {"food", "shopping", "local_experience"}:
                rejected_unverified.append(
                    {
                        "name": name,
                        "category": raw.get("category", "attraction"),
                        "reason": "Lacked verifiable coordinates across map providers.",
                        "verification_status": "unverified_rejected",
                    }
                )
                continue

            dist_km = (
                haversine_km(r_lat, r_lon, float(lat), float(lon))
                if has_coords
                else None
            )
            zone = self._classify_zone(dist_km, raw.get("section", ""), raw.get("description", ""))
            dur, cost = _estimate_duration_and_cost(raw.get("category", "attraction"), raw.get("description", ""))

            merged.append(
                {
                    "id": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"),
                    "name": name,
                    "category": raw.get("category") or _infer_category(f"{name} {raw.get('description', '')}"),
                    "lat": float(lat) if has_coords else None,
                    "lon": float(lon) if has_coords else None,
                    "distance_from_center_km": dist_km,
                    "geographic_zone": zone,
                    "address": raw.get("address"),
                    "place_id": raw.get("place_id"),
                    "wikidata_id": raw.get("wikidata_id"),
                    "osm_id": raw.get("osm_id"),
                    "rating": raw.get("rating"),
                    "review_count": raw.get("review_count"),
                    "reviews": raw.get("reviews") or [],
                    "opening_hours": raw.get("opening_hours"),
                    "opening_hours_source": "provider" if raw.get("opening_hours") else "unavailable",
                    "duration_mins": int(raw.get("duration_mins") or dur),
                    "cost_inr": float(raw["cost_inr"]) if raw.get("cost_inr") is not None else cost,
                    "description": raw.get("description", ""),
                    "business_status": raw.get("business_status"),
                    "source_evidence": [src_entry],
                    "source_name": src_entry["source_name"],
                    "source_url": src_entry["source_url"],
                    "retrieved_at": src_entry["retrieved_at"],
                    "verification_status": src_entry["verification_status"],
                    "confidence_level": "high" if (len(src_entry["source_name"]) > 0 and has_coords) else "medium",
                    "section": raw.get("section", ""),
                }
            )

        # Recompute geographic_zone cleanly after coordinate hydration
        for m in merged:
            if m.get("lat") is not None and m.get("lon") is not None:
                m["distance_from_center_km"] = haversine_km(r_lat, r_lon, float(m["lat"]), float(m["lon"]))
                m["geographic_zone"] = self._classify_zone(
                    m["distance_from_center_km"], m.get("section", ""), m.get("description", "")
                )

        return merged, rejected_unverified

    @staticmethod
    def _classify_zone(distance_km: Optional[float], section: str, description: str) -> str:
        desc_l = f"{section} {description}".lower()
        if any(k in desc_l for k in ("require local guidance", "offbeat exploration", "jeep", "difficult")) and (
            distance_km is None or distance_km > 12
        ):
            return "challenging_access"
        if section.lower() == "go next" or (distance_km is not None and distance_km > 28):
            return "day_trip" if (distance_km is None or distance_km <= 80) else "extended_excursion"
        if distance_km is None:
            return "nearby"
        if distance_km <= 8.0:
            return "town_center"
        if distance_km <= 28.0:
            return "nearby"
        if distance_km <= 80.0:
            return "day_trip"
        return "extended_excursion"


attraction_discovery_service = AttractionDiscoveryService()
