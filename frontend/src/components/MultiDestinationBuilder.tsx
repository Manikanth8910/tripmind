"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  ArrowUp,
  ChevronDown,
  ChevronUp,
  Compass,
  GripVertical,
  Hotel,
  MapPin,
  Plus,
  Route,
  Sparkles,
  Trash2,
} from "lucide-react";
import { MultiRouteSegment, MultiStopMarker, TravelMapCanvas } from "@/components/TravelMapCanvas";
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
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { getDestinationImage } from "@/lib/imagery";
import { formatINR } from "@/lib/utils";

export interface PlannerStopDraft {
  id: string;
  destination: string;
  days: number;
  stay_preference?: string;
  notes?: string;
}

export interface StopPreviewData {
  stop_index: number;
  destination: string;
  state: string;
  country: string;
  days: number;
  suggested_days: number;
  recommended_duration: string;
  latitude: number;
  longitude: number;
  nearest_railway_station: string;
  station_code: string;
  image_url?: string | null;
  overview: string;
  best_time_to_visit: string;
  stay_preference: string;
  notes: string;
  recommended_accommodation?: {
    name?: string;
    price_per_night?: number;
    distance_to_attractions_km?: number;
  };
  top_attractions?: Array<{ name: string; category?: string; cost_inr?: number; description?: string }>;
  local_experiences?: string[];
  local_transportation?: string[];
  estimated_daily_budget_inr: number;
  estimated_stop_total_inr: number;
}

export interface RoutePreviewResponse {
  origin: string;
  origin_coords: { lat: number; lon: number };
  return_to_origin: boolean;
  total_days: number;
  total_distance_km: number;
  total_travel_hours: number;
  suggested_optimized_order: string[];
  optimized_distance_km: number;
  optimized_travel_hours: number;
  optimization_saves_km: number;
  optimization_saves_hours: number;
  is_already_optimal: boolean;
  impractical_warnings: string[];
  route_segments: MultiRouteSegment[];
  stops: StopPreviewData[];
  recommended_companion_destinations: Array<{
    name: string;
    state: string;
    tagline: string;
    distance_from_circuit_km: number;
    recommended_days: string;
    avg_daily_budget_inr: number;
    categories: string[];
    image_url?: string | null;
    top_spots?: string[];
    detour_extra_km?: number;
    detour_extra_hours?: number;
    suggested_stop_days?: number;
    extra_transport_inr?: number;
    extra_stay_local_inr?: number;
    extra_expense_total?: number;
    extra_expense_per_person?: number;
  }>;
  route_alternatives?: {
    option_a: {
      label: string;
      stops: string[];
      stop_count: number;
      total_days: number;
      total_distance_km: number;
      total_travel_hours: number;
      transfers_count: number;
      estimated_total_inr: number;
      pro: string;
      con: string;
    };
    option_b: {
      label: string;
      stops: string[];
      stop_count: number;
      total_days: number;
      total_distance_km: number;
      total_travel_hours: number;
      transfers_count: number;
      estimated_total_inr: number;
      saved_km: number;
      saved_hours: number;
      saved_cost_inr: number;
      pro: string;
      con: string;
    };
  } | null;
  estimated_intercity_transport_total: number;
  estimated_combined_trip_total: number;
}

interface CatalogDestination {
  id: number;
  name: string;
  state: string;
  tagline: string;
  avg_daily_budget_inr: number;
  image_url?: string | null;
}

const POPULAR_CIRCUIT_PRESETS = [
  {
    label: "Gokarna · Murudeshwar · Dandeli",
    stops: [
      { destination: "Gokarna", days: 2 },
      { destination: "Murudeshwar", days: 1 },
      { destination: "Dandeli", days: 2 },
    ],
  },
  {
    label: "Mysore · Coorg · Ooty",
    stops: [
      { destination: "Mysore", days: 2 },
      { destination: "Coorg", days: 2 },
      { destination: "Ooty", days: 2 },
    ],
  },
];

interface MultiDestinationBuilderProps {
  origin: string;
  stops: PlannerStopDraft[];
  onStopsChange: (next: PlannerStopDraft[]) => void;
  returnToOrigin: boolean;
  onReturnToOriginChange: (val: boolean) => void;
  travellersCount: number;
  budgetPerPerson: number;
  startDate: string;
  accommodationPreference: string;
  interests: string[];
  onPreviewUpdate?: (preview: RoutePreviewResponse | null) => void;
  compactMode?: boolean;
}

