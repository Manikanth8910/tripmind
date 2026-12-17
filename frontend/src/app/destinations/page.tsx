"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ArrowUpRight,
  Bookmark,
  Brain,
  Bus,
  Clock,
  CloudSun,
  Compass,
  MapPin,
  Search,
  Sparkles,
  Train,
  Utensils,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  EditorialImage,
  Input,
  NumericInput,
  SectionLabel,
  Select,
  StatusNotice,
} from "@/components/ui/primitives";
import { apiRequest, getToken } from "@/lib/api";
import { getDestinationImage } from "@/lib/imagery";
import { MAX_TRAVEL_DATE, MIN_FALLBACK_TRAVEL_DATE, formatINR, pluralize } from "@/lib/utils";

const CATEGORIES = [
  "All",
  "Mountains",
  "Beaches",
  "Nature",
  "Wildlife",
  "Adventure",
  "Historical",
  "Cultural",
  "Food",
  "Shopping",
  "Relaxation",
  "Weekend",
];

const SMART_COLLECTIONS: Array<{ key: string; label: string }> = [
  { key: "", label: "All Personalized Picks" },
  { key: "within_budget", label: "Within Budget" },
  { key: "weekend", label: "Weekend Getaways" },
  { key: "nature", label: "For Nature Lovers" },
  { key: "adventure", label: "For Adventure" },
  { key: "family", label: "For Family Trips" },
  { key: "memory_matched", label: "Matched by Hindsight" },
];

interface DestinationItem {
  id: number;
  slug: string;
  name: string;
  state: string;
  country: string;
  tagline: string;
  overview: string;
  image_url: string;
  latitude: number;
  longitude: number;
  categories: string[];
  best_time_to_visit: string;
  recommended_duration: string;
  avg_daily_budget_inr: number;
  estimated_per_person_budget_inr: number;
  estimated_trip_budget_inr: number;
  budget_label: string;
  fits_budget: boolean;
  distance_from_origin_km: number | null;
  is_weekend_getaway: boolean;
  nearest_railway_station: string;
  station_code: string;
  attractions: Array<{
    name: string;
    category: string;
    opening_hours: string;
    cost_inr: number;
    description: string;
  }>;
  hidden_gems: Array<{ name: string; category: string; description: string }>;
  restaurants: Array<{
    name: string;
    cuisine: string;
    avg_cost_inr: number;
    specialty: string;
  }>;
  local_experiences: string[];
  local_transportation: string[];
  accommodation_suggestions: Array<{
    name: string;
    tier: string;
    price_per_night: number;
    distance_to_attractions_km: number;
  }>;
  weather_summary: { temp_c?: number; condition?: string; source?: string };
  match_score: number;
  recommendation_reason: string;
  accessibility_friendly?: boolean;
  is_live_researched?: boolean;
  explainability?: {
    budget_fit?: string;
    distance_summary?: string;
    preference_match?: string;
    historical_feedback?: string;
    data_freshness?: string;
  };
}

interface RecommendDestinationsResponse {
  origin: string;
  days: number;
  travellers_count: number;
  budget_per_person: number;
  hindsight_memories_used: number;
  destinations: DestinationItem[];
  count: number;
}

