"use client";

import React, { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  BookmarkCheck,
  Brain,
  Bus,
  CheckCircle2,
  Clock,
  ExternalLink,
  FlaskConical,
  Hotel,
  Plane,
  ShieldCheck,
  Sparkles,
  Train,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  MultiDestinationBuilder,
  PlannerStopDraft,
  RoutePreviewResponse,
} from "@/components/MultiDestinationBuilder";
import { NearbySpotsCostExplorer } from "@/components/NearbySpotsCostExplorer";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  EditorialImage,
  Input,
  NumericInput,
  SectionLabel,
  Select,
  StatusNotice,
} from "@/components/ui/primitives";
import { apiRequest, getToken } from "@/lib/api";
import { getDestinationImage } from "@/lib/imagery";
import {
  dedupeTripsForSelector,
  MAX_TRAVEL_DATE,
  MIN_FALLBACK_TRAVEL_DATE,
  formatINR,
  formatProviderSourceLabel,
  formatScheduleRange,
  formatServiceCode,
  formatStopsOrTransfers,
  formatTimeWithDay,
  formatTripOptionLabel,
  getTodayIsoDate,
  pluralize,
  validateDateRange,
  validateIsoDate,
} from "@/lib/utils";

const INTEREST_OPTIONS = [
  "Nature",
  "Mountains",
  "Historical",
  "Adventure",
  "Food",
  "Beaches",
  "Shopping",
];

const CURATED_DESTINATIONS = [
  "Mysore",
  "Ooty",
  "Jaipur",
  "Udaipur",
  "Munnar",
  "Goa",
  "Manali",
  "Hampi",
];

const PLANNER_STEPS = [
  { id: 1, label: "Route & Dates" },
  { id: 2, label: "Travellers & Budget" },
  { id: 3, label: "Transport & Style" },
  { id: 4, label: "Discover & Compose" },
];

interface NormalizedOption {
  id: string;
  db_option_id?: number;
  search_id?: number;
  mode: "train" | "flight" | "bus";
  provider?: string;
  data_source?: string;
  identifier?: string;
  carrier_name?: string;
  operator_name?: string;
  service_number?: string;
  bus_type?: string;
  bus_type_key?: string;
  amenities?: string[];
  rest_stop?: string;
  train_number?: string;
  train_name?: string;
  airline_name?: string;
  airline_logo?: string | null;
  flight_number?: string;
  origin_name?: string;
  origin_station?: string;
  departure_airport?: string;
  destination_name?: string;
  destination_station?: string;
  arrival_airport?: string;
  departure_time: string;
  arrival_time: string;
  duration_minutes: number;
  duration_label: string;
  transfers?: number;
  stops?: number;
  layover_duration?: string | null;
  running_days?: string[];
  available_classes?: string[];
  selected_class?: string;
  cabin_class?: string;
  fare_per_person: number | null;
  total_fare: number | null;
  currency?: string;
  baggage_details?: string;
  availability_status: string;
  is_live: boolean;
  is_bookable: boolean;
  booking_url?: string | null;
  last_updated?: string | null;
  highlights?: string[];
  via?: string;
  direct_rail_available?: boolean;
  rail_connectivity_note?: string;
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
}

interface RecommendationCardData {
  category: "budget" | "best_overall" | "comfort";
  label: string;
  priority: string;
  total_score: number;
  score_breakdown: {
    affordability: number;
    duration: number;
    convenience: number;
    transfers: number;
    preference_match: number;
  };
  within_budget: boolean | null;
  explanation: string;
  option: NormalizedOption;
}

interface ComparisonSide {
  available: boolean;
  carrier: string;
  total_fare: string;
  duration: string;
  departure: string;
  arrival: string;
  transfers: string | number;
  availability: string;
  convenience_score: string | number;
  is_live: boolean;
  is_bookable: boolean;
}

interface DiscoveryRecommendationsResponse {
  search_id: number;
  origin: string;
  destination: string;
  trains: NormalizedOption[];
  flights: NormalizedOption[];
  buses?: NormalizedOption[];
  rail_meta: {
    included?: boolean;
    data_source?: string;
    is_live?: boolean;
    notice?: string;
    last_updated?: string;
    direct_rail_available?: boolean;
    rail_connectivity_note?: string;
    nearest_railhead?: string;
  };
  flight_meta: { included?: boolean; data_source?: string; is_live?: boolean; notice?: string; last_updated?: string };
  bus_meta?: {
    included?: boolean;
    data_source?: string;
    is_live?: boolean;
    notice?: string;
    connectivity_note?: string;
    last_updated?: string;
  };
  last_updated: string | null;
  hindsight_status?: string;
  hindsight_error?: string | null;
  recalled_memories_count?: number;
  recalled_memories?: Array<{ id?: number | string; content?: string; text?: string; source_experience?: string }>;
  personalisation_comparison?: {
    memories_recalled_count: number;
    ranking_changed: boolean;
    explanation: string;
    without_hindsight: {
      best_overall?: {
        carrier: string;
        mode: string;
        total_fare?: number;
        overall_score: number;
        preference_score: number;
      };
    };
    with_hindsight: {
      best_overall?: {
        carrier: string;
        mode: string;
        total_fare?: number;
        overall_score: number;
        preference_score: number;
      };
    };
  } | null;
  recommendations: Record<string, RecommendationCardData>;
  comparison: {
    train: ComparisonSide;
    flight: ComparisonSide;
    bus?: ComparisonSide;
  } | null;
}

interface StayOption {
  name: string;
  location: string;
  tier: string;
  accommodation_type: string;
  price_per_night: number;
  total_estimated_stay_cost: number;
  additional_local_transport_cost?: number;
  effective_accommodation_cost?: number;
  nights: number;
  rooms: number;
  rating: number;
  review_count: number;
  amenities: string[];
  distance_from_attractions_km: number;
  cancellation_policy: string;
  booking_url?: string | null;
  is_live: boolean;
  data_source: string;
  availability_status: string;
  last_updated?: string;
  agent_reasons?: string[];
}

interface AccommodationDiscoveryResponse {
  destination: string;
  check_in: string;
  check_out: string;
  nights: number;
  guests: number;
  rooms: number;
  data_source: string;
  is_live: boolean;
  notice: string;
  last_updated: string;
  categories: {
    budget_stay: StayOption | null;
    best_overall_stay: StayOption | null;
    comfort_stay: StayOption | null;
  };
  stays: StayOption[];
}

interface GeneratedTrip {
  id: number;
  title: string;
  selected_tier: "budget" | "balanced" | "comfort";
  total_budget: number;
  reasoning_summary: string;
  hindsight_mode: string;
  memory_influence: Array<{ dimension: string; change: string; memory_source: string }>;
  plan_variants: Record<
    string,
    {
      tier: string;
      label: string;
      recommended_transport: {
        mode?: string;
        train_name?: string;
        airline_name?: string;
        carrier_name?: string;
        transfers?: number;
        total_fare?: number;
      };
      recommended_accommodation: {
        name?: string;
        price_per_night?: number;
        distance_to_attractions_km?: number;
      };
      budget_breakdown: {
        total_estimated: number;
        per_person_estimated: number;
        daily_average_spend?: number;
        within_budget: boolean;
        intercity_transport_total?: number;
        per_destination_costs?: Array<{
          stop_index?: number;
          destination: string;
          days: number;
          total: number;
        }>;
        categories: Record<string, number>;
      };
      reality_check: { overall_score: number };
      itinerary_items: Array<{
        day_number: number;
        title: string;
        start_time: string;
        end_time: string;
      }>;
    }
  >;
}

