"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  CheckCircle2,
  CloudSun,
  Compass,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  SectionLabel,
  Select,
  StatusNotice,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { dedupeTripsForSelector, formatINR, formatTripOptionLabel } from "@/lib/utils";

interface TripItem {
  id: number;
  title: string;
  origin: string;
  destination: string;
  days: number;
  total_budget: number;
  travel_pace: string;
  transportation_preference: string;
  budget_breakdown?: { total_estimated?: number };
  reality_check: {
    overall_score: number;
    budget_feasibility: { score: number; feasible: boolean };
    time_feasibility: { score: number; feasible: boolean };
    geographical_feasibility: { score: number; feasible: boolean };
    warnings: Array<{ type: string; severity: string; day: number | null; message: string }>;
    suggested_corrections: string[];
  };
}

interface UserPref {
  preferred_transportation: string;
  budget_preference: string;
  preferred_travel_pace: string;
}

function RealityCheckerContent() {
  const searchParams = useSearchParams();
  const [trips, setTrips] = useState<TripItem[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [tripDetail, setTripDetail] = useState<TripItem | null>(null);
  const [weather, setWeather] = useState<{
    temp_c: number;
    condition: string;
    wind_kph?: number;
    is_live?: boolean;
    source?: string;
  } | null>(null);
  const [prefs, setPrefs] = useState<UserPref | null>(null);
  const [validating, setValidating] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<{ trips: TripItem[] }>("/api/trips")
      .then((res) => {
        const paramId = searchParams.get("tripId");
        const unique = dedupeTripsForSelector(res.trips || [], paramId, "exact");
        setTrips(unique);
        if (paramId) setSelectedId(paramId);
        else if (unique.length > 0) setSelectedId(String(unique[0].id));
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load trips."));

    apiRequest<UserPref>("/api/users/me/preferences")
      .then(setPrefs)
      .catch(() => {});
  }, [searchParams]);

  const loadSelectedTrip = useCallback(async () => {
    if (!selectedId) return;
    try {
      const detail = await apiRequest<TripItem>(`/api/trips/${selectedId}`);
      setTripDetail(detail);
      const w = await apiRequest<typeof weather>(
        `/api/weather?city=${encodeURIComponent(detail.destination)}`,
        { auth: false }
      ).catch(() => null);
      setWeather(w);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load trip audit.");
    }
  }, [selectedId]);

  useEffect(() => {
    loadSelectedTrip();
  }, [loadSelectedTrip]);

  const handleRevalidate = async () => {
    if (!selectedId) return;
    setValidating(true);
    setToast(null);
    try {
      await apiRequest(`/api/trips/${selectedId}/reality-check`, { method: "POST" });
      await loadSelectedTrip();
      setToast("Deterministic feasibility audit updated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Re-validation failed.");
    } finally {
      setValidating(false);
    }
  };

  const rc = tripDetail?.reality_check;
  const warnings = rc?.warnings || [];
  const corrections = rc?.suggested_corrections || [];

  const prefMismatches: string[] = [];
  if (tripDetail && prefs) {
    if (
      prefs.preferred_transportation &&
      tripDetail.transportation_preference &&
      prefs.preferred_transportation !== tripDetail.transportation_preference
    ) {
      prefMismatches.push(
        `Itinerary uses ${tripDetail.transportation_preference}, whereas your Digital Twin prefers ${prefs.preferred_transportation}.`
      );
    }
    if (
      prefs.preferred_travel_pace &&
      tripDetail.travel_pace &&
      prefs.preferred_travel_pace !== tripDetail.travel_pace
    ) {
      prefMismatches.push(
        `Daily cadence is set to ${tripDetail.travel_pace}, differing from your preferred ${prefs.preferred_travel_pace} pace.`
      );
    }
  }

  return (
    <div className="space-y-7">
      {error && <StatusNotice type="error" message={error} />}
      {toast && <StatusNotice type="success" message={toast} />}

      <Card surface="cream" className="p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-[260px] flex-1">
          <label className="block text-xs font-medium text-[#75675A] mb-1">
            Select Journey to Audit
          </label>
          <Select value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
            {trips.length === 0 ? (
              <option value="">No trips found — create one in AI Planner</option>
            ) : (
              trips.map((t) => (
                <option key={t.id} value={String(t.id)}>
                  {formatTripOptionLabel(t)}
                </option>
              ))
            )}
          </Select>
        </div>
        {tripDetail && (
          <div className="flex flex-wrap items-center gap-2.5">
            <Button variant="primary" size="sm" onClick={handleRevalidate} disabled={validating}>
              <RefreshCw className={`h-3.5 w-3.5 ${validating ? "animate-spin" : ""}`} />
              {validating ? "Auditing..." : "Run Reality Check"}
            </Button>
            <Link href={`/trips/${tripDetail.id}`}>
              <Button variant="outline" size="sm">
                Edit Itinerary →
              </Button>
            </Link>
          </div>
        )}
      </Card>

      {tripDetail && rc && (
        <>
          {/* Overall Feasibility Dossier */}
          <div className="grid lg:grid-cols-12 gap-6 items-stretch">
            <Card className="lg:col-span-5 bg-[#30251F] text-[#FFFCF5] border-[#30251F]">
              <CardContent className="p-7 flex flex-col justify-between h-full space-y-6">
                <div>
                  <p className="text-[11px] uppercase tracking-[0.18em] text-[#D8B491]">
                    Deterministic Feasibility
                  </p>
                  <div className="flex items-baseline gap-3 mt-2 tabular-nums">
                    <span className="type-metric text-5xl sm:text-6xl text-[#FFFCF5]">
                      {rc.overall_score}
                    </span>
                    <span className="text-sm text-[#D7CBBF]">/ 100</span>
                  </div>
                  <p className="text-xs text-[#D7CBBF] mt-2 leading-relaxed">
                    Computed deterministically across haversine distances, attraction opening
                    hours, transit windows, rail buffers, and total budget cap.
                  </p>
                </div>

                <div className="grid grid-cols-3 gap-3 pt-4 border-t border-[#FFFCF5]/15 text-xs tabular-nums">
                  <div>
                    <p className="text-[#D7CBBF]">Budget</p>
                    <p className="type-metric text-2xl mt-0.5">
                      {rc.budget_feasibility?.score ?? 100}%
                    </p>
                  </div>
                  <div>
                    <p className="text-[#D7CBBF]">Timing</p>
                    <p className="type-metric text-2xl mt-0.5">
                      {rc.time_feasibility?.score ?? 100}%
                    </p>
                  </div>
                  <div>
                    <p className="text-[#D7CBBF]">Geography</p>
                    <p className="type-metric text-2xl mt-0.5">
                      {rc.geographical_feasibility?.score ?? 100}%
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>

            {/* Environmental & Preference Signals */}
            <div className="lg:col-span-7 grid sm:grid-cols-2 gap-5">
              <Card>
                <CardContent className="p-6 space-y-3">
                  <div className="flex items-center justify-between">
                    <SectionLabel>Weather & Climate Risk</SectionLabel>
                    <CloudSun className="h-4 w-4 text-[#A77B55]" />
                  </div>
                  <h3 className="font-editorial text-2xl text-[#30251F]">
                    {tripDetail.destination}
                  </h3>
                  {weather ? (
                    <div className="space-y-1.5 text-xs text-[#75675A]">
                      <p className="text-sm font-medium text-[#30251F]">
                        {weather.temp_c}°C · {weather.condition}
                      </p>
                      <p>
                        {weather.wind_kph ? `Wind ${weather.wind_kph} km/h · ` : ""}
                        {weather.is_live ? `Live feed (${weather.source})` : "Seasonal baseline"}
                      </p>
                    </div>
                  ) : (
                    <p className="text-xs text-[#75675A]">Seasonal climate baseline active.</p>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardContent className="p-6 space-y-3">
                  <div className="flex items-center justify-between">
                    <SectionLabel>Budget Alignment</SectionLabel>
                    <Compass className="h-4 w-4 text-[#A77B55]" />
                  </div>
                  <h3 className="font-editorial text-2xl text-[#30251F]">
                    {rc.budget_feasibility?.feasible ? "Within Cap" : "Cap Exceeded"}
                  </h3>
                  <p className="text-xs text-[#75675A] leading-relaxed">
                    Estimated{" "}
                    <strong className="text-[#30251F]">
                      {formatINR(tripDetail.budget_breakdown?.total_estimated ?? tripDetail.total_budget)}
                    </strong>{" "}
                    against{" "}
                    <strong className="text-[#30251F]">
                      {formatINR(tripDetail.total_budget)}
                    </strong>{" "}
                    allocated cap.
                  </p>
                </CardContent>
              </Card>

              <Card className="sm:col-span-2">
                <CardContent className="p-6 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <SectionLabel>Personal Preference Alignment</SectionLabel>
                    <UserCheck className="h-4 w-4 text-[#A77B55]" />
                  </div>
                  {prefMismatches.length === 0 ? (
                    <p className="text-xs text-[#5B6647] flex items-center gap-1.5">
                      <CheckCircle2 className="h-4 w-4" />
                      Transport mode and daily pace align with your Digital Twin preferences.
                    </p>
                  ) : (
                    <div className="space-y-1.5 text-xs text-[#744D2C]">
                      {prefMismatches.map((m, idx) => (
                        <p key={idx}>• {m}</p>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>
          </div>

          {/* Issues Paired Side-by-Side With Recommended Corrections */}
          <Card>
            <CardHeader className="border-b border-[#D5C5AA]/75">
              <SectionLabel>Audit Findings & Resolutions</SectionLabel>
              <h3 className="type-card-heading text-[#30251F] mt-1">
                Conflict Diagnostics & Recommended Corrections
              </h3>
            </CardHeader>
            <CardContent className="pt-6 space-y-4">
              {warnings.length === 0 ? (
                <div className="rounded-2xl bg-[#EEF0E6]/70 border border-[#D6DAC9] p-6 flex items-start gap-3">
                  <ShieldCheck className="h-5 w-5 text-[#5B6647] shrink-0 mt-0.5" />
                  <div>
                    <p className="text-sm font-medium text-[#30251F]">
                      All scheduling, geographical, and budget constraints pass cleanly
                    </p>
                    <p className="text-xs text-[#5B6647] mt-1">
                      {corrections[0] ||
                        "No overlapping activities, closed attraction windows, or unrealistic transit hops."}
                    </p>
                  </div>
                </div>
              ) : (
                <div className="space-y-3">
                  {warnings.map((w, idx) => {
                    const pairedCorrection =
                      corrections[idx] || corrections[0] || "Adjust timing or stop density in itinerary.";
                    return (
                      <div
                        key={idx}
                        className="grid md:grid-cols-12 gap-4 rounded-2xl border border-[#E6DDCF] bg-[#F8F4EA]/60 p-5"
                      >
                        <div className="md:col-span-6 space-y-1.5">
                          <div className="flex items-center gap-2">
                            <Badge variant={w.severity === "high" ? "rose" : "amber"}>
                              <ShieldAlert className="h-3 w-3" />
                              {w.severity.toUpperCase()}
                            </Badge>
                            {w.day && (
                              <span className="text-[11px] font-medium text-[#75675A]">
                                Day {w.day}
                              </span>
                            )}
                          </div>
                          <p className="text-sm text-[#30251F] font-medium leading-relaxed">
                            {w.message}
                          </p>
                        </div>

                        <div className="md:col-span-6 md:border-l md:border-[#E6DDCF] md:pl-5 flex flex-col justify-between gap-2">
                          <div>
                            <p className="text-[10px] uppercase tracking-[0.16em] text-[#5B6647] font-medium">
                              Recommended Correction
                            </p>
                            <p className="text-xs text-[#30251F] mt-1 leading-relaxed">
                              {pairedCorrection}
                            </p>
                          </div>
                          <Link
                            href={`/trips/${tripDetail.id}`}
                            className="text-xs font-medium text-[#A77B55] hover:text-[#30251F]"
                          >
                            Apply in Day-Wise Itinerary →
                          </Link>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}

export default function RealityCheckerPage() {
  return (
    <AppShell
      title="Travel Reality Checker"
      subtitle="Deterministic feasibility workspace across timing, distance, opening hours, weather & budgets"
      requireAuth
    >
      <Suspense fallback={<div className="p-8 text-sm text-[#75675A]">Loading Reality Checker...</div>}>
        <RealityCheckerContent />
      </Suspense>
    </AppShell>
  );
}
