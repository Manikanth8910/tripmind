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
  out = out.replace(/\b(Train|Flight)\s+arrival\s+at\s+/gi, "$1 arrives at ");
  out = out.replace(/\s*->\s*/g, ", then ");
  out = out.replace(/~(\d+)\s*m\b/g, "~$1 min");
  if (compactArrivalPrefix) {
    out = out.replace(
      /^(?:Train|Flight)\s+arrives\s+at\s+.+?,\s*then\s+/i,
      "Station transfer: "
    );
  }
  return out;
}
