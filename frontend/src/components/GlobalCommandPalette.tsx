"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Compass,
  MapPin,
  Route,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import { apiRequest, getToken } from "@/lib/api";
import {
  ACCOUNT_NAV_ITEMS,
  PRIMARY_NAV_CATEGORIES,
  UTILITY_NAV_ITEMS,
} from "@/lib/navigation";
import { dedupeTripsForSelector, formatINR } from "@/lib/utils";

interface CommandEntry {
  id: string;
  group: "Actions" | "Features" | "Destinations" | "Your Trips";
  title: string;
  subtitle: string;
  href: string;
  searchBlob: string;
}

interface DestResult {
  id: number;
  name: string;
  state: string;
  tagline: string;
  avg_daily_budget_inr: number;
}

interface TripResult {
  id: number;
  title: string;
  origin: string;
  destination: string;
  start_date: string;
  days: number;
  total_budget: number;
}

const QUICK_ACTIONS: CommandEntry[] = [
  {
    id: "act-plan-journey",
    group: "Actions",
    title: "Plan a New Journey",
    subtitle: "Search rails, flights, stays & compose a day-wise itinerary",
    href: "/planner",
    searchBlob: "plan new journey create trip search flights trains hotels planner",
  },
  {
    id: "act-what-if",
    group: "Actions",
    title: "Run What-If Scenario Simulator",
    subtitle: "Adjust budget, days, transport mode or stay proximity inside Plan",
    href: "/planner?tool=what-if",
    searchBlob: "what-if simulator budget delta extra days compare scenario",
  },
  {
    id: "act-search-rail",
    group: "Actions",
    title: "Search Date-Specific Trains",
    subtitle: "Compare train corridors, classes & fares in Railway Intelligence",
    href: "/railways",
    searchBlob: "trains rail corridor irctc schedule availability tickets",
  },
  {
    id: "act-report-disruption",
    group: "Actions",
    title: "Report or Recover from Disruption",
    subtitle: "Inspect cascading delay impact & Hindsight recovery plans",
    href: "/rescue",
    searchBlob: "delay disruption rescue missed connection recovery emergency",
  },
  {
    id: "act-audit-feasibility",
    group: "Actions",
    title: "Audit Trip Reality & Timing Conflicts",
    subtitle: "Inspect deterministic schedule, budget & weather scores",
    href: "/reality-checker",
    searchBlob: "reality checker audit timing feasibility warnings",
  },
  {
    id: "act-hindsight-demo",
    group: "Actions",
    title: "Inspect Hindsight Learning & Digital Twin",
    subtitle: "Compare Without vs With Hindsight personalisation",
    href: "/intelligence",
    searchBlob: "hindsight digital twin memory retain recall reflect before after",
  },
];

