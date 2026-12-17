"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Bus,
  Calendar,
  MapPin,
  Plane,
  Plus,
  ShieldCheck,
  Train,
  Trash2,
  Users,
  Wallet,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  EditorialImage,
  SectionLabel,
  StatusNotice,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { getDestinationImage } from "@/lib/imagery";
import { formatINR, formatScheduleRange } from "@/lib/utils";

interface TripSummary {
  id: number;
  title: string;
  origin: string;
  destination: string;
  start_date: string;
  end_date: string;
  days: number;
  travellers_count: number;
  total_budget: number;
  selected_tier: string;
  status: string;
  is_multi_destination?: boolean;
  return_to_origin?: boolean;
  stops_plan?: Array<{ destination: string; days: number }>;
  route_summary?: { total_distance_km?: number; total_travel_hours?: number };
  budget_breakdown: { total_estimated?: number };
  reality_check: { overall_score?: number; warnings?: Array<unknown> };
  recommended_transport?: { train_name?: string; train_number?: string; mode?: string };
  selected_journey_snapshot?: {
    mode?: string;
    carrier_name?: string;
    train_name?: string;
    airline_name?: string;
    identifier?: string;
    train_number?: string;
    flight_number?: string;
    departure_time?: string;
    arrival_time?: string;
    total_fare?: number | null;
    is_live?: boolean;
  };
}

interface SavedJourneyRecord {
  id: number;
  mode: string;
  recommendation_category: string;
  selected_fare: number | null;
  selected_at: string;
  trip_id: number | null;
  option_snapshot: {
    carrier_name?: string;
    train_name?: string;
    airline_name?: string;
    identifier?: string;
    train_number?: string;
    flight_number?: string;
    origin_name?: string;
    origin_station?: string;
    destination_name?: string;
    destination_station?: string;
    departure_time?: string;
    arrival_time?: string;
    duration_label?: string;
    availability_status?: string;
    is_live?: boolean;
  };
}

