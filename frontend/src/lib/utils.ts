import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatINR(amount: number | undefined | null): string {
  const val = Number(amount ?? 0);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(val);
}

export function titleCase(str: string): string {
  return str
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export interface ParsedClockTime {
  time: string;
  dayOffset: number;
  dayNote: string | null;
  formatted: string;
  isValid: boolean;
}

/**
 * Parse 24h strings like "11:10" or "06:45 (+1d)" into clean 12h time + plain-English day offset.
 */
export function parseClockTime(raw?: string | null): ParsedClockTime {
  if (!raw) {
    return {
      time: "Unavailable",
      dayOffset: 0,
      dayNote: null,
      formatted: "Unavailable",
      isValid: false,
    };
  }

  let cleaned = String(raw).trim();
  if (
    !cleaned ||
    cleaned.toLowerCase() === "unavailable" ||
    cleaned.toLowerCase() === "n/a"
  ) {
    return {
      time: "Unavailable",
      dayOffset: 0,
      dayNote: null,
      formatted: "Unavailable",
      isValid: false,
    };
  }

  let dayOffset = 0;
  const dayMatch = cleaned.match(/\(\s*\+?(\d+)\s*d\s*\)|\+(\d+)\s*d\b/i);
  if (dayMatch) {
    dayOffset = Number(dayMatch[1] || dayMatch[2] || 0);
    cleaned = cleaned.replace(dayMatch[0], "").trim();
  }

  if (cleaned.includes("T")) {
    const timePart = cleaned.split("T").pop() || cleaned;
    cleaned = timePart.slice(0, 5);
  }

  const dayNote =
    dayOffset === 1 ? "Next day" : dayOffset > 1 ? `+${dayOffset} days` : null;

  if (/\b(am|pm)\b/i.test(cleaned)) {
    const normalized = cleaned
      .replace(/\s+/g, " ")
      .replace(/\b(am|pm)(?:\s+\1)+\b/gi, "$1")
      .toUpperCase();
    return {
      time: normalized,
      dayOffset,
      dayNote,
      formatted: dayNote ? `${normalized} (${dayNote})` : normalized,
      isValid: true,
    };
  }

  const hm = cleaned.match(/^(\d{1,2}):(\d{2})(?::\d{2})?$/);
  if (hm) {
    const h24 = Number(hm[1]);
    const mins = hm[2];
    if (h24 >= 0 && h24 <= 23) {
      const period = h24 >= 12 ? "PM" : "AM";
      const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
      const formattedTime = `${h12}:${mins} ${period}`;
      return {
        time: formattedTime,
        dayOffset,
        dayNote,
        formatted: dayNote ? `${formattedTime} (${dayNote})` : formattedTime,
        isValid: true,
      };
    }
  }

  return {
    time: cleaned,
    dayOffset,
    dayNote,
    formatted: dayNote ? `${cleaned} (${dayNote})` : cleaned,
    isValid: true,
  };
}

export function formatTimeWithDay(raw?: string | null): string {
  return parseClockTime(raw).formatted;
}

export function formatScheduleRange(
  dep?: string | null,
  arr?: string | null
): string {
  const d = parseClockTime(dep);
  const a = parseClockTime(arr);
  if (!d.isValid && !a.isValid) return "Schedule unavailable";
  return `${d.formatted} → ${a.formatted}`;
}

export function formatStopsOrTransfers(
  count?: number | string | null,
  mode?: string
): string {
  if (count === null || count === undefined || count === "") {
    return "Transfers unavailable";
  }
  const n = Number(count);
  if (Number.isNaN(n)) return String(count);
  if (mode === "flight") {
    if (n === 0) return "Nonstop";
    return n === 1 ? "1 stop" : `${n} stops`;
  }
  if (n === 0) return "Direct";
  return n === 1 ? "1 transfer" : `${n} transfers`;
}

export function formatServiceCode(
  code?: string | number | null,
  mode?: string
): string | null {
  if (code === null || code === undefined) return null;
  const clean = String(code).replace(/^#/, "").trim();
  if (!clean) return null;
  if (mode === "flight") {
    return clean.toLowerCase().startsWith("flight") ? clean : `Flight ${clean}`;
  }
  if (mode === "bus") {
    const lower = clean.toLowerCase();
    if (lower.startsWith("bus") || lower.startsWith("coach")) return clean;
    if (/(?:SLPR|VLV|GAR|ARV|RTC-|INTR)/i.test(clean)) return `Coach ${clean}`;
    return `Bus ${clean}`;
  }
  if (mode === "train") {
    const lower = clean.toLowerCase();
    if (lower.startsWith("train")) return clean;
    if (lower.startsWith("via ") || lower.startsWith("connecting") || lower.startsWith("gateway")) {
      return clean;
    }
    if (clean.includes("+") || clean.includes("/")) return `Trains ${clean}`;
    return `Train ${clean}`;
  }
  return /^\d+$/.test(clean) ? `Train ${clean}` : clean;
}

export function pluralize(
  count: number,
  singular: string,
  plural?: string
): string {
  return `${count} ${count === 1 ? singular : (plural ?? `${singular}s`)}`;
}

export function formatTimeWindow(
  start?: string | null,
  end?: string | null
): string {
  const s = parseClockTime(start);
  const e = parseClockTime(end);
  if (s.isValid && e.isValid) return `${s.time} – ${e.time}`;
  if (s.isValid) return s.formatted;
  return "Flexible timing";
}

export function formatDurationMinutes(mins?: number | null): string | null {
  if (!mins || mins <= 0) return null;
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  if (h === 0) return `${m} min`;
  if (m === 0) return `${h} hr${h > 1 ? "s" : ""}`;
  return `${h}h ${m}m`;
}

export function formatOpeningHours(hours?: string | null): string | null {
  if (!hours) return null;
  const cleaned = hours.trim();
  if (
    !cleaned ||
    cleaned === "00:00-23:59" ||
    cleaned === "00:00–23:59" ||
    cleaned.toLowerCase() === "24 hours"
  ) {
    return null;
  }
  const parts = cleaned.split(/\s*[-–]\s*/);
  if (parts.length === 2) {
    const o = parseClockTime(parts[0]);
    const c = parseClockTime(parts[1]);
    if (o.isValid && c.isValid) return `Open ${o.time} – ${c.time}`;
  }
  return `Open ${cleaned}`;
}

export function formatCategoryLabel(category?: string | null): string {
  if (!category) return "Activity";
  const key = category.trim().toLowerCase();
  if (key === "checkin") return "Check-in";
  if (key === "food") return "Dining";
  if (key === "attraction") return "Sightseeing";
  return titleCase(category);
}

function replaceInline24hTimes(text: string): string {
  // Replace HH:MM (+Nd) first to avoid nested parentheses
  let out = text.replace(
    /\b(\d{1,2}:\d{2})\s*\(\s*\+?(\d+)\s*d\s*\)/gi,
    (_m, hhmm: string, d: string) => {
      const parsed = parseClockTime(`${hhmm} (+${d}d)`);
      return parsed.dayNote ? `${parsed.time} · ${parsed.dayNote}` : parsed.time;
    }
  );
  // Replace remaining standalone HH:MM tokens (only when NOT already followed by AM/PM)
  out = out.replace(
    /(^|[\s(@])(\d{1,2}:\d{2})(?!\s*(?:am|pm)\b)(?=$|[\s).,;–-])/gi,
    (m, prefix: string, hhmm: string) => {
      const parsed = parseClockTime(hhmm);
      return parsed.isValid ? `${prefix}${parsed.time}` : m;
    }
  );
  // Guard against any pre-existing doubled AM/PM tokens
  out = out.replace(/\b(AM|PM)(?:\s+\1)+\b/gi, (_m, p) => p.toUpperCase());
  return out;
}

export function humanizeScheduleText(text?: string | null): string {
  if (!text) return "";
  let out = replaceInline24hTimes(text.trim());
  out = out.replace(/\[Hindsight[^\]]*\]\s*/gi, "Personalized match · ");
  out = out.replace(
    /^Depart\s+(.+?)\s*\(([^)]+)\)\s+arriving\s+(.+?)\s*\(([^)]+)\)\.?\s*(.*)$/i,
    (_m, orig, t1, dst, t2, rest) => {
      const tail = rest?.trim() ? ` · ${rest.trim()}` : "";
      return `Departs ${orig} (${t1}) → Arrives ${dst} (${t2})${tail}`;
    }
  );
  return out;
}

