"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Calendar,
  CheckCircle2,
  Copy,
  KeyRound,
  Link2,
  Pencil,
  Plus,
  Shield,
  Sparkles,
  Trash2,
  UserPlus,
  Users,
  Vote,
  Wallet,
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
import { apiRequest, getToken } from "@/lib/api";
import {
  MAX_TRAVEL_DATE,
  formatINR,
  getTodayIsoDate,
  pluralize,
  titleCase,
  validateIsoDate,
} from "@/lib/utils";

interface GroupMember {
  id?: number;
  user_id?: number | null;
  role?: string;
  name: string;
  individual_budget: number;
  preferred_transport?: string;
  interests: string[];
  accommodation_preference: string;
  comfort_requirement: string;
  preferred_activities: string[];
}

interface GroupTripData {
  id: number;
  is_admin?: boolean;
  invite_code?: string;
  invite_link?: string;
  name: string;
  origin: string;
  destination: string;
  days: number;
  trip_id?: number | null;
  members: GroupMember[];
  recommended_destinations?: Array<{
    name: string;
    state: string;
    estimated_per_person_budget_inr: number;
    recommendation_reason: string;
    categories: string[];
  }>;
  analysis_result: {
    budget_summary?: {
      min_individual_budget: number;
      max_individual_budget: number;
      average_budget: number;
      feasible_shared_budget: number;
      total_group_budget?: number;
    };
    preferred_transport_consensus?: string;
    recommended_transport?: {
      consensus_mode?: string;
      train?: { carrier_name?: string; train_name?: string; total_fare?: number; duration_label?: string } | null;
      flight?: { carrier_name?: string; airline_name?: string; total_fare?: number; duration_label?: string } | null;
    };
    common_interests?: string[];
    privacy_safe_hindsight_traits?: string[];
    conflicts?: Array<{
      type: string;
      severity: string;
      description: string;
      resolution: string;
    }>;
  };
  compromise_options: Array<{
    option_id: string;
    title: string;
    estimated_cost_per_person: number;
    description: string;
    satisfied_members: Array<{ name: string; match_pct: number; reason: string }>;
  }>;
  votes: Record<string, string[]>;
  budget_ledger?: {
    total_group_budget: number;
    shared_expenses_total: number;
    individual_expenses_total: number;
    total_recorded_expenses: number;
    member_balances: Array<{
      name: string;
      role: string;
      individual_budget: number;
      target_contribution: number;
      paid: number;
      fair_share: number;
      pending_contribution: number;
      net_balance: number;
    }>;
    settlement_transfers: Array<{ from: string; to: string; amount: number }>;
  };
  expenses?: Array<{
    id: number;
    title: string;
    category: string;
    amount: number;
    paid_by_member: string;
    split_type: string;
    participants?: string[];
  }>;
}

