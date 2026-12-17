"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  BookmarkCheck,
  Check,
  Clock,
  Filter,
  ShieldAlert,
  Train,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { NearbySpotsCostExplorer } from "@/components/NearbySpotsCostExplorer";
import {
  Badge,
  Button,
  Card,
  CardContent,
  Input,
  NumericInput,
  SectionLabel,
  Select,
  StatusNotice,
} from "@/components/ui/primitives";
import { apiRequest, getToken } from "@/lib/api";
import {
  MAX_TRAVEL_DATE,
  MIN_FALLBACK_TRAVEL_DATE,
  formatINR,
  formatScheduleRange,
  formatServiceCode,
  formatStopsOrTransfers,
  getTodayIsoDate,
  validateIsoDate,
} from "@/lib/utils";

interface RailJourney {
  id: string;
  db_option_id?: number;
  search_id?: number;
  train_number: string;
  train_name: string;
  origin_station: string;
  destination_station: string;
  via: string;
  travel_date: string;
  travel_weekday?: string;
  departure_time: string;
  arrival_time: string;
  duration_minutes: number;
  duration_label: string;
  running_days?: string[];
  available_classes?: string[];
  transfers: number;
  transfer_buffer_mins: number;
  selected_class: string;
  fare_per_person: number | null;
  total_fare: number | null;
  availability: string;
  availability_status?: string;
  comfort_rating: number;
  delay_risk: string;
  highlights: string[];
  data_source: string;
  verification_status: string;
  direct_rail_available?: boolean;
  rail_connectivity_note?: string;
  nearest_railhead?: string;
  legs?: Array<{
    leg_number?: number;
    mode?: string;
    train_number: string;
    train_name: string;
    from_station: string;
    from_code?: string;
    to_station: string;
    to_code?: string;
    departure_time: string;
    arrival_time: string;
    duration_label?: string;
    layover_note?: string;
  }>;
  is_live?: boolean;
  is_bookable?: boolean;
  last_updated?: string;
}

