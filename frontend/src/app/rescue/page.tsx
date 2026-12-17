"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  BellRing,
  Brain,
  CheckCircle2,
  Clock,
  Plane,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Ticket,
  Train,
  Trash2,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  Input,
  NumericInput,
  SectionLabel,
  Select,
  StatusNotice,
  Textarea,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { dedupeTripsForSelector, formatINR, formatTripOptionLabel } from "@/lib/utils";

interface TripOption {
  id: number;
  title: string;
  origin?: string;
  destination?: string;
  start_date?: string;
  days?: number;
  status?: string;
}

interface BookedTicketItem {
  id: number;
  trip_id: number | null;
  trip_title?: string | null;
  mode: "train" | "flight" | "bus" | "hotel";
  carrier_name: string;
  service_number: string;
  booking_ref: string;
  origin_station: string;
  destination_station: string;
  travel_date: string;
  scheduled_departure: string;
  scheduled_arrival: string;
  seat_or_class: string;
  ticket_cost: number;
  booking_status: "confirmed" | "delayed" | "cancelled";
  delay_minutes: number;
  delay_reason: string;
  delay_source: string;
  is_simulated_delay: boolean;
  disruption_id: number | null;
  last_checked_at?: string | null;
}

interface RecoveryPlan {
  id: number;
  strategy_name: string;
  summary: string;
  additional_cost: number;
  time_impact_mins: number;
  convenience_score: number;
  transfers_count: number;
  preference_match_score: number;
  weighted_score?: number;
  feasible?: boolean;
  within_budget?: boolean;
  budget_guard_reason?: string | null;
  score_breakdown?: {
    formula?: string;
    weighted_score?: number;
    time_suitability?: number;
    budget_suitability?: number;
    convenience?: number;
    preference_match?: number;
    within_budget?: boolean;
    feasible?: boolean;
    hard_budget_cap?: number | null;
    projected_total_spend?: number | null;
  };
  itinerary_impact?: string;
  actions?: Array<{ type: string; detail: string }>;
  memory_reasons: string[];
  is_recommended: boolean;
  is_selected: boolean;
}

interface DisruptionItem {
  id: number;
  trip_id: number;
  disruption_type: string;
  title: string;
  description: string;
  delay_minutes: number;
  extra_cost_estimate: number;
  affected_day: number;
  is_simulated: boolean;
  alert_source: string;
  severity: string;
  status: string;
  impact_analysis: {
    affected_rail?: {
      train_name?: string;
      delay_minutes?: number;
      connection_broken?: boolean;
      note?: string;
    };
    affected_hotel?: { hotel?: string; impact?: string };
    affected_activities?: Array<{
      id: number;
      title: string;
      original_time: string;
      impact: string;
    }>;
    budget_impact?: {
      projected_remaining_budget?: number;
      estimated_extra_cost?: number;
    };
    onward_arrangements?: string[];
  };
  recalled_memories: Array<{ text: string; type?: string }>;
  recovery_plans: RecoveryPlan[];
}