function addCalendarDays(dateStr: string, offsetDays: number): string {
  const m = dateStr.trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) return "";
  const year = Number(m[1]);
  if (year < 2025 || year > 2035) return "";
  const d = new Date(`${dateStr}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return "";
  d.setUTCDate(d.getUTCDate() + offsetDays);
  return d.toISOString().slice(0, 10);
}

function computeInclusiveDays(start: string, end: string): number {
  if (!start || !end) return 0;
  if (validateIsoDate(start, { allowPast: true }) || validateIsoDate(end, { allowPast: true })) {
    return 0;
  }
  const s = new Date(`${start}T00:00:00Z`);
  const e = new Date(`${end}T00:00:00Z`);
  if (Number.isNaN(s.getTime()) || Number.isNaN(e.getTime())) return 0;
  const diff = Math.round((e.getTime() - s.getTime()) / (1000 * 60 * 60 * 24)) + 1;
  return Math.min(21, Math.max(1, diff));
}

function PlannerContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [step, setStep] = useState(1);
  const [origin, setOrigin] = useState("Hyderabad");
  const [destination, setDestination] = useState("Mysore");
  const [tripMode, setTripMode] = useState<"single" | "multi">("single");
  const [multiStops, setMultiStops] = useState<PlannerStopDraft[]>([
    { id: "init-gokarna", destination: "Gokarna", days: 2 },
    { id: "init-murudeshwar", destination: "Murudeshwar", days: 1 },
    { id: "init-dandeli", destination: "Dandeli", days: 2 },
  ]);
  const [returnToOrigin, setReturnToOrigin] = useState(true);
  const [routePreview, setRoutePreview] = useState<RoutePreviewResponse | null>(null);
  const [startDate, setStartDate] = useState("");
  const [returnDate, setReturnDate] = useState("");
  const [adultsInput, setAdultsInput] = useState("2");
  const [childrenInput, setChildrenInput] = useState("0");
  const [budgetInput, setBudgetInput] = useState("15000");

  const multiTotalDays = multiStops.reduce((acc, s) => acc + Math.max(1, Number(s.days || 1)), 0);
  const singleDays = computeInclusiveDays(startDate, returnDate);
  const days = tripMode === "multi" && multiStops.length >= 2 ? multiTotalDays : singleDays || 3;
  const hasValidDates =
    tripMode === "multi" && multiStops.length >= 2
      ? Boolean(startDate)
      : Boolean(startDate && returnDate && singleDays >= 1);
  const activePrimaryDestination =
    tripMode === "multi" && multiStops.length >= 1
      ? multiStops[0].destination.trim() || destination
      : destination;
  const activeRouteLabel =
    tripMode === "multi" && multiStops.length >= 2
      ? multiStops.map((s) => s.destination.trim()).join(" → ")
      : destination;
  const adults = Math.min(9, Math.max(1, parseInt(adultsInput, 10) || 1));
  const children = Math.min(8, Math.max(0, parseInt(childrenInput, 10) || 0));
  const budgetPerPerson = Math.max(1000, parseInt(budgetInput, 10) || 5000);
  const [transportPref, setTransportPref] = useState<"any" | "train" | "flight" | "bus">("any");
  const [researchModes, setResearchModes] = useState<Array<"train" | "flight" | "bus">>([
    "train",
    "flight",
    "bus",
  ]);
  const [busType, setBusType] = useState("any");
  const [depTimePref, setDepTimePref] = useState("any");
  const [trainClass, setTrainClass] = useState("3A");
  const [cabinClass, setCabinClass] = useState<"economy" | "premium_economy" | "business" | "first">("economy");
  const [preferredAirlines, setPreferredAirlines] = useState("");
  const [maxConnections, setMaxConnections] = useState<string>("all");
  const [partyType, setPartyType] = useState<"friends" | "family" | "solo">("friends");
  const [stayPref, setStayPref] = useState("balanced");
  const [travelPace, setTravelPace] = useState("moderate");
  const [interests, setInterests] = useState<string[]>(["Nature", "Mountains"]);
  const [accessibleOnly, setAccessibleOnly] = useState(false);
  const [placePreview, setPlacePreview] = useState<{
    attractions: Array<{ name: string; category: string; description?: string; cost_inr?: number }>;
    restaurants: Array<{ name: string; cuisine?: string }>;
  } | null>(null);
  const [includedSpots, setIncludedSpots] = useState<string[]>([]);
  const [useHindsight, setUseHindsight] = useState(true);
  const [currentInstruction, setCurrentInstruction] = useState("");

  const [discovering, setDiscovering] = useState(false);
  const generateInFlightRef = useRef(false);
  const [discoveryResult, setDiscoveryResult] = useState<DiscoveryRecommendationsResponse | null>(null);
  const [accomResult, setAccomResult] = useState<AccommodationDiscoveryResponse | null>(null);
  const [selectedStay, setSelectedStay] = useState<StayOption | null>(null);
  const [roomsInput, setRoomsInput] = useState("1");
  const roomsCount = Math.min(8, Math.max(1, parseInt(roomsInput, 10) || 1));
  const [maxStayNightly, setMaxStayNightly] = useState<string>("");
  const [stayTypeFilter, setStayTypeFilter] = useState("any");
  const [stayAmenitiesFilter, setStayAmenitiesFilter] = useState("");
  const [selectedJourneyRecordId, setSelectedJourneyRecordId] = useState<number | null>(null);
  const [selectedOption, setSelectedOption] = useState<NormalizedOption | null>(null);
  const [fbOpen, setFbOpen] = useState(false);
  const [fbSatisfactory, setFbSatisfactory] = useState(true);
  const [fbDurationOk, setFbDurationOk] = useState(true);
  const [fbFareOk, setFbFareOk] = useState(true);
  const [fbMatched, setFbMatched] = useState(true);
  const [fbAgain, setFbAgain] = useState(true);
  const [fbNote, setFbNote] = useState("");
  const [fbSubmitting, setFbSubmitting] = useState(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [generatedTrip, setGeneratedTrip] = useState<GeneratedTrip | null>(null);
  const [selectingTier, setSelectingTier] = useState<string | null>(null);
  const [minTravelDate, setMinTravelDate] = useState(MIN_FALLBACK_TRAVEL_DATE);

  useEffect(() => {
    setMinTravelDate(getTodayIsoDate());
  }, []);

  const step1DateError =
    startDate || (tripMode === "single" ? returnDate : "")
      ? validateDateRange(startDate, tripMode === "multi" ? undefined : returnDate, {
          requireEnd: false,
        })
      : null;

  // Contextual What-If Scenario Lab state (consolidated into PLAN)
  const [plannerTool, setPlannerTool] = useState<"compose" | "what-if">(() =>
    searchParams.get("tool") === "what-if" ? "what-if" : "compose"
  );
  const [savedTrips, setSavedTrips] = useState<
    Array<{
      id: number;
      title: string;
      origin?: string;
      destination?: string;
      start_date?: string;
      days: number;
      total_budget: number;
      status?: string;
    }>
  >([]);
  const [simTripId, setSimTripId] = useState<string>("");
  const [simBudgetDelta, setSimBudgetDelta] = useState(3000);
  const [simExtraDays, setSimExtraDays] = useState(1);
  const [simTransportMode, setSimTransportMode] = useState("");
  const [simCloserHotel, setSimCloserHotel] = useState(true);
  const [simLoading, setSimLoading] = useState(false);
  const [simOutcome, setSimOutcome] = useState<{
    original: {
      total_estimated: number;
      days: number;
      total_budget: number;
      remaining_budget: number;
    };
    simulated: {
      total_estimated: number;
      days: number;
      total_budget: number;
      remaining_budget: number;
      within_budget: boolean;
    };
    delta_estimated: number;
    changes_applied: string[];
  } | null>(null);

  // Hydrate saved user preferences once so we never ask repeatedly for saved profile fields
  useEffect(() => {
    if (!getToken()) return;
    apiRequest<{
      preferred_transportation?: string;
      preferred_departure_time?: string;
      preferred_train_class?: string;
      preferred_airline?: string;
      travel_party_type?: "friends" | "family" | "solo";
      default_budget_inr?: number;
      preferred_travel_pace?: string;
      interests?: string[];
      direct_journey_only?: boolean;
    }>("/api/users/me/preferences")
      .then((pref) => {
        if (pref.preferred_transportation) {
          const pt = pref.preferred_transportation.toLowerCase();
          if (pt === "bus") {
            setTransportPref("bus");
            setResearchModes(["bus"]);
          } else if (pt === "train") {
            setTransportPref("train");
            setResearchModes(["train"]);
          } else if (pt === "flight") {
            setTransportPref("flight");
            setResearchModes(["flight"]);
          } else {
            setTransportPref("any");
            setResearchModes(["train", "flight", "bus"]);
          }
        }
        if (pref.preferred_departure_time) setDepTimePref(pref.preferred_departure_time);
        if (pref.preferred_train_class) setTrainClass(pref.preferred_train_class);
        if (pref.preferred_airline) setPreferredAirlines(pref.preferred_airline);
        if (pref.travel_party_type) setPartyType(pref.travel_party_type);
        if (pref.default_budget_inr) setBudgetInput(String(pref.default_budget_inr));
        if (pref.preferred_travel_pace) setTravelPace(pref.preferred_travel_pace);
        if (pref.interests && pref.interests.length > 0) setInterests(pref.interests);
        if (pref.direct_journey_only) setMaxConnections("0");
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    const destParam = searchParams.get("destination");
    const originParam = searchParams.get("origin");
    const dateParam = searchParams.get("date");
    const travParam = searchParams.get("travellers");
    const daysParam = searchParams.get("days");
    const paceParam = searchParams.get("pace");
    const tierParam = searchParams.get("tier");
    const spotsParam = searchParams.get("spots");
    const hubParam = searchParams.get("hub");

    if (destParam) setDestination(destParam);
    if (originParam) setOrigin(originParam);
    if (spotsParam) {
      const parsedSpots = spotsParam
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      if (parsedSpots.length > 0) setIncludedSpots(parsedSpots);
    }
    if (hubParam && destParam) {
      const baseDays = Math.max(1, Math.min(4, Number(daysParam || 2)));
      const effectiveTier =
        tierParam && ["budget", "balanced", "comfort"].includes(tierParam) ? tierParam : "balanced";
      setMultiStops([
        { id: `s1-${Date.now()}`, destination: destParam, days: baseDays, stay_preference: effectiveTier },
        { id: `s2-${Date.now()}`, destination: hubParam, days: 2, stay_preference: effectiveTier },
      ]);
      setTripMode("multi");
    }
    if (dateParam) setStartDate(dateParam);
    if (travParam) setAdultsInput(String(Math.max(1, Number(travParam) || 2)));
    if (dateParam && daysParam) {
      const targetDays = Math.min(21, Math.max(1, Number(daysParam) || 1));
      setReturnDate(addCalendarDays(dateParam, targetDays - 1));
    }
    if (paceParam && ["relaxed", "moderate", "packed"].includes(paceParam)) {
      setTravelPace(paceParam);
    }
    if (tierParam && ["budget", "balanced", "comfort"].includes(tierParam)) {
      setStayPref(tierParam);
    }
    if (searchParams.get("tool") === "what-if") {
      setPlannerTool("what-if");
    } else {
      setPlannerTool("compose");
    }
    const tripIdParam = searchParams.get("tripId");
    if (tripIdParam) setSimTripId(tripIdParam);
  }, [searchParams]);

  useEffect(() => {
    if (!getToken()) return;
    apiRequest<{
      trips: Array<{
        id: number;
        title: string;
        origin?: string;
        destination?: string;
        start_date?: string;
        days: number;
        total_budget: number;
        status?: string;
      }>;
    }>("/api/trips")
      .then((res) => {
        const uniqueSaved = dedupeTripsForSelector(res.trips || [], null, "exact");
        setSavedTrips(uniqueSaved);
        if (generatedTrip) {
          setSimTripId(String(generatedTrip.id));
        } else if (!simTripId && uniqueSaved.length > 0) {
          setSimTripId(String(uniqueSaved[0].id));
        }
      })
      .catch(() => {});
  }, [generatedTrip, simTripId]);

  const handleRunWhatIf = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!simTripId) return;
    setSimLoading(true);
    setError(null);
    try {
      const res = await apiRequest<NonNullable<typeof simOutcome>>(
        `/api/trips/${simTripId}/what-if`,
        {
          method: "POST",
          body: JSON.stringify({
            budget_delta: simBudgetDelta,
            extra_days: simExtraDays,
            transport_mode: simTransportMode || null,
            closer_hotel: simCloserHotel,
          }),
        }
      );
      setSimOutcome(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "What-If simulation failed.");
    } finally {
      setSimLoading(false);
    }
  };

  const totalTravellers = adults + children;
  const totalBudgetCap = budgetPerPerson * totalTravellers;

  const toggleInterest = (val: string) => {
    setInterests((prev) =>
      prev.includes(val) ? prev.filter((x) => x !== val) : [...prev, val]
    );
  };

  const toggleIncludedSpot = (spotName: string) => {
    setIncludedSpots((prev) =>
      prev.some((s) => s.toLowerCase() === spotName.toLowerCase())
        ? prev.filter((s) => s.toLowerCase() !== spotName.toLowerCase())
        : [...prev, spotName]
    );
  };

  const handleAddHubFromExplorer = (hubName: string, extraDays: number) => {
    const firstDest = destination.trim() || "Ooty";
    setMultiStops([
      {
        id: `s1-${Date.now()}`,
        destination: firstDest,
        days: Math.max(1, Math.min(5, singleDays)),
        stay_preference: stayPref,
      },
      {
        id: `s2-${Date.now()}`,
        destination: hubName,
        days: Math.max(1, extraDays || 1),
        stay_preference: stayPref,
      },
    ]);
    setTripMode("multi");
    setToast(`Added en-route/nearby stop "${hubName}" to build a connected multi-destination circuit.`);
  };

  const handleDiscoverAccommodations = async () => {
    try {
      const checkIn = startDate;
      if (validateIsoDate(checkIn)) return;
      let checkOut = returnDate;
      if (!checkOut || checkOut <= checkIn || validateIsoDate(checkOut)) {
        checkOut = addCalendarDays(checkIn, Math.max(1, days - 1));
      }
      if (!checkOut) return;
      const res = await apiRequest<AccommodationDiscoveryResponse>("/api/accommodations/search", {
        method: "POST",
        auth: Boolean(getToken()),
        body: JSON.stringify({
          destination,
          check_in: checkIn,
          check_out: checkOut,
          guests: totalTravellers,
          rooms: roomsCount,
          max_budget_per_night: maxStayNightly ? Number(maxStayNightly) : null,
          accommodation_type: stayTypeFilter,
          amenities: [
            ...stayAmenitiesFilter
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean),
            ...(accessibleOnly ? ["Step-free ground rooms"] : []),
          ],
        }),
      });
      setAccomResult(res);
    } catch {
      // Non-fatal fallback
    }
  };

  const handleSelectTransportRequirement = (val: "any" | "train" | "flight" | "bus") => {
    setTransportPref(val);
    if (val === "any") {
      setResearchModes(["train", "flight", "bus"]);
    } else {
      setResearchModes([val]);
    }
  };

  const toggleResearchMode = (m: "train" | "flight" | "bus") => {
    setResearchModes((prev) => {
      const exists = prev.includes(m);
      if (exists && prev.length === 1) return prev; // Keep at least one mode selected
      const next = exists ? prev.filter((x) => x !== m) : [...prev, m];
      if (next.length >= 2) {
        setTransportPref("any");
      } else if (next.length === 1) {
        setTransportPref(next[0]);
      }
      return next;
    });
  };

  const activeResearchLabel =
    researchModes.length === 3
      ? "Bus, Train & Flight"
      : researchModes
          .map((m) => (m === "train" ? "Trains" : m === "flight" ? "Flights" : "Buses"))
          .join(" & ");

  const validateDatesOrSetError = (): boolean => {
    if (origin.trim().length < 2) {
      setError("Please enter a valid origin city, station, or airport (at least 2 characters).");
      setStep(1);
      return false;
    }
    if (tripMode === "multi") {
      if (multiStops.length < 2) {
        setError("Please add at least 2 destinations for a multi-stop circuit.");
        setStep(1);
        return false;
      }
      if (multiStops.some((s) => s.destination.trim().length < 2)) {
        setError("Each multi-destination stop must be at least 2 characters.");
        setStep(1);
        return false;
      }
      const multiDateErr = validateIsoDate(startDate, { label: "Departure date" });
      if (multiDateErr) {
        setError(multiDateErr);
        setStep(1);
        return false;
      }
      return true;
    }
    if (destination.trim().length < 2) {
      setError("Please enter a valid destination (at least 2 characters).");
      setStep(1);
      return false;
    }
    const singleDateErr = validateDateRange(startDate, returnDate, { requireEnd: true, maxDays: 21 });
    if (singleDateErr) {
      setError(singleDateErr);
      setStep(1);
      return false;
    }
    return true;
  };

  const handleDiscoverAndRecommend = async () => {
    if (!validateDatesOrSetError()) return;
    setDiscovering(true);
    setError(null);
    setToast(null);
    try {
      const [res, , resPlaces] = await Promise.all([
        apiRequest<DiscoveryRecommendationsResponse>(
          "/api/travel/recommendations",
          {
            method: "POST",
            auth: Boolean(getToken()),
            body: JSON.stringify({
              origin,
              destination: activePrimaryDestination,
              departure_date: startDate,
              return_date: addCalendarDays(startDate, Math.max(0, days - 1)) || null,
              adults,
              children,
              preferred_class: trainClass,
              preferred_train_class: trainClass,
              cabin_class: cabinClass,
              bus_type: busType,
              modes: researchModes,
              max_budget: totalBudgetCap,
              preferred_mode: transportPref,
              preferred_departure_time: depTimePref,
              preferred_airlines: preferredAirlines
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean),
              preferred_airline: preferredAirlines,
              max_connections: maxConnections === "all" ? null : Number(maxConnections),
              direct_only: maxConnections === "0",
              travel_party_type: partyType,
              use_hindsight: useHindsight,
              current_instruction: currentInstruction.trim() || null,
            }),
          }
        ),
        handleDiscoverAccommodations(),
        apiRequest<{
          attractions?: Array<{ name: string; category: string; description?: string; cost_inr?: number }>;
          spots_ranked?: Array<{ name: string; category: string; description?: string; cost_inr?: number }>;
          restaurants?: Array<{ name: string; cuisine?: string }>;
        }>(
          `/api/destinations/research?destination=${encodeURIComponent(activePrimaryDestination)}&days=${days}&travellers_count=${totalTravellers}&budget_per_person=${budgetPerPerson}&travel_date=${encodeURIComponent(startDate)}`,
          { auth: Boolean(getToken()) }
        ).catch(() => null),
      ]);
      setDiscoveryResult(res);
      if (resPlaces) {
        setPlacePreview({
          attractions: (resPlaces.attractions?.length ? resPlaces.attractions : resPlaces.spots_ranked || []).slice(0, 6),
          restaurants: (resPlaces.restaurants || []).slice(0, 4),
        });
      }
      setStep(4);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to discover trains & flights.");
    } finally {
      setDiscovering(false);
    }
  };

  const handleSelectJourneyOption = async (
    opt: NormalizedOption,
    category: "budget" | "best_overall" | "comfort" | "custom" = "custom"
  ) => {
    setError(null);
    setSelectedOption(opt);
    if (!getToken()) {
      setToast("Selected transport option for this session. Sign in to save permanently.");
      return;
    }
    try {
      const saved = await apiRequest<{ id: number }>("/api/travel/select-journey", {
        method: "POST",
        body: JSON.stringify({
          search_id: discoveryResult?.search_id || opt.search_id || null,
          transport_option_id: opt.db_option_id || null,
          mode: opt.mode,
          recommendation_category: category,
          option_snapshot: opt,
          recommendation_meta: {
            origin,
            destination,
            departure_date: startDate,
            rejected_alternatives: [
              ...(discoveryResult?.trains || []),
              ...(discoveryResult?.flights || []),
              ...(discoveryResult?.buses || []),
            ]
              .filter((other) => other.id !== opt.id)
              .slice(0, 2)
              .map((other) => `${other.carrier_name || other.mode} (₹${other.total_fare ?? "?"})`),
          },
        }),
      });
      setSelectedJourneyRecordId(saved.id);
      setFbOpen(true);
      setToast(
        `Saved ${opt.carrier_name || opt.train_name || opt.airline_name} & retained journey preference to Hindsight.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not persist journey selection.");
    }
  };

  const handleJourneyFeedbackSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedOption) return;
    setFbSubmitting(true);
    setError(null);
    try {
      await apiRequest("/api/travel-feedback", {
        method: "POST",
        body: JSON.stringify({
          rating: fbSatisfactory && fbFareOk ? 5 : fbSatisfactory ? 4 : 3,
          selected_journey_id: selectedJourneyRecordId,
          origin,
          destination,
          mode: selectedOption.mode,
          transport_satisfactory: fbSatisfactory,
          duration_acceptable: fbDurationOk,
          fare_reasonable: fbFareOk,
          matched_preferences: fbMatched,
          would_choose_again: fbAgain,
          notes: fbNote,
          retain_to_hindsight: true,
        }),
      });
      setFbOpen(false);
      setFbNote("");
      setToast("Feedback stored & retained in Hindsight (your explicit profile remains unchanged).");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save journey feedback.");
    } finally {
      setFbSubmitting(false);
    }
  };

  const handleGenerate = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!validateDatesOrSetError()) return;
    if (generateInFlightRef.current) return;
    generateInFlightRef.current = true;
    setLoading(true);
    setError(null);
    try {
      const chosenMode =
        selectedOption?.mode ||
        (transportPref === "flight" ? "flight" : transportPref === "bus" ? "bus" : "train");
      const isMultiSubmit = tripMode === "multi" && multiStops.length >= 2;
      const trip = await apiRequest<GeneratedTrip>("/api/trips", {
        method: "POST",
        body: JSON.stringify({
          origin,
          destination: isMultiSubmit
            ? multiStops.map((s) => s.destination.trim()).join(" → ")
            : destination,
          destinations: isMultiSubmit
            ? multiStops.map((s) => ({
                destination: s.destination.trim(),
                days: Math.max(1, Number(s.days || 1)),
                stay_preference: s.stay_preference || stayPref,
                notes: s.notes || "",
              }))
            : null,
          return_to_origin: returnToOrigin,
          start_date: startDate,
          days,
          travellers_count: totalTravellers,
          budget_per_person: budgetPerPerson,
          total_budget: totalBudgetCap,
          transportation_preference: chosenMode,
          accommodation_preference: stayPref,
          interests,
          travel_pace: travelPace,
          selected_tier: "balanced",
          use_hindsight: useHindsight,
          search_id: discoveryResult?.search_id || null,
          selected_journey_id: selectedJourneyRecordId,
          selected_transport_option: selectedOption || null,
          selected_accommodation_option: selectedStay || null,
          recommendations_snapshot: discoveryResult?.recommendations || null,
          included_spots: includedSpots,
        }),
      });
      setGeneratedTrip(trip);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate trip.");
    } finally {
      generateInFlightRef.current = false;
      setLoading(false);
    }
  };

  const handleChooseTier = async (tier: "budget" | "balanced" | "comfort") => {
    if (!generatedTrip) return;
    setSelectingTier(tier);
    try {
      await apiRequest(`/api/trips/${generatedTrip.id}/select-plan`, {
        method: "POST",
        body: JSON.stringify({ tier }),
      });
      router.push(`/trips/${generatedTrip.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not select tier.");
      setSelectingTier(null);
    }
  };

  return (
    <div className="space-y-8">
      {/* Mode Switcher: Journey Composer | What-If Scenario Lab */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="inline-flex rounded-full bg-[#F1EBDD] p-1 border border-[#E6DDCF]">
          <button
            type="button"
            onClick={() => setPlannerTool("compose")}
            className={`px-4 py-1.5 rounded-full text-xs font-medium transition-colors cursor-pointer ${
              plannerTool === "compose"
                ? "bg-[#30251F] text-[#F8F4EA]"
                : "text-[#75675A] hover:text-[#30251F]"
            }`}
          >
            AI Journey Composer
          </button>
          <button
            type="button"
            onClick={() => setPlannerTool("what-if")}
            className={`px-4 py-1.5 rounded-full text-xs font-medium transition-colors inline-flex items-center gap-1.5 cursor-pointer ${
              plannerTool === "what-if"
                ? "bg-[#30251F] text-[#F8F4EA]"
                : "text-[#75675A] hover:text-[#30251F]"
            }`}
          >
            <FlaskConical className="h-3.5 w-3.5" />
            What-If Scenario Lab
          </button>
        </div>
        {generatedTrip && plannerTool === "compose" && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => {
              setSimTripId(String(generatedTrip.id));
              setPlannerTool("what-if");
            }}
          >
            <FlaskConical className="h-3.5 w-3.5 text-[#A77B55]" />
            Simulate Trade-offs on New Plan
          </Button>
        )}
      </div>

      {plannerTool === "what-if" ? (
        <div className="grid lg:grid-cols-12 gap-6 items-start">
          <Card className="lg:col-span-5">
            <CardHeader className="border-b border-[#E6DDCF]">
              <SectionLabel>Contextual Scenario Simulator</SectionLabel>
              <h2 className="font-editorial text-2xl text-[#30251F] mt-1">
                Test Trade-offs Before Locking Your Trip
              </h2>
            </CardHeader>
            <CardContent className="pt-6">
              <form onSubmit={handleRunWhatIf} className="space-y-4 text-xs">
                <div>
                  <label className="block text-[#75675A] mb-1.5">Target Planned Trip</label>
                  <Select
                    value={simTripId}
                    onChange={(e) => {
                      setSimTripId(e.target.value);
                      setSimOutcome(null);
                    }}
                  >
                    {savedTrips.length === 0 ? (
                      <option value="">Compose a trip first to simulate scenarios</option>
                    ) : (
                      savedTrips.map((t) => (
                        <option key={t.id} value={String(t.id)}>
                          {formatTripOptionLabel(t, { includeBudget: true })}
                        </option>
                      ))
                    )}
                  </Select>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[#75675A] mb-1.5">Budget Delta (₹)</label>
                    <NumericInput
                      allowNegative
                      fallback={0}
                      placeholder="0"
                      value={simBudgetDelta}
                      onValueChange={setSimBudgetDelta}
                    />
                  </div>
                  <div>
                    <label className="block text-[#75675A] mb-1.5">Extra / Fewer Days</label>
                    <NumericInput
                      allowNegative
                      min={-2}
                      max={5}
                      fallback={0}
                      placeholder="0"
                      value={simExtraDays}
                      onValueChange={setSimExtraDays}
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-[#75675A] mb-1.5">Alternative Transport Mode</label>
                  <Select
                    value={simTransportMode}
                    onChange={(e) => setSimTransportMode(e.target.value)}
                  >
                    <option value="">Keep current corridor</option>
                    <option value="train">Rail (Express / Hill Rail)</option>
                    <option value="bus">Sleeper Coach (-22% fare)</option>
                    <option value="flight">Flight + Transfer (+160% fare)</option>
                  </Select>
                </div>
                <label className="flex items-center gap-2.5 p-3.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] cursor-pointer text-[#30251F]">
                  <input
                    type="checkbox"
                    checked={simCloserHotel}
                    onChange={(e) => setSimCloserHotel(e.target.checked)}
                    className="accent-[#30251F]"
                  />
                  <span>Prioritize central stay closer to main attractions</span>
                </label>
                <Button
                  type="submit"
                  variant="primary"
                  className="w-full"
                  disabled={simLoading || !simTripId}
                >
                  <FlaskConical className="h-4 w-4" />
                  {simLoading ? "Simulating..." : "Run What-If Simulation"}
                </Button>
              </form>
            </CardContent>
          </Card>

          <div className="lg:col-span-7 space-y-5">
            {!simOutcome ? (
              <Card className="p-10 text-center space-y-3">
                <p className="font-editorial text-2xl text-[#30251F]">
                  Explore Planning Trade-offs Without Modifying Stored Plans
                </p>
                <p className="text-sm text-[#75675A] max-w-md mx-auto">
                  Adjust days, transport mode, hotel centrality, or budget allowance on the left to
                  inspect deterministic cost and feasibility impact.
                </p>
              </Card>
            ) : (
              <Card>
                <CardHeader className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E6DDCF]">
                  <div>
                    <SectionLabel>Simulation Outcome</SectionLabel>
                    <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                      Baseline vs Simulated Journey
                    </h3>
                  </div>
                  <Badge variant={simOutcome.simulated.within_budget ? "olive" : "rose"}>
                    {simOutcome.simulated.within_budget ? "Within Simulated Cap" : "Exceeds Cap"}
                  </Badge>
                </CardHeader>
                <CardContent className="pt-6 space-y-5">
                  <div className="grid sm:grid-cols-2 gap-4">
                    <div className="p-5 rounded-2xl bg-[#F8F4EA] border border-[#E6DDCF] space-y-2 tabular-nums">
                      <p className="text-[11px] uppercase tracking-[0.16em] text-[#75675A]">
                        Original Baseline
                      </p>
                      <p className="type-metric text-3xl text-[#30251F]">
                        {formatINR(simOutcome.original.total_estimated)}
                      </p>
                      <p className="text-xs text-[#75675A]">
                        {simOutcome.original.days} days · Cap{" "}
                        {formatINR(simOutcome.original.total_budget)} · Remaining{" "}
                        {formatINR(simOutcome.original.remaining_budget)}
                      </p>
                    </div>
                    <div className="p-5 rounded-2xl bg-[#30251F] text-[#FFFCF5] space-y-2 tabular-nums">
                      <p className="text-[11px] uppercase tracking-[0.16em] text-[#D8B491]">
                        Simulated Scenario
                      </p>
                      <p className="type-metric text-3xl text-[#FFFCF5]">
                        {formatINR(simOutcome.simulated.total_estimated)}
                      </p>
                      <p className="text-xs text-[#D7CBBF]">
                        {simOutcome.simulated.days} days · Cap{" "}
                        {formatINR(simOutcome.simulated.total_budget)} · Remaining{" "}
                        {formatINR(simOutcome.simulated.remaining_budget)}
                      </p>
                    </div>
                  </div>
                  <div className="p-4 rounded-2xl bg-[#F1EBDD]/60 border border-[#E6DDCF] space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-[#30251F]">Estimated Cost Delta</span>
                      <span className="font-medium text-[#A77B55]">
                        {simOutcome.delta_estimated >= 0 ? "+" : ""}
                        {formatINR(simOutcome.delta_estimated)}
                      </span>
                    </div>
                    <div className="pt-2 border-t border-[#E6DDCF] space-y-1 text-[#75675A]">
                      {simOutcome.changes_applied.map((c, idx) => (
                        <p key={idx} className="flex items-start gap-1.5">
                          <ArrowRight className="h-3.5 w-3.5 text-[#A77B55] shrink-0 mt-0.5" />
                          <span>{c}</span>
                        </p>
                      ))}
                    </div>
                  </div>
                  {simTripId && (
                    <Link href={`/trips/${simTripId}#what-if`} className="inline-block">
                      <Button variant="outline" size="sm">
                        Open Full Itinerary →
                      </Button>
                    </Link>
                  )}
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      ) : (
        <>
      {/* Guided Progress Indicator */}
      <div className="rounded-2xl border border-[#E6DDCF] bg-[#FFFCF5] p-4 sm:p-5">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {PLANNER_STEPS.map((s) => {
            const active = step === s.id;
            const completed = step > s.id;
            return (
              <button
                key={s.id}
                type="button"
                onClick={() => setStep(s.id)}
                className={`flex items-center gap-3 p-3 rounded-xl border text-left transition-all cursor-pointer ${
                  active
                    ? "bg-[#30251F] text-[#F8F4EA] border-[#30251F]"
                    : completed
                    ? "bg-[#EEF0E6]/85 text-[#30251F] border-[#D5C5AA]"
                    : "bg-[#F1EBDD] text-[#75675A] border-[#D5C5AA]/80 hover:border-[#A77B55]"
                }`}
              >
                <span
                  className={`h-7 w-7 rounded-full text-xs font-semibold flex items-center justify-center shrink-0 tabular-nums ${
                    active
                      ? "bg-[#A77B55] text-white"
                      : completed
                      ? "bg-[#777A60] text-[#FFFCF5]"
                      : "bg-[#FFFCF5] border border-[#D5C5AA] text-[#75675A]"
                  }`}
                >
                  {s.id}
                </span>
                <span className="text-xs font-medium truncate">{s.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Multi-Step Form */}
      <form onSubmit={handleGenerate} className="grid lg:grid-cols-12 gap-6 items-start">
        <Card className="lg:col-span-8">
          <CardContent className="p-7 sm:p-9 space-y-7">
            {step === 1 && (
              <div className="space-y-6 accordion-enter">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <SectionLabel>Step 01 · Route &amp; Schedule</SectionLabel>
                    <h2 className="type-section-heading text-[#30251F] mt-1">
                      {tripMode === "multi"
                        ? "Plan your connected multi-destination circuit"
                        : "Where & when are you travelling?"}
                    </h2>
                  </div>

                  {/* Single vs Multi-Destination Mode Selector */}
                  <div className="inline-flex rounded-full bg-[#F1EBDD] p-1 border border-[#D5C5AA] text-xs font-medium">
                    <button
                      type="button"
                      onClick={() => setTripMode("single")}
                      className={`px-3.5 py-1.5 rounded-full transition-colors cursor-pointer ${
                        tripMode === "single"
                          ? "bg-[#30251F] text-[#FFFCF5]"
                          : "text-[#75675A] hover:text-[#30251F]"
                      }`}
                    >
                      Single Destination
                    </button>
                    <button
                      type="button"
                      onClick={() => setTripMode("multi")}
                      className={`px-3.5 py-1.5 rounded-full transition-colors cursor-pointer ${
                        tripMode === "multi"
                          ? "bg-[#30251F] text-[#FFFCF5]"
                          : "text-[#75675A] hover:text-[#30251F]"
                      }`}
                    >
                      Multi-Destination ({multiStops.length} Stops)
                    </button>
                  </div>
                </div>

                {tripMode === "single" ? (
                  <>
                    <div className="grid sm:grid-cols-2 gap-5">
                      <div>
                        <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                          Origin City / Airport / Station
                        </label>
                        <Input value={origin} onChange={(e) => setOrigin(e.target.value)} required />
                      </div>
                      <div>
                        <div className="flex items-center justify-between gap-2 mb-1.5">
                          <label className="block text-xs font-medium text-[#75675A]">
                            Destination City / Airport / Station
                          </label>
                          <button
                            type="button"
                            onClick={() => {
                              const firstDest = destination.trim() || "Gokarna";
                              setMultiStops([
                                {
                                  id: `s1-${Date.now()}`,
                                  destination: firstDest,
                                  days: Math.max(1, Math.min(4, Math.floor(singleDays / 2) || 2)),
                                  stay_preference: stayPref,
                                },
                                {
                                  id: `s2-${Date.now()}`,
                                  destination: firstDest.toLowerCase() === "gokarna" ? "Murudeshwar" : "Dandeli",
                                  days: 2,
                                  stay_preference: stayPref,
                                },
                              ]);
                              setTripMode("multi");
                            }}
                            className="text-[11px] font-medium text-[#A77B55] hover:text-[#30251F] cursor-pointer"
                          >
                            + Add Destination (Multi-Stop)
                          </button>
                        </div>
                        <Input
                          value={destination}
                          onChange={(e) => {
                            setDestination(e.target.value);
                            setIncludedSpots([]);
                          }}
                          required
                        />
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      {CURATED_DESTINATIONS.map((d) => (
                        <button
                          key={d}
                          type="button"
                          onClick={() => {
                            setDestination(d);
                            setIncludedSpots([]);
                          }}
                          className={`px-3 py-1 rounded-full text-xs border transition-colors cursor-pointer ${
                            destination.toLowerCase() === d.toLowerCase()
                              ? "bg-[#30251F] text-[#F8F4EA] border-[#30251F]"
                              : "bg-[#F8F4EA] text-[#75675A] border-[#E6DDCF] hover:border-[#A77B55]"
                          }`}
                        >
                          {d}
                        </button>
                      ))}
                    </div>

                    <div className="space-y-2">
                      <div className="grid sm:grid-cols-2 gap-5">
                        <div>
                          <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                            Departure Date
                          </label>
                          <Input
                            type="date"
                            min={minTravelDate}
                            max={MAX_TRAVEL_DATE}
                            value={startDate}
                            onChange={(e) => {
                              const nextStart = e.target.value;
                              setStartDate(nextStart);
                              setError(null);
                              if (!nextStart || validateIsoDate(nextStart)) return;
                              if (returnDate && returnDate < nextStart) {
                                setReturnDate(nextStart);
                              } else if (returnDate) {
                                const maxRet = addCalendarDays(nextStart, 20);
                                if (maxRet && returnDate > maxRet) setReturnDate(maxRet);
                              }
                            }}
                            required
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                            Return Date
                          </label>
                          <Input
                            type="date"
                            min={startDate && !validateIsoDate(startDate, { allowPast: true }) ? startDate : minTravelDate}
                            max={
                              startDate && !validateIsoDate(startDate, { allowPast: true })
                                ? addCalendarDays(startDate, 20) || MAX_TRAVEL_DATE
                                : MAX_TRAVEL_DATE
                            }
                            value={returnDate}
                            onChange={(e) => {
                              const nextRet = e.target.value;
                              setError(null);
                              if (!nextRet) {
                                setReturnDate("");
                                return;
                              }
                              setReturnDate(nextRet);
                            }}
                            required
                          />
                        </div>
                      </div>
                      {step1DateError && (
                        <p role="alert" className="text-xs font-medium text-[#8F4133]">
                          {step1DateError}
                        </p>
                      )}
                      <p className="text-xs text-[#75675A] tabular-nums">
                        {singleDays > 0 ? (
                          <>
                            Itinerary length:{" "}
                            <strong className="text-[#30251F]">
                              {pluralize(singleDays, "day")}
                              {singleDays > 1 ? ` · ${pluralize(singleDays - 1, "night")}` : ""}
                            </strong>{" "}
                            (computed automatically from your travel dates)
                          </>
                        ) : (
                          "Select departure and return dates above to calculate your itinerary duration."
                        )}
                      </p>
                    </div>

                    <NearbySpotsCostExplorer
                      origin={origin}
                      destination={destination}
                      travellersCount={totalTravellers}
                      days={singleDays > 0 ? singleDays : 3}
                      accommodationPreference={stayPref}
                      interests={interests}
                      baseTransportCost={selectedOption?.total_fare ?? null}
                      baseTripCost={
                        selectedOption?.total_fare || selectedStay?.total_estimated_stay_cost
                          ? (selectedOption?.total_fare || 0) +
                            (selectedStay?.total_estimated_stay_cost || 0)
                          : null
                      }
                      budgetCap={totalBudgetCap}
                      selectedSpots={includedSpots}
                      onToggleSpot={toggleIncludedSpot}
                      onAddHubToCircuit={handleAddHubFromExplorer}
                      baselineLabel={
                        selectedOption ? "Selected Route + Stay Baseline" : "Estimated Base Trip"
                      }
                    />
                  </>
                ) : (
                  <div className="space-y-5">
                    <div className="grid sm:grid-cols-3 gap-4">
                      <div>
                        <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                          Starting Origin Point
                        </label>
                        <Input
                          value={origin}
                          onChange={(e) => setOrigin(e.target.value)}
                          placeholder="Hyderabad"
                          required
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                          Departure Date
                        </label>
                        <Input
                          type="date"
                          min={minTravelDate}
                          max={MAX_TRAVEL_DATE}
                          value={startDate}
                          onChange={(e) => {
                            setStartDate(e.target.value);
                            setError(null);
                          }}
                          required
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                          Circuit End Date
                        </label>
                        <div className="h-11 px-3.5 rounded-xl bg-[#F1EBDD] border border-[#D5C5AA] flex items-center justify-between text-xs text-[#30251F] tabular-nums">
                          <span className={startDate && !step1DateError ? "text-[#30251F]" : "text-[#75675A]"}>
                            {startDate && !step1DateError
                              ? addCalendarDays(startDate, Math.max(0, days - 1))
                              : "Select departure date"}
                          </span>
                          <Badge variant="bronze">{days}D total</Badge>
                        </div>
                      </div>
                    </div>
                    {step1DateError && (
                      <p role="alert" className="text-xs font-medium text-[#8F4133]">
                        {step1DateError}
                      </p>
                    )}

                    <MultiDestinationBuilder
                      origin={origin}
                      stops={multiStops}
                      onStopsChange={setMultiStops}
                      returnToOrigin={returnToOrigin}
                      onReturnToOriginChange={setReturnToOrigin}
                      travellersCount={totalTravellers}
                      budgetPerPerson={budgetPerPerson}
                      startDate={startDate}
                      accommodationPreference={stayPref}
                      interests={interests}
                      onPreviewUpdate={setRoutePreview}
                    />
                  </div>
                )}
              </div>
            )}

            {step === 2 && (
              <div className="space-y-6 accordion-enter">
                <div>
                  <SectionLabel>Step 02 · Travellers &amp; Budget</SectionLabel>
                  <h2 className="type-section-heading text-[#30251F] mt-1">
                    Who is travelling &amp; target budget?
                  </h2>
                </div>

                <div className="grid sm:grid-cols-4 gap-4">
                  <div>
                    <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                      Adults
                    </label>
                    <Input
                      type="number"
                      min={1}
                      max={9}
                      value={adultsInput}
                      onChange={(e) => setAdultsInput(e.target.value)}
                      onBlur={() => setAdultsInput(String(adults))}
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                      Children
                    </label>
                    <Input
                      type="number"
                      min={0}
                      max={8}
                      value={childrenInput}
                      onChange={(e) => setChildrenInput(e.target.value)}
                      onBlur={() => setChildrenInput(String(children))}
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                      Budget / Person (₹)
                    </label>
                    <Input
                      type="number"
                      min={1000}
                      step={500}
                      value={budgetInput}
                      onChange={(e) => setBudgetInput(e.target.value)}
                      onBlur={() => setBudgetInput(String(budgetPerPerson))}
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                      Group Type
                    </label>
                    <Select
                      value={partyType}
                      onChange={(e) => setPartyType(e.target.value as "friends" | "family" | "solo")}
                    >
                      <option value="friends">Friends</option>
                      <option value="family">Family</option>
                      <option value="solo">Solo</option>
                    </Select>
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-2">
                    Accommodation Type
                  </label>
                  <div className="grid sm:grid-cols-3 gap-3">
                    {[
                      { val: "budget", title: "Budget Stay", desc: "Hostels & simple stays" },
                      { val: "balanced", title: "Standard Hotel", desc: "Comfortable central hotels" },
                      { val: "comfort", title: "Luxury Resort", desc: "Resorts & premium stays" },
                    ].map((opt) => (
                      <button
                        type="button"
                        key={opt.val}
                        onClick={() => setStayPref(opt.val)}
                        className={`p-4 rounded-2xl border text-left transition-all cursor-pointer ${
                          stayPref === opt.val
                            ? "bg-[#30251F] text-[#FFFCF5] border-[#30251F]"
                            : "bg-[#F1EBDD] text-[#30251F] border-[#D5C5AA] hover:border-[#A77B55]"
                        }`}
                      >
                        <p className="font-medium text-sm">{opt.title}</p>
                        <p
                          className={`text-xs mt-1 ${
                            stayPref === opt.val ? "text-[#D7CBBF]" : "text-[#75675A]"
                          }`}
                        >
                          {opt.desc}
                        </p>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {step === 3 && (
              <div className="space-y-6 accordion-enter">
                <div>
                  <SectionLabel>Step 03 · Bus, Rail, Flight &amp; Preferences</SectionLabel>
                  <h2 className="font-editorial text-3xl text-[#30251F] mt-1">
                    Refine transport &amp; pace
                  </h2>
                  <p className="text-xs text-[#75675A] mt-1">
                    Research a specific mode (Bus, Train, or Plane) or compare all three side-by-side before booking.
                  </p>
                </div>

                <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  {[
                    { val: "any", label: "Compare & Book All", note: "Bus · Train · Flight" },
                    { val: "bus", label: "Prioritize Bus", note: "AC Sleeper & Volvo coaches" },
                    { val: "train", label: "Prioritize Rail", note: "Express & hill corridors" },
                    { val: "flight", label: "Prioritize Air", note: "Fastest point-to-point" },
                  ].map((t) => (
                    <button
                      type="button"
                      key={t.val}
                      onClick={() =>
                        handleSelectTransportRequirement(t.val as "any" | "train" | "flight" | "bus")
                      }
                      className={`p-3.5 rounded-2xl border text-left cursor-pointer transition-all ${
                        transportPref === t.val
                          ? "bg-[#30251F] text-[#F8F4EA] border-[#30251F]"
                          : "bg-[#F8F4EA] text-[#30251F] border-[#E6DDCF] hover:border-[#A77B55]"
                      }`}
                    >
                      <p className="text-sm font-medium">{t.label}</p>
                      <p
                        className={`text-xs mt-0.5 ${
                          transportPref === t.val ? "text-[#D7CBBF]" : "text-[#75675A]"
                        }`}
                      >
                        {t.note}
                      </p>
                    </button>
                  ))}
                </div>

                {/* Granular Mode Comparison Checklist */}
                <div className="rounded-2xl bg-[#F1EBDD]/70 border border-[#E6DDCF] px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
                  <span className="font-medium text-[#30251F]">
                    Include in detailed research &amp; comparison:
                  </span>
                  <div className="flex flex-wrap items-center gap-2">
                    {(
                      [
                        { key: "bus", label: "Bus Coaches", icon: Bus },
                        { key: "train", label: "Rail / Trains", icon: Train },
                        { key: "flight", label: "Flights / Plane", icon: Plane },
                      ] as const
                    ).map(({ key, label, icon: IconComp }) => {
                      const active = researchModes.includes(key);
                      return (
                        <button
                          type="button"
                          key={key}
                          onClick={() => toggleResearchMode(key)}
                          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border transition-colors cursor-pointer ${
                            active
                              ? "bg-[#30251F] text-[#FFFCF5] border-[#30251F]"
                              : "bg-[#FFFCF5] text-[#75675A] border-[#D5C5AA] hover:border-[#A77B55]"
                          }`}
                        >
                          <IconComp className="h-3.5 w-3.5" />
                          {label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-3.5 text-xs">
                  <div>
                    <label className="block text-[#75675A] mb-1">Bus Coach Type</label>
                    <Select value={busType} onChange={(e) => setBusType(e.target.value)}>
                      <option value="any">Any Coach</option>
                      <option value="ac_sleeper">AC Sleeper (2+1)</option>
                      <option value="volvo_semisleeper">Volvo Semi-Sleeper</option>
                      <option value="ac_seater">AC Seater Pushback</option>
                      <option value="non_ac">Non-AC Express</option>
                    </Select>
                  </div>
                  <div>
                    <label className="block text-[#75675A] mb-1">Train Class</label>
                    <Select value={trainClass} onChange={(e) => setTrainClass(e.target.value)}>
                      <option value="SL">Sleeper (SL)</option>
                      <option value="3A">AC 3 Tier (3A)</option>
                      <option value="2A">AC 2 Tier (2A)</option>
                      <option value="1A">First AC (1A)</option>
                      <option value="CC">Chair Car (CC)</option>
                    </Select>
                  </div>
                  <div>
                    <label className="block text-[#75675A] mb-1">Flight Cabin</label>
                    <Select
                      value={cabinClass}
                      onChange={(e) =>
                        setCabinClass(
                          e.target.value as "economy" | "premium_economy" | "business" | "first"
                        )
                      }
                    >
                      <option value="economy">Economy</option>
                      <option value="premium_economy">Premium Economy</option>
                      <option value="business">Business</option>
                      <option value="first">First</option>
                    </Select>
                  </div>
                  <div>
                    <label className="block text-[#75675A] mb-1">Departure Window</label>
                    <Select value={depTimePref} onChange={(e) => setDepTimePref(e.target.value)}>
                      <option value="any">Any time</option>
                      <option value="morning">Morning (05–12)</option>
                      <option value="afternoon">Afternoon (12–17)</option>
                      <option value="evening">Evening (17–21)</option>
                      <option value="night">Night (21–05)</option>
                    </Select>
                  </div>
                  <div>
                    <label className="block text-[#75675A] mb-1">Max Stops / Transfers</label>
                    <Select
                      value={maxConnections}
                      onChange={(e) => setMaxConnections(e.target.value)}
                    >
                      <option value="all">Any</option>
                      <option value="0">Direct / Nonstop only</option>
                      <option value="1">Up to 1 stop</option>
                    </Select>
                  </div>
                </div>

                <div className="grid sm:grid-cols-2 gap-4 text-xs">
                  <div>
                    <label className="block text-[#75675A] mb-1">
                      Preferred Airlines (optional, comma-separated)
                    </label>
                    <Input
                      value={preferredAirlines}
                      onChange={(e) => setPreferredAirlines(e.target.value)}
                      placeholder="e.g. IndiGo, Air India, Alliance Air"
                    />
                  </div>
                  <div>
                    <label className="block text-[#75675A] mb-1">Daily Travel Pace</label>
                    <Select value={travelPace} onChange={(e) => setTravelPace(e.target.value)}>
                      <option value="relaxed">Relaxed (2 stops/day)</option>
                      <option value="moderate">Moderate (3 stops/day)</option>
                      <option value="packed">Packed (4 stops/day)</option>
                    </Select>
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-2">
                    Interests
                  </label>
                  <div className="flex flex-wrap gap-2">
                    {INTEREST_OPTIONS.map((item) => {
                      const active = interests.includes(item);
                      return (
                        <button
                          type="button"
                          key={item}
                          onClick={() => toggleInterest(item)}
                          className={`px-4 py-1.5 rounded-full text-xs font-medium border transition-colors cursor-pointer ${
                            active
                              ? "bg-[#A77B55] text-[#FFFCF5] border-[#A77B55]"
                              : "bg-[#F8F4EA] text-[#75675A] border-[#E6DDCF] hover:border-[#A77B55]"
                          }`}
                        >
                          {item}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <label className="flex items-center gap-2.5 p-3.5 rounded-2xl bg-[#F8F4EA] border border-[#E6DDCF] text-xs text-[#30251F] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={accessibleOnly}
                    onChange={(e) => setAccessibleOnly(e.target.checked)}
                    className="accent-[#5B6647]"
                  />
                  <span>
                    <strong>Accessibility-Aware Mode:</strong> prioritize step-free stays and gentler access routes
                  </span>
                </label>
              </div>
            )}

            {step === 4 && (
              <div className="space-y-6 accordion-enter">
                <div>
                  <SectionLabel>Step 04 · Real-Time Discovery &amp; Trip Composition</SectionLabel>
                    <h2 className="type-section-heading text-[#30251F] mt-1">
                    Research {activeResearchLabel}, then save your trip
                  </h2>
                </div>

                <div className="rounded-2xl bg-[#F1EBDD]/80 border border-[#D5C5AA]/80 p-5 grid sm:grid-cols-2 gap-4 text-xs tabular-nums">
                  <div>
                    <span className="text-[#75675A]">
                      {tripMode === "multi" && multiStops.length >= 2
                        ? `Multi-Stop Circuit (${multiStops.length} Stops · ${days}D)`
                        : "Route & Dates"}
                    </span>
                    <p className="font-medium text-[#30251F] text-sm mt-0.5">
                      {origin} → {activeRouteLabel}
                      {tripMode === "multi" && returnToOrigin ? ` → ${origin}` : ""} ·{" "}
                      {hasValidDates ? startDate : "Dates not selected"}
                    </p>
                    {tripMode === "multi" && routePreview && (
                      <p className="text-[11px] text-[#75675A] mt-0.5">
                        ~{routePreview.total_distance_km} km est. · ~{routePreview.total_travel_hours}h total transit · Intercity est. {formatINR(routePreview.estimated_intercity_transport_total)}
                      </p>
                    )}
                  </div>
                  <div>
                    <span className="text-[#75675A]">Party & Total Cap</span>
                    <p className="font-medium text-[#30251F] text-sm mt-0.5">
                      {pluralize(adults, "adult")}
                      {children > 0 ? ` + ${pluralize(children, "child", "children")}` : ""} ·{" "}
                      {formatINR(totalBudgetCap)}
                    </p>
                  </div>
                </div>

                {selectedOption && (
                  <div className="p-4 rounded-2xl bg-[#EEF0E6]/80 border border-[#D6DAC9] text-xs flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-medium text-[#30251F]">
                        Selected Transport:{" "}
                        {selectedOption.carrier_name ||
                          selectedOption.train_name ||
                          selectedOption.airline_name}{" "}
                        {(() => {
                          const svc = formatServiceCode(
                            selectedOption.identifier ||
                              selectedOption.train_number ||
                              selectedOption.flight_number,
                            selectedOption.mode
                          );
                          return svc ? `(${svc})` : "";
                        })()}
                      </p>
                      <p className="text-[#5B6647] mt-0.5 tabular-nums">
                        {formatScheduleRange(
                          selectedOption.departure_time,
                          selectedOption.arrival_time
                        )}{" "}
                        ·{" "}
                        {formatStopsOrTransfers(
                          selectedOption.transfers ?? selectedOption.stops ?? 0,
                          selectedOption.mode
                        )}{" "}
                        ·{" "}
                        {selectedOption.total_fare !== null
                          ? formatINR(selectedOption.total_fare)
                          : "Fare unavailable"}
                      </p>
                    </div>
                    <Badge variant={selectedOption.is_live ? "olive" : "amber"}>
                      {selectedOption.is_live ? "Live" : "Scheduled"}
                    </Badge>
                  </div>
                )}

                <label className="flex items-center justify-between gap-4 p-4 rounded-2xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 cursor-pointer">
                  <div className="flex items-center gap-3">
                    <Brain className="h-5 w-5 text-[#A77B55]" />
                    <div>
                      <p className="text-sm font-medium text-[#30251F]">
                        Activate Hindsight Memory Recall
                      </p>
                      <p className="text-xs text-[#75675A]">
                        Calibrates transfer friction, stay proximity, and cab reserves
                      </p>
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={useHindsight}
                    onChange={(e) => setUseHindsight(e.target.checked)}
                    className="h-4 w-4 accent-[#30251F]"
                  />
                </label>

                {selectedJourneyRecordId && fbOpen && (
                  <form
                    onSubmit={handleJourneyFeedbackSubmit}
                    className="p-4 rounded-2xl bg-[#FFFCF5] border border-[#D6C8B4] space-y-3 text-xs"
                  >
                    <p className="font-medium text-[#30251F]">
                      Quick Feedback on Selected Journey → Retain to Hindsight
                    </p>
                    <div className="grid sm:grid-cols-3 gap-2">
                      <label className="flex items-center gap-2 text-[#30251F]">
                        <input
                          type="checkbox"
                          checked={fbSatisfactory}
                          onChange={(e) => setFbSatisfactory(e.target.checked)}
                          className="accent-[#30251F]"
                        />
                        Transport satisfactory
                      </label>
                      <label className="flex items-center gap-2 text-[#30251F]">
                        <input
                          type="checkbox"
                          checked={fbDurationOk}
                          onChange={(e) => setFbDurationOk(e.target.checked)}
                          className="accent-[#30251F]"
                        />
                        Duration acceptable
                      </label>
                      <label className="flex items-center gap-2 text-[#30251F]">
                        <input
                          type="checkbox"
                          checked={fbFareOk}
                          onChange={(e) => setFbFareOk(e.target.checked)}
                          className="accent-[#30251F]"
                        />
                        Fare reasonable
                      </label>
                      <label className="flex items-center gap-2 text-[#30251F]">
                        <input
                          type="checkbox"
                          checked={fbMatched}
                          onChange={(e) => setFbMatched(e.target.checked)}
                          className="accent-[#30251F]"
                        />
                        Matched preferences
                      </label>
                      <label className="flex items-center gap-2 text-[#30251F]">
                        <input
                          type="checkbox"
                          checked={fbAgain}
                          onChange={(e) => setFbAgain(e.target.checked)}
                          className="accent-[#30251F]"
                        />
                        Would choose again
                      </label>
                    </div>
                    <div className="flex gap-2">
                      <Input
                        value={fbNote}
                        onChange={(e) => setFbNote(e.target.value)}
                        placeholder="Optional note (e.g. Great daytime departure timing)"
                        className="h-9"
                      />
                      <Button type="submit" size="sm" variant="primary" disabled={fbSubmitting}>
                        {fbSubmitting ? "Saving..." : "Save Feedback"}
                      </Button>
                    </div>
                  </form>
                )}

                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Current Trip Instruction (optional — overrides older inferred habits)
                  </label>
                  <Input
                    value={currentInstruction}
                    onChange={(e) => setCurrentInstruction(e.target.value)}
                    placeholder="e.g. I want a comfortable journey this time, my budget is flexible."
                  />
                </div>

                <div className="flex flex-wrap gap-3">
                  <Button
                    type="button"
                    variant="secondary"
                    size="lg"
                    onClick={handleDiscoverAndRecommend}
                    disabled={discovering}
                  >
                    <Train className="h-4 w-4" />
                    {discovering
                      ? `Researching ${activeResearchLabel}...`
                      : researchModes.length > 1
                      ? `1. Compare ${activeResearchLabel}`
                      : `1. Research ${activeResearchLabel}`}
                  </Button>
                  <Button type="submit" variant="primary" size="lg" disabled={loading}>
                    <Sparkles className="h-4 w-4" />
                    {loading
                      ? "Composing 3 Explorer Plans..."
                      : "2. Compose & Save Full Trip"}
                  </Button>
                </div>
              </div>
            )}

            {(step === 1 || step === 2) && error && <StatusNotice type="error" message={error} />}

            {/* Step Footer */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-5 border-t border-[#E6DDCF]">
              {step > 1 ? (
                <Button type="button" variant="outline" onClick={() => setStep((s) => s - 1)}>
                  <ArrowLeft className="h-4 w-4" /> Previous
                </Button>
              ) : (
                <div />
              )}

              {step < 4 && (
                <div className="flex items-center gap-2.5">
                  {step === 3 && (
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={handleDiscoverAndRecommend}
                      disabled={discovering}
                    >
                      {discovering ? "Researching..." : `Discover ${activeResearchLabel} →`}
                    </Button>
                  )}
                  <Button
                    type="button"
                    variant="primary"
                    onClick={() => {
                      if (step === 1 && !validateDatesOrSetError()) return;
                      if (step === 2) {
                        const rawAdults = parseInt(adultsInput, 10);
                        const rawChildren = parseInt(childrenInput || "0", 10);
                        const rawBudget = parseInt(budgetInput, 10);
                        if (Number.isNaN(rawAdults) || rawAdults < 1 || rawAdults > 9) {
                          setError("Adults must be between 1 and 9.");
                          return;
                        }
                        if (Number.isNaN(rawChildren) || rawChildren < 0 || rawChildren > 8) {
                          setError("Children must be between 0 and 8.");
                          return;
                        }
                        if (Number.isNaN(rawBudget) || rawBudget < 1000) {
                          setError("Budget per person must be at least ₹1,000.");
                          return;
                        }
                      }
                      setError(null);
                      setStep((s) => s + 1);
                    }}
                  >
                    Continue <ArrowRight className="h-4 w-4" />
                  </Button>
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        {/* Journey Brief Sidebar — Strategic Dark Espresso Focal Summary */}
        <div className="lg:col-span-4 space-y-4">
          <Card surface="espresso" className="overflow-hidden">
            <div className="h-44 relative">
              <EditorialImage
                src={getDestinationImage(activePrimaryDestination)}
                alt={activeRouteLabel}
                className="h-full w-full object-cover"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#30251F] via-[#30251F]/25 to-transparent" />
              <div className="absolute bottom-3 left-5 right-5 text-[#FFFCF5]">
                <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[#D8B491]">
                  {tripMode === "multi" && multiStops.length >= 2
                    ? `Multi-Stop Brief (${multiStops.length} Stops)`
                    : "Journey Brief"}
                </p>
                <h3 className="type-destination-title text-[#FFFCF5] truncate">
                  {origin} → {activeRouteLabel}
                </h3>
              </div>
            </div>
            <CardContent className="p-5 space-y-3 text-xs tabular-nums">
              <div className="flex justify-between py-2 border-b border-[#FFFCF5]/12">
                <span className="text-[#D7CBBF]">Dates</span>
                <span className="font-medium text-[#FFFCF5]">
                  {tripMode === "multi" && multiStops.length >= 2
                    ? startDate
                      ? `${startDate} → ${addCalendarDays(startDate, Math.max(0, days - 1))} (${pluralize(days, "day")})`
                      : `Select departure (${pluralize(days, "day")})`
                    : startDate && returnDate
                    ? `${startDate} → ${returnDate} (${pluralize(singleDays, "day")})`
                    : startDate
                    ? `${startDate} → Select return`
                    : "Dates not selected"}
                </span>
              </div>
              {tripMode === "multi" && routePreview && (
                <div className="flex justify-between py-2 border-b border-[#FFFCF5]/12">
                  <span className="text-[#D7CBBF]">Circuit Distance</span>
                  <span className="font-medium text-[#D8B491]">
                    ~{routePreview.total_distance_km} km · ~{routePreview.total_travel_hours}h
                  </span>
                </div>
              )}
              <div className="flex justify-between py-2 border-b border-[#FFFCF5]/12">
                <span className="text-[#D7CBBF]">Travellers</span>
                <span className="font-medium text-[#FFFCF5]">
                  {pluralize(adults, "adult")}
                  {children > 0 ? `, ${pluralize(children, "child", "children")}` : ""}
                </span>
              </div>
              <div className="flex justify-between items-baseline py-2 border-b border-[#FFFCF5]/12">
                <span className="text-[#D7CBBF]">Total Budget Cap</span>
                <span className="type-metric text-2xl text-[#D8B491]">
                  {formatINR(totalBudgetCap)}
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {interests.map((i) => (
                  <span
                    key={i}
                    className="inline-flex items-center rounded-full border border-[#D8B491]/35 bg-[#FFFCF5]/10 px-2.5 py-0.5 text-[11px] font-medium text-[#FFFCF5]"
                  >
                    {i}
                  </span>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>
      </form>

      {error && <StatusNotice type="error" message={error} />}
      {toast && <StatusNotice type="success" message={toast} />}

      {/* MODULE 1 + 2 + 3: Unified Discovery, Recommendations & Train-vs-Flight Comparison */}
      {discoveryResult && (
        <div className="space-y-8 pt-6 border-t border-[#E6DDCF]">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <SectionLabel>Multi-Modal Intelligence</SectionLabel>
              <h2 className="font-editorial text-3xl text-[#30251F] mt-1">
                Personalized Journey Recommendations
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              {discoveryResult.bus_meta?.included !== false && (discoveryResult.buses?.length || 0) > 0 && (
                <Badge variant={discoveryResult.bus_meta?.is_live ? "olive" : "amber"}>
                  Bus: {formatProviderSourceLabel(discoveryResult.bus_meta?.data_source, "Published Corridor")}
                </Badge>
              )}
              {discoveryResult.rail_meta?.included !== false && (
                <Badge variant={discoveryResult.rail_meta?.is_live ? "olive" : "amber"}>
                  Rail: {formatProviderSourceLabel(discoveryResult.rail_meta?.data_source, "Published Schedule")}
                </Badge>
              )}
              {discoveryResult.flight_meta?.included !== false && (
                <Badge variant={discoveryResult.flight_meta?.is_live ? "olive" : "amber"}>
                  Flights: {formatProviderSourceLabel(discoveryResult.flight_meta?.data_source, "Published Schedule")}
                </Badge>
              )}
              {discoveryResult.last_updated && (
                <span className="text-[#75675A]">
                  Updated {new Date(discoveryResult.last_updated).toLocaleTimeString()}
                </span>
              )}
            </div>
          </div>

          {/* Hindsight Personalised Memory Recall & Before-vs-After Comparison */}
          {(discoveryResult.recalled_memories_count || discoveryResult.personalisation_comparison || discoveryResult.hindsight_error) && (
            <div className="rounded-2xl bg-[#FFFCF5] border border-[#D6DAC9] p-5 space-y-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Brain className="h-4 w-4 text-[#777A60]" />
                  <span className="font-medium text-sm text-[#30251F]">
                    {discoveryResult.recalled_memories_count
                      ? `Hindsight Personalisation Active (${discoveryResult.recalled_memories_count} recalled memory/memories)`
                      : "Hindsight Personalisation Status"}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={discoveryResult.hindsight_error ? "amber" : "olive"}>
                    {formatProviderSourceLabel(discoveryResult.hindsight_status, "Local Memory")}
                  </Badge>
                  {discoveryResult.personalisation_comparison?.ranking_changed && (
                    <Badge variant="espresso">Ranking Personalised</Badge>
                  )}
                </div>
              </div>
              {discoveryResult.hindsight_error && (
                <p className="text-[#8D613A]">
                  Hindsight Cloud error: {discoveryResult.hindsight_error} — using local saved profile &amp; fallback memories.
                </p>
              )}
              {discoveryResult.personalisation_comparison?.explanation && (
                <p className="text-[#30251F] leading-relaxed">
                  {discoveryResult.personalisation_comparison.explanation}
                </p>
              )}
              {discoveryResult.recalled_memories && discoveryResult.recalled_memories.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {discoveryResult.recalled_memories.slice(0, 3).map((mem, idx) => (
                    <span
                      key={idx}
                      className="px-2.5 py-1 rounded-full bg-[#EEF0E6] border border-[#D6DAC9] text-[#454E35] truncate max-w-md"
                    >
                      Recalled: {mem.content || mem.text}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* 3 Personalized Category Cards */}
          <div className="grid lg:grid-cols-3 gap-6">
            {(["budget", "best_overall", "comfort"] as const).map((catKey) => {
              const rec = discoveryResult.recommendations[catKey];
              if (!rec) return null;
              const opt = rec.option;
              const isSelected = selectedOption?.id === opt.id;
              return (
                <Card
                  key={catKey}
                  className={`flex flex-col ${
                    isSelected
                      ? "ring-2 ring-[#777A60] border-[#777A60]"
                      : catKey === "best_overall"
                      ? "ring-1 ring-[#A77B55] border-[#A77B55]"
                      : ""
                  }`}
                >
                  <CardHeader className="border-b border-[#E6DDCF]">
                    <div className="flex items-center justify-between gap-2">
                      <Badge variant="espresso" className="capitalize">
                        {opt.mode === "flight" ? (
                          <Plane className="h-3 w-3" />
                        ) : opt.mode === "bus" ? (
                          <Bus className="h-3 w-3" />
                        ) : (
                          <Train className="h-3 w-3" />
                        )}
                        {opt.mode}
                      </Badge>
                      <Badge variant={opt.is_live ? "olive" : "amber"}>
                        {opt.is_live ? "Live Provider" : "Scheduled"}
                      </Badge>
                    </div>
                    <h3 className="type-card-heading text-[#30251F] mt-2">
                      {rec.label}
                    </h3>
                    <p className="type-metric text-3xl text-[#30251F] mt-1">
                      {opt.total_fare !== null ? formatINR(opt.total_fare) : "Fare Unavailable"}
                    </p>
                    <p className="text-xs text-[#75675A] tabular-nums">
                      {rec.within_budget === true
                        ? "Within your travel budget"
                        : rec.within_budget === false
                        ? "Exceeds target budget cap"
                        : "Budget status unavailable"}{" "}
                      · Score {rec.total_score}/100
                    </p>
                  </CardHeader>

                  <CardContent className="p-6 flex-1 flex flex-col justify-between space-y-4 text-xs">
                    <div className="space-y-3">
                      <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75 tabular-nums space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <p className="font-medium text-sm text-[#30251F]">
                            {opt.carrier_name || opt.train_name || opt.airline_name}
                          </p>
                          {formatServiceCode(
                            opt.identifier || opt.train_number || opt.flight_number,
                            opt.mode
                          ) && (
                            <span className="text-[11px] font-medium text-[#75675A] shrink-0">
                              {formatServiceCode(
                                opt.identifier || opt.train_number || opt.flight_number,
                                opt.mode
                              )}
                            </span>
                          )}
                        </div>
                        <p className="text-[#30251F] font-medium">
                          {formatScheduleRange(opt.departure_time, opt.arrival_time)}
                        </p>
                        <p className="text-[#75675A]">
                          {opt.duration_label} ·{" "}
                          {formatStopsOrTransfers(
                            opt.transfers ?? opt.stops ?? 0,
                            opt.mode
                          )}
                        </p>
                        {opt.legs && opt.legs.length > 0 && (
                          <div className="pt-1.5 mt-1.5 border-t border-[#D5C5AA]/70 space-y-1 text-[11px] text-[#30251F]">
                            {opt.legs.map((lg, idx) => (
                              <p key={`rec-leg-${idx}`} className="leading-snug">
                                <span className="font-semibold text-[#A77B55]">
                                  Leg {lg.leg_number ?? idx + 1}:
                                </span>{" "}
                                {lg.mode === "road"
                                  ? lg.train_name
                                  : `${lg.train_number} ${lg.train_name}`}{" "}
                                <span className="text-[#75675A]">
                                  ({lg.from_code || lg.from_station} → {lg.to_code || lg.to_station})
                                </span>
                              </p>
                            ))}
                          </div>
                        )}
                        <p className="text-[#8D613A]">{opt.availability_status}</p>
                      </div>

                      <p className="text-[#30251F] leading-relaxed">{rec.explanation}</p>

                      <div className="grid grid-cols-2 gap-1.5 text-[11px] text-[#75675A] pt-1">
                        <span>Affordability: {rec.score_breakdown.affordability}</span>
                        <span>Duration: {rec.score_breakdown.duration}</span>
                        <span>Convenience: {rec.score_breakdown.convenience}</span>
                        <span>Preference: {rec.score_breakdown.preference_match}</span>
                      </div>
                    </div>

                    <div className="space-y-2 pt-2">
                      <Button
                        type="button"
                        variant={isSelected ? "primary" : "outline"}
                        className="w-full"
                        onClick={() => handleSelectJourneyOption(opt, catKey)}
                      >
                        <BookmarkCheck className="h-3.5 w-3.5" />
                        {isSelected ? "Selected for Trip" : `Select ${rec.label}`}
                      </Button>
                      {opt.is_bookable && opt.booking_url && (
                        <a
                          href={opt.booking_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center justify-center gap-1 w-full text-[11px] text-[#A77B55] hover:underline"
                        >
                          Book on Provider <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>

          {/* Unified Multi-Modal Comparison (Bus, Train, Flight based on included modes) */}
          {discoveryResult.comparison &&
            (() => {
              const cols: Array<{ key: "bus" | "train" | "flight"; title: string; side: ComparisonSide }> = [];
              if (discoveryResult.comparison.bus?.available || discoveryResult.bus_meta?.included) {
                cols.push({
                  key: "bus",
                  title: `Bus (${discoveryResult.comparison.bus?.carrier || "Unavailable"})`,
                  side: discoveryResult.comparison.bus || {
                    available: false,
                    carrier: "No option retrieved",
                    total_fare: "Unavailable",
                    duration: "Unavailable",
                    departure: "Unavailable",
                    arrival: "Unavailable",
                    transfers: "Unavailable",
                    availability: "Unavailable",
                    convenience_score: "Unavailable",
                    is_live: false,
                    is_bookable: false,
                  },
                });
              }
              if (discoveryResult.comparison.train?.available || discoveryResult.rail_meta?.included) {
                cols.push({
                  key: "train",
                  title: `Train (${discoveryResult.comparison.train.carrier})`,
                  side: discoveryResult.comparison.train,
                });
              }
              if (discoveryResult.comparison.flight?.available || discoveryResult.flight_meta?.included) {
                cols.push({
                  key: "flight",
                  title: `Flight (${discoveryResult.comparison.flight.carrier})`,
                  side: discoveryResult.comparison.flight,
                });
              }
              if (cols.length < 2) return null;

              const rows: Array<{ label: string; values: string[] }> = [
                { label: "Total Fare", values: cols.map((c) => c.side.total_fare) },
                { label: "Duration", values: cols.map((c) => c.side.duration) },
                { label: "Departure", values: cols.map((c) => formatTimeWithDay(c.side.departure)) },
                { label: "Arrival", values: cols.map((c) => formatTimeWithDay(c.side.arrival)) },
                {
                  label: "Transfers / Stops",
                  values: cols.map((c) => formatStopsOrTransfers(c.side.transfers, c.key)),
                },
                { label: "Availability", values: cols.map((c) => c.side.availability) },
                {
                  label: "Convenience",
                  values: cols.map((c) =>
                    c.side.convenience_score === "Unavailable"
                      ? "Unavailable"
                      : `${c.side.convenience_score}/100`
                  ),
                },
              ];

              return (
                <Card>
                  <CardHeader className="border-b border-[#D5C5AA]/75">
                    <SectionLabel>Side-by-Side Comparison</SectionLabel>
                    <h3 className="type-card-heading text-[#30251F] mt-1">
                      {cols.map((c) => (c.key === "bus" ? "Bus" : c.key === "train" ? "Train" : "Flight")).join(" vs ")} Unified Matrix
                    </h3>
                  </CardHeader>
                  <CardContent className="pt-5 overflow-x-auto tabular-nums">
                    <table className="w-full text-sm text-left">
                      <thead>
                        <tr className="border-b border-[#D5C5AA] text-xs text-[#75675A] bg-[#F1EBDD]/60">
                          <th className="py-2.5 pr-4 font-medium">Comparison</th>
                          {cols.map((c) => (
                            <th key={c.key} className="py-2.5 pr-4 font-medium">
                              {c.title}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="text-xs">
                        {rows.map((r) => (
                          <tr key={r.label} className="border-b border-[#E6DDCF]/60">
                            <td className="py-3 pr-4 font-medium text-[#30251F]">{r.label}</td>
                            {r.values.map((val, idx) => (
                              <td key={idx} className="py-3 pr-4 text-[#75675A]">
                                {val}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </CardContent>
                </Card>
              );
            })()}

          {/* Retrieved Rail, Flight & Bus Lists (rendered strictly per requested modes) */}
          <div className="grid lg:grid-cols-2 gap-6">
            {discoveryResult.rail_meta?.included !== false && (
            <Card>
              <CardHeader className="border-b border-[#E6DDCF]">
                <SectionLabel>Retrieved Rail Corridors ({discoveryResult.trains.length})</SectionLabel>
                {discoveryResult.rail_meta?.direct_rail_available === false &&
                  discoveryResult.rail_meta?.rail_connectivity_note && (
                    <p className="text-xs font-medium text-[#8D613A] mt-1.5">
                      {discoveryResult.rail_meta.rail_connectivity_note}
                    </p>
                  )}
                <p className="text-xs text-[#75675A] mt-1">
                  {discoveryResult.rail_meta?.notice}
                </p>
              </CardHeader>
              <CardContent className="pt-5 space-y-3 text-xs">
                {discoveryResult.trains.length === 0 ? (
                  <p className="text-[#75675A]">No trains matched your criteria.</p>
                ) : (
                  discoveryResult.trains.map((t) => (
                    <div
                      key={t.id}
                      className="p-4 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0 space-y-0.5">
                        <p className="font-medium text-sm text-[#30251F] truncate">
                          {t.train_name || t.carrier_name}
                        </p>
                        <p className="text-[#30251F] font-medium">
                          {formatScheduleRange(t.departure_time, t.arrival_time)}
                        </p>
                        <p className="text-[#75675A]">
                          {formatServiceCode(t.train_number || t.identifier, "train")} ·{" "}
                          {t.duration_label} · {formatStopsOrTransfers(t.transfers ?? 0, "train")}
                        </p>
                        {t.legs && t.legs.length > 0 && (
                          <div className="pt-1 space-y-0.5 text-[11px] text-[#75675A]">
                            {t.legs.map((lg, idx) => (
                              <p key={`${t.id}-l-${idx}`}>
                                Leg {lg.leg_number ?? idx + 1}: {lg.train_number} {lg.train_name} (
                                {lg.from_code || lg.from_station} → {lg.to_code || lg.to_station})
                              </p>
                            ))}
                          </div>
                        )}
                        <p className="text-[#8D613A]">{t.availability_status}</p>
                      </div>
                      <div className="text-right shrink-0 space-y-1 tabular-nums">
                        <p className="type-metric text-lg text-[#30251F]">
                          {t.total_fare !== null ? formatINR(t.total_fare) : "Unavailable"}
                        </p>
                        <Button
                          type="button"
                          size="sm"
                          variant={selectedOption?.id === t.id ? "primary" : "outline"}
                          onClick={() => handleSelectJourneyOption(t, "custom")}
                        >
                          {selectedOption?.id === t.id ? "Selected" : "Select"}
                        </Button>
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
            )}

            {discoveryResult.flight_meta?.included !== false && (
            <Card>
              <CardHeader className="border-b border-[#E6DDCF]">
                <SectionLabel>Retrieved Flights ({discoveryResult.flights.length})</SectionLabel>
                <p className="text-xs text-[#75675A] mt-1">
                  {discoveryResult.flight_meta?.notice}
                </p>
              </CardHeader>
              <CardContent className="pt-5 space-y-3 text-xs">
                {discoveryResult.flights.length === 0 ? (
                  <p className="text-[#75675A]">No flights matched your criteria.</p>
                ) : (
                  discoveryResult.flights.map((f) => (
                    <div
                      key={f.id}
                      className="p-4 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0 space-y-0.5">
                        <div className="flex items-center gap-2">
                          {f.airline_logo && (
                            <img src={f.airline_logo} alt={f.airline_name || ""} className="h-4 w-4 rounded-xs object-contain" />
                          )}
                          <p className="font-medium text-sm text-[#30251F] truncate">
                            {f.airline_name || f.carrier_name} ({f.flight_number || f.identifier})
                          </p>
                        </div>
                        <p className="text-[#75675A]">
                          {f.departure_airport || f.origin_name}{" "}
                          {formatTimeWithDay(f.departure_time)} →{" "}
                          {f.arrival_airport || f.destination_name}{" "}
                          {formatTimeWithDay(f.arrival_time)}
                        </p>
                        <p className="text-[#75675A] flex items-center gap-2">
                          <span className="inline-flex items-center gap-1">
                            <Clock className="h-3 w-3" /> {f.duration_label}
                          </span>
                          <span>
                            {formatStopsOrTransfers(f.stops ?? 0, "flight")}
                            {f.layover_duration ? ` · ${f.layover_duration}` : ""}
                          </span>
                        </p>
                        {f.baggage_details && (
                          <p className="text-[11px] text-[#75675A]">{f.baggage_details}</p>
                        )}
                        <p className="text-[#8D613A]">{f.availability_status}</p>
                      </div>
                      <div className="text-right shrink-0 space-y-1 tabular-nums">
                        <p className="type-metric text-lg text-[#30251F]">
                          {f.total_fare !== null ? formatINR(f.total_fare) : "Unavailable"}
                        </p>
                        <Button
                          type="button"
                          size="sm"
                          variant={selectedOption?.id === f.id ? "primary" : "outline"}
                          onClick={() => handleSelectJourneyOption(f, "custom")}
                        >
                          {selectedOption?.id === f.id ? "Selected" : "Select"}
                        </Button>
                        {f.is_bookable && f.booking_url && (
                          <a
                            href={f.booking_url}
                            target="_blank"
                            rel="noreferrer"
                            className="block text-[11px] text-[#A77B55] hover:underline"
                          >
                            Book ↗
                          </a>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
            )}

            {discoveryResult.bus_meta?.included !== false && (discoveryResult.buses || []).length >= 0 && (
              <Card className={discoveryResult.rail_meta?.included === false && discoveryResult.flight_meta?.included === false ? "lg:col-span-2" : "lg:col-span-2"}>
                <CardHeader className="border-b border-[#E6DDCF]">
                  <SectionLabel>
                    Retrieved Intercity Bus Coaches ({(discoveryResult.buses || []).length})
                  </SectionLabel>
                  {discoveryResult.bus_meta?.connectivity_note && (
                    <p className="text-xs font-medium text-[#8D613A] mt-1.5">
                      {discoveryResult.bus_meta.connectivity_note}
                    </p>
                  )}
                  <p className="text-xs text-[#75675A] mt-1">
                    {discoveryResult.bus_meta?.notice}
                  </p>
                </CardHeader>
                <CardContent className="pt-5 space-y-3 text-xs">
                  {(discoveryResult.buses || []).length === 0 ? (
                    <p className="text-[#75675A]">No bus coaches matched your coach type or budget filter.</p>
                  ) : (
                    <div className="grid md:grid-cols-2 gap-3.5">
                      {(discoveryResult.buses || []).map((b) => (
                        <div
                          key={b.id}
                          className="p-4 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] flex items-start justify-between gap-3"
                        >
                          <div className="min-w-0 space-y-1">
                            <p className="font-medium text-sm text-[#30251F] flex items-center gap-1.5">
                              <Bus className="h-3.5 w-3.5 text-[#A77B55] shrink-0" />
                              <span className="truncate">{b.operator_name || b.carrier_name}</span>
                            </p>
                            <p className="text-[#30251F] font-medium tabular-nums">
                              {formatScheduleRange(b.departure_time, b.arrival_time)}
                            </p>
                            <p className="text-[#75675A]">
                              {b.bus_type || b.selected_class} · {b.duration_label} ·{" "}
                              {formatStopsOrTransfers(b.transfers ?? 0, "bus")}
                            </p>
                            <p className="text-[11px] text-[#5D534A]">
                              Boarding: {b.origin_name} → Drop: {b.destination_name}
                            </p>
                            {b.via && (
                              <p className="text-[11px] text-[#75675A]">
                                Corridor: {b.via}
                                {b.layover_duration ? ` (${b.layover_duration})` : ""}
                              </p>
                            )}
                            {b.rest_stop && (
                              <p className="text-[11px] text-[#75675A]">Halt: {b.rest_stop}</p>
                            )}
                            {b.amenities && b.amenities.length > 0 && (
                              <div className="flex flex-wrap gap-1 pt-1">
                                {b.amenities.slice(0, 4).map((am) => (
                                  <span
                                    key={am}
                                    className="px-2 py-0.5 rounded-full bg-[#FFFCF5] border border-[#E6DDCF] text-[10px] text-[#5D534A]"
                                  >
                                    {am}
                                  </span>
                                ))}
                              </div>
                            )}
                            <p className="text-[#8D613A] pt-0.5">{b.availability_status}</p>
                          </div>
                          <div className="text-right shrink-0 space-y-1 tabular-nums">
                            <p className="type-metric text-lg text-[#30251F]">
                              {b.total_fare !== null ? formatINR(b.total_fare) : "Unavailable"}
                            </p>
                            <Button
                              type="button"
                              size="sm"
                              variant={selectedOption?.id === b.id ? "primary" : "outline"}
                              onClick={() => handleSelectJourneyOption(b, "custom")}
                            >
                              {selectedOption?.id === b.id ? "Selected" : "Select"}
                            </Button>
                            {b.is_bookable && b.booking_url && (
                              <a
                                href={b.booking_url}
                                target="_blank"
                                rel="noreferrer"
                                className="block text-[11px] text-[#A77B55] hover:underline"
                              >
                                Book ↗
                              </a>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            )}
          </div>

          {/* MODULE 4: Accommodation Discovery & 3 Stay Categories */}
          <Card>
            <CardHeader className="border-b border-[#E6DDCF] flex flex-wrap items-center justify-between gap-3">
              <div>
                <SectionLabel>Accommodation Discovery</SectionLabel>
                <h3 className="font-editorial text-2xl text-[#30251F] mt-1 flex items-center gap-2">
                  <Hotel className="h-4 w-4 text-[#A77B55]" />
                  Recommended Stays in {destination}
                </h3>
                {accomResult && (
                  <p className="text-xs text-[#75675A] mt-0.5">
                    {accomResult.check_in} → {accomResult.check_out} (
                    {pluralize(accomResult.nights, "night")}, {pluralize(accomResult.guests, "guest")},{" "}
                    {pluralize(accomResult.rooms, "room")}) · {accomResult.notice}
                  </p>
                )}
              </div>
              {accomResult && (
                <Badge variant={accomResult.is_live ? "olive" : "amber"}>
                  {accomResult.is_live ? "Live Hotel Provider" : "Estimated Rates"}
                </Badge>
              )}
            </CardHeader>
            <CardContent className="pt-5 space-y-5 text-xs">
              <div className="grid sm:grid-cols-5 gap-2.5 items-end">
                <div>
                  <label className="block text-[#75675A] mb-1">Rooms</label>
                  <Input
                    type="number"
                    min={1}
                    max={8}
                    value={roomsInput}
                    onChange={(e) => setRoomsInput(e.target.value)}
                    onBlur={() => setRoomsInput(String(roomsCount))}
                  />
                </div>
                <div>
                  <label className="block text-[#75675A] mb-1">Max Budget / Night (₹)</label>
                  <Input
                    type="number"
                    min={500}
                    step={500}
                    placeholder="Optional cap"
                    value={maxStayNightly}
                    onChange={(e) => setMaxStayNightly(e.target.value)}
                  />
                </div>
                <div>
                  <label className="block text-[#75675A] mb-1">Property Type</label>
                  <Select
                    value={stayTypeFilter}
                    onChange={(e) => setStayTypeFilter(e.target.value)}
                  >
                    <option value="any">Any Stay Type</option>
                    <option value="hostel">Hostel / Homestay</option>
                    <option value="boutique">Boutique Hotel</option>
                    <option value="resort">Resort / Heritage</option>
                  </Select>
                </div>
                <div>
                  <label className="block text-[#75675A] mb-1">Preferred Amenities</label>
                  <Input
                    placeholder="e.g. Breakfast, Wi-Fi"
                    value={stayAmenitiesFilter}
                    onChange={(e) => setStayAmenitiesFilter(e.target.value)}
                  />
                </div>
                <Button type="button" variant="outline" onClick={handleDiscoverAccommodations}>
                  Filter Stays
                </Button>
              </div>

              {accomResult && (
                <div className="grid lg:grid-cols-3 gap-4">
                  {(
                    [
                      ["budget_stay", "Budget Stay"],
                      ["best_overall_stay", "Best Overall Stay"],
                      ["comfort_stay", "Comfort Stay"],
                    ] as const
                  ).map(([k, title]) => {
                    const st = accomResult.categories[k];
                    if (!st) return null;
                    const chosen = selectedStay?.name === st.name;
                    return (
                      <div
                        key={k}
                        className={`p-4 rounded-2xl border flex flex-col justify-between space-y-3 ${
                          chosen
                            ? "bg-[#EEF0E6]/80 border-[#777A60] ring-1 ring-[#777A60]"
                            : "bg-[#F8F4EA] border-[#E6DDCF]"
                        }`}
                      >
                        <div className="space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <Badge variant="espresso">{title}</Badge>
                            <Badge variant={st.is_live ? "olive" : "amber"}>
                              {st.is_live ? "Live" : "Estimate"}
                            </Badge>
                          </div>
                          <h4 className="font-editorial text-xl text-[#30251F] pt-1">{st.name}</h4>
                          <p className="text-[#75675A]">
                            {st.location} · ★ {st.rating} ({st.review_count} reviews)
                          </p>
                          <p className="type-metric text-2xl text-[#30251F]">
                            {formatINR(st.price_per_night)}
                            <span className="text-xs font-sans text-[#75675A]">/night</span>
                          </p>
                          <p className="text-[#75675A]">
                            Est. room ({st.nights}N × {st.rooms}R):{" "}
                            <strong className="text-[#30251F]">
                              {formatINR(st.total_estimated_stay_cost)}
                            </strong>{" "}
                            · {st.distance_from_attractions_km} km from attractions
                          </p>
                          {st.effective_accommodation_cost !== undefined && (
                            <p className="text-[11px] font-semibold text-[#5B6647] tabular-nums">
                              Effective Stay Cost: {formatINR(st.effective_accommodation_cost)} (
                              {st.additional_local_transport_cost && st.additional_local_transport_cost > 0
                                ? `includes +${formatINR(st.additional_local_transport_cost)} est. daily rides`
                                : "central walkable — ₹0 local cab surcharge"}
                              )
                            </p>
                          )}
                          <div className="flex flex-wrap gap-1 pt-1">
                            {st.amenities.slice(0, 4).map((am) => (
                              <span
                                key={am}
                                className="px-2 py-0.5 rounded-full bg-[#FFFCF5] border border-[#E6DDCF] text-[10px] text-[#30251F]"
                              >
                                {am}
                              </span>
                            ))}
                          </div>
                          <p className="text-[11px] text-[#8D613A]">{st.cancellation_policy}</p>
                        </div>
                        <div className="space-y-1.5">
                          <Button
                            type="button"
                            size="sm"
                            variant={chosen ? "primary" : "outline"}
                            className="w-full"
                            onClick={() => {
                              setSelectedStay(st);
                              setToast(`Selected stay "${st.name}" for itinerary composition.`);
                            }}
                          >
                            {chosen ? "Selected Stay" : `Choose ${title}`}
                          </Button>
                          {st.booking_url && (
                            <a
                              href={st.booking_url}
                              target="_blank"
                              rel="noreferrer"
                              className="block text-center text-[11px] text-[#A77B55] hover:underline"
                            >
                              Booking Link ↗
                            </a>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>

          {placePreview && placePreview.attractions.length > 0 && (
            <Card>
              <CardHeader className="border-b border-[#E6DDCF]">
                <SectionLabel>Researched Place Suggestions</SectionLabel>
                <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                  Top Verified Places &amp; Dining in {destination}
                </h3>
              </CardHeader>
              <CardContent className="pt-5 space-y-4 text-xs">
                <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
                  {placePreview.attractions.map((pl) => (
                    <div
                      key={pl.name}
                      className="p-3.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[#30251F] truncate">{pl.name}</span>
                        <Badge variant="default" className="text-[10px] capitalize shrink-0">
                          {pl.category.replace("_", " ")}
                        </Badge>
                      </div>
                      {pl.description && (
                        <p className="text-[#75675A] line-clamp-2">{pl.description}</p>
                      )}
                    </div>
                  ))}
                </div>
                {placePreview.restaurants.length > 0 && (
                  <div className="flex flex-wrap gap-2 pt-2 border-t border-[#E6DDCF]">
                    <span className="text-[#75675A] font-medium">Recommended Dining:</span>
                    {placePreview.restaurants.map((r) => (
                      <Badge key={r.name} variant="bronze" className="text-[10px]">
                        {r.name} {r.cuisine ? `(${r.cuisine})` : ""}
                      </Badge>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          )}

          {tripMode === "single" && (
            <NearbySpotsCostExplorer
              origin={origin}
              destination={destination}
              travellersCount={totalTravellers}
              days={singleDays > 0 ? singleDays : 3}
              accommodationPreference={stayPref}
              interests={interests}
              baseTransportCost={
                selectedOption?.total_fare ??
                discoveryResult.recommendations?.best_overall?.option?.total_fare ??
                null
              }
              baseTripCost={
                selectedOption?.total_fare || selectedStay?.total_estimated_stay_cost
                  ? (selectedOption?.total_fare ||
                      discoveryResult.recommendations?.best_overall?.option?.total_fare ||
                      0) + (selectedStay?.total_estimated_stay_cost || 0)
                  : null
              }
              budgetCap={totalBudgetCap}
              selectedSpots={includedSpots}
              onToggleSpot={toggleIncludedSpot}
              onAddHubToCircuit={handleAddHubFromExplorer}
              baselineLabel={
                selectedOption
                  ? "Selected Transport + Stay"
                  : "Best Overall Corridor Baseline"
              }
            />
          )}
        </div>
      )}

      {/* Generated 3-Tier Plans */}
      {generatedTrip && (
        <div className="space-y-6 pt-6 border-t border-[#E6DDCF]">
          <Card className="bg-[#EEF0E6]/60 border-[#D6DAC9]">
            <CardContent className="p-6 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Brain className="h-4 w-4 text-[#5B6647]" />
                  <h3 className="font-editorial text-xl text-[#30251F]">
                    Orchestrator & Hindsight Calibration
                  </h3>
                </div>
                <Badge variant="olive">
                  {generatedTrip.memory_influence.length > 0
                    ? `Adapted via ${generatedTrip.memory_influence.length} Hindsight Memories (${generatedTrip.hindsight_mode})`
                    : `Baseline Plan (${generatedTrip.hindsight_mode})`}
                </Badge>
              </div>
              <p className="text-sm text-[#30251F]/85 leading-relaxed">
                {generatedTrip.reasoning_summary}
              </p>
            </CardContent>
          </Card>

          <div className="grid lg:grid-cols-3 gap-6">
            {(["budget", "balanced", "comfort"] as const).map((tierKey) => {
              const v = generatedTrip.plan_variants[tierKey];
              if (!v) return null;
              return (
                <Card
                  key={tierKey}
                  className={`flex flex-col ${
                    tierKey === "balanced" ? "ring-2 ring-[#A77B55] border-[#A77B55]" : ""
                  }`}
                >
                  <CardHeader className="border-b border-[#E6DDCF]">
                    <div className="flex items-center justify-between">
                      <h3 className="font-editorial text-2xl text-[#30251F]">{v.label}</h3>
                      <Badge variant={v.reality_check.overall_score >= 80 ? "olive" : "amber"}>
                        <ShieldCheck className="h-3 w-3" /> {v.reality_check.overall_score}%
                      </Badge>
                    </div>
                    <p className="type-metric text-3xl text-[#30251F] mt-2">
                      {formatINR(v.budget_breakdown.total_estimated)}
                    </p>
                    <p className="text-xs text-[#75675A]">
                      {formatINR(v.budget_breakdown.per_person_estimated)}/person ·{" "}
                      {v.budget_breakdown.within_budget ? (
                        <span className="text-[#5B6647] font-medium">Within budget</span>
                      ) : (
                        <span className="text-[#8F4133] font-medium">Exceeds cap</span>
                      )}
                    </p>
                  </CardHeader>

                  <CardContent className="p-6 flex-1 flex flex-col justify-between space-y-5">
                    <div className="space-y-3 text-xs">
                      <div className="p-3 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF]">
                        <p className="font-medium text-[#30251F] flex items-center gap-1.5">
                          {v.recommended_transport?.airline_name ? (
                            <Plane className="h-3.5 w-3.5 text-[#A77B55]" />
                          ) : v.recommended_transport?.mode === "bus" ? (
                            <Bus className="h-3.5 w-3.5 text-[#A77B55]" />
                          ) : (
                            <Train className="h-3.5 w-3.5 text-[#A77B55]" />
                          )}
                          {v.recommended_transport?.train_name ||
                            v.recommended_transport?.airline_name ||
                            v.recommended_transport?.carrier_name}
                        </p>
                        <p className="text-[#75675A] mt-0.5">
                          {formatStopsOrTransfers(
                            v.recommended_transport?.transfers ?? 0,
                            v.recommended_transport?.mode ||
                              (v.recommended_transport?.airline_name ? "flight" : "train")
                          )}{" "}
                          · Transport {formatINR(v.budget_breakdown.categories?.transportation)}
                        </p>
                      </div>

                      <div className="p-3 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF]">
                        <p className="font-medium text-[#30251F] flex items-center gap-1.5">
                          <Hotel className="h-3.5 w-3.5 text-[#A77B55]" />
                          {v.recommended_accommodation?.name}
                        </p>
                        <p className="text-[#75675A] mt-0.5">
                          {v.recommended_accommodation?.distance_to_attractions_km} km from attractions ·{" "}
                          Stay {formatINR(v.budget_breakdown.categories?.accommodation)}
                        </p>
                      </div>

                      <div className="space-y-1.5 pt-1">
                        {v.budget_breakdown?.per_destination_costs &&
                          Array.isArray(v.budget_breakdown.per_destination_costs) &&
                          v.budget_breakdown.per_destination_costs.length > 0 && (
                            <div className="pb-2 mb-2 border-b border-[#E6DDCF] space-y-1">
                              <p className="text-[11px] uppercase tracking-[0.14em] text-[#75675A]">
                                Per-Destination Breakdown
                              </p>
                              <div className="grid grid-cols-1 gap-1">
                                {(v.budget_breakdown.per_destination_costs as Array<{
                                  destination: string;
                                  days: number;
                                  total: number;
                                }>).map((dc, dIdx) => (
                                  <div
                                    key={`${dc.destination}-${dIdx}`}
                                    className="flex items-center justify-between text-[11px] tabular-nums"
                                  >
                                    <span className="text-[#30251F] font-medium">
                                      {dc.destination} ({dc.days}D)
                                    </span>
                                    <span className="text-[#75675A]">{formatINR(dc.total)}</span>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}
                        <p className="text-[11px] uppercase tracking-[0.14em] text-[#75675A]">
                          Itinerary Highlights
                        </p>
                        {v.itinerary_items.slice(0, 4).map((item, idx) => (
                          <p key={idx} className="text-[#30251F] truncate tabular-nums">
                            <span className="font-medium text-[#A77B55] mr-1.5">
                              Day {item.day_number} · {formatTimeWithDay(item.start_time)}
                            </span>
                            {item.title}
                          </p>
                        ))}
                      </div>
                    </div>

                    <Button
                      variant={tierKey === "balanced" ? "primary" : "outline"}
                      className="w-full"
                      disabled={selectingTier !== null}
                      onClick={() => handleChooseTier(tierKey)}
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      {selectingTier === tierKey
                        ? "Activating Plan..."
                        : `Select ${v.label}`}
                    </Button>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </div>
      )}
        </>
      )}
    </div>
  );
}

export default function PlannerPage() {
  return (
    <AppShell
      title="AI Trip Planner"
      subtitle="Discover trains & flights, compare personalized recommendations, and save persistent trips"
      requireAuth
    >
      <Suspense fallback={<div className="p-8 text-sm text-[#75675A]">Loading planner...</div>}>
        <PlannerContent />
      </Suspense>
    </AppShell>
  );
}
