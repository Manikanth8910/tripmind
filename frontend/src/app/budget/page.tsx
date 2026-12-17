"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Brain,
  Check,
  Pencil,
  Plus,
  SlidersHorizontal,
  Trash2,
  Wallet,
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
  NumericInput,
  SectionLabel,
  Select,
  StatusNotice,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import {
  dedupeTripsForSelector,
  formatINR,
  formatTripOptionLabel,
  titleCase,
} from "@/lib/utils";

const CATEGORIES = [
  { key: "train_tickets", label: "Train Tickets" },
  { key: "flight_tickets", label: "Flight Tickets" },
  { key: "accommodation", label: "Accommodation" },
  { key: "food", label: "Food" },
  { key: "local_transport", label: "Local Transportation" },
  { key: "activities", label: "Activities" },
  { key: "shopping", label: "Shopping" },
  { key: "emergency", label: "Emergency Expenses" },
  { key: "other", label: "Other Expenses" },
];

interface TripOption {
  id: number;
  title: string;
  origin?: string;
  destination?: string;
  start_date?: string;
  days?: number;
  status?: string;
  travellers_count?: number;
  total_budget?: number;
  selected_tier?: string;
}

interface ExpenseItem {
  id: number;
  category: string;
  title: string;
  estimated_amount: number;
  actual_amount: number;
  paid_by: string;
  is_shared: boolean;
  split_count: number;
  notes: string;
  created_at: string;
}

interface BudgetResponse {
  trip_id: number;
  trip_title: string;
  travellers_count: number;
  days?: number;
  is_multi_destination?: boolean;
  intercity_transport_total?: number;
  daily_average_spend?: number;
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
  summary: {
    total_budget: number;
    total_estimated: number;
    total_actual: number;
    remaining_budget: number;
    shared_expenses: number;
    individual_expenses: number;
    paid_by_summary: Record<string, number>;
    per_person_budget: number;
    per_person_actual: number;
    utilization_pct: number;
    overrun_warnings: string[];
    category_breakdown: Array<{
      category: string;
      estimated: number;
      actual: number;
      variance: number;
      share_pct: number;
    }>;
  };
  expenses: ExpenseItem[];
}