function RescueContent() {
  const searchParams = useSearchParams();
  const focusDisruptionId = searchParams.get("disruptionId");
  const [trips, setTrips] = useState<TripOption[]>([]);
  const [selectedTripId, setSelectedTripId] = useState<string>("");
  const [disruptions, setDisruptions] = useState<DisruptionItem[]>([]);
  const [matrixViewIds, setMatrixViewIds] = useState<Record<number, boolean>>({});

  const [disruptionType, setDisruptionType] = useState("train_delay");
  const [title, setTitle] = useState("Sabari Express delayed by 160 mins");
  const [description, setDescription] = useState(
    "Inbound train delayed near Erode Junction, breaking the Mettupalayam Nilgiri Toy Train connection and delaying Day 1 check-in."
  );
  const [delayMinutes, setDelayMinutes] = useState(160);
  const [extraCost, setExtraCost] = useState(1800);
  const [affectedDay, setAffectedDay] = useState(1);
  const [loading, setLoading] = useState(false);
  const [selectingPlanId, setSelectingPlanId] = useState<number | null>(null);
  const [bookedTickets, setBookedTickets] = useState<BookedTicketItem[]>([]);
  const [checkingDelays, setCheckingDelays] = useState(false);
  const [bookingTicketBusy, setBookingTicketBusy] = useState(false);
  const [ticketSignalingId, setTicketSignalingId] = useState<number | null>(null);
  const [showAddTicketForm, setShowAddTicketForm] = useState(false);
  const [tkMode, setTkMode] = useState<"train" | "flight" | "bus" | "hotel">("train");
  const [tkCarrier, setTkCarrier] = useState("");
  const [tkServiceNo, setTkServiceNo] = useState("");
  const [tkRef, setTkRef] = useState("");
  const [tkCost, setTkCost] = useState(1800);
  const [notifPerm, setNotifPerm] = useState<string>("default");
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const loadBookings = useCallback(async () => {
    try {
      const res = await apiRequest<{ tickets: BookedTicketItem[] }>("/api/bookings");
      setBookedTickets(res.tickets || []);
    } catch {
      // Non-blocking on initial render
    }
  }, []);

  const loadDisruptions = useCallback(async () => {
    try {
      const res = await apiRequest<{ disruptions: DisruptionItem[] }>("/api/disruptions");
      setDisruptions(res.disruptions);
      if (focusDisruptionId) {
        const numId = Number(focusDisruptionId);
        if (!Number.isNaN(numId)) {
          setMatrixViewIds((prev) => ({ ...prev, [numId]: true }));
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load disruptions.");
    }
  }, [focusDisruptionId]);

  useEffect(() => {
    apiRequest<{ trips: TripOption[] }>("/api/trips")
      .then((res) => {
        const paramId = searchParams.get("tripId");
        const unique = dedupeTripsForSelector(res.trips || [], paramId, "exact");
        setTrips(unique);
        if (paramId) setSelectedTripId(paramId);
        else if (unique.length > 0) setSelectedTripId(String(unique[0].id));
      })
      .catch(() => {});
    loadDisruptions();
    loadBookings();
    if (typeof window !== "undefined" && "Notification" in window) {
      setNotifPerm(window.Notification.permission);
    }
  }, [searchParams, loadDisruptions, loadBookings]);

  const notifyBrowserIfPermitted = (heading: string, bodyText: string) => {
    if (
      typeof window !== "undefined" &&
      "Notification" in window &&
      window.Notification.permission === "granted"
    ) {
      try {
        new window.Notification(heading, { body: bodyText });
      } catch {
        // Ignore browser notification errors in restricted panes
      }
    }
  };

  const handleRequestBrowserAlerts = async () => {
    if (typeof window === "undefined" || !("Notification" in window)) {
      setError("Browser push notifications are unavailable here; in-app alerts remain active.");
      return;
    }
    const res = await window.Notification.requestPermission();
    setNotifPerm(res);
    if (res === "granted") {
      setToast("Browser delay alerts enabled — newly detected delays will notify you here too.");
    }
  };

  const handleQuickTrackRecommendedTicket = async () => {
    if (!selectedTripId) {
      setError("Create or select a planned trip first.");
      return;
    }
    setBookingTicketBusy(true);
    setError(null);
    setToast(null);
    try {
      const res = await apiRequest<{ ticket: BookedTicketItem; monitor?: { newly_alerted?: BookedTicketItem[] } }>(
        `/api/trips/${selectedTripId}/bookings`,
        {
          method: "POST",
          body: JSON.stringify({
            use_recommended: true,
            mode: tkMode,
            booking_ref: tkRef.trim(),
          }),
        }
      );
      setTkRef("");
      await Promise.all([loadBookings(), loadDisruptions()]);
      const newlyAlerted = res.monitor?.newly_alerted || [];
      if (newlyAlerted.length > 0) {
        notifyBrowserIfPermitted(
          "TripMind Ticket Alert",
          `${res.ticket.carrier_name} flagged with a delay advisory — recovery options ready.`
        );
      }
      setToast(
        `Ticket "${res.ticket.carrier_name}" saved to Delay Monitor — TripMind will alert you if delays occur.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add ticket to monitor.");
    } finally {
      setBookingTicketBusy(false);
    }
  };

  const handleAddCustomTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedTripId) {
      setError("Select a planned trip first.");
      return;
    }
    if (tkCarrier.trim().length < 2) {
      setError("Carrier / train / airline name must be at least 2 characters.");
      return;
    }
    setBookingTicketBusy(true);
    setError(null);
    try {
      const res = await apiRequest<{ ticket: BookedTicketItem }>(
        `/api/trips/${selectedTripId}/bookings`,
        {
          method: "POST",
          body: JSON.stringify({
            use_recommended: false,
            mode: tkMode,
            carrier_name: tkCarrier.trim(),
            service_number: tkServiceNo.trim(),
            booking_ref: tkRef.trim(),
            ticket_cost: tkCost,
          }),
        }
      );
      setTkCarrier("");
      setTkServiceNo("");
      setTkRef("");
      setShowAddTicketForm(false);
      await Promise.all([loadBookings(), loadDisruptions()]);
      setToast(`Confirmed & tracking ${res.ticket.carrier_name} (${res.ticket.travel_date}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to track ticket.");
    } finally {
      setBookingTicketBusy(false);
    }
  };

  const handleCheckAllTicketDelays = async () => {
    setCheckingDelays(true);
    setError(null);
    setToast(null);
    try {
      const res = await apiRequest<{
        monitored_count: number;
        delayed_count: number;
        newly_alerted: BookedTicketItem[];
      }>("/api/bookings/check-delays", { method: "POST" });
      await Promise.all([loadBookings(), loadDisruptions()]);
      if (typeof window !== "undefined") {
        window.dispatchEvent(new Event("tripmind:alerts-updated"));
      }
      if (res.newly_alerted && res.newly_alerted.length > 0) {
        const first = res.newly_alerted[0];
        notifyBrowserIfPermitted(
          `Delay Detected: ${first.carrier_name}`,
          `+${first.delay_minutes}m delay reported. Cascading recovery alternatives generated.`
        );
        setToast(
          `Alert: ${res.newly_alerted.length} ticket delay(s) detected and recovery plans generated.`
        );
      } else {
        setToast(
          `Checked ${res.monitored_count} booked ticket(s) — ${
            res.delayed_count > 0
              ? `${res.delayed_count} active delay alert(s) already in Rescue Centre.`
              : "all tracked bookings currently on schedule."
          }`
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delay scan failed.");
    } finally {
      setCheckingDelays(false);
    }
  };

  const handleTicketDelaySignal = async (
    ticket: BookedTicketItem,
    signalStatus: "delayed" | "cancelled" | "on_time",
    mins: number
  ) => {
    setTicketSignalingId(ticket.id);
    setError(null);
    setToast(null);
    try {
      const res = await apiRequest<{ disruption_id?: number; ticket: BookedTicketItem }>(
        `/api/bookings/${ticket.id}/delay-signal`,
        {
          method: "POST",
          body: JSON.stringify({
            status: signalStatus,
            delay_minutes: mins,
            reason:
              signalStatus === "on_time"
                ? ""
                : signalStatus === "cancelled"
                ? `${ticket.carrier_name} service cancelled before departure — urgent rebooking required.`
                : `${ticket.carrier_name} (${ticket.service_number || ticket.mode.toUpperCase()}) running ${mins} minutes late; onward connections & hotel check-in impacted.`,
            is_simulated: true,
            affected_day: 1,
          }),
        }
      );
      await Promise.all([loadBookings(), loadDisruptions()]);
      if (typeof window !== "undefined") {
        window.dispatchEvent(new Event("tripmind:alerts-updated"));
      }
      if (signalStatus !== "on_time") {
        notifyBrowserIfPermitted(
          `${signalStatus === "cancelled" ? "Ticket Cancelled" : `Delay Alert (+${mins}m)`}: ${ticket.carrier_name}`,
          "Cascading itinerary impact and recovery alternatives generated in Rescue Centre."
        );
        setToast(
          `Auto-alert raised for ${ticket.carrier_name} (+${mins}m) with cascading impact & recovery plans ready below.`
        );
        if (res.disruption_id) {
          setMatrixViewIds((prev) => ({ ...prev, [res.disruption_id!]: true }));
        }
      } else {
        setToast(`Cleared delay alert on ${ticket.carrier_name}.`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update ticket delay status.");
    } finally {
      setTicketSignalingId(null);
    }
  };

  const handleDeleteBooking = async (bookingId: number) => {
    try {
      await apiRequest(`/api/bookings/${bookingId}`, { method: "DELETE" });
      await loadBookings();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove booked ticket.");
    }
  };

  const handleReportAndRecover = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedTripId) {
      setError("Create or select a trip first before reporting a disruption.");
      return;
    }
    setLoading(true);
    setError(null);
    setToast(null);
    try {
      const created = await apiRequest<DisruptionItem>(
        `/api/trips/${selectedTripId}/disruptions`,
        {
          method: "POST",
          body: JSON.stringify({
            disruption_type: disruptionType,
            title,
            description,
            delay_minutes: delayMinutes,
            extra_cost_estimate: extraCost,
            affected_day: affectedDay,
            is_simulated: true,
          }),
        }
      );
      await apiRequest(`/api/disruptions/${created.id}/recover`, {
        method: "POST",
      });
      setToast(
        "Disruption analyzed across rail, hotel, activities, and budget — Hindsight recovery alternatives ready."
      );
      await loadDisruptions();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Disruption analysis failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleSelectPlan = async (planId: number) => {
    setSelectingPlanId(planId);
    setError(null);
    setToast(null);
    try {
      const res = await apiRequest<{ message: string }>(
        `/api/recovery-plans/${planId}/select`,
        { method: "POST" }
      );
      setToast(res.message);
      await loadDisruptions();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to apply recovery plan.");
    } finally {
      setSelectingPlanId(null);
    }
  };

  return (
    <div className="space-y-7">
      <StatusNotice
        type="warning"
        title="Simulated Alert Protocol"
        message="Disruptions logged here are transparently labeled as simulated unless connected to an authorized live operator feed."
      />

      {error && <StatusNotice type="error" message={error} />}
      {toast && <StatusNotice type="success" message={toast} />}

      {/* Booked Tickets & Automated Delay Monitor */}
      <Card className="p-6 space-y-5 border-[#D5C5AA] bg-[#FFFCF5]">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#E6DDCF] pb-4">
          <div>
            <SectionLabel>Booked Tickets &amp; Delay Watch</SectionLabel>
            <h3 className="type-card-heading text-[#30251F] mt-1 flex items-center gap-2">
              <Ticket className="h-4 w-4 text-[#A77B55]" />
              Automatic Delay Alerts for Your Planned &amp; Booked Tickets ({bookedTickets.length})
            </h3>
            <p className="text-xs text-[#75675A] mt-1">
              Track confirmed trains, flights, or stays on any planned trip. Live delay telemetry &amp; severe weather advisories automatically raise an alert banner, update the Navbar Bell, and pre-compute recovery plans.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {notifPerm !== "granted" && (
              <Button size="sm" variant="outline" onClick={handleRequestBrowserAlerts}>
                <BellRing className="h-3.5 w-3.5" /> Enable Browser Alerts
              </Button>
            )}
            <Button
              size="sm"
              variant="outline"
              onClick={handleCheckAllTicketDelays}
              disabled={checkingDelays}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${checkingDelays ? "animate-spin" : ""}`} />
              {checkingDelays ? "Scanning Delays..." : "Check Delays Now"}
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={handleQuickTrackRecommendedTicket}
              disabled={bookingTicketBusy || !selectedTripId}
            >
              <Ticket className="h-3.5 w-3.5" />
              {bookingTicketBusy ? "Booking..." : "+ Confirm Trip Ticket"}
            </Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setShowAddTicketForm((v) => !v)}
            >
              {showAddTicketForm ? "Hide Custom Form" : "Custom PNR / Flight"}
            </Button>
          </div>
        </div>

        {showAddTicketForm && (
          <form
            onSubmit={handleAddCustomTicket}
            className="p-4 rounded-2xl bg-[#F8F4EA] border border-[#E6DDCF] grid sm:grid-cols-2 lg:grid-cols-6 gap-2.5 items-end text-xs"
          >
            <div>
              <label className="block text-[#75675A] mb-1">Mode</label>
              <Select
                value={tkMode}
                onChange={(e) => setTkMode(e.target.value as "train" | "flight" | "bus" | "hotel")}
                className="h-10"
              >
                <option value="train">Train</option>
                <option value="flight">Flight</option>
                <option value="bus">Bus</option>
                <option value="hotel">Hotel</option>
              </Select>
            </div>
            <div>
              <label className="block text-[#75675A] mb-1">Carrier / Train / Airline</label>
              <Input
                placeholder="e.g. Sabari Express"
                value={tkCarrier}
                onChange={(e) => setTkCarrier(e.target.value)}
                className="h-10"
                required
              />
            </div>
            <div>
              <label className="block text-[#75675A] mb-1">Train / Flight No.</label>
              <Input
                placeholder="e.g. 12785 or 6E-612"
                value={tkServiceNo}
                onChange={(e) => setTkServiceNo(e.target.value)}
                className="h-10"
              />
            </div>
            <div>
              <label className="block text-[#75675A] mb-1">PNR / Booking Ref</label>
              <Input
                placeholder="e.g. PNR849201"
                value={tkRef}
                onChange={(e) => setTkRef(e.target.value)}
                className="h-10"
              />
            </div>
            <div>
              <label className="block text-[#75675A] mb-1">Ticket Fare ₹</label>
              <NumericInput
                min={0}
                max={10_000_000}
                fallback={1500}
                value={tkCost}
                onValueChange={setTkCost}
                className="h-10"
              />
            </div>
            <Button type="submit" size="sm" variant="primary" disabled={bookingTicketBusy} className="h-10 w-full">
              {bookingTicketBusy ? "Saving..." : "Save & Monitor"}
            </Button>
          </form>
        )}

        {bookedTickets.length === 0 ? (
          <div className="p-5 rounded-2xl border border-dashed border-[#D5C5AA] bg-[#F1EBDD]/50 text-xs text-[#75675A] flex flex-wrap items-center justify-between gap-3">
            <span>
              No booked tickets tracked yet. Select a planned trip below and click{" "}
              <strong className="text-[#30251F]">+ Confirm Trip Ticket</strong> to attach its transport and activate automatic delay alerts.
            </span>
          </div>
        ) : (
          <div className="grid md:grid-cols-2 gap-3.5 text-xs">
            {bookedTickets.map((t) => {
              const isAlert = t.booking_status === "delayed" || t.booking_status === "cancelled" || t.delay_minutes > 0;
              return (
                <div
                  key={t.id}
                  className={`p-4 rounded-2xl border flex flex-col justify-between gap-3 ${
                    isAlert
                      ? "bg-[#F8EAE6] border-[#E5C7C0]"
                      : "bg-[#F8F4EA] border-[#E6DDCF]"
                  }`}
                >
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant={isAlert ? "rose" : "olive"}>
                          {t.booking_status === "cancelled"
                            ? "CANCELLED"
                            : t.delay_minutes > 0
                            ? `DELAYED +${t.delay_minutes}M`
                            : "CONFIRMED · MONITORED"}
                        </Badge>
                        {t.booking_ref && <Badge variant="default">PNR {t.booking_ref}</Badge>}
                      </div>
                      <button
                        type="button"
                        onClick={() => handleDeleteBooking(t.id)}
                        className="text-[#8F4133] hover:opacity-75 cursor-pointer"
                        title="Remove ticket from monitor"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    <p className="font-semibold text-sm text-[#30251F] flex items-center gap-1.5">
                      {t.mode === "flight" ? (
                        <Plane className="h-3.5 w-3.5 text-[#A77B55]" />
                      ) : (
                        <Train className="h-3.5 w-3.5 text-[#A77B55]" />
                      )}
                      {t.carrier_name}
                      {t.service_number ? ` (#${t.service_number})` : ""}
                    </p>
                    <p className="text-[#75675A] tabular-nums">
                      {t.origin_station} → {t.destination_station} · {t.travel_date}
                      {t.scheduled_departure ? ` · Dep ${t.scheduled_departure}` : ""}
                      {t.seat_or_class ? ` · ${t.seat_or_class}` : ""}
                    </p>
                    {t.delay_reason && (
                      <p className="text-[#7A3427] font-medium leading-snug">{t.delay_reason}</p>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#D5C5AA]/60">
                    {t.disruption_id && isAlert && (
                      <Button
                        size="sm"
                        variant="primary"
                        onClick={() => {
                          setMatrixViewIds((prev) => ({ ...prev, [t.disruption_id!]: true }));
                          document.getElementById(`disruption-${t.disruption_id}`)?.scrollIntoView({ behavior: "smooth" });
                        }}
                      >
                        View Auto-Recovery Plans ↓
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={ticketSignalingId === t.id}
                      onClick={() => handleTicketDelaySignal(t, "delayed", 120)}
                    >
                      Simulate +120m Delay
                    </Button>
                    {isAlert && (
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={ticketSignalingId === t.id}
                        onClick={() => handleTicketDelaySignal(t, "on_time", 0)}
                      >
                        Mark On-Time
                      </Button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Card>

      <div className="grid lg:grid-cols-12 gap-6 items-start">
        {/* Report Disruption Panel */}
        <Card surface="cream" className="lg:col-span-4">
          <CardHeader className="border-b border-[#D5C5AA]/80">
            <SectionLabel>Incident Dispatch</SectionLabel>
            <h3 className="type-card-heading text-[#30251F] mt-1 flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-[#8F4133]" />
              Report Disruption
            </h3>
          </CardHeader>
          <CardContent className="pt-5">
            <form onSubmit={handleReportAndRecover} className="space-y-3.5 text-xs">
              <div>
                <label className="block text-[#75675A] mb-1">Affected Journey</label>
                <Select
                  value={selectedTripId}
                  onChange={(e) => setSelectedTripId(e.target.value)}
                >
                  {trips.length === 0 ? (
                    <option value="">No trips available — create one first</option>
                  ) : (
                    trips.map((t) => (
                      <option key={t.id} value={String(t.id)}>
                        {formatTripOptionLabel(t)}
                      </option>
                    ))
                  )}
                </Select>
              </div>

              <div>
                <label className="block text-[#75675A] mb-1">Disruption Type</label>
                <Select
                  value={disruptionType}
                  onChange={(e) => setDisruptionType(e.target.value)}
                >
                  <option value="train_delay">Train Delay</option>
                  <option value="missed_connection">Missed Connection</option>
                  <option value="train_cancellation">Train Cancellation</option>
                  <option value="bad_weather">Bad Weather</option>
                  <option value="hotel_unavailable">Hotel Unavailable</option>
                  <option value="attraction_closure">Attraction Closure</option>
                  <option value="unexpected_expense">Unexpected Expense</option>
                  <option value="itinerary_change">Sudden Itinerary Change</option>
                </Select>
              </div>

              <div>
                <label className="block text-[#75675A] mb-1">Incident Title</label>
                <Input value={title} onChange={(e) => setTitle(e.target.value)} required />
              </div>

              <div>
                <label className="block text-[#75675A] mb-1">Incident Context</label>
                <Textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  required
                />
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block text-[#75675A] mb-1">Delay (m)</label>
                  <NumericInput
                    min={0}
                    fallback={0}
                    value={delayMinutes}
                    onValueChange={setDelayMinutes}
                  />
                </div>
                <div>
                  <label className="block text-[#75675A] mb-1">Extra ₹</label>
                  <NumericInput
                    min={0}
                    fallback={0}
                    allowDecimal
                    value={extraCost}
                    onValueChange={setExtraCost}
                  />
                </div>
                <div>
                  <label className="block text-[#75675A] mb-1">Day</label>
                  <NumericInput
                    min={1}
                    max={21}
                    fallback={1}
                    value={affectedDay}
                    onValueChange={setAffectedDay}
                  />
                </div>
              </div>

              <Button type="submit" variant="primary" className="w-full" disabled={loading}>
                <Sparkles className="h-4 w-4" />
                {loading
                  ? "Analyzing & Generating Recovery..."
                  : "Analyze & Generate Recovery"}
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Active Disruptions & Calm Recovery Options */}
        <div className="lg:col-span-8 space-y-5">
          {disruptions.length === 0 ? (
            <Card className="p-10 text-center space-y-2">
              <p className="font-editorial text-2xl text-[#30251F]">All corridors calm</p>
              <p className="text-sm text-[#75675A]">
                No disruptions logged. Use the Incident Dispatch panel on the left to simulate a
                delay or missed connection.
              </p>
            </Card>
          ) : (
            disruptions.map((d) => {
              const showMatrix = Boolean(matrixViewIds[d.id]);
              return (
              <Card
                key={d.id}
                id={`disruption-${d.id}`}
                className={`p-6 space-y-5 ${
                  focusDisruptionId === String(d.id)
                    ? "ring-2 ring-[#A77B55] border-[#A77B55]"
                    : ""
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-[#E6DDCF]">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge
                        variant={
                          d.severity === "critical" || d.severity === "high" ? "rose" : "amber"
                        }
                      >
                        {d.severity.toUpperCase()}
                      </Badge>
                      <Badge variant={d.status === "resolved" ? "olive" : "bronze"}>
                        {d.status === "resolved" ? "Resolved" : "Action Needed"}
                      </Badge>
                      <Badge variant="default">
                        {d.is_simulated ? "Simulated Alert" : "Live Feed"}
                      </Badge>
                    </div>
                    <h4 className="type-card-heading text-[#30251F] pt-1">{d.title}</h4>
                    <p className="text-xs text-[#75675A] leading-relaxed">{d.description}</p>
                  </div>

                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      variant={showMatrix ? "primary" : "outline"}
                      onClick={() =>
                        setMatrixViewIds((prev) => ({ ...prev, [d.id]: !prev[d.id] }))
                      }
                    >
                      {showMatrix
                        ? "Compact View"
                        : `Detailed Strategy Matrix (${d.recovery_plans.length})`}
                    </Button>
                    <Link href={`/trips/${d.trip_id}`}>
                      <Button size="sm" variant="ghost">
                        Trip →
                      </Button>
                    </Link>
                  </div>
                </div>

                {/* Cascading Impact Breakdown */}
                {d.impact_analysis && (
                  <div className="grid sm:grid-cols-2 gap-3.5 text-xs">
                    {d.impact_analysis.affected_rail && (
                      <div className="p-3.5 rounded-xl bg-[#F8EAE6] border border-[#E5C7C0]">
                        <p className="font-medium text-[#7A3427] flex items-center gap-1.5">
                          <AlertTriangle className="h-3.5 w-3.5" /> Rail & Transfer Impact
                        </p>
                        <p className="text-[#30251F] mt-1 leading-relaxed">
                          {d.impact_analysis.affected_rail.note}
                        </p>
                      </div>
                    )}
                    {d.impact_analysis.affected_hotel && (
                      <div className="p-3.5 rounded-xl bg-[#F7EFE4] border border-[#E6D3BC]">
                        <p className="font-medium text-[#744D2C]">Stay Check-In Impact</p>
                        <p className="text-[#30251F] mt-1 leading-relaxed">
                          {d.impact_analysis.affected_hotel.impact}
                        </p>
                      </div>
                    )}
                  </div>
                )}

                {d.impact_analysis?.affected_activities &&
                  d.impact_analysis.affected_activities.length > 0 && (
                    <div className="text-xs space-y-1.5 bg-[#F8F4EA] rounded-xl p-4 border border-[#E6DDCF]">
                      <p className="font-medium text-[#30251F]">Affected Itinerary Items</p>
                      {d.impact_analysis.affected_activities.map((a) => (
                        <p key={a.id} className="text-[#75675A]">
                          • <strong className="text-[#30251F]">{a.title}</strong> ({a.original_time}
                          ) — {a.impact}
                        </p>
                      ))}
                    </div>
                  )}

                {d.recalled_memories && d.recalled_memories.length > 0 && (
                  <div className="p-3.5 rounded-xl bg-[#EEF0E6]/70 border border-[#D6DAC9] text-xs space-y-1">
                    <p className="font-medium text-[#454E35] flex items-center gap-1.5">
                      <Brain className="h-3.5 w-3.5" /> Hindsight Recalled Context
                    </p>
                    {d.recalled_memories.slice(0, 2).map((m, idx) => (
                      <p key={idx} className="text-[#30251F]">
                        • {m.text}
                      </p>
                    ))}
                  </div>
                )}

                {/* Inline Recovery Alternatives */}
                {d.recovery_plans.length > 0 && (
                  <div className="space-y-3 pt-1">
                    <SectionLabel>Recovery Alternatives</SectionLabel>
                    <div className="grid sm:grid-cols-3 gap-3">
                      {d.recovery_plans.map((plan) => (
                        <div
                          key={plan.id}
                          className={`p-4 rounded-xl border flex flex-col justify-between space-y-3 text-xs tabular-nums ${
                            plan.is_selected
                              ? "bg-[#EEF0E6]/85 border-[#777A60]"
                              : plan.is_recommended
                              ? "bg-[#FFFCF5] border-[#30251F] ring-1 ring-[#30251F]"
                              : "bg-[#F1EBDD]/75 border-[#D5C5AA]/80"
                          }`}
                        >
                          <div className="space-y-1.5">
                            <div className="flex flex-wrap gap-1 items-center">
                              {plan.is_recommended && (
                                <Badge variant="bronze" className="text-[10px]">
                                  Recommended
                                </Badge>
                              )}
                              {plan.is_selected && (
                                <Badge variant="olive" className="text-[10px]">
                                  Selected
                                </Badge>
                              )}
                              {typeof plan.weighted_score === "number" && (
                                <Badge variant="espresso" className="text-[10px]">
                                  S = {plan.weighted_score}
                                </Badge>
                              )}
                              {plan.within_budget === false && (
                                <Badge variant="amber" className="text-[10px]">
                                  Budget Cap Exceeded
                                </Badge>
                              )}
                            </div>
                            <p className="font-medium text-sm text-[#30251F]">
                              {plan.strategy_name}
                            </p>
                            <p className="text-[#75675A] leading-relaxed">{plan.summary}</p>
                            <div className="pt-1 flex items-center justify-between text-[11px] font-medium text-[#30251F]">
                              <span>+{formatINR(plan.additional_cost)}</span>
                              <span className="flex items-center gap-1">
                                <Clock className="h-3 w-3 text-[#A77B55]" />
                                {plan.time_impact_mins <= 0
                                  ? `-${Math.abs(plan.time_impact_mins)}m`
                                  : `+${plan.time_impact_mins}m`}
                              </span>
                            </div>
                            {plan.budget_guard_reason && (
                              <p className="text-[11px] text-[#8F4133] bg-[#F8EAE6] border border-[#E6B8AE] p-2 rounded-lg">
                                {plan.budget_guard_reason}
                              </p>
                            )}
                            {showMatrix && (
                              <div className="space-y-2 pt-2 border-t border-[#E6DDCF]">
                                <div className="grid grid-cols-4 gap-1 text-center text-[11px]">
                                  <div className="p-1.5 rounded-lg bg-[#F1EBDD]/70">
                                    <span className="text-[#75675A] block">Time (35%)</span>
                                    <span className="font-medium text-[#30251F]">
                                      {plan.score_breakdown?.time_suitability ?? "-"}%
                                    </span>
                                  </div>
                                  <div className="p-1.5 rounded-lg bg-[#F1EBDD]/70">
                                    <span className="text-[#75675A] block">Budget (30%)</span>
                                    <span className="font-medium text-[#30251F]">
                                      {plan.score_breakdown?.budget_suitability ?? "-"}%
                                    </span>
                                  </div>
                                  <div className="p-1.5 rounded-lg bg-[#F1EBDD]/70">
                                    <span className="text-[#75675A] block">Ease (20%)</span>
                                    <span className="font-medium text-[#5B6647]">
                                      {plan.convenience_score}%
                                    </span>
                                  </div>
                                  <div className="p-1.5 rounded-lg bg-[#F1EBDD]/70">
                                    <span className="text-[#75675A] block">Twin (15%)</span>
                                    <span className="font-medium text-[#A77B55]">
                                      {plan.preference_match_score}%
                                    </span>
                                  </div>
                                </div>
                                {plan.itinerary_impact && (
                                  <p className="text-[11px] text-[#30251F] bg-[#F1EBDD]/50 p-2.5 rounded-lg leading-relaxed">
                                    <strong>Itinerary Impact:</strong> {plan.itinerary_impact}
                                  </p>
                                )}
                              </div>
                            )}
                            {plan.memory_reasons?.[0] && (
                              <p className="text-[11px] text-[#5B6647] italic">
                                {plan.memory_reasons[0]}
                              </p>
                            )}
                          </div>

                          <Button
                            size="sm"
                            variant={plan.is_selected ? "outline" : "primary"}
                            className="w-full"
                            disabled={selectingPlanId !== null || plan.is_selected}
                            onClick={() => handleSelectPlan(plan.id)}
                          >
                            {plan.is_selected
                              ? "Applied to Trip & Retained"
                              : selectingPlanId === plan.id
                              ? "Applying..."
                              : "Approve & Apply Plan"}
                          </Button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {d.status === "resolved" && (
                  <p className="text-xs text-[#5B6647] font-medium flex items-center gap-1.5">
                    <CheckCircle2 className="h-4 w-4" /> Recovery approved, itinerary & budget
                    updated, and outcome retained in Hindsight.
                  </p>
                )}
              </Card>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}

export default function RescueCentrePage() {
  return (
    <AppShell
      title="Rescue Centre"
      subtitle="Calm disruption triage, cascading impact inspection & Hindsight recovery plans"
      requireAuth
    >
      <Suspense fallback={<div className="p-8 text-sm text-[#75675A]">Loading Rescue Centre...</div>}>
        <RescueContent />
      </Suspense>
    </AppShell>
  );
}
