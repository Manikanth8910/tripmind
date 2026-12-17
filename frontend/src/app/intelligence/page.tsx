"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ArrowRight,
  CheckCircle2,
  Edit3,
  Play,
  Plus,
  Search,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  Input,
  SectionLabel,
  Select,
  StatusNotice,
  Textarea,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { formatINR } from "@/lib/utils";

interface MemoryRecordItem {
  id: number;
  bank_id: string;
  memory_type: string;
  category_label?: string;
  source_experience?: string;
  content: string;
  context: string;
  tags: string[];
  confidence_type: string;
  confidence_score?: number;
  source_mode: string;
  hindsight_document_id?: string | null;
  created_at: string;
}

interface TimelineEntry {
  id: string;
  kind: string;
  event_type: string;
  title: string;
  detail: string;
  tags?: string[];
  confidence_type?: string;
  confidence_score?: number;
  source_mode: string;
  created_at: string;
}

interface StructuredTrait {
  trait_key: string;
  label: string;
  confidence_type: string;
  confidence_score: number;
  source_experience: string;
  corrected?: boolean;
}

interface InsightsResponse {
  status: {
    mode: string;
    is_live: boolean;
    live_connected?: boolean;
    notice: string;
    api_version?: string | null;
    last_error?: string | null;
  };
  digital_twin: {
    user_name: string;
    home_city: string;
    personalization_enabled?: boolean;
    sufficient_data?: boolean;
    onboarding_message?: string | null;
    travel_personality?: string;
    personality_summary?: string;
    confidence_score?: number;
    confirmed_preferences: Record<string, unknown>;
    inferred_preferences: Array<{
      trait: string;
      trait_key?: string;
      confidence: string;
      confidence_score?: number;
      detail: string;
      source_experience?: string;
      corrected?: boolean;
    }>;
    learned_patterns: string[];
    travel_insights?: {
      most_preferred_transport_mode: string;
      average_travel_budget_inr: number;
      budget_basis: string;
      most_selected_journey_type: string;
      favourite_destination_categories: string[];
      preferred_departure_timings: string;
      typical_trip_duration_days: number;
      frequently_selected_travel_class: string;
      travel_spending_patterns: string;
    };
    stats: {
      total_memories: number;
      total_trips: number;
      total_estimated_spend: number;
      total_actual_spend: number;
      selections_count?: number;
      feedback_count?: number;
    };
  };
  structured_patterns?: {
    explicit_preferences: StructuredTrait[];
    observed_behaviour: StructuredTrait[];
    inferred_preferences: StructuredTrait[];
    outdated_or_uncertain: StructuredTrait[];
  };
  timeline?: TimelineEntry[];
  memories: MemoryRecordItem[];
  learning_events: Array<{
    id: number;
    operation: string;
    query_or_summary: string;
    result_summary: string;
    source_mode: string;
    created_at: string;
  }>;
}

