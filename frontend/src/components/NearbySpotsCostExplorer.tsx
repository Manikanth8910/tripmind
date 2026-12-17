"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Calculator,
  Check,
  Compass,
  MapPin,
  Plus,
  Route,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { Badge, Button, Card, CardContent, SectionLabel } from "@/components/ui/primitives";
import { apiRequest, getToken } from "@/lib/api";
import { formatCategoryLabel, formatDurationMinutes, formatINR } from "@/lib/utils";

export interface NearbySpotCostItem {
  id: string;
  name: string;
  category: string;
  importance_tier: string;
  rating?: number | null;
  review_count?: number | null;
  distance_from_center_km: number;
  travel_time_mins: number;
  duration_mins: number;
  opening_hours: string;
  description: string;
  source_name: string;
  source_url?: string | null;
  entry_cost_total: number;
  local_transfer_cost: number;
  refreshment_cost: number;
  extra_expense_total: number;
  extra_expense_per_person: number;
  included: boolean;
}

export interface CorridorHubCostItem {
  id: string;
  name: string;
  state: string;
  tagline: string;
  corridor_role: string;
  distance_from_dest_km: number;
  distance_to_corridor_km: number;
  detour_extra_km: number;
  detour_extra_hours: number;
  extra_days: number;
  recommended_days: string;
  top_spots: string[];
  extra_transport_inr: number;
  extra_stay_local_inr: number;
  extra_expense_total: number;
  extra_expense_per_person: number;
  image_url?: string | null;
  included: boolean;
}

interface NearbySpotsResponse {
  origin: string;
  destination: string;
  travellers_count: number;
  days: number;
  route_overview: {
    distance_km: number;
    estimated_hours: number;
    mode_label: string;
    estimated_fare_total: number;
  };
  destination_spots: NearbySpotCostItem[];
  corridor_hubs: CorridorHubCostItem[];
  dynamic_summary: {
    base_transport_cost: number;
    base_stay_food_cost: number;
    base_total_cost: number;
  };
}

export interface NearbySpotsCostExplorerProps {
  origin: string;
  destination: string;
  travellersCount: number;
  days?: number;
  accommodationPreference?: string;
  interests?: string[];
  baseTransportCost?: number | null;
  baseTripCost?: number | null;
  budgetCap?: number | null;
  selectedSpots: string[];
  onToggleSpot: (spotName: string) => void;
  onAddHubToCircuit?: (hubName: string, extraDays: number) => void;
  onOpenFullPlannerWithSelection?: (selectedSpotNames: string[], simulatedHubNames: string[]) => void;
  baselineLabel?: string;
}