export function MultiDestinationBuilder({
  origin,
  stops,
  onStopsChange,
  returnToOrigin,
  onReturnToOriginChange,
  travellersCount,
  budgetPerPerson,
  startDate,
  accommodationPreference,
  interests,
  onPreviewUpdate,
  compactMode = false,
}: MultiDestinationBuilderProps) {
  const [searchText, setSearchText] = useState("");
  const [catalog, setCatalog] = useState<CatalogDestination[]>([]);
  const [duplicatePending, setDuplicatePending] = useState<string | null>(null);
  const [expandedStopId, setExpandedStopId] = useState<string | null>(null);
  const [dragIndex, setDragIndex] = useState<number | null>(null);
  const [dragOverIndex, setDragOverIndex] = useState<number | null>(null);
  const [preview, setPreview] = useState<RoutePreviewResponse | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);

  useEffect(() => {
    apiRequest<{ destinations: CatalogDestination[] }>("/api/destinations", { auth: false })
      .then((res) => setCatalog(res.destinations || []))
      .catch(() => {});
  }, []);

  const stopsPayloadKey = useMemo(
    () =>
      JSON.stringify({
        origin: origin.trim(),
        returnToOrigin,
        travellersCount,
        budgetPerPerson,
        startDate,
        accommodationPreference,
        stops: stops.map((s) => ({
          destination: s.destination.trim(),
          days: s.days,
          stay_preference: s.stay_preference || accommodationPreference,
        })),
      }),
    [origin, returnToOrigin, travellersCount, budgetPerPerson, startDate, accommodationPreference, stops]
  );

  useEffect(() => {
    const validStops = stops.filter((s) => s.destination.trim().length >= 2);
    if (!origin.trim() || validStops.length === 0) {
      setPreview(null);
      onPreviewUpdate?.(null);
      return;
    }
    const timer = setTimeout(() => {
      setLoadingPreview(true);
      apiRequest<RoutePreviewResponse>("/api/trips/route-preview", {
        method: "POST",
        body: JSON.stringify({
          origin: origin.trim(),
          stops: validStops.map((s) => ({
            destination: s.destination.trim(),
            days: s.days,
            stay_preference: s.stay_preference || accommodationPreference,
            notes: s.notes || "",
          })),
          return_to_origin: returnToOrigin,
          travellers_count: travellersCount,
          budget_per_person: budgetPerPerson,
          start_date: startDate || undefined,
          accommodation_preference: accommodationPreference,
          interests,
        }),
      })
        .then((res) => {
          setPreview(res);
          onPreviewUpdate?.(res);
        })
        .catch(() => {})
        .finally(() => setLoadingPreview(false));
    }, 260);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stopsPayloadKey]);

  const filteredCatalog = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    if (!q) return catalog.slice(0, 8);
    return catalog
      .filter(
        (d) =>
          d.name.toLowerCase().includes(q) ||
          d.state.toLowerCase().includes(q) ||
          d.tagline.toLowerCase().includes(q)
      )
      .slice(0, 8);
  }, [catalog, searchText]);

  const addStop = (rawName: string, allowDuplicate = false, defaultDays = 2) => {
    const clean = rawName.trim();
    if (clean.length < 2) return;
    const exists = stops.some((s) => s.destination.trim().toLowerCase() === clean.toLowerCase());
    if (exists && !allowDuplicate) {
      setDuplicatePending(clean);
      return;
    }
    setDuplicatePending(null);
    const id = `${clean.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-${Date.now()}-${Math.random()
      .toString(36)
      .slice(2, 6)}`;
    onStopsChange([
      ...stops,
      {
        id,
        destination: clean,
        days: defaultDays,
        stay_preference: accommodationPreference,
        notes: "",
      },
    ]);
    setSearchText("");
  };

  const removeStop = (id: string) => {
    onStopsChange(stops.filter((s) => s.id !== id));
  };

  const moveStop = (fromIdx: number, toIdx: number) => {
    if (fromIdx === toIdx || toIdx < 0 || toIdx >= stops.length) return;
    const copy = [...stops];
    const [moved] = copy.splice(fromIdx, 1);
    copy.splice(toIdx, 0, moved);
    onStopsChange(copy);
  };

  const updateStopField = (id: string, patch: Partial<PlannerStopDraft>) => {
    onStopsChange(stops.map((s) => (s.id === id ? { ...s, ...patch } : s)));
  };

  const applyOptimizedOrder = () => {
    if (!preview?.suggested_optimized_order?.length) return;
    const remaining = [...stops];
    const reordered: PlannerStopDraft[] = [];
    for (const targetName of preview.suggested_optimized_order) {
      const idx = remaining.findIndex(
        (s) => s.destination.trim().toLowerCase() === targetName.trim().toLowerCase()
      );
      if (idx !== -1) {
        reordered.push(remaining.splice(idx, 1)[0]);
      }
    }
    onStopsChange([...reordered, ...remaining]);
  };

  const stopMarkers: MultiStopMarker[] = useMemo(() => {
    if (!preview?.stops) return [];
    return preview.stops.map((s, idx) => ({
      id: `marker-${idx}-${s.destination}`,
      stopNumber: idx + 1,
      destination: s.destination,
      days: s.days,
      lat: s.latitude,
      lon: s.longitude,
      highlights: (s.top_attractions || []).map((a) => a.name).slice(0, 3),
    }));
  }, [preview]);

  return (
    <div className="space-y-5">
      {/* Add Destination + Presets */}
      <div className="rounded-2xl bg-[#F1EBDD]/75 border border-[#D5C5AA] p-4 sm:p-5 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <SectionLabel>Multi-Destination Circuit</SectionLabel>
            <p className="text-xs text-[#75675A] mt-0.5">
              Search, add, and drag-reorder connected destinations inside one journey.
            </p>
          </div>
          {!compactMode && (
            <div className="flex flex-wrap gap-1.5">
              {POPULAR_CIRCUIT_PRESETS.map((preset) => (
                <button
                  key={preset.label}
                  type="button"
                  onClick={() =>
                    onStopsChange(
                      preset.stops.map((ps, i) => ({
                        id: `preset-${i}-${ps.destination.toLowerCase()}`,
                        destination: ps.destination,
                        days: ps.days,
                        stay_preference: accommodationPreference,
                        notes: "",
                      }))
                    )
                  }
                  className="px-2.5 py-1 rounded-full text-[11px] font-medium bg-[#FFFCF5] border border-[#D5C5AA] text-[#30251F] hover:border-[#A77B55] hover:bg-[#F8F4EA] cursor-pointer transition-colors"
                >
                  <Sparkles className="inline h-3 w-3 text-[#A77B55] mr-1" />
                  {preset.label}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="flex flex-wrap gap-2">
          <div className="relative flex-1 min-w-[220px]">
            <Input
              value={searchText}
              onChange={(e) => {
                setSearchText(e.target.value);
                setDuplicatePending(null);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  addStop(searchText);
                }
              }}
              placeholder="Search or enter destination (e.g. Gokarna, Murudeshwar, Dandeli)"
            />
          </div>
          <Button
            type="button"
            variant="secondary"
            onClick={() => addStop(searchText)}
            disabled={searchText.trim().length < 2}
          >
            <Plus className="h-4 w-4" /> Add Destination
          </Button>
        </div>

        {/* Duplicate Warning with Explicit Intentional Revisit Option */}
        {duplicatePending && (
          <div className="p-3 rounded-xl bg-[#FAF1E4] border border-[#E6D3BC] flex flex-wrap items-center justify-between gap-2 text-xs text-[#30251F]">
            <span>
              <strong>{duplicatePending}</strong> is already in your route order. Did you intend to
              revisit it on the return leg?
            </span>
            <div className="flex items-center gap-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => setDuplicatePending(null)}
              >
                Cancel
              </Button>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => addStop(duplicatePending, true)}
              >
                Add Revisit Stop
              </Button>
            </div>
          </div>
        )}

        {/* Quick Search Catalog Chips */}
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="text-[#75675A] mr-1">Catalog:</span>
          {filteredCatalog.map((d) => {
            const already = stops.some(
              (s) => s.destination.trim().toLowerCase() === d.name.toLowerCase()
            );
            return (
              <button
                key={d.id}
                type="button"
                onClick={() => addStop(d.name)}
                className={`px-2.5 py-1 rounded-full border transition-colors cursor-pointer ${
                  already
                    ? "bg-[#30251F] text-[#FFFCF5] border-[#30251F]"
                    : "bg-[#FFFCF5] text-[#5D534A] border-[#D5C5AA] hover:border-[#A77B55] hover:text-[#30251F]"
                }`}
              >
                {already ? "✓ " : "+ "}
                {d.name}
              </button>
            );
          })}
        </div>
      </div>

      {/* Route Sequence Optimization Suggestion & Impractical Route Warnings */}
      {preview && !preview.is_already_optimal && preview.optimization_saves_km >= 12 && (
        <div className="rounded-2xl bg-[#30251F] text-[#FFFCF5] p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-0.5 text-xs">
            <p className="text-[11px] uppercase tracking-[0.14em] text-[#D8B491] flex items-center gap-1.5">
              <Route className="h-3.5 w-3.5" /> Route Sequence Suggestion
            </p>
            <p className="font-medium text-sm">
              Reordering stops as{" "}
              <span className="text-[#D8B491]">
                {preview.origin} → {preview.suggested_optimized_order.join(" → ")}
                {returnToOrigin ? ` → ${preview.origin}` : ""}
              </span>{" "}
              saves ~{preview.optimization_saves_km} km (~{preview.optimization_saves_hours}h est.)
            </p>
          </div>
          <Button type="button" size="sm" variant="secondary" onClick={applyOptimizedOrder}>
            Apply Efficient Order
          </Button>
        </div>
      )}

      {preview && preview.impractical_warnings.length > 0 && (
        <div className="rounded-2xl bg-[#FAF1E4] border border-[#E6D3BC] p-3.5 space-y-1 text-xs text-[#8D613A]">
          {preview.impractical_warnings.map((w, idx) => (
            <p key={idx} className="flex items-start gap-2">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
              <span>{w}</span>
            </p>
          ))}
        </div>
      )}

      {/* Route Metric Summary Strip + Return Option */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 rounded-2xl bg-[#FFFCF5] border border-[#D5C5AA] text-xs tabular-nums">
        <div className="flex flex-wrap items-center gap-4">
          <span>
            <strong className="text-[#30251F]">{stops.length}</strong>{" "}
            <span className="text-[#75675A]">stops</span>
          </span>
          <span>
            <strong className="text-[#30251F]">
              {stops.reduce((sum, s) => sum + Math.max(1, s.days), 0)}
            </strong>{" "}
            <span className="text-[#75675A]">total days</span>
          </span>
          {preview && (
            <>
              <span>
                <strong className="text-[#30251F]">~{preview.total_distance_km} km</strong>{" "}
                <span className="text-[#75675A]">route distance (est.)</span>
              </span>
              <span>
                <strong className="text-[#30251F]">~{preview.total_travel_hours}h</strong>{" "}
                <span className="text-[#75675A]">transit time (est.)</span>
              </span>
              <span>
                <strong className="text-[#A77B55]">
                  {formatINR(preview.estimated_intercity_transport_total)}
                </strong>{" "}
                <span className="text-[#75675A]">intercity transit est.</span>
              </span>
            </>
          )}
          {loadingPreview && <span className="text-[#A77B55]">Recalculating route...</span>}
        </div>

        <label className="flex items-center gap-2 cursor-pointer text-[#30251F]">
          <input
            type="checkbox"
            checked={returnToOrigin}
            onChange={(e) => onReturnToOriginChange(e.target.checked)}
            className="accent-[#30251F]"
          />
          <span>Return to {origin || "Origin"}</span>
        </label>
      </div>

      {/* Stage 2: Option A (Full Circuit) vs Option B (Focused Pacing Trade-Off) */}
      {!compactMode && preview?.route_alternatives && (
        <div className="rounded-2xl bg-[#FFFCF5] border border-[#D5C5AA] p-4 space-y-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <SectionLabel>Route &amp; Pacing Trade-Off Advisor</SectionLabel>
              <p className="font-medium text-[#30251F] mt-0.5">
                Compare full circuit coverage against deeper low-transit exploration
              </p>
            </div>
            <Badge variant="bronze" className="text-[10px]">
              Option A vs Option B
            </Badge>
          </div>
          <div className="grid sm:grid-cols-2 gap-3 tabular-nums">
            <div className="p-3.5 rounded-xl bg-[#F8F4EA] border border-[#30251F]/35 space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-[#30251F]">
                  {preview.route_alternatives.option_a.label}
                </span>
                <Badge variant="espresso" className="text-[10px]">Active</Badge>
              </div>
              <p className="text-[#5D534A] font-medium">
                {preview.route_alternatives.option_a.stops.join(" → ")}
              </p>
              <p className="text-[11px] text-[#75675A]">
                ~{preview.route_alternatives.option_a.total_distance_km} km · ~
                {preview.route_alternatives.option_a.total_travel_hours}h transit ·{" "}
                {preview.route_alternatives.option_a.transfers_count} legs · Est.{" "}
                {formatINR(preview.route_alternatives.option_a.estimated_total_inr)}
              </p>
              <p className="text-[11px] text-[#5B6647]">
                + {preview.route_alternatives.option_a.pro}
              </p>
              <p className="text-[11px] text-[#8D613A]">
                − {preview.route_alternatives.option_a.con}
              </p>
            </div>

            <div className="p-3.5 rounded-xl bg-[#EEF0E6]/75 border border-[#D6DAC9] space-y-1.5 flex flex-col justify-between">
              <div className="space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[#30251F]">
                    {preview.route_alternatives.option_b.label}
                  </span>
                  <Badge variant="olive" className="text-[10px]">
                    Saves {preview.route_alternatives.option_b.saved_km} km ·{" "}
                    {preview.route_alternatives.option_b.saved_hours}h
                  </Badge>
                </div>
                <p className="text-[#5D534A] font-medium">
                  {preview.route_alternatives.option_b.stops.join(" → ")}
                </p>
                <p className="text-[11px] text-[#75675A]">
                  ~{preview.route_alternatives.option_b.total_distance_km} km · ~
                  {preview.route_alternatives.option_b.total_travel_hours}h transit · Est.{" "}
                  {formatINR(preview.route_alternatives.option_b.estimated_total_inr)}
                </p>
                <p className="text-[11px] text-[#5B6647]">
                  + {preview.route_alternatives.option_b.pro}
                </p>
              </div>
              {preview.route_alternatives.option_b.stops.length >= 2 && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    const bStops = preview.route_alternatives!.option_b.stops;
                    const totalD = stops.reduce((s, st) => s + Math.max(1, st.days), 0);
                    const baseD = Math.max(1, Math.floor(totalD / bStops.length));
                    let rem = Math.max(0, totalD - baseD * bStops.length);
                    onStopsChange(
                      bStops.map((name, idx) => {
                        const existing = stops.find(
                          (st) => st.destination.trim().toLowerCase() === name.toLowerCase()
                        );
                        const addExtra = rem > 0 ? 1 : 0;
                        if (rem > 0) rem -= 1;
                        return {
                          id: existing?.id || `optb-${idx}-${Date.now()}`,
                          destination: name,
                          days: baseD + addExtra,
                          stay_preference: existing?.stay_preference || accommodationPreference,
                          notes: existing?.notes || "",
                        };
                      })
                    );
                  }}
                >
                  Switch to Option B (Less Travel)
                </Button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Ordered Vertical Journey Timeline with Drag-and-Drop & Per-Destination Details */}
      <div className="space-y-2.5">
        <div className="flex items-center gap-2 px-3 py-2 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] text-xs text-[#75675A]">
          <MapPin className="h-3.5 w-3.5 text-[#777A60]" />
          <span>
            Starting Point:{" "}
            <strong className="text-[#30251F]">{origin || "Select Origin"}</strong>
          </span>
        </div>

        {stops.length === 0 && (
          <div className="rounded-2xl border border-dashed border-[#D5C5AA] bg-[#F8F4EA]/60 p-6 text-center text-xs text-[#75675A]">
            No stops added yet. Search a destination above or pick from the catalog chips to start
            your multi-destination circuit.
          </div>
        )}

        {stops.map((stop, idx) => {
          const stopMeta = preview?.stops?.[idx];
          const inboundLeg = preview?.route_segments?.[idx];
          const isExpanded = expandedStopId === stop.id;

          return (
            <div key={stop.id} className="space-y-2">
              {inboundLeg && (
                <div className="ml-5 pl-4 border-l-2 border-dashed border-[#D5C5AA] py-1 flex flex-wrap items-center gap-2 text-[11px] text-[#75675A] tabular-nums">
                  <ArrowRight className="h-3 w-3 text-[#A77B55]" />
                  <span className="font-medium text-[#30251F]">
                    {inboundLeg.from_name} → {inboundLeg.to_name}
                  </span>
                  <span>
                    ~{inboundLeg.distance_km} km · ~{inboundLeg.estimated_hours}h est.
                  </span>
                  {inboundLeg.mode_label && (
                    <span className="text-[#8D613A]">· {inboundLeg.mode_label}</span>
                  )}
                </div>
              )}

              <div
                draggable
                onDragStart={() => setDragIndex(idx)}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOverIndex(idx);
                }}
                onDragLeave={() => setDragOverIndex(null)}
                onDrop={(e) => {
                  e.preventDefault();
                  if (dragIndex !== null && dragIndex !== idx) {
                    moveStop(dragIndex, idx);
                  }
                  setDragIndex(null);
                  setDragOverIndex(null);
                }}
                onDragEnd={() => {
                  setDragIndex(null);
                  setDragOverIndex(null);
                }}
                className={`rounded-2xl border transition-all bg-[#FFFCF5] ${
                  dragOverIndex === idx
                    ? "border-[#A77B55] ring-2 ring-[#A77B55]/30"
                    : "border-[#D5C5AA]"
                }`}
              >
                <div className="p-4 flex flex-wrap items-center gap-3.5">
                  <div
                    className="cursor-grab active:cursor-grabbing text-[#75675A] hover:text-[#30251F] flex items-center gap-1.5"
                    title="Drag to reorder destination"
                  >
                    <GripVertical className="h-4 w-4" />
                    <span className="h-6 w-6 rounded-full bg-[#30251F] text-[#FFFCF5] text-xs font-semibold flex items-center justify-center">
                      {idx + 1}
                    </span>
                  </div>

                  <div className="h-12 w-16 rounded-xl overflow-hidden shrink-0 border border-[#E6DDCF] hidden sm:block">
                    <EditorialImage
                      src={getDestinationImage(stop.destination, stopMeta?.image_url)}
                      alt={stop.destination}
                      className="h-full w-full object-cover"
                    />
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 className="font-editorial text-xl text-[#30251F] truncate">
                        {stopMeta?.destination || stop.destination}
                      </h4>
                      {stopMeta?.state && (
                        <span className="text-[11px] uppercase tracking-[0.12em] text-[#A77B55] font-medium">
                          {stopMeta.state}
                        </span>
                      )}
                      {stopMeta?.recommended_duration && (
                        <Badge variant="default" className="text-[10px]">
                          Suggested: {stopMeta.recommended_duration}
                        </Badge>
                      )}
                    </div>
                    <p className="text-xs text-[#75675A] truncate mt-0.5">
                      {stopMeta?.top_attractions?.length
                        ? stopMeta.top_attractions
                            .slice(0, 3)
                            .map((a) => a.name)
                            .join(" · ")
                        : "Resolving attractions, stay & transit options..."}
                    </p>
                  </div>

                  <div className="flex items-center gap-2">
                    <div className="w-24">
                      <label className="block text-[10px] uppercase tracking-[0.1em] text-[#75675A] mb-0.5">
                        Days
                      </label>
                      <NumericInput
                        min={1}
                        max={21}
                        fallback={2}
                        value={stop.days}
                        onValueChange={(val) =>
                          updateStopField(stop.id, { days: Math.max(1, Math.round(val)) })
                        }
                      />
                    </div>

                    <div className="flex items-center gap-1 pt-4">
                      <button
                        type="button"
                        disabled={idx === 0}
                        onClick={() => moveStop(idx, idx - 1)}
                        className="p-1.5 rounded-lg border border-[#E6DDCF] text-[#75675A] hover:text-[#30251F] disabled:opacity-35 cursor-pointer"
                        title="Move stop earlier"
                      >
                        <ArrowUp className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        disabled={idx === stops.length - 1}
                        onClick={() => moveStop(idx, idx + 1)}
                        className="p-1.5 rounded-lg border border-[#E6DDCF] text-[#75675A] hover:text-[#30251F] disabled:opacity-35 cursor-pointer"
                        title="Move stop later"
                      >
                        <ArrowDown className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setExpandedStopId(isExpanded ? null : stop.id)}
                        className="p-1.5 rounded-lg border border-[#E6DDCF] text-[#75675A] hover:text-[#30251F] cursor-pointer"
                        title="Inspect destination details & notes"
                      >
                        {isExpanded ? (
                          <ChevronUp className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronDown className="h-3.5 w-3.5" />
                        )}
                      </button>
                      <button
                        type="button"
                        onClick={() => removeStop(stop.id)}
                        className="p-1.5 rounded-lg border border-[#E6DDCF] text-[#75675A] hover:text-[#8F4133] cursor-pointer"
                        title="Remove destination"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                </div>

                {/* Expanded Per-Destination Planning Section */}
                {isExpanded && (
                  <div className="px-4 pb-4 pt-3 border-t border-[#E6DDCF] bg-[#F8F4EA]/70 rounded-b-2xl space-y-4 text-xs">
                    {stopMeta?.overview && (
                      <p className="text-[#5D534A] leading-relaxed">{stopMeta.overview}</p>
                    )}

                    <div className="grid sm:grid-cols-3 gap-3">
                      <div className="p-3 rounded-xl bg-[#FFFCF5] border border-[#E6DDCF] space-y-1">
                        <p className="text-[10px] uppercase tracking-[0.12em] text-[#75675A] flex items-center gap-1">
                          <Hotel className="h-3 w-3 text-[#A77B55]" /> Stay Preference &amp; Rate
                        </p>
                        <Select
                          value={stop.stay_preference || accommodationPreference}
                          onChange={(e) =>
                            updateStopField(stop.id, { stay_preference: e.target.value })
                          }
                        >
                          <option value="budget">Boutique Hostel (Budget)</option>
                          <option value="balanced">Central Boutique (Balanced)</option>
                          <option value="comfort">Heritage Resort (Comfort)</option>
                        </Select>
                        {stopMeta?.recommended_accommodation?.name && (
                          <p className="text-[11px] text-[#75675A] pt-1">
                            e.g. {stopMeta.recommended_accommodation.name} (~
                            {formatINR(stopMeta.recommended_accommodation.price_per_night)}/night est.)
                          </p>
                        )}
                      </div>

                      <div className="p-3 rounded-xl bg-[#FFFCF5] border border-[#E6DDCF] space-y-1">
                        <p className="text-[10px] uppercase tracking-[0.12em] text-[#75675A] flex items-center gap-1">
                          <Compass className="h-3 w-3 text-[#A77B55]" /> Local Transit &amp; Railhead
                        </p>
                        <p className="font-medium text-[#30251F]">
                          {stopMeta?.nearest_railway_station || `${stop.destination} Station`}
                        </p>
                        {stopMeta?.local_transportation?.[0] && (
                          <p className="text-[11px] text-[#75675A]">
                            {stopMeta.local_transportation[0]}
                          </p>
                        )}
                      </div>

                      <div className="p-3 rounded-xl bg-[#FFFCF5] border border-[#E6DDCF] space-y-1 tabular-nums">
                        <p className="text-[10px] uppercase tracking-[0.12em] text-[#75675A]">
                          Est. Stay &amp; Local Expenses
                        </p>
                        <p className="text-base font-semibold text-[#30251F]">
                          {formatINR(stopMeta?.estimated_stop_total_inr || 0)}
                        </p>
                        <p className="text-[11px] text-[#75675A]">
                          ~{formatINR(stopMeta?.estimated_daily_budget_inr || 2800)}/person/day
                        </p>
                      </div>
                    </div>

                    {stopMeta?.top_attractions && stopMeta.top_attractions.length > 0 && (
                      <div>
                        <p className="text-[11px] font-medium text-[#30251F] mb-1.5">
                          Places to Visit &amp; Recommended Experiences
                        </p>
                        <div className="grid sm:grid-cols-2 gap-2">
                          {stopMeta.top_attractions.slice(0, 4).map((attr) => (
                            <div
                              key={attr.name}
                              className="p-2.5 rounded-lg bg-[#FFFCF5] border border-[#E6DDCF]"
                            >
                              <p className="font-medium text-[#30251F]">{attr.name}</p>
                              {attr.description && (
                                <p className="text-[11px] text-[#75675A] line-clamp-1 mt-0.5">
                                  {attr.description}
                                </p>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    <div>
                      <label className="block text-[11px] font-medium text-[#75675A] mb-1">
                        Destination Notes &amp; Preferences
                      </label>
                      <Input
                        value={stop.notes || ""}
                        onChange={(e) => updateStopField(stop.id, { notes: e.target.value })}
                        placeholder={`e.g. Prioritize sunset beach trail or river rafting in ${stop.destination}`}
                      />
                    </div>
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {/* Final Return or Finish Indicator */}
        {preview?.route_segments &&
          preview.route_segments.length > 0 &&
          preview.route_segments[preview.route_segments.length - 1]?.is_return_leg && (
            <div className="ml-5 pl-4 border-l-2 border-dashed border-[#A77B55] py-1 flex flex-wrap items-center gap-2 text-[11px] text-[#75675A] tabular-nums">
              <ArrowRight className="h-3 w-3 text-[#A77B55]" />
              <span>
                Return Leg:{" "}
                <strong className="text-[#30251F]">
                  {preview.route_segments[preview.route_segments.length - 1].from_name} →{" "}
                  {preview.route_segments[preview.route_segments.length - 1].to_name}
                </strong>{" "}
                (~{preview.route_segments[preview.route_segments.length - 1].distance_km} km · ~
                {preview.route_segments[preview.route_segments.length - 1].estimated_hours}h est.)
              </span>
            </div>
          )}
      </div>

      {/* Nearby Companion Suggestions with Dynamic Detour Expense Impact */}
      {!compactMode &&
        preview?.recommended_companion_destinations &&
        preview.recommended_companion_destinations.length > 0 && (
          <div className="rounded-2xl bg-[#FFFCF5] border border-[#E6DDCF] p-4 space-y-2.5">
            <SectionLabel>Suggested Nearby Destinations &amp; Detour Cost Impact</SectionLabel>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
              {preview.recommended_companion_destinations.map((comp) => (
                <button
                  key={comp.name}
                  type="button"
                  onClick={() => addStop(comp.name, false, comp.suggested_stop_days || 2)}
                  className="p-3 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] hover:border-[#A77B55] text-left transition-colors cursor-pointer space-y-1 flex flex-col justify-between"
                >
                  <div className="space-y-1">
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-medium text-xs text-[#30251F] truncate">{comp.name}</span>
                      <Plus className="h-3.5 w-3.5 text-[#A77B55] shrink-0" />
                    </div>
                    <p className="text-[11px] text-[#75675A] tabular-nums">
                      ~{comp.detour_extra_km ?? comp.distance_from_circuit_km} km detour · {comp.recommended_days}
                    </p>
                    {comp.top_spots && comp.top_spots.length > 0 && (
                      <p className="text-[10px] text-[#5D534A] line-clamp-1">
                        Spots: {comp.top_spots.join(", ")}
                      </p>
                    )}
                  </div>
                  {comp.extra_expense_total !== undefined && (
                    <p className="text-[11px] font-semibold text-[#8D613A] tabular-nums pt-1 border-t border-[#E6DDCF]">
                      +{formatINR(comp.extra_expense_total)} total (+{formatINR(comp.extra_expense_per_person)}/pax)
                    </p>
                  )}
                </button>
              ))}
            </div>
          </div>
        )}

      {/* Live Route Visualization Map */}
      {!compactMode && preview && preview.route_segments.length > 0 && (
        <Card>
          <CardContent className="p-4 sm:p-5">
            <TravelMapCanvas
              pins={[]}
              originLabel={preview.origin}
              destinationLabel={stops.map((s) => s.destination).join(" → ")}
              mapProviderNote="Interactive Circuit Route Map (Estimates)"
              routeSegments={preview.route_segments}
              stopMarkers={stopMarkers}
            />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
