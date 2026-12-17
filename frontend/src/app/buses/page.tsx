"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  BookmarkCheck,
  Bus,
  Check,
  Clock,
  ExternalLink,
  Filter,
  Radio,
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

interface BusSystem {
  id: string;
  name: string;
  city?: string;
  state?: string;
  kind?: string;
  live_buses?: boolean;
  live_arrivals?: boolean;
  timetable_tools?: boolean;
  alerts?: boolean;
  map?: string;
}

interface BusJourney {
  id: string;
  db_option_id?: number;
  search_id?: number;
  system_id?: string;
  system_name?: string;
  system_kind?: string;
  bus_number: string;
  identifier?: string;
  operator_name: string;
  carrier_name?: string;
  origin_station: string;
  destination_station: string;
  via: string;
  travel_date: string;
  departure_time: string;
  arrival_time: string;
  duration_minutes: number;
  duration_label: string;
  walk_minutes?: number;
  wait_minutes?: number;
  ride_minutes?: number;
  transfers: number;
  frequency_mins?: number | null;
  other_routes?: string[];
  selected_class: string;
  fare_per_person: number | null;
  total_fare: number | null;
  availability_status?: string;
  highlights?: string[];
  map_url?: string;
  live_gps_available?: boolean;
  is_live?: boolean;
  legs?: Array<{
    leg_number?: number;
    mode?: string;
    bus_number?: string;
    route_name?: string;
    from_station?: string;
    to_station?: string;
    departure_time?: string;
    arrival_time?: string;
    stops?: number | null;
    walk_min?: number | null;
    walk_m?: number | null;
    every_min?: number | null;
  }>;
}

interface LiveBusVehicle {
  bus: string;
  lat: number;
  lon: number;
  speed_kmh?: number;
  fix_age_s?: number;
  route?: string;
  status?: string;
  map?: string;
}

interface TransitAlert {
  id: string;
  city?: string;
  agency?: string;
  type?: string;
  place?: string;
  text: string;
  route_ids?: string[];
  source_url?: string | null;
}

const QUICK_CORRIDORS = [
  {
    label: "Bengaluru → Mysuru (KSRTC)",
    source: "Bengaluru",
    destination: "Mysore",
    system: "ksrtc",
  },
  {
    label: "Coimbatore → Ooty (TNSTC)",
    source: "Coimbatore",
    destination: "Ooty",
    system: "tnstc",
  },
  {
    label: "Mysuru → Madikeri / Coorg (KSRTC)",
    source: "Mysore",
    destination: "Madikeri",
    system: "ksrtc",
  },
  {
    label: "Vijayawada → Visakhapatnam (APSRTC)",
    source: "Vijayawada",
    destination: "Visakhapatnam",
    system: "apsrtc",
  },
];