function BudgetContent() {
  const searchParams = useSearchParams();
  const [trips, setTrips] = useState<TripOption[]>([]);
  const [selectedTripId, setSelectedTripId] = useState<string>("");
  const [budgetData, setBudgetData] = useState<BudgetResponse | null>(null);

  // Expense create form
  const [category, setCategory] = useState("local_transport");
  const [title, setTitle] = useState("");
  const [estimatedAmount, setEstimatedAmount] = useState(0);
  const [actualAmount, setActualAmount] = useState(2500);
  const [paidBy, setPaidBy] = useState("Self");
  const [isShared, setIsShared] = useState(true);
  const [notes, setNotes] = useState("");

  // Budget configuration editor
  const [configOpen, setConfigOpen] = useState(false);
  const [overallBudgetInput, setOverallBudgetInput] = useState(15000);
  const [categoryBudgetInputs, setCategoryBudgetInputs] = useState<Record<string, number>>({});

  // Inline expense editor
  const [editingExpenseId, setEditingExpenseId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editActual, setEditActual] = useState(0);
  const [editPaidBy, setEditPaidBy] = useState("Self");

  const [retainedBanner, setRetainedBanner] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<{ trips: TripOption[] }>("/api/trips")
      .then((res) => {
        const paramId = searchParams.get("tripId");
        const unique = dedupeTripsForSelector(res.trips || [], paramId, "exact");
        setTrips(unique);
        if (paramId) setSelectedTripId(paramId);
        else if (unique.length > 0) setSelectedTripId(String(unique[0].id));
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load trips."));
  }, [searchParams]);

  const loadBudget = useCallback(async () => {
    if (!selectedTripId) return;
    try {
      const res = await apiRequest<BudgetResponse>(`/api/trips/${selectedTripId}/budget`);
      setBudgetData(res);
      setOverallBudgetInput(res.summary.total_budget);
      const map: Record<string, number> = {};
      for (const row of res.summary.category_breakdown) {
        map[row.category] = row.estimated;
      }
      setCategoryBudgetInputs(map);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load budget.");
    }
  }, [selectedTripId]);

  useEffect(() => {
    loadBudget();
  }, [loadBudget]);

  const handleSaveBudgetConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedTripId) return;
    setError(null);
    try {
      const res = await apiRequest<BudgetResponse>(
        `/api/trips/${selectedTripId}/budget-config`,
        {
          method: "PUT",
          body: JSON.stringify({
            total_budget: overallBudgetInput,
            category_budgets: categoryBudgetInputs,
          }),
        }
      );
      setBudgetData(res);
      setConfigOpen(false);
      setToast("Overall & category-wise budgets updated cleanly.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update budget settings.");
    }
  };

  const handleAddExpense = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedTripId || !title.trim()) return;
    setError(null);
    setRetainedBanner(null);
    try {
      const res = await apiRequest<{
        retained_memory?: { content?: string } | null;
      }>(`/api/trips/${selectedTripId}/expenses`, {
        method: "POST",
        body: JSON.stringify({
          category,
          title,
          estimated_amount: estimatedAmount,
          actual_amount: actualAmount,
          paid_by: paidBy,
          is_shared: isShared,
          split_count: isShared ? Math.max(1, budgetData?.travellers_count || 1) : 1,
          notes,
        }),
      });
      setTitle("");
      setNotes("");
      if (res.retained_memory?.content) {
        setRetainedBanner(
          `Hindsight retained observation: "${res.retained_memory.content}"`
        );
      }
      await loadBudget();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record expense.");
    }
  };

  const startEditExpense = (exp: ExpenseItem) => {
    setEditingExpenseId(exp.id);
    setEditTitle(exp.title);
    setEditActual(exp.actual_amount);
    setEditPaidBy(exp.paid_by);
  };

  const handleSaveExpenseEdit = async (expId: number) => {
    setError(null);
    try {
      await apiRequest(`/api/expenses/${expId}`, {
        method: "PUT",
        body: JSON.stringify({
          title: editTitle,
          actual_amount: editActual,
          paid_by: editPaidBy,
        }),
      });
      setEditingExpenseId(null);
      setToast("Expense entry updated.");
      await loadBudget();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not edit expense.");
    }
  };

  const handleDeleteExpense = async (expId: number) => {
    setError(null);
    try {
      await apiRequest(`/api/expenses/${expId}`, { method: "DELETE" });
      setToast("Incorrect expense entry removed.");
      await loadBudget();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete expense.");
    }
  };

  const maxCatVal = Math.max(
    1,
    ...(budgetData?.summary.category_breakdown || []).map((c) =>
      Math.max(c.estimated, c.actual)
    )
  );

  return (
    <div className="space-y-7">
      {error && <StatusNotice type="error" message={error} />}
      {toast && <StatusNotice type="success" message={toast} />}
      {retainedBanner && (
        <StatusNotice
          type="info"
          title="Hindsight Expense Learning Triggered"
          message={retainedBanner}
        />
      )}

      <Card surface="cream" className="p-5 flex flex-wrap items-end justify-between gap-4">
        <div className="flex-1 min-w-[240px]">
          <label className="block text-[13px] font-medium text-[#75675A] mb-1.5">
            Select Journey
          </label>
          <Select value={selectedTripId} onChange={(e) => setSelectedTripId(e.target.value)}>
            {trips.length === 0 ? (
              <option value="">No trips created yet</option>
            ) : (
              trips.map((t) => (
                <option key={t.id} value={String(t.id)}>
                  {formatTripOptionLabel(t, { includeBudget: true })}
                </option>
              ))
            )}
          </Select>
        </div>
        {budgetData && (
          <Button variant="outline" size="sm" onClick={() => setConfigOpen((o) => !o)}>
            <SlidersHorizontal className="h-3.5 w-3.5" />
            {configOpen ? "Close Budget Targets" : "Set Overall & Category Budgets"}
          </Button>
        )}
      </Card>

      {configOpen && budgetData && (
        <Card className="p-6">
          <form onSubmit={handleSaveBudgetConfig} className="space-y-4 text-xs">
            <div className="flex items-center justify-between">
              <div>
                <SectionLabel>Budget Allocation Targets</SectionLabel>
                <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                  Overall &amp; 9-Category Limits
                </h3>
              </div>
              <Button type="submit" variant="primary" size="sm">
                Save Targets
              </Button>
            </div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-3">
              <div>
                <label className="block font-medium text-[#30251F] mb-1">
                  Overall Trip Budget (₹)
                </label>
                <NumericInput
                  min={1000}
                  fallback={15000}
                  value={overallBudgetInput}
                  onValueChange={setOverallBudgetInput}
                />
              </div>
              {CATEGORIES.map((cat) => (
                <div key={cat.key}>
                  <label className="block text-[#75675A] mb-1">{cat.label} (₹)</label>
                  <NumericInput
                    min={0}
                    fallback={0}
                    allowDecimal
                    value={categoryBudgetInputs[cat.key] ?? 0}
                    onValueChange={(val) =>
                      setCategoryBudgetInputs((prev) => ({
                        ...prev,
                        [cat.key]: val,
                      }))
                    }
                  />
                </div>
              ))}
            </div>
          </form>
        </Card>
      )}

      {budgetData && (
        <>
          {(budgetData.summary.overrun_warnings || []).length > 0 && (
            <div className="rounded-2xl bg-[#F8EAE6] border border-[#E5C7C0] p-4 space-y-1 text-xs text-[#8F4133]">
              <p className="font-medium flex items-center gap-1.5">
                <AlertTriangle className="h-4 w-4" /> Budget Overrun Warnings
              </p>
              {budgetData.summary.overrun_warnings.map((w, i) => (
                <p key={i}>• {w}</p>
              ))}
            </div>
          )}

          {/* Restrained Financial Overview */}
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5 tabular-nums">
            <Card surface="espresso" className="p-6">
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#D8B491]">
                Overall Budget Cap
              </p>
              <p className="type-metric text-3xl sm:text-4xl text-[#FFFCF5] mt-2">
                {formatINR(budgetData.summary.total_budget)}
              </p>
              <p className="text-xs text-[#D7CBBF] mt-1.5">
                {formatINR(budgetData.summary.per_person_budget)} / person
              </p>
            </Card>
            <Card className="p-6">
              <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-[#75675A]">
                Estimated Allocation
              </p>
              <p className="type-metric text-3xl sm:text-4xl text-[#A77B55] mt-2">
                {formatINR(budgetData.summary.total_estimated)}
              </p>
              <p className="text-xs text-[#75675A] mt-1.5">
                {budgetData.daily_average_spend
                  ? `Daily avg ${formatINR(budgetData.daily_average_spend)}/day`
                  : "Across 9 travel categories"}
              </p>
            </Card>
            <Card className="p-6">
              <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-[#75675A]">
                Actual Recorded Spend
              </p>
              <p className="type-metric text-3xl sm:text-4xl text-[#30251F] mt-2">
                {formatINR(budgetData.summary.total_actual)}
              </p>
              <p className="text-xs text-[#75675A] mt-1.5">
                {formatINR(budgetData.summary.per_person_actual)}/pax · Shared{" "}
                {formatINR(budgetData.summary.shared_expenses)}
              </p>
            </Card>
            <Card surface="cream" className="p-6">
              <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-[#75675A]">
                Remaining Balance
              </p>
              <p
                className={`type-metric text-3xl sm:text-4xl mt-2 ${
                  budgetData.summary.remaining_budget >= 0
                    ? "text-[#5B6647]"
                    : "text-[#8F4133]"
                }`}
              >
                {formatINR(budgetData.summary.remaining_budget)}
              </p>
              <p className="text-xs text-[#75675A] mt-1.5">
                Utilization {budgetData.summary.utilization_pct}%
              </p>
            </Card>
          </div>

          {budgetData.is_multi_destination &&
            budgetData.per_destination_costs &&
            budgetData.per_destination_costs.length > 0 && (
              <Card>
                <CardHeader className="border-b border-[#D5C5AA]/75 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <SectionLabel>Multi-Destination Expense Breakdown</SectionLabel>
                    <h3 className="type-card-heading text-[#30251F] mt-1">
                      Cost per Destination &amp; Inter-City Transit
                    </h3>
                  </div>
                  <Badge variant="bronze" className="tabular-nums">
                    Intercity Transit: {formatINR(budgetData.intercity_transport_total || 0)}
                  </Badge>
                </CardHeader>
                <CardContent className="pt-5">
                  <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4 tabular-nums">
                    {budgetData.per_destination_costs.map((dc) => (
                      <div
                        key={`${dc.stop_index}-${dc.destination}`}
                        className="p-4 rounded-2xl bg-[#F8F4EA] border border-[#E6DDCF] space-y-2 text-xs"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-editorial text-lg text-[#30251F]">
                            {dc.destination}
                          </span>
                          <Badge variant="default">{dc.days}D</Badge>
                        </div>
                        <p className="type-metric text-2xl text-[#30251F]">
                          {formatINR(dc.total)}
                        </p>
                        <div className="pt-2 border-t border-[#E6DDCF] space-y-1 text-[#75675A]">
                          <div className="flex justify-between">
                            <span>Stay</span>
                            <span>{formatINR(dc.accommodation)}</span>
                          </div>
                          <div className="flex justify-between">
                            <span>Food</span>
                            <span>{formatINR(dc.food)}</span>
                          </div>
                          <div className="flex justify-between">
                            <span>Local Transit</span>
                            <span>{formatINR(dc.local_transport)}</span>
                          </div>
                          <div className="flex justify-between">
                            <span>Activities</span>
                            <span>{formatINR(dc.activities)}</span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}

          <div className="grid lg:grid-cols-12 gap-6 items-start">
            {/* Visual Analytics: 2 Charts */}
            <div className="lg:col-span-7 space-y-6">
              <Card>
                <CardHeader className="border-b border-[#D5C5AA]/75">
                  <SectionLabel>Chart 1 · Variance Comparison</SectionLabel>
                  <h3 className="type-card-heading text-[#30251F] mt-1 flex items-center gap-2">
                    <Wallet className="h-4 w-4 text-[#A77B55]" />
                    Estimated vs Actual Category Breakdown
                  </h3>
                  <div className="flex items-center gap-4 text-[11px] text-[#75675A] pt-1">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-full bg-[#D8CEBE]" /> Estimated
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-full bg-[#777A60]" /> Actual (Within Cap)
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-full bg-[#8F4133]" /> Over Estimate
                    </span>
                  </div>
                </CardHeader>
                <CardContent className="pt-6 space-y-4 tabular-nums">
                  {budgetData.summary.category_breakdown.map((row) => {
                    const estPct = Math.round((row.estimated / maxCatVal) * 100);
                    const actPct = Math.round((row.actual / maxCatVal) * 100);
                    const over = row.actual > row.estimated && row.estimated > 0;
                    return (
                      <div key={row.category} className="space-y-1.5">
                        <div className="flex justify-between text-xs">
                          <span className="font-medium text-[#30251F]">
                            {titleCase(row.category)}
                          </span>
                          <span className="text-[#75675A]">
                            Est {formatINR(row.estimated)} · Actual{" "}
                            <strong className={over ? "text-[#8F4133]" : "text-[#30251F]"}>
                              {formatINR(row.actual)}
                            </strong>
                          </span>
                        </div>
                        <div className="space-y-1">
                          <div className="h-2 rounded-full bg-[#F1EBDD] overflow-hidden">
                            <div
                              className="h-full bg-[#D8CEBE] rounded-full transition-all duration-500"
                              style={{ width: `${estPct}%` }}
                            />
                          </div>
                          <div className="h-2 rounded-full bg-[#F1EBDD] overflow-hidden">
                            <div
                              className={`h-full rounded-full transition-all duration-500 ${
                                over ? "bg-[#8F4133]" : "bg-[#777A60]"
                              }`}
                              style={{ width: `${actPct}%` }}
                            />
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="border-b border-[#D5C5AA]/75">
                  <SectionLabel>Chart 2 · Spend Distribution</SectionLabel>
                  <h3 className="type-card-heading text-[#30251F] mt-1">
                    Category-Wise Share &amp; Payer Contributions
                  </h3>
                </CardHeader>
                <CardContent className="pt-5 space-y-4 text-xs">
                  {/* Restrained stacked bar */}
                  <div className="h-4 w-full rounded-full bg-[#F1EBDD] overflow-hidden flex">
                    {budgetData.summary.category_breakdown
                      .filter((c) => c.share_pct > 0)
                      .map((c, idx) => {
                        const colors = [
                          "bg-[#30251F]",
                          "bg-[#A77B55]",
                          "bg-[#777A60]",
                          "bg-[#8F4133]",
                          "bg-[#5E5247]",
                          "bg-[#C1A88B]",
                        ];
                        return (
                          <div
                            key={c.category}
                            className={`${colors[idx % colors.length]} h-full`}
                            style={{ width: `${c.share_pct}%` }}
                            title={`${titleCase(c.category)}: ${c.share_pct}%`}
                          />
                        );
                      })}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {budgetData.summary.category_breakdown
                      .filter((c) => c.actual > 0)
                      .map((c) => (
                        <Badge key={c.category} variant="default">
                          {titleCase(c.category)}: {c.share_pct}%
                        </Badge>
                      ))}
                  </div>
                  {Object.keys(budgetData.summary.paid_by_summary || {}).length > 0 && (
                    <div className="pt-3 border-t border-[#E6DDCF] flex flex-wrap gap-2 items-center">
                      <span className="text-[#75675A] font-medium">Paid By Summary:</span>
                      {Object.entries(budgetData.summary.paid_by_summary).map(([payer, amt]) => (
                        <Badge key={payer} variant="bronze">
                          {payer}: {formatINR(amt)}
                        </Badge>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>

            {/* Record, Edit & Delete Expenses */}
            <Card className="lg:col-span-5">
                <CardHeader className="border-b border-[#D5C5AA]/75">
                  <SectionLabel>Expense Entry</SectionLabel>
                  <h3 className="type-card-heading text-[#30251F] mt-1 flex items-center gap-2">
                  <Plus className="h-4 w-4 text-[#A77B55]" />
                  Log Actual Spend
                </h3>
                <p className="text-xs text-[#75675A] mt-0.5">
                  Notable budget variances retain insights in Hindsight automatically.
                </p>
              </CardHeader>
              <CardContent className="pt-5">
                <form onSubmit={handleAddExpense} className="space-y-3.5 text-xs">
                  <div>
                    <label className="block text-[#75675A] mb-1">Category</label>
                    <Select value={category} onChange={(e) => setCategory(e.target.value)}>
                      {CATEGORIES.map((c) => (
                        <option key={c.key} value={c.key}>
                          {c.label}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <label className="block text-[#75675A] mb-1">Description</label>
                    <Input
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      placeholder="e.g. Mysore express tickets / Ooty hill cab"
                      required
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="block text-[#75675A] mb-1">Actual Amount (₹)</label>
                      <NumericInput
                        min={0}
                        fallback={0}
                        allowDecimal
                        value={actualAmount}
                        onValueChange={setActualAmount}
                        required
                      />
                    </div>
                    <div>
                      <label className="block text-[#75675A] mb-1">Estimated (0 = auto)</label>
                      <NumericInput
                        min={0}
                        fallback={0}
                        allowDecimal
                        value={estimatedAmount}
                        onValueChange={setEstimatedAmount}
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-2.5 items-end">
                    <div>
                      <label className="block text-[#75675A] mb-1">Paid By</label>
                      <Input value={paidBy} onChange={(e) => setPaidBy(e.target.value)} />
                    </div>
                    <label className="flex items-center gap-2 pb-2 text-[#30251F] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={isShared}
                        onChange={(e) => setIsShared(e.target.checked)}
                        className="accent-[#30251F]"
                      />
                      Shared group expense
                    </label>
                  </div>
                  <Button type="submit" variant="primary" className="w-full">
                    <Brain className="h-3.5 w-3.5" /> Record Expense
                  </Button>
                </form>

                {budgetData.expenses.length > 0 && (
                  <div className="mt-6 pt-5 border-t border-[#D5C5AA]/75 space-y-2.5 tabular-nums">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#75675A]">
                      Expense Ledger ({budgetData.expenses.length})
                    </p>
                    {budgetData.expenses.map((e) => (
                      <div
                        key={e.id}
                        className="text-xs p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75 space-y-2"
                      >
                        {editingExpenseId === e.id ? (
                          <div className="space-y-2">
                            <Input
                              value={editTitle}
                              onChange={(ev) => setEditTitle(ev.target.value)}
                            />
                            <div className="grid grid-cols-2 gap-2">
                              <Input
                                type="number"
                                min={0}
                                value={editActual}
                                onChange={(ev) => setEditActual(Number(ev.target.value) || 0)}
                              />
                              <Input
                                value={editPaidBy}
                                onChange={(ev) => setEditPaidBy(ev.target.value)}
                              />
                            </div>
                            <div className="flex justify-end gap-1.5">
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => setEditingExpenseId(null)}
                              >
                                <X className="h-3 w-3" /> Cancel
                              </Button>
                              <Button
                                size="sm"
                                variant="primary"
                                onClick={() => handleSaveExpenseEdit(e.id)}
                              >
                                <Check className="h-3 w-3" /> Save
                              </Button>
                            </div>
                          </div>
                        ) : (
                          <div className="flex justify-between items-center gap-2">
                            <div>
                              <p className="font-medium text-[#30251F]">{e.title}</p>
                              <p className="text-[11px] text-[#75675A]">
                                {titleCase(e.category)} · {e.paid_by} ·{" "}
                                {e.is_shared ? "Shared" : "Personal"}
                              </p>
                            </div>
                            <div className="flex items-center gap-1.5 shrink-0">
                              <Badge variant="bronze">{formatINR(e.actual_amount)}</Badge>
                              <button
                                onClick={() => startEditExpense(e)}
                                className="p-1 text-[#75675A] hover:text-[#30251F] cursor-pointer"
                                title="Edit expense"
                              >
                                <Pencil className="h-3.5 w-3.5" />
                              </button>
                              <button
                                onClick={() => handleDeleteExpense(e.id)}
                                className="p-1 text-[#75675A] hover:text-[#8F4133] cursor-pointer"
                                title="Delete expense"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

export default function BudgetPage() {
  return (
    <AppShell
      title="Advanced Budget Manager"
      subtitle="9-category tracking, overrun alerts, payer splits & Hindsight variance learning"
      requireAuth
    >
      <Suspense fallback={<div className="p-8 text-sm text-[#75675A]">Loading Budget Manager...</div>}>
        <BudgetContent />
      </Suspense>
    </AppShell>
  );
}