export default function RailwaysPage() {
  const router = useRouter();
  const [source, setSource] = useState("Hyderabad");
  const [destination, setDestination] = useState("Mysore");
  const [travelDate, setTravelDate] = useState("2027-01-15");
  const [travellers, setTravellers] = useState(2);
  const [preferredClass, setPreferredClass] = useState("3A");
  const [maxBudget, setMaxBudget] = useState<string>("");
  const [preferredDepTime, setPreferredDepTime] = useState("any");
  const [journeyType, setJourneyType] = useState<"all" | "direct" | "connecting">("all");
  const [sortBy, setSortBy] = useState("recommended");
  const [maxTransfers, setMaxTransfers] = useState<string>("all");
  const [loading, setLoading] = useState(false);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [searchMeta, setSearchMeta] = useState<{
    search_id?: number;
    is_live?: boolean;
    data_source?: string;
    last_updated?: string;
    travel_weekday?: string;
    direct_rail_available?: boolean;
    rail_connectivity_note?: string;
    nearest_railhead?: string;
  } | null>(null);
  const [journeys, setJourneys] = useState<RailJourney[]>([]);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [includedSpots, setIncludedSpots] = useState<string[]>([]);
  const [selectedRailOption, setSelectedRailOption] = useState<RailJourney | null>(null);

  const toggleIncludedSpot = (spotName: string) => {
    setIncludedSpots((prev) =>
      prev.some((s) => s.toLowerCase() === spotName.toLowerCase())
        ? prev.filter((s) => s.toLowerCase() !== spotName.toLowerCase())
        : [...prev, spotName]
    );
  };

  const handleSearch = async (e?: React.FormEvent, overrideSort?: string) => {
    if (e) e.preventDefault();
    if (source.trim().length < 2 || destination.trim().length < 2) {
      setError("Please enter valid source and destination names (at least 2 characters).");
      return;
    }
    const dateErr = validateIsoDate(travelDate, { label: "Journey date" });
    if (dateErr) {
      setError(dateErr);
      return;
    }
    setLoading(true);
    setError(null);
    setToast(null);
    try {
      const effectiveSort = overrideSort || sortBy;
      const params = new URLSearchParams({ sort_by: effectiveSort });
      if (maxTransfers !== "all") params.set("max_transfers", maxTransfers);
      const res = await apiRequest<{
        search_id?: number;
        notice: string;
        is_live?: boolean;
        data_source?: string;
        last_updated?: string;
        travel_weekday?: string;
        direct_rail_available?: boolean;
        rail_connectivity_note?: string;
        nearest_railhead?: string;
        journeys: RailJourney[];
      }>(`/api/railways/search?${params.toString()}`, {
        method: "POST",
        auth: Boolean(getToken()),
        body: JSON.stringify({
          source,
          destination,
          travel_date: travelDate,
          travellers,
          preferred_class: preferredClass,
          max_budget: maxBudget ? Number(maxBudget) : null,
          preferred_departure_time: preferredDepTime,
          journey_type: journeyType,
        }),
      });
      setJourneys(res.journeys);
      setNotice(res.notice);
      setSearchMeta({
        search_id: res.search_id,
        is_live: res.is_live,
        data_source: res.data_source,
        last_updated: res.last_updated,
        travel_weekday: res.travel_weekday,
        direct_rail_available: res.direct_rail_available,
        rail_connectivity_note: res.rail_connectivity_note,
        nearest_railhead: res.nearest_railhead,
      });
      setCompareIds(res.journeys.slice(0, 2).map((j) => j.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Railway search failed.");
      setJourneys([]);
    } finally {
      setLoading(false);
    }
  };

  const toggleCompare = (id: string) => {
    setCompareIds((prev) =>
      prev.includes(id)
        ? prev.filter((x) => x !== id)
        : prev.length < 3
        ? [...prev, id]
        : [...prev.slice(1), id]
    );
  };

  const handleSelectJourney = async (j: RailJourney) => {
    if (!getToken()) {
      router.push("/auth");
      return;
    }
    setSavingId(j.id);
    setError(null);
    try {
      const saved = await apiRequest<{ id: number }>("/api/travel/select-journey", {
        method: "POST",
        body: JSON.stringify({
          search_id: searchMeta?.search_id || j.search_id || null,
          transport_option_id: j.db_option_id || null,
          mode: "train",
          recommendation_category: "custom",
          option_snapshot: j,
        }),
      });
      setToast(
        `Saved ${j.train_name} (#${j.train_number}) to your account. Open AI Planner to build an itinerary around it.`
      );
      void saved;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save journey.");
    } finally {
      setSavingId(null);
    }
  };

  const compared = journeys.filter((j) => compareIds.includes(j.id));

  return (
    <AppShell
      title="Railway Intelligence"
      subtitle="Date-specific rail discovery, running-day checks, availability provenance & fare comparison"
    >
      <div className="space-y-6">
        <StatusNotice
          type={searchMeta?.is_live ? "success" : "warning"}
          title={
            searchMeta?.is_live
              ? searchMeta.data_source === "railradar_api"
                ? "Live Indian Railways Timetable Active (RailRadar API)"
                : `Live Authorized Railway Provider (${searchMeta.data_source})`
              : "Railway Intelligence Ready"
          }
          message={
            notice ||
            "Select your route and exact journey date to retrieve date-validated live timetables and fare estimates. Live seat quotas depend on IRCTC reservation status."
          }
        />

        <Card surface="cream" className="p-6">
          <form onSubmit={(e) => handleSearch(e)} className="space-y-4">
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3.5 items-end">
              <div className="min-w-0">
                <label className="block text-xs font-medium text-[#75675A] mb-1.5 whitespace-nowrap">
                  From City / Station
                </label>
                <Input
                  value={source}
                  onChange={(e) => setSource(e.target.value)}
                  className="h-11"
                  required
                />
              </div>
              <div className="min-w-0">
                <label className="block text-xs font-medium text-[#75675A] mb-1.5 whitespace-nowrap">
                  To City / Station
                </label>
                <Input
                  value={destination}
                  onChange={(e) => setDestination(e.target.value)}
                  className="h-11"
                  required
                />
              </div>
              <div className="min-w-0">
                <label className="block text-xs font-medium text-[#75675A] mb-1.5 whitespace-nowrap">
                  Journey Date
                </label>
                <Input
                  type="date"
                  min={MIN_FALLBACK_TRAVEL_DATE}
                  max={MAX_TRAVEL_DATE}
                  value={travelDate}
                  onChange={(e) => setTravelDate(e.target.value)}
                  className="h-11"
                  required
                />
              </div>
              <div className="min-w-0">
                <label className="block text-xs font-medium text-[#75675A] mb-1.5 whitespace-nowrap">
                  Passengers
                </label>
                <NumericInput
                  min={1}
                  max={20}
                  fallback={1}
                  value={travellers}
                  onValueChange={setTravellers}
                  className="h-11"
                />
              </div>
            </div>

            <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-3.5 items-end">
              <div className="min-w-0">
                <label className="block text-xs font-medium text-[#75675A] mb-1.5 whitespace-nowrap">
                  Preferred Class
                </label>
                <Select
                  value={preferredClass}
                  onChange={(e) => setPreferredClass(e.target.value)}
                  className="h-11"
                >
                  <option value="SL">Sleeper (SL)</option>
                  <option value="3A">AC 3 Tier (3A)</option>
                  <option value="2A">AC 2 Tier (2A)</option>
                  <option value="1A">First AC (1A)</option>
                  <option value="CC">Chair Car (CC)</option>
                </Select>
              </div>
              <div className="min-w-0">
                <label className="block text-xs font-medium text-[#75675A] mb-1.5 whitespace-nowrap">
                  Max Budget (₹ optional)
                </label>
                <Input
                  type="number"
                  min={200}
                  step={100}
                  placeholder="No limit"
                  value={maxBudget}
                  onChange={(e) => setMaxBudget(e.target.value)}
                  className="h-11"
                />
              </div>
              <div className="min-w-0">
                <label className="block text-xs font-medium text-[#75675A] mb-1.5 whitespace-nowrap">
                  Departure Window
                </label>
                <Select
                  value={preferredDepTime}
                  onChange={(e) => setPreferredDepTime(e.target.value)}
                  className="h-11"
                >
                  <option value="any">Any time</option>
                  <option value="morning">Morning (05:00–11:59)</option>
                  <option value="afternoon">Afternoon (12:00–16:59)</option>
                  <option value="evening">Evening (17:00–20:59)</option>
                  <option value="night">Night (21:00–04:59)</option>
                </Select>
              </div>
              <div className="min-w-0">
                <label className="block text-xs font-medium text-[#75675A] mb-1.5 whitespace-nowrap">
                  Journey Type
                </label>
                <Select
                  value={journeyType}
                  onChange={(e) =>
                    setJourneyType(e.target.value as "all" | "direct" | "connecting")
                  }
                  className="h-11"
                >
                  <option value="all">Direct & Connecting</option>
                  <option value="direct">Direct only</option>
                  <option value="connecting">Connecting only</option>
                </Select>
              </div>
              <Button
                type="submit"
                variant="primary"
                disabled={loading}
                className="w-full h-11 sm:col-span-2 lg:col-span-1 whitespace-nowrap"
              >
                <Train className="h-4 w-4 shrink-0" />
                {loading ? "Searching Date..." : "Discover Trains"}
              </Button>
            </div>
          </form>

          {/* Sort & Filter Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 mt-5 pt-4 border-t border-[#E6DDCF]">
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center gap-1.5 text-xs font-medium text-[#75675A] mr-1">
                <Filter className="h-3.5 w-3.5 text-[#A77B55]" /> Sort:
              </div>
              {[
                { key: "recommended", label: "Recommended" },
                { key: "lowest_fare", label: "Lowest Fare" },
                { key: "departure_time", label: "Departure" },
                { key: "arrival_time", label: "Arrival" },
                { key: "duration", label: "Duration" },
                { key: "fewest_transfers", label: "Fewest Transfers" },
              ].map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  onClick={() => {
                    setSortBy(opt.key);
                    if (journeys.length > 0) handleSearch(undefined, opt.key);
                  }}
                  className={`px-3 py-1.5 rounded-full text-xs border transition-colors cursor-pointer whitespace-nowrap ${
                    sortBy === opt.key
                      ? "bg-[#30251F] text-[#FFFCF5] border-[#30251F]"
                      : "bg-[#FFFCF5] text-[#75675A] border-[#D5C5AA] hover:border-[#A77B55]"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-2 text-xs shrink-0">
              <span className="text-[#75675A] whitespace-nowrap">Max Transfers:</span>
              <Select
                value={maxTransfers}
                onChange={(e) => setMaxTransfers(e.target.value)}
                className="w-28 py-1.5 text-xs"
              >
                <option value="all">Any</option>
                <option value="0">Direct (0)</option>
                <option value="1">Up to 1</option>
              </Select>
            </div>
          </div>
        </Card>

        {error && <StatusNotice type="error" message={error} />}
        {toast && <StatusNotice type="success" message={toast} />}

        {searchMeta && searchMeta.direct_rail_available === false && searchMeta.rail_connectivity_note && (
          <StatusNotice
            type="warning"
            title={`No Direct Train — Multi-Leg / Railhead Connection${searchMeta.nearest_railhead ? ` (${searchMeta.nearest_railhead})` : ""}`}
            message={searchMeta.rail_connectivity_note}
          />
        )}

        {searchMeta && (
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#75675A] px-1">
            <span>
              Provider: <strong className="text-[#30251F]">{searchMeta.data_source}</strong>
              {searchMeta.travel_weekday ? ` · Operating day: ${searchMeta.travel_weekday}` : ""}
            </span>
            {searchMeta.last_updated && (
              <span>
                Last updated: {new Date(searchMeta.last_updated).toLocaleString()}
              </span>
            )}
          </div>
        )}

        {/* Results */}
        <div className="space-y-3.5">
          {journeys.length === 0 && !loading && (
            <Card className="p-10 text-center space-y-2">
              <p className="font-editorial text-2xl text-[#30251F]">
                {searchMeta ? "No trains matched those filters" : "Discover date-specific trains"}
              </p>
              <p className="text-sm text-[#75675A]">
                {searchMeta
                  ? "Try relaxing your departure window, transfer limit, or budget cap."
                  : "Enter origin, destination, and date above, then click Discover Trains."}
              </p>
            </Card>
          )}

          {journeys.map((j) => {
            const isCompared = compareIds.includes(j.id);
            const isLive = Boolean(j.is_live);
            return (
              <Card
                key={j.id}
                className="p-6 hover:border-[#A77B55] transition-colors"
              >
                <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5">
                  <div className="space-y-2 flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="espresso" className="tabular-nums">
                        {formatServiceCode(j.train_number, "train")}
                      </Badge>
                      <h3 className="type-card-heading text-[#30251F]">
                        {j.train_name}
                      </h3>
                      <Badge variant={isLive ? "olive" : "amber"}>
                        {isLive ? "LIVE PROVIDER" : "PUBLISHED SCHEDULE"}
                      </Badge>
                      {j.delay_risk === "high" && (
                        <Badge variant="rose">
                          <ShieldAlert className="h-3 w-3" /> Tight {j.transfer_buffer_mins}m buffer
                        </Badge>
                      )}
                    </div>
                    <p className="text-xs text-[#75675A]">
                      {j.origin_station} <ArrowRight className="inline h-3 w-3 mx-1" />{" "}
                      {j.destination_station} · Via {j.via}
                    </p>
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#75675A]">
                      {j.running_days && j.running_days.length > 0 && (
                        <span>
                          Runs: <strong className="text-[#30251F]">{j.running_days.join(", ")}</strong>
                        </span>
                      )}
                      {j.available_classes && j.available_classes.length > 0 && (
                        <span>
                          · Classes:{" "}
                          <strong className="text-[#30251F]">{j.available_classes.join(", ")}</strong>
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {j.highlights.map((h) => (
                        <Badge key={h} variant="olive" className="text-[11px]">
                          {h}
                        </Badge>
                      ))}
                    </div>
                    {j.legs && j.legs.length > 0 && (
                      <div className="mt-2.5 pt-2.5 border-t border-[#E6DDCF]/80 space-y-1.5 text-[11px]">
                        {j.legs.map((lg, idx) => (
                          <div
                            key={`${j.id}-leg-${idx}`}
                            className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[#30251F]"
                          >
                            <span className="font-semibold text-[#A77B55]">
                              Leg {lg.leg_number ?? idx + 1}:
                            </span>
                            <span className="font-medium">
                              {lg.mode === "road"
                                ? lg.train_name
                                : `${formatServiceCode(lg.train_number, "train")} · ${lg.train_name}`}
                            </span>
                            <span className="text-[#75675A] tabular-nums">
                              ({lg.from_code || lg.from_station} → {lg.to_code || lg.to_station} ·{" "}
                              {formatScheduleRange(lg.departure_time, lg.arrival_time)})
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-[200px_155px_auto] sm:items-center gap-3.5 sm:gap-6 text-sm tabular-nums shrink-0">
                    <div>
                      <p className="font-medium text-[#30251F] sm:whitespace-nowrap">
                        {formatScheduleRange(j.departure_time, j.arrival_time)}
                      </p>
                      <p className="text-xs text-[#75675A] flex items-center gap-1 mt-0.5 sm:whitespace-nowrap">
                        <Clock className="h-3 w-3 text-[#A77B55] shrink-0" /> {j.duration_label} ·{" "}
                        {formatStopsOrTransfers(j.transfers, "train")}
                      </p>
                    </div>
                    <div>
                      <p className="type-metric text-2xl sm:text-[26px] text-[#30251F]">
                        {j.total_fare !== null ? formatINR(j.total_fare) : "Unavailable"}
                      </p>
                      <p className="text-[11px] text-[#75675A]">
                        {j.fare_per_person !== null
                          ? `${formatINR(j.fare_per_person)}/pax (${j.selected_class})`
                          : "Fare unavailable"}
                      </p>
                      <p className="text-[11px] text-[#8D613A]">
                        {j.availability_status || j.availability}
                      </p>
                    </div>
                    <div className="col-span-2 sm:col-span-1 flex flex-wrap sm:flex-nowrap items-center justify-start sm:justify-end gap-2">
                      <Button
                        size="sm"
                        variant={isCompared ? "primary" : "outline"}
                        onClick={() => toggleCompare(j.id)}
                        className="whitespace-nowrap"
                      >
                        {isCompared && <Check className="h-3.5 w-3.5" />}
                        {isCompared ? "Comparing" : "Compare"}
                      </Button>
                      <Button
                        size="sm"
                        variant={selectedRailOption?.id === j.id ? "primary" : "secondary"}
                        disabled={savingId === j.id}
                        className="whitespace-nowrap"
                        onClick={() => {
                          setSelectedRailOption(j);
                          handleSelectJourney(j);
                        }}
                      >
                        <BookmarkCheck className="h-3.5 w-3.5" />
                        {savingId === j.id ? "Saving..." : "Select & Save"}
                      </Button>
                    </div>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>

        {/* Comparison Table */}
        {compared.length >= 2 && (
          <Card>
            <CardContent className="p-6 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <SectionLabel>Option Comparison</SectionLabel>
                  <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                    Side-by-Side Corridor Matrix
                  </h3>
                </div>
                <div className="flex flex-wrap items-center gap-4 text-xs font-medium">
                  <Link href="/buses" className="text-[#A77B55] hover:text-[#30251F]">
                    Compare against State RTC Buses →
                  </Link>
                  <Link
                    href={`/planner?origin=${encodeURIComponent(source)}&destination=${encodeURIComponent(destination)}&date=${encodeURIComponent(travelDate)}&travellers=${travellers}`}
                    className="text-[#A77B55] hover:text-[#30251F]"
                  >
                    Compare against Flights in AI Planner →
                  </Link>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[660px] text-sm text-left tabular-nums">
                  <thead>
                    <tr className="border-b border-[#E6DDCF] text-xs text-[#75675A]">
                      <th className="py-2.5 pr-4 font-medium">Train</th>
                      <th className="py-2.5 pr-4 font-medium">Schedule</th>
                      <th className="py-2.5 pr-4 font-medium">Duration</th>
                      <th className="py-2.5 pr-4 font-medium">Transfers</th>
                      <th className="py-2.5 pr-4 font-medium">Availability</th>
                      <th className="py-2.5 text-right font-medium">Total Fare ({travellers} pax)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {compared.map((c) => (
                      <tr key={c.id} className="border-b border-[#E6DDCF]/60">
                        <td className="py-3 pr-4 font-medium text-[#30251F]">
                          {c.train_name}{" "}
                          <span className="text-xs font-normal text-[#75675A]">
                            ({formatServiceCode(c.train_number, "train")})
                          </span>
                        </td>
                        <td className="py-3 pr-4 text-[#75675A] whitespace-nowrap">
                          {formatScheduleRange(c.departure_time, c.arrival_time)}
                        </td>
                        <td className="py-3 pr-4 text-[#75675A] whitespace-nowrap">{c.duration_label}</td>
                        <td className="py-3 pr-4 text-[#75675A] whitespace-nowrap">
                          {formatStopsOrTransfers(c.transfers, "train")}
                        </td>
                        <td className="py-3 pr-4 text-[#8D613A] text-xs">
                          {c.availability_status || c.availability}
                        </td>
                        <td className="py-3 text-right font-medium text-[#30251F] whitespace-nowrap">
                          {c.total_fare !== null ? formatINR(c.total_fare) : "Unavailable"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        )}

        {/* Nearby Tourist Spots & Dynamic Route Expense Calculator */}
        <NearbySpotsCostExplorer
          origin={source}
          destination={destination}
          travellersCount={travellers}
          days={3}
          baseTransportCost={selectedRailOption?.total_fare ?? journeys[0]?.total_fare ?? null}
          baseTripCost={selectedRailOption?.total_fare ?? journeys[0]?.total_fare ?? null}
          budgetCap={maxBudget ? Number(maxBudget) : null}
          selectedSpots={includedSpots}
          onToggleSpot={toggleIncludedSpot}
          baselineLabel={
            selectedRailOption
              ? `Selected Train (${selectedRailOption.train_number})`
              : journeys[0]
              ? `Top Corridor Rail (${journeys[0].train_number})`
              : "Estimated Route Fare"
          }
          onOpenFullPlannerWithSelection={(spotNames, hubNames) => {
            const safeDate = !validateIsoDate(travelDate) ? travelDate : getTodayIsoDate();
            const q = new URLSearchParams({
              origin: source,
              destination,
              date: safeDate,
              travellers: String(travellers),
            });
            if (spotNames.length > 0) q.set("spots", spotNames.join(","));
            if (hubNames.length > 0) q.set("hub", hubNames[0]);
            router.push(`/planner?${q.toString()}`);
          }}
        />
      </div>
    </AppShell>
  );
}
