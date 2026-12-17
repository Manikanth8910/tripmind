"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Brain,
  Bus,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Compass,
  FlaskConical,
  Hotel,
  Info,
  MapPin,
  Pencil,
  Plane,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Star,
  Train,
  Trash2,
  X,
  ArrowUp,
  ArrowDown,
  ArrowLeftRight,
  ExternalLink,
} from "lucide-react";
import {
  CheckCircle2 as CheckCircleIcon,
  Ban as BanIcon,
  RotateCcw as ResetIcon,
  Wand2 as CopilotIcon,
  Download as DownloadIcon,
  Printer as PrinterIcon,
  PhoneCall as HelplineIcon,
  WifiOff as OfflineIcon,
  Calendar as CalendarIcon,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  MapPinPoint,
  MultiRouteSegment,
  TravelMapCanvas,
} from "@/components/TravelMapCanvas";
import { TripStopPlan, TripStopsManager } from "@/components/TripStopsManager";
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
  Textarea,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { getDestinationImage } from "@/lib/imagery";
import {
  formatCategoryLabel,
  formatDurationMinutes,
  formatINR,
  formatOpeningHours,
  formatServiceCode,
  formatStopsOrTransfers,
  formatTimeWindow,
  humanizeScheduleText,
  humanizeTransportSuggestion,
  parseClockTime,
  pluralize,
} from "@/lib/utils";

interface ItineraryItem {
  id: number;
  day_number: number;
  order_index: number;
  destination_name?: string;
  title: string;
  category: string;
  location_name: string;
  latitude?: number;
  longitude?: number;
  start_time: string;
  end_time: string;
  opening_hours: string;
  duration_mins?: number;
  distance_from_prev_km: number;
  travel_duration_mins: number;
  transport_suggestion?: string;
  estimated_cost: number;
  info_url?: string | null;
  notes: string;
  status: string;
  source_meta?: {
    source_name?: string;
    source_url?: string | null;
    retrieved_at?: string | null;
    verification_status?: string;
    confidence_level?: string;
    rating?: number | null;
    review_count?: number | null;
    importance_tier?: string;
  };
}

interface ResearchedAttraction {
  id?: string;
  name: string;
  category?: string;
  importance_tier?: string;
  lat?: number | null;
  lon?: number | null;
  distance_from_center_km?: number | null;
  geographic_zone?: string;
  duration_mins?: number;
  cost_inr?: number;
  opening_hours?: string | null;
  rating?: number | null;
  review_count?: number | null;
  popularity_score?: number;
  quality_confidence_score?: number;
  personal_suitability_score?: number;
  composite_rank_score?: number;
  recommendation_explanation?: string;
  description?: string;
  source_name?: string;
  source_url?: string | null;
  source_evidence?: Array<{
    source_name: string;
    source_url?: string | null;
    retrieved_at?: string;
    verification_status?: string;
  }>;
  retrieved_at?: string;
  verification_status?: string;
  confidence_level?: string;
  review_summary?: string;
  reviews_analysed?: boolean;
  included_in_itinerary?: boolean;
  scheduled_day?: number;
  exclusion_code?: string;
  exclusion_reason?: string;
  suggested_day?: number;
}

interface TripDetail {
  id: number;
  title: string;
  origin: string;
  destination: string;
  start_date: string;
  end_date: string;
  days: number;
  travellers_count: number;
  total_budget: number;
  selected_tier: "budget" | "balanced" | "comfort";
  reasoning_summary: string;
  recommended_transport: {
    mode?: string;
    train_name?: string;
    train_number?: string;
    airline_name?: string;
    flight_number?: string;
    origin_station?: string;
    origin_code?: string;
    departure_airport?: string;
    destination_station?: string;
    destination_code?: string;
    arrival_airport?: string;
    departure_time?: string;
    arrival_time?: string;
    duration_label?: string;
    transfers?: number;
    stops?: number;
    selected_class?: string;
    cabin_class?: string;
    total_fare?: number | null;
    availability_status?: string;
    is_live?: boolean;
    is_bookable?: boolean;
    booking_url?: string | null;
    data_source?: string;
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
  };
  selected_journey_snapshot?: {
    mode?: string;
    carrier_name?: string;
    identifier?: string;
    origin_station?: string;
    origin_code?: string;
    departure_airport?: string;
    destination_station?: string;
    destination_code?: string;
    arrival_airport?: string;
    departure_time?: string;
    arrival_time?: string;
    duration_label?: string;
    transfers?: number;
    stops?: number;
    selected_class?: string;
    cabin_class?: string;
    total_fare?: number | null;
    availability_status?: string;
    is_live?: boolean;
    is_bookable?: boolean;
    booking_url?: string | null;
    data_source?: string;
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
  };
  recommended_accommodation: {
    name?: string;
    price_per_night?: number;
    distance_to_attractions_km?: number;
    total_stay_cost?: number;
    lat?: number;
    lon?: number;
  };
  budget_breakdown: {
    total_estimated?: number;
    per_person_estimated?: number;
    daily_average_spend?: number;
    intercity_transport_total?: number;
    remaining_budget?: number;
    categories?: Record<string, number>;
    per_destination_costs?: Array<{
      stop_index: number;
      destination: string;
      days: number;
      accommodation: number;
      food: number;
      local_transport: number;
      activities: number;
      total: number;
    }>;
    local_transport_note?: string;
  };
  is_multi_destination?: boolean;
  return_to_origin?: boolean;
  stops_plan?: TripStopPlan[];
  route_segments?: MultiRouteSegment[];
  route_summary?: {
    total_distance_km?: number;
    total_travel_hours?: number;
    suggested_optimized_order?: string[];
    optimization_saves_km?: number;
    is_already_optimal?: boolean;
    intercity_transport_total?: number;
    per_destination_costs?: Array<{
      stop_index: number;
      destination: string;
      days: number;
      total: number;
    }>;
  };
  reality_check: {
    overall_score: number;
    budget_feasibility: { score: number; feasible: boolean };
    time_feasibility: { score: number; feasible: boolean };
    geographical_feasibility: { score: number; feasible: boolean };
    warnings: Array<{ type: string; severity: string; day: number | null; message: string }>;
    suggested_corrections: string[];
  };
  memory_influence: Array<{ dimension: string; change: string; memory_source: string }>;
  destination_research?: {
    destination_name?: string;
    state?: string;
    country?: string;
    overview?: string;
    nearest_railway_station?: string;
    best_time_to_visit?: string;
    retrieved_at?: string;
    cache_hit?: boolean;
    provider_status?: Array<{
      provider: string;
      status: string;
      candidates_found?: number;
      note?: string;
    }>;
    nearby_circuits?: string[];
    local_transportation?: string[];
  };
  coverage_report?: {
    total_verified_discovered?: number;
    must_visit_identified?: number;
    must_visit_included?: number;
    optional_experiences_included?: number;
    excluded_count?: number;
    unverified_rejected_count?: number;
    important_places_considered?: {
      included: ResearchedAttraction[];
      excluded: ResearchedAttraction[];
    };
    destination_highlights?: ResearchedAttraction[];
    other_worth_considering?: ResearchedAttraction[];
    unverified_rejected?: Array<{
      name: string;
      category?: string;
      reason: string;
      verification_status?: string;
    }>;
    why_these_places?: {
      summary?: string;
      factors?: string[];
      providers_used?: string[];
      live_reviews_available?: boolean;
      hindsight_applied?: boolean;
    };
  };
  itinerary_items: ItineraryItem[];
  booked_tickets?: Array<{
    id: number;
    mode: string;
    carrier_name: string;
    service_number: string;
    booking_ref: string;
    travel_date: string;
    scheduled_departure: string;
    scheduled_arrival: string;
    seat_or_class: string;
    ticket_cost: number;
    booking_status: string;
    delay_minutes: number;
    delay_reason: string;
    disruption_id: number | null;
  }>;
}