export default function BusesPage() {
  const router = useRouter();
  const [systems, setSystems] = useState<BusSystem[]>([]);
  const [selectedSystem, setSelectedSystem] = useState("auto");
  const [source, setSource] = useState("Bengaluru");
  const [destination, setDestination] = useState("Mysore");
  const [travelDate, setTravelDate] = useState(() => getTodayIsoDate());
  const [depTimeInput, setDepTimeInput] = useState("");
  const [travellers, setTravellers] = useState(2);
  const [maxBudget, setMaxBudget] = useState("");
  const [preferredDepWindow, setPreferredDepWindow] = useState("any");
  const [journeyType, setJourneyType] = useState<"all" | "direct" | "connecting">("all");
  const [sortBy, setSortBy] = useState("recommended");
  const [maxTransfers, setMaxTransfers] = useState("all");

  const [loading, setLoading] = useState(false);
  const [savingId, setSavingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [journeys, setJourneys] = useState<BusJourney[]>([]);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [selectedBusOption, setSelectedBusOption] = useState<BusJourney | null>(null);
  const [includedSpots, setIncludedSpots] = useState<string[]>([]);
  const [showLiveFleet, setShowLiveFleet] = useState(false);

  const [searchMeta, setSearchMeta] = useState<{
    search_id?: number;
    system_id?: string;
    system_name?: string;
    map_url?: string;
    is_live?: boolean;
    live_gps_available?: boolean;
    last_updated?: string;
    stop_warnings?: string[];
    alerts?: TransitAlert[];
    live_fleet?: { matched?: number; feed_age_s?: number | null; buses?: LiveBusVehicle[] };
  } | null>(null);

  useEffect(() => {
    apiRequest<{ systems: BusSystem[] }>("/api/buses/systems", { auth: false })
      .then((res) => setSystems(res.systems || []))
      .catch(() => {});
  }, []);

  const toggleIncludedSpot = (spotName: string) => {
    setIncludedSpots((prev) =>
      prev.some((s) => s.toLowerCase() === spotName.toLowerCase())
        ? prev.filter((s) => s.toLowerCase() !== spotName.toLowerCase())
        : [...prev, spotName]
    );
  };

  const runBusSearch = async (
    override?: {
      source?: string;
      destination?: string;
      system?: string;
      sortBy?: string;
    }
  ) => {
    const src = (override?.source ?? source).trim();
    const dst = (override?.destination ?? destination).trim();
    const sys = override?.system ?? selectedSystem;
    const effSort = override?.sortBy ?? sortBy;

    if (src.length < 2 || dst.length < 2) {
      setError("Please enter valid origin and destination stops or cities (at least 2 characters).");
      return;
    }
    if (src.toLowerCase() === dst.toLowerCase()) {
      setError("Origin and destination must be different stops or cities.");
      return;
    }
    if (travelDate) {
      const dateErr = validateIsoDate(travelDate, { label: "Journey date" });
      if (dateErr) {
        setError(dateErr);
        return;
      }
    }

    setLoading(true);
    setError(null);
    setToast(null);
    try {
      const params = new URLSearchParams({ sort_by: effSort });
      if (maxTransfers !== "all") params.set("max_transfers", maxTransfers);
      const res = await apiRequest<{
        search_id?: number;
        system_id?: string;
        system_name?: string;
        map_url?: string;
        is_live?: boolean;
        live_gps_available?: boolean;
        last_updated?: string;
        stop_warnings?: string[];
        alerts?: TransitAlert[];
        live_fleet?: { matched?: number; feed_age_s?: number | null; buses?: LiveBusVehicle[] };
        notice: string;
        journeys: BusJourney[];
      }>(`/api/buses/search?${params.toString()}`, {
        method: "POST",
        auth: Boolean(getToken()),
        body: JSON.stringify({
          source: src,
          destination: dst,
          system: sys,
          travel_date: travelDate || undefined,
          departure_time: depTimeInput.trim() || undefined,
          travellers,
          max_budget: maxBudget ? Number(maxBudget) : null,
          preferred_departure_time: preferredDepWindow,
          journey_type: journeyType,
          include_live_transit: true,
        }),
      });
      setJourneys(res.journeys || []);
      setNotice(res.notice);
      setSearchMeta({
        search_id: res.search_id,
        system_id: res.system_id,
        system_name: res.system_name,
        map_url: res.map_url,
        is_live: res.is_live,
        live_gps_available: res.live_gps_available,
        last_updated: res.last_updated,
        stop_warnings: res.stop_warnings || [],
        alerts: res.alerts || [],
        live_fleet: res.live_fleet,
      });
      setCompareIds((res.journeys || []).slice(0, 2).map((b) => b.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bus search failed.");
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

  const handleSelectJourney = async (b: BusJourney) => {
    if (!getToken()) {
      router.push("/auth");
      return;
    }
    setSavingId(b.id);
    setError(null);
    try {
      await apiRequest<{ id: number }>("/api/travel/select-journey", {
        method: "POST",
        body: JSON.stringify({
          search_id: searchMeta?.search_id || b.search_id || null,
          transport_option_id: b.db_option_id || null,
          mode: "bus",
          recommendation_category: "custom",
          option_snapshot: b,
        }),
      });
      setToast(
        `Saved Bus ${b.bus_number} (${b.operator_name}) to your account. You can attach or monitor it from Rescue Centre.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save bus route.");
    } finally {
      setSavingId(null);
    }
  };

  const compared = journeys.filter((j) => compareIds.includes(j.id));
  const stateSystems = systems.filter((s) => s.kind === "state");
  const citySystems = systems.filter((s) => s.kind !== "state");

  return (
    <AppShell
      title="Bus Intelligence"
      subtitle="Indian State RTC & city bus schedules, frequency headways, live GPS buses & service alerts via Reclaim City"
    >
      <div className="space-y-6">
        <StatusNotice
          type={searchMeta?.is_live !== false ? "success" : "warning"}
          title={
            searchMeta?.system_name
              ? `Live Reclaim City Transit (${searchMeta.system_name})`
              : "Live State RTC & City Bus Intelligence (Reclaim City Open API)"
          }
          message={
            notice ||
            `Connected to api.reclaim.city across ${systems.length || 73} State RTC & city transit networks. Search intercity hubs (e.g. Bengaluru → Mysuru, Coimbatore → Ooty, Vijayawada → Visakhapatnam) or urban stops; live seat counts are not published by GTFS.`
          }
        />

        {/* Quick Verified Corridor Presets */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-[#75675A] font-medium">Quick RTC Corridors:</span>
          {QUICK_CORRIDORS.map((qc) => (
            <button
              key={qc.label}
              type="button"
              onClick={() => {
                setSource(qc.source);
                setDestination(qc.destination);
                setSelectedSystem(qc.system);
                runBusSearch({ source: qc.source, destination: qc.destination, system: qc.system });
              }}
              className="px-3 py-1.5 rounded-full bg-[#FFFCF5] border border-[#D5C5AA] text-[#30251F] hover:border-[#A77B55] transition-colors cursor-pointer whitespace-nowrap"
            >
              {qc.label}
            </button>
          ))}
        </div>

        <Card surface="cream" className="p-6">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              runBusSearch();
            }}
            className="space-y-4"
          >
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3.5 items-end">
              <div className="min-w-0">
                <label className="block text-xs font-medium text-[#75675A] mb-1.5 whitespace-nowrap">
                  From Stop / City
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
                  To Stop / City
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
                  Transit Network (RTC / City)
                </label>
                <Select
                  value={selectedSystem}
                  onChange={(e) => setSelectedSystem(e.target.value)}
                  className="h-11"
                >
                  <option value="auto">Auto-detect RTC / City</option>
                  {stateSystems.length > 0 && (
                    <optgroup label="State RTC Intercity">
                      {stateSystems.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                          {s.live_buses ? " · Live GPS" : ""}
                        </option>
                      ))}
                    </optgroup>
                  )}
                  {citySystems.length > 0 && (
                    <optgroup label="City Bus Systems">
                      {citySystems.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                          {s.live_buses ? " · Live GPS" : ""}
                        </option>
                      ))}
                    </optgroup>
                  )}
                </Select>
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
                  Journey Date
                </label>
                <Input
                  type="date"
                  min={MIN_FALLBACK_TRAVEL_DATE}
                  max={MAX_TRAVEL_DATE}
                  value={travelDate}
                  onChange={(e) => setTravelDate(e.target.value)}
                  className="h-11"
                />
              </div>
              <div className="min-w-0">
                <label className="block text-xs font-medium text-[#75675A] mb-1.5 whitespace-nowrap">
                  Leave After (HH:MM optional)
                </label>
                <Input
                  type="time"
                  value={depTimeInput}
                  onChange={(e) => setDepTimeInput(e.target.value)}
                  className="h-11"
                />
              </div>
              <div className="min-w-0">
                <label className="block text-xs font-medium text-[#75675A] mb-1.5 whitespace-nowrap">
                  Max Est. Budget (₹ optional)
                </label>
                <Input
                  type="number"
                  min={20}
                  step={50}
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
                  value={preferredDepWindow}
                  onChange={(e) => setPreferredDepWindow(e.target.value)}
                  className="h-11"
                >
                  <option value="any">Any time</option>
                  <option value="morning">Morning (05:00–11:59)</option>
                  <option value="afternoon">Afternoon (12:00–16:59)</option>
                  <option value="evening">Evening (17:00–20:59)</option>
                  <option value="night">Night (21:00–04:59)</option>
                </Select>
              </div>
              <Button
                type="submit"
                variant="primary"
                disabled={loading}
                className="w-full h-11 sm:col-span-2 lg:col-span-1 whitespace-nowrap"
              >
                <Bus className="h-4 w-4 shrink-0" />
                {loading ? "Searching Buses..." : "Discover Buses"}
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
                { key: "duration", label: "Fastest" },
                { key: "lowest_fare", label: "Lowest Est. Fare" },
                { key: "departure_time", label: "Departure" },
                { key: "arrival_time", label: "Arrival" },
                { key: "fewest_transfers", label: "Fewest Changes" },
              ].map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  onClick={() => {
                    setSortBy(opt.key);
                    if (journeys.length > 0) runBusSearch({ sortBy: opt.key });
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

            <div className="flex flex-wrap items-center gap-3 text-xs shrink-0">
              <div className="flex items-center gap-2">
                <span className="text-[#75675A] whitespace-nowrap">Journey:</span>
                <Select
                  value={journeyType}
                  onChange={(e) =>
                    setJourneyType(e.target.value as "all" | "direct" | "connecting")
                  }
                  className="w-32 py-1.5 text-xs"
                >
                  <option value="all">All routes</option>
                  <option value="direct">Direct only</option>
                  <option value="connecting">With changes</option>
                </Select>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-[#75675A] whitespace-nowrap">Max Changes:</span>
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
          </div>
        </Card>

        {error && <StatusNotice type="error" message={error} />}
        {toast && <StatusNotice type="success" message={toast} />}

        {searchMeta?.stop_warnings && searchMeta.stop_warnings.length > 0 && (
          <StatusNotice
            type="warning"
            title="Stop Resolution Notice"
            message={searchMeta.stop_warnings.join(" ")}
          />
        )}

        {/* Live Telemetry & Active Traffic Alerts */}
        {searchMeta && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#75675A] px-1">
              <div className="flex flex-wrap items-center gap-3">
                <span>
                  Network: <strong className="text-[#30251F]">{searchMeta.system_name}</strong>
                </span>
                {searchMeta.live_gps_available && (
                  <button
                    type="button"
                    onClick={() => setShowLiveFleet((v) => !v)}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#EEF0E6] border border-[#D6DAC9] text-[#454E35] font-medium cursor-pointer"
                  >
                    <Radio className="h-3 w-3 animate-pulse" />
                    {searchMeta.live_fleet?.matched || searchMeta.live_fleet?.buses?.length || 0}{" "}
                    Live GPS Buses Active {showLiveFleet ? "▲" : "▼"}
                  </button>
                )}
              </div>
              <div className="flex items-center gap-3">
                {searchMeta.map_url && (
                  <a
                    href={searchMeta.map_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-[#A77B55] hover:text-[#30251F] font-medium"
                  >
                    Open Live Transit Map <ExternalLink className="h-3 w-3" />
                  </a>
                )}
                {searchMeta.last_updated && (
                  <span>Updated: {new Date(searchMeta.last_updated).toLocaleTimeString()}</span>
                )}
              </div>
            </div>

            {showLiveFleet && searchMeta.live_fleet?.buses && searchMeta.live_fleet.buses.length > 0 && (
              <Card className="p-4 bg-[#EEF0E6]/45 border border-[#D6DAC9] space-y-2.5">
                <SectionLabel>Live GPS Vehicle Telemetry ({searchMeta.system_id?.toUpperCase()})</SectionLabel>
                <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs tabular-nums">
                  {searchMeta.live_fleet.buses.slice(0, 8).map((v) => (
                    <div
                      key={v.bus}
                      className="p-3 rounded-xl bg-[#FFFCF5] border border-[#D5C5AA]/80 flex items-center justify-between gap-2"
                    >
                      <div>
                        <p className="font-semibold text-[#30251F]">{v.bus}</p>
                        <p className="text-[11px] text-[#75675A]">
                          {typeof v.speed_kmh === "number" ? `${v.speed_kmh} km/h` : "Active"} ·{" "}
                          {typeof v.fix_age_s === "number" ? `${v.fix_age_s}s ago` : "Live GPS"}
                        </p>
                      </div>
                      {v.map && (
                        <a
                          href={v.map}
                          target="_blank"
                          rel="noreferrer"
                          className="text-[11px] font-medium text-[#A77B55] hover:underline"
                        >
                          Map ↗
                        </a>
                      )}
                    </div>
                  ))}
                </div>
              </Card>
            )}

            {searchMeta.alerts && searchMeta.alerts.length > 0 && (
              <div className="space-y-2">
                {searchMeta.alerts.slice(0, 3).map((al) => (
                  <div
                    key={al.id}
                    className="p-3.5 rounded-2xl bg-[#F7EFE4] border border-[#E6D3BC] text-xs flex flex-wrap items-center justify-between gap-2"
                  >
                    <div className="space-y-0.5">
                      <p className="font-semibold text-[#744D2C] flex items-center gap-1.5">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                        {al.agency || "Transit Advisory"} {al.place ? `· ${al.place}` : ""}
                      </p>
                      <p className="text-[#30251F]">{al.text}</p>
                    </div>
                    {al.route_ids && al.route_ids.length > 0 && (
                      <Badge variant="amber">
                        Routes: {al.route_ids.slice(0, 4).join(", ")}
                      </Badge>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Bus Route Results */}
        <div className="space-y-3.5">
          {journeys.length === 0 && !loading && (
            <Card className="p-10 text-center space-y-2">
              <p className="font-editorial text-2xl text-[#30251F]">
                {searchMeta ? "No buses matched those stops/filters" : "Discover State RTC & City Bus Corridors"}
              </p>
              <p className="text-sm text-[#75675A]">
                {searchMeta
                  ? "Try relaxing your time window, picking the destination State RTC directly, or clicking one of the Quick RTC Corridors above."
                  : "Pick a Quick RTC Corridor above or enter origin and destination stops, then click Discover Buses."}
              </p>
            </Card>
          )}

          {journeys.map((b) => {
            const isCompared = compareIds.includes(b.id);
            return (
              <Card
                key={b.id}
                className="p-6 hover:border-[#A77B55] transition-colors"
              >
                <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5">
                  <div className="space-y-2 flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="espresso" className="tabular-nums">
                        {formatServiceCode(b.bus_number, "bus")}
                      </Badge>
                      <h3 className="type-card-heading text-[#30251F]">{b.operator_name}</h3>
                      <Badge variant={b.live_gps_available ? "olive" : "amber"}>
                        {b.live_gps_available ? "LIVE GPS NETWORK" : "GTFS TIMETABLE"}
                      </Badge>
                    </div>
                    <p className="text-xs text-[#75675A]">
                      {b.origin_station} <ArrowRight className="inline h-3 w-3 mx-1" />{" "}
                      {b.destination_station} · {b.via}
                    </p>
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {(b.highlights || []).map((h) => (
                        <Badge key={h} variant="olive" className="text-[11px]">
                          {h}
                        </Badge>
                      ))}
                    </div>
                    {b.legs && b.legs.length > 0 && (
                      <div className="mt-2.5 pt-2.5 border-t border-[#E6DDCF]/80 space-y-1.5 text-[11px]">
                        {b.legs.map((lg, idx) => (
                          <div
                            key={`${b.id}-leg-${idx}`}
                            className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[#30251F]"
                          >
                            <span className="font-semibold text-[#A77B55]">
                              Leg {lg.leg_number ?? idx + 1}:
                            </span>
                            <span className="font-medium">{lg.route_name}</span>
                            {lg.mode === "bus" && (
                              <span className="text-[#75675A] tabular-nums">
                                ({lg.from_station} → {lg.to_station}
                                {lg.departure_time && lg.arrival_time
                                  ? ` · ${formatScheduleRange(lg.departure_time, lg.arrival_time)}`
                                  : ""}
                                {lg.stops ? ` · ${lg.stops} stops` : ""})
                              </span>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-[200px_155px_auto] sm:items-center gap-3.5 sm:gap-6 text-sm tabular-nums shrink-0">
                    <div>
                      <p className="font-medium text-[#30251F] sm:whitespace-nowrap">
                        {formatScheduleRange(b.departure_time, b.arrival_time)}
                      </p>
                      <p className="text-xs text-[#75675A] flex items-center gap-1 mt-0.5 sm:whitespace-nowrap">
                        <Clock className="h-3 w-3 text-[#A77B55] shrink-0" /> {b.duration_label} ·{" "}
                        {formatStopsOrTransfers(b.transfers, "train")}
                      </p>
                    </div>
                    <div>
                      <p className="type-metric text-2xl sm:text-[26px] text-[#30251F]">
                        {b.total_fare !== null ? formatINR(b.total_fare) : "Est. N/A"}
                      </p>
                      <p className="text-[11px] text-[#75675A]">
                        {b.fare_per_person !== null
                          ? `~${formatINR(b.fare_per_person)}/pax (${b.selected_class})`
                          : "Estimate unavailable"}
                      </p>
                      <p className="text-[11px] text-[#8D613A]">Est. fare · Open GTFS</p>
                    </div>
                    <div className="col-span-2 sm:col-span-1 flex flex-wrap sm:flex-nowrap items-center justify-start sm:justify-end gap-2">
                      <Button
                        size="sm"
                        variant={isCompared ? "primary" : "outline"}
                        onClick={() => toggleCompare(b.id)}
                        className="whitespace-nowrap"
                      >
                        {isCompared && <Check className="h-3.5 w-3.5" />}
                        {isCompared ? "Comparing" : "Compare"}
                      </Button>
                      <Button
                        size="sm"
                        variant={selectedBusOption?.id === b.id ? "primary" : "secondary"}
                        disabled={savingId === b.id}
                        className="whitespace-nowrap"
                        onClick={() => {
                          setSelectedBusOption(b);
                          handleSelectJourney(b);
                        }}
                      >
                        <BookmarkCheck className="h-3.5 w-3.5" />
                        {savingId === b.id ? "Saving..." : "Select & Save"}
                      </Button>
                    </div>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>

        {/* Side-by-Side Comparison Matrix */}
        {compared.length >= 2 && (
          <Card>
            <CardContent className="p-6 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <SectionLabel>Option Comparison</SectionLabel>
                  <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                    Side-by-Side Bus Matrix
                  </h3>
                </div>
                <div className="flex flex-wrap items-center gap-4 text-xs font-medium">
                  <Link href="/railways" className="text-[#A77B55] hover:text-[#30251F]">
                    Compare against Trains →
                  </Link>
                  <Link
                    href={`/planner?origin=${encodeURIComponent(source)}&destination=${encodeURIComponent(destination)}&date=${encodeURIComponent(travelDate)}&travellers=${travellers}`}
                    className="text-[#A77B55] hover:text-[#30251F]"
                  >
                    Open in AI Planner →
                  </Link>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[660px] text-sm text-left tabular-nums">
                  <thead>
                    <tr className="border-b border-[#E6DDCF] text-xs text-[#75675A]">
                      <th className="py-2.5 pr-4 font-medium">Route / Operator</th>
                      <th className="py-2.5 pr-4 font-medium">Schedule</th>
                      <th className="py-2.5 pr-4 font-medium">Duration</th>
                      <th className="py-2.5 pr-4 font-medium">Transfers</th>
                      <th className="py-2.5 pr-4 font-medium">Frequency</th>
                      <th className="py-2.5 text-right font-medium">Est. Fare ({travellers} pax)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {compared.map((c) => (
                      <tr key={c.id} className="border-b border-[#E6DDCF]/60">
                        <td className="py-3 pr-4 font-medium text-[#30251F]">
                          {c.operator_name}{" "}
                          <span className="text-xs font-normal text-[#75675A]">
                            ({formatServiceCode(c.bus_number, "bus")})
                          </span>
                        </td>
                        <td className="py-3 pr-4 text-[#75675A] whitespace-nowrap">
                          {formatScheduleRange(c.departure_time, c.arrival_time)}
                        </td>
                        <td className="py-3 pr-4 text-[#75675A] whitespace-nowrap">{c.duration_label}</td>
                        <td className="py-3 pr-4 text-[#75675A] whitespace-nowrap">
                          {formatStopsOrTransfers(c.transfers, "train")}
                        </td>
                        <td className="py-3 pr-4 text-[#8D613A] text-xs whitespace-nowrap">
                          {c.frequency_mins ? `Every ${c.frequency_mins}m` : "Scheduled run"}
                        </td>
                        <td className="py-3 text-right font-medium text-[#30251F] whitespace-nowrap">
                          {c.total_fare !== null ? `~${formatINR(c.total_fare)}` : "Est. N/A"}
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
          baseTransportCost={selectedBusOption?.total_fare ?? journeys[0]?.total_fare ?? null}
          baseTripCost={selectedBusOption?.total_fare ?? journeys[0]?.total_fare ?? null}
          budgetCap={maxBudget ? Number(maxBudget) : null}
          selectedSpots={includedSpots}
          onToggleSpot={toggleIncludedSpot}
          baselineLabel={
            selectedBusOption
              ? `Selected Bus (${selectedBusOption.bus_number})`
              : journeys[0]
              ? `Top RTC Bus (${journeys[0].bus_number})`
              : "Estimated Bus Fare"
          }
          onOpenFullPlannerWithSelection={(spotNames, hubNames) => {
            const safeDate = travelDate && !validateIsoDate(travelDate) ? travelDate : getTodayIsoDate();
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
