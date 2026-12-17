"use client";

import React, { useMemo, useState } from "react";
import {
  CheckCircle2,
  Edit3,
  RefreshCw,
  Route,
  Users,
  X,
} from "lucide-react";
import { MultiDestinationBuilder, PlannerStopDraft } from "@/components/MultiDestinationBuilder";
import { MultiRouteSegment } from "@/components/TravelMapCanvas";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  SectionLabel,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { formatINR } from "@/lib/utils";

export interface TripStopPlan {
  stop_index: number;
  destination: string;
  state?: string;
  days: number;
  day_range?: [number, number];
  latitude: number;
  longitude: number;
  stay_preference?: string;
  notes?: string;
  recommended_accommodation?: { name?: string; price_per_night?: number };
  top_attractions?: string[];
  estimated_cost_breakdown?: {
    accommodation?: number;
    food?: number;
    local_transport?: number;
    activities?: number;
    total?: number;
  };
}

interface TripStopsManagerProps {
  tripId: number;
  origin: string;
  destination: string;
  startDate: string;
  travellersCount: number;
  budgetPerPerson: number;
  accommodationPreference: string;
  interests: string[];
  days: number;
  isMultiDestination: boolean;
  returnToOrigin: boolean;
  stopsPlan: TripStopPlan[];
  routeSegments: MultiRouteSegment[];
  routeSummary?: {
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
  onTripUpdated: () => Promise<void>;
  onNotify: (msg: string) => void;
  onError: (msg: string) => void;
  onShareGroup: () => void;
}

export function TripStopsManager({
  tripId,
  origin,
  destination,
  startDate,
  travellersCount,
  budgetPerPerson,
  accommodationPreference,
  interests,
  days,
  isMultiDestination,
  returnToOrigin,
  stopsPlan,
  routeSegments,
  routeSummary,
  onTripUpdated,
  onNotify,
  onError,
  onShareGroup,
}: TripStopsManagerProps) {
  const initialDrafts: PlannerStopDraft[] = useMemo(() => {
    if (stopsPlan && stopsPlan.length > 0) {
      return stopsPlan.map((s, idx) => ({
        id: `trip-stop-${idx}-${s.destination.toLowerCase()}`,
        destination: s.destination,
        days: s.days,
        stay_preference: s.stay_preference || accommodationPreference,
        notes: s.notes || "",
      }));
    }
    return [
      {
        id: "trip-stop-0",
        destination,
        days,
        stay_preference: accommodationPreference,
        notes: "",
      },
    ];
  }, [stopsPlan, destination, days, accommodationPreference]);

  const [editing, setEditing] = useState(false);
  const [draftStops, setDraftStops] = useState<PlannerStopDraft[]>(initialDrafts);
  const [draftReturn, setDraftReturn] = useState(returnToOrigin);
  const [saving, setSaving] = useState(false);
  const [regenIdx, setRegenIdx] = useState<number | null>(null);

  const openEditor = () => {
    setDraftStops(initialDrafts);
    setDraftReturn(returnToOrigin);
    setEditing(true);
  };

  const handleSaveStops = async () => {
    if (draftStops.length === 0) return;
    setSaving(true);
    try {
      await apiRequest(`/api/trips/${tripId}/stops`, {
        method: "PUT",
        body: JSON.stringify({
          origin,
          stops: draftStops.map((s) => ({
            destination: s.destination.trim(),
            days: Math.max(1, Number(s.days || 1)),
            stay_preference: s.stay_preference || accommodationPreference,
            notes: s.notes || "",
          })),
          return_to_origin: draftReturn,
          preserve_unaffected_stops: true,
        }),
      });
      setEditing(false);
      onNotify("Circuit stops, itinerary, route map & combined budget synchronized.");
      await onTripUpdated();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Could not update trip destinations.");
    } finally {
      setSaving(false);
    }
  };

  const handleRegenerateSegment = async (stopIdx: number, destName: string) => {
    setRegenIdx(stopIdx);
    try {
      await apiRequest(`/api/trips/${tripId}/regenerate-segment`, {
        method: "POST",
        body: JSON.stringify({ stop_index: stopIdx, destination: destName }),
      });
      onNotify(`Regenerated itinerary segment for ${destName} while keeping other stops unchanged.`);
      await onTripUpdated();
    } catch (err) {
      onError(err instanceof Error ? err.message : `Could not regenerate segment for ${destName}.`);
    } finally {
      setRegenIdx(null);
    }
  };

  return (
    <Card className="border-[#D5C5AA]">
      <CardHeader className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E6DDCF]">
        <div>
          <SectionLabel>
            {isMultiDestination ? "Connected Circuit Route" : "Destination & Circuit Controls"}
          </SectionLabel>
          <h3 className="font-editorial text-2xl text-[#30251F] mt-0.5 flex items-center gap-2">
            <Route className="h-4 w-4 text-[#A77B55]" />
            {isMultiDestination
              ? `${origin} → ${stopsPlan.map((s) => s.destination).join(" → ")}${returnToOrigin ? ` → ${origin}` : ""}`
              : `${origin} → ${destination}`}
          </h3>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" size="sm" variant="outline" onClick={onShareGroup}>
            <Users className="h-3.5 w-3.5" /> Share / Coordinate Group
          </Button>
          {!editing ? (
            <Button type="button" size="sm" variant="primary" onClick={openEditor}>
              <Edit3 className="h-3.5 w-3.5" />{" "}
              {isMultiDestination ? "Edit Stops, Order & Days" : "Expand to Multi-Destination"}
            </Button>
          ) : (
            <div className="flex items-center gap-2">
              <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
                <X className="h-3.5 w-3.5" /> Cancel
              </Button>
              <Button
                type="button"
                size="sm"
                variant="primary"
                disabled={saving}
                onClick={handleSaveStops}
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                {saving ? "Synchronizing..." : "Save & Sync Circuit"}
              </Button>
            </div>
          )}
        </div>
      </CardHeader>

      <CardContent className="pt-5 space-y-5">
        {editing ? (
          <MultiDestinationBuilder
            origin={origin}
            stops={draftStops}
            onStopsChange={setDraftStops}
            returnToOrigin={draftReturn}
            onReturnToOriginChange={setDraftReturn}
            travellersCount={travellersCount}
            budgetPerPerson={budgetPerPerson}
            startDate={startDate}
            accommodationPreference={accommodationPreference}
            interests={interests}
            compactMode={false}
          />
        ) : (
          isMultiDestination && (
            <div className="space-y-4">
              {routeSummary && (
                <div className="flex flex-wrap items-center gap-4 text-xs px-4 py-2.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75 tabular-nums">
                  <span>
                    Total Distance: <strong className="text-[#30251F]">~{routeSummary.total_distance_km ?? 0} km</strong> (est.)
                  </span>
                  <span>
                    Total Transit Time: <strong className="text-[#30251F]">~{routeSummary.total_travel_hours ?? 0}h</strong> (est.)
                  </span>
                  <span>
                    Inter-City Transit Budget:{" "}
                    <strong className="text-[#A77B55]">
                      {formatINR(routeSummary.intercity_transport_total ?? 0)}
                    </strong>
                  </span>
                </div>
              )}

              <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
                {stopsPlan.map((sp) => (
                  <div
                    key={`${sp.stop_index}-${sp.destination}`}
                    className="p-4 rounded-2xl bg-[#F8F4EA] border border-[#E6DDCF] flex flex-col justify-between gap-3 text-xs"
                  >
                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <Badge variant="espresso">
                          Stop {sp.stop_index + 1} · Days {sp.day_range?.[0]}–{sp.day_range?.[1]}
                        </Badge>
                        <span className="font-semibold text-[#A77B55] tabular-nums">
                          {formatINR(sp.estimated_cost_breakdown?.total || 0)}
                        </span>
                      </div>
                      <h4 className="font-editorial text-xl text-[#30251F]">{sp.destination}</h4>
                      {sp.recommended_accommodation?.name && (
                        <p className="text-[#75675A]">
                          Stay: <span className="text-[#30251F]">{sp.recommended_accommodation.name}</span>
                        </p>
                      )}
                      {sp.notes && <p className="italic text-[#75675A]">Note: {sp.notes}</p>}
                    </div>

                    <button
                      type="button"
                      disabled={regenIdx !== null}
                      onClick={() => handleRegenerateSegment(sp.stop_index, sp.destination)}
                      className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-xl border border-[#D5C5AA] bg-[#FFFCF5] text-[#30251F] hover:border-[#A77B55] transition-colors cursor-pointer disabled:opacity-50"
                    >
                      <RefreshCw className={`h-3 w-3 ${regenIdx === sp.stop_index ? "animate-spin" : ""}`} />
                      {regenIdx === sp.stop_index ? "Regenerating..." : `Regenerate ${sp.destination}`}
                    </button>
                  </div>
                ))}
              </div>

              {routeSegments && routeSegments.length > 0 && (
                <div className="flex flex-wrap gap-2 text-[11px] tabular-nums">
                  {routeSegments.map((seg) => (
                    <span
                      key={`${seg.leg_index}-${seg.from_name}`}
                      className="px-2.5 py-1 rounded-full bg-[#FFFCF5] border border-[#E6DDCF] text-[#5D534A]"
                    >
                      {seg.from_name} → {seg.to_name}: ~{seg.distance_km} km · ~{seg.estimated_hours}h (est.)
                    </span>
                  ))}
                </div>
              )}
            </div>
          )
        )}
      </CardContent>
    </Card>
  );
}
