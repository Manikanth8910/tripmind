"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { LogOut, Save, Server, SlidersHorizontal, User as UserIcon } from "lucide-react";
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
import { apiRequest, clearAuthSession, setAuthSession, getToken } from "@/lib/api";
import { formatProviderSourceLabel } from "@/lib/utils";

interface PreferencesPayload {
  name: string;
  email?: string;
  home_city: string;
  auth_provider?: string;
  avatar_url?: string | null;
  preferred_transportation: string;
  budget_preference: string;
  accommodation_preference: string;
  food_preferences: string[];
  interests: string[];
  comfort_preferences: string[];
  preferred_travel_pace: string;
  accessibility_requirements: string;
  preferred_departure_time?: string;
  preferred_train_class?: string;
  preferred_flight_cabin?: string;
  preferred_airline?: string;
  preferred_airlines?: string[];
  max_journey_duration_hours?: number | null;
  direct_journey_only?: boolean;
  travel_party_type?: string;
  default_budget_inr?: number;
  max_trip_budget_inr?: number | null;
  preferred_accommodation_budget_inr?: number | null;
  preferred_trip_duration_days?: number;
  preferred_seasons?: string[];
  personalization_enabled?: boolean;
}

const TRAVEL_INTEREST_OPTIONS = [
  "Nature and mountains",
  "Beaches",
  "Adventure and trekking",
  "Historical places",
  "Cultural experiences",
  "Food and local cuisine",
  "Shopping",
  "Wildlife",
  "Photography",
  "Relaxation",
  "Nightlife",
  "Spiritual destinations",
];

const SEASON_OPTIONS = ["Winter", "Spring", "Summer", "Monsoon", "Autumn"];

function SettingsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeTab = searchParams.get("tab") || "profile";

  const [name, setName] = useState("");
  const [accountEmail, setAccountEmail] = useState("");
  const [authProvider, setAuthProvider] = useState("local");
  const [homeCity, setHomeCity] = useState("Hyderabad");
  const [transport, setTransport] = useState("train");
  const [budgetPref, setBudgetPref] = useState("balanced");
  const [stayPref, setStayPref] = useState("boutique_hotel");
  const [pace, setPace] = useState("moderate");
  const [foodPrefs, setFoodPrefs] = useState("South Indian, Local Cuisine");
  const [interests, setInterests] = useState("Nature, Mountains, Historical");
  const [comfortPrefs, setComfortPrefs] = useState("Walkable stays, Low transfer friction");
  const [accessibility, setAccessibility] = useState("");
  const [depTimePref, setDepTimePref] = useState("any");
  const [trainClassPref, setTrainClassPref] = useState("3A");
  const [flightCabinPref, setFlightCabinPref] = useState("economy");
  const [airlinePref, setAirlinePref] = useState("");
  const [maxDurationHours, setMaxDurationHours] = useState<string>("");
  const [partyType, setPartyType] = useState("friends");
  const [directOnly, setDirectOnly] = useState(false);
  const [defaultBudget, setDefaultBudget] = useState(15000);
  const [maxTripBudget, setMaxTripBudget] = useState<string>("");
  const [stayBudget, setStayBudget] = useState<string>("");
  const [tripDurationDays, setTripDurationDays] = useState(4);
  const [selectedSeasons, setSelectedSeasons] = useState<string[]>([]);
  const [selectedInterests, setSelectedInterests] = useState<string[]>([
    "Nature and mountains",
    "Historical places",
  ]);
  const [personalizationEnabled, setPersonalizationEnabled] = useState(true);
  const [integrations, setIntegrations] = useState<Record<string, unknown> | null>(null);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<PreferencesPayload>("/api/profile/travel-preferences")
      .then((res) => {
        setName(res.name || "");
        setAccountEmail(res.email || "");
        setAuthProvider(res.auth_provider || "local");
        setHomeCity(res.home_city || "Hyderabad");
        setTransport(res.preferred_transportation || "train");
        setBudgetPref(res.budget_preference || "balanced");
        setStayPref(res.accommodation_preference || "boutique_hotel");
        setPace(res.preferred_travel_pace || "moderate");
        setFoodPrefs((res.food_preferences || []).join(", "));
        const loadedInterests = res.interests || [];
        setSelectedInterests(loadedInterests);
        setInterests(loadedInterests.join(", "));
        setComfortPrefs((res.comfort_preferences || []).join(", "));
        setAccessibility(res.accessibility_requirements || "");
        setDepTimePref(res.preferred_departure_time || "any");
        setTrainClassPref(res.preferred_train_class || "3A");
        setFlightCabinPref(res.preferred_flight_cabin || "economy");
        const airs =
          res.preferred_airlines && res.preferred_airlines.length > 0
            ? res.preferred_airlines.join(", ")
            : res.preferred_airline || "";
        setAirlinePref(airs);
        setMaxDurationHours(
          res.max_journey_duration_hours ? String(res.max_journey_duration_hours) : ""
        );
        setPartyType(res.travel_party_type || "friends");
        setDirectOnly(Boolean(res.direct_journey_only));
        setDefaultBudget(res.default_budget_inr || 15000);
        setMaxTripBudget(res.max_trip_budget_inr ? String(res.max_trip_budget_inr) : "");
        setStayBudget(
          res.preferred_accommodation_budget_inr
            ? String(res.preferred_accommodation_budget_inr)
            : ""
        );
        setTripDurationDays(res.preferred_trip_duration_days || 4);
        setSelectedSeasons(res.preferred_seasons || []);
        setPersonalizationEnabled(res.personalization_enabled !== false);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load profile."));

    apiRequest<Record<string, unknown>>("/api/integrations/status", { auth: false })
      .then(setIntegrations)
      .catch(() => {});
  }, []);

  const toggleInterestChip = (label: string) => {
    setSelectedInterests((prev) => {
      const exists = prev.some((i) => i.toLowerCase() === label.toLowerCase());
      const next = exists
        ? prev.filter((i) => i.toLowerCase() !== label.toLowerCase())
        : [...prev, label];
      setInterests(next.join(", "));
      return next;
    });
  };

  const toggleSeasonChip = (season: string) => {
    setSelectedSeasons((prev) =>
      prev.includes(season) ? prev.filter((s) => s !== season) : [...prev, season]
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setToast(null);
    setError(null);
    try {
      const mergedInterests = Array.from(
        new Set([
          ...selectedInterests,
          ...interests
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        ])
      );
      const parsedAirlines = airlinePref
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await apiRequest<{ message: string; user: Record<string, unknown> }>(
        "/api/profile/travel-preferences",
        {
          method: "PUT",
          body: JSON.stringify({
            name,
            home_city: homeCity,
            preferred_transportation: transport,
            budget_preference: budgetPref,
            accommodation_preference: stayPref,
            preferred_travel_pace: pace,
            food_preferences: foodPrefs.split(",").map((s) => s.trim()).filter(Boolean),
            interests: mergedInterests,
            comfort_preferences: comfortPrefs.split(",").map((s) => s.trim()).filter(Boolean),
            accessibility_requirements: accessibility,
            preferred_departure_time: depTimePref,
            preferred_train_class: trainClassPref,
            preferred_flight_cabin: flightCabinPref,
            preferred_airline: parsedAirlines[0] || "",
            preferred_airlines: parsedAirlines,
            max_journey_duration_hours: maxDurationHours ? Number(maxDurationHours) : null,
            travel_party_type: partyType,
            direct_journey_only: directOnly,
            default_budget_inr: defaultBudget,
            max_trip_budget_inr: maxTripBudget ? Number(maxTripBudget) : null,
            preferred_accommodation_budget_inr: stayBudget ? Number(stayBudget) : null,
            preferred_trip_duration_days: tripDurationDays,
            preferred_seasons: selectedSeasons,
            personalization_enabled: personalizationEnabled,
          }),
        }
      );
      const token = getToken();
      if (token && res.user) setAuthSession(token, res.user);
      setToast(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save preferences.");
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = () => {
    clearAuthSession();
    router.push("/auth");
  };

  return (
    <div className="space-y-6">
      <div className="grid lg:grid-cols-12 gap-6 items-start">
        <Card className={activeTab === "settings" ? "lg:col-span-6" : "lg:col-span-8"}>
          <CardHeader className="border-b border-[#D5C5AA]/75">
            <SectionLabel>
              {activeTab === "preferences"
                ? "Digital Twin Calibration"
                : activeTab === "settings"
                ? "Privacy & Hindsight Controls"
                : "Traveller Identity"}
            </SectionLabel>
            <h3 className="type-card-heading text-[#30251F] mt-1 flex items-center gap-2">
              {activeTab === "preferences" ? (
                <SlidersHorizontal className="h-4 w-4 text-[#A77B55]" />
              ) : (
                <UserIcon className="h-4 w-4 text-[#A77B55]" />
              )}
              {activeTab === "preferences"
                ? "Travel Preferences & Comfort"
                : activeTab === "settings"
                ? "Account & Privacy Settings"
                : "Personal Traveller Profile"}
            </h3>
          </CardHeader>
          <CardContent className="pt-6">
            {error && (
              <div className="mb-4">
                <StatusNotice type="error" message={error} />
              </div>
            )}
            {toast && (
              <div className="mb-4">
                <StatusNotice type="success" message={toast} />
              </div>
            )}

            <form onSubmit={handleSave} className="space-y-4 text-sm">
              {activeTab === "profile" && (
                <div className="grid sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-medium text-[#75675A] mb-1">
                      Full Name
                    </label>
                    <Input value={name} onChange={(e) => setName(e.target.value)} required />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-[#75675A] mb-1">
                      Home City
                    </label>
                    <Input
                      value={homeCity}
                      onChange={(e) => setHomeCity(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-[#75675A] mb-1">
                      Travel Party Style
                    </label>
                    <Select value={partyType} onChange={(e) => setPartyType(e.target.value)}>
                      <option value="solo">Solo Travel</option>
                      <option value="friends">Friends & Group</option>
                      <option value="family">Family Travel</option>
                    </Select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-[#75675A] mb-1">
                      Preferred Trip Duration (days)
                    </label>
                    <NumericInput
                      min={1}
                      max={30}
                      fallback={4}
                      value={tripDurationDays}
                      onValueChange={setTripDurationDays}
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-medium text-[#75675A] mb-1">
                      Sign-In Method &amp; Account Email
                    </label>
                    <div className="rounded-xl border border-[#D5C5AA]/80 bg-[#F1EBDD]/70 px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="text-[#30251F] font-medium">
                        {accountEmail || "Signed-in account"}
                      </span>
                      <Badge variant={authProvider.includes("google") ? "olive" : "default"}>
                        {authProvider === "google"
                          ? "Google Sign-In"
                          : authProvider === "local+google"
                          ? "Email + Google Linked"
                          : "Email & Password"}
                      </Badge>
                    </div>
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-medium text-[#75675A] mb-1">
                      Accessibility Requirements (optional)
                    </label>
                    <Input
                      value={accessibility}
                      onChange={(e) => setAccessibility(e.target.value)}
                      placeholder="e.g. Step-free ground-floor access, minimal uphill walks"
                    />
                  </div>
                </div>
              )}

              {activeTab === "preferences" && (
                <>
              <div className="grid sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Preferred Transportation
                  </label>
                  <Select value={transport} onChange={(e) => setTransport(e.target.value)}>
                    <option value="either">Compare All (Bus, Train & Flight)</option>
                    <option value="train">Train (Express / Scenic Rail)</option>
                    <option value="bus">Bus (Volvo / AC Sleeper)</option>
                    <option value="flight">Flight</option>
                  </Select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Spending Preference
                  </label>
                  <Select value={budgetPref} onChange={(e) => setBudgetPref(e.target.value)}>
                    <option value="budget">Budget</option>
                    <option value="balanced">Moderate / Balanced</option>
                    <option value="premium">Premium / Comfort</option>
                  </Select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Accommodation Preference
                  </label>
                  <Select value={stayPref} onChange={(e) => setStayPref(e.target.value)}>
                    <option value="hostel">Hostel / Homestay</option>
                    <option value="boutique_hotel">Boutique Central Hotel</option>
                    <option value="resort">Heritage / Luxury Resort</option>
                  </Select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Preferred Travel Pace
                  </label>
                  <Select value={pace} onChange={(e) => setPace(e.target.value)}>
                    <option value="relaxed">Relaxed</option>
                    <option value="moderate">Moderate</option>
                    <option value="packed">Packed</option>
                  </Select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Preferred Departure Window
                  </label>
                  <Select value={depTimePref} onChange={(e) => setDepTimePref(e.target.value)}>
                    <option value="any">Any time</option>
                    <option value="morning">Morning (05:00–11:59)</option>
                    <option value="afternoon">Afternoon (12:00–16:59)</option>
                    <option value="evening">Evening (17:00–20:59)</option>
                    <option value="night">Night (21:00–04:59)</option>
                  </Select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Preferred Train Class
                  </label>
                  <Select value={trainClassPref} onChange={(e) => setTrainClassPref(e.target.value)}>
                    <option value="SL">Sleeper (SL)</option>
                    <option value="3A">AC 3 Tier (3A)</option>
                    <option value="2A">AC 2 Tier (2A)</option>
                    <option value="1A">First AC (1A)</option>
                    <option value="CC">Chair Car (CC)</option>
                  </Select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Preferred Flight Cabin
                  </label>
                  <Select value={flightCabinPref} onChange={(e) => setFlightCabinPref(e.target.value)}>
                    <option value="economy">Economy</option>
                    <option value="premium_economy">Premium Economy</option>
                    <option value="business">Business Class</option>
                    <option value="first">First Class</option>
                  </Select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Preferred Airlines (comma-separated)
                  </label>
                  <Input
                    value={airlinePref}
                    onChange={(e) => setAirlinePref(e.target.value)}
                    placeholder="e.g. IndiGo, Air India"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Max Journey Duration (hours)
                  </label>
                  <Input
                    type="number"
                    min={1}
                    max={72}
                    value={maxDurationHours}
                    onChange={(e) => setMaxDurationHours(e.target.value)}
                    placeholder="e.g. 14"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Preferred Budget per Person (₹)
                  </label>
                  <NumericInput
                    min={1000}
                    fallback={15000}
                    value={defaultBudget}
                    onValueChange={setDefaultBudget}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Maximum Trip Budget (₹, optional)
                  </label>
                  <Input
                    type="number"
                    min={1000}
                    step={1000}
                    value={maxTripBudget}
                    onChange={(e) => setMaxTripBudget(e.target.value)}
                    placeholder="e.g. 40000"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#75675A] mb-1">
                    Accommodation Budget / Night (₹, optional)
                  </label>
                  <Input
                    type="number"
                    min={500}
                    step={500}
                    value={stayBudget}
                    onChange={(e) => setStayBudget(e.target.value)}
                    placeholder="e.g. 4500"
                  />
                </div>
                <div className="flex items-end pb-1 sm:col-span-2">
                  <label className="flex items-center gap-2 text-xs text-[#30251F] cursor-pointer">
                    <input
                      type="checkbox"
                      checked={directOnly}
                      onChange={(e) => setDirectOnly(e.target.checked)}
                      className="accent-[#30251F]"
                    />
                    Prefer direct / nonstop journeys over multi-stop connections
                  </label>
                </div>
              </div>

              <div className="space-y-2 pt-2">
                <label className="block text-xs font-medium text-[#75675A]">
                  Travel Interests (select multiple)
                </label>
                <div className="flex flex-wrap gap-2">
                  {TRAVEL_INTEREST_OPTIONS.map((item) => {
                    const active = selectedInterests.some(
                      (s) => s.toLowerCase() === item.toLowerCase()
                    );
                    return (
                      <button
                        type="button"
                        key={item}
                        onClick={() => toggleInterestChip(item)}
                        className={`px-3 py-1.5 rounded-full text-xs border transition-colors ${
                          active
                            ? "bg-[#30251F] text-[#FFFCF5] border-[#30251F]"
                            : "bg-[#F8F4EA] text-[#75675A] border-[#E6DDCF] hover:border-[#A77B55]"
                        }`}
                      >
                        {item}
                      </button>
                    );
                  })}
                </div>
                <Input
                  value={interests}
                  onChange={(e) => {
                    setInterests(e.target.value);
                    setSelectedInterests(
                      e.target.value
                        .split(",")
                        .map((s) => s.trim())
                        .filter(Boolean)
                    );
                  }}
                  placeholder="Additional interests (comma-separated)"
                />
              </div>

              <div className="space-y-2">
                <label className="block text-xs font-medium text-[#75675A]">
                  Preferred Travel Seasons
                </label>
                <div className="flex flex-wrap gap-2">
                  {SEASON_OPTIONS.map((season) => {
                    const active = selectedSeasons.includes(season);
                    return (
                      <button
                        type="button"
                        key={season}
                        onClick={() => toggleSeasonChip(season)}
                        className={`px-3 py-1.5 rounded-full text-xs border transition-colors ${
                          active
                            ? "bg-[#777A60] text-[#FFFCF5] border-[#777A60]"
                            : "bg-[#F8F4EA] text-[#75675A] border-[#E6DDCF] hover:border-[#A77B55]"
                        }`}
                      >
                        {season}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-[#75675A] mb-1">
                  Food Preferences (comma-separated)
                </label>
                <Input value={foodPrefs} onChange={(e) => setFoodPrefs(e.target.value)} />
              </div>

              <div>
                <label className="block text-xs font-medium text-[#75675A] mb-1">
                  Comfort Preferences (comma-separated)
                </label>
                <Input
                  value={comfortPrefs}
                  onChange={(e) => setComfortPrefs(e.target.value)}
                />
              </div>
                </>
              )}

              {activeTab === "settings" && (
              <div className="rounded-2xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 p-4 space-y-2">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <p className="text-xs font-medium text-[#30251F]">
                      Hindsight Memory Personalisation
                    </p>
                    <p className="text-[11px] text-[#75675A]">
                      TripMind stores your selected transport choices, budget patterns, and trip
                      feedback in your isolated Hindsight bank to tailor future rankings. Explicit
                      profile preferences always remain under your direct control.
                    </p>
                  </div>
                  <label className="flex items-center gap-2 text-xs font-medium text-[#30251F] shrink-0 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={personalizationEnabled}
                      onChange={(e) => setPersonalizationEnabled(e.target.checked)}
                      className="accent-[#30251F] h-4 w-4"
                    />
                    {personalizationEnabled ? "Active" : "Paused"}
                  </label>
                </div>
              </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-[#D5C5AA]/80">
                <Button
                  type="button"
                  variant="outline"
                  onClick={handleLogout}
                  className="text-[#8F4133] border-[#E5C7C0] hover:bg-[#F8EAE6]"
                >
                  <LogOut className="h-4 w-4" /> Sign Out
                </Button>
                <Button type="submit" variant="primary" disabled={saving}>
                  <Save className="h-4 w-4" />
                  {saving ? "Saving Digital Twin..." : "Save Profile & Preferences"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <Card className={activeTab === "settings" ? "lg:col-span-6" : "lg:col-span-4"}>
          <CardHeader className="border-b border-[#D5C5AA]/75">
            <SectionLabel>Platform Adapters</SectionLabel>
            <h3 className="type-card-heading text-[#30251F] mt-1 flex items-center gap-2">
              <Server className="h-4 w-4 text-[#A77B55]" />
              Integration Modes
            </h3>
          </CardHeader>
          <CardContent className="pt-5 space-y-3 text-xs">
            {integrations ? (
              <>
                <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex justify-between items-center">
                  <span className="font-medium text-[#30251F]">LLM Provider</span>
                  <Badge variant="olive">{formatProviderSourceLabel(String(integrations.llm_mode))}</Badge>
                </div>
                <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex justify-between items-center">
                  <span className="font-medium text-[#30251F]">Hindsight Memory</span>
                  <Badge variant="olive">{formatProviderSourceLabel(String(integrations.hindsight_mode))}</Badge>
                </div>
                <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex justify-between items-center">
                  <span className="font-medium text-[#30251F]">Railways Feed</span>
                  <Badge variant={String(integrations.railway_mode) === "demo_mode" ? "amber" : "olive"}>
                    {formatProviderSourceLabel(String(integrations.railway_mode))}
                  </Badge>
                </div>
                <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex justify-between items-center">
                  <span className="font-medium text-[#30251F]">Flights Feed</span>
                  <Badge variant={String(integrations.flight_mode) === "demo_mode" ? "amber" : "olive"}>
                    {formatProviderSourceLabel(String(integrations.flight_mode || "demo_mode"))}
                  </Badge>
                </div>
                <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex justify-between items-center">
                  <span className="font-medium text-[#30251F]">Accommodations</span>
                  <Badge variant={String(integrations.accommodation_mode) === "demo_estimate" ? "amber" : "olive"}>
                    {formatProviderSourceLabel(String(integrations.accommodation_mode || "demo_estimate"))}
                  </Badge>
                </div>
                <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex justify-between items-center">
                  <span className="font-medium text-[#30251F]">Google Sign-In</span>
                  <Badge
                    variant={
                      String(integrations.google_auth_mode) === "not_configured"
                        ? "amber"
                        : "olive"
                    }
                  >
                    {formatProviderSourceLabel(String(integrations.google_auth_mode || "not_configured"))}
                  </Badge>
                </div>
                <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex justify-between items-center">
                  <span className="font-medium text-[#30251F]">Weather Feed</span>
                  <Badge variant="default">{formatProviderSourceLabel(String(integrations.weather_mode))}</Badge>
                </div>
              </>
            ) : (
              <p className="text-[#75675A]">Checking backend integration status...</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export default function SettingsPage() {
  return (
    <AppShell
      title="Account & Preferences"
      subtitle="Personal profile, Travel Digital Twin preferences & integration provenance"
      requireAuth
    >
      <Suspense fallback={<div className="p-8 text-sm text-[#75675A]">Loading settings...</div>}>
        <SettingsContent />
      </Suspense>
    </AppShell>
  );
}