export function NearbySpotsCostExplorer({
  origin,
  destination,
  travellersCount,
  days = 4,
  accommodationPreference = "balanced",
  interests = [],
  baseTransportCost,
  baseTripCost,
  budgetCap,
  selectedSpots,
  onToggleSpot,
  onAddHubToCircuit,
  onOpenFullPlannerWithSelection,
  baselineLabel = "Estimated Base Trip",
}: NearbySpotsCostExplorerProps) {
  const [data, setData] = useState<NearbySpotsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [simulatedHubs, setSimulatedHubs] = useState<string[]>([]);
  const [activeTab, setActiveTab] = useState<"spots" | "corridor">("spots");

  const cleanOrigin = origin.trim();
  const cleanDest = destination.trim();
  const interestsKey = interests.join("|");

  useEffect(() => {
    if (cleanOrigin.length < 2 || cleanDest.length < 2) {
      setData(null);
      return;
    }
    const handle = setTimeout(async () => {
      setLoading(true);
      try {
        const res = await apiRequest<NearbySpotsResponse>("/api/travel/nearby-spots", {
          method: "POST",
          auth: Boolean(getToken()),
          body: JSON.stringify({
            origin: cleanOrigin,
            destination: cleanDest,
            travellers_count: Math.max(1, travellersCount),
            days: Math.max(1, days),
            accommodation_preference: accommodationPreference,
            interests,
            base_transport_cost: baseTransportCost ?? undefined,
            base_trip_cost: baseTripCost ?? undefined,
            budget_cap: budgetCap ?? undefined,
          }),
        });
        setData(res);
      } catch {
        // Keep previous preview quietly while user types
      } finally {
        setLoading(false);
      }
    }, 350);
    return () => clearTimeout(handle);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cleanOrigin, cleanDest, travellersCount, days, accommodationPreference, interestsKey]);

  const toggleHubSimulation = (hubName: string) => {
    setSimulatedHubs((prev) =>
      prev.some((h) => h.toLowerCase() === hubName.toLowerCase())
        ? prev.filter((h) => h.toLowerCase() !== hubName.toLowerCase())
        : [...prev, hubName]
    );
  };

  const selectedSet = useMemo(
    () => new Set(selectedSpots.map((s) => s.trim().toLowerCase())),
    [selectedSpots]
  );
  const hubSet = useMemo(
    () => new Set(simulatedHubs.map((h) => h.trim().toLowerCase())),
    [simulatedHubs]
  );

  const calc = useMemo(() => {
    const spotsList = data?.destination_spots || [];
    const hubsList = data?.corridor_hubs || [];
    const checkedSpots = spotsList.filter((sp) => selectedSet.has(sp.name.trim().toLowerCase()));
    const checkedHubs = hubsList.filter((hb) => hubSet.has(hb.name.trim().toLowerCase()));

    const baseTransport =
      baseTransportCost !== null && baseTransportCost !== undefined && baseTransportCost > 0
        ? baseTransportCost
        : data?.dynamic_summary?.base_transport_cost || 0;
    const baseStayFood = data?.dynamic_summary?.base_stay_food_cost || 0;
    const baseTotal =
      baseTripCost !== null && baseTripCost !== undefined && baseTripCost > 0
        ? baseTripCost
        : Math.round(baseTransport + baseStayFood);

    const spotTickets = checkedSpots.reduce((acc, s) => acc + s.entry_cost_total, 0);
    const spotTransfers = checkedSpots.reduce((acc, s) => acc + s.local_transfer_cost, 0);
    const spotRefresh = checkedSpots.reduce((acc, s) => acc + s.refreshment_cost, 0);
    const spotsAddedTotal = checkedSpots.reduce((acc, s) => acc + s.extra_expense_total, 0);
    const hubsAddedTotal = checkedHubs.reduce((acc, h) => acc + h.extra_expense_total, 0);
    const hubsDaysAdded = checkedHubs.reduce((acc, h) => acc + h.extra_days, 0);

    const totalAdded = Math.round(spotsAddedTotal + hubsAddedTotal);
    const newTotal = Math.round(baseTotal + totalAdded);
    const pax = Math.max(1, travellersCount);
    const addedPerPerson = Math.round(totalAdded / pax);
    const newPerPerson = Math.round(newTotal / pax);
    const cap = budgetCap && budgetCap > 0 ? budgetCap : null;
    const remaining = cap !== null ? Math.round(cap - newTotal) : null;

    return {
      checkedSpots,
      checkedHubs,
      baseTransport,
      baseStayFood,
      baseTotal,
      spotTickets,
      spotTransfers,
      spotRefresh,
      spotsAddedTotal,
      hubsAddedTotal,
      hubsDaysAdded,
      totalAdded,
      newTotal,
      addedPerPerson,
      newPerPerson,
      cap,
      remaining,
      withinBudget: cap !== null ? newTotal <= cap : true,
    };
  }, [data, selectedSet, hubSet, baseTransportCost, baseTripCost, budgetCap, travellersCount]);

  if (!data && !loading) return null;

  return (
    <Card className="border-[#D5C5AA] bg-[#FFFCF5]">
      <CardContent className="p-5 sm:p-6 space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#E6DDCF] pb-4">
          <div>
            <SectionLabel>Route Discovery &amp; Dynamic Spot Costing</SectionLabel>
            <h3 className="font-editorial text-2xl text-[#30251F] mt-0.5 flex items-center gap-2">
              <Compass className="h-4 w-4 text-[#A77B55]" />
              Nearby Tourist Spots &amp; Detour Expense Calculator
            </h3>
            {data?.route_overview && (
              <p className="text-xs text-[#75675A] mt-1 tabular-nums">
                Corridor: <strong className="text-[#30251F]">{data.origin} → {data.destination}</strong> · ~
                {data.route_overview.distance_km} km · ~{data.route_overview.estimated_hours}h transit ·{" "}
                {data.route_overview.mode_label}
              </p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2 max-w-full">
            {loading && <Badge variant="amber">Updating estimates...</Badge>}
            <div className="inline-flex flex-wrap max-w-full rounded-2xl sm:rounded-full bg-[#F1EBDD] p-1 border border-[#D5C5AA] text-xs gap-1">
              <button
                type="button"
                onClick={() => setActiveTab("spots")}
                className={`px-3 py-1 rounded-full font-medium transition-colors cursor-pointer ${
                  activeTab === "spots"
                    ? "bg-[#30251F] text-[#FFFCF5]"
                    : "text-[#75675A] hover:text-[#30251F]"
                }`}
              >
                Around {data?.destination || cleanDest} ({data?.destination_spots?.length || 0})
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("corridor")}
                className={`px-3 py-1 rounded-full font-medium transition-colors cursor-pointer ${
                  activeTab === "corridor"
                    ? "bg-[#30251F] text-[#FFFCF5]"
                    : "text-[#75675A] hover:text-[#30251F]"
                }`}
              >
                En-Route &amp; Nearby Hubs ({data?.corridor_hubs?.length || 0})
              </button>
            </div>
          </div>
        </div>

        {/* Live Dynamic Expense Impact Strip */}
        <div className="rounded-2xl bg-[#30251F] text-[#FFFCF5] p-4 sm:p-5 space-y-3 tabular-nums">
          <div className="grid sm:grid-cols-4 gap-4 items-center">
            <div>
              <p className="text-[10px] uppercase tracking-[0.14em] text-[#D7CBBF]">
                {baselineLabel}
              </p>
              <p className="font-editorial text-2xl text-[#FFFCF5]">
                {formatINR(calc.baseTotal)}
              </p>
              <p className="text-[11px] text-[#D7CBBF]">
                {travellersCount} {travellersCount === 1 ? "traveller" : "travellers"} · {days}D base
              </p>
            </div>

            <div>
              <p className="text-[10px] uppercase tracking-[0.14em] text-[#D8B491] flex items-center gap-1">
                <TrendingUp className="h-3 w-3" /> Expense Increase
              </p>
              <p className="font-editorial text-2xl text-[#D8B491]">
                +{formatINR(calc.totalAdded)}
              </p>
              <p className="text-[11px] text-[#D7CBBF]">
                +{formatINR(calc.addedPerPerson)}/person ({calc.checkedSpots.length} spots
                {calc.checkedHubs.length > 0 ? ` + ${calc.checkedHubs.length} hub` : ""})
              </p>
            </div>

            <div>
              <p className="text-[10px] uppercase tracking-[0.14em] text-[#D7CBBF] flex items-center gap-1">
                <Calculator className="h-3 w-3" /> New Projected Total
              </p>
              <p className="font-editorial text-2xl text-[#FFFCF5]">
                {formatINR(calc.newTotal)}
              </p>
              <p className="text-[11px] text-[#D7CBBF]">
                {formatINR(calc.newPerPerson)}/person
                {calc.hubsDaysAdded > 0 ? ` · ${days + calc.hubsDaysAdded}D incl. detours` : ""}
              </p>
            </div>

            <div className="sm:text-right space-y-1.5">
              {calc.cap !== null ? (
                <span
                  className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-medium ${
                    calc.withinBudget
                      ? "bg-[#5B6647] text-[#FFFCF5]"
                      : "bg-[#8F4133] text-[#FFFCF5]"
                  }`}
                >
                  {calc.withinBudget
                    ? `Within Cap (${formatINR(calc.remaining)} left)`
                    : `Over Cap by ${formatINR(Math.abs(calc.remaining || 0))}`}
                </span>
              ) : (
                <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-[#FFFCF5]/15 text-[#FFFCF5]">
                  Live Dynamic Estimate
                </span>
              )}
              {onOpenFullPlannerWithSelection && (
                <div>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    onClick={() =>
                      onOpenFullPlannerWithSelection(
                        calc.checkedSpots.map((s) => s.name),
                        calc.checkedHubs.map((h) => h.name)
                      )
                    }
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Plan Trip with Selected ({calc.checkedSpots.length + calc.checkedHubs.length})
                  </Button>
                </div>
              )}
            </div>
          </div>

          {calc.totalAdded > 0 && (
            <div className="pt-2.5 border-t border-[#FFFCF5]/15 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[#D7CBBF]">
              {calc.spotTickets > 0 && <span>Tickets: +{formatINR(calc.spotTickets)}</span>}
              {calc.spotTransfers > 0 && (
                <span>Local Transfers: +{formatINR(calc.spotTransfers)}</span>
              )}
              {calc.spotRefresh > 0 && <span>Halts/Snacks: +{formatINR(calc.spotRefresh)}</span>}
              {calc.hubsAddedTotal > 0 && (
                <span>
                  En-Route / Excursion Detours (+{calc.hubsDaysAdded}D): +{formatINR(calc.hubsAddedTotal)}
                </span>
              )}
            </div>
          )}
        </div>

        {/* Tab 1: Tourist Spots Around Destination */}
        {activeTab === "spots" && data && (
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            {data.destination_spots.map((sp) => {
              const isSelected = selectedSet.has(sp.name.trim().toLowerCase());
              return (
                <div
                  key={sp.id}
                  className={`p-4 rounded-2xl border flex flex-col justify-between gap-3 transition-all ${
                    isSelected
                      ? "bg-[#EEF0E6]/85 border-[#5B6647] ring-1 ring-[#5B6647]"
                      : "bg-[#F8F4EA] border-[#E6DDCF]"
                  }`}
                >
                  <div className="space-y-1.5">
                    <div className="flex items-start justify-between gap-2">
                      <p className="font-semibold text-sm text-[#30251F] leading-snug">
                        {sp.name}
                      </p>
                      <Badge
                        variant={isSelected ? "olive" : "amber"}
                        className="text-[10px] shrink-0 tabular-nums"
                      >
                        +{formatINR(sp.extra_expense_total)}
                      </Badge>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant="default" className="text-[10px]">
                        {formatCategoryLabel(sp.category)}
                      </Badge>
                      <span className="text-[11px] text-[#75675A] tabular-nums">
                        {sp.distance_from_center_km} km · ~{sp.travel_time_mins}m
                        {formatDurationMinutes(sp.duration_mins)
                          ? ` · Visit ${formatDurationMinutes(sp.duration_mins)}`
                          : ""}
                      </span>
                    </div>

                    {sp.description && (
                      <p className="text-[#75675A] leading-relaxed line-clamp-2">
                        {sp.description}
                      </p>
                    )}

                    <p className="text-[11px] text-[#8D613A] tabular-nums">
                      Breakdown: Entry {formatINR(sp.entry_cost_total)} + Transfer{" "}
                      {formatINR(sp.local_transfer_cost)}
                      {sp.refreshment_cost > 0
                        ? ` + Halt ${formatINR(sp.refreshment_cost)}`
                        : ""}{" "}
                      ({formatINR(sp.extra_expense_per_person)}/pax)
                    </p>
                  </div>

                  <Button
                    type="button"
                    size="sm"
                    variant={isSelected ? "primary" : "outline"}
                    className="w-full"
                    onClick={() => onToggleSpot(sp.name)}
                  >
                    {isSelected ? (
                      <>
                        <Check className="h-3.5 w-3.5" />
                        Included (+{formatINR(sp.extra_expense_total)})
                      </>
                    ) : (
                      <>
                        <Plus className="h-3.5 w-3.5" />
                        Include Spot (+{formatINR(sp.extra_expense_total)})
                      </>
                    )}
                  </Button>
                </div>
              );
            })}
          </div>
        )}

        {/* Tab 2: En-Route Stopovers & Nearby Corridor Destinations */}
        {activeTab === "corridor" && data && (
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            {data.corridor_hubs.map((hb) => {
              const isSim = hubSet.has(hb.name.trim().toLowerCase());
              return (
                <div
                  key={hb.id}
                  className={`p-4 rounded-2xl border flex flex-col justify-between gap-3 transition-all ${
                    isSim
                      ? "bg-[#EEF0E6]/85 border-[#5B6647] ring-1 ring-[#5B6647]"
                      : "bg-[#F8F4EA] border-[#E6DDCF]"
                  }`}
                >
                  <div className="space-y-1.5">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="font-semibold text-sm text-[#30251F]">{hb.name}</p>
                        <p className="text-[11px] text-[#75675A]">{hb.state}</p>
                      </div>
                      <Badge
                        variant={
                          hb.corridor_role === "En-Route Stopover" ? "espresso" : "amber"
                        }
                        className="text-[10px] shrink-0"
                      >
                        {hb.corridor_role}
                      </Badge>
                    </div>

                    <p className="text-[11px] text-[#5D534A] tabular-nums flex items-center gap-1">
                      <Route className="h-3 w-3 text-[#A77B55] shrink-0" />
                      +{hb.detour_extra_km} km detour · +{hb.detour_extra_hours}h · +{hb.extra_days}D stay
                    </p>

                    {hb.top_spots.length > 0 && (
                      <p className="text-[#75675A]">
                        <MapPin className="inline h-3 w-3 text-[#A77B55] mr-1" />
                        Spots: <strong className="text-[#30251F]">{hb.top_spots.join(", ")}</strong>
                      </p>
                    )}

                    <div className="p-2.5 rounded-xl bg-[#FFFCF5] border border-[#E6DDCF] text-[11px] space-y-0.5 tabular-nums">
                      <p className="font-semibold text-[#30251F]">
                        Expense Increase: +{formatINR(hb.extra_expense_total)} (
                        +{formatINR(hb.extra_expense_per_person)}/pax)
                      </p>
                      <p className="text-[#75675A]">
                        +{formatINR(hb.extra_transport_inr)} detour travel +{" "}
                        +{formatINR(hb.extra_stay_local_inr)} stay/food ({hb.extra_days}D)
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant={isSim ? "primary" : "outline"}
                      className="flex-1"
                      onClick={() => toggleHubSimulation(hb.name)}
                    >
                      {isSim ? (
                        <>
                          <Check className="h-3 w-3" /> Simulating (+{formatINR(hb.extra_expense_total)})
                        </>
                      ) : (
                        <>
                          <Calculator className="h-3 w-3" /> Test Expense (+{formatINR(hb.extra_expense_total)})
                        </>
                      )}
                    </Button>
                    {onAddHubToCircuit && (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        onClick={() => onAddHubToCircuit(hb.name, hb.extra_days)}
                      >
                        <Plus className="h-3 w-3" /> Add Stop
                      </Button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
