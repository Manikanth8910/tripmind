"use client";

import React, { Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowRight, Bus, Compass, Navigation, Utensils } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { MapPinPoint, MultiRouteSegment, TravelMapCanvas } from "@/components/TravelMapCanvas";
import {
  Badge,
  Card,
  CardContent,
  CardHeader,
  SectionLabel,
  Select,
  StatusNotice,
} from "@/components/ui/primitives";
import { apiRequest, getToken } from "@/lib/api";
import {
  dedupeTripsForSelector,
  formatINR,
  formatTripOptionLabel,
  normalizePlaceLabel,
} from "@/lib/utils";

interface TripOption {
  id: number;
  title: string;
  origin: string;
  destination: string;
  days: number;
  start_date?: string;
  status?: string;
  travellers_count?: number;
  total_budget?: number;
}

interface RouteLeg {
  leg_index: number;
  from_label: string;
  to_label: string;
  distance_km: number;
  estimated_duration_mins: number;
  recommended_transport: string;
  directions_url: string;
  transport_options: Array<{
    mode: string;
    estimated_fare_inr: number;
    estimated_duration_mins: number;
    recommended: boolean;
    reason: string;
  }>;
}

interface MapIntelligenceResponse {
  trip_id: number;
  origin: string;
  destination: string;
  is_multi_destination?: boolean;
  stops_plan?: Array<{
    stop_index: number;
    destination: string;
    days: number;
    latitude: number;
    longitude: number;
    top_attractions?: string[];
  }>;
  route_segments?: MultiRouteSegment[];
  route_summary?: {
    total_distance_km?: number;
    total_travel_hours?: number;
  };
  gateways: MapPinPoint[];
  accommodation: MapPinPoint | null;
  itinerary_pins: Array<MapPinPoint & { transport_suggestion?: string }>;
  nearby_attractions: Array<{
    name: string;
    category: string;
    lat?: number;
    lon?: number;
    cost_inr: number;
    already_scheduled: boolean;
    distance_from_stay_km: number | null;
  }>;
  nearby_restaurants: Array<{
    name: string;
    cuisine: string;
    lat?: number;
    lon?: number;
    avg_cost_inr: number;
    already_scheduled?: boolean;
    distance_from_stay_km: number | null;
  }>;
  route_plan: {
    routing_source: string;
    total_distance_km: number;
    total_travel_mins: number;
    legs: RouteLeg[];
  };
}