export function humanizeTransportSuggestion(
  text?: string | null,
  compactArrivalPrefix = false
): string {
  if (!text) return "";
  let out = replaceInline24hTimes(text.trim());
  out = out.replace(/\b(Train|Flight|Bus)\s+arrival\s+at\s+/gi, "$1 arrives at ");
  out = out.replace(/\s*->\s*/g, ", then ");
  out = out.replace(/~(\d+)\s*m\b/g, "~$1 min");
  if (compactArrivalPrefix) {
    out = out.replace(
      /^(?:Train|Flight|Bus)\s+arrives\s+at\s+.+?,\s*then\s+/i,
      "Station transfer: "
    );
  }
  return out;
}

export interface SelectableTrip {
  id: number;
  title: string;
  origin?: string;
  destination?: string;
  start_date?: string;
  days?: number;
  status?: string;
  travellers_count?: number;
  total_budget?: number;
  selected_tier?: string;
}

export function normalizePlaceLabel(val?: string | null): string {
  const cleaned = String(val ?? "").trim();
  if (!cleaned) return "";
  return cleaned
    .split(/(\s*→\s*|\s+to\s+|\s*-\s*)/i)
    .map((part) => {
      if (/^(?:\s*→\s*|\s+to\s+|\s*-\s*)$/i.test(part)) return part;
      // Only title-case segments that are entirely lowercase or multi-word lowercase
      return part.replace(/\b[a-z][a-z']*/g, (w) => w.charAt(0).toUpperCase() + w.slice(1));
    })
    .join("");
}

function formatShortTripDate(raw?: string): string {
  if (!raw) return "";
  const m = raw.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!m) return raw;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  if (Number.isNaN(d.getTime())) return raw;
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

/**
 * Deduplicate trip lists for UI dropdown selectors without mutating user records.
 * - `route`: collapses trips sharing origin, destination, days & start_date (ideal for Route Atlas).
 * - `exact`: collapses identical trip clones sharing route, schedule, travellers, budget & tier.
 */
export function dedupeTripsForSelector<T extends SelectableTrip>(
  trips: T[],
  preserveId?: string | null,
  mode: "route" | "exact" = "exact"
): T[] {
  const bestByKey = new Map<string, T>();
  const priority = (t: T): number => {
    if (preserveId && String(t.id) === String(preserveId)) return 3;
    if (t.status === "confirmed") return 2;
    return 1;
  };

  for (const t of trips) {
    const orig = (t.origin || t.title || "").trim().toLowerCase();
    const dest = (t.destination || "").trim().toLowerCase();
    const baseKey = `${orig}::${dest}::${t.days ?? ""}::${t.start_date || ""}`;
    const key =
      mode === "route"
        ? baseKey
        : `${baseKey}::${t.travellers_count ?? ""}::${t.total_budget ?? ""}::${t.selected_tier || ""}`;

    const existing = bestByKey.get(key);
    if (!existing) {
      bestByKey.set(key, t);
      continue;
    }
    const pNew = priority(t);
    const pOld = priority(existing);
    if (pNew > pOld || (pNew === pOld && t.id > existing.id)) {
      bestByKey.set(key, t);
    }
  }
  return Array.from(bestByKey.values());
}

export function formatTripOptionLabel(
  trip: SelectableTrip,
  options?: { includeBudget?: boolean; includeStatus?: boolean }
): string {
  const orig = normalizePlaceLabel(trip.origin);
  const dest = normalizePlaceLabel(trip.destination);
  const baseRoute = orig && dest ? `${orig} → ${dest}` : normalizePlaceLabel(trip.title);
  const parts: string[] = [baseRoute];
  if (trip.days) parts.push(`${trip.days}D`);
  const d = formatShortTripDate(trip.start_date);
  if (d) parts.push(d);
  if (options?.includeBudget && trip.total_budget) {
    parts.push(formatINR(trip.total_budget));
  }
  if (options?.includeStatus !== false && trip.status === "confirmed") {
    parts.push("Confirmed");
  }
  return parts.join(" · ");
}

export const MAX_TRAVEL_DATE = "2030-12-31";
export const MIN_FALLBACK_TRAVEL_DATE = "2026-01-01";

export function getTodayIsoDate(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function validateIsoDate(
  value?: string | null,
  options?: { allowPast?: boolean; label?: string }
): string | null {
  const label = options?.label || "Date";
  const clean = (value || "").trim();
  if (!clean) return `${label} is required.`;
  const m = clean.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) {
    return `${label} must use a valid 4-digit year (YYYY-MM-DD).`;
  }
  const year = Number(m[1]);
  const month = Number(m[2]);
  const day = Number(m[3]);
  if (year < 2026 || year > 2030) {
    return `${label} year must be between 2026 and 2030.`;
  }
  const probe = new Date(Date.UTC(year, month - 1, day));
  if (
    Number.isNaN(probe.getTime()) ||
    probe.getUTCFullYear() !== year ||
    probe.getUTCMonth() !== month - 1 ||
    probe.getUTCDate() !== day
  ) {
    return `${label} is not a valid calendar date.`;
  }
  if (!options?.allowPast) {
    const today = getTodayIsoDate();
    if (clean < today) {
      return `${label} cannot be in the past (must be ${today} or later).`;
    }
  }
  return null;
}

export function validateDateRange(
  start?: string | null,
  end?: string | null,
  options?: { requireEnd?: boolean; maxDays?: number; allowPast?: boolean }
): string | null {
  const startErr = validateIsoDate(start, {
    allowPast: options?.allowPast,
    label: "Departure date",
  });
  if (startErr) return startErr;

  const cleanEnd = (end || "").trim();
  if (!cleanEnd) {
    return options?.requireEnd ? "Return date is required." : null;
  }

  const endErr = validateIsoDate(cleanEnd, {
    allowPast: options?.allowPast,
    label: "Return date",
  });
  if (endErr) return endErr;

  if (cleanEnd < (start || "").trim()) {
    return "Return date cannot be earlier than departure date.";
  }

  const maxDays = options?.maxDays ?? 21;
  const sDate = new Date(`${(start || "").trim()}T00:00:00Z`);
  const eDate = new Date(`${cleanEnd}T00:00:00Z`);
  const days = Math.round((eDate.getTime() - sDate.getTime()) / (1000 * 60 * 60 * 24)) + 1;
  if (days > maxDays) {
    return `Trip duration cannot exceed ${maxDays} days (selected ${days} days).`;
  }
  return null;
}

const PROVIDER_SOURCE_LABELS: Record<string, string> = {
  demo_bus_corridors: "Published Bus Corridor",
  reclaim_city_transit: "Live State RTC / GTFS",
  reclaim_city_gtfs: "Published GTFS Transit",
  reclaim_city_gps: "Live Transit GPS",
  authorized_bus_api: "Live Bus Feed",
  simulated_irctc_demo: "Published Rail Schedule",
  railradar_api: "RailRadar Live",
  authorized_rail_api: "Live Rail Feed",
  demo_flight_dataset: "Published Flight Schedule",
  duffel_api: "Duffel Live",
  serpapi_google_flights: "Google Flights Live",
  aviationstack_api: "Aviationstack Live",
  demo_estimate: "Estimated Stay Rates",
  authorized_hotel_api: "Live Hotel Provider",
  demo_memory: "Local Memory",
  live_hindsight: "Hindsight Cloud",
  local_fallback: "Local Memory",
  google_oauth_live: "Google OAuth Active",
  google_identity_services: "Google Client ID Active",
  not_configured: "Awaiting Setup",
  demo_mode: "Published Schedules",
  openweathermap_live: "OpenWeatherMap Live",
  open_meteo_with_seasonal_fallback: "Open-Meteo Weather",
};

export function formatProviderSourceLabel(
  raw?: string | null,
  fallback = "Published Schedule"
): string {
  if (!raw) return fallback;
  const key = raw.trim();
  if (PROVIDER_SOURCE_LABELS[key]) return PROVIDER_SOURCE_LABELS[key];
  return titleCase(key);
}