interface PersonalisationComparison {
  has_search: boolean;
  origin?: string;
  destination?: string;
  departure_date?: string;
  message?: string;
  comparison?: {
    memories_recalled_count: number;
    hindsight_status: string;
    hindsight_error?: string | null;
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
}

interface Phase2CycleResult {
  cycle: string;
  journey_1: {
    route: string;
    selected_train?: { train_name?: string; total_fare?: number; duration_label?: string };
    retained_selection?: { content?: string; source_mode?: string };
    retained_feedback?: { content?: string; source_mode?: string };
  };
  journey_2: {
    route: string;
    hindsight_status: string;
    personalisation_comparison?: PersonalisationComparison["comparison"];
  };
  reflection: { synthesis?: string; patterns?: string[] };
}

function IntelligenceContent() {
  const searchParams = useSearchParams();
  const isMemoryView = searchParams.get("view") === "memory";

  const [insights, setInsights] = useState<InsightsResponse | null>(null);
  const [liveComp, setLiveComp] = useState<PersonalisationComparison | null>(null);
  const [phase2Demo, setPhase2Demo] = useState<Phase2CycleResult | null>(null);
  const [demoLoading, setDemoLoading] = useState(false);

  // Retain / Recall / Reflect workbench
  const [retainText, setRetainText] = useState("");
  const [retainType, setRetainType] = useState("preference");
  const [recallQuery, setRecallQuery] = useState(
    "What transport modes, fare ceiling, departure timings, and comfort habits does this traveller prefer?"
  );
  const [recallResults, setRecallResults] = useState<
    Array<{ id: string | number; text?: string; content?: string; confidence_score?: number; memory_type?: string }>
  >([]);
  const [reflectQuery, setReflectQuery] = useState(
    "What recurring behavioural patterns should shape my upcoming journeys?"
  );
  const [reflectText, setReflectText] = useState<string>("");
  const [sharedBundles, setSharedBundles] = useState<
    Array<{
      id: number;
      share_code: string;
      owner_name: string;
      title: string;
      destination: string;
      highlights: string[];
      stay_tips: string[];
      restaurant_tips: string[];
      practical_tips: string[];
      estimated_actual_budget?: number | null;
      import_count: number;
    }>
  >([]);
  const [shareTitle, setShareTitle] = useState("Verified Homestay & Scenic Local Circuit");
  const [shareDest, setShareDest] = useState("Ooty");
  const [shareTips, setShareTips] = useState(
    "Central boutique stays near Gardens cut local cab spending; visit viewpoints before 9 AM."
  );
  const [importCode, setImportCode] = useState("");

  // Inferred trait correction inline editor
  const [editingTraitKey, setEditingTraitKey] = useState<string | null>(null);
  const [traitCorrectionInput, setTraitCorrectionInput] = useState("");

  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const loadInsights = useCallback(async () => {
    try {
      const [insRes, compRes, sharedRes] = await Promise.all([
        apiRequest<InsightsResponse>("/api/memory/insights?verify_live=true"),
        apiRequest<PersonalisationComparison>("/api/recommendations/personalisation-comparison").catch(
          () => null
        ),
        apiRequest<{ shared_memories: typeof sharedBundles }>("/api/memory/shared").catch(() => null),
      ]);
      setInsights(insRes);
      if (compRes) setLiveComp(compRes);
      if (sharedRes?.shared_memories) setSharedBundles(sharedRes.shared_memories);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Hindsight insights.");
    }
  }, []);

  useEffect(() => {
    loadInsights();
  }, [loadInsights]);

  const handleRunPhase2Cycle = async () => {
    setDemoLoading(true);
    setError(null);
    setToast(null);
    try {
      const d = new Date(Date.now() + 21 * 86400000).toISOString().slice(0, 10);
      const res = await apiRequest<Phase2CycleResult>(
        `/api/memory/demo/phase2-cycle?journey_date=${d}`,
        { method: "POST" }
      );
      setPhase2Demo(res);
      setToast("Phase 2 learning cycle completed (Mysore experience retained → Goa personalised).");
      await loadInsights();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Phase 2 cycle execution failed.");
    } finally {
      setDemoLoading(false);
    }
  };

  const handleTraitAction = async (
    traitKey: string,
    action: "confirm" | "correct" | "dismiss",
    correctedValue?: string
  ) => {
    setError(null);
    try {
      const res = await apiRequest<{ message: string }>("/api/memory/inferred-preferences", {
        method: "POST",
        body: JSON.stringify({
          trait_key: traitKey,
          action,
          corrected_value: correctedValue,
        }),
      });
      setEditingTraitKey(null);
      setTraitCorrectionInput("");
      setToast(res.message);
      await loadInsights();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update inferred trait.");
    }
  };

  const handleRetain = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!retainText.trim()) return;
    setError(null);
    try {
      const res = await apiRequest<{ synced_to_hindsight?: boolean; live_sync_error?: string; deduplicated?: boolean }>(
        "/api/memory/retain",
        {
          method: "POST",
          body: JSON.stringify({
            content: retainText,
            memory_type: retainType,
            context: "travel_intelligence_hub",
            tags: [retainType],
            confidence_type: "confirmed",
          }),
        }
      );
      setRetainText("");
      if (res.deduplicated) {
        setToast("Identical memory was already retained — skipped duplicate entry.");
      } else if (res.live_sync_error) {
        setToast(`Saved locally cleanly (Hindsight Cloud error: ${res.live_sync_error}).`);
      } else {
        setToast("Experience retained to your Hindsight memory bank.");
      }
      await loadInsights();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Retain failed.");
    }
  };

  const handlePublishShare = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await apiRequest<{ share_code: string }>("/api/memory/share", {
        method: "POST",
        body: JSON.stringify({
          title: shareTitle,
          destination: shareDest,
          permission_scope: ["attractions", "stays", "food", "tips"],
          practical_tips: [shareTips],
          highlights: [shareTitle],
        }),
      });
      setToast(`Published shared travel memory code: ${created.share_code}`);
      await loadInsights();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to publish shared memory.");
    }
  };

  const handleImportShare = async (codeArg?: string) => {
    const code = (codeArg || importCode).trim().toUpperCase();
    if (!code) return;
    setError(null);
    try {
      await apiRequest(`/api/memory/shared/${encodeURIComponent(code)}/import`, {
        method: "POST",
      });
      setImportCode("");
      setToast(`Imported shared travel memory (${code}) into your Hindsight Digital Twin.`);
      await loadInsights();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not import shared memory code.");
    }
  };

  const handleRecall = async () => {
    setError(null);
    try {
      const res = await apiRequest<{
        memories: Array<{ id: string | number; text?: string; content?: string; confidence_score?: number; memory_type?: string }>;
        source_mode: string;
        error?: string;
      }>("/api/memory/recall", {
        method: "POST",
        body: JSON.stringify({ query: recallQuery, limit: 6 }),
      });
      setRecallResults(res.memories || []);
      if (res.error) setToast(`Recalled local memories (Hindsight warning: ${res.error})`);
      await loadInsights();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Recall failed.");
    }
  };

  const handleReflect = async () => {
    setError(null);
    try {
      const res = await apiRequest<{ synthesis?: string; reflection?: string }>(
        "/api/memory/reflect",
        {
          method: "POST",
          body: JSON.stringify({ query: reflectQuery }),
        }
      );
      setReflectText(res.synthesis || res.reflection || "No synthesis returned.");
      await loadInsights();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reflect failed.");
    }
  };

  const handleDeleteMemory = async (id: number) => {
    setError(null);
    try {
      const res = await apiRequest<{ message: string; hindsight_deleted?: boolean }>(
        `/api/memory/${id}`,
        { method: "DELETE" }
      );
      setToast(res.message);
      await loadInsights();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete memory.");
    }
  };

  const twin = insights?.digital_twin;
  const ti = twin?.travel_insights;
  const sp = insights?.structured_patterns;

  return (
    <div className="space-y-8">
      {insights && (
        <StatusNotice
          type={insights.status.last_error ? "warning" : insights.status.is_live ? "success" : "info"}
          title={
            insights.status.is_live
              ? `Hindsight Cloud Connected${insights.status.api_version ? ` (v${insights.status.api_version})` : ""}`
              : insights.status.last_error
                ? "Hindsight Cloud Unreachable — Honest Local Fallback Active"
                : "Structured Local Demo Memory Mode"
          }
          message={insights.status.notice}
        />
      )}

      {twin && twin.personalization_enabled === false && (
        <StatusNotice
          type="warning"
          title="Personalisation Paused in Privacy Controls"
          message="TripMind is not retaining passive experiences or injecting historical memories into new searches. Re-enable Personalisation under Account → Travel Preferences when ready."
        />
      )}

      {error && <StatusNotice type="error" message={error} />}
      {toast && <StatusNotice type="success" message={toast} />}

      {/* Focused Section Context Strip (Desktop uses Level 2 Nav; compact bar provides inline summary & quick jump) */}
      {isMemoryView && twin && (
        <Card className="p-4 flex flex-wrap items-center justify-between gap-3 bg-[#FFFCF5]">
          <div className="flex flex-wrap items-center gap-2.5 text-xs">
            <Badge variant="espresso">{twin.travel_personality || "Traveller"}</Badge>
            <span className="font-medium text-[#30251F]">{twin.user_name}</span>
            <span className="text-[#75675A]">
              · {twin.stats.total_memories} retained memories ·{" "}
              {Math.round((twin.confidence_score || 0.3) * 100)}% confidence
            </span>
          </div>
          <Link
            href="/intelligence"
            className="text-xs font-medium text-[#A77B55] hover:text-[#30251F]"
          >
            Inspect Travel Digital Twin &amp; Before/After Proof →
          </Link>
        </Card>
      )}

      {/* Personal Travel Digital Twin */}
      {!isMemoryView && twin && (
        <section>
          <div className="grid lg:grid-cols-12 gap-6 items-start">
            <Card className="lg:col-span-5 bg-[#FFFCF5]">
              <CardHeader className="bg-[#30251F] text-[#FFFCF5] rounded-t-2xl pb-5 border-b border-[#30251F]">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#D8B491]">
                    Personal Travel Digital Twin
                  </span>
                  <span className="inline-flex items-center rounded-full bg-[#A77B55] px-3 py-0.5 text-[11px] font-medium text-white">
                    {twin.travel_personality || "Traveller"}
                  </span>
                </div>
                <h2 className="type-section-heading text-[#FFFCF5] mt-1.5">
                  {twin.user_name}
                </h2>
                <p className="text-xs text-[#D7CBBF] mt-1 leading-relaxed">
                  {twin.personality_summary}
                </p>
              </CardHeader>
              <CardContent className="pt-5 space-y-5 text-xs">
                {!twin.sufficient_data && twin.onboarding_message && (
                  <div className="p-4 rounded-xl bg-[#F1EBDD] border border-dashed border-[#D5C5AA] text-[#75675A] leading-relaxed">
                    {twin.onboarding_message}
                  </div>
                )}

                {ti && (
                  <div className="grid grid-cols-2 gap-3 tabular-nums">
                    <div className="p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75">
                      <span className="text-[11px] text-[#75675A]">Preferred Mode</span>
                      <p className="type-metric text-lg text-[#30251F] mt-0.5">
                        {ti.most_preferred_transport_mode}
                      </p>
                    </div>
                    <div className="p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75">
                      <span className="text-[11px] text-[#75675A]">Avg Budget</span>
                      <p className="type-metric text-lg text-[#30251F] mt-0.5">
                        {formatINR(ti.average_travel_budget_inr)}
                      </p>
                    </div>
                    <div className="p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75">
                      <span className="text-[11px] text-[#75675A]">Journey Type</span>
                      <p className="font-semibold text-[#30251F] mt-0.5">
                        {ti.most_selected_journey_type}
                      </p>
                    </div>
                    <div className="p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75">
                      <span className="text-[11px] text-[#75675A]">Departure Window</span>
                      <p className="font-semibold text-[#30251F] mt-0.5">
                        {ti.preferred_departure_timings}
                      </p>
                    </div>
                    <div className="p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75">
                      <span className="text-[11px] text-[#75675A]">Typical Duration</span>
                      <p className="font-semibold text-[#30251F] mt-0.5">
                        {ti.typical_trip_duration_days} days
                      </p>
                    </div>
                    <div className="p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75">
                      <span className="text-[11px] text-[#75675A]">Frequent Class</span>
                      <p className="font-semibold text-[#30251F] mt-0.5">
                        {ti.frequently_selected_travel_class}
                      </p>
                    </div>
                  </div>
                )}

                {ti && (
                  <div className="p-3.5 rounded-xl bg-[#F1EBDD]/70 border border-[#E6DDCF] space-y-1.5">
                    <p className="text-[11px] uppercase tracking-[0.12em] text-[#75675A]">
                      Spending & Category Footprint
                    </p>
                    <p className="text-[#30251F]">{ti.travel_spending_patterns}</p>
                    <div className="flex flex-wrap gap-1 pt-1">
                      {ti.favourite_destination_categories.map((cat) => (
                        <Badge key={cat} variant="default">
                          {cat}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}

                {/* Hindsight Hub A: Learned Preferences with Correct / Dismiss Controls */}
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between">
                    <p className="text-[11px] uppercase tracking-[0.14em] text-[#75675A]">
                      A · Learned & Inferred Preferences
                    </p>
                    <span className="text-[11px] text-[#75675A]">
                      Confidence: {Math.round((twin.confidence_score || 0.3) * 100)}%
                    </span>
                  </div>
                  {twin.inferred_preferences.length === 0 ? (
                    <p className="text-[#75675A]">
                      No inferred traits yet — TripMind only infers traits once repeated real behaviour emerges.
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {twin.inferred_preferences.map((inf, idx) => {
                        const tKey = inf.trait_key || `trait_${idx}`;
                        const isEditing = editingTraitKey === tKey;
                        return (
                          <div
                            key={tKey}
                            className="p-3 rounded-xl bg-[#EEF0E6]/70 border border-[#D6DAC9] space-y-2"
                          >
                            <div className="flex items-start justify-between gap-2">
                              <div>
                                <div className="flex items-center gap-1.5">
                                  <span className="font-medium text-[#30251F]">{inf.trait}</span>
                                  <Badge variant={inf.corrected ? "espresso" : "olive"}>
                                    {inf.corrected ? "Corrected" : inf.confidence}
                                  </Badge>
                                </div>
                                <p className="text-[#30251F] mt-1">{inf.detail}</p>
                                {inf.source_experience && (
                                  <p className="text-[11px] text-[#75675A] mt-0.5">
                                    Source: {inf.source_experience}
                                  </p>
                                )}
                              </div>
                              <div className="flex items-center gap-1 shrink-0">
                                <button
                                  type="button"
                                  onClick={() => {
                                    setEditingTraitKey(isEditing ? null : tKey);
                                    setTraitCorrectionInput(inf.detail);
                                  }}
                                  className="p-1 rounded-lg text-[#75675A] hover:text-[#30251F] hover:bg-[#E6DDCF]/60"
                                  title="Correct inferred preference"
                                >
                                  <Edit3 className="h-3.5 w-3.5" />
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleTraitAction(tKey, "dismiss")}
                                  className="p-1 rounded-lg text-[#75675A] hover:text-[#8F4133] hover:bg-[#F8EAE6]"
                                  title="Dismiss inaccurate trait"
                                >
                                  <X className="h-3.5 w-3.5" />
                                </button>
                              </div>
                            </div>
                            {isEditing && (
                              <div className="flex gap-1.5 pt-1">
                                <Input
                                  value={traitCorrectionInput}
                                  onChange={(e) => setTraitCorrectionInput(e.target.value)}
                                  className="text-xs h-8"
                                />
                                <Button
                                  size="sm"
                                  variant="primary"
                                  onClick={() =>
                                    handleTraitAction(tKey, "correct", traitCorrectionInput)
                                  }
                                >
                                  Save
                                </Button>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>

            {/* Hindsight Hub D: Before & After Recommendation Improvements */}
            <Card className="lg:col-span-7">
              <CardHeader className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-[#E6DDCF]">
                <div>
                  <SectionLabel>D · Recommendation Improvements</SectionLabel>
                  <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                    Without vs With Hindsight Personalisation
                  </h3>
                  <p className="text-xs text-[#75675A] mt-1">
                    Authentic ranking comparison using your real retrieved options and Hindsight
                    memory bank — zero fabricated improvements.
                  </p>
                </div>
                <Button variant="primary" onClick={handleRunPhase2Cycle} disabled={demoLoading}>
                  <Play className="h-3.5 w-3.5" />
                  {demoLoading ? "Running Cycle..." : "Run Mysore → Goa Cycle"}
                </Button>
              </CardHeader>

              <CardContent className="pt-6 space-y-5 text-xs">
                {/* Live comparison on latest search */}
                {liveComp?.has_search && liveComp.comparison ? (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-medium text-[#30251F]">
                        Latest Search: {liveComp.origin} → {liveComp.destination} (
                        {liveComp.departure_date})
                      </p>
                      <Badge variant={liveComp.comparison.ranking_changed ? "olive" : "default"}>
                        {liveComp.comparison.ranking_changed
                          ? "Hindsight Changed #1 Option"
                          : "Aligned with Baseline"}
                      </Badge>
                    </div>
                    <div className="grid sm:grid-cols-2 gap-4 tabular-nums">
                      <div className="p-4 rounded-2xl bg-[#F1EBDD]/80 border border-[#D5C5AA]/80 space-y-1.5">
                        <Badge variant="default">Without Hindsight (Baseline)</Badge>
                        {liveComp.comparison.without_hindsight.best_overall ? (
                          <>
                            <p className="font-editorial text-lg text-[#30251F] pt-1">
                              {liveComp.comparison.without_hindsight.best_overall.carrier}
                            </p>
                            <p className="text-[#75675A]">
                              Mode:{" "}
                              <span className="uppercase">
                                {liveComp.comparison.without_hindsight.best_overall.mode}
                              </span>{" "}
                              ·{" "}
                              {liveComp.comparison.without_hindsight.best_overall.total_fare != null
                                ? formatINR(
                                    liveComp.comparison.without_hindsight.best_overall.total_fare
                                  )
                                : "Fare unavailable"}
                            </p>
                            <p className="text-[#75675A]">
                              Score: {liveComp.comparison.without_hindsight.best_overall.overall_score}{" "}
                              · Preference Match:{" "}
                              {liveComp.comparison.without_hindsight.best_overall.preference_score}%
                            </p>
                          </>
                        ) : (
                          <p className="text-[#75675A]">No baseline option</p>
                        )}
                      </div>

                      <div className="p-4 rounded-2xl bg-[#EEF0E6]/75 border border-[#D6DAC9] space-y-1.5">
                        <Badge variant="olive">
                          With Hindsight ({liveComp.comparison.memories_recalled_count} recalled)
                        </Badge>
                        {liveComp.comparison.with_hindsight.best_overall ? (
                          <>
                            <p className="font-editorial text-lg text-[#30251F] pt-1">
                              {liveComp.comparison.with_hindsight.best_overall.carrier}
                            </p>
                            <p className="text-[#5B6647]">
                              Mode:{" "}
                              <span className="uppercase">
                                {liveComp.comparison.with_hindsight.best_overall.mode}
                              </span>{" "}
                              ·{" "}
                              {liveComp.comparison.with_hindsight.best_overall.total_fare != null
                                ? formatINR(
                                    liveComp.comparison.with_hindsight.best_overall.total_fare
                                  )
                                : "Fare unavailable"}
                            </p>
                            <p className="text-[#5B6647]">
                              Score: {liveComp.comparison.with_hindsight.best_overall.overall_score} ·
                              Preference Match:{" "}
                              {liveComp.comparison.with_hindsight.best_overall.preference_score}%
                            </p>
                          </>
                        ) : (
                          <p className="text-[#75675A]">No personalised option</p>
                        )}
                      </div>
                    </div>
                    <p className="p-3.5 rounded-xl bg-[#FFFCF5] border border-[#E6DDCF] text-[#30251F] leading-relaxed">
                      {liveComp.comparison.explanation}
                    </p>
                  </div>
                ) : (
                  <div className="rounded-2xl border border-dashed border-[#E6DDCF] bg-[#F8F4EA]/60 p-6 text-center space-y-2">
                    <p className="font-editorial text-xl text-[#30251F]">
                      Run a Journey Search or Execute the Phase 2 Learning Cycle
                    </p>
                    <p className="text-[#75675A] max-w-md mx-auto">
                      Click &ldquo;Run Mysore → Goa Cycle&rdquo; to retain a real Hyderabad → Mysore
                      affordable train choice + feedback, then recall and personalise live Hyderabad →
                      Goa recommendations.
                    </p>
                  </div>
                )}

                {phase2Demo && (
                  <div className="p-4 rounded-2xl bg-[#30251F] text-[#F8F4EA] space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] uppercase tracking-[0.16em] text-[#D8B491]">
                        {phase2Demo.cycle}
                      </span>
                      <Badge variant="olive">{phase2Demo.journey_2.hindsight_status}</Badge>
                    </div>
                    <p>
                      <strong>Journey 1 ({phase2Demo.journey_1.route}):</strong> Selected{" "}
                      {phase2Demo.journey_1.selected_train?.train_name || "rail option"} (
                      {formatINR(phase2Demo.journey_1.selected_train?.total_fare || 0)}) &amp;
                      retained positive feedback.
                    </p>
                    <p>
                      <strong>Journey 2 ({phase2Demo.journey_2.route}):</strong>{" "}
                      {phase2Demo.journey_2.personalisation_comparison?.explanation}
                    </p>
                    {phase2Demo.reflection?.synthesis && (
                      <p className="text-[#E6DDCF] pt-1 border-t border-[#4B3D35]">
                        <strong>REFLECT Synthesis:</strong> {phase2Demo.reflection.synthesis}
                      </p>
                    )}
                  </div>
                )}

                {/* Hindsight Hub C: Structured Behaviour vs Inferred Layers */}
                {sp && (
                  <div className="space-y-3 pt-2 border-t border-[#E6DDCF]">
                    <p className="text-[11px] uppercase tracking-[0.14em] text-[#75675A]">
                      C · Travel Patterns & Evidence Separation
                    </p>
                    <div className="grid sm:grid-cols-2 gap-3">
                      <div className="p-3.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] space-y-1.5">
                        <p className="font-medium text-[#30251F]">Explicit & Observed Behaviour</p>
                        {[...(sp.observed_behaviour || []), ...(sp.explicit_preferences || [])]
                          .slice(0, 4)
                          .map((item) => (
                            <p key={item.trait_key} className="text-[#75675A] flex items-start gap-1.5">
                              <ArrowRight className="h-3 w-3 text-[#A77B55] shrink-0 mt-0.5" />
                              <span>{item.label}</span>
                            </p>
                          ))}
                      </div>
                      <div className="p-3.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] space-y-1.5">
                        <p className="font-medium text-[#30251F]">Outdated / Guardrail Notes</p>
                        {(sp.outdated_or_uncertain || []).length === 0 ? (
                          <p className="text-[#75675A]">
                            All retained patterns are currently consistent with recent bookings.
                          </p>
                        ) : (
                          sp.outdated_or_uncertain.map((item) => (
                            <p key={item.trait_key} className="text-[#75675A]">
                              • {item.label}
                            </p>
                          ))
                        )}
                      </div>
                    </div>
                  </div>
                )}

                <div className="pt-2 flex justify-end border-t border-[#E6DDCF]">
                  <Link
                    href="/intelligence?view=memory"
                    className="text-xs font-medium text-[#A77B55] hover:text-[#30251F]"
                  >
                    Inspect Retained Memories &amp; RETAIN · RECALL · REFLECT →
                  </Link>
                </div>
              </CardContent>
            </Card>
          </div>
        </section>
      )}

      {/* RETAIN / RECALL / REFLECT Workbench (Memory View) */}
      {isMemoryView && (
        <>
      <Card>
        <CardHeader className="border-b border-[#E6DDCF]">
          <SectionLabel>Memory Workbench</SectionLabel>
          <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
            RETAIN · RECALL · REFLECT
          </h3>
        </CardHeader>
        <CardContent className="pt-6 grid lg:grid-cols-3 gap-5 text-xs">
          <form
            onSubmit={handleRetain}
            className="p-5 rounded-2xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex flex-col justify-between space-y-3"
          >
            <div className="space-y-3">
              <p className="font-medium text-sm text-[#30251F] flex items-center gap-1.5">
                <Plus className="h-4 w-4 text-[#A77B55]" /> Retain Experience
              </p>
              <Select value={retainType} onChange={(e) => setRetainType(e.target.value)}>
                <option value="preference">Preference</option>
                <option value="experience">Experience</option>
                <option value="observation">Observation</option>
                <option value="recovery">Recovery</option>
              </Select>
              <Textarea
                rows={3}
                placeholder="e.g. Prefers daytime trains below ₹3,000 when travel time is under 12 hours."
                value={retainText}
                onChange={(e) => setRetainText(e.target.value)}
              />
            </div>
            <Button type="submit" size="sm" variant="primary" className="w-full">
              Retain Memory
            </Button>
          </form>

          <div className="p-5 rounded-2xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex flex-col justify-between space-y-3">
            <div className="space-y-3">
              <p className="font-medium text-sm text-[#30251F] flex items-center gap-1.5">
                <Search className="h-4 w-4 text-[#A77B55]" /> Recall Context
              </p>
              <Textarea
                rows={2}
                value={recallQuery}
                onChange={(e) => setRecallQuery(e.target.value)}
              />
              {recallResults.length > 0 && (
                <div className="space-y-1.5 max-h-40 overflow-y-auto">
                  {recallResults.map((r, i) => (
                    <div
                      key={`${r.id}-${i}`}
                      className="p-2.5 rounded-xl bg-[#FFFCF5] border border-[#E6DDCF] flex justify-between gap-2"
                    >
                      <span className="text-[#30251F]">{r.content || r.text}</span>
                      <Badge variant="olive" className="shrink-0">
                        {Math.round((r.confidence_score ?? 0.85) * 100)}%
                      </Badge>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <Button size="sm" variant="outline" className="w-full" onClick={handleRecall}>
              Query Memories
            </Button>
          </div>

          <div className="p-5 rounded-2xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex flex-col justify-between space-y-3">
            <div className="space-y-3">
              <p className="font-medium text-sm text-[#30251F] flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-[#A77B55]" /> Reflect Patterns
              </p>
              <Textarea
                rows={2}
                value={reflectQuery}
                onChange={(e) => setReflectQuery(e.target.value)}
              />
              {reflectText && (
                <div className="p-3 rounded-xl bg-[#30251F] text-[#F8F4EA] whitespace-pre-line max-h-40 overflow-y-auto leading-relaxed">
                  {reflectText}
                </div>
              )}
            </div>
            <Button size="sm" variant="secondary" className="w-full" onClick={handleReflect}>
              Synthesize Patterns
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Hindsight Hub B (Travel Memories) & E (Memory Activity Timeline) */}
      {insights && (
        <div className="grid lg:grid-cols-2 gap-6">
          <Card>
            <CardHeader className="border-b border-[#E6DDCF]">
              <SectionLabel>B · Retained Travel Memories</SectionLabel>
              <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                Meaningful Experiences ({insights.memories.length})
              </h3>
            </CardHeader>
            <CardContent className="pt-5 space-y-3 max-h-[460px] overflow-y-auto">
              {insights.memories.length === 0 ? (
                <p className="text-xs text-[#75675A]">
                  No memories stored yet. Select a journey, record trip feedback, or retain a note above.
                </p>
              ) : (
                insights.memories.map((m) => (
                  <div
                    key={m.id}
                    className="p-4 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex items-start justify-between gap-3 text-xs"
                  >
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap gap-1.5 items-center">
                        <Badge variant="espresso">{m.category_label || m.memory_type}</Badge>
                        <Badge variant="olive">
                          {Math.round((m.confidence_score ?? 0.85) * 100)}%{" "}
                          {m.confidence_type}
                        </Badge>
                        <Badge variant="bronze">{m.source_mode}</Badge>
                      </div>
                      <p className="text-[#30251F] leading-relaxed">{m.content}</p>
                      <p className="text-[11px] text-[#75675A]">
                        {m.source_experience ? `Source: ${m.source_experience} · ` : ""}
                        {new Date(m.created_at).toLocaleString()}
                      </p>
                    </div>
                    <button
                      onClick={() => handleDeleteMemory(m.id)}
                      className="p-1.5 rounded-full text-[#75675A] hover:text-[#8F4133] hover:bg-[#F8EAE6] cursor-pointer shrink-0"
                      title="Delete memory"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="border-b border-[#E6DDCF]">
              <SectionLabel>E · Memory Activity & Learning Timeline</SectionLabel>
              <h3 className="font-editorial text-2xl text-[#30251F] mt-1 flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-[#A77B55]" />
                Chronological Audit Trail
              </h3>
            </CardHeader>
            <CardContent className="pt-5 max-h-[460px] overflow-y-auto">
              {(insights.timeline || insights.learning_events).length === 0 ? (
                <p className="text-xs text-[#75675A]">No memory operations recorded yet.</p>
              ) : (
                <div className="space-y-3 pl-4 border-l border-[#D5C5AA]">
                  {(insights.timeline || []).map((item) => (
                    <div
                      key={item.id}
                      className="relative p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 text-xs space-y-1"
                    >
                      <span className="absolute -left-[21px] top-4 h-2.5 w-2.5 rounded-full bg-[#A77B55] ring-4 ring-[#FFFCF5]" />
                      <div className="flex items-center justify-between gap-2">
                        <Badge variant="espresso">{item.event_type}</Badge>
                        <span className="text-[11px] text-[#75675A]">
                          {item.created_at ? new Date(item.created_at).toLocaleDateString() : ""} ·{" "}
                          {item.source_mode}
                        </span>
                      </div>
                      <p className="font-medium text-[#30251F]">{item.title}</p>
                      <p className="text-[#75675A] leading-relaxed">{item.detail}</p>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* Innovation 7: Permission-Controlled Travel Memory Sharing */}
      <Card>
        <CardHeader className="border-b border-[#E6DDCF]">
          <SectionLabel>F · Travel Memory Sharing (Opt-In Knowledge Network)</SectionLabel>
          <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
            Share &amp; Import Trusted Traveller Insights
          </h3>
          <p className="text-xs text-[#75675A] mt-1">
            Publish anonymized stay, food, and route tips with permission controls — or import a friend&apos;s share code directly into your Hindsight memory bank.
          </p>
        </CardHeader>
        <CardContent className="pt-5 grid lg:grid-cols-2 gap-6 text-xs">
          <form onSubmit={handlePublishShare} className="space-y-3 p-4 rounded-2xl bg-[#F8F4EA] border border-[#E6DDCF]">
            <p className="font-semibold text-sm text-[#30251F]">Share a Field Learning Bundle</p>
            <div className="grid sm:grid-cols-2 gap-2.5">
              <Input
                value={shareDest}
                onChange={(e) => setShareDest(e.target.value)}
                placeholder="Destination (e.g. Ooty, Varkala)"
                required
              />
              <Input
                value={shareTitle}
                onChange={(e) => setShareTitle(e.target.value)}
                placeholder="Bundle title"
                required
              />
            </div>
            <Textarea
              rows={2}
              value={shareTips}
              onChange={(e) => setShareTips(e.target.value)}
              placeholder="Share practical stay, food, or transit tips (no private PNRs)"
              required
            />
            <Button type="submit" variant="primary" size="sm">
              Generate Permissioned Share Code
            </Button>
          </form>

          <div className="space-y-3 p-4 rounded-2xl bg-[#F8F4EA] border border-[#E6DDCF]">
            <p className="font-semibold text-sm text-[#30251F]">Import Friend or Community Memory</p>
            <div className="flex gap-2">
              <Input
                value={importCode}
                onChange={(e) => setImportCode(e.target.value)}
                placeholder="Enter Share Code (e.g. TM-SHARE-A1B2C3)"
              />
              <Button type="button" variant="outline" size="sm" onClick={() => handleImportShare()}>
                Import Code
              </Button>
            </div>
            <div className="space-y-2 max-h-40 overflow-y-auto pt-1">
              {sharedBundles.length === 0 ? (
                <p className="text-[#75675A]">No shared community bundles published yet — create the first one on the left.</p>
              ) : (
                sharedBundles.map((b) => (
                  <div
                    key={b.share_code}
                    className="p-2.5 rounded-xl bg-[#FFFCF5] border border-[#E6DDCF] flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <p className="font-medium text-[#30251F] truncate">
                        {b.destination} · {b.title}
                      </p>
                      <p className="text-[11px] text-[#75675A] truncate">
                        {b.share_code} · By {b.owner_name} · {(b.practical_tips || [])[0] || ""}
                      </p>
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => handleImportShare(b.share_code)}
                    >
                      Apply
                    </Button>
                  </div>
                ))
              )}
            </div>
          </div>
        </CardContent>
      </Card>
        </>
      )}
    </div>
  );
}

export default function TravelIntelligencePage() {
  return (
    <AppShell
      title="Travel Digital Twin & Hindsight Hub"
      subtitle="Evolving personal travel intelligence, memory timeline & before-and-after personalisation proof"
      requireAuth
    >
      <Suspense fallback={<div className="p-8 text-sm text-[#75675A]">Loading Digital Twin...</div>}>
        <IntelligenceContent />
      </Suspense>
    </AppShell>
  );
}