export function GlobalCommandPalette({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const [destinations, setDestinations] = useState<DestResult[]>([]);
  const [trips, setTrips] = useState<TripResult[]>([]);
  const [loadedData, setLoadedData] = useState(false);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setActiveIndex(0);
    const timer = setTimeout(() => inputRef.current?.focus(), 20);

    if (!loadedData) {
      Promise.all([
        apiRequest<{ destinations: DestResult[] }>("/api/destinations", {
          auth: false,
        }).catch(() => ({ destinations: [] })),
        getToken()
          ? apiRequest<{ trips: TripResult[] }>("/api/trips").catch(() => ({
              trips: [],
            }))
          : Promise.resolve({ trips: [] }),
      ]).then(([destRes, tripRes]) => {
        setDestinations(destRes.destinations || []);
        setTrips(dedupeTripsForSelector(tripRes.trips || [], null, "exact"));
        setLoadedData(true);
      });
    }

    return () => clearTimeout(timer);
  }, [open, loadedData]);

  const allEntries = useMemo<CommandEntry[]>(() => {
    const featureEntries: CommandEntry[] = [
      ...PRIMARY_NAV_CATEGORIES.flatMap((cat) =>
        cat.items.map((item) => ({
          id: `feat-${item.id}`,
          group: "Features" as const,
          title: item.label,
          subtitle: `${cat.label} · ${item.description}`,
          href: item.href,
          searchBlob: `${cat.label} ${item.label} ${item.description} ${(item.keywords || []).join(" ")}`.toLowerCase(),
        }))
      ),
      ...ACCOUNT_NAV_ITEMS.map((item) => ({
        id: `feat-${item.id}`,
        group: "Features" as const,
        title: item.label,
        subtitle: `Account · ${item.description}`,
        href: item.href,
        searchBlob: `account ${item.label} ${item.description} ${(item.keywords || []).join(" ")}`.toLowerCase(),
      })),
      ...UTILITY_NAV_ITEMS.map((item) => ({
        id: `feat-${item.id}`,
        group: "Features" as const,
        title: item.label,
        subtitle: item.description,
        href: item.href,
        searchBlob: `${item.label} ${item.description} ${(item.keywords || []).join(" ")}`.toLowerCase(),
      })),
    ];

    const destEntries: CommandEntry[] = destinations.map((d) => ({
      id: `dest-${d.id}`,
      group: "Destinations",
      title: d.name,
      subtitle: `${d.state} · ~${formatINR(d.avg_daily_budget_inr)}/day · ${d.tagline}`,
      href: `/destinations?view=intelligence&highlight=${encodeURIComponent(d.name)}`,
      searchBlob: `destination dossier ${d.name} ${d.state} ${d.tagline}`.toLowerCase(),
    }));

    const tripEntries: CommandEntry[] = trips.map((t) => ({
      id: `trip-${t.id}`,
      group: "Your Trips",
      title: t.title,
      subtitle: `${t.origin} → ${t.destination} · ${t.start_date} (${t.days}D) · Cap ${formatINR(t.total_budget)}`,
      href: `/trips/${t.id}`,
      searchBlob: `trip itinerary ${t.title} ${t.origin} ${t.destination} ${t.start_date}`.toLowerCase(),
    }));

    return [...tripEntries, ...destEntries, ...featureEntries, ...QUICK_ACTIONS];
  }, [destinations, trips]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) {
      return [
        ...allEntries.filter((e) => e.group === "Your Trips").slice(0, 3),
        ...QUICK_ACTIONS.slice(0, 4),
        ...allEntries.filter((e) => e.group === "Destinations").slice(0, 3),
        ...allEntries.filter((e) => e.group === "Features").slice(0, 6),
      ];
    }
    const tokens = q.split(/\s+/).filter(Boolean);
    const matched = allEntries
      .filter((entry) =>
        tokens.every((tok) => entry.searchBlob.includes(tok) || entry.title.toLowerCase().includes(tok))
      )
      .slice(0, 12);

    // Always allow researching or planning ANY custom place (e.g. Varkala, Araku, Shimla) via Live Atlas
    const cleanQuery = query.trim();
    if (cleanQuery.length >= 3) {
      const hasExactDest = matched.some(
        (m) => m.group === "Destinations" && m.title.toLowerCase() === q
      );
      if (!hasExactDest) {
        matched.push({
          id: `live-dest-${q}`,
          group: "Destinations",
          title: `Explore "${cleanQuery}" (Live Atlas Research)`,
          subtitle: `Discover attractions, stays, dining & weather for ${cleanQuery}`,
          href: `/destinations?view=intelligence&highlight=${encodeURIComponent(cleanQuery)}`,
          searchBlob: q,
        });
        matched.push({
          id: `live-plan-${q}`,
          group: "Actions",
          title: `Plan Trip to "${cleanQuery}"`,
          subtitle: `Open AI Trip Planner pre-filled with ${cleanQuery}`,
          href: `/planner?destination=${encodeURIComponent(cleanQuery)}`,
          searchBlob: q,
        });
      }
    }
    return matched;
  }, [allEntries, query]);

  useEffect(() => {
    setActiveIndex(0);
  }, [filtered.length, query]);

  const handleSelect = (entry: CommandEntry) => {
    onClose();
    router.push(entry.href);
  };

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setActiveIndex((prev) => (filtered.length > 0 ? (prev + 1) % filtered.length : 0));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActiveIndex((prev) =>
          filtered.length > 0 ? (prev - 1 + filtered.length) % filtered.length : 0
        );
      } else if (e.key === "Enter" && filtered[activeIndex]) {
        e.preventDefault();
        handleSelect(filtered[activeIndex]);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  if (!open) return null;

  const groupOrder: Array<CommandEntry["group"]> = [
    "Your Trips",
    "Destinations",
    "Actions",
    "Features",
  ];

  const renderGroupIcon = (group: CommandEntry["group"]) => {
    switch (group) {
      case "Your Trips":
        return <Route className="h-3.5 w-3.5 text-[#A77B55]" />;
      case "Destinations":
        return <MapPin className="h-3.5 w-3.5 text-[#777A60]" />;
      case "Actions":
        return <Sparkles className="h-3.5 w-3.5 text-[#A77B55]" />;
      default:
        return <Compass className="h-3.5 w-3.5 text-[#75675A]" />;
    }
  };

  let flatCursor = -1;

  return (
    <div className="fixed inset-0 z-[100] flex items-start justify-center pt-[10vh] px-4">
      <div
        className="fixed inset-0 bg-[#241B16]/45 backdrop-blur-[2px]"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Universal TripMind search"
        className="relative z-10 w-full max-w-2xl rounded-2xl border border-[#D5C5AA] bg-[#FFFCF5] shadow-[0_24px_60px_rgba(48,37,31,0.22)] overflow-hidden accordion-enter"
      >
        <div className="flex items-center gap-3 px-5 py-3.5 border-b border-[#D5C5AA]/80 bg-[#F1EBDD]/70">
          <Search className="h-4 w-4 text-[#A77B55] shrink-0" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search features, destinations, saved trips or travel actions..."
            className="flex-1 bg-transparent text-sm text-[#30251F] placeholder:text-[#75675A] focus:outline-none"
          />
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-full text-[#75675A] hover:text-[#30251F] hover:bg-[#D5C5AA]/40 cursor-pointer"
            aria-label="Close universal search"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-[60vh] overflow-y-auto p-3 space-y-4">
          {filtered.length === 0 ? (
            <div className="py-10 text-center space-y-1">
              <p className="font-editorial text-xl text-[#30251F]">No matching workspace results</p>
              <p className="text-xs text-[#75675A]">
                Try searching a city (&ldquo;Mysore&rdquo;, &ldquo;Goa&rdquo;), &ldquo;Budget&rdquo;,
                &ldquo;Trains&rdquo;, &ldquo;What-If&rdquo;, or &ldquo;Rescue&rdquo;.
              </p>
            </div>
          ) : (
            groupOrder.map((group) => {
              const items = filtered.filter((e) => e.group === group);
              if (items.length === 0) return null;
              return (
                <div key={group} className="space-y-1">
                  <p className="px-3 text-[10px] font-medium uppercase tracking-[0.18em] text-[#9A8C7F]">
                    {group}
                  </p>
                  {items.map((entry) => {
                    flatCursor += 1;
                    const idx = flatCursor;
                    const isActive = idx === activeIndex;
                    return (
                      <button
                        key={entry.id}
                        type="button"
                        onMouseEnter={() => setActiveIndex(idx)}
                        onClick={() => handleSelect(entry)}
                        className={`w-full flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl text-left transition-colors cursor-pointer ${
                          isActive
                            ? "bg-[#30251F] text-[#F8F4EA]"
                            : "text-[#30251F] hover:bg-[#F1EBDD]/70"
                        }`}
                      >
                        <div className="flex items-start gap-3 min-w-0">
                          <span
                            className={`mt-0.5 p-1.5 rounded-lg shrink-0 ${
                              isActive ? "bg-[#FFFCF5]/12" : "bg-[#F1EBDD] border border-[#D5C5AA]/70"
                            }`}
                          >
                            {renderGroupIcon(entry.group)}
                          </span>
                          <div className="min-w-0">
                            <p className="text-xs font-medium truncate">{entry.title}</p>
                            <p
                              className={`text-[11px] truncate mt-0.5 ${
                                isActive ? "text-[#D7CBBF]" : "text-[#75675A]"
                              }`}
                            >
                              {entry.subtitle}
                            </p>
                          </div>
                        </div>
                        <ArrowRight
                          className={`h-3.5 w-3.5 shrink-0 ${
                            isActive ? "text-[#D8B491]" : "text-[#9E9083]"
                          }`}
                        />
                      </button>
                    );
                  })}
                </div>
              );
            })
          )}
        </div>

        <div className="px-5 py-2.5 border-t border-[#D5C5AA]/80 bg-[#F1EBDD]/70 flex items-center justify-between text-[11px] text-[#75675A]">
          <div className="flex items-center gap-3">
            <span>↑↓ Navigate</span>
            <span>↵ Open</span>
            <span>Esc Dismiss</span>
          </div>
          <span>Universal Navigation</span>
        </div>
      </div>
    </div>
  );
}
