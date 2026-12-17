"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  Brain,
  Calendar,
  Compass,
  Plus,
  ShieldCheck,
  Sparkles,
  Users,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  EditorialImage,
  SectionLabel,
  StatusNotice,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { getDestinationImage } from "@/lib/imagery";
import { formatINR, formatScheduleRange } from "@/lib/utils";

interface DashboardData {
  user: { id: number; name: string; home_city: string };
  stats: {
    total_trips_planned: number;
    upcoming_trips_count: number;
    total_planned_budget: number;
    total_actual_spend: number;
    active_disruptions_count: number;
    memories_retained: number;
    recent_searches_count?: number;
    saved_journeys_count?: number;
    booked_tickets_count?: number;
    delayed_tickets_count?: number;
  };
  delayed_tickets?: Array<{
    id: number;
    trip_id: number | null;
    carrier_name: string;
    service_number: string;
    booking_ref: string;
    delay_minutes: number;
    booking_status: string;
    delay_reason: string;
    disruption_id: number | null;
  }>;
  recent_searches?: Array<{
    id: number;
    origin: string;
    destination: string;
    departure_date: string;
    passenger_count: number;
    options_count: number;
    is_live: boolean;
    created_at: string;
  }>;
  saved_journeys?: Array<{
    id: number;
    mode: string;
    recommendation_category: string;
    selected_fare: number | null;
    selected_at: string;
    option_snapshot: {
      carrier_name?: string;
      train_name?: string;
      airline_name?: string;
      identifier?: string;
      train_number?: string;
      flight_number?: string;
      departure_time?: string;
      arrival_time?: string;
      duration_label?: string;
      is_live?: boolean;
    };
  }>;
  upcoming_trips: Array<{
    id: number;
    title: string;
    origin: string;
    destination: string;
    start_date: string;
    end_date?: string;
    days: number;
    travellers_count: number;
    total_budget: number;
    selected_tier: string;
    status: string;
    feasibility_score: number;
  }>;
  active_disruptions: Array<{
    id: number;
    trip_id: number;
    title: string;
    disruption_type: string;
    severity: string;
    status: string;
    is_simulated: boolean;
  }>;
  recommended_destinations: Array<{
    id: number;
    name: string;
    state: string;
    tagline: string;
    image_url: string;
    categories: string[];
    avg_daily_budget_inr: number;
    match_score: number;
  }>;
  ai_insights: string[];
  digital_twin: {
    travel_personality?: string;
    personality_summary?: string;
    sufficient_data?: boolean;
    onboarding_message?: string | null;
    confirmed_preferences: Record<string, unknown>;
    inferred_preferences: Array<{ trait: string; confidence: string; detail: string }>;
    travel_insights?: {
      most_preferred_transport_mode: string;
      average_travel_budget_inr: number;
      preferred_departure_timings: string;
    };
  };
  memory_learning_updates: Array<{
    id: number;
    operation: string;
    query_or_summary: string;
    result_summary: string;
    source_mode: string;
    created_at: string;
  }>;
}