function GroupTravelContent() {
  const searchParams = useSearchParams();
  const linkedTripIdParam = searchParams.get("tripId");
  const [groups, setGroups] = useState<GroupTripData[]>([]);
  const [activeGroup, setActiveGroup] = useState<GroupTripData | null>(null);
  const [groupName, setGroupName] = useState(
    searchParams.get("name") || ""
  );
  const [origin, setOrigin] = useState(searchParams.get("origin") || "Hyderabad");
  const [destination, setDestination] = useState(
    searchParams.get("destination") || ""
  );
  const [days, setDays] = useState(
    Math.max(1, Number(searchParams.get("days") || "5") || 5)
  );

  const [joinCode, setJoinCode] = useState(searchParams.get("join") || "");
  const [joinBudget, setJoinBudget] = useState(14000);
  const [joinTransport, setJoinTransport] = useState("train");
  const [joinInterests, setJoinInterests] = useState("Nature, Food");

  const [memName, setMemName] = useState("");
  const [memBudget, setMemBudget] = useState(15000);
  const [memTransport, setMemTransport] = useState("train");
  const [memInterests, setMemInterests] = useState("Nature, Scenic");
  const [memComfort, setMemComfort] = useState("moderate");

  // Group expense inputs
  const [expTitle, setExpTitle] = useState("");
  const [expCat, setExpCat] = useState("accommodation");
  const [expAmount, setExpAmount] = useState(3200);
  const [expPaidBy, setExpPaidBy] = useState("");
  const [expSplitType, setExpSplitType] = useState<"shared" | "individual">("shared");

  const [voterName, setVoterName] = useState("");
  const [loading, setLoading] = useState(false);
  const [initialLoading, setInitialLoading] = useState(true);
  const [generatingTrip, setGeneratingTrip] = useState(false);
  const [tripStartDate, setTripStartDate] = useState<string>(() => {
    const today = getTodayIsoDate();
    const [y, m, d] = today.split("-").map(Number);
    return new Date(Date.UTC(y, m - 1, d + 21)).toISOString().slice(0, 10);
  });
  const [editingMemberId, setEditingMemberId] = useState<number | null>(null);
  const [editBudget, setEditBudget] = useState(15000);
  const [editTransport, setEditTransport] = useState("train");
  const [editComfort, setEditComfort] = useState("moderate");
  const [editInterests, setEditInterests] = useState("");
  const [expUseSubset, setExpUseSubset] = useState(false);
  const [expParticipants, setExpParticipants] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const showError = (msg: string) => {
    setToast(null);
    setError(msg);
  };

  const showSuccess = (msg: string) => {
    setError(null);
    setToast(msg);
  };

  useEffect(() => {
    const joinParam = searchParams.get("join");
    if (joinParam && joinParam.trim()) {
      setJoinCode(joinParam.trim().toUpperCase());
      showSuccess(`Invite code ${joinParam.trim().toUpperCase()} pre-filled — set your budget & click Join.`);
    }
    if (!getToken()) {
      setInitialLoading(false);
      return;
    }
    apiRequest<{ groups: GroupTripData[] }>("/api/groups")
      .then((res) => {
        setGroups(res.groups);
        if (res.groups.length > 0) {
          const matched = linkedTripIdParam
            ? res.groups.find((g) => g.trip_id === Number(linkedTripIdParam))
            : undefined;
          const picked = matched || res.groups[0];
          setActiveGroup(picked);
          const first = picked.members[0]?.name || "";
          setVoterName(first);
          setExpPaidBy(first);
          setExpParticipants(first ? [first] : []);
        }
      })
      .catch((err) => {
        showError(err instanceof Error ? err.message : "Could not load your group trips.");
      })
      .finally(() => {
        setInitialLoading(false);
      });
  }, [linkedTripIdParam, searchParams]);

  const syncUpdatedGroup = (updated: GroupTripData) => {
    setActiveGroup(updated);
    setGroups((prev) =>
      prev.some((g) => g.id === updated.id)
        ? prev.map((g) => (g.id === updated.id ? updated : g))
        : [updated, ...prev]
    );
    const memberNames = updated.members.map((m) => m.name);
    const fallbackName = memberNames[0] || "";
    if (!voterName || !memberNames.includes(voterName)) {
      setVoterName(fallbackName);
    }
    const nextPaidBy =
      expPaidBy && memberNames.includes(expPaidBy) ? expPaidBy : fallbackName;
    if (nextPaidBy !== expPaidBy) {
      setExpPaidBy(nextPaidBy);
    }
    setExpParticipants((prev) => {
      const filtered = prev.filter((p) => memberNames.includes(p));
      if (filtered.length > 0) return filtered;
      return nextPaidBy ? [nextPaidBy] : [];
    });
  };

  const handleCreateGroup = async () => {
    const cleanName = groupName.trim() || `${destination.trim() || "Group"} Trip`;
    const cleanOrigin = origin.trim();
    const cleanDest = destination.trim();
    if (cleanName.length < 2) {
      showError("Group name must be at least 2 characters.");
      return;
    }
    if (cleanOrigin.length < 2 || cleanDest.length < 2) {
      showError("Please enter valid origin and destination city names.");
      return;
    }
    if (cleanOrigin.toLowerCase() === cleanDest.toLowerCase()) {
      showError("Origin and destination must be different cities.");
      return;
    }
    if (!Number.isFinite(days) || days < 1 || days > 21) {
      showError("Trip duration must be between 1 and 21 days.");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const created = await apiRequest<GroupTripData>("/api/groups", {
        method: "POST",
        body: JSON.stringify({
          name: cleanName,
          origin: cleanOrigin,
          destination: cleanDest,
          days,
          trip_id: linkedTripIdParam ? Number(linkedTripIdParam) : null,
          members: [],
        }),
      });
      syncUpdatedGroup(created);
      setEditingMemberId(null);
      setGroupName("");
      showSuccess(
        "Group created! Add co-travellers below or share your invite code so friends can join."
      );
    } catch (err) {
      showError(err instanceof Error ? err.message : "Failed to create group.");
    } finally {
      setLoading(false);
    }
  };

  const handleJoinGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    const code = joinCode.trim().toUpperCase();
    if (code.length < 4) {
      showError("Enter a valid invitation code (at least 4 characters).");
      return;
    }
    if (!Number.isFinite(joinBudget) || joinBudget < 500 || joinBudget > 10_000_000) {
      showError("Personal budget must be between ₹500 and ₹1,00,00,000.");
      return;
    }
    setError(null);
    try {
      const joined = await apiRequest<GroupTripData>("/api/groups/join", {
        method: "POST",
        body: JSON.stringify({
          invite_code: code,
          individual_budget: joinBudget,
          preferred_transport: joinTransport,
          interests: joinInterests.split(",").map((s) => s.trim()).filter(Boolean),
        }),
      });
      syncUpdatedGroup(joined);
      setJoinCode("");
      showSuccess(`Joined group "${joined.name}" cleanly and refreshed shared plan.`);
    } catch (err) {
      showError(err instanceof Error ? err.message : "Failed to join group.");
    }
  };

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeGroup) return;
    const cleanMember = memName.trim();
    if (cleanMember.length < 1) {
      showError("Participant name cannot be empty.");
      return;
    }
    if (
      activeGroup.members.some(
        (m) => m.name.trim().toLowerCase() === cleanMember.toLowerCase()
      )
    ) {
      showError(`"${cleanMember}" is already in this group.`);
      return;
    }
    if (!Number.isFinite(memBudget) || memBudget < 500 || memBudget > 10_000_000) {
      showError("Participant budget must be between ₹500 and ₹1,00,00,000.");
      return;
    }
    setError(null);
    try {
      const updated = await apiRequest<GroupTripData>(
        `/api/groups/${activeGroup.id}/members`,
        {
          method: "POST",
          body: JSON.stringify({
            name: cleanMember,
            individual_budget: memBudget,
            preferred_transport: memTransport,
            interests: memInterests.split(",").map((s) => s.trim()).filter(Boolean),
            accommodation_preference: memComfort,
            comfort_requirement: memComfort,
            preferred_activities: memInterests.split(",").map((s) => s.trim()).filter(Boolean),
          }),
        }
      );
      syncUpdatedGroup(updated);
      setMemName("");
      showSuccess("Participant added & compromise options recalculated.");
    } catch (err) {
      showError(err instanceof Error ? err.message : "Failed to add member.");
    }
  };

  const startEditMember = (member: GroupMember) => {
    if (!member.id) return;
    setEditingMemberId(member.id);
    setEditBudget(member.individual_budget);
    setEditTransport(member.preferred_transport || "train");
    setEditComfort(member.comfort_requirement || "moderate");
    setEditInterests((member.interests || []).join(", "));
  };

  const handleSaveMemberEdit = async (memberId: number) => {
    if (!activeGroup) return;
    if (!Number.isFinite(editBudget) || editBudget < 500 || editBudget > 10_000_000) {
      showError("Updated budget must be between ₹500 and ₹1,00,00,000.");
      return;
    }
    try {
      const updated = await apiRequest<GroupTripData>(
        `/api/groups/${activeGroup.id}/members/${memberId}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            individual_budget: editBudget,
            preferred_transport: editTransport,
            accommodation_preference: editComfort,
            comfort_requirement: editComfort,
            interests: editInterests.split(",").map((s) => s.trim()).filter(Boolean),
          }),
        }
      );
      syncUpdatedGroup(updated);
      setEditingMemberId(null);
      showSuccess("Updated participant preferences & recalculated group consensus.");
    } catch (err) {
      showError(err instanceof Error ? err.message : "Could not update member preferences.");
    }
  };

  const handleRoleToggle = async (member: GroupMember) => {
    if (!activeGroup || !member.id) return;
    try {
      const nextRole = member.role === "admin" ? "member" : "admin";
      const updated = await apiRequest<GroupTripData>(
        `/api/groups/${activeGroup.id}/members/${member.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({ role: nextRole }),
        }
      );
      syncUpdatedGroup(updated);
      showSuccess(`Updated ${member.name}'s role to ${nextRole}.`);
    } catch (err) {
      showError(err instanceof Error ? err.message : "Could not update member role.");
    }
  };

  const handleRemoveMember = async (memberId?: number) => {
    if (!activeGroup || !memberId) return;
    try {
      const updated = await apiRequest<GroupTripData>(
        `/api/groups/${activeGroup.id}/members/${memberId}`,
        { method: "DELETE" }
      );
      if (editingMemberId === memberId) setEditingMemberId(null);
      syncUpdatedGroup(updated);
      showSuccess("Member removed & group budget updated.");
    } catch (err) {
      showError(err instanceof Error ? err.message : "Could not remove member.");
    }
  };

  const handleVote = async (optionId: string) => {
    if (!activeGroup || !voterName) return;
    try {
      const updated = await apiRequest<GroupTripData>(
        `/api/groups/${activeGroup.id}/vote`,
        {
          method: "POST",
          body: JSON.stringify({ member_name: voterName, option_id: optionId }),
        }
      );
      syncUpdatedGroup(updated);
      showSuccess(`Recorded ${voterName}'s vote.`);
    } catch (err) {
      showError(err instanceof Error ? err.message : "Vote failed.");
    }
  };

  const toggleExpenseParticipant = (name: string) => {
    setExpParticipants((prev) => {
      if (prev.includes(name)) {
        return prev.length > 1 ? prev.filter((p) => p !== name) : prev;
      }
      return [...prev, name];
    });
  };

  const handleAddGroupExpense = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeGroup) return;
    const cleanTitle = expTitle.trim();
    if (cleanTitle.length < 2) {
      showError("Expense title must be at least 2 characters.");
      return;
    }
    if (!Number.isFinite(expAmount) || expAmount < 1 || expAmount > 10_000_000) {
      showError("Expense amount must be between ₹1 and ₹1,00,00,000.");
      return;
    }
    if (!expPaidBy || !activeGroup.members.some((m) => m.name === expPaidBy)) {
      showError("Select a valid group member who paid for this expense.");
      return;
    }
    const targetParticipants =
      expSplitType === "individual"
        ? expParticipants.length > 0
          ? expParticipants
          : [expPaidBy]
        : expUseSubset
        ? expParticipants
        : [];
    if ((expSplitType === "individual" || expUseSubset) && targetParticipants.length === 0) {
      showError("Select at least one participant for this expense split.");
      return;
    }

    try {
      const updated = await apiRequest<GroupTripData>(
        `/api/groups/${activeGroup.id}/expenses`,
        {
          method: "POST",
          body: JSON.stringify({
            title: cleanTitle,
            category: expCat,
            amount: expAmount,
            paid_by_member: expPaidBy,
            split_type: expSplitType,
            participants: targetParticipants,
          }),
        }
      );
      syncUpdatedGroup(updated);
      setExpTitle("");
      showSuccess("Group expense recorded & member settlements updated.");
    } catch (err) {
      showError(err instanceof Error ? err.message : "Could not add group expense.");
    }
  };

  const handleDeleteGroupExpense = async (expId: number) => {
    if (!activeGroup) return;
    try {
      const updated = await apiRequest<GroupTripData>(
        `/api/groups/${activeGroup.id}/expenses/${expId}`,
        { method: "DELETE" }
      );
      syncUpdatedGroup(updated);
      showSuccess("Removed expense and updated member settlements.");
    } catch (err) {
      showError(err instanceof Error ? err.message : "Could not delete group expense.");
    }
  };

  const leadingOptionId = (() => {
    if (!activeGroup) return "opt_split_harmony";
    const votesMap = activeGroup.votes || {};
    const validIds = activeGroup.compromise_options.map((o) => o.option_id);
    if (validIds.length === 0) return "opt_split_harmony";
    const priority: Record<string, number> = {
      opt_split_harmony: 3,
      opt_budget_anchor: 2,
      opt_comfort_central: 1,
    };
    let bestId = validIds.includes("opt_split_harmony") ? "opt_split_harmony" : validIds[0];
    let bestCount = (votesMap[bestId] || []).length;
    for (const oid of validIds) {
      const c = (votesMap[oid] || []).length;
      if (
        c > bestCount ||
        (c === bestCount && (priority[oid] || 0) > (priority[bestId] || 0))
      ) {
        bestId = oid;
        bestCount = c;
      }
    }
    return bestId;
  })();

  const handleGenerateBalancedTrip = async () => {
    if (!activeGroup) return;
    const dateErr = validateIsoDate(tripStartDate, { label: "Departure date" });
    if (dateErr) {
      showError(dateErr);
      return;
    }
    setGeneratingTrip(true);
    setError(null);
    try {
      const res = await apiRequest<{
        trip: { id: number; title: string };
        group?: GroupTripData;
      }>(`/api/groups/${activeGroup.id}/create-trip`, {
        method: "POST",
        body: JSON.stringify({
          start_date: tripStartDate,
          option_id: leadingOptionId,
        }),
      });
      if (res.group) {
        syncUpdatedGroup(res.group);
      } else {
        syncUpdatedGroup({ ...activeGroup, trip_id: res.trip.id });
      }
      showSuccess(`Created group itinerary "${res.trip.title}"!`);
    } catch (err) {
      showError(err instanceof Error ? err.message : "Could not generate group itinerary.");
    } finally {
      setGeneratingTrip(false);
    }
  };

  const totalVotesCast = activeGroup
    ? Object.values(activeGroup.votes || {}).reduce((acc, arr) => acc + arr.length, 0)
    : 0;

  return (
    <div className="space-y-7">
      {error && <StatusNotice type="error" message={error} />}
      {toast && <StatusNotice type="success" message={toast} />}

      {/* Create Group + Join via Invitation Code */}
      <div className="grid lg:grid-cols-12 gap-5">
        <Card className="p-6 space-y-4 lg:col-span-8">
          <SectionLabel>Create Group</SectionLabel>
          <div className="grid sm:grid-cols-5 gap-3 items-end">
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-[#75675A] mb-1">Group Name</label>
              <Input
                value={groupName}
                onChange={(e) => setGroupName(e.target.value)}
                placeholder="e.g. Nilgiri Friends Trip"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#75675A] mb-1">Origin</label>
              <Input
                value={origin}
                onChange={(e) => setOrigin(e.target.value)}
                placeholder="e.g. Hyderabad"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#75675A] mb-1">Destination</label>
              <Input
                value={destination}
                onChange={(e) => setDestination(e.target.value)}
                placeholder="e.g. Ooty, Goa, Araku"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#75675A] mb-1">Days</label>
              <NumericInput
                min={1}
                max={21}
                fallback={5}
                value={days}
                onValueChange={setDays}
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-[#75675A]">
              You will start as group admin with your travel profile, and can add co-travellers or share an invite code immediately.
            </p>
            <Button variant="primary" onClick={handleCreateGroup} disabled={loading}>
              <Sparkles className="h-4 w-4" />
              {loading ? "Creating..." : "Create Group & Share Invite"}
            </Button>
          </div>

          {groups.length > 0 && (
            <div className="flex flex-wrap gap-2 pt-3 border-t border-[#E6DDCF]">
              {groups.map((g) => (
                <button
                  key={g.id}
                  onClick={() => {
                    setActiveGroup(g);
                    setEditingMemberId(null);
                    const first = g.members[0]?.name || "";
                    setVoterName(first);
                    setExpPaidBy(first);
                    setExpParticipants(first ? [first] : []);
                  }}
                  className={`px-3.5 py-1.5 rounded-full text-xs font-medium border transition-colors cursor-pointer ${
                    activeGroup?.id === g.id
                      ? "bg-[#30251F] text-[#F8F4EA] border-[#30251F]"
                      : "bg-[#F8F4EA] text-[#75675A] border-[#E6DDCF] hover:border-[#A77B55]"
                  }`}
                >
                  {g.name} · {g.destination} ({g.members.length} pax)
                </button>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-6 space-y-3 lg:col-span-4">
          <SectionLabel>Join with Invite Code</SectionLabel>
          <form onSubmit={handleJoinGroup} className="space-y-2.5 text-xs">
            <div className="flex gap-2">
              <Input
                placeholder="Invite Code (e.g. TM-AB12CD)"
                value={joinCode}
                onChange={(e) => setJoinCode(e.target.value)}
                required
              />
              <Button type="submit" variant="secondary" size="sm">
                <UserPlus className="h-3.5 w-3.5" /> Join
              </Button>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <NumericInput
                min={500}
                max={10_000_000}
                fallback={14000}
                value={joinBudget}
                onValueChange={setJoinBudget}
                placeholder="My Budget ₹"
              />
              <Select value={joinTransport} onChange={(e) => setJoinTransport(e.target.value)}>
                <option value="train">Prefer Train</option>
                <option value="flight">Prefer Flight</option>
                <option value="either">Either Mode</option>
              </Select>
            </div>
            <Input
              placeholder="Your interests (e.g. Nature, Cafes)"
              value={joinInterests}
              onChange={(e) => setJoinInterests(e.target.value)}
            />
          </form>
        </Card>
      </div>

      {!initialLoading && !activeGroup && (
        <Card className="p-8 text-center space-y-2 bg-[#FFFCF5] border border-[#E6DDCF]">
          <p className="font-editorial text-2xl text-[#30251F]">No group trips yet</p>
          <p className="text-xs text-[#75675A] max-w-md mx-auto">
            Create a group trip above to add co-travellers or share an invite code, or join an
            existing group using a friend&apos;s invitation code.
          </p>
        </Card>
      )}

      {activeGroup && (
        <div className="grid lg:grid-cols-12 gap-6 items-start">
          {/* LEFT: Travellers, Invite Controls & Group Budget Settlements */}
          <div className="lg:col-span-5 space-y-5">
            <Card>
              <CardHeader className="border-b border-[#E6DDCF] space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <SectionLabel>Invite &amp; Member Roles</SectionLabel>
                  {activeGroup.invite_code && (
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard?.writeText(activeGroup.invite_code || "");
                          showSuccess(`Copied invite code ${activeGroup.invite_code}`);
                        }}
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#F8F4EA] border border-[#E6DDCF] text-[11px] font-mono text-[#30251F] cursor-pointer hover:border-[#A77B55]"
                      >
                        <KeyRound className="h-3 w-3 text-[#A77B55]" />
                        {activeGroup.invite_code}
                        <Copy className="h-3 w-3 text-[#75675A]" />
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          const url = `${window.location.origin}/groups?join=${activeGroup.invite_code}`;
                          navigator.clipboard?.writeText(url);
                          showSuccess(`Copied invite link for ${activeGroup.invite_code}`);
                        }}
                        title="Copy Shareable Invite Link"
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#F8F4EA] border border-[#E6DDCF] text-[11px] text-[#30251F] cursor-pointer hover:border-[#A77B55]"
                      >
                        <Link2 className="h-3 w-3 text-[#A77B55]" /> Link
                      </button>
                    </div>
                  )}
                </div>
                <h3 className="font-editorial text-2xl text-[#30251F] flex items-center gap-2">
                  <Users className="h-4 w-4 text-[#A77B55]" />
                  Travellers ({activeGroup.members.length})
                </h3>
              </CardHeader>
              <CardContent className="pt-5 space-y-3">
                {activeGroup.members.map((m, idx) => (
                  <div
                    key={m.id || idx}
                    className="p-4 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 text-xs space-y-2 tabular-nums"
                  >
                    <div className="flex justify-between items-center gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-sm text-[#30251F]">{m.name}</span>
                        <Badge variant={m.role === "admin" ? "espresso" : "default"}>
                          {m.role || "member"}
                        </Badge>
                      </div>
                      <Badge variant="bronze">Cap {formatINR(m.individual_budget)}</Badge>
                    </div>
                    <p className="text-[#75675A]">
                      Mode: <strong className="capitalize">{m.preferred_transport || "train"}</strong> ·
                      Interests: {m.interests.join(", ")} · Comfort:{" "}
                      <span className="capitalize text-[#30251F]">{m.comfort_requirement}</span>
                    </p>
                    {activeGroup.is_admin && m.id && (
                      <div className="flex items-center gap-3 pt-1 text-[11px]">
                        <button
                          type="button"
                          onClick={() =>
                            editingMemberId === m.id
                              ? setEditingMemberId(null)
                              : startEditMember(m)
                          }
                          className="inline-flex items-center gap-1 text-[#30251F] hover:underline cursor-pointer"
                        >
                          <Pencil className="h-3 w-3" />
                          {editingMemberId === m.id ? "Cancel Edit" : "Edit"}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleRoleToggle(m)}
                          className="inline-flex items-center gap-1 text-[#A77B55] hover:underline cursor-pointer"
                        >
                          <Shield className="h-3 w-3" />
                          {m.role === "admin" ? "Set Member" : "Make Admin"}
                        </button>
                        {activeGroup.members.length > 1 && (
                          <button
                            type="button"
                            onClick={() => handleRemoveMember(m.id)}
                            className="inline-flex items-center gap-1 text-[#8F4133] hover:underline cursor-pointer"
                          >
                            <Trash2 className="h-3 w-3" /> Remove
                          </button>
                        )}
                      </div>
                    )}
                    {activeGroup.is_admin && m.id && editingMemberId === m.id && (
                      <div className="mt-2 pt-2.5 border-t border-[#D5C5AA]/70 space-y-2">
                        <div className="grid grid-cols-3 gap-1.5">
                          <NumericInput
                            min={500}
                            max={10_000_000}
                            fallback={15000}
                            value={editBudget}
                            onValueChange={setEditBudget}
                            placeholder="Budget ₹"
                          />
                          <Select
                            value={editTransport}
                            onChange={(e) => setEditTransport(e.target.value)}
                          >
                            <option value="train">Train</option>
                            <option value="flight">Flight</option>
                            <option value="either">Either</option>
                          </Select>
                          <Select
                            value={editComfort}
                            onChange={(e) => setEditComfort(e.target.value)}
                          >
                            <option value="budget">Budget</option>
                            <option value="moderate">Moderate</option>
                            <option value="comfort">Comfort</option>
                          </Select>
                        </div>
                        <div className="flex gap-1.5">
                          <Input
                            placeholder="Interests (comma-separated)"
                            value={editInterests}
                            onChange={(e) => setEditInterests(e.target.value)}
                          />
                          <Button
                            type="button"
                            size="sm"
                            variant="primary"
                            onClick={() => handleSaveMemberEdit(m.id!)}
                          >
                            Save
                          </Button>
                        </div>
                      </div>
                    )}
                  </div>
                ))}

                {activeGroup.is_admin && (
                  <form
                    onSubmit={handleAddMember}
                    className="pt-4 border-t border-[#E6DDCF] space-y-2.5 text-xs"
                  >
                    <p className="font-medium text-[#30251F] flex items-center gap-1.5">
                      <Plus className="h-3.5 w-3.5 text-[#A77B55]" /> Add Participant
                    </p>
                    <div className="grid grid-cols-2 gap-2">
                      <Input
                        placeholder="Name"
                        value={memName}
                        onChange={(e) => setMemName(e.target.value)}
                        required
                      />
                      <NumericInput
                        placeholder="Budget ₹"
                        min={500}
                        max={10_000_000}
                        fallback={10000}
                        value={memBudget}
                        onValueChange={setMemBudget}
                        required
                      />
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                      <Select value={memTransport} onChange={(e) => setMemTransport(e.target.value)}>
                        <option value="train">Train</option>
                        <option value="flight">Flight</option>
                        <option value="either">Either</option>
                      </Select>
                      <Input
                        placeholder="Interests"
                        value={memInterests}
                        onChange={(e) => setMemInterests(e.target.value)}
                      />
                      <Select value={memComfort} onChange={(e) => setMemComfort(e.target.value)}>
                        <option value="budget">Budget</option>
                        <option value="moderate">Moderate</option>
                        <option value="comfort">Comfort</option>
                      </Select>
                    </div>
                    <Button type="submit" size="sm" variant="outline" className="w-full">
                      Add &amp; Recalculate Consensus
                    </Button>
                  </form>
                )}
              </CardContent>
            </Card>

            {/* Group Budget & Settlements */}
            <Card>
              <CardHeader className="border-b border-[#E6DDCF]">
                <SectionLabel>Group Budget &amp; Settlement</SectionLabel>
                <h3 className="font-editorial text-2xl text-[#30251F] mt-1 flex items-center gap-2">
                  <Wallet className="h-4 w-4 text-[#A77B55]" />
                  Shared Expenses &amp; Balances
                </h3>
              </CardHeader>
              <CardContent className="pt-5 space-y-4 text-xs">
                {activeGroup.budget_ledger && (
                  <>
                    <div className="grid grid-cols-3 gap-2 text-center tabular-nums">
                      <div className="p-3 rounded-xl bg-[#30251F] text-[#FFFCF5]">
                        <p className="text-[10px] text-[#D8B491] uppercase tracking-wider">Total Pool</p>
                        <p className="type-metric text-xl text-[#FFFCF5]">
                          {formatINR(activeGroup.budget_ledger.total_group_budget)}
                        </p>
                      </div>
                      <div className="p-3 rounded-xl bg-[#F1EBDD] border border-[#D5C5AA]/80">
                        <p className="text-[10px] text-[#75675A]">Shared Spend</p>
                        <p className="type-metric text-xl text-[#30251F]">
                          {formatINR(activeGroup.budget_ledger.shared_expenses_total)}
                        </p>
                      </div>
                      <div className="p-3 rounded-xl bg-[#F1EBDD] border border-[#D5C5AA]/80">
                        <p className="text-[10px] text-[#75675A]">Individual</p>
                        <p className="type-metric text-xl text-[#30251F]">
                          {formatINR(activeGroup.budget_ledger.individual_expenses_total)}
                        </p>
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      {activeGroup.budget_ledger.member_balances.map((mb) => (
                        <div
                          key={mb.name}
                          className="p-2.5 rounded-xl bg-[#FFFCF5] border border-[#E6DDCF] flex items-center justify-between"
                        >
                          <div>
                            <p className="font-medium text-[#30251F]">{mb.name}</p>
                            <p className="text-[11px] text-[#75675A]">
                              Paid {formatINR(mb.paid)} · Share {formatINR(mb.fair_share)} · Pending{" "}
                              {formatINR(mb.pending_contribution)}
                            </p>
                          </div>
                          <Badge variant={mb.net_balance >= 0 ? "olive" : "amber"}>
                            {mb.net_balance >= 0
                              ? `+${formatINR(mb.net_balance)}`
                              : formatINR(mb.net_balance)}
                          </Badge>
                        </div>
                      ))}
                    </div>

                    {activeGroup.budget_ledger.settlement_transfers.length > 0 && (
                      <div className="p-3 rounded-xl bg-[#EEF0E6]/75 border border-[#D6DAC9] space-y-1">
                        <p className="font-medium text-[#30251F]">Recommended Settlement Summary</p>
                        {activeGroup.budget_ledger.settlement_transfers.map((st, idx) => (
                          <p key={idx} className="text-[#454E35] flex items-center gap-1.5">
                            <span>{st.from}</span>
                            <ArrowRight className="h-3 w-3" />
                            <span>{st.to}:</span>
                            <strong>{formatINR(st.amount)}</strong>
                          </p>
                        ))}
                      </div>
                    )}
                  </>
                )}

                <form onSubmit={handleAddGroupExpense} className="space-y-2 pt-3 border-t border-[#E6DDCF]">
                  <p className="font-medium text-[#30251F]">Record Group Expense</p>
                  <Input
                    placeholder="Title (e.g. Boutique Villa Deposit)"
                    value={expTitle}
                    onChange={(e) => setExpTitle(e.target.value)}
                    required
                  />
                  <div className="grid grid-cols-3 gap-2">
                    <NumericInput
                      min={1}
                      max={10_000_000}
                      fallback={500}
                      allowDecimal
                      value={expAmount}
                      onValueChange={setExpAmount}
                    />
                    <Select value={expPaidBy} onChange={(e) => setExpPaidBy(e.target.value)}>
                      {activeGroup.members.map((m) => (
                        <option key={m.name} value={m.name}>
                          {m.name}
                        </option>
                      ))}
                    </Select>
                    <Select
                      value={expSplitType}
                      onChange={(e) => {
                        const next = e.target.value as "shared" | "individual";
                        setExpSplitType(next);
                        if (next === "individual" && expPaidBy) {
                          setExpParticipants([expPaidBy]);
                        } else if (next === "shared") {
                          setExpUseSubset(false);
                        }
                      }}
                    >
                      <option value="shared">Shared Equal</option>
                      <option value="individual">For Member(s)</option>
                    </Select>
                  </div>
                  {expSplitType === "shared" && activeGroup.members.length > 1 && (
                    <label className="flex items-center gap-2 text-[11px] text-[#75675A] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={expUseSubset}
                        onChange={(e) => {
                          setExpUseSubset(e.target.checked);
                          if (e.target.checked && expParticipants.length === 0) {
                            setExpParticipants(activeGroup.members.map((m) => m.name));
                          }
                        }}
                      />
                      Split only among selected participants
                    </label>
                  )}
                  {(expSplitType === "individual" || expUseSubset) && (
                    <div className="space-y-1">
                      <p className="text-[11px] text-[#75675A]">
                        {expSplitType === "individual"
                          ? "Charged to member(s):"
                          : "Split equally between:"}
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {activeGroup.members.map((m) => {
                          const selected = expParticipants.includes(m.name);
                          return (
                            <button
                              key={m.name}
                              type="button"
                              onClick={() => toggleExpenseParticipant(m.name)}
                              className={`px-2.5 py-1 rounded-full text-[11px] border transition-colors cursor-pointer ${
                                selected
                                  ? "bg-[#30251F] text-[#F8F4EA] border-[#30251F]"
                                  : "bg-[#F8F4EA] text-[#75675A] border-[#E6DDCF]"
                              }`}
                            >
                              {m.name}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}
                  <div className="flex gap-2">
                    <Select value={expCat} onChange={(e) => setExpCat(e.target.value)}>
                      <option value="accommodation">Accommodation</option>
                      <option value="train_tickets">Train Tickets</option>
                      <option value="flight_tickets">Flight Tickets</option>
                      <option value="food">Food</option>
                      <option value="local_transport">Local Transit</option>
                      <option value="activities">Activities</option>
                      <option value="other">Other</option>
                    </Select>
                    <Button type="submit" size="sm" variant="primary" className="shrink-0">
                      Add Expense
                    </Button>
                  </div>
                </form>

                {(activeGroup.expenses || []).length > 0 && (
                  <div className="space-y-1.5 pt-2">
                    {(activeGroup.expenses || []).map((e) => (
                      <div
                        key={e.id}
                        className="flex items-center justify-between p-2.5 rounded-lg bg-[#F8F4EA] border border-[#E6DDCF]"
                      >
                        <div>
                          <p className="font-medium text-[#30251F]">{e.title}</p>
                          <p className="text-[10px] text-[#75675A]">
                            Paid by {e.paid_by_member} · {e.split_type} · {titleCase(e.category)}
                            {e.participants && e.participants.length > 0
                              ? ` · Split: ${e.participants.join(", ")}`
                              : ""}
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="font-medium text-[#30251F]">{formatINR(e.amount)}</span>
                          <button
                            type="button"
                            onClick={() => handleDeleteGroupExpense(e.id)}
                            className="text-[#8F4133] hover:opacity-75 cursor-pointer"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          {/* RIGHT: Shared Group Intelligence, Destination/Transport Picks, Consensus & Voting */}
          <div className="lg:col-span-7 space-y-6">
            <Card>
              <CardHeader className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E6DDCF]">
                <div>
                  <SectionLabel>Group Intelligence &amp; Consensus</SectionLabel>
                  <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                    {activeGroup.name} · {activeGroup.origin} → {activeGroup.destination} ({activeGroup.days}D)
                  </h3>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {activeGroup.trip_id && (
                    <Link href={`/trips/${activeGroup.trip_id}`}>
                      <Button size="sm" variant="outline">
                        Open Group Trip ↗
                      </Button>
                    </Link>
                  )}
                  {activeGroup.is_admin && (
                    <>
                      <label className="inline-flex items-center gap-1.5 text-[11px] text-[#75675A]">
                        <Calendar className="h-3.5 w-3.5 text-[#A77B55]" />
                        <Input
                          type="date"
                          aria-label="Group departure date"
                          min={getTodayIsoDate()}
                          max={MAX_TRAVEL_DATE}
                          value={tripStartDate}
                          onChange={(e) => setTripStartDate(e.target.value)}
                          className="h-8 w-36 text-xs py-1 px-2"
                        />
                      </label>
                      <Button
                        size="sm"
                        variant="primary"
                        onClick={handleGenerateBalancedTrip}
                        disabled={generatingTrip}
                      >
                        {generatingTrip
                          ? "Composing..."
                          : activeGroup.trip_id
                          ? "Regenerate Group Trip"
                          : "Generate Balanced Itinerary"}
                      </Button>
                    </>
                  )}
                </div>
              </CardHeader>
              <CardContent className="pt-5 space-y-5">
                {activeGroup.analysis_result?.budget_summary && (
                  <div className="grid grid-cols-3 gap-3 text-center text-xs tabular-nums">
                    <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80">
                      <p className="text-[#75675A]">Strictest Budget</p>
                      <p className="type-metric text-xl text-[#30251F] mt-1">
                        {formatINR(activeGroup.analysis_result.budget_summary.min_individual_budget)}
                      </p>
                    </div>
                    <div className="p-3.5 rounded-xl bg-[#30251F] text-[#FFFCF5]">
                      <p className="text-[#D8B491] text-[11px] uppercase tracking-wider">Feasible Shared Target</p>
                      <p className="type-metric text-xl text-[#FFFCF5] mt-1">
                        {formatINR(activeGroup.analysis_result.budget_summary.feasible_shared_budget)}
                      </p>
                    </div>
                    <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80">
                      <p className="text-[#75675A]">Highest Budget</p>
                      <p className="type-metric text-xl text-[#30251F] mt-1">
                        {formatINR(activeGroup.analysis_result.budget_summary.max_individual_budget)}
                      </p>
                    </div>
                  </div>
                )}

                {activeGroup.analysis_result?.common_interests && (
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="font-medium text-[#75675A]">Shared Common Ground:</span>
                    {activeGroup.analysis_result.common_interests.map((c) => (
                      <Badge key={c} variant="olive" className="capitalize">
                        {c}
                      </Badge>
                    ))}
                    <Badge variant="default" className="ml-auto">
                      {totalVotesCast} / {activeGroup.members.length} votes cast
                    </Badge>
                  </div>
                )}

                {activeGroup.analysis_result?.privacy_safe_hindsight_traits &&
                  activeGroup.analysis_result.privacy_safe_hindsight_traits.length > 0 && (
                    <div className="p-3 rounded-xl bg-[#EEF0E6]/60 border border-[#D6DAC9] text-xs text-[#454E35]">
                      <strong>Privacy-Safe Hindsight Alignment:</strong>{" "}
                      {activeGroup.analysis_result.privacy_safe_hindsight_traits.join(" · ")} (individual
                      memory records remain strictly private).
                    </div>
                  )}

                {/* Recommended Group Destinations & Transport */}
                {(activeGroup.recommended_destinations || []).length > 0 && (
                  <div className="space-y-2 text-xs">
                    <p className="font-medium text-[#75675A] uppercase tracking-[0.14em] text-[11px]">
                      Group-Compatible Destination Picks
                    </p>
                    <div className="grid sm:grid-cols-3 gap-2.5">
                      {(activeGroup.recommended_destinations || []).map((gd) => (
                        <div
                          key={gd.name}
                          className="p-3 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 space-y-1 tabular-nums"
                        >
                          <p className="font-medium text-[#30251F]">
                            {gd.name}, {gd.state}
                          </p>
                          <p className="text-[#A77B55]">
                            Est. {formatINR(gd.estimated_per_person_budget_inr)}/pax
                          </p>
                          <p className="text-[11px] text-[#75675A] line-clamp-2">
                            {gd.recommendation_reason}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {activeGroup.analysis_result?.recommended_transport && (
                  <div className="p-3.5 rounded-xl bg-[#FFFCF5] border border-[#E6DDCF] text-xs space-y-1">
                    <p className="font-medium text-[#30251F]">
                      Group Transport Consensus:{" "}
                      <span className="uppercase text-[#A77B55]">
                        {activeGroup.analysis_result.recommended_transport.consensus_mode}
                      </span>
                    </p>
                    <div className="flex flex-wrap gap-4 text-[#75675A]">
                      {activeGroup.analysis_result.recommended_transport.train && (
                        <span>
                          Train:{" "}
                          {activeGroup.analysis_result.recommended_transport.train.carrier_name ||
                            activeGroup.analysis_result.recommended_transport.train.train_name}{" "}
                          (
                          {formatINR(
                            activeGroup.analysis_result.recommended_transport.train.total_fare || 0
                          )}
                          )
                        </span>
                      )}
                      {activeGroup.analysis_result.recommended_transport.flight && (
                        <span>
                          Flight:{" "}
                          {activeGroup.analysis_result.recommended_transport.flight.carrier_name ||
                            activeGroup.analysis_result.recommended_transport.flight.airline_name}{" "}
                          (
                          {formatINR(
                            activeGroup.analysis_result.recommended_transport.flight.total_fare || 0
                          )}
                          )
                        </span>
                      )}
                    </div>
                  </div>
                )}

                <div className="space-y-2.5">
                  {(activeGroup.analysis_result?.conflicts || []).map((c, idx) => (
                    <div
                      key={idx}
                      className="p-4 rounded-xl bg-[#F7EFE4] border border-[#E6D3BC] text-xs space-y-1"
                    >
                      <p className="font-medium text-[#744D2C] flex items-center gap-1.5">
                        <AlertTriangle className="h-3.5 w-3.5" /> {c.description}
                      </p>
                      <p className="text-[#30251F]">
                        <strong>Resolution:</strong> {c.resolution}
                      </p>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            {/* Compromise Options + Voting */}
            <Card>
              <CardHeader className="flex flex-row items-center justify-between flex-wrap gap-3 border-b border-[#E6DDCF]">
                <div>
                  <SectionLabel>Shared Itinerary Proposals</SectionLabel>
                  <h3 className="font-editorial text-2xl text-[#30251F] mt-1">
                    Compromise Options &amp; Group Vote
                  </h3>
                </div>
                <Select
                  value={voterName}
                  onChange={(e) => setVoterName(e.target.value)}
                  className="w-52 text-xs py-2"
                >
                  {activeGroup.members.map((m) => (
                    <option key={m.name} value={m.name}>
                      Voting as: {m.name}
                    </option>
                  ))}
                </Select>
              </CardHeader>
              <CardContent className="pt-5 space-y-4">
                {activeGroup.compromise_options.map((opt) => {
                  const voters = activeGroup.votes?.[opt.option_id] || [];
                  const isWinner = opt.option_id === leadingOptionId;
                  return (
                    <div
                      key={opt.option_id}
                      className={`p-5 rounded-2xl border space-y-3 ${
                        isWinner
                          ? "border-[#5B6647] bg-[#EEF0E6]/45"
                          : "border-[#E6DDCF] bg-[#F8F4EA]/50"
                      }`}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <h4 className="font-editorial text-xl text-[#30251F]">{opt.title}</h4>
                            {isWinner && (
                              <Badge variant="olive">
                                {totalVotesCast > 0 ? "Leading Vote · Active Plan" : "Default Plan"}
                              </Badge>
                            )}
                          </div>
                          <p className="text-xs text-[#75675A] mt-1">{opt.description}</p>
                        </div>
                        <div className="text-right shrink-0">
                          <p className="type-metric text-xl text-[#30251F]">
                            {formatINR(opt.estimated_cost_per_person)}/pax
                          </p>
                          <Badge variant="espresso" className="mt-1">
                            {pluralize(voters.length, "vote")}
                          </Badge>
                        </div>
                      </div>

                      <div className="grid sm:grid-cols-2 gap-2 text-[11px]">
                        {opt.satisfied_members.map((sm) => (
                          <div
                            key={sm.name}
                            className="p-2.5 rounded-xl bg-[#FFFCF5] border border-[#E6DDCF]"
                          >
                            <span className="font-medium text-[#30251F]">{sm.name}</span>{" "}
                            <span className="text-[#5B6647] font-medium">({sm.match_pct}% fit)</span>
                            <p className="text-[#75675A] mt-0.5">{sm.reason}</p>
                          </div>
                        ))}
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#E6DDCF]">
                        <p className="text-[11px] text-[#75675A]">
                          {voters.length > 0 ? (
                            <span className="inline-flex items-center gap-1 text-[#5B6647] font-medium">
                              <CheckCircle2 className="h-3.5 w-3.5" /> Voted by: {voters.join(", ")}
                            </span>
                          ) : (
                            "Pending group votes"
                          )}
                        </p>
                        <Button size="sm" variant="outline" onClick={() => handleVote(opt.option_id)}>
                          <Vote className="h-3.5 w-3.5" /> Cast Vote
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}

export default function GroupTravelPage() {
  return (
    <AppShell
      title="Smart Group Travel"
      subtitle="Invites, role access, preference reconciliation, shared budgets & settlements"
      requireAuth
    >
      <Suspense fallback={<div className="p-8 text-sm text-[#75675A]">Loading Group Travel...</div>}>
        <GroupTravelContent />
      </Suspense>
    </AppShell>
  );
}