function normalizeMapPlaceStem(label: string): string {
  return label
    .toLowerCase()
    .replace(
      /^(?:stay:|arrival & check-in:|nearby:|dining:|lunch:|dinner:|breakfast at|farewell brunch at|brunch:|railway station:|airport:)\s*/i,
      ""
    )
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

function isNearSameSpot(aLat: number, aLon: number, bLat: number, bLon: number): boolean {
  return Math.abs(aLat - bLat) < 0.00055 && Math.abs(aLon - bLon) < 0.00055;
}

function MapContent() {
  const searchParams = useSearchParams();
  const [trips, setTrips] = useState<TripOption[]>([]);
  const [selectedTripId, setSelectedTripId] = useState<string>("");
  const [selectedTripObj, setSelectedTripObj] = useState<TripOption | null>(null);
  const [intel, setIntel] = useState<MapIntelligenceResponse | null>(null);
  const [dayFilter, setDayFilter] = useState<string>("all");
  const [showGateways, setShowGateways] = useState(true);
  const [showNearbyAttractions, setShowNearbyAttractions] = useState(true);
  const [showNearbyRestaurants, setShowNearbyRestaurants] = useState(true);
  const [mapNote, setMapNote] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<{ map_provider?: { note?: string } }>("/api/integrations/status", {
      auth: false,
    })
      .then((res) => {
        if (res.map_provider?.note) setMapNote(res.map_provider.note);
      })
      .catch(() => {});

    if (!getToken()) return;
    apiRequest<{ trips: TripOption[] }>("/api/trips")
      .then((res) => {
        const paramId = searchParams.get("tripId");
        const uniqueTrips = dedupeTripsForSelector(res.trips || [], paramId, "route");
        setTrips(uniqueTrips);
        const chosen = paramId
          ? uniqueTrips.find((t) => String(t.id) === paramId) || uniqueTrips[0]
          : uniqueTrips[0];
        if (chosen) {
          setSelectedTripId(String(chosen.id));
          setSelectedTripObj(chosen);
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load trips."));
  }, [searchParams]);

  useEffect(() => {
    if (!selectedTripId) return;
    const found = trips.find((t) => String(t.id) === selectedTripId) || null;
    if (found) setSelectedTripObj(found);
    const q = dayFilter === "all" ? "" : `?day=${dayFilter}`;
    apiRequest<MapIntelligenceResponse>(`/api/trips/${selectedTripId}/map-intelligence${q}`)
      .then(setIntel)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load map intelligence."));
  }, [selectedTripId, dayFilter, trips]);

  const pins: MapPinPoint[] = useMemo(() => {
    if (!intel) {
      return [
        { id: "p-stn", label: "Ooty Railway Station (UAM)", category: "station", lat: 11.4064, lon: 76.6939 },
        { id: "p-air", label: "Coimbatore Airport (CJB)", category: "airport", lat: 11.4250, lon: 76.6800 },
        { id: "p-htl", label: "Meadows Walk Boutique Stay", category: "hotel", lat: 11.4136, lon: 76.7055 },
        { id: "p-bg", label: "Government Botanical Gardens", category: "nature", lat: 11.4189, lon: 76.7114 },
        { id: "p-rest", label: "Earl's Secret Cafe", category: "food", lat: 11.4170, lon: 76.7042 },
      ];
    }

    const out: MapPinPoint[] = [];
    const seenIds = new Set<string>();
    const seenStems = new Set<string>();
    const pushUniquePin = (pin: MapPinPoint, skipIfNearSameCategory = false) => {
      if (seenIds.has(pin.id)) return;
      const stem = normalizeMapPlaceStem(pin.label);
      if (stem && seenStems.has(stem) && pin.category !== "transit") return;
      if (
        skipIfNearSameCategory &&
        out.some((existing) => isNearSameSpot(existing.lat, existing.lon, pin.lat, pin.lon))
      ) {
        return;
      }
      seenIds.add(pin.id);
      if (stem) seenStems.add(stem);
      out.push(pin);
    };

    if (showGateways) {
      for (const gw of intel.gateways) {
        pushUniquePin(gw);
      }
    }
    if (intel.accommodation) {
      pushUniquePin(intel.accommodation);
    }
    for (const p of intel.itinerary_pins) {
      // Avoid duplicate stay marker right on top of the Stay base pin
      if (
        p.category.toLowerCase() === "checkin" &&
        intel.accommodation &&
        isNearSameSpot(p.lat, p.lon, intel.accommodation.lat, intel.accommodation.lon)
      ) {
        continue;
      }
      pushUniquePin(p);
    }

    if (showNearbyAttractions) {
      for (const a of intel.nearby_attractions) {
        if (!a.already_scheduled && a.lat && a.lon) {
          pushUniquePin(
            {
              id: `near-${normalizeMapPlaceStem(a.name)}`,
              label: `Nearby: ${a.name}`,
              category: a.category || "attraction",
              lat: a.lat,
              lon: a.lon,
            },
            true
          );
        }
      }
    }
    if (showNearbyRestaurants) {
      for (const r of intel.nearby_restaurants) {
        if (!r.already_scheduled && r.lat && r.lon) {
          pushUniquePin(
            {
              id: `rest-${normalizeMapPlaceStem(r.name)}`,
              label: `Dining: ${r.name}`,
              category: "food",
              lat: r.lat,
              lon: r.lon,
            },
            true
          );
        }
      }
    }
    return out;
  }, [intel, showGateways, showNearbyAttractions, showNearbyRestaurants]);

  const uniqueNearbyAttractions = useMemo(() => {
    if (!intel) return [];
    const seen = new Set<string>();
    return intel.nearby_attractions.filter((a) => {
      const stem = normalizeMapPlaceStem(a.name);
      if (!stem || seen.has(stem)) return false;
      seen.add(stem);
      return true;
    });
  }, [intel]);

  const uniqueNearbyRestaurants = useMemo(() => {
    if (!intel) return [];
    const seen = new Set<string>();
    return intel.nearby_restaurants.filter((r) => {
      const stem = normalizeMapPlaceStem(r.name);
      if (!stem || seen.has(stem)) return false;
      seen.add(stem);
      return true;
    });
  }, [intel]);

  return (
    <div className="space-y-6">
      {error && <StatusNotice type="error" message={error} />}

      <Card className="p-5 space-y-4">
        <div className="flex flex-wrap items-center gap-4">
          <div className="min-w-[240px] flex-1">
            <label className="block text-xs font-medium text-[#75675A] mb-1">
              Select Journey Itinerary
            </label>
            <Select
              value={selectedTripId}
              onChange={(e) => {
                setSelectedTripId(e.target.value);
                setDayFilter("all");
              }}
            >
              {trips.length === 0 ? (
                <option value="">Interactive Route Preview (Sign in &amp; create a trip to map your itinerary)</option>
              ) : (
                trips.map((t) => (
                  <option key={t.id} value={String(t.id)}>
                    {formatTripOptionLabel(t)}
                  </option>
                ))
              )}
            </Select>
          </div>

          {selectedTripObj && (
            <div className="w-44">
              <label className="block text-xs font-medium text-[#75675A] mb-1">Day Filter</label>
              <Select value={dayFilter} onChange={(e) => setDayFilter(e.target.value)}>
                <option value="all">All Days</option>
                {Array.from({ length: selectedTripObj.days }, (_, i) => i + 1).map((d) => (
                  <option key={d} value={String(d)}>
                    Day {d}
                  </option>
                ))}
              </Select>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs text-[#30251F] pt-2 border-t border-[#E6DDCF]">
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={showGateways}
              onChange={(e) => setShowGateways(e.target.checked)}
              className="accent-[#30251F]"
            />
            Station &amp; Airport Gateways
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={showNearbyAttractions}
              onChange={(e) => setShowNearbyAttractions(e.target.checked)}
              className="accent-[#30251F]"
            />
            Nearby Attractions
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={showNearbyRestaurants}
              onChange={(e) => setShowNearbyRestaurants(e.target.checked)}
              className="accent-[#30251F]"
            />
            Restaurants
          </label>
        </div>
      </Card>

      <Card>
        <CardContent className="p-6">
          <TravelMapCanvas
            pins={pins}
            originLabel={normalizePlaceLabel(intel?.origin || "Hyderabad")}
            destinationLabel={normalizePlaceLabel(intel?.destination || "Ooty")}
            routeSegments={intel?.route_segments}
            stopMarkers={
              intel?.stops_plan?.map((sp, i) => ({
                id: `stop-${sp.stop_index ?? i}`,
                stopNumber: (sp.stop_index ?? i) + 1,
                destination: sp.destination,
                days: sp.days,
                lat: sp.latitude,
                lon: sp.longitude,
                highlights: sp.top_attractions,
              })) || undefined
            }
            mapProviderNote={
              intel?.route_plan?.routing_source === "azure_maps_live"
                ? "Azure Maps Live Routing Connected"
                : mapNote
            }
          />
        </CardContent>
      </Card>

      {/* Route Legs & Local Transportation Intelligence */}
      {intel && (
        <div className="grid lg:grid-cols-12 gap-6 items-start">
          <Card className="lg:col-span-7">
            <CardHeader className="border-b border-[#D5C5AA]/75 flex flex-row items-center justify-between">
              <div>
                <SectionLabel>Directions &amp; Local Transit</SectionLabel>
                <h3 className="type-card-heading text-[#30251F] mt-1 flex items-center gap-2 tabular-nums">
                  <Navigation className="h-4 w-4 text-[#A77B55]" />
                  Route Legs ({intel.route_plan.total_distance_km} km · ~
                  {intel.route_plan.total_travel_mins}m)
                </h3>
              </div>
              <Badge variant="default">{intel.route_plan.routing_source}</Badge>
            </CardHeader>
            <CardContent className="pt-5 space-y-3 text-xs tabular-nums">
              {intel.route_plan.legs.length === 0 ? (
                <p className="text-[#75675A]">Select All Days or a day with multiple stops to inspect leg distances.</p>
              ) : (
                intel.route_plan.legs.map((leg) => (
                  <div
                    key={leg.leg_index}
                    className="p-4 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-medium text-[#30251F] flex items-center gap-1.5">
                        <span>{leg.from_label}</span>
                        <ArrowRight className="h-3.5 w-3.5 text-[#A77B55]" />
                        <span>{leg.to_label}</span>
                      </p>
                      <a
                        href={leg.directions_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-[#A77B55] hover:underline font-medium"
                      >
                        OSM Directions ↗
                      </a>
                    </div>
                    <p className="text-[#75675A]">
                      Distance: <strong>{leg.distance_km} km</strong> · Est. Travel:{" "}
                      <strong>{leg.estimated_duration_mins} mins</strong> · Recommended:{" "}
                      <span className="text-[#30251F]">{leg.recommended_transport}</span>
                    </p>
                    <div className="grid sm:grid-cols-3 gap-2">
                      {leg.transport_options.map((opt) => (
                        <div
                          key={opt.mode}
                          className={`p-2.5 rounded-lg border ${
                            opt.recommended
                              ? "bg-[#EEF0E6]/80 border-[#777A60]"
                              : "bg-[#FFFCF5] border-[#E6DDCF]"
                          }`}
                        >
                          <div className="flex justify-between font-medium text-[#30251F]">
                            <span className="truncate">{opt.mode}</span>
                            <span>{formatINR(opt.estimated_fare_inr)}</span>
                          </div>
                          <p className="text-[11px] text-[#75675A] mt-0.5">
                            ~{opt.estimated_duration_mins}m · {opt.reason}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card className="lg:col-span-5">
            <CardHeader className="border-b border-[#E6DDCF]">
              <SectionLabel>Explore Nearby</SectionLabel>
              <h3 className="font-editorial text-2xl text-[#30251F] mt-1 flex items-center gap-2">
                <Compass className="h-4 w-4 text-[#A77B55]" />
                Attractions &amp; Dining Near Stay
              </h3>
            </CardHeader>
            <CardContent className="pt-5 space-y-4 text-xs">
              <div className="space-y-2 tabular-nums">
                <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#75675A]">
                  Nearby Attractions
                </p>
                {uniqueNearbyAttractions.slice(0, 5).map((a) => (
                  <div
                    key={a.name}
                    className="p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex justify-between items-center gap-2"
                  >
                    <div>
                      <p className="font-medium text-[#30251F]">{a.name}</p>
                      <p className="text-[#75675A] capitalize">
                        {a.category}
                        {a.distance_from_stay_km !== null ? ` · ${a.distance_from_stay_km} km from stay` : ""}
                      </p>
                    </div>
                    <Badge variant={a.already_scheduled ? "olive" : "default"}>
                      {a.already_scheduled ? "In Plan" : a.cost_inr > 0 ? formatINR(a.cost_inr) : "Free"}
                    </Badge>
                  </div>
                ))}
              </div>

              <div className="space-y-2">
                <p className="text-[11px] uppercase tracking-[0.14em] text-[#75675A] flex items-center gap-1">
                  <Utensils className="h-3 w-3 text-[#A77B55]" /> Local Restaurants
                </p>
                {uniqueNearbyRestaurants.map((r) => (
                  <div
                    key={r.name}
                    className="p-3 rounded-xl bg-[#FFFCF5] border border-[#E6DDCF] flex justify-between items-center gap-2"
                  >
                    <div>
                      <p className="font-medium text-[#30251F]">{r.name}</p>
                      <p className="text-[#75675A]">
                        {r.cuisine}
                        {r.distance_from_stay_km !== null ? ` · ${r.distance_from_stay_km} km` : ""}
                      </p>
                    </div>
                    {r.already_scheduled ? (
                      <Badge variant="olive">In Plan</Badge>
                    ) : (
                      <span className="font-medium text-[#30251F]">~{formatINR(r.avg_cost_inr)}</span>
                    )}
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      <Card>
        <CardContent className="p-6 space-y-4">
          <div>
            <SectionLabel>Waypoint Index</SectionLabel>
            <h3 className="font-editorial text-2xl text-[#30251F] mt-1 flex items-center gap-2">
              <Bus className="h-4 w-4 text-[#A77B55]" />
              Geolocated Stops ({pins.length})
            </h3>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            {pins.map((p, idx) => (
              <div
                key={p.id}
                className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80"
              >
                <p className="font-medium text-[#30251F]">
                  {idx + 1}. {p.label}
                </p>
                <p className="text-[#75675A] mt-0.5 capitalize">
                  {p.category} {p.day ? `· Day ${p.day}` : ""} {p.time ? `· ${p.time}` : ""}
                </p>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

export default function InteractiveMapPage() {
  return (
    <AppShell
      title="Local Transport & Map Intelligence"
      subtitle="Gateways, stays, attractions, restaurants, route legs & local transit recommendations"
    >
      <Suspense fallback={<div className="p-8 text-sm text-[#75675A]">Loading map...</div>}>
        <MapContent />
      </Suspense>
    </AppShell>
  );
}