export default function DashboardPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<DashboardData>("/api/dashboard")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load journal."))
      .finally(() => setLoading(false));
  }, []);

  const leadTrip = data?.upcoming_trips?.[0] || null;
  const heroDest = data?.recommended_destinations?.[0] || null;
  const heroImage = leadTrip
    ? getDestinationImage(leadTrip.destination)
    : heroDest
    ? getDestinationImage(heroDest.name, heroDest.image_url)
    : getDestinationImage("Ooty");

  return (
    <AppShell
      title="Personal Travel Journal"
      subtitle="Curated journeys, Hindsight Digital Twin signals, and live route readiness"
      requireAuth
    >
      {loading && (
        <div className="space-y-6">
          <div className="h-72 rounded-3xl bg-[#F1EBDD] border border-[#E6DDCF] animate-pulse" />
          <div className="grid md:grid-cols-2 gap-6">
            <div className="h-64 rounded-2xl bg-[#FFFCF5] border border-[#E6DDCF] animate-pulse" />
            <div className="h-64 rounded-2xl bg-[#FFFCF5] border border-[#E6DDCF] animate-pulse" />
          </div>
        </div>
      )}

      {error && <StatusNotice type="error" message={error} />}

      {data && (
        <div className="space-y-10">
          {/* Editorial Opening Journal Spread */}
          <section className="grid lg:grid-cols-12 gap-6 items-stretch">
            <div className="lg:col-span-7 rounded-3xl border border-[#D5C5AA]/85 bg-[#FFFCF5] p-7 sm:p-10 flex flex-col justify-between space-y-6 shadow-[0_2px_18px_rgba(48,37,31,0.04)]">
              <div className="space-y-3">
                <SectionLabel>
                  Traveller Dossier · {data.user.home_city}
                </SectionLabel>
                <h2 className="type-section-heading sm:text-[42px] text-[#30251F]">
                  Welcome back, {data.user.name}
                </h2>
                <p className="text-[15px] text-[#75675A] leading-relaxed max-w-xl">
                  {data.stats.memories_retained > 0
                    ? `Your Digital Twin holds ${data.stats.memories_retained} retained travel experiences — actively shaping rail connections, central stays, and realistic budgets.`
                    : "Plan your first journey to begin teaching TripMind your pace, stay proximity, and travel preferences."}
                </p>
              </div>

              {leadTrip ? (
                <div className="rounded-2xl bg-[#30251F] text-[#FFFCF5] p-6 sm:p-7 flex flex-col sm:flex-row sm:items-center justify-between gap-5 shadow-[0_10px_28px_rgba(48,37,31,0.14)] tabular-nums">
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center gap-3">
                      <span className="text-[11px] font-medium uppercase tracking-[0.16em] text-[#D8B491]">
                        Next Scheduled Journey
                      </span>
                      <span className="inline-flex items-center rounded-full bg-[#A77B55]/25 border border-[#D8B491]/40 px-2.5 py-0.5 text-[11px] font-medium text-[#FFFCF5]">
                        Reality {leadTrip.feasibility_score}%
                      </span>
                    </div>
                    <p className="type-card-heading text-[#FFFCF5] leading-snug">{leadTrip.title}</p>
                    <p className="text-[13px] text-[#D7CBBF] flex flex-wrap items-center gap-x-4 gap-y-1.5 pt-0.5">
                      <span className="inline-flex items-center gap-1.5">
                        <Calendar className="h-3.5 w-3.5 text-[#D8B491]" />
                        {leadTrip.start_date} ({leadTrip.days} days)
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <Users className="h-3.5 w-3.5 text-[#D8B491]" />
                        {leadTrip.travellers_count} travellers
                      </span>
                      <span className="text-[#FFFCF5] font-semibold">Cap {formatINR(leadTrip.total_budget)}</span>
                    </p>
                  </div>
                  <Link href={`/trips/${leadTrip.id}`} className="shrink-0">
                    <Button
                      size="sm"
                      className="bg-[#FFFCF5] text-[#30251F] hover:bg-[#F1EBDD] shadow-none"
                    >
                      Open Itinerary
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                  </Link>
                </div>
              ) : (
                <div className="rounded-2xl bg-[#F1EBDD] border border-dashed border-[#D5C5AA] p-5 flex items-center justify-between gap-4">
                  <p className="text-sm text-[#75675A]">
                    No upcoming journeys scheduled yet. Begin with the AI Trip Planner.
                  </p>
                  <Link href="/planner" className="shrink-0">
                    <Button variant="primary" size="sm">
                      Plan Journey
                    </Button>
                  </Link>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-4 pt-3 border-t border-[#D5C5AA]/80 tabular-nums">
                <div className="flex flex-wrap gap-2.5">
                  <Link href="/planner">
                    <Button variant="primary" size="md">
                      <Plus className="h-4 w-4" />
                      Plan a Journey
                    </Button>
                  </Link>
                  <Link href="/intelligence">
                    <Button variant="tertiary" size="md">
                      <Brain className="h-4 w-4 text-[#A77B55]" />
                      Digital Twin
                    </Button>
                  </Link>
                </div>
                <div className="flex items-center gap-5 text-xs text-[#75675A]">
                  <span>
                    <strong className="text-[#30251F] font-semibold">
                      {data.stats.total_trips_planned}
                    </strong>{" "}
                    journeys
                  </span>
                  <span>
                    <strong className="text-[#30251F] font-semibold">
                      {formatINR(data.stats.total_actual_spend)}
                    </strong>{" "}
                    spent
                  </span>
                  <span>
                    <strong className="text-[#30251F] font-semibold">
                      {data.stats.memories_retained}
                    </strong>{" "}
                    memories
                  </span>
                </div>
              </div>
            </div>

            {/* Featured Destination Photography Card */}
            <Link
              href={
                leadTrip
                  ? `/trips/${leadTrip.id}`
                  : `/destinations${heroDest ? `?highlight=${encodeURIComponent(heroDest.name)}` : ""}`
              }
              className="lg:col-span-5 group relative rounded-3xl overflow-hidden border border-[#D5C5AA] min-h-[320px] shadow-[0_10px_32px_rgba(48,37,31,0.1)]"
            >
              <EditorialImage
                src={heroImage}
                alt={leadTrip?.destination || heroDest?.name || "Featured destination"}
                className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#241B16]/85 via-[#241B16]/20 to-transparent" />
              <div className="absolute top-5 left-5">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#FFFCF5]/94 px-3 py-1 text-[11px] font-semibold text-[#30251F]">
                  {leadTrip ? "Featured Active Route" : "Curated For Your Twin"}
                </span>
              </div>
              <div className="absolute bottom-6 left-6 right-6 text-[#FFFCF5] flex items-end justify-between gap-4">
                <div>
                  <p className="text-[11px] uppercase tracking-[0.16em] text-[#D8B491]">
                    {leadTrip
                      ? `${leadTrip.origin} → ${leadTrip.destination}`
                      : heroDest?.state || "Curated Escape"}
                  </p>
                  <h3 className="type-destination-title text-[#FFFCF5] mt-1">
                    {leadTrip?.destination || heroDest?.name || "Ooty"}
                  </h3>
                  <p className="text-xs text-[#E6DDCF]/90 mt-1 line-clamp-2">
                    {heroDest?.tagline || "Scenic rail access and curated calm stays"}
                  </p>
                </div>
                <span className="h-10 w-10 rounded-full bg-[#FFFCF5] text-[#30251F] flex items-center justify-center shrink-0 group-hover:bg-[#F1EBDD] transition-colors">
                  <ArrowUpRight className="h-4 w-4" />
                </span>
              </div>
            </Link>
          </section>

          {/* Pending Alerts Strip (only prominent when disruptions or delayed tickets exist) */}
          {(data.active_disruptions.length > 0 || (data.delayed_tickets?.length ?? 0) > 0) && (
            <section className="rounded-2xl border border-[#E5C7C0] bg-[#F8EAE6] p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="flex items-start gap-3">
                <AlertTriangle className="h-5 w-5 text-[#8F4133] mt-0.5 shrink-0" />
                <div>
                  <p className="text-sm font-medium text-[#30251F]">
                    {(data.delayed_tickets?.length ?? 0) > 0
                      ? `${data.delayed_tickets?.length} Booked Ticket Delay Alert${(data.delayed_tickets?.length ?? 0) > 1 ? "s" : ""}`
                      : `${data.active_disruptions.length} Active Disruption Alert${data.active_disruptions.length > 1 ? "s" : ""} Requiring Attention`}
                  </p>
                  <p className="text-xs text-[#75675A] mt-0.5">
                    {data.delayed_tickets?.[0]
                      ? `${data.delayed_tickets[0].carrier_name} ${
                          data.delayed_tickets[0].service_number ? `#${data.delayed_tickets[0].service_number}` : ""
                        } delayed +${data.delayed_tickets[0].delay_minutes}m — auto-generated recovery plans ready.`
                      : `${data.active_disruptions[0].title} — cascading itinerary & recovery plans ready.`}
                  </p>
                </div>
              </div>
              <Link
                href={
                  data.delayed_tickets?.[0]?.disruption_id
                    ? `/rescue?disruptionId=${data.delayed_tickets[0].disruption_id}`
                    : "/rescue"
                }
                className="shrink-0"
              >
                <Button variant="primary" size="sm">
                  Open Rescue Centre
                </Button>
              </Link>
            </section>
          )}

          {/* Recent Travel Activity & Intelligence Summary */}
          <section className="grid lg:grid-cols-12 gap-6 items-start">
            <Card className="lg:col-span-7">
              <CardHeader className="flex flex-row items-center justify-between border-b border-[#D5C5AA]/75">
                <div>
                  <SectionLabel>Journey Ledger</SectionLabel>
                  <h3 className="type-card-heading text-[#30251F] mt-1">
                    Recent & Upcoming Itineraries
                  </h3>
                </div>
                <Link
                  href="/trips"
                  className="text-xs font-medium text-[#A77B55] hover:text-[#30251F]"
                >
                  All journeys →
                </Link>
              </CardHeader>
              <CardContent className="pt-5 space-y-3 tabular-nums">
                {data.upcoming_trips.length === 0 ? (
                  <div className="rounded-2xl border border-dashed border-[#D5C5AA] bg-[#F1EBDD]/50 p-8 text-center text-sm text-[#75675A]">
                    Your travel ledger is open.{" "}
                    <Link href="/planner" className="text-[#A77B55] font-medium hover:underline">
                      Create your first itinerary →
                    </Link>
                  </div>
                ) : (
                  data.upcoming_trips.map((trip) => (
                    <Link
                      key={trip.id}
                      href={`/trips/${trip.id}`}
                      className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 rounded-2xl border border-[#D5C5AA]/75 bg-[#F1EBDD]/65 hover:bg-[#F1EBDD] hover:border-[#A77B55]/60 transition-all"
                    >
                      <div className="flex items-center gap-3.5 min-w-0">
                        <div className="h-12 w-12 rounded-xl overflow-hidden border border-[#E6DDCF] shrink-0">
                          <EditorialImage
                            src={getDestinationImage(trip.destination)}
                            alt={trip.destination}
                            className="h-full w-full object-cover"
                          />
                        </div>
                        <div className="min-w-0">
                          <p className="font-medium text-sm text-[#30251F] truncate">
                            {trip.title}
                          </p>
                          <p className="text-xs text-[#75675A] mt-0.5">
                            {trip.start_date} · {trip.days}D · {trip.travellers_count} pax ·{" "}
                            {formatINR(trip.total_budget)}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-2.5 shrink-0">
                        <Badge variant={trip.feasibility_score >= 80 ? "olive" : "amber"}>
                          <ShieldCheck className="h-3 w-3" />
                          {trip.feasibility_score}% feasible
                        </Badge>
                        <ArrowRight className="h-4 w-4 text-[#75675A]" />
                      </div>
                    </Link>
                  ))
                )}
              </CardContent>
            </Card>

            {/* Compact Travel Intelligence Summary */}
            <Card className="lg:col-span-5">
              <CardHeader className="border-b border-[#D5C5AA]/75">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <SectionLabel>Travel Intelligence</SectionLabel>
                    <h3 className="type-card-heading text-[#30251F] mt-1">
                      Hindsight Observations
                    </h3>
                  </div>
                  <div className="flex items-center gap-2">
                    {data.digital_twin?.travel_personality && (
                      <Badge variant="espresso">{data.digital_twin.travel_personality}</Badge>
                    )}
                    <Sparkles className="h-4 w-4 text-[#A77B55]" />
                  </div>
                </div>
              </CardHeader>
              <CardContent className="pt-5 space-y-3.5">
                {data.digital_twin?.personality_summary && (
                  <p className="text-xs text-[#75675A] leading-relaxed">
                    {data.digital_twin.personality_summary}
                  </p>
                )}
                {data.ai_insights.slice(0, 3).map((insight, idx) => (
                  <div
                    key={idx}
                    className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75 text-xs text-[#30251F] leading-relaxed"
                  >
                    {insight}
                  </div>
                ))}

                {data.memory_learning_updates.length > 0 && (
                  <div className="pt-3 border-t border-[#D5C5AA]/75 space-y-2.5">
                    <p className="text-[10px] font-medium uppercase tracking-[0.16em] text-[#75675A]">
                      Recent Memory Activity
                    </p>
                    {data.memory_learning_updates.slice(0, 3).map((ev) => (
                      <div key={ev.id} className="flex items-start gap-2.5 text-xs">
                        <Badge variant="espresso" className="text-[10px] shrink-0">
                          {ev.operation}
                        </Badge>
                        <span className="text-[#75675A] line-clamp-2 leading-relaxed">
                          {ev.result_summary}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                <div className="pt-2 flex items-center justify-between text-xs">
                  <Link href="/notifications" className="text-[#75675A] hover:text-[#30251F]">
                    Alerts & Feed ({data.stats.active_disruptions_count})
                  </Link>
                  <Link
                    href="/intelligence"
                    className="font-medium text-[#A77B55] hover:text-[#30251F]"
                  >
                    Inspect Digital Twin →
                  </Link>
                </div>
              </CardContent>
            </Card>
          </section>

          {/* Persisted Recent Searches & Saved Journeys */}
          {((data.recent_searches && data.recent_searches.length > 0) ||
            (data.saved_journeys && data.saved_journeys.length > 0)) && (
            <section className="grid lg:grid-cols-12 gap-6 items-start">
              <Card className="lg:col-span-6">
                <CardHeader className="flex flex-row items-center justify-between border-b border-[#D5C5AA]/75">
                  <div>
                    <SectionLabel>Search History</SectionLabel>
                    <h3 className="type-card-heading text-[#30251F] mt-1">
                      Recent Travel Searches
                    </h3>
                  </div>
                  <Link href="/planner" className="text-xs font-medium text-[#A77B55] hover:text-[#30251F]">
                    New search →
                  </Link>
                </CardHeader>
                <CardContent className="pt-5 space-y-2.5 tabular-nums">
                  {(data.recent_searches || []).length === 0 ? (
                    <p className="text-xs text-[#75675A]">No searches recorded yet.</p>
                  ) : (
                    (data.recent_searches || []).slice(0, 4).map((s) => (
                      <Link
                        key={s.id}
                        href={`/planner?origin=${encodeURIComponent(s.origin)}&destination=${encodeURIComponent(s.destination)}&date=${encodeURIComponent(s.departure_date)}&travellers=${s.passenger_count}`}
                        className="flex items-center justify-between p-3.5 rounded-xl bg-[#F1EBDD]/70 border border-[#D5C5AA]/75 hover:border-[#A77B55] text-xs transition-colors"
                      >
                        <div>
                          <p className="font-medium text-[#30251F]">
                            {s.origin} → {s.destination}
                          </p>
                          <p className="text-[#75675A] mt-0.5">
                            {s.departure_date} · {s.passenger_count} pax · {s.options_count} options
                          </p>
                        </div>
                        <Badge variant={s.is_live ? "olive" : "amber"}>
                          {s.is_live ? "Live" : "Scheduled"}
                        </Badge>
                      </Link>
                    ))
                  )}
                </CardContent>
              </Card>

              <Card className="lg:col-span-6">
                <CardHeader className="flex flex-row items-center justify-between border-b border-[#D5C5AA]/75">
                  <div>
                    <SectionLabel>Selected Transport</SectionLabel>
                    <h3 className="type-card-heading text-[#30251F] mt-1">
                      Saved Journeys
                    </h3>
                  </div>
                  <Link href="/trips" className="text-xs font-medium text-[#A77B55] hover:text-[#30251F]">
                    My Trips →
                  </Link>
                </CardHeader>
                <CardContent className="pt-5 space-y-2.5 tabular-nums">
                  {(data.saved_journeys || []).length === 0 ? (
                    <p className="text-xs text-[#75675A]">No transport journeys selected yet.</p>
                  ) : (
                    (data.saved_journeys || []).slice(0, 4).map((sj) => {
                      const snap = sj.option_snapshot || {};
                      const name =
                        snap.carrier_name || snap.train_name || snap.airline_name || "Journey";
                      const code =
                        snap.identifier || snap.train_number || snap.flight_number || "";
                      return (
                        <div
                          key={sj.id}
                          className="flex items-center justify-between p-3.5 rounded-xl bg-[#F1EBDD]/70 border border-[#D5C5AA]/75 text-xs"
                        >
                          <div>
                            <p className="font-medium text-[#30251F]">
                              {name} {code ? `(${code})` : ""}
                            </p>
                            <p className="text-[#75675A] mt-0.5 capitalize">
                              {sj.mode} · {formatScheduleRange(snap.departure_time, snap.arrival_time)} ·{" "}
                              {sj.recommendation_category.replace("_", " ")}
                            </p>
                          </div>
                          <span className="font-medium text-[#30251F]">
                            {sj.selected_fare !== null ? formatINR(sj.selected_fare) : "Unavailable"}
                          </span>
                        </div>
                      );
                    })
                  )}
                </CardContent>
              </Card>
            </section>
          )}

          {/* Editorial Personalized Destination Recommendations */}
          <section className="space-y-5">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <SectionLabel>Tailored To Your Preferences</SectionLabel>
                <h3 className="type-section-heading text-[#30251F] mt-1">
                  Recommended Destinations
                </h3>
              </div>
              <Link
                href="/destinations"
                className="inline-flex items-center gap-1 text-xs font-medium text-[#A77B55] hover:text-[#30251F]"
              >
                <Compass className="h-3.5 w-3.5" />
                Explore Destination Dossier →
              </Link>
            </div>

            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
              {data.recommended_destinations.map((dest) => (
                <Link
                  key={dest.id}
                  href={`/destinations?highlight=${encodeURIComponent(dest.name)}`}
                  className="group flex flex-col h-full rounded-2xl overflow-hidden border border-[#D5C5AA]/80 bg-[#FFFCF5] hover:shadow-[0_12px_30px_rgba(48,37,31,0.08)] transition-all"
                >
                  <div className="h-48 shrink-0 overflow-hidden relative">
                    <EditorialImage
                      src={getDestinationImage(dest.name, dest.image_url)}
                      alt={dest.name}
                      className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
                    />
                    <span className="absolute top-3 right-3 rounded-full bg-[#30251F]/90 px-2.5 py-0.5 text-[11px] font-medium text-[#FFFCF5] tabular-nums">
                      {dest.match_score}% match
                    </span>
                  </div>
                  <div className="p-5 flex-1 flex flex-col justify-between gap-3">
                    <div className="space-y-1.5">
                      <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#A77B55]">
                        {dest.state}
                      </p>
                      <h4 className="font-editorial text-2xl text-[#30251F]">{dest.name}</h4>
                      <p className="text-xs text-[#75675A] line-clamp-2 leading-relaxed">
                        {dest.tagline}
                      </p>
                    </div>
                    <p className="text-xs font-semibold text-[#30251F] tabular-nums">
                      ~{formatINR(dest.avg_daily_budget_inr)} / day
                    </p>
                  </div>
                </Link>
              ))}
            </div>
          </section>
        </div>
      )}
    </AppShell>
  );
}