export default function MyTripsPage() {
  const [trips, setTrips] = useState<TripSummary[]>([]);
  const [savedJourneys, setSavedJourneys] = useState<SavedJourneyRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadTrips = () => {
    setLoading(true);
    Promise.all([
      apiRequest<{ trips: TripSummary[] }>("/api/trips"),
      apiRequest<{ selected_journeys: SavedJourneyRecord[] }>("/api/travel/selected-journeys"),
    ])
      .then(([tripsRes, journeysRes]) => {
        setTrips(tripsRes.trips);
        setSavedJourneys(journeysRes.selected_journeys || []);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load trips."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadTrips();
  }, []);

  const handleDelete = async (id: number) => {
    try {
      await apiRequest(`/api/trips/${id}`, { method: "DELETE" });
      setTrips((prev) => prev.filter((t) => t.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete trip.");
    }
  };

  return (
    <AppShell
      title="My Trips"
      subtitle="Persisted journeys, selected trains & flights, feasibility audits & disruption readiness"
      requireAuth
    >
      <div className="space-y-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <SectionLabel>Journey Portfolio</SectionLabel>
            <p className="text-sm text-[#75675A] mt-0.5">
              {trips.length} planned {trips.length === 1 ? "journey" : "journeys"} &{" "}
              {savedJourneys.length} selected transport option{savedJourneys.length === 1 ? "" : "s"}
            </p>
          </div>
          <Link href="/planner">
            <Button variant="primary">
              <Plus className="h-4 w-4" /> Plan New Journey
            </Button>
          </Link>
        </div>

        {error && <StatusNotice type="error" message={error} />}

        {loading ? (
          <div className="grid md:grid-cols-2 gap-5">
            {[1, 2].map((i) => (
              <div
                key={i}
                className="h-64 rounded-2xl bg-[#FFFCF5] border border-[#E6DDCF] animate-pulse"
              />
            ))}
          </div>
        ) : trips.length === 0 ? (
          <Card className="p-12 text-center space-y-4">
            <p className="font-editorial text-2xl text-[#30251F]">No journeys composed yet</p>
            <p className="text-sm text-[#75675A] max-w-md mx-auto">
              Search real trains and flights in the AI Trip Planner to compose and save your first
              journey permanently.
            </p>
            <div>
              <Link href="/planner">
                <Button variant="primary">Launch AI Trip Planner</Button>
              </Link>
            </div>
          </Card>
        ) : (
          <div className="grid md:grid-cols-2 gap-6">
            {trips.map((trip) => {
              const score = trip.reality_check?.overall_score ?? 88;
              const est = trip.budget_breakdown?.total_estimated ?? trip.total_budget;
              const sel = trip.selected_journey_snapshot;
              const carrierLabel =
                sel?.carrier_name ||
                sel?.train_name ||
                sel?.airline_name ||
                trip.recommended_transport?.train_name;
              const codeLabel =
                sel?.identifier ||
                sel?.train_number ||
                sel?.flight_number ||
                trip.recommended_transport?.train_number;
              const selMode = sel?.mode || trip.recommended_transport?.mode;
              const isFlight = selMode === "flight";
              const isBus = selMode === "bus";

              return (
                <Card
                  key={trip.id}
                  className="overflow-hidden group hover:shadow-[0_12px_32px_rgba(48,37,31,0.08)]"
                >
                  <div className="h-44 relative overflow-hidden">
                    <EditorialImage
                      src={getDestinationImage(
                        trip.is_multi_destination && trip.stops_plan?.length
                          ? trip.stops_plan[0].destination
                          : trip.destination
                      )}
                      alt={trip.destination}
                      className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
                    />
                    <div className="absolute inset-0 bg-gradient-to-t from-[#241B16]/85 via-[#241B16]/20 to-transparent" />
                    <div className="absolute top-3.5 left-3.5 flex flex-wrap items-center gap-2">
                      <Badge variant="espresso" className="capitalize">
                        {trip.selected_tier}
                      </Badge>
                      <Badge variant={score >= 80 ? "olive" : "amber"}>
                        <ShieldCheck className="h-3 w-3" /> {score}% feasible
                      </Badge>
                      {trip.is_multi_destination && trip.stops_plan && (
                        <Badge variant="bronze">
                          {trip.stops_plan.length}-Stop Circuit
                        </Badge>
                      )}
                    </div>
                    <button
                      onClick={() => handleDelete(trip.id)}
                      className="absolute top-3.5 right-3.5 p-2 rounded-full bg-[#FFFCF5]/90 text-[#75675A] hover:text-[#8F4133] hover:bg-[#FFFCF5] cursor-pointer transition-colors"
                      title="Delete trip"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                    <div className="absolute bottom-3.5 left-4 right-4 text-[#FFFCF5]">
                      <p className="text-[11px] uppercase tracking-[0.16em] text-[#D8B491] flex items-center gap-1 truncate">
                        <MapPin className="h-3 w-3 shrink-0" /> {trip.origin} → {trip.destination}
                        {trip.is_multi_destination && trip.route_summary?.total_distance_km
                          ? ` · ~${trip.route_summary.total_distance_km} km`
                          : ""}
                      </p>
                      <h3 className="type-destination-title text-[#FFFCF5] mt-0.5 truncate">{trip.title}</h3>
                    </div>
                  </div>

                  <CardContent className="p-5 pt-5 space-y-4">
                    <div className="grid grid-cols-3 gap-2.5 text-xs bg-[#F1EBDD]/80 rounded-xl p-3.5 border border-[#D5C5AA]/80 tabular-nums">
                      <div>
                        <span className="text-[#75675A] flex items-center gap-1">
                          <Calendar className="h-3 w-3 text-[#A77B55]" /> Dates
                        </span>
                        <p className="font-medium text-[#30251F] mt-1">
                          {trip.start_date} ({trip.days}D)
                        </p>
                      </div>
                      <div>
                        <span className="text-[#75675A] flex items-center gap-1">
                          <Users className="h-3 w-3 text-[#A77B55]" /> Party
                        </span>
                        <p className="font-medium text-[#30251F] mt-1">
                          {trip.travellers_count} travellers
                        </p>
                      </div>
                      <div>
                        <span className="text-[#75675A] flex items-center gap-1">
                          <Wallet className="h-3 w-3 text-[#A77B55]" /> Est / Cap
                        </span>
                        <p className="font-medium text-[#30251F] mt-1">
                          {formatINR(est)} / {formatINR(trip.total_budget)}
                        </p>
                      </div>
                    </div>

                    {carrierLabel && (
                      <div className="p-3 rounded-xl bg-[#F1EBDD]/70 border border-[#D5C5AA]/75 text-xs flex items-center justify-between gap-2 tabular-nums">
                        <div className="flex items-center gap-2 min-w-0">
                          {isFlight ? (
                            <Plane className="h-3.5 w-3.5 text-[#A77B55] shrink-0" />
                          ) : isBus ? (
                            <Bus className="h-3.5 w-3.5 text-[#A77B55] shrink-0" />
                          ) : (
                            <Train className="h-3.5 w-3.5 text-[#A77B55] shrink-0" />
                          )}
                          <span className="font-medium text-[#30251F] truncate">
                            {carrierLabel} {codeLabel ? `(${codeLabel})` : ""}
                          </span>
                        </div>
                        {sel?.departure_time && (
                          <span className="text-[#75675A] shrink-0">
                            {formatScheduleRange(sel.departure_time, sel.arrival_time)}
                          </span>
                        )}
                      </div>
                    )}

                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <Link href={`/trips/${trip.id}`} className="flex-1">
                        <Button variant="primary" size="sm" className="w-full">
                          Open Itinerary
                          <ArrowRight className="h-3.5 w-3.5" />
                        </Button>
                      </Link>
                      <Link href={`/map?tripId=${trip.id}`}>
                        <Button variant="outline" size="sm">
                          Map
                        </Button>
                      </Link>
                      <Link href={`/budget?tripId=${trip.id}`}>
                        <Button variant="outline" size="sm">
                          Budget
                        </Button>
                      </Link>
                      <Link href={`/rescue?tripId=${trip.id}`}>
                        <Button
                          variant="outline"
                          size="sm"
                          className="text-[#8D613A] border-[#E6D3BC] hover:bg-[#F7EFE4]"
                        >
                          <AlertTriangle className="h-3.5 w-3.5" /> Rescue
                        </Button>
                      </Link>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}

        {/* Persisted Selected Transport Journeys */}
        {savedJourneys.length > 0 && (
          <Card className="p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <SectionLabel>Database-Persisted Transport</SectionLabel>
                <h2 className="type-card-heading text-[#30251F] mt-1">
                  Saved Train & Flight Selections
                </h2>
              </div>
              <Link href="/railways" className="text-xs font-medium text-[#A77B55] hover:text-[#30251F]">
                Discover more corridors →
              </Link>
            </div>
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4 text-xs tabular-nums">
              {savedJourneys.map((sj) => {
                const snap = sj.option_snapshot || {};
                const carrier =
                  snap.carrier_name || snap.train_name || snap.airline_name || "Journey";
                const code = snap.identifier || snap.train_number || snap.flight_number || "";
                return (
                  <div
                    key={sj.id}
                    className="p-4 rounded-xl bg-[#F1EBDD]/70 border border-[#D5C5AA]/75 space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <Badge variant="espresso" className="capitalize">
                        {sj.mode}
                      </Badge>
                      <Badge variant={snap.is_live ? "olive" : "amber"}>
                        {snap.is_live ? "Live" : "Scheduled"}
                      </Badge>
                    </div>
                    <p className="font-medium text-sm text-[#30251F]">
                      {carrier} {code ? `(${code})` : ""}
                    </p>
                    <p className="text-[#75675A]">
                      {formatScheduleRange(snap.departure_time, snap.arrival_time)} ·{" "}
                      {snap.duration_label}
                    </p>
                    <div className="flex items-center justify-between pt-1 border-t border-[#E6DDCF]">
                      <span className="font-medium text-[#30251F]">
                        {sj.selected_fare !== null ? formatINR(sj.selected_fare) : "Fare unavailable"}
                      </span>
                      {sj.trip_id ? (
                        <Link
                          href={`/trips/${sj.trip_id}`}
                          className="text-[#A77B55] hover:text-[#30251F] font-medium"
                        >
                          Linked Trip →
                        </Link>
                      ) : (
                        <Link
                          href={`/planner?selectedJourneyId=${sj.id}`}
                          className="text-[#A77B55] hover:text-[#30251F] font-medium"
                        >
                          Build Trip →
                        </Link>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