export default function TripDetailsPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const tripId = params.id;

  const [trip, setTrip] = useState<TripDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  // Day accordion state & map day filter
  const [collapsedDays, setCollapsedDays] = useState<Record<number, boolean>>({});
  const [mapDayFilter, setMapDayFilter] = useState<string>("all");

  // Inline Edit Itinerary Item state
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editStart, setEditStart] = useState("");
  const [editEnd, setEditEnd] = useState("");
  const [editCost, setEditCost] = useState(0);

  // Add / Research Discovery Controls
  const [coverageTab, setCoverageTab] = useState<"excluded" | "included" | "unverified">("excluded");
  const [addTargetDayByPlace, setAddTargetDayByPlace] = useState<Record<string, number>>({});
  const [refreshingResearch, setRefreshingResearch] = useState(false);

  // Item check-off, AI Co-Pilot, Proactive Fix, Offline & Pocket Pass state
  const [updatingItemId, setUpdatingItemId] = useState<number | null>(null);
  const [copilotPrompt, setCopilotPrompt] = useState("");
  const [copilotBusy, setCopilotBusy] = useState(false);
  const [copilotLastSummary, setCopilotLastSummary] = useState<string | null>(null);
  const [applyingAlertId, setApplyingAlertId] = useState<string | null>(null);
  const [isOfflineCached, setIsOfflineCached] = useState(false);
  const [offlineSavedAt, setOfflineSavedAt] = useState<string | null>(null);
  const [showPocketPass, setShowPocketPass] = useState(false);
  const [prepChecks, setPrepChecks] = useState<Record<string, boolean>>({});

  useEffect(() => {
    try {
      const saved = localStorage.getItem(`tripmind_checklist_${tripId}`);
      if (saved) setPrepChecks(JSON.parse(saved) as Record<string, boolean>);
    } catch {
      // Ignore invalid local checklist JSON
    }
  }, [tripId]);

  const togglePrepCheck = (key: string) => {
    setPrepChecks((prev) => {
      const next = { ...prev, [key]: !prev[key] };
      try {
        localStorage.setItem(`tripmind_checklist_${tripId}`, JSON.stringify(next));
      } catch {
        // Ignore storage write failure
      }
      return next;
    });
  };

  // Add itinerary item state
  const [newDay, setNewDay] = useState(2);
  const [newTitle, setNewTitle] = useState("");
  const [newStart, setNewStart] = useState("16:00");
  const [newEnd, setNewEnd] = useState("17:30");
  const [newCost, setNewCost] = useState(200);
  const [newOpening, setNewOpening] = useState("08:00-18:00");

  // What-If Simulator state
  const [simBudgetDelta, setSimBudgetDelta] = useState(3000);
  const [simExtraDays, setSimExtraDays] = useState(0);
  const [simTransport, setSimTransport] = useState("");
  const [simCloserHotel, setSimCloserHotel] = useState(false);
  const [simResult, setSimResult] = useState<{
    original: { total_estimated: number; days: number; total_budget: number; remaining_budget: number };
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

  // Feedback state
  const [fbRating, setFbRating] = useState(5);
  const [fbLiked, setFbLiked] = useState("Nature reserves, Hotels close to attractions");
  const [fbDisliked, setFbDisliked] = useState("Long rail transfers");
  const [fbNotes, setFbNotes] = useState("");
  const [fbTransportOk, setFbTransportOk] = useState(true);
  const [fbDurationOk, setFbDurationOk] = useState(true);
  const [fbFareOk, setFbFareOk] = useState(true);
  const [fbStayOk, setFbStayOk] = useState(true);
  const [fbMatchedOk, setFbMatchedOk] = useState(true);
  const [fbAgainOk, setFbAgainOk] = useState(true);

  const [proactiveAlerts, setProactiveAlerts] = useState<
    Array<{
      id: string;
      disruption_type: string;
      severity: string;
      affected_day: number;
      title: string;
      description: string;
      recommendation: string;
      is_live: boolean;
    }>
  >([]);
  const [outcomeComp, setOutcomeComp] = useState<{
    planned_total: number;
    actual_logged_total: number;
    rows: Array<{
      dimension: string;
      planned_label: string;
      actual_label: string;
      variance: number;
      has_actual: boolean;
    }>;
    insights: string[];
  } | null>(null);
  const [learningOutcome, setLearningOutcome] = useState(false);
  const [ticketPnr, setTicketPnr] = useState("");
  const [ticketBusy, setTicketBusy] = useState(false);

  const loadTrip = useCallback(async () => {
    try {
      const [data, alertsRes, outcomeRes] = await Promise.all([
        apiRequest<TripDetail>(`/api/trips/${tripId}`),
        apiRequest<{ alerts: typeof proactiveAlerts }>(`/api/trips/${tripId}/proactive-alerts`).catch(() => null),
        apiRequest<NonNullable<typeof outcomeComp>>(`/api/trips/${tripId}/outcome-comparison`).catch(() => null),
      ]);
      setTrip(data);
      if (alertsRes?.alerts) setProactiveAlerts(alertsRes.alerts);
      if (outcomeRes) setOutcomeComp(outcomeRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load trip.");
    } finally {
      setLoading(false);
    }
  }, [tripId]);

  const handleLearnFromOutcome = async () => {
    setLearningOutcome(true);
    try {
      const res = await apiRequest<{ comparison: NonNullable<typeof outcomeComp> }>(
        `/api/trips/${tripId}/outcome-comparison/learn`,
        { method: "POST" }
      );
      if (res.comparison) setOutcomeComp(res.comparison);
      setToast("Planned vs Actual outcome lessons retained & reflected in Hindsight Digital Twin.");
      await loadTrip();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to retain outcome learnings.");
    } finally {
      setLearningOutcome(false);
    }
  };

  const handleConfirmRecommendedTicket = async () => {
    if (!trip) return;
    setTicketBusy(true);
    setError(null);
    setToast(null);
    try {
      const isFlightMode =
        trip.selected_journey_snapshot?.mode === "flight" ||
        trip.recommended_transport?.mode === "flight" ||
        Boolean(trip.recommended_transport?.flight_number);
      const modeGuess = isFlightMode ? "flight" : "train";
      const res = await apiRequest<{
        ticket: { carrier_name: string; service_number: string; booking_ref: string };
      }>(`/api/trips/${trip.id}/bookings`, {
        method: "POST",
        body: JSON.stringify({
          use_recommended: true,
          mode: modeGuess,
          booking_ref: ticketPnr.trim(),
        }),
      });
      setTicketPnr("");
      await loadTrip();
      if (typeof window !== "undefined") {
        window.dispatchEvent(new Event("tripmind:alerts-updated"));
      }
      setToast(
        `Ticket confirmed (${res.ticket.carrier_name}${
          res.ticket.service_number ? ` #${res.ticket.service_number}` : ""
        }) — automated delay monitoring active.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not confirm ticket booking.");
    } finally {
      setTicketBusy(false);
    }
  };

  const handleCheckTripTicketDelays = async () => {
    if (!trip) return;
    setTicketBusy(true);
    setError(null);
    try {
      const res = await apiRequest<{ delayed_count: number; newly_alerted: unknown[] }>(
        `/api/bookings/check-delays?trip_id=${trip.id}`,
        { method: "POST" }
      );
      await loadTrip();
      if (typeof window !== "undefined") {
        window.dispatchEvent(new Event("tripmind:alerts-updated"));
      }
      setToast(
        res.delayed_count > 0
          ? `${res.delayed_count} ticket delay alert(s) active — auto-recovery plans ready in Rescue Centre.`
          : "All booked tickets for this journey are currently on schedule."
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delay check failed.");
    } finally {
      setTicketBusy(false);
    }
  };

  const handleSimulateTripTicketDelay = async (bookingId: number) => {
    setTicketBusy(true);
    setError(null);
    try {
      await apiRequest(`/api/bookings/${bookingId}/delay-signal`, {
        method: "POST",
        body: JSON.stringify({
          status: "delayed",
          delay_minutes: 120,
          reason: "Inbound transit delayed by 120 mins — onward transfers and Day 1 check-in impacted.",
          is_simulated: true,
          affected_day: 1,
        }),
      });
      await loadTrip();
      if (typeof window !== "undefined") {
        window.dispatchEvent(new Event("tripmind:alerts-updated"));
      }
      setToast("Delay alert triggered (+120m) & cascading recovery options generated!");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not trigger delay alert.");
    } finally {
      setTicketBusy(false);
    }
  };

  useEffect(() => {
    loadTrip();
  }, [loadTrip]);

  useEffect(() => {
    if (typeof document === "undefined") return;
    document.body.classList.toggle("pocket-pass-open", showPocketPass);
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && showPocketPass) setShowPocketPass(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.classList.remove("pocket-pass-open");
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [showPocketPass]);

  useEffect(() => {
    if (!trip || isOfflineCached) return;
    try {
      const savedAt = new Date().toISOString();
      localStorage.setItem(
        `tripmind_offline_trip_${tripId}`,
        JSON.stringify({ savedAt, trip })
      );
      setOfflineSavedAt(savedAt);
    } catch {
      // Ignore storage quota errors in restricted browsers
    }
  }, [trip, tripId, isOfflineCached]);

  useEffect(() => {
    if (trip || !error) return;
    try {
      const raw = localStorage.getItem(`tripmind_offline_trip_${tripId}`);
      if (!raw) return;
      const parsed = JSON.parse(raw) as { savedAt?: string; trip?: TripDetail };
      if (parsed?.trip) {
        setTrip(parsed.trip);
        setIsOfflineCached(true);
        setOfflineSavedAt(parsed.savedAt || null);
        setError(null);
      }
    } catch {
      // Leave network error intact if cached snapshot is invalid
    }
  }, [trip, error, tripId]);

  const handleUpdateItemStatus = async (
    itemId: number,
    nextStatus: "planned" | "completed" | "skipped"
  ) => {
    setUpdatingItemId(itemId);
    setError(null);
    try {
      await apiRequest(`/api/itinerary/${itemId}`, {
        method: "PUT",
        body: JSON.stringify({ status: nextStatus }),
      });
      setToast(
        nextStatus === "completed"
          ? "Activity checked off — Planned vs Actual metrics updated."
          : nextStatus === "skipped"
          ? "Activity marked skipped — Outcome Learning Engine recalibrated."
          : "Activity reset to planned."
      );
      await loadTrip();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update activity status.");
    } finally {
      setUpdatingItemId(null);
    }
  };

  const handleRunCopilot = async (preset?: string) => {
    const instruction = (preset ?? copilotPrompt).trim();
    if (!instruction) return;
    setCopilotBusy(true);
    setError(null);
    try {
      const res = await apiRequest<{
        instruction: string;
        changes_applied: string[];
        summary: string;
      }>(`/api/trips/${tripId}/copilot`, {
        method: "POST",
        body: JSON.stringify({ instruction }),
      });
      setCopilotLastSummary(res.summary);
      setToast(`Co-Pilot updated itinerary: ${res.summary}`);
      if (!preset) setCopilotPrompt("");
      await loadTrip();
    } catch (err) {
      setError(err instanceof Error ? err.message : "AI Co-Pilot could not modify the itinerary.");
    } finally {
      setCopilotBusy(false);
    }
  };

  const handleApplyProactiveFix = async (alertObj: {
    id: string;
    disruption_type?: string;
    affected_day?: number;
  }) => {
    setApplyingAlertId(alertObj.id);
    setError(null);
    try {
      const res = await apiRequest<{
        applied: boolean;
        changes_applied: string[];
      }>(`/api/trips/${tripId}/proactive-alerts/apply`, {
        method: "POST",
        body: JSON.stringify({
          alert_id: alertObj.id,
          disruption_type: alertObj.disruption_type || "itinerary_change",
          affected_day: alertObj.affected_day || 1,
        }),
      });
      const summary = (res.changes_applied || []).join("; ") || "Proactive adjustment applied.";
      setToast(`Autonomous Fix Applied: ${summary}`);
      await loadTrip();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to apply proactive fix.");
    } finally {
      setApplyingAlertId(null);
    }
  };

  const handleDownloadIcs = () => {
    if (!trip) return;
    const baseDate = new Date(`${trip.start_date}T00:00:00`);
    const validBase = Number.isNaN(baseDate.getTime()) ? new Date() : baseDate;
    const pad2 = (n: number) => String(n).padStart(2, "0");
    const fmtDate = (d: Date) =>
      `${d.getFullYear()}${pad2(d.getMonth() + 1)}${pad2(d.getDate())}`;
    const fmtTime = (hhmm: string, fallback: string) => {
      const clean = (hhmm || fallback).replace(/[^0-9]/g, "");
      return `${clean.slice(0, 4).padEnd(4, "0")}00`;
    };
    const esc = (s: string) =>
      (s || "").replaceAll("\\", "\\\\").replaceAll(";", "\\;").replaceAll(",", "\\,").replaceAll("\n", "\\n");

    const lines = [
      "BEGIN:VCALENDAR",
      "VERSION:2.0",
      "PRODID:-//TripMind//Travel Intelligence Platform//EN",
      `X-WR-CALNAME:${esc(trip.title)}`,
    ];

    for (const item of trip.itinerary_items) {
      const dayDate = new Date(validBase);
      dayDate.setDate(validBase.getDate() + Math.max(0, (item.day_number || 1) - 1));
      const dStr = fmtDate(dayDate);
      const dtStart = `${dStr}T${fmtTime(item.start_time, "09:00")}`;
      const dtEnd = `${dStr}T${fmtTime(item.end_time, "10:30")}`;
      lines.push(
        "BEGIN:VEVENT",
        `UID:tripmind-${trip.id}-item-${item.id}@tripmind.local`,
        `DTSTART:${dtStart}`,
        `DTEND:${dtEnd}`,
        `SUMMARY:${esc(`Day ${item.day_number}: ${item.title}`)}`,
        `LOCATION:${esc(item.location_name || trip.destination)}`,
        `DESCRIPTION:${esc(`${item.notes || ""}${item.estimated_cost ? ` (Est. INR ${item.estimated_cost})` : ""}`)}`,
        "END:VEVENT"
      );
    }
    lines.push("END:VCALENDAR");

    const blob = new Blob([lines.join("\r\n")], { type: "text/calendar;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const slug = (trip.destination || "trip").toLowerCase().replace(/[^a-z0-9]+/g, "-");
    a.href = url;
    a.download = `${slug}-tripmind-itinerary.ics`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    setToast(`Exported ${trip.itinerary_items.length} calendar events (.ics) for ${trip.destination}.`);
  };

  const handleSwitchTier = async (tier: "budget" | "balanced" | "comfort") => {
    try {
      const updated = await apiRequest<TripDetail>(`/api/trips/${tripId}/select-plan`, {
        method: "POST",
        body: JSON.stringify({ tier }),
      });
      setTrip(updated);
      setToast(`Switched to ${tier.charAt(0).toUpperCase() + tier.slice(1)} Explorer tier.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not switch plan tier.");
    }
  };

  const handleAddActivity = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    try {
      await apiRequest(`/api/trips/${tripId}/itinerary`, {
        method: "POST",
        body: JSON.stringify({
          day_number: newDay,
          title: newTitle,
          category: "attraction",
          start_time: newStart,
          end_time: newEnd,
          opening_hours: newOpening,
          estimated_cost: newCost,
        }),
      });
      setNewTitle("");
      setToast("Activity added and Reality Checker re-validated.");
      await loadTrip();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add activity.");
    }
  };

  const startEditItem = (item: ItineraryItem) => {
    setEditingId(item.id);
    setEditTitle(item.title);
    setEditStart(item.start_time);
    setEditEnd(item.end_time);
    setEditCost(item.estimated_cost);
  };

  const handleSaveEdit = async (itemId: number) => {
    try {
      await apiRequest(`/api/itinerary/${itemId}`, {
        method: "PUT",
        body: JSON.stringify({
          title: editTitle,
          start_time: editStart,
          end_time: editEnd,
          estimated_cost: editCost,
        }),
      });
      setEditingId(null);
      setToast("Itinerary item updated and Reality Checker re-validated.");
      await loadTrip();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update activity.");
    }
  };

  const handleDeleteActivity = async (itemId: number) => {
    try {
      await apiRequest(`/api/itinerary/${itemId}`, { method: "DELETE" });
      setToast("Activity removed and Reality Checker updated.");
      await loadTrip();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete activity.");
    }
  };

  const handleMoveItem = async (dayNum: number, itemId: number, direction: -1 | 1) => {
    if (!trip) return;
    const dayItems = trip.itinerary_items
      .filter((i) => i.day_number === dayNum)
      .sort((a, b) => a.order_index - b.order_index || a.id - b.id);
    const idx = dayItems.findIndex((i) => i.id === itemId);
    const swapIdx = idx + direction;
    if (idx < 0 || swapIdx < 0 || swapIdx >= dayItems.length) return;
    const reordered = [...dayItems];
    [reordered[idx], reordered[swapIdx]] = [reordered[swapIdx], reordered[idx]];
    try {
      await apiRequest(`/api/trips/${tripId}/itinerary/reorder`, {
        method: "POST",
        body: JSON.stringify({
          items: reordered.map((it, i) => ({ id: it.id, day_number: dayNum, order_index: i })),
        }),
      });
      setToast(`Reordered Day ${dayNum} schedule & recalculated route distances.`);
      await loadTrip();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reorder schedule.");
    }
  };

  const handleReplaceActivity = async (itemId: number) => {
    try {
      const res = await apiRequest<{ item: ItineraryItem }>(`/api/itinerary/${itemId}/replace`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setToast(`Replaced activity with '${res.item.title}' and re-validated Reality Checker.`);
      await loadTrip();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No alternative attraction available to swap.");
    }
  };

  const handleRegenerateDay = async (dayNum: number) => {
    try {
      await apiRequest(`/api/trips/${tripId}/itinerary/days/${dayNum}/regenerate`, {
        method: "POST",
      });
      setToast(`Regenerated Day ${dayNum} schedule from curated spots & Hindsight preferences.`);
      await loadTrip();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Could not regenerate Day ${dayNum}.`);
    }
  };

  const handleSaveFinalItinerary = async () => {
    try {
      await apiRequest(`/api/trips/${tripId}`, {
        method: "PUT",
        body: JSON.stringify({ status: "confirmed" }),
      });
      setToast("Final itinerary confirmed & persisted to your trip record.");
      await loadTrip();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save final itinerary.");
    }
  };

  const handleRunRealityCheck = async () => {
    try {
      await apiRequest(`/api/trips/${tripId}/reality-check`, { method: "POST" });
      setToast("Deterministic Reality Check completed.");
      await loadTrip();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reality check failed.");
    }
  };

  const handleRefreshDestinationResearch = async (forceRefresh = true) => {
    setRefreshingResearch(true);
    setError(null);
    try {
      await apiRequest(
        `/api/trips/${tripId}/research-refresh?force_refresh=${forceRefresh}`,
        { method: "POST" }
      );
      setToast("Destination research, highlights, and coverage report updated.");
      await loadTrip();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to refresh destination research."
      );
    } finally {
      setRefreshingResearch(false);
    }
  };

  const handleAddResearchedAttraction = async (attr: ResearchedAttraction) => {
    if (!trip) return;
    const key = attr.name;
    const chosenDay =
      addTargetDayByPlace[key] ??
      attr.suggested_day ??
      Math.min(trip.days, trip.days >= 3 ? 2 : 1);
    try {
      await apiRequest(`/api/trips/${tripId}/itinerary`, {
        method: "POST",
        body: JSON.stringify({
          day_number: chosenDay,
          title: attr.name,
          category: attr.category || "attraction",
          location_name: attr.name,
          latitude: attr.lat ?? undefined,
          longitude: attr.lon ?? undefined,
          opening_hours: attr.opening_hours || "08:00-18:00",
          duration_mins: attr.duration_mins || 90,
          estimated_cost: Number(attr.cost_inr || 0),
          info_url: attr.source_url || undefined,
          notes: attr.description || attr.recommendation_explanation || "",
          source_meta: {
            source_name: attr.source_name || "Destination Research",
            source_url: attr.source_url || null,
            retrieved_at: attr.retrieved_at || null,
            verification_status: attr.verification_status || "verified",
            confidence_level: attr.confidence_level || "medium",
            rating: attr.rating ?? null,
            review_count: attr.review_count ?? null,
            importance_tier: attr.importance_tier,
          },
          auto_place: true,
        }),
      });
      setToast(`Added '${attr.name}' to Day ${chosenDay} and recalculated feasibility & coverage.`);
      await loadTrip();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : `Could not add ${attr.name} to itinerary.`
      );
    }
  };

  const handleRunWhatIf = async () => {
    try {
      const res = await apiRequest<typeof simResult>(`/api/trips/${tripId}/what-if`, {
        method: "POST",
        body: JSON.stringify({
          budget_delta: simBudgetDelta,
          extra_days: simExtraDays,
          transport_mode: simTransport || null,
          closer_hotel: simCloserHotel,
        }),
      });
      setSimResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "What-If simulation failed.");
    }
  };

  const handleSubmitFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest(`/api/trips/${tripId}/feedback`, {
        method: "POST",
        body: JSON.stringify({
          rating: fbRating,
          liked_aspects: fbLiked.split(",").map((s) => s.trim()).filter(Boolean),
          disliked_aspects: fbDisliked.split(",").map((s) => s.trim()).filter(Boolean),
          transport_satisfactory: fbTransportOk,
          duration_acceptable: fbDurationOk,
          fare_reasonable: fbFareOk,
          accommodation_suitable: fbStayOk,
          matched_preferences: fbMatchedOk,
          would_choose_again: fbAgainOk,
          notes: fbNotes,
          retain_to_hindsight: true,
        }),
      });
      setToast("Feedback saved and retained in Hindsight memory.");
      setFbNotes("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save feedback.");
    }
  };

  const groupedDays = useMemo(
    () =>
      Array.from(new Set((trip?.itinerary_items || []).map((i) => i.day_number))).sort(
        (a, b) => a - b
      ),
    [trip]
  );

  const toggleDay = (dayNum: number) => {
    setCollapsedDays((prev) => ({ ...prev, [dayNum]: !prev[dayNum] }));
  };

  const setAllDays = (collapsed: boolean) => {
    const next: Record<number, boolean> = {};
    for (const d of groupedDays) next[d] = collapsed;
    setCollapsedDays(next);
  };

  const mapPins: MapPinPoint[] = useMemo(() => {
    if (!trip) return [];
    const out: MapPinPoint[] = [];
    if (trip.recommended_accommodation?.lat && trip.recommended_accommodation?.lon) {
      out.push({
        id: "hotel-base",
        label: `Stay: ${trip.recommended_accommodation.name}`,
        category: "hotel",
        lat: trip.recommended_accommodation.lat,
        lon: trip.recommended_accommodation.lon,
      });
    }
    for (const item of trip.itinerary_items) {
      if (mapDayFilter !== "all" && String(item.day_number) !== mapDayFilter) continue;
      if (item.latitude && item.longitude) {
        out.push({
          id: String(item.id),
          label: item.title,
          category: item.category,
          lat: item.latitude,
          lon: item.longitude,
          day: item.day_number,
          time: `${item.start_time}-${item.end_time}`,
          notes: item.notes,
        });
      }
    }
    return out;
  }, [trip, mapDayFilter]);

  return (
    <AppShell
      title={trip ? trip.title : "Itinerary Dossier"}
      subtitle={
        trip
          ? `${trip.origin} → ${trip.destination} · ${trip.start_date} to ${trip.end_date} · ${trip.travellers_count} travellers`
          : "Loading journey details..."
      }
      requireAuth
    >
      {loading && (
        <div className="h-72 rounded-3xl bg-[#F1EBDD] border border-[#E6DDCF] animate-pulse" />
      )}
      {error && <StatusNotice type="error" message={error} />}
      {toast && (
        <div className="mb-5">
          <StatusNotice type="success" message={toast} />
        </div>
      )}

      {trip && (
        <div className="space-y-8">
          {/* Urgent Booked Ticket Delay Alert Strip */}
          {(trip.booked_tickets || []).some(
            (tk) => tk.booking_status === "delayed" || tk.booking_status === "cancelled" || tk.delay_minutes > 0
          ) && (
            <div className="rounded-2xl border border-[#E5C7C0] bg-[#F8EAE6] p-4 sm:p-5 flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-start gap-3">
                <AlertTriangle className="h-5 w-5 text-[#8F4133] mt-0.5 shrink-0" />
                <div className="space-y-0.5 text-xs">
                  <p className="text-sm font-semibold text-[#7A3427]">
                    Booked Ticket Delay Alert on This Trip
                  </p>
                  {(trip.booked_tickets || [])
                    .filter((tk) => tk.booking_status === "delayed" || tk.booking_status === "cancelled" || tk.delay_minutes > 0)
                    .map((tk) => (
                      <p key={`alert-tk-${tk.id}`} className="text-[#30251F]">
                        <strong>{tk.carrier_name}</strong>
                        {tk.service_number ? ` (#${tk.service_number})` : ""}
                        {tk.booking_ref ? ` · PNR ${tk.booking_ref}` : ""} —{" "}
                        {tk.booking_status === "cancelled"
                          ? "Cancelled"
                          : `Delayed +${tk.delay_minutes}m`}
                        {tk.delay_reason ? `: ${tk.delay_reason}` : ""}
                      </p>
                    ))}
                </div>
              </div>
              <Link
                href={(() => {
                  const delayed = (trip.booked_tickets || []).find((tk) => tk.disruption_id);
                  return delayed?.disruption_id
                    ? `/rescue?disruptionId=${delayed.disruption_id}`
                    : `/rescue?tripId=${trip.id}`;
                })()}
              >
                <Button size="sm" variant="primary">
                  Open Auto-Recovery Plans →
                </Button>
              </Link>
            </div>
          )}

          {/* Destination Hero Banner */}
          <section className="relative rounded-3xl overflow-hidden border border-[#E6DDCF] shadow-[0_12px_36px_rgba(48,37,31,0.08)]">
            <div className="h-64 sm:h-80 relative">
              <EditorialImage
                src={getDestinationImage(
                  trip.is_multi_destination && trip.stops_plan?.length
                    ? trip.stops_plan[0].destination
                    : trip.destination
                )}
                alt={trip.destination}
                className="h-full w-full object-cover"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#241B16]/90 via-[#241B16]/35 to-transparent" />
            </div>

            <div className="relative sm:absolute sm:inset-x-0 sm:bottom-0 bg-[#30251F] sm:bg-transparent p-6 sm:p-8 text-[#FFFCF5] flex flex-col lg:flex-row lg:items-end justify-between gap-5">
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="espresso" className="bg-[#FFFCF5]/15 border-[#FFFCF5]/25 text-[#FFFCF5] capitalize">
                    {trip.selected_tier} Explorer
                  </Badge>
                  <Badge variant="olive">
                    <ShieldCheck className="h-3 w-3" /> Reality{" "}
                    {trip.reality_check?.overall_score ?? 90}%
                  </Badge>
                </div>
                <h2 className="font-editorial text-3xl sm:text-5xl text-[#FFFCF5]">
                  {trip.title}
                </h2>
                <p className="text-xs sm:text-sm text-[#E6DDCF]">
                  {trip.origin} → {trip.destination} · {trip.start_date} to {trip.end_date} (
                  {trip.days} Days) · {trip.travellers_count} Travellers
                </p>
              </div>

              <div className="flex flex-wrap gap-2 no-print">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="bg-[#FFFCF5]/95 text-[#30251F] border-transparent hover:bg-[#F1EBDD]"
                  onClick={() => setShowPocketPass(true)}
                >
                  <HelplineIcon className="h-3.5 w-3.5" />
                  Pocket Pass / Print
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="bg-[#FFFCF5]/95 text-[#30251F] border-transparent hover:bg-[#F1EBDD]"
                  onClick={handleDownloadIcs}
                >
                  <DownloadIcon className="h-3.5 w-3.5" />
                  Export .ICS
                </Button>
                <Link href={`/budget?tripId=${trip.id}`}>
                  <Button
                    size="sm"
                    variant="outline"
                    className="bg-[#FFFCF5]/95 text-[#30251F] border-transparent hover:bg-[#F1EBDD]"
                  >
                    Budget Studio
                  </Button>
                </Link>
                <Link href={`/reality-checker?tripId=${trip.id}`}>
                  <Button
                    size="sm"
                    variant="outline"
                    className="bg-[#FFFCF5]/95 text-[#30251F] border-transparent hover:bg-[#F1EBDD]"
                  >
                    Reality Checker
                  </Button>
                </Link>
                <Link href={`/rescue?tripId=${trip.id}`}>
                  <Button
                    size="sm"
                    variant="secondary"
                  >
                    <AlertTriangle className="h-3.5 w-3.5" /> Report Disruption
                  </Button>
                </Link>
              </div>
            </div>
          </section>

          {/* Plan Tier Switcher */}
          <div className="flex flex-wrap items-center justify-between gap-3 pb-2 border-b border-[#E6DDCF]">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium uppercase tracking-[0.14em] text-[#75675A] mr-2">
                Explorer Tier
              </span>
              {(["budget", "balanced", "comfort"] as const).map((tier) => (
                <Button
                  key={tier}
                  size="sm"
                  variant={trip.selected_tier === tier ? "primary" : "outline"}
                  onClick={() => handleSwitchTier(tier)}
                >
                  {tier.charAt(0).toUpperCase() + tier.slice(1)} Explorer
                </Button>
              ))}
            </div>
            <a
              href="#what-if"
              className="text-xs font-medium text-[#A77B55] hover:text-[#30251F]"
            >
              Simulate Adjustments ↓
            </a>
          </div>

          {/* Multi-Destination Circuit Editor, Reordering & Segment Controls */}
          <TripStopsManager
            tripId={trip.id}
            origin={trip.origin}
            destination={trip.destination}
            startDate={trip.start_date}
            travellersCount={trip.travellers_count}
            budgetPerPerson={Math.round(trip.total_budget / Math.max(1, trip.travellers_count))}
            accommodationPreference="balanced"
            interests={[]}
            days={trip.days}
            isMultiDestination={Boolean(trip.is_multi_destination)}
            returnToOrigin={trip.return_to_origin ?? true}
            stopsPlan={trip.stops_plan || []}
            routeSegments={trip.route_segments || []}
            routeSummary={trip.route_summary}
            onTripUpdated={loadTrip}
            onNotify={(m) => setToast(m)}
            onError={(e) => setError(e)}
            onShareGroup={() => {
              router.push(
                `/groups?tripId=${trip.id}&name=${encodeURIComponent(trip.title)}&origin=${encodeURIComponent(trip.origin)}&destination=${encodeURIComponent(trip.destination)}&days=${trip.days}`
              );
            }}
          />

          {trip.memory_influence.length > 0 && (
            <Card className="bg-[#EEF0E6]/60 border-[#D6DAC9] p-5">
              <div className="flex items-center gap-2 text-xs font-medium text-[#454E35] mb-3">
                <Brain className="h-4 w-4 text-[#5B6647]" />
                Hindsight Memories Applied to This Journey
              </div>
              <div className="grid sm:grid-cols-3 gap-3 text-xs">
                {trip.memory_influence.map((m, idx) => (
                  <div key={idx} className="bg-[#FFFCF5] rounded-xl p-3.5 border border-[#D6DAC9]">
                    <p className="font-medium text-[#30251F]">{m.dimension}</p>
                    <p className="text-[#75675A] mt-1">{m.change}</p>
                  </div>
                ))}
              </div>
            </Card>
          )}

          {/* Transport, Stay & Budget Triad */}
          <div className="grid md:grid-cols-3 gap-5">
            {(() => {
              const snap = trip.selected_journey_snapshot;
              const rec = trip.recommended_transport;
              const hasSnap = Boolean(
                snap?.carrier_name || snap?.departure_time || snap?.identifier
              );
              const mode =
                (hasSnap ? snap?.mode : undefined) ||
                rec?.mode ||
                (rec?.airline_name || rec?.flight_number ? "flight" : "train");
              const isFlight = mode === "flight";
              const isBus = mode === "bus";
              const isLive = Boolean(hasSnap ? snap?.is_live : rec?.is_live);
              const carrierName =
                (hasSnap ? snap?.carrier_name : undefined) ||
                rec?.train_name ||
                rec?.airline_name ||
                "Express Corridor";
              const serviceLabel = formatServiceCode(
                (hasSnap ? snap?.identifier : undefined) ||
                  rec?.train_number ||
                  rec?.flight_number,
                mode
              );
              const transfersVal =
                (hasSnap ? snap?.transfers ?? snap?.stops : undefined) ??
                rec?.transfers ??
                rec?.stops;
              const transferLabel =
                transfersVal !== undefined && transfersVal !== null
                  ? formatStopsOrTransfers(transfersVal, mode)
                  : null;
              const durationLabel =
                (hasSnap ? snap?.duration_label : undefined) || rec?.duration_label;
              const classLabel =
                (hasSnap ? snap?.selected_class || snap?.cabin_class : undefined) ||
                rec?.selected_class ||
                rec?.cabin_class;
              const depParsed = parseClockTime(
                (hasSnap ? snap?.departure_time : undefined) || rec?.departure_time
              );
              const arrParsed = parseClockTime(
                (hasSnap ? snap?.arrival_time : undefined) || rec?.arrival_time
              );
              const originCode =
                (hasSnap ? snap?.origin_code || snap?.departure_airport : undefined) ||
                rec?.origin_code ||
                rec?.departure_airport;
              const destCode =
                (hasSnap ? snap?.destination_code || snap?.arrival_airport : undefined) ||
                rec?.destination_code ||
                rec?.arrival_airport;
              const availabilityStatus =
                (hasSnap ? snap?.availability_status : undefined) ||
                rec?.availability_status;
              const isBookable = Boolean(
                hasSnap ? snap?.is_bookable : rec?.is_bookable
              );
              const bookingUrl =
                (hasSnap ? snap?.booking_url : undefined) || rec?.booking_url;
              const fare = (hasSnap ? snap?.total_fare : undefined) ?? rec?.total_fare;
              const legs = (hasSnap ? snap?.legs : undefined) || rec?.legs || [];
              const railConnNote =
                (hasSnap ? snap?.rail_connectivity_note : undefined) ||
                rec?.rail_connectivity_note;
              const metaItems = [
                serviceLabel,
                classLabel ? `Class ${classLabel}` : null,
                transferLabel,
              ].filter(Boolean);

              return (
                <Card className="p-6 flex flex-col justify-between gap-4">
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-[11px] uppercase tracking-[0.14em] text-[#75675A] flex items-center gap-1.5">
                        {isFlight ? (
                          <Plane className="h-3.5 w-3.5 text-[#A77B55]" />
                        ) : isBus ? (
                          <Bus className="h-3.5 w-3.5 text-[#A77B55]" />
                        ) : (
                          <Train className="h-3.5 w-3.5 text-[#A77B55]" />
                        )}
                        Selected Transport
                      </p>
                      <Badge variant={isLive ? "olive" : "amber"}>
                        {isLive ? "Live" : "Scheduled"}
                      </Badge>
                    </div>
                    <p className="font-editorial text-xl text-[#30251F] mt-2 leading-snug">
                      {carrierName}
                    </p>
                    {metaItems.length > 0 && (
                      <p className="text-xs text-[#75675A] mt-1">
                        {metaItems.join(" · ")}
                      </p>
                    )}
                    {railConnNote && !isFlight && (
                      <p className="text-[11px] text-[#8D613A] mt-1.5 leading-snug">
                        {railConnNote}
                      </p>
                    )}
                    {legs.length > 0 && (
                      <div className="mt-2 pt-2 border-t border-[#E6DDCF]/70 space-y-1 text-[11px]">
                        {legs.map((lg, idx) => (
                          <p key={`sel-leg-${idx}`} className="text-[#30251F] leading-snug">
                            <span className="font-semibold text-[#A77B55]">
                              Leg {lg.leg_number ?? idx + 1}:
                            </span>{" "}
                            {lg.mode === "road"
                              ? lg.train_name
                              : `${lg.train_number} ${lg.train_name}`}{" "}
                            <span className="text-[#75675A] tabular-nums">
                              ({lg.from_code || lg.from_station} {parseClockTime(lg.departure_time).time} →{" "}
                              {lg.to_code || lg.to_station} {parseClockTime(lg.arrival_time).time})
                            </span>
                          </p>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="pt-3.5 border-t border-[#E6DDCF] flex items-center justify-between gap-3 tabular-nums">
                    <div className="min-w-0">
                      <p className="text-xs text-[#75675A]">
                        Departs{originCode ? ` · ${originCode}` : ""}
                      </p>
                      <p className="text-[17px] font-semibold text-[#30251F] mt-0.5">
                        {depParsed.time}
                      </p>
                    </div>

                    <div className="flex flex-col items-center text-center shrink-0">
                      <ArrowRight className="h-3.5 w-3.5 text-[#A77B55]" />
                      {durationLabel && durationLabel !== "Unavailable" && (
                        <span className="text-[11px] text-[#75675A] mt-0.5">
                          {durationLabel}
                        </span>
                      )}
                    </div>

                    <div className="min-w-0 text-right">
                      <p className="text-xs text-[#75675A]">
                        Arrives{destCode ? ` · ${destCode}` : ""}
                        {arrParsed.dayNote && (
                          <span className="text-[#A77B55] font-medium">
                            {" "}
                            · {arrParsed.dayNote}
                          </span>
                        )}
                      </p>
                      <p className="text-[17px] font-semibold text-[#30251F] mt-0.5">
                        {arrParsed.time}
                      </p>
                    </div>
                  </div>

                  <div className="pt-3 border-t border-[#E6DDCF]/75 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span
                      className={
                        isBookable ? "text-[#5B6647] font-medium" : "text-[#8D613A]"
                      }
                    >
                      {availabilityStatus || "Schedule saved"}
                    </span>
                    <div className="flex items-center gap-2.5 tabular-nums">
                      {fare !== null && fare !== undefined && (
                        <span className="font-semibold text-[#30251F]">
                          {formatINR(fare)}{" "}
                          <span className="font-normal text-[#75675A]">fare</span>
                        </span>
                      )}
                      {isBookable && bookingUrl && (
                        <a
                          href={bookingUrl}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-0.5 font-medium text-[#A77B55] hover:underline"
                        >
                          Book <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </div>
                  </div>

                  {/* Booked Ticket & Delay Watch Controls */}
                  <div className="pt-3 border-t border-[#E6DDCF]/75 space-y-2 text-xs">
                    {(trip.booked_tickets || []).length > 0 ? (
                      (trip.booked_tickets || []).map((tk) => {
                        const delayed = tk.booking_status === "delayed" || tk.booking_status === "cancelled" || tk.delay_minutes > 0;
                        return (
                          <div
                            key={`tk-card-${tk.id}`}
                            className={`p-2.5 rounded-xl border flex flex-wrap items-center justify-between gap-2 ${
                              delayed ? "bg-[#F8EAE6] border-[#E5C7C0]" : "bg-[#EEF0E6]/75 border-[#D6DAC9]"
                            }`}
                          >
                            <div className="min-w-0">
                              <p className="font-semibold text-[#30251F]">
                                {delayed
                                  ? tk.booking_status === "cancelled"
                                    ? `Cancelled · ${tk.carrier_name}`
                                    : `Delayed +${tk.delay_minutes}m · ${tk.carrier_name}`
                                  : `Ticket Monitored · ${tk.carrier_name}`}
                                {tk.booking_ref ? ` (${tk.booking_ref})` : ""}
                              </p>
                              <p className="text-[11px] text-[#75675A]">
                                {tk.travel_date}
                                {tk.scheduled_departure ? ` · Dep ${tk.scheduled_departure}` : ""}
                              </p>
                            </div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                disabled={ticketBusy}
                                onClick={handleCheckTripTicketDelays}
                              >
                                Check Delays
                              </Button>
                              {!delayed ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="secondary"
                                  disabled={ticketBusy}
                                  onClick={() => handleSimulateTripTicketDelay(tk.id)}
                                >
                                  Test +120m Delay
                                </Button>
                              ) : (
                                <Link
                                  href={
                                    tk.disruption_id
                                      ? `/rescue?disruptionId=${tk.disruption_id}`
                                      : `/rescue?tripId=${trip.id}`
                                  }
                                >
                                  <Button type="button" size="sm" variant="primary">
                                    Recovery →
                                  </Button>
                                </Link>
                              )}
                            </div>
                          </div>
                        );
                      })
                    ) : (
                      <div className="flex flex-wrap items-center gap-2">
                        <Input
                          placeholder="Optional PNR / Booking Ref"
                          value={ticketPnr}
                          onChange={(e) => setTicketPnr(e.target.value)}
                          className="h-9 flex-1 min-w-[140px] text-xs"
                        />
                        <Button
                          type="button"
                          size="sm"
                          variant="primary"
                          disabled={ticketBusy}
                          onClick={handleConfirmRecommendedTicket}
                        >
                          {ticketBusy ? "Saving..." : "Confirm Ticket & Watch Delays"}
                        </Button>
                      </div>
                    )}
                  </div>
                </Card>
              );
            })()}

            <Card className="p-6 flex flex-col justify-between gap-4">
              <div>
                <p className="text-[11px] uppercase tracking-[0.14em] text-[#75675A] flex items-center gap-1.5">
                  <Hotel className="h-3.5 w-3.5 text-[#A77B55]" /> Curated Stay
                </p>
                <p className="font-editorial text-xl text-[#30251F] mt-2 leading-snug">
                  {trip.recommended_accommodation?.name || "Central Stay"}
                </p>
                <p className="text-xs text-[#75675A] mt-1 tabular-nums">
                  {formatINR(trip.recommended_accommodation?.price_per_night)} / night
                </p>
              </div>

              <div className="pt-3.5 border-t border-[#E6DDCF] flex items-center justify-between gap-4 tabular-nums">
                <div>
                  <p className="text-xs text-[#75675A]">Attractions</p>
                  <p className="text-[17px] font-semibold text-[#30251F] mt-0.5">
                    {trip.recommended_accommodation?.distance_to_attractions_km ?? 1.0} km away
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-xs text-[#75675A]">Stay duration</p>
                  <p className="text-[17px] font-semibold text-[#30251F] mt-0.5">
                    {pluralize(Math.max(1, trip.days - 1), "night")}
                  </p>
                </div>
              </div>

              <div className="pt-3 border-t border-[#E6DDCF]/75 flex items-center justify-between gap-2 text-xs text-[#75675A] tabular-nums">
                <span>{pluralize(trip.travellers_count, "traveller")}</span>
                {trip.recommended_accommodation?.total_stay_cost ? (
                  <span className="font-semibold text-[#30251F]">
                    {formatINR(trip.recommended_accommodation.total_stay_cost)}{" "}
                    <span className="font-normal text-[#75675A]">total stay</span>
                  </span>
                ) : (
                  <span>Included in plan</span>
                )}
              </div>
            </Card>

            <Card surface="espresso" className="p-6 flex flex-col justify-between gap-4 tabular-nums">
              <div>
                <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-[#D8B491]">
                  Budget Allocation
                </p>
                <p className="type-metric text-3xl text-[#FFFCF5] mt-2">
                  {formatINR(trip.budget_breakdown?.total_estimated)}
                  <span className="text-base font-normal text-[#D7CBBF] ml-1.5">
                    estimated
                  </span>
                </p>
              </div>

              <div className="pt-3.5 border-t border-[#FFFCF5]/15 flex items-center justify-between gap-4">
                <div>
                  <p className="text-xs text-[#D7CBBF]">Budget cap</p>
                  <p className="text-[17px] font-semibold text-[#FFFCF5] mt-0.5">
                    {formatINR(trip.total_budget)}
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-xs text-[#D7CBBF]">
                    {(trip.budget_breakdown?.remaining_budget ?? 0) >= 0
                      ? "Remaining"
                      : "Over cap"}
                  </p>
                  <p
                    className={`text-[17px] font-semibold mt-0.5 ${
                      (trip.budget_breakdown?.remaining_budget ?? 0) >= 0
                        ? "text-[#FFFCF5]"
                        : "text-[#F2B8A2]"
                    }`}
                  >
                    {formatINR(Math.abs(trip.budget_breakdown?.remaining_budget ?? 0))}
                  </p>
                </div>
              </div>

              <p className="pt-3 border-t border-[#FFFCF5]/12 text-xs text-[#D7CBBF]">
                {trip.is_multi_destination
                  ? `~${formatINR(Math.round((trip.budget_breakdown?.total_estimated || 0) / Math.max(1, trip.travellers_count)))}/pax · Daily avg ${formatINR(Math.round((trip.budget_breakdown?.total_estimated || 0) / Math.max(1, trip.days)))}`
                  : "Includes transport, stay, food & activities"}
              </p>
            </Card>
          </div>

          {/* Main Grid: Day-by-Day Timeline + Interactive Map + Right Intelligence Rail */}
          <div className="grid lg:grid-cols-12 gap-7 items-start">
            <div className="lg:col-span-7 space-y-6">
              {/* Day-by-Day Collapsible Timeline */}
              {/* AI Itinerary Co-Pilot Bar */}
              <Card className="no-print border-[#D5C5AA] bg-[#FFFCF5]">
                <CardContent className="p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <SectionLabel>Natural-Language Co-Pilot</SectionLabel>
                      <h3 className="font-editorial text-xl text-[#30251F] mt-0.5 flex items-center gap-2">
                        <CopilotIcon className="h-4 w-4 text-[#A77B55]" />
                        Modify Schedule with Plain English
                      </h3>
                    </div>
                    {isOfflineCached && (
                      <Badge variant="amber">
                        <OfflineIcon className="h-3 w-3 mr-1" /> Offline Cached Copy
                      </Badge>
                    )}
                  </div>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      handleRunCopilot();
                    }}
                    className="flex flex-wrap gap-2"
                  >
                    <Input
                      value={copilotPrompt}
                      onChange={(e) => setCopilotPrompt(e.target.value)}
                      placeholder="e.g. 'Make Day 2 more relaxed', 'Swap outdoor on Day 1 for indoor cafe', 'Keep paid stops under ₹200'"
                      className="flex-1 min-w-[240px]"
                      disabled={copilotBusy || isOfflineCached}
                    />
                    <Button
                      type="submit"
                      variant="primary"
                      size="sm"
                      disabled={copilotBusy || !copilotPrompt.trim() || isOfflineCached}
                    >
                      <CopilotIcon className="h-3.5 w-3.5" />
                      {copilotBusy ? "Applying..." : "Run Co-Pilot"}
                    </Button>
                  </form>
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className="text-[#75675A] mr-1">Quick adjustments:</span>
                    {[
                      "Make Day 2 more relaxed",
                      "I'm tired, skip next attraction & move to tomorrow",
                      "Swap outdoor on Day 1 for indoor cafe",
                      "Fix timing overlaps",
                      "Keep paid stops under ₹200",
                      "Add a hidden gem to Day 2",
                    ].map((preset) => (
                      <button
                        key={preset}
                        type="button"
                        disabled={copilotBusy || isOfflineCached}
                        onClick={() => handleRunCopilot(preset)}
                        className="px-2.5 py-1 rounded-full border border-[#D5C5AA] bg-[#F8F4EA] text-[#30251F] hover:border-[#A77B55] hover:bg-[#F1EBDD] transition-colors disabled:opacity-50"
                      >
                        {preset}
                      </button>
                    ))}
                  </div>
                  {copilotLastSummary && (
                    <div className="p-2.5 rounded-xl bg-[#EEF0E6]/85 border border-[#D6DAC9] text-xs text-[#454E35]">
                      <span className="font-semibold">Last Co-Pilot change:</span> {copilotLastSummary}
                    </div>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="flex flex-wrap items-center justify-between gap-3 border-b border-[#D5C5AA]/75">
                  <div>
                    <SectionLabel>Day-Wise Schedule</SectionLabel>
                    <h3 className="type-card-heading text-[#30251F] mt-1">
                      Editable Activity Timeline
                    </h3>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <button
                      type="button"
                      onClick={handleSaveFinalItinerary}
                      className="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-[#30251F] text-[#F8F4EA] hover:bg-[#4B3D35] cursor-pointer"
                    >
                      <CheckCircle2 className="h-3 w-3" /> Save Final Itinerary
                    </button>
                    <button
                      type="button"
                      onClick={() => setAllDays(false)}
                      className="px-3 py-1 rounded-full border border-[#E6DDCF] text-[#75675A] hover:text-[#30251F] cursor-pointer"
                    >
                      Expand all
                    </button>
                    <button
                      type="button"
                      onClick={() => setAllDays(true)}
                      className="px-3 py-1 rounded-full border border-[#E6DDCF] text-[#75675A] hover:text-[#30251F] cursor-pointer"
                    >
                      Collapse all
                    </button>
                  </div>
                </CardHeader>

                <CardContent className="pt-6 space-y-5">
                  {groupedDays.map((dayNum) => {
                    const dayItems = trip.itinerary_items.filter(
                      (i) => i.day_number === dayNum
                    );
                    const isCollapsed = !!collapsedDays[dayNum];
                    return (
                      <div
                        key={dayNum}
                        className="rounded-2xl border border-[#E6DDCF] bg-[#F8F4EA]/50 overflow-hidden"
                      >
                        <div className="w-full px-5 py-3.5 flex items-center justify-between hover:bg-[#F1EBDD]/70 transition-colors">
                          <button
                            type="button"
                            onClick={() => toggleDay(dayNum)}
                            className="flex items-center gap-3 text-left flex-1 cursor-pointer"
                          >
                            <span className="h-7 px-3 rounded-full bg-[#30251F] text-[#F8F4EA] text-xs font-medium flex items-center">
                              Day {dayNum}
                              {(() => {
                                const sd =
                                  trip.stops_plan?.find(
                                    (sp) =>
                                      sp.day_range &&
                                      dayNum >= sp.day_range[0] &&
                                      dayNum <= sp.day_range[1]
                                  )?.destination ||
                                  dayItems.find((i) => i.destination_name)?.destination_name;
                                return trip.is_multi_destination && sd ? ` – ${sd}` : "";
                              })()}
                            </span>
                            <span className="text-xs text-[#75675A]">
                              {dayItems.length} scheduled stop{dayItems.length !== 1 ? "s" : ""}
                            </span>
                            {isCollapsed ? (
                              <ChevronDown className="h-4 w-4 text-[#75675A]" />
                            ) : (
                              <ChevronUp className="h-4 w-4 text-[#75675A]" />
                            )}
                          </button>
                          <button
                            type="button"
                            onClick={() => handleRegenerateDay(dayNum)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium text-[#75675A] hover:text-[#30251F] border border-[#E6DDCF] bg-[#FFFCF5] cursor-pointer shrink-0"
                            title={`Regenerate Day ${dayNum}`}
                          >
                            <RefreshCw className="h-3 w-3" /> Regenerate Day
                          </button>
                        </div>

                        {!isCollapsed && (
                          <div className="px-5 pb-5 pt-2 space-y-3 accordion-enter">
                            <div className="space-y-3 pl-4 border-l border-[#D6C8B4]">
                              {dayItems.map((item) => {
                                const isEditing = editingId === item.id;
                                return (
                                  <div
                                    key={item.id}
                                    className="relative p-4 rounded-xl bg-[#FFFCF5] border border-[#E6DDCF] space-y-2"
                                  >
                                    <span className="absolute -left-[21px] top-5 h-2.5 w-2.5 rounded-full bg-[#A77B55] ring-4 ring-[#F8F4EA]" />

                                    {isEditing ? (
                                      <div className="space-y-3 text-xs">
                                        <div>
                                          <label className="block text-[11px] font-medium text-[#75675A] mb-1">
                                            Activity Title
                                          </label>
                                          <Input
                                            value={editTitle}
                                            onChange={(e) => setEditTitle(e.target.value)}
                                            placeholder="Activity title"
                                          />
                                        </div>
                                        <div className="grid grid-cols-3 gap-2.5">
                                          <div>
                                            <label className="block text-[11px] font-medium text-[#75675A] mb-1">
                                              Start (24h)
                                            </label>
                                            <Input
                                              value={editStart}
                                              onChange={(e) => setEditStart(e.target.value)}
                                              placeholder="09:30"
                                            />
                                          </div>
                                          <div>
                                            <label className="block text-[11px] font-medium text-[#75675A] mb-1">
                                              End (24h)
                                            </label>
                                            <Input
                                              value={editEnd}
                                              onChange={(e) => setEditEnd(e.target.value)}
                                              placeholder="11:00"
                                            />
                                          </div>
                                          <div>
                                            <label className="block text-[11px] font-medium text-[#75675A] mb-1">
                                              Cost (₹)
                                            </label>
                                            <NumericInput
                                              min={0}
                                              fallback={0}
                                              allowDecimal
                                              value={editCost}
                                              onValueChange={setEditCost}
                                              placeholder="0"
                                            />
                                          </div>
                                        </div>
                                        <div className="flex justify-end gap-2">
                                          <Button
                                            type="button"
                                            size="sm"
                                            variant="ghost"
                                            onClick={() => setEditingId(null)}
                                          >
                                            <X className="h-3.5 w-3.5" /> Cancel
                                          </Button>
                                          <Button
                                            type="button"
                                            size="sm"
                                            variant="primary"
                                            onClick={() => handleSaveEdit(item.id)}
                                          >
                                            <Check className="h-3.5 w-3.5" /> Save
                                          </Button>
                                        </div>
                                      </div>
                                    ) : (
                                      (() => {
                                        const isDepartureSlot =
                                          item.category === "transit" &&
                                          item.title.toLowerCase().startsWith("departure journey");
                                        const displayTitle = item.title.replace(
                                          /\((\d{4,5})\)/,
                                          "(Train $1)"
                                        );
                                        const timeLabel = formatTimeWindow(
                                          item.start_time,
                                          item.end_time
                                        );
                                        const durLabel = formatDurationMinutes(
                                          item.duration_mins
                                        );
                                        const openHoursLabel =
                                          item.category !== "transit" &&
                                          item.category !== "checkin"
                                            ? formatOpeningHours(item.opening_hours)
                                            : null;
                                        const showDistinctLocation =
                                          Boolean(item.location_name?.trim()) &&
                                          !displayTitle
                                            .toLowerCase()
                                            .includes(item.location_name.trim().toLowerCase());
                                        const notesText = humanizeScheduleText(item.notes);
                                        const travelInfo = item.transport_suggestion
                                          ? humanizeTransportSuggestion(
                                              item.transport_suggestion,
                                              isDepartureSlot && Boolean(notesText)
                                            )
                                          : item.distance_from_prev_km > 0
                                          ? `${item.distance_from_prev_km} km · ~${item.travel_duration_mins} min`
                                          : "";
                                        const costUnit =
                                          item.category === "transit"
                                            ? "fare"
                                            : item.category === "checkin"
                                            ? "transfer"
                                            : "/ person";

                                        return (
                                          <div>
                                            <div className="flex items-start justify-between gap-2">
                                              <div className="flex flex-wrap items-center gap-2 min-w-0">
                                                <span className="text-xs font-semibold text-[#A77B55] tabular-nums">
                                                  {isDepartureSlot
                                                    ? `Transfer Window · ${timeLabel}`
                                                    : timeLabel}
                                                </span>
                                                {durLabel && (
                                                  <span className="text-xs text-[#75675A] tabular-nums">
                                                    · {durLabel}
                                                  </span>
                                                )}
                                                <Badge variant="default" className="text-[10px]">
                                                  {formatCategoryLabel(item.category)}
                                                </Badge>
                                                {item.status === "completed" && (
                                                  <Badge variant="olive" className="text-[10px]">
                                                    Completed
                                                  </Badge>
                                                )}
                                                {item.status === "skipped" && (
                                                  <Badge variant="amber" className="text-[10px]">
                                                    Skipped
                                                  </Badge>
                                                )}
                                              </div>

                                              <div className="flex items-center gap-0.5 shrink-0 no-print">
                                                {item.category !== "transit" && item.category !== "checkin" && (
                                                  <>
                                                    <button
                                                      type="button"
                                                      title="Mark Completed (updates Outcome Learning)"
                                                      aria-label={`Mark ${item.title} Completed`}
                                                      disabled={updatingItemId === item.id || isOfflineCached}
                                                      onClick={() =>
                                                        handleUpdateItemStatus(
                                                          item.id,
                                                          item.status === "completed" ? "planned" : "completed"
                                                        )
                                                      }
                                                      className={`p-1 rounded-md transition-colors ${
                                                        item.status === "completed"
                                                          ? "bg-[#EEF0E6] text-[#5B6647]"
                                                          : "text-[#75675A] hover:text-[#5B6647] hover:bg-[#F1EBDD]"
                                                      }`}
                                                    >
                                                      <CheckCircleIcon className="h-3.5 w-3.5" />
                                                    </button>
                                                    <button
                                                      type="button"
                                                      title="Mark Skipped (logs pacing variance)"
                                                      aria-label={`Mark ${item.title} Skipped`}
                                                      disabled={updatingItemId === item.id || isOfflineCached}
                                                      onClick={() =>
                                                        handleUpdateItemStatus(
                                                          item.id,
                                                          item.status === "skipped" ? "planned" : "skipped"
                                                        )
                                                      }
                                                      className={`p-1 rounded-md transition-colors ${
                                                        item.status === "skipped"
                                                          ? "bg-[#F7EFE4] text-[#9E5E24]"
                                                          : "text-[#75675A] hover:text-[#9E5E24] hover:bg-[#F1EBDD]"
                                                      }`}
                                                    >
                                                      <BanIcon className="h-3.5 w-3.5" />
                                                    </button>
                                                    {(item.status === "completed" || item.status === "skipped") && (
                                                      <button
                                                        type="button"
                                                        title="Reset status to Planned"
                                                        aria-label={`Reset ${item.title} status`}
                                                        disabled={updatingItemId === item.id || isOfflineCached}
                                                        onClick={() => handleUpdateItemStatus(item.id, "planned")}
                                                        className="p-1 rounded-md text-[#75675A] hover:text-[#30251F] hover:bg-[#F1EBDD]"
                                                      >
                                                        <ResetIcon className="h-3 w-3" />
                                                      </button>
                                                    )}
                                                  </>
                                                )}
                                                <button
                                                  onClick={() => handleMoveItem(dayNum, item.id, -1)}
                                                  className="p-1.5 rounded-full text-[#75675A] hover:text-[#30251F] hover:bg-[#F1EBDD] cursor-pointer"
                                                  title="Move earlier"
                                                >
                                                  <ArrowUp className="h-3.5 w-3.5" />
                                                </button>
                                                <button
                                                  onClick={() => handleMoveItem(dayNum, item.id, 1)}
                                                  className="p-1.5 rounded-full text-[#75675A] hover:text-[#30251F] hover:bg-[#F1EBDD] cursor-pointer"
                                                  title="Move later"
                                                >
                                                  <ArrowDown className="h-3.5 w-3.5" />
                                                </button>
                                                {item.category !== "checkin" &&
                                                  item.category !== "transit" && (
                                                    <button
                                                      onClick={() => handleReplaceActivity(item.id)}
                                                      className="p-1.5 rounded-full text-[#75675A] hover:text-[#A77B55] hover:bg-[#F1EBDD] cursor-pointer"
                                                      title="Swap with another attraction"
                                                    >
                                                      <ArrowLeftRight className="h-3.5 w-3.5" />
                                                    </button>
                                                  )}
                                                <button
                                                  onClick={() => startEditItem(item)}
                                                  className="p-1.5 rounded-full text-[#75675A] hover:text-[#30251F] hover:bg-[#F1EBDD] cursor-pointer"
                                                  title="Edit activity"
                                                >
                                                  <Pencil className="h-3.5 w-3.5" />
                                                </button>
                                                <button
                                                  onClick={() => handleDeleteActivity(item.id)}
                                                  className="p-1.5 rounded-full text-[#75675A] hover:text-[#8F4133] hover:bg-[#F8EAE6] cursor-pointer"
                                                  title="Remove activity"
                                                >
                                                  <Trash2 className="h-3.5 w-3.5" />
                                                </button>
                                              </div>
                                            </div>

                                            <p className="font-semibold text-[15px] text-[#30251F] mt-1 leading-snug">
                                              {displayTitle}
                                            </p>

                                            {notesText && (
                                              <p className="text-xs text-[#75675A] leading-relaxed mt-1">
                                                {notesText}
                                              </p>
                                            )}

                                            {(showDistinctLocation ||
                                              travelInfo ||
                                              openHoursLabel ||
                                              item.estimated_cost > 0 ||
                                              item.info_url) && (
                                              <div className="pt-2.5 mt-2.5 border-t border-[#E6DDCF]/70 flex flex-wrap items-center justify-between gap-x-4 gap-y-1.5 text-xs text-[#75675A]">
                                                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                                                  {showDistinctLocation && (
                                                    <span className="inline-flex items-center gap-1 text-[#30251F]">
                                                      <MapPin className="h-3 w-3 text-[#A77B55]" />
                                                      {item.location_name}
                                                    </span>
                                                  )}
                                                  {travelInfo && (
                                                    <span className="inline-flex items-center gap-1">
                                                      <Clock className="h-3 w-3 text-[#A77B55]" />
                                                      {travelInfo}
                                                    </span>
                                                  )}
                                                  {openHoursLabel && <span>{openHoursLabel}</span>}
                                                </div>

                                                <div className="flex items-center gap-3 shrink-0 tabular-nums">
                                                  {item.source_meta?.source_name && (
                                                    <span className="text-[11px] text-[#75675A]">
                                                      {item.source_meta.verification_status === "estimate"
                                                        ? "Estimate"
                                                        : `Via ${item.source_meta.source_name}`}
                                                    </span>
                                                  )}
                                                  {item.estimated_cost > 0 && (
                                                    <span className="font-medium text-[#30251F]">
                                                      {formatINR(item.estimated_cost)}{" "}
                                                      <span className="font-normal text-[#75675A]">
                                                        {costUnit}
                                                      </span>
                                                    </span>
                                                  )}
                                                  {item.info_url && (
                                                    <a
                                                      href={item.info_url}
                                                      target="_blank"
                                                      rel="noreferrer"
                                                      className="inline-flex items-center gap-0.5 font-medium text-[#A77B55] hover:underline"
                                                    >
                                                      Details <ExternalLink className="h-2.5 w-2.5" />
                                                    </a>
                                                  )}
                                                </div>
                                              </div>
                                            )}
                                          </div>
                                        );
                                      })()
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}

                  {/* Add Activity Inline Form */}
                  <form
                    onSubmit={handleAddActivity}
                    className="p-5 rounded-2xl bg-[#F8F4EA] border border-[#E6DDCF] space-y-3"
                  >
                    <p className="text-xs font-medium text-[#30251F] flex items-center gap-1.5">
                      <Plus className="h-3.5 w-3.5 text-[#A77B55]" /> Add Activity to Timeline
                    </p>
                    <div className="grid sm:grid-cols-3 gap-2.5">
                      <Select
                        value={newDay}
                        onChange={(e) => setNewDay(Number(e.target.value))}
                      >
                        {Array.from({ length: trip.days }, (_, idx) => idx + 1).map((d) => (
                          <option key={d} value={d}>
                            Day {d}
                          </option>
                        ))}
                      </Select>
                      <Input
                        placeholder="Activity title (e.g. Doddabetta Peak)"
                        value={newTitle}
                        onChange={(e) => setNewTitle(e.target.value)}
                        className="sm:col-span-2"
                        required
                      />
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
                      <div>
                        <label className="block text-[11px] font-medium text-[#75675A] mb-1">
                          Start time
                        </label>
                        <Input
                          value={newStart}
                          onChange={(e) => setNewStart(e.target.value)}
                          placeholder="16:00"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-[#75675A] mb-1">
                          End time
                        </label>
                        <Input
                          value={newEnd}
                          onChange={(e) => setNewEnd(e.target.value)}
                          placeholder="17:30"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-[#75675A] mb-1">
                          Opening hours
                        </label>
                        <Input
                          value={newOpening}
                          onChange={(e) => setNewOpening(e.target.value)}
                          placeholder="08:00-18:00"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-[#75675A] mb-1">
                          Cost (₹)
                        </label>
                        <NumericInput
                          min={0}
                          fallback={0}
                          allowDecimal
                          value={newCost}
                          onValueChange={setNewCost}
                          placeholder="0"
                        />
                      </div>
                    </div>
                    <Button type="submit" size="sm" variant="primary">
                      Add & Re-validate Schedule
                    </Button>
                  </form>
                </CardContent>
              </Card>

              {/* Embedded Interactive Map */}
              <Card>
                <CardHeader className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E6DDCF]">
                  <div>
                    <SectionLabel>Spatial Route Atlas</SectionLabel>
                    <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                      Interactive Journey Map
                    </h3>
                  </div>
                  <div className="w-36">
                    <Select
                      value={mapDayFilter}
                      onChange={(e) => setMapDayFilter(e.target.value)}
                      aria-label="Filter map pins by day"
                    >
                      <option value="all">All Days</option>
                      {groupedDays.map((d) => (
                        <option key={d} value={String(d)}>
                          Day {d}
                        </option>
                      ))}
                    </Select>
                  </div>
                </CardHeader>
                <CardContent className="pt-5">
                  <TravelMapCanvas
                    pins={mapPins}
                    originLabel={trip.origin}
                    destinationLabel={trip.destination}
                    routeSegments={trip.is_multi_destination ? trip.route_segments : undefined}
                    stopMarkers={
                      trip.is_multi_destination && trip.stops_plan
                        ? trip.stops_plan.map((sp, i) => ({
                            id: `trip-stop-${sp.stop_index ?? i}`,
                            stopNumber: (sp.stop_index ?? i) + 1,
                            destination: sp.destination,
                            days: sp.days,
                            lat: sp.latitude,
                            lon: sp.longitude,
                            highlights: sp.top_attractions,
                          }))
                        : undefined
                    }
                  />
                </CardContent>
              </Card>
            </div>

            {/* Right Rail: Reality Checker + What-If Simulator + Feedback */}
            <div className="lg:col-span-5 space-y-6">
              {/* Travel Reality Checker */}
              <Card>
                <CardHeader className="flex flex-row items-center justify-between border-b border-[#E6DDCF]">
                  <div>
                    <SectionLabel>Feasibility Audit</SectionLabel>
                    <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                      Reality Checker
                    </h3>
                  </div>
                  <Button size="sm" variant="outline" onClick={handleRunRealityCheck}>
                    <RefreshCw className="h-3.5 w-3.5" /> Re-validate
                  </Button>
                </CardHeader>
                <CardContent className="pt-5 space-y-4">
                  <div className="flex items-center justify-between p-4 rounded-2xl bg-[#30251F] text-[#FFFCF5]">
                    <div>
                      <p className="text-[11px] uppercase tracking-[0.14em] text-[#D7CBBF]">
                        Overall Feasibility
                      </p>
                      <p className="type-metric text-3xl text-[#FFFCF5] mt-0.5">
                        {trip.reality_check?.overall_score ?? 90} / 100
                      </p>
                    </div>
                    <CheckCircle2 className="h-7 w-7 text-[#D8B491]" />
                  </div>

                  <div className="grid grid-cols-3 gap-2.5 text-center text-xs">
                    <div className="p-3 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF]">
                      <p className="text-[#75675A]">Budget</p>
                      <p className="font-medium text-[#30251F] mt-1">
                        {trip.reality_check?.budget_feasibility?.score ?? 100}%
                      </p>
                    </div>
                    <div className="p-3 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF]">
                      <p className="text-[#75675A]">Time</p>
                      <p className="font-medium text-[#30251F] mt-1">
                        {trip.reality_check?.time_feasibility?.score ?? 100}%
                      </p>
                    </div>
                    <div className="p-3 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF]">
                      <p className="text-[#75675A]">Geography</p>
                      <p className="font-medium text-[#30251F] mt-1">
                        {trip.reality_check?.geographical_feasibility?.score ?? 100}%
                      </p>
                    </div>
                  </div>

                  {trip.reality_check?.warnings?.length > 0 ? (
                    <div className="space-y-2">
                      <p className="text-xs font-medium text-[#8D613A]">
                        Detected Conflicts ({trip.reality_check.warnings.length})
                      </p>
                      {trip.reality_check.warnings.map((w, idx) => (
                        <div
                          key={idx}
                          className="p-3 rounded-xl bg-[#F7EFE4] border border-[#E6D3BC] text-xs text-[#744D2C]"
                        >
                          {w.message}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <StatusNotice
                      type="success"
                      message="Zero timing overlaps, opening-hour clashes, or transit bottlenecks."
                    />
                  )}

                  {trip.reality_check?.suggested_corrections?.length > 0 && (
                    <div className="space-y-1.5 text-xs text-[#75675A]">
                      <p className="font-medium text-[#30251F]">Recommended Corrections:</p>
                      {trip.reality_check.suggested_corrections.map((s, idx) => (
                        <p key={idx}>• {s}</p>
                      ))}
                    </div>
                  )}

                  <Link
                    href={`/reality-checker?tripId=${trip.id}`}
                    className="inline-block text-xs font-medium text-[#A77B55] hover:text-[#30251F]"
                  >
                    Open full Reality Checker workspace →
                  </Link>
                </CardContent>
              </Card>

              {/* Consolidated What-If Travel Simulator */}
              <Card id="what-if" className="scroll-mt-20">
                <CardHeader className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E6DDCF]">
                  <div>
                    <SectionLabel>Scenario Trade-Offs</SectionLabel>
                    <h3 className="font-editorial text-xl text-[#30251F] flex items-center gap-2 mt-0.5">
                      <FlaskConical className="h-4 w-4 text-[#A77B55]" />
                      What-If Simulator
                    </h3>
                  </div>
                  {simResult && (
                    <Badge variant={simResult.simulated.within_budget ? "olive" : "rose"}>
                      {simResult.simulated.within_budget ? "Within Cap" : "Exceeds Cap"}
                    </Badge>
                  )}
                </CardHeader>
                <CardContent className="pt-5 space-y-3 text-xs">
                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="block text-[#75675A] mb-1">Budget Delta (₹)</label>
                      <NumericInput
                        allowNegative
                        fallback={0}
                        placeholder="0"
                        value={simBudgetDelta}
                        onValueChange={setSimBudgetDelta}
                      />
                    </div>
                    <div>
                      <label className="block text-[#75675A] mb-1">Extra / Fewer Days</label>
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
                  <div className="grid grid-cols-2 gap-2.5 items-center">
                    <Select
                      value={simTransport}
                      onChange={(e) => setSimTransport(e.target.value)}
                    >
                      <option value="">Keep current corridor</option>
                      <option value="train">Rail (Express / Hill Rail)</option>
                      <option value="bus">Sleeper Coach (-22% fare)</option>
                      <option value="flight">Flight + Transfer (+160% fare)</option>
                    </Select>
                    <label className="flex items-center gap-2 text-[#30251F] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={simCloserHotel}
                        onChange={(e) => setSimCloserHotel(e.target.checked)}
                        className="accent-[#30251F]"
                      />
                      Closer central stay
                    </label>
                  </div>
                  <Button size="sm" variant="primary" className="w-full" onClick={handleRunWhatIf}>
                    <FlaskConical className="h-3.5 w-3.5" />
                    Run What-If Simulation
                  </Button>

                  {simResult && (
                    <div className="space-y-3 pt-1">
                      <div className="grid grid-cols-2 gap-2.5 tabular-nums">
                        <div className="p-3 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] space-y-1">
                          <span className="text-[10px] uppercase tracking-[0.14em] text-[#75675A]">
                            Original Baseline
                          </span>
                          <p className="type-metric text-lg text-[#30251F]">
                            {formatINR(simResult.original.total_estimated)}
                          </p>
                          <p className="text-[11px] text-[#75675A]">
                            {simResult.original.days}D · Rem {formatINR(simResult.original.remaining_budget)}
                          </p>
                        </div>
                        <div className="p-3 rounded-xl bg-[#30251F] text-[#FFFCF5] space-y-1">
                          <span className="text-[10px] uppercase tracking-[0.14em] text-[#D8B491]">
                            Simulated
                          </span>
                          <p className="type-metric text-lg text-[#FFFCF5]">
                            {formatINR(simResult.simulated.total_estimated)}
                          </p>
                          <p className="text-[11px] text-[#D7CBBF]">
                            {simResult.simulated.days}D · Rem {formatINR(simResult.simulated.remaining_budget)}
                          </p>
                        </div>
                      </div>
                      <div className="p-3 rounded-xl bg-[#F1EBDD]/70 border border-[#E6DDCF] space-y-1.5">
                        <div className="flex items-center justify-between">
                          <span className="font-medium text-[#30251F]">Estimated Cost Delta</span>
                          <span className="font-medium text-[#A77B55]">
                            {simResult.delta_estimated >= 0 ? "+" : ""}
                            {formatINR(simResult.delta_estimated)}
                          </span>
                        </div>
                        <div className="pt-1 border-t border-[#E6DDCF] space-y-1 text-[#75675A]">
                          {simResult.changes_applied.map((c, idx) => (
                            <p key={idx}>• {c}</p>
                          ))}
                        </div>
                      </div>
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Post-Trip Feedback & Hindsight Retain */}
              <Card>
                <CardHeader className="border-b border-[#E6DDCF]">
                  <div className="flex items-center gap-2">
                    <Star className="h-4 w-4 text-[#A77B55]" />
                    <h3 className="font-editorial text-xl text-[#30251F]">
                      Post-Trip Reflection → Hindsight
                    </h3>
                  </div>
                </CardHeader>
                <CardContent className="pt-5">
                  <form onSubmit={handleSubmitFeedback} className="space-y-3 text-xs">
                    <div>
                      <label className="block text-[#75675A] mb-1">Journey Rating</label>
                      <Select
                        value={fbRating}
                        onChange={(e) => setFbRating(Number(e.target.value))}
                      >
                        {[5, 4, 3, 2, 1].map((r) => (
                          <option key={r} value={r}>
                            {r} / 5 Stars
                          </option>
                        ))}
                      </Select>
                    </div>
                    <div>
                      <label className="block text-[#75675A] mb-1">Liked Aspects</label>
                      <Input value={fbLiked} onChange={(e) => setFbLiked(e.target.value)} />
                    </div>
                    <div>
                      <label className="block text-[#75675A] mb-1">Friction Points</label>
                      <Input value={fbDisliked} onChange={(e) => setFbDisliked(e.target.value)} />
                    </div>
                    <div className="grid grid-cols-2 gap-2 pt-1 text-[11px] text-[#30251F]">
                      <label className="flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={fbTransportOk}
                          onChange={(e) => setFbTransportOk(e.target.checked)}
                          className="accent-[#30251F]"
                        />
                        Transport satisfactory
                      </label>
                      <label className="flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={fbDurationOk}
                          onChange={(e) => setFbDurationOk(e.target.checked)}
                          className="accent-[#30251F]"
                        />
                        Duration acceptable
                      </label>
                      <label className="flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={fbFareOk}
                          onChange={(e) => setFbFareOk(e.target.checked)}
                          className="accent-[#30251F]"
                        />
                        Fare reasonable
                      </label>
                      <label className="flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={fbStayOk}
                          onChange={(e) => setFbStayOk(e.target.checked)}
                          className="accent-[#30251F]"
                        />
                        Stay suitable
                      </label>
                      <label className="flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={fbMatchedOk}
                          onChange={(e) => setFbMatchedOk(e.target.checked)}
                          className="accent-[#30251F]"
                        />
                        Matched preferences
                      </label>
                      <label className="flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={fbAgainOk}
                          onChange={(e) => setFbAgainOk(e.target.checked)}
                          className="accent-[#30251F]"
                        />
                        Would choose again
                      </label>
                    </div>
                    <div>
                      <label className="block text-[#75675A] mb-1">Journal Notes</label>
                      <Textarea
                        rows={2}
                        value={fbNotes}
                        onChange={(e) => setFbNotes(e.target.value)}
                        placeholder="e.g. Staying near Botanical Gardens saved daily cab rides..."
                      />
                    </div>
                    <Button type="submit" size="sm" variant="secondary" className="w-full">
                      <Brain className="h-3.5 w-3.5" /> Save & Retain in Hindsight
                    </Button>
                  </form>
                </CardContent>
              </Card>

              {/* Proactive Disruption Intelligence */}
              <Card>
                <CardHeader className="border-b border-[#E6DDCF]">
                  <SectionLabel>Proactive Risk Radar</SectionLabel>
                  <h3 className="font-editorial text-xl text-[#30251F] mt-0.5">
                    Proactive Disruption Intelligence ({proactiveAlerts.length})
                  </h3>
                </CardHeader>
                <CardContent className="pt-5 space-y-2.5 text-xs">
                  {proactiveAlerts.length === 0 ? (
                    <StatusNotice
                      type="success"
                      message="No weather, rail connection buffer, or stay proximity hazards flagged."
                    />
                  ) : (
                    proactiveAlerts.map((al) => (
                      <div
                        key={al.id}
                        className="p-3 rounded-xl bg-[#F7EFE4] border border-[#E6D3BC] space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[#30251F]">{al.title}</span>
                          <Badge variant={al.severity === "high" ? "rose" : "amber"} className="text-[10px]">
                            {al.severity}
                          </Badge>
                        </div>
                        <p className="text-[#75675A]">{al.description}</p>
                        <p className="text-[#5B6647] font-medium">Recommended: {al.recommendation}</p>
                        <div className="flex flex-wrap items-center justify-between gap-2 pt-1 no-print">
                          <Link
                            href={`/rescue?tripId=${trip.id}`}
                            className="inline-block text-[11px] font-medium text-[#A77B55] hover:underline"
                          >
                            Prepare Recovery Plan →
                          </Link>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={applyingAlertId === al.id || isOfflineCached}
                            onClick={() =>
                              handleApplyProactiveFix(
                                al as { id: string; disruption_type?: string; affected_day?: number }
                              )
                            }
                            className="h-7 text-[11px] px-2.5"
                          >
                            <CopilotIcon className="h-3 w-3" />
                            {applyingAlertId === al.id ? "Applying..." : "Apply Autonomous Fix"}
                          </Button>
                        </div>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>

              {/* Planned vs Actual Outcome Learning Engine */}
              {outcomeComp && (
                <Card>
                  <CardHeader className="border-b border-[#E6DDCF]">
                    <SectionLabel>Outcome Learning Engine</SectionLabel>
                    <h3 className="font-editorial text-xl text-[#30251F] mt-0.5">
                      Planned vs Actual Trip Outcome
                    </h3>
                  </CardHeader>
                  <CardContent className="pt-5 space-y-3 text-xs tabular-nums">
                    <div className="space-y-1.5">
                      {outcomeComp.rows.map((r) => (
                        <div
                          key={r.dimension}
                          className="p-2.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] flex items-center justify-between gap-2"
                        >
                          <div>
                            <p className="font-medium text-[#30251F]">{r.dimension}</p>
                            <p className="text-[11px] text-[#75675A]">
                              Planned: {r.planned_label}
                            </p>
                          </div>
                          <div className="text-right">
                            <p className="font-semibold text-[#30251F]">{r.actual_label}</p>
                            {r.has_actual && r.variance !== 0 && (
                              <p
                                className={`text-[11px] ${
                                  r.variance > 0 ? "text-[#8F4133]" : "text-[#5B6647]"
                                }`}
                              >
                                {r.variance > 0 ? `+${r.variance}` : r.variance} variance
                              </p>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                    <div className="p-3 rounded-xl bg-[#EEF0E6]/70 border border-[#D6DAC9] space-y-1">
                      {outcomeComp.insights.map((ins, i) => (
                        <p key={i} className="text-[#454E35]">
                          • {ins}
                        </p>
                      ))}
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className="w-full"
                      disabled={learningOutcome}
                      onClick={handleLearnFromOutcome}
                    >
                      <Brain className="h-3.5 w-3.5" />
                      {learningOutcome ? "Calibrating Digital Twin..." : "Retain Planned-vs-Actual Lesson → Hindsight"}
                    </Button>
                  </CardContent>
                </Card>
              )}

              {/* Section 2E: Pre-Departure & Execution Readiness Checklist */}
              {(() => {
                const tr = trip.recommended_transport || {};
                const stay = (trip as unknown as { recommended_accommodation?: { name?: string } })
                  .recommended_accommodation;
                const checkItems = [
                  {
                    id: "boarding",
                    label: `Confirm ${tr.train_name || tr.airline_name || tr.mode || "transit"} boarding (${tr.departure_time || "check schedule"})`,
                  },
                  {
                    id: "stay",
                    label: `Verify check-in window & address at ${stay?.name || trip.destination + " Stay"}`,
                  },
                  {
                    id: "offline",
                    label: "Download .ICS calendar & verify Offline Pocket Pass helplines",
                  },
                  {
                    id: "weather",
                    label:
                      proactiveAlerts.length > 0
                        ? `Review ${proactiveAlerts.length} proactive weather/buffer alert(s)`
                        : "Confirm weather forecast & rain backup readiness",
                  },
                  {
                    id: "ids",
                    label: "Pack photo IDs, ticket PNR/confirmation & emergency reserve",
                  },
                ];
                const doneCount = checkItems.filter((c) => prepChecks[c.id]).length;
                return (
                  <Card className="no-print">
                    <CardHeader className="border-b border-[#E6DDCF] flex flex-row items-center justify-between gap-2">
                      <div>
                        <SectionLabel>Execution Companion</SectionLabel>
                        <h3 className="font-editorial text-xl text-[#30251F] mt-0.5">
                          Pre-Departure &amp; In-Trip Checklist
                        </h3>
                      </div>
                      <Badge variant={doneCount === checkItems.length ? "olive" : "default"}>
                        {doneCount}/{checkItems.length} Ready
                      </Badge>
                    </CardHeader>
                    <CardContent className="pt-4 space-y-2 text-xs">
                      {checkItems.map((item) => {
                        const checked = Boolean(prepChecks[item.id]);
                        return (
                          <label
                            key={item.id}
                            className={`flex items-start gap-2.5 p-2.5 rounded-xl border cursor-pointer transition-colors ${
                              checked
                                ? "bg-[#EEF0E6]/80 border-[#D6DAC9] text-[#454E35]"
                                : "bg-[#F8F4EA] border-[#E6DDCF] text-[#30251F]"
                            }`}
                          >
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() => togglePrepCheck(item.id)}
                              className="mt-0.5 accent-[#5B6647]"
                            />
                            <span className={checked ? "line-through opacity-80" : ""}>
                              {item.label}
                            </span>
                          </label>
                        );
                      })}
                    </CardContent>
                  </Card>
                );
              })()}
            </div>
          </div>

          {/* Destination Research, Highlights & Itinerary Coverage Report */}
          {(() => {
            const cov = trip.coverage_report;
            const research = trip.destination_research;
            const highlights = cov?.destination_highlights || [];
            const otherPlaces = cov?.other_worth_considering || [];
            const includedList = cov?.important_places_considered?.included || [];
            const excludedList = cov?.important_places_considered?.excluded || [];
            const unverifiedList = cov?.unverified_rejected || [];
            const why = cov?.why_these_places;
            const tierLabels: Record<string, string> = {
              must_visit: "Must-Visit",
              highly_recommended: "Highly Recommended",
              hidden_gem: "Hidden Gem",
              seasonal: "Seasonal",
              accessibility_caution: "Access Caution",
              optional: "Optional",
            };

            if (!cov || (!highlights.length && !includedList.length && !excludedList.length)) {
              return (
                <Card className="p-6 flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <SectionLabel>Destination Intelligence</SectionLabel>
                    <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                      Research {trip.destination} Attractions &amp; Coverage
                    </h3>
                    <p className="text-xs text-[#75675A] mt-1">
                      Discover regional highlights, visitor experience signals, and missing places for this saved journey.
                    </p>
                  </div>
                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    disabled={refreshingResearch}
                    onClick={() => handleRefreshDestinationResearch(true)}
                  >
                    <Compass className="h-3.5 w-3.5" />
                    {refreshingResearch ? "Researching..." : "Run Live Destination Research"}
                  </Button>
                </Card>
              );
            }

            return (
              <div className="space-y-6 pt-2">
                {/* 1. Destination Highlights & Places You Shouldn't Miss */}
                <Card>
                  <CardHeader className="flex flex-wrap items-center justify-between gap-3 border-b border-[#D5C5AA]/75">
                    <div>
                      <SectionLabel>Researched Regional Highlights</SectionLabel>
                      <h3 className="type-card-heading text-[#30251F] mt-1 flex items-center gap-2">
                        <Sparkles className="h-4 w-4 text-[#A77B55]" />
                        Destination Highlights &amp; Places You Shouldn&apos;t Miss
                      </h3>
                      <p className="text-xs text-[#75675A] mt-1">
                        {research?.overview
                          ? `${research.overview.slice(0, 190)}${research.overview.length > 190 ? "..." : ""}`
                          : `Verified regional attractions across ${trip.destination} and nearby corridors.`}
                      </p>
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={refreshingResearch}
                      onClick={() => handleRefreshDestinationResearch(true)}
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      {refreshingResearch ? "Refreshing..." : "Refresh Research"}
                    </Button>
                  </CardHeader>

                  <CardContent className="pt-5 grid md:grid-cols-2 gap-4">
                    {highlights.map((attr) => {
                      const chosenDay =
                        addTargetDayByPlace[attr.name] ??
                        attr.suggested_day ??
                        Math.min(trip.days, trip.days >= 3 ? 2 : 1);
                      const isIncluded = Boolean(attr.included_in_itinerary || attr.scheduled_day);

                      return (
                        <div
                          key={attr.name}
                          className="p-4 rounded-2xl bg-[#FFFCF5] border border-[#E6DDCF] flex flex-col justify-between gap-3"
                        >
                          <div className="space-y-2">
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0">
                                <p className="font-semibold text-[15px] text-[#30251F] leading-snug">
                                  {attr.name}
                                </p>
                                <div className="flex flex-wrap items-center gap-1.5 mt-1">
                                  <Badge
                                    variant={
                                      attr.importance_tier === "must_visit"
                                        ? "espresso"
                                        : attr.importance_tier === "hidden_gem"
                                        ? "olive"
                                        : "amber"
                                    }
                                    className="text-[10px]"
                                  >
                                    {tierLabels[attr.importance_tier || "optional"] || "Recommended"}
                                  </Badge>
                                  {attr.category && (
                                    <Badge variant="default" className="text-[10px]">
                                      {formatCategoryLabel(attr.category)}
                                    </Badge>
                                  )}
                                  {isIncluded && (
                                    <Badge variant="olive" className="text-[10px]">
                                      In Day {attr.scheduled_day || "Schedule"}
                                    </Badge>
                                  )}
                                </div>
                              </div>

                              <div className="text-right shrink-0 text-xs tabular-nums">
                                {attr.rating !== null && attr.rating !== undefined ? (
                                  <span className="font-semibold text-[#30251F]">
                                    ★ {attr.rating}
                                    {attr.review_count ? ` (${attr.review_count.toLocaleString()})` : ""}
                                  </span>
                                ) : (
                                  <span className="text-[11px] text-[#75675A]">
                                    Ratings unavailable
                                  </span>
                                )}
                              </div>
                            </div>

                            <p className="text-xs text-[#75675A] leading-relaxed">
                              {attr.recommendation_explanation || attr.description}
                            </p>

                            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[#75675A] tabular-nums">
                              {formatDurationMinutes(attr.duration_mins) && (
                                <span>Visit ~{formatDurationMinutes(attr.duration_mins)}</span>
                              )}
                              {attr.distance_from_center_km !== null &&
                                attr.distance_from_center_km !== undefined && (
                                  <span>· {attr.distance_from_center_km} km from center</span>
                                )}
                              <span>· Popularity {attr.popularity_score ?? "—"}</span>
                              <span>· Suitability {attr.personal_suitability_score ?? "—"}</span>
                              {!isIncluded && (
                                <span className="font-semibold text-[#8D613A]">
                                  · Est. if added:{" "}
                                  {attr.cost_inr && attr.cost_inr > 0
                                    ? `+${formatINR(attr.cost_inr * trip.travellers_count)} entry`
                                    : "Free entry"}
                                  {attr.distance_from_center_km && attr.distance_from_center_km > 1.2
                                    ? ` + ~${formatINR(Math.round(Math.max(80, attr.distance_from_center_km * 35)))} local ride`
                                    : ""}
                                </span>
                              )}
                            </div>
                          </div>

                          <div className="pt-2.5 border-t border-[#E6DDCF]/70 flex flex-wrap items-center justify-between gap-2 text-xs">
                            <div className="flex items-center gap-2 text-[11px] text-[#75675A]">
                              <span>Source: {attr.source_name || "Travel Research"}</span>
                              {attr.source_url && (
                                <a
                                  href={attr.source_url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="inline-flex items-center gap-0.5 text-[#A77B55] hover:underline"
                                >
                                  Verify <ExternalLink className="h-2.5 w-2.5" />
                                </a>
                              )}
                            </div>

                            {!isIncluded && (
                              <div className="flex items-center gap-1.5">
                                <select
                                  value={chosenDay}
                                  onChange={(e) =>
                                    setAddTargetDayByPlace((prev) => ({
                                      ...prev,
                                      [attr.name]: Number(e.target.value),
                                    }))
                                  }
                                  aria-label={`Select day for ${attr.name}`}
                                  className="h-7 px-2 rounded-lg border border-[#D5C5AA] bg-[#F8F4EA] text-[11px] text-[#30251F]"
                                >
                                  {Array.from({ length: trip.days }, (_, idx) => idx + 1).map((d) => (
                                    <option key={d} value={d}>
                                      Day {d}
                                    </option>
                                  ))}
                                </select>
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  onClick={() => handleAddResearchedAttraction(attr)}
                                >
                                  <Plus className="h-3 w-3" /> Add
                                </Button>
                              </div>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </CardContent>
                </Card>

                {/* 2. "Why these places?" & "Important places considered" */}
                <div className="grid lg:grid-cols-12 gap-6 items-start">
                  <Card surface="cream" className="lg:col-span-5 p-6 space-y-4">
                    <div>
                      <SectionLabel>Transparent Ranking</SectionLabel>
                      <h3 className="font-editorial text-2xl text-[#30251F] mt-1 flex items-center gap-2">
                        <Info className="h-4 w-4 text-[#A77B55]" />
                        Why these places?
                      </h3>
                    </div>

                    <div className="space-y-2 text-xs text-[#30251F] leading-relaxed">
                      {(why?.factors || []).map((factor, idx) => (
                        <p key={idx} className="flex items-start gap-2">
                          <span className="text-[#A77B55] font-bold">•</span>
                          <span>{factor}</span>
                        </p>
                      ))}
                    </div>

                    {research?.nearby_circuits && research.nearby_circuits.length > 0 && (
                      <div className="pt-3 border-t border-[#D5C5AA]">
                        <p className="text-[11px] uppercase tracking-[0.14em] text-[#75675A] mb-1.5">
                          Surrounding Circuits Considered
                        </p>
                        <div className="flex flex-wrap gap-1.5">
                          {research.nearby_circuits.map((circ) => (
                            <Badge key={circ} variant="default" className="text-[10px]">
                              {circ}
                            </Badge>
                          ))}
                        </div>
                      </div>
                    )}

                    {research?.provider_status && research.provider_status.length > 0 && (
                      <div className="pt-3 border-t border-[#D5C5AA] space-y-1.5 text-[11px]">
                        <p className="uppercase tracking-[0.14em] text-[#75675A]">
                          Source Provenance &amp; Status
                        </p>
                        {research.provider_status.map((ps, idx) => (
                          <div
                            key={idx}
                            className="flex items-center justify-between gap-2 text-[#75675A]"
                          >
                            <span className="font-medium text-[#30251F]">{ps.provider}</span>
                            <span>
                              {ps.status === "live" || ps.status === "openai" || ps.status === "azure_openai"
                                ? `${ps.candidates_found ?? 0} found · Live`
                                : ps.status === "not_configured"
                                ? "Unavailable (no API key)"
                                : ps.status}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </Card>

                  <Card className="lg:col-span-7">
                    <CardHeader className="border-b border-[#D5C5AA]/75 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <SectionLabel>Destination Coverage Audit</SectionLabel>
                          <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                            Important places considered
                          </h3>
                        </div>
                        <div className="flex flex-wrap gap-1.5 text-xs">
                          {(
                            [
                              ["excluded", `Not included (${excludedList.length})`],
                              ["included", `Included (${includedList.length})`],
                              ["unverified", `Unverified rejected (${unverifiedList.length})`],
                            ] as const
                          ).map(([tabKey, label]) => (
                            <button
                              key={tabKey}
                              type="button"
                              onClick={() => setCoverageTab(tabKey)}
                              className={`px-3 py-1 rounded-full border cursor-pointer transition-colors ${
                                coverageTab === tabKey
                                  ? "bg-[#30251F] text-[#FFFCF5] border-[#30251F]"
                                  : "bg-[#F8F4EA] text-[#75675A] border-[#D5C5AA] hover:text-[#30251F]"
                              }`}
                            >
                              {label}
                            </button>
                          ))}
                        </div>
                      </div>

                      <div className="grid grid-cols-4 gap-2 text-center text-xs tabular-nums">
                        <div className="p-2.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF]">
                          <span className="text-[11px] text-[#75675A] block">Verified</span>
                          <span className="font-semibold text-[#30251F]">
                            {cov.total_verified_discovered ?? 0}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF]">
                          <span className="text-[11px] text-[#75675A] block">Must-Visit</span>
                          <span className="font-semibold text-[#30251F]">
                            {cov.must_visit_included ?? 0}/{cov.must_visit_identified ?? 0}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF]">
                          <span className="text-[11px] text-[#75675A] block">Excluded</span>
                          <span className="font-semibold text-[#8D613A]">
                            {cov.excluded_count ?? 0}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF]">
                          <span className="text-[11px] text-[#75675A] block">Rejected</span>
                          <span className="font-semibold text-[#75675A]">
                            {cov.unverified_rejected_count ?? 0}
                          </span>
                        </div>
                      </div>
                    </CardHeader>

                    <CardContent className="pt-5 space-y-2.5 text-xs max-h-[420px] overflow-y-auto">
                      {coverageTab === "excluded" &&
                        (excludedList.length === 0 ? (
                          <p className="text-[#75675A]">
                            All discovered important attractions are included in your schedule.
                          </p>
                        ) : (
                          excludedList.map((ex) => (
                            <div
                              key={ex.name}
                              className="p-3.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] flex items-start justify-between gap-3"
                            >
                              <div className="space-y-1 min-w-0">
                                <div className="flex flex-wrap items-center gap-2">
                                  <p className="font-semibold text-[#30251F]">{ex.name}</p>
                                  <Badge variant="amber" className="text-[10px] capitalize">
                                    {(ex.exclusion_code || "excluded").replace(/_/g, " ")}
                                  </Badge>
                                  {ex.distance_from_center_km !== null &&
                                    ex.distance_from_center_km !== undefined && (
                                      <span className="text-[11px] text-[#75675A]">
                                        {ex.distance_from_center_km} km
                                      </span>
                                    )}
                                </div>
                                <p className="text-[#75675A] leading-relaxed">
                                  {ex.exclusion_reason}
                                </p>
                              </div>
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                className="shrink-0"
                                onClick={() => handleAddResearchedAttraction(ex)}
                              >
                                <Plus className="h-3 w-3" /> Add Day{" "}
                                {ex.suggested_day ?? Math.min(trip.days, 2)}
                              </Button>
                            </div>
                          ))
                        ))}

                      {coverageTab === "included" &&
                        includedList.map((inc) => (
                          <div
                            key={inc.name}
                            className="p-3.5 rounded-xl bg-[#EEF0E6]/60 border border-[#D6DAC9] flex items-center justify-between gap-3"
                          >
                            <div className="min-w-0">
                              <p className="font-semibold text-[#30251F]">
                                {inc.name}{" "}
                                <span className="font-normal text-[#5B6647]">
                                  · Day {inc.scheduled_day}
                                </span>
                              </p>
                              <p className="text-[#75675A] mt-0.5 truncate">
                                {inc.recommendation_explanation || inc.description}
                              </p>
                            </div>
                            <span className="text-[11px] text-[#75675A] shrink-0">
                              {inc.source_name}
                            </span>
                          </div>
                        ))}

                      {coverageTab === "unverified" &&
                        (unverifiedList.length === 0 ? (
                          <p className="text-[#75675A]">
                            No unverified suggestions were filtered out on this run.
                          </p>
                        ) : (
                          unverifiedList.map((rej, idx) => (
                            <div
                              key={`${rej.name}-${idx}`}
                              className="p-3.5 rounded-xl bg-[#F7EFE4] border border-[#E6D3BC] space-y-1"
                            >
                              <p className="font-semibold text-[#30251F]">{rej.name}</p>
                              <p className="text-[#744D2C]">{rej.reason}</p>
                            </div>
                          ))
                        ))}
                    </CardContent>
                  </Card>
                </div>

                {/* 3. Other places worth considering */}
                {otherPlaces.length > 0 && (
                  <Card>
                    <CardHeader className="border-b border-[#D5C5AA]/75">
                      <SectionLabel>Additional Verified Options</SectionLabel>
                      <h3 className="type-card-heading text-[#30251F] mt-1">
                        Other places worth considering
                      </h3>
                      <p className="text-xs text-[#75675A] mt-1">
                        Researched regional attractions, hidden gems, and day-trip circuits not yet in your schedule. Add any place to recalculate feasibility automatically.
                      </p>
                    </CardHeader>
                    <CardContent className="pt-5 grid sm:grid-cols-2 lg:grid-cols-3 gap-3.5 text-xs">
                      {otherPlaces.map((pl) => (
                        <div
                          key={pl.name}
                          className="p-4 rounded-xl bg-[#F1EBDD]/70 border border-[#D5C5AA]/75 flex flex-col justify-between gap-2.5"
                        >
                          <div className="space-y-1">
                            <div className="flex items-start justify-between gap-2">
                              <p className="font-semibold text-sm text-[#30251F] leading-snug">
                                {pl.name}
                              </p>
                              {pl.distance_from_center_km !== null &&
                                pl.distance_from_center_km !== undefined && (
                                  <span className="text-[11px] text-[#75675A] shrink-0">
                                    {pl.distance_from_center_km} km
                                  </span>
                                )}
                            </div>
                            <p className="text-[#75675A] leading-relaxed line-clamp-2">
                              {pl.description || pl.exclusion_reason}
                            </p>
                            <p className="text-[11px] text-[#8D613A]">
                              {pl.exclusion_reason}
                            </p>
                          </div>

                          <div className="pt-2 border-t border-[#D5C5AA]/60 flex items-center justify-between gap-2">
                            <span className="text-[11px] text-[#75675A]">
                              {pl.source_name || "Travel Guide"}
                            </span>
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              onClick={() => handleAddResearchedAttraction(pl)}
                            >
                              <Plus className="h-3 w-3" /> Add to Day{" "}
                              {pl.suggested_day ?? Math.min(trip.days, 2)}
                            </Button>
                          </div>
                        </div>
                      ))}
                    </CardContent>
                  </Card>
                )}
              </div>
            );
          })()}

          {/* Offline Cache Status Strip */}
          {offlineSavedAt && (
            <div className="no-print p-3 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] flex flex-wrap items-center justify-between gap-2 text-xs text-[#75675A]">
              <span className="flex items-center gap-1.5">
                <CalendarIcon className="h-3.5 w-3.5 text-[#A77B55]" />
                {isOfflineCached
                  ? `Offline Pocket Mode active · loaded local snapshot saved ${new Date(offlineSavedAt).toLocaleString()}`
                  : `Offline Pocket Pass synced locally (${new Date(offlineSavedAt).toLocaleTimeString()})`}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleDownloadIcs}
                  className="text-[#30251F] font-medium hover:underline"
                >
                  Download .ICS
                </button>
                <span>·</span>
                <button
                  type="button"
                  onClick={() => setShowPocketPass(true)}
                  className="text-[#A77B55] font-medium hover:underline"
                >
                  Open Emergency Pocket Pass →
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Offline Emergency Pocket Rescue Pass & Print Modal (Portaled outside AppShell transform) */}
      {trip &&
        showPocketPass &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Offline Emergency Pocket Rescue Pass"
            onClick={(e) => {
              if (e.target === e.currentTarget) setShowPocketPass(false);
            }}
            className="pocket-pass-portal-root fixed inset-0 z-50 bg-[#30251F]/55 backdrop-blur-xs flex items-center justify-center p-4"
          >
            <div className="print-pass-surface bg-[#FFFCF5] border border-[#D5C5AA] rounded-2xl max-w-3xl w-full max-h-[88vh] overflow-y-auto shadow-2xl p-6 space-y-5 text-xs text-[#30251F]">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#E6DDCF] pb-4">
                <div>
                  <SectionLabel>Offline Emergency Pocket Pass</SectionLabel>
                  <h2 className="font-editorial text-2xl text-[#30251F] mt-1">
                    {trip.title}
                  </h2>
                  <p className="text-[#75675A] mt-0.5">
                    {trip.origin} → {trip.destination} · {trip.start_date} to {trip.end_date} ({trip.days} days · {trip.travellers_count} travellers)
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2 no-print">
                  <Button type="button" size="sm" variant="outline" onClick={handleDownloadIcs}>
                    <DownloadIcon className="h-3.5 w-3.5" /> .ICS
                  </Button>
                  <Button type="button" size="sm" variant="primary" onClick={() => window.print()}>
                    <PrinterIcon className="h-3.5 w-3.5" /> Print / PDF
                  </Button>
                  <Button type="button" size="sm" variant="outline" onClick={() => setShowPocketPass(false)}>
                    Close
                  </Button>
                </div>
              </div>

              {(() => {
                const stay = (trip as unknown as { recommended_accommodation?: Record<string, unknown> })
                  .recommended_accommodation || {};
                const tr = trip.recommended_transport || {};
                const carrier = tr.train_name || tr.airline_name || tr.mode || "Planned Transit";
                const code = tr.train_number || tr.flight_number || "";
                const fromPt = tr.origin_station || tr.departure_airport || trip.origin;
                const toPt = tr.destination_station || tr.arrival_airport || trip.destination;
                return (
                  <div className="grid sm:grid-cols-2 gap-3">
                    <div className="p-3.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] space-y-1">
                      <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-[#8D613A]">
                        Primary Stay Anchor
                      </p>
                      <p className="font-semibold text-sm text-[#30251F]">
                        {String(stay.name || `${trip.destination} Central Stay`)}
                      </p>
                      <p className="text-[#75675A]">
                        Area: {String(stay.location || trip.destination)}
                      </p>
                      <p className="text-[#5D534A]">
                        Station/Hub: {stay.distance_to_station_km !== undefined ? `${stay.distance_to_station_km} km` : "Local"} · Sightseeing: {stay.distance_to_attractions_km !== undefined ? `${stay.distance_to_attractions_km} km` : "Central"}
                      </p>
                      {Boolean(stay.cancellation_policy) && (
                        <p className="text-[11px] text-[#5B6647]">
                          {String(stay.cancellation_policy)}
                        </p>
                      )}
                    </div>

                    <div className="p-3.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] space-y-1">
                      <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-[#8D613A]">
                        Primary Corridor &amp; Carrier
                      </p>
                      <p className="font-semibold text-sm text-[#30251F]">
                        {carrier} {code ? `(${code})` : ""}
                      </p>
                      <p className="text-[#75675A]">
                        {fromPt} → {toPt}
                      </p>
                      {(tr.departure_time || tr.arrival_time) && (
                        <p className="text-[#5D534A]">
                          Schedule: {tr.departure_time || "—"} → {tr.arrival_time || "—"} {tr.duration_label ? `(${tr.duration_label})` : ""}
                        </p>
                      )}
                      <p className="text-[11px] text-[#75675A]">
                        {tr.availability_status || "Carry digital ID & booking reference."}
                      </p>
                    </div>
                  </div>
                );
              })()}

              <div className="p-3.5 rounded-xl bg-[#F7EFE4] border border-[#E6D3BC] space-y-2">
                <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-[#8F4133]">
                  Verified Emergency &amp; Rescue Helplines (Cached Offline)
                </p>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 tabular-nums">
                  <div className="p-2 rounded-lg bg-[#FFFCF5] border border-[#E6DDCF]">
                    <p className="font-bold text-sm text-[#8F4133]">112</p>
                    <p className="text-[11px] text-[#5D534A]">National Emergency</p>
                  </div>
                  <div className="p-2 rounded-lg bg-[#FFFCF5] border border-[#E6DDCF]">
                    <p className="font-bold text-sm text-[#8F4133]">108</p>
                    <p className="text-[11px] text-[#5D534A]">Ambulance / Medical</p>
                  </div>
                  <div className="p-2 rounded-lg bg-[#FFFCF5] border border-[#E6DDCF]">
                    <p className="font-bold text-sm text-[#30251F]">139</p>
                    <p className="text-[11px] text-[#5D534A]">RailMadad / PNR Help</p>
                  </div>
                  <div className="p-2 rounded-lg bg-[#FFFCF5] border border-[#E6DDCF]">
                    <p className="font-bold text-sm text-[#30251F]">1363</p>
                    <p className="text-[11px] text-[#5D534A]">24x7 Tourist Helpline</p>
                  </div>
                </div>
              </div>

              <div className="space-y-2">
                <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-[#75675A]">
                  Day-by-Day Pocket Sequence ({trip.itinerary_items.length} stops)
                </p>
                <div className="divide-y divide-[#E6DDCF] border border-[#E6DDCF] rounded-xl bg-[#FFFCF5]">
                  {trip.itinerary_items.map((item) => (
                    <div key={item.id} className="px-3 py-2 flex items-center justify-between gap-3">
                      <div>
                        <span className="font-semibold text-[#A77B55] mr-2">
                          Day {item.day_number} · {item.start_time}–{item.end_time}
                        </span>
                        <span className="font-medium text-[#30251F]">{item.title}</span>
                        <span className="text-[#75675A] ml-2">({item.location_name})</span>
                      </div>
                      <span className="text-[11px] uppercase tracking-wider text-[#5D534A] shrink-0">
                        {item.status || "planned"}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>,
          document.body
        )}
    </AppShell>
  );
}