function DestinationsContent() {
  const searchParams = useSearchParams();
  const highlightParam = searchParams.get("highlight");
  const isIntelligenceView = searchParams.get("view") === "intelligence";

  const [destinations, setDestinations] = useState<DestinationItem[]>([]);
  const [savedIds, setSavedIds] = useState<number[]>([]);
  const [activeCategory, setActiveCategory] = useState("All");
  const [quickFilter, setQuickFilter] = useState("");
  const [regionFilter, setRegionFilter] = useState("All");
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [accessibilityOnly, setAccessibilityOnly] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search);
    }, 420);
    return () => clearTimeout(timer);
  }, [search]);

  // Personal discovery context inputs
  const [origin, setOrigin] = useState("Hyderabad");
  const [travelDate, setTravelDate] = useState(
    () => new Date(Date.now() + 21 * 86400000).toISOString().slice(0, 10)
  );
  const [budgetPerPerson, setBudgetPerPerson] = useState(15000);
  const [days, setDays] = useState(4);
  const [travellersCount, setTravellersCount] = useState(2);
  const [memoriesUsed, setMemoriesUsed] = useState(0);

  const [selectedDest, setSelectedDest] = useState<DestinationItem | null>(null);
  const [liveWeather, setLiveWeather] = useState<{
    temp_c: number;
    condition: string;
    source: string;
    is_live: boolean;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!getToken()) return;
    apiRequest<{
      home_city?: string;
      default_budget_inr?: number;
      preferred_trip_duration_days?: number;
    }>("/api/profile/travel-preferences")
      .then((pref) => {
        if (pref.home_city) setOrigin(pref.home_city);
        if (pref.default_budget_inr) setBudgetPerPerson(pref.default_budget_inr);
        if (pref.preferred_trip_duration_days) setDays(pref.preferred_trip_duration_days);
      })
      .catch(() => {});
  }, []);

  const loadDestinations = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (origin.trim()) params.set("origin", origin.trim());
      if (travelDate) params.set("travel_date", travelDate);
      if (budgetPerPerson > 0) params.set("budget_per_person", String(budgetPerPerson));
      if (days > 0) params.set("days", String(days));
      if (travellersCount > 0) params.set("travellers_count", String(travellersCount));
      if (activeCategory !== "All") params.set("category", activeCategory);
      if (debouncedSearch.trim()) params.set("search", debouncedSearch.trim());
      if (quickFilter) params.set("quick_filter", quickFilter);
      if (accessibilityOnly) params.set("accessibility_only", "true");

      const res = await apiRequest<RecommendDestinationsResponse>(
        `/api/destinations/recommendations?${params.toString()}`,
        { auth: Boolean(getToken()) }
      );
      let list = res.destinations;
      setMemoriesUsed(res.hindsight_memories_used || 0);

      // If highlighted custom destination (e.g. ?highlight=Varkala) wasn't in the preset list, fetch it live
      if (
        highlightParam &&
        !debouncedSearch.trim() &&
        !list.some((d) => d.name.toLowerCase() === highlightParam.toLowerCase())
      ) {
        const hlParams = new URLSearchParams(params);
        hlParams.set("search", highlightParam);
        const hlRes = await apiRequest<RecommendDestinationsResponse>(
          `/api/destinations/recommendations?${hlParams.toString()}`,
          { auth: Boolean(getToken()) }
        ).catch(() => null);
        if (hlRes?.destinations?.length) {
          list = [...hlRes.destinations, ...list];
        }
      }

      setDestinations(list);

      if (list.length > 0) {
        const matchedHighlight = highlightParam
          ? list.find(
              (d) =>
                d.name.toLowerCase() === highlightParam.toLowerCase() ||
                d.name.toLowerCase().includes(highlightParam.toLowerCase())
            )
          : null;
        if (matchedHighlight) {
          setSelectedDest(matchedHighlight);
        } else {
          setSelectedDest((prev) =>
            prev && list.some((d) => d.id === prev.id)
              ? prev
              : list[0]
          );
        }
      } else {
        setSelectedDest(null);
      }

      if (getToken()) {
        const saved = await apiRequest<{ saved_destination_ids: number[] }>(
          "/api/destinations/saved"
        );
        setSavedIds(saved.saved_destination_ids);
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to load destinations.");
    } finally {
      setLoading(false);
    }
  }, [origin, travelDate, budgetPerPerson, days, travellersCount, activeCategory, debouncedSearch, quickFilter, accessibilityOnly, highlightParam]);

  useEffect(() => {
    loadDestinations();
  }, [loadDestinations]);

  useEffect(() => {
    if (!selectedDest) return;
    setLiveWeather(null);
    apiRequest<{ temp_c: number; condition: string; source: string; is_live: boolean }>(
      `/api/weather?city=${encodeURIComponent(selectedDest.name)}`,
      { auth: false }
    )
      .then(setLiveWeather)
      .catch(() => {});
  }, [selectedDest]);

  const regions = useMemo(() => {
    const states = Array.from(new Set(destinations.map((d) => d.state))).sort();
    return ["All", ...states];
  }, [destinations]);

  const visibleDestinations = useMemo(() => {
    if (regionFilter === "All") return destinations;
    return destinations.filter((d) => d.state === regionFilter);
  }, [destinations, regionFilter]);

  const handleToggleSave = async (id: number) => {
    if (id < 0) {
      setNotice("Live Atlas destination preview — click 'Continue to AI Trip Planner' to build and save a full trip.");
      return;
    }
    if (!getToken()) {
      setNotice("Please sign in to bookmark destinations to your Digital Twin.");
      return;
    }
    try {
      const res = await apiRequest<{ saved: boolean }>(`/api/destinations/${id}/save`, {
        method: "POST",
      });
      setSavedIds((prev) =>
        res.saved ? [...prev, id] : prev.filter((item) => item !== id)
      );
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not update saved destination.");
    }
  };

  return (
    <div className="space-y-8">
      {notice && <StatusNotice type="info" message={notice} />}

      {memoriesUsed > 0 && (
        <div className="rounded-2xl bg-[#EEF0E6]/75 border border-[#D6DAC9] px-5 py-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[#454E35]">
          <span className="inline-flex items-center gap-2 font-medium">
            <Brain className="h-4 w-4 text-[#5B6647]" />
            AI Destination Discovery ranked these options using{" "}
            {pluralize(memoriesUsed, "recalled Hindsight preference")} &amp; seasonal weather data.
          </span>
          <span>Costs shown are transparent estimates based on {travellersCount} pax · {days}D</span>
        </div>
      )}

      {isIntelligenceView && destinations.length > 0 && (
        <Card surface="cream" className="p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#75675A] mr-1">
              Dossier Subject:
            </span>
            {destinations.map((d) => {
              const active = selectedDest?.id === d.id;
              return (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => setSelectedDest(d)}
                  className={`px-3 py-1 rounded-full text-xs border transition-colors cursor-pointer ${
                    active
                      ? "bg-[#30251F] text-[#FFFCF5] border-[#30251F]"
                      : "bg-[#FFFCF5] text-[#75675A] border-[#D5C5AA] hover:border-[#A77B55] hover:text-[#30251F]"
                  }`}
                >
                  {d.name}
                </button>
              );
            })}
          </div>
          <Link
            href="/destinations"
            className="text-xs font-medium text-[#A77B55] hover:text-[#30251F] shrink-0"
          >
            Browse Discovery Gallery →
          </Link>
        </Card>
      )}

      {/* Editorial Featured Destination Dossier Banner */}
      {selectedDest && (
        <section className="rounded-3xl overflow-hidden border border-[#D5C5AA] bg-[#FFFCF5] shadow-[0_8px_30px_rgba(48,37,31,0.06)]">
          <div className="grid lg:grid-cols-12">
            <div className="lg:col-span-6 h-72 sm:h-[400px] relative overflow-hidden">
              <EditorialImage
                src={getDestinationImage(selectedDest.name, selectedDest.image_url)}
                alt={selectedDest.name}
                className="h-full w-full object-cover"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#241B16]/85 via-transparent to-transparent" />
              <div className="absolute top-4 left-4 flex items-center gap-2">
                <Badge variant="espresso">{selectedDest.match_score}% Personal Match</Badge>
                {selectedDest.distance_from_origin_km !== null && (
                  <Badge variant="default">
                    ~{Math.round(selectedDest.distance_from_origin_km)} km from {origin}
                  </Badge>
                )}
              </div>
              <div className="absolute bottom-5 left-6 right-6 text-[#FFFCF5] flex items-end justify-between gap-4">
                <div>
                  <p className="text-[11px] uppercase tracking-[0.18em] text-[#D8B491]">
                    {selectedDest.state}, {selectedDest.country || "India"} · Station{" "}
                    {selectedDest.station_code}
                  </p>
                  <h2 className="type-destination-title text-[#FFFCF5] mt-1">{selectedDest.name}</h2>
                </div>
                <button
                  type="button"
                  onClick={() => handleToggleSave(selectedDest.id)}
                  className={`p-2.5 rounded-full border transition-colors cursor-pointer ${
                    savedIds.includes(selectedDest.id)
                      ? "bg-[#A77B55] border-[#A77B55] text-[#FFFCF5]"
                      : "bg-[#FFFCF5]/90 border-[#E6DDCF] text-[#30251F] hover:bg-[#FFFCF5]"
                  }`}
                  title="Save destination"
                >
                  <Bookmark className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="lg:col-span-6 p-7 sm:p-9 flex flex-col justify-between space-y-5">
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <SectionLabel>
                    {isIntelligenceView ? "Intelligence Dossier" : "Curated Match"}
                  </SectionLabel>
                  <span className="inline-flex items-center rounded-full bg-[#30251F] px-3 py-1 text-[11px] font-medium text-[#FFFCF5] tabular-nums">
                    Est. {formatINR(selectedDest.estimated_per_person_budget_inr)}/pax (Estimated)
                  </span>
                </div>
                <p className="font-editorial text-2xl text-[#30251F] leading-snug">
                  {selectedDest.tagline}
                </p>
                <p className="text-sm text-[#75675A] leading-relaxed">{selectedDest.overview}</p>
                <div className="p-3.5 rounded-xl bg-[#F1EBDD]/80 border border-[#D5C5AA]/80 text-xs text-[#30251F] space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <strong>Why recommended:</strong>
                    {selectedDest.is_live_researched && (
                      <Badge variant="olive" className="text-[10px]">
                        Live Atlas Researched
                      </Badge>
                    )}
                  </div>
                  <p>{selectedDest.recommendation_reason}</p>
                  {selectedDest.explainability && (
                    <div className="grid sm:grid-cols-2 gap-1.5 pt-1 text-[11px] text-[#75675A] border-t border-[#D5C5AA]/60">
                      {selectedDest.explainability.budget_fit && (
                        <span>• {selectedDest.explainability.budget_fit}</span>
                      )}
                      {selectedDest.explainability.preference_match && (
                        <span>• {selectedDest.explainability.preference_match}</span>
                      )}
                      {selectedDest.explainability.historical_feedback && (
                        <span>• {selectedDest.explainability.historical_feedback}</span>
                      )}
                      {selectedDest.explainability.data_freshness && (
                        <span>• {selectedDest.explainability.data_freshness}</span>
                      )}
                    </div>
                  )}
                </div>
              </div>

              <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs tabular-nums">
                <div className="p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75">
                  <p className="text-[#75675A] flex items-center gap-1">
                    <CloudSun className="h-3.5 w-3.5 text-[#A77B55]" /> Weather
                  </p>
                  <p className="font-semibold text-[#30251F] mt-1">
                    {liveWeather
                      ? `${liveWeather.temp_c}°C · ${liveWeather.condition}`
                      : `${selectedDest.weather_summary?.temp_c ?? 22}°C · ${selectedDest.weather_summary?.condition ?? "Pleasant"}`}
                  </p>
                  <p className="text-[10px] text-[#75675A]">
                    {liveWeather?.is_live ? `Live (${liveWeather.source})` : "Seasonal climate"}
                  </p>
                </div>

                <div className="p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75">
                  <p className="text-[#75675A] flex items-center gap-1">
                    <Compass className="h-3.5 w-3.5 text-[#A77B55]" /> Best Season
                  </p>
                  <p className="font-semibold text-[#30251F] mt-1">
                    {selectedDest.best_time_to_visit}
                  </p>
                </div>

                <div className="p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75">
                  <p className="text-[#75675A] flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5 text-[#A77B55]" /> Ideal Stay
                  </p>
                  <p className="font-semibold text-[#30251F] mt-1">
                    {selectedDest.recommended_duration}
                  </p>
                </div>

                <div className="p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75">
                  <p className="text-[#75675A] flex items-center gap-1">
                    <Train className="h-3.5 w-3.5 text-[#A77B55]" /> Gateway
                  </p>
                  <p className="font-semibold text-[#30251F] mt-1 truncate">
                    {selectedDest.nearest_railway_station}
                  </p>
                </div>
              </div>

                <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[#E6DDCF]">
                  <div className="flex flex-wrap gap-1.5">
                    {selectedDest.categories.slice(0, 5).map((cat) => (
                      <Badge key={cat} variant="default">
                        {cat}
                      </Badge>
                    ))}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {!isIntelligenceView && (
                      <Link
                        href={`/destinations?view=intelligence&highlight=${encodeURIComponent(
                          selectedDest.name
                        )}`}
                      >
                        <Button variant="outline" size="md">
                          Intelligence Dossier
                        </Button>
                      </Link>
                    )}
                    <Link
                      href={`/planner?destination=${encodeURIComponent(
                        selectedDest.name
                      )}&origin=${encodeURIComponent(origin)}&date=${encodeURIComponent(
                        travelDate
                      )}&days=${days}&travellers=${travellersCount}`}
                    >
                      <Button variant="primary" size="md">
                        Continue to AI Trip Planner
                        <ArrowUpRight className="h-4 w-4" />
                      </Button>
                    </Link>
                  </div>
                </div>
            </div>
          </div>
        </section>
      )}

      {isIntelligenceView ? (
        selectedDest ? (
          <div className="grid lg:grid-cols-12 gap-6 items-start">
            <Card className="lg:col-span-5">
              <CardContent className="p-6 space-y-6">
                <div>
                  <SectionLabel>Gateways &amp; Field Context</SectionLabel>
                  <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                    {selectedDest.name} Logistics
                  </h3>
                  <p className="text-xs text-[#75675A] flex items-center gap-1.5 mt-1">
                    <MapPin className="h-3.5 w-3.5 text-[#A77B55]" />
                    {selectedDest.latitude.toFixed(2)}°N, {selectedDest.longitude.toFixed(2)}°E ·{" "}
                    {selectedDest.nearest_railway_station}
                  </p>
                  <p className="text-[11px] text-[#75675A] mt-1">
                    Est. {travellersCount}-traveller total ({days}D):{" "}
                    <strong className="text-[#30251F]">
                      {formatINR(selectedDest.estimated_trip_budget_inr)}
                    </strong>{" "}
                    ({selectedDest.budget_label})
                  </p>
                </div>

                <div className="rounded-xl bg-[#30251F] text-[#FFFCF5] p-4 tabular-nums">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[#D8B491]">
                    Estimated {travellersCount}-Traveller Trip Budget ({days}D)
                  </p>
                  <div className="flex items-baseline justify-between gap-2 mt-1">
                    <span className="type-metric text-2xl text-[#FFFCF5]">
                      {formatINR(selectedDest.estimated_trip_budget_inr)}
                    </span>
                    <span className="text-xs text-[#D7CBBF]">{selectedDest.budget_label}</span>
                  </div>
                </div>

                <div className="space-y-2">
                  <h4 className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#75675A] flex items-center gap-1.5">
                    <Bus className="h-3.5 w-3.5 text-[#A77B55]" /> Local Transportation
                  </h4>
                  <div className="space-y-1.5 text-xs">
                    {(selectedDest.local_transportation || []).map((lt) => (
                      <div
                        key={lt}
                        className="p-2.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75 text-[#30251F]"
                      >
                        • {lt}
                      </div>
                    ))}
                  </div>
                </div>

                <div className="space-y-2">
                  <h4 className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#75675A]">
                    Estimated Stay Tiers
                  </h4>
                  {selectedDest.accommodation_suggestions.map((s) => (
                    <div
                      key={s.name}
                      className="flex items-center justify-between text-xs p-3 rounded-xl border border-[#D5C5AA]/75 bg-[#F1EBDD]/50 tabular-nums"
                    >
                      <div>
                        <p className="font-medium text-[#30251F]">{s.name}</p>
                        <p className="text-[#75675A] mt-0.5 capitalize">
                          {s.tier} · {s.distance_to_attractions_km} km from centre
                        </p>
                      </div>
                      <span className="font-medium text-[#A77B55]">
                        ~{formatINR(s.price_per_night)}/nt
                      </span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            <Card className="lg:col-span-7">
              <CardContent className="p-6 space-y-6">
                <div className="space-y-2.5">
                  <h4 className="text-[11px] font-medium uppercase tracking-[0.16em] text-[#75675A] flex items-center gap-1.5">
                    <Sparkles className="h-3.5 w-3.5 text-[#A77B55]" /> Key Attractions &amp; Hidden Gems
                  </h4>
                  <div className="grid sm:grid-cols-2 gap-3 tabular-nums">
                    {selectedDest.attractions.map((a) => (
                      <div
                        key={a.name}
                        className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75 text-xs space-y-1"
                      >
                        <div className="flex justify-between font-medium text-[#30251F]">
                          <span>{a.name}</span>
                          <span className="text-[#A77B55]">
                            {a.cost_inr > 0 ? formatINR(a.cost_inr) : "Complimentary"}
                          </span>
                        </div>
                        <p className="text-[11px] text-[#75675A]">{a.opening_hours}</p>
                        <p className="text-[#75675A] leading-relaxed">{a.description}</p>
                      </div>
                    ))}
                  </div>
                  {selectedDest.hidden_gems.map((g) => (
                    <div
                      key={g.name}
                      className="p-3.5 rounded-xl bg-[#EEF0E6]/70 border border-[#D6DAC9] text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between font-medium text-[#30251F]">
                        <span>{g.name}</span>
                        <Badge variant="olive" className="text-[10px]">
                          Hidden Gem
                        </Badge>
                      </div>
                      <p className="text-[#454E35] leading-relaxed">{g.description}</p>
                    </div>
                  ))}
                </div>

                <div className="space-y-2">
                  <h4 className="text-[11px] font-medium uppercase tracking-[0.16em] text-[#75675A] flex items-center gap-1.5">
                    <Utensils className="h-3.5 w-3.5 text-[#A77B55]" /> Recommended Dining
                  </h4>
                  <div className="grid sm:grid-cols-2 gap-3 tabular-nums">
                    {selectedDest.restaurants.map((r) => (
                      <div
                        key={r.name}
                        className="flex justify-between items-start text-xs p-3 rounded-xl bg-[#F1EBDD]/70 border border-[#D5C5AA]/75"
                      >
                        <div>
                          <p className="font-medium text-[#30251F]">{r.name}</p>
                          <p className="text-[#75675A] mt-0.5">
                            {r.cuisine} · {r.specialty}
                          </p>
                        </div>
                        <span className="font-medium text-[#30251F] shrink-0">
                          ~{formatINR(r.avg_cost_inr)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>
        ) : (
          <Card className="p-10 text-center space-y-3">
            <p className="font-editorial text-2xl text-[#30251F]">
              {loading ? "Loading Destination Dossier..." : "No destination dossier loaded for current filters"}
            </p>
            <p className="text-xs text-[#75675A] max-w-md mx-auto">
              Switch back to Discovery Gallery or reset filters to inspect attractions, hidden gems, local transport, and budget estimates for any destination.
            </p>
            <div className="flex flex-wrap justify-center gap-2 pt-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setSearch("");
                  setQuickFilter("");
                  setActiveCategory("All");
                  setAccessibilityOnly(false);
                }}
              >
                Reset Filters
              </Button>
              <Link href="/destinations">
                <Button variant="primary" size="sm">
                  Open Discovery Gallery
                </Button>
              </Link>
            </div>
          </Card>
        )
      ) : (
        <>
      {/* Personal Discovery Parameters, Quick Collections & 10-Category Filter Bar */}
      <Card surface="cream" className="p-5 space-y-4">
        <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
          <div>
            <label className="block text-[#75675A] font-medium mb-1">Starting Location</label>
            <Input value={origin} onChange={(e) => setOrigin(e.target.value)} />
          </div>
          <div>
            <label className="block text-[#75675A] font-medium mb-1">Travel Date</label>
            <Input
              type="date"
              min={MIN_FALLBACK_TRAVEL_DATE}
              max={MAX_TRAVEL_DATE}
              value={travelDate}
              onChange={(e) => setTravelDate(e.target.value)}
            />
          </div>
          <div>
            <label className="block text-[#75675A] font-medium mb-1">Budget / Person (₹)</label>
            <NumericInput
              min={2000}
              fallback={15000}
              value={budgetPerPerson}
              onValueChange={setBudgetPerPerson}
            />
          </div>
          <div>
            <label className="block text-[#75675A] font-medium mb-1">Duration (days)</label>
            <NumericInput
              min={1}
              max={21}
              fallback={4}
              value={days}
              onValueChange={setDays}
            />
          </div>
          <div>
            <label className="block text-[#75675A] font-medium mb-1">Travellers</label>
            <NumericInput
              min={1}
              max={20}
              fallback={2}
              value={travellersCount}
              onValueChange={setTravellersCount}
            />
          </div>
        </div>

        <div className="grid sm:grid-cols-12 gap-3 items-center pt-3 border-t border-[#D5C5AA]/80">
          <div className="relative sm:col-span-5">
            <Search className="h-4 w-4 text-[#75675A] absolute left-3.5 top-3" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") setDebouncedSearch(search);
              }}
              placeholder="Search any city or vibe (e.g. Varkala, Araku, Mysore, Beaches)..."
              className="pl-10"
            />
          </div>
          <div className="sm:col-span-3">
            <Select
              value={regionFilter}
              onChange={(e) => setRegionFilter(e.target.value)}
              aria-label="Filter by state or region"
            >
              {regions.map((r) => (
                <option key={r} value={r}>
                  {r === "All" ? "All Regions / States" : r}
                </option>
              ))}
            </Select>
          </div>
          <div className="sm:col-span-2 flex items-center">
            <button
              type="button"
              onClick={() => setAccessibilityOnly((prev) => !prev)}
              className={`w-full px-3 py-2 rounded-xl text-xs font-medium border transition-colors cursor-pointer ${
                accessibilityOnly
                  ? "bg-[#5B6647] text-[#FFFCF5] border-[#5B6647]"
                  : "bg-[#FFFCF5] text-[#75675A] border-[#D5C5AA] hover:border-[#A77B55]"
              }`}
            >
              {accessibilityOnly ? "✓ Step-Free / Easy Access" : "Accessible Only"}
            </button>
          </div>
          <div className="sm:col-span-2">
            <Button variant="primary" className="w-full" onClick={loadDestinations}>
              Refresh Picks
            </Button>
          </div>
        </div>

        {/* Smart AI Collections */}
        <div className="flex flex-wrap gap-2 items-center">
          <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#75675A] mr-1">
            Smart Picks:
          </span>
          {SMART_COLLECTIONS.map((sc) => (
            <button
              key={sc.key || "all"}
              onClick={() => setQuickFilter(sc.key)}
              className={`px-3 py-1 rounded-full text-xs border transition-colors cursor-pointer ${
                quickFilter === sc.key
                  ? "bg-[#A77B55] text-white border-[#A77B55]"
                  : "bg-[#FFFCF5] text-[#75675A] border-[#D5C5AA] hover:border-[#A77B55] hover:text-[#30251F]"
              }`}
            >
              {sc.label}
            </button>
          ))}
        </div>

        {/* 10+ Travel Categories */}
        <div className="flex flex-wrap gap-2">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              onClick={() => setActiveCategory(cat)}
              className={`px-3.5 py-1.5 rounded-full text-xs font-medium border transition-colors cursor-pointer ${
                activeCategory === cat
                  ? "bg-[#30251F] text-[#FFFCF5] border-[#30251F]"
                  : "bg-[#FFFCF5] text-[#75675A] border-[#D5C5AA] hover:border-[#A77B55] hover:text-[#30251F]"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </Card>

      {/* Full-Width Destination Discovery Gallery */}
      <section className="space-y-6">
        <div
          className={`grid gap-6 items-stretch ${
            visibleDestinations.length === 1
              ? "grid-cols-1"
              : visibleDestinations.length === 2
              ? "sm:grid-cols-2"
              : "sm:grid-cols-2 lg:grid-cols-3"
          }`}
        >
          {loading && (
            <div className="col-span-full py-12 text-center text-sm text-[#75675A]">
              Ranking personalized destinations...
            </div>
          )}
          {!loading && visibleDestinations.length === 0 && (
            <div className="col-span-full rounded-2xl border border-dashed border-[#E6DDCF] p-10 text-center text-sm text-[#75675A]">
              No destinations match those filters. Try resetting Quick Picks or broadening your budget.
            </div>
          )}

          {visibleDestinations.map((dest, idx) => {
            const total = visibleDestinations.length;
            const isSaved = savedIds.includes(dest.id);
            const isSelected = selectedDest?.id === dest.id;
            const smSpan = total >= 3 && total % 2 === 1 && idx === 0 ? "sm:col-span-2" : "sm:col-span-1";
            const lgSpan =
              total >= 3 && ((total % 3 !== 0 && idx === 0) || (total % 3 === 1 && idx === total - 1))
                ? "lg:col-span-2"
                : "lg:col-span-1";
            return (
              <Card
                key={dest.id}
                onClick={() => setSelectedDest(dest)}
                className={`overflow-hidden cursor-pointer group flex flex-col ${smSpan} ${lgSpan} ${
                  isSelected
                    ? "ring-2 ring-[#A77B55] border-[#A77B55]"
                    : "hover:shadow-[0_12px_32px_rgba(48,37,31,0.08)]"
                }`}
              >
                <div className="h-52 sm:h-56 relative overflow-hidden">
                  <EditorialImage
                    src={getDestinationImage(dest.name, dest.image_url)}
                    alt={dest.name}
                    className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-[#241B16]/75 via-transparent to-transparent" />
                  <span className="absolute top-3.5 left-3.5 rounded-full bg-[#30251F]/90 text-[#F8F4EA] px-2.5 py-0.5 text-[10px] font-medium">
                    {dest.match_score}% match
                  </span>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      handleToggleSave(dest.id);
                    }}
                    className={`absolute top-3.5 right-3.5 p-2 rounded-full transition-colors cursor-pointer ${
                      isSaved
                        ? "bg-[#A77B55] text-[#FFFCF5]"
                        : "bg-[#FFFCF5]/90 text-[#30251F] hover:bg-[#FFFCF5]"
                    }`}
                    title="Save destination"
                  >
                    <Bookmark className="h-3.5 w-3.5" />
                  </button>
                  <div className="absolute bottom-3 left-4 right-4 flex items-end justify-between text-[#FFFCF5]">
                    <div>
                      <p className="text-[10px] uppercase tracking-[0.16em] text-[#D8B491]">
                        {dest.state} · {dest.recommended_duration}
                      </p>
                      <h3 className="font-editorial text-2xl leading-tight">{dest.name}</h3>
                    </div>
                    <span className="rounded-full bg-[#FFFCF5]/92 text-[#30251F] px-2.5 py-0.5 text-[11px] font-medium">
                      Est. {formatINR(dest.estimated_per_person_budget_inr)}/pax
                    </span>
                  </div>
                </div>
                <CardContent className="p-4 pt-4 space-y-2.5 flex-1 flex flex-col justify-between">
                  <p className="text-xs text-[#30251F] line-clamp-2 leading-relaxed">
                    {dest.recommendation_reason}
                  </p>
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <div className="flex flex-wrap gap-1.5">
                      {dest.categories.slice(0, 3).map((c) => (
                        <Badge key={c} variant="default" className="text-[10px]">
                          {c}
                        </Badge>
                      ))}
                    </div>
                    {isSelected && (
                      <a
                        href="#field-guide"
                        onClick={(e) => e.stopPropagation()}
                        className="text-[11px] font-medium text-[#A77B55] hover:text-[#30251F]"
                      >
                        Field Guide ↓
                      </a>
                    )}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>

        {/* Full-Width Magazine Field Guide for Selected Destination */}
        {selectedDest && (
          <Card id="field-guide">
            <CardContent className="p-6 sm:p-7 space-y-6">
              <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#E6DDCF] pb-4">
                <div>
                  <SectionLabel>Curated Local Notes</SectionLabel>
                  <h3 className="font-editorial text-2xl sm:text-3xl text-[#30251F] mt-1">
                    {selectedDest.name} Field Guide
                  </h3>
                  <p className="text-xs text-[#75675A] flex items-center gap-1.5 mt-1">
                    <MapPin className="h-3.5 w-3.5 text-[#A77B55]" />
                    {selectedDest.latitude.toFixed(2)}°N, {selectedDest.longitude.toFixed(2)}°E ·{" "}
                    {selectedDest.nearest_railway_station}
                  </p>
                </div>
                <div className="text-left sm:text-right space-y-1">
                  <p className="text-xs text-[#75675A]">
                    Est. {travellersCount}-traveller total ({days}D):{" "}
                    <strong className="text-[#30251F]">
                      {formatINR(selectedDest.estimated_trip_budget_inr)}
                    </strong>{" "}
                    ({selectedDest.budget_label})
                  </p>
                  <Link
                    href={`/destinations?view=intelligence&highlight=${encodeURIComponent(
                      selectedDest.name
                    )}`}
                    className="inline-block text-xs font-medium text-[#A77B55] hover:text-[#30251F]"
                  >
                    Open Full Destination Intelligence →
                  </Link>
                </div>
              </div>

              <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-5 items-start">
                {/* Local Transportation */}
                <div className="space-y-2.5">
                  <h4 className="text-[11px] font-medium uppercase tracking-[0.16em] text-[#75675A] flex items-center gap-1.5">
                    <Bus className="h-3.5 w-3.5 text-[#A77B55]" /> Local Transportation
                  </h4>
                  <div className="space-y-2 text-xs">
                    {(selectedDest.local_transportation || []).map((lt) => (
                      <div
                        key={lt}
                        className="p-3 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] text-[#30251F]"
                      >
                        • {lt}
                      </div>
                    ))}
                  </div>
                </div>

                {/* Attractions & Hidden Gems */}
                <div className="space-y-2.5">
                  <h4 className="text-[11px] font-medium uppercase tracking-[0.16em] text-[#75675A] flex items-center gap-1.5">
                    <Sparkles className="h-3.5 w-3.5 text-[#A77B55]" /> Attractions &amp; Hidden Gems
                  </h4>
                  <div className="space-y-2 text-xs">
                    {selectedDest.attractions.slice(0, 3).map((a) => (
                      <div
                        key={a.name}
                        className="p-3 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] space-y-1"
                      >
                        <div className="flex justify-between gap-2 font-medium text-[#30251F]">
                          <span>{a.name}</span>
                          <span className="text-[#A77B55] shrink-0">
                            {a.cost_inr > 0 ? formatINR(a.cost_inr) : "Complimentary"}
                          </span>
                        </div>
                        <p className="text-[#75675A] leading-relaxed">{a.description}</p>
                      </div>
                    ))}
                    {selectedDest.hidden_gems.slice(0, 2).map((g) => (
                      <div
                        key={g.name}
                        className="p-3 rounded-xl bg-[#EEF0E6]/70 border border-[#D6DAC9] space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2 font-medium text-[#30251F]">
                          <span>{g.name}</span>
                          <Badge variant="olive" className="text-[10px]">
                            Hidden Gem
                          </Badge>
                        </div>
                        <p className="text-[#454E35] leading-relaxed">{g.description}</p>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Culinary */}
                <div className="space-y-2.5">
                  <h4 className="text-[11px] font-medium uppercase tracking-[0.16em] text-[#75675A] flex items-center gap-1.5">
                    <Utensils className="h-3.5 w-3.5 text-[#A77B55]" /> Recommended Dining
                  </h4>
                  <div className="space-y-2 text-xs">
                    {selectedDest.restaurants.map((r) => (
                      <div
                        key={r.name}
                        className="flex justify-between items-start gap-2 p-3 rounded-xl bg-[#F8F4EA]/70 border border-[#E6DDCF]"
                      >
                        <div>
                          <p className="font-medium text-[#30251F]">{r.name}</p>
                          <p className="text-[#75675A] mt-0.5">
                            {r.cuisine} · {r.specialty}
                          </p>
                        </div>
                        <span className="font-medium text-[#30251F] shrink-0">
                          ~{formatINR(r.avg_cost_inr)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Curated Stays */}
                <div className="space-y-2.5">
                  <h4 className="text-[11px] font-medium uppercase tracking-[0.16em] text-[#75675A]">
                    Estimated Stays
                  </h4>
                  <div className="space-y-2 text-xs">
                    {selectedDest.accommodation_suggestions.map((s) => (
                      <div
                        key={s.name}
                        className="flex items-center justify-between gap-2 p-3 rounded-xl border border-[#E6DDCF] bg-[#FFFCF5]"
                      >
                        <div>
                          <p className="font-medium text-[#30251F]">{s.name}</p>
                          <p className="text-[#75675A] mt-0.5 capitalize">
                            {s.tier} · {s.distance_to_attractions_km} km from centre
                          </p>
                        </div>
                        <span className="font-medium text-[#A77B55] shrink-0">
                          ~{formatINR(s.price_per_night)}/nt
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>
        )}
      </section>
        </>
      )}
    </div>
  );
}

export default function DestinationsPage() {
  return (
    <AppShell
      title="AI Destination Discovery"
      subtitle="Personalized destination matches factoring interests, origin, season, budget & Hindsight memory"
    >
      <Suspense fallback={<div className="p-8 text-sm text-[#75675A]">Loading destinations...</div>}>
        <DestinationsContent />
      </Suspense>
    </AppShell>
  );
}
