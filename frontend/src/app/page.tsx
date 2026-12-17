"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  ArrowUpRight,
  Brain,
  Calendar,
  MapPin,
  ShieldCheck,
  Sparkles,
  Users,
} from "lucide-react";
import { Button, EditorialImage, NumericInput, SectionLabel } from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";
import { EDITORIAL_IMAGERY, getDestinationImage } from "@/lib/imagery";
import { MAX_TRAVEL_DATE, MIN_FALLBACK_TRAVEL_DATE, formatINR, validateIsoDate } from "@/lib/utils";

interface PublicDestination {
  id: number;
  name: string;
  state: string;
  tagline: string;
  image_url: string;
  categories: string[];
  avg_daily_budget_inr: number;
}

const STYLE_FILTERS = [
  { label: "All Escapes", value: "All", img: EDITORIAL_IMAGERY.heroCoastalVilla },
  { label: "Mountains", value: "Mountains", img: getDestinationImage("Ooty") },
  { label: "Heritage", value: "Historical", img: getDestinationImage("Jaipur") },
  { label: "Coastal", value: "Beaches", img: getDestinationImage("Goa") },
  { label: "Nature", value: "Nature", img: getDestinationImage("Munnar") },
];

export default function LandingPage() {
  const router = useRouter();
  const [destinations, setDestinations] = useState<PublicDestination[]>([]);
  const [activeFilter, setActiveFilter] = useState("All");

  // Hero Quick Planner Bar state
  const [heroTier, setHeroTier] = useState<"balanced" | "comfort" | "budget">("balanced");
  const [heroOrigin, setHeroOrigin] = useState("");
  const [heroDestination, setHeroDestination] = useState("");
  const [heroDate, setHeroDate] = useState("");
  const [heroTravellers, setHeroTravellers] = useState(2);

  // Dark Sanctuary quick launch state
  const [quickDest, setQuickDest] = useState("");
  const [quickDays, setQuickDays] = useState(4);
  const [quickPace, setQuickPace] = useState("moderate");

  useEffect(() => {
    apiRequest<{ destinations: PublicDestination[] }>("/api/destinations", {
      auth: false,
    })
      .then((res) => setDestinations(res.destinations || []))
      .catch(() => {});
  }, []);

  const filteredDestinations =
    activeFilter === "All"
      ? destinations
      : destinations.filter((d) =>
          (d.categories || []).some((c) => c.toLowerCase() === activeFilter.toLowerCase())
        );

  const handleHeroSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const params = new URLSearchParams({
      travellers: String(Math.max(1, heroTravellers)),
      tier: heroTier,
    });
    if (heroOrigin.trim()) params.set("origin", heroOrigin.trim());
    if (heroDestination.trim()) params.set("destination", heroDestination.trim());
    if (heroDate && !validateIsoDate(heroDate)) {
      params.set("date", heroDate);
    }
    router.push(`/planner?${params.toString()}`);
  };

  const handleSanctuaryLaunch = (e: React.FormEvent) => {
    e.preventDefault();
    const params = new URLSearchParams({
      days: String(quickDays),
      pace: quickPace,
    });
    if (quickDest) params.set("destination", quickDest);
    router.push(`/planner?${params.toString()}`);
  };

  return (
    <div className="min-h-screen bg-[#F8F4EA] text-[#30251F]">
      {/* Refined Editorial Header */}
      <header className="sticky top-0 z-40 bg-[#F8F4EA]/90 backdrop-blur-md border-b border-[#D5C5AA]/80">
        <div className="max-w-7xl mx-auto px-5 sm:px-8 h-18 flex items-center justify-between gap-4">
          <Link href="/" className="font-editorial text-2xl sm:text-[30px] tracking-[-0.02em] text-[#30251F]">
            tripmind
          </Link>

          <nav className="hidden md:flex items-center gap-8 text-[14px] font-medium text-[#75675A]">
            <Link href="/destinations" className="hover:text-[#30251F] transition-colors">
              Destinations
            </Link>
            <Link href="/planner" className="hover:text-[#30251F] transition-colors">
              AI Planner
            </Link>
            <Link href="/railways" className="hover:text-[#30251F] transition-colors">
              Railways
            </Link>
            <Link href="/intelligence" className="hover:text-[#30251F] transition-colors">
              Hindsight Twin
            </Link>
            <Link href="/rescue" className="hover:text-[#30251F] transition-colors">
              Rescue Centre
            </Link>
          </nav>

          <div className="flex items-center gap-2.5">
            <Link href="/auth">
              <Button variant="outline" size="sm">
                Sign In
              </Button>
            </Link>
            <Link href="/dashboard">
              <Button variant="primary" size="sm">
                Open Journal
              </Button>
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Editorial Headline + Framed Coastal Photography + Floating Glass Strip */}
      <section className="max-w-7xl mx-auto px-5 sm:px-8 pt-10 sm:pt-14 pb-16">
        <div className="text-center max-w-3xl mx-auto space-y-5 editorial-enter">
          <SectionLabel>Self-Learning Travel Intelligence</SectionLabel>
          <h1 className="font-editorial text-4xl sm:text-6xl lg:text-[68px] text-[#30251F] leading-[1.03] tracking-[-0.02em]">
            Where Intelligence Meets the Extraordinary
          </h1>
          <p className="text-sm sm:text-base text-[#75675A] max-w-xl mx-auto leading-relaxed">
            A calm, self-learning travel journal powered by Hindsight memory and deterministic
            feasibility validation — crafted for journeys that work in the real world.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
            <Link href="/planner">
              <Button variant="primary" size="lg">
                Explore Journeys
                <ArrowUpRight className="h-4 w-4" />
              </Button>
            </Link>
            <Link href="/intelligence">
              <Button variant="outline" size="lg">
                Experience Hindsight Learning
              </Button>
            </Link>
          </div>
        </div>

        {/* Hero Photograph + Glassmorphic Planner Bar */}
        <div className="mt-10 sm:mt-12 relative rounded-3xl overflow-hidden border border-[#E6DDCF] shadow-[0_18px_50px_rgba(48,37,31,0.12)]">
          <div className="h-[440px] sm:h-[540px] relative">
            <EditorialImage
              src={EDITORIAL_IMAGERY.heroCoastalVilla}
              alt="Sunlit coastal sanctuary overlooking open water"
              className="h-full w-full object-cover"
            />
            <div className="absolute inset-0 bg-gradient-to-t from-[#241B16]/80 via-[#241B16]/15 to-transparent" />
          </div>

          {/* Floating Glass Command Bar */}
          <div className="relative sm:absolute sm:inset-x-6 sm:bottom-6 bg-[#30251F]/88 sm:bg-[#30251F]/72 backdrop-blur-md border-t sm:border border-[#FFFCF5]/20 sm:rounded-2xl p-5 sm:p-6 text-[#F8F4EA]">
            <form onSubmit={handleHeroSearch} className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="font-editorial text-lg text-[#FFFCF5]">
                    Curated Journeys
                  </p>
                  <p className="text-xs text-[#E6DDCF]/80">
                    Orchestrate rail corridors, central stays & realistic day-wise schedules
                  </p>
                </div>
                <div className="inline-flex rounded-full bg-[#241B16]/60 p-1 border border-[#FFFCF5]/15">
                  {(["balanced", "comfort", "budget"] as const).map((tier) => (
                    <button
                      type="button"
                      key={tier}
                      onClick={() => setHeroTier(tier)}
                      className={`px-3.5 py-1 rounded-full text-xs capitalize transition-all cursor-pointer ${
                        heroTier === tier
                          ? "bg-[#FFFCF5] text-[#30251F] font-medium"
                          : "text-[#E6DDCF] hover:text-white"
                      }`}
                    >
                      {tier}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-1 border-t border-[#FFFCF5]/15">
                <label className="block pt-2 sm:border-r sm:border-[#FFFCF5]/15 sm:pr-3">
                  <span className="block text-[10px] uppercase tracking-[0.16em] text-[#E6DDCF]/75 mb-1">
                    Origin
                  </span>
                  <div className="flex items-center gap-2">
                    <MapPin className="h-3.5 w-3.5 text-[#D8B491] shrink-0" />
                    <input
                      value={heroOrigin}
                      onChange={(e) => setHeroOrigin(e.target.value)}
                      className="w-full bg-transparent text-sm text-[#FFFCF5] focus:outline-none placeholder:text-[#E6DDCF]/50"
                      placeholder="Hyderabad"
                    />
                  </div>
                </label>

                <label className="block pt-2 lg:border-r lg:border-[#FFFCF5]/15 lg:pr-3">
                  <span className="block text-[10px] uppercase tracking-[0.16em] text-[#E6DDCF]/75 mb-1">
                    Destination
                  </span>
                  <div className="flex items-center gap-2">
                    <Sparkles className="h-3.5 w-3.5 text-[#D8B491] shrink-0" />
                    <input
                      value={heroDestination}
                      onChange={(e) => setHeroDestination(e.target.value)}
                      className="w-full bg-transparent text-sm text-[#FFFCF5] focus:outline-none placeholder:text-[#E6DDCF]/50"
                      placeholder="Ooty"
                    />
                  </div>
                </label>

                <label className="block pt-2 sm:border-r sm:border-[#FFFCF5]/15 sm:pr-3">
                  <span className="block text-[10px] uppercase tracking-[0.16em] text-[#E6DDCF]/75 mb-1">
                    Departure
                  </span>
                  <div className="flex items-center gap-2">
                    <Calendar className="h-3.5 w-3.5 text-[#D8B491] shrink-0" />
                    <input
                      type="date"
                      min={MIN_FALLBACK_TRAVEL_DATE}
                      max={MAX_TRAVEL_DATE}
                      value={heroDate}
                      onChange={(e) => setHeroDate(e.target.value)}
                      className="w-full bg-transparent text-sm text-[#FFFCF5] focus:outline-none [color-scheme:dark]"
                    />
                  </div>
                </label>

                <label className="block pt-2">
                  <span className="block text-[10px] uppercase tracking-[0.16em] text-[#E6DDCF]/75 mb-1">
                    Travellers
                  </span>
                  <div className="flex items-center gap-2">
                    <Users className="h-3.5 w-3.5 text-[#D8B491] shrink-0" />
                    <NumericInput
                      unstyled
                      min={1}
                      max={20}
                      fallback={1}
                      value={heroTravellers}
                      onValueChange={setHeroTravellers}
                      className="w-full bg-transparent text-sm text-[#FFFCF5] focus:outline-none"
                    />
                  </div>
                </label>
              </div>

              <button
                type="submit"
                className="w-full py-3 rounded-full bg-[#FFFCF5] text-[#30251F] text-sm font-medium hover:bg-[#F1EBDD] transition-colors cursor-pointer"
              >
                Begin Intelligent Planning
              </button>
            </form>
          </div>
        </div>
      </section>

      {/* Editorial Statement + 3-Photo Asymmetric Strip */}
      <section className="max-w-7xl mx-auto px-5 sm:px-8 py-14 border-t border-[#E6DDCF]">
        <div className="text-center max-w-4xl mx-auto space-y-3 mb-14">
          <h2 className="text-2xl sm:text-4xl font-light tracking-[0.06em] uppercase text-[#30251F]">
            Not Just an Itinerary. A Living Journey.
          </h2>
          <p className="text-xs sm:text-sm text-[#75675A] max-w-xl mx-auto leading-relaxed">
            From Nilgiri mountain rail corridors to Udaipur lakefront palaces, TripMind pairs
            persistent experiential memory with deterministic logistics so every day flows smoothly.
          </p>
        </div>

        <div className="grid lg:grid-cols-12 gap-8 items-center">
          <div className="lg:col-span-5 space-y-5">
            <h3 className="font-editorial text-4xl sm:text-5xl text-[#30251F] leading-[1.08]">
              Discover.
              <br />
              Intentional.
              <br />
              Journeys.
            </h3>
            <p className="text-sm text-[#75675A] leading-relaxed max-w-sm">
              Every route is checked against real opening hours, haversine distances, junction
              buffers, and your actual past spending.
            </p>
            <Link href="/destinations" className="inline-block">
              <Button variant="outline" size="md">
                Explore the Collection
                <ArrowUpRight className="h-4 w-4" />
              </Button>
            </Link>
          </div>

          <div className="lg:col-span-7 grid grid-cols-12 gap-3.5">
            <div className="col-span-6 h-64 sm:h-72 rounded-2xl overflow-hidden border border-[#E6DDCF] group">
              <EditorialImage
                src={getDestinationImage("Udaipur")}
                alt="Udaipur lakefront palace architecture"
                className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
              />
            </div>
            <div className="col-span-3 h-64 sm:h-72 rounded-2xl overflow-hidden border border-[#E6DDCF] group">
              <EditorialImage
                src={getDestinationImage("Munnar")}
                alt="Munnar emerald highland tea ridges"
                className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
              />
            </div>
            <div className="col-span-3 h-64 sm:h-72 rounded-2xl overflow-hidden border border-[#E6DDCF] group">
              <EditorialImage
                src={getDestinationImage("Jaipur")}
                alt="Jaipur sandstone heritage facade"
                className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
              />
            </div>
          </div>
        </div>
      </section>

      {/* 50/50 About & Architecture Split */}
      <section className="max-w-7xl mx-auto px-5 sm:px-8 py-14">
        <div className="grid lg:grid-cols-12 rounded-3xl overflow-hidden border border-[#E6DDCF] bg-[#F1EBDD]">
          <div className="lg:col-span-6 h-72 sm:h-[420px] relative">
            <EditorialImage
              src={EDITORIAL_IMAGERY.boutiqueCourtyard}
              alt="Serene sunlit boutique courtyard retreat"
              className="h-full w-full object-cover"
            />
          </div>
          <div className="lg:col-span-6 p-8 sm:p-12 lg:p-14 flex flex-col justify-between space-y-8">
            <div className="space-y-4">
              <SectionLabel>Travel Philosophy</SectionLabel>
              <h2 className="font-editorial text-3xl sm:text-4xl text-[#30251F] leading-[1.15]">
                We&apos;re Committed to Turning Your Travel Vision into Reality
              </h2>
              <p className="text-sm text-[#75675A] leading-relaxed">
                Ordinary AI tools stop at pretty bullet points. TripMind orchestrates 11 specialized
                agents — validating transit transfers, calibrating local cab budgets from Hindsight
                recall, resolving group compromises, and adapting instantly when trains delay.
              </p>
            </div>

            <div className="grid grid-cols-3 gap-6 pt-6 border-t border-[#D5C5AA]/80">
              <div>
                <p className="type-metric text-3xl text-[#30251F]">11</p>
                <p className="text-xs text-[#75675A] mt-1">Modular Agents</p>
              </div>
              <div>
                <p className="type-metric text-3xl text-[#30251F]">100%</p>
                <p className="text-xs text-[#75675A] mt-1">Deterministic Math</p>
              </div>
              <div>
                <p className="type-metric text-3xl text-[#30251F]">3×</p>
                <p className="text-xs text-[#75675A] mt-1">Curated Plan Tiers</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Circular Category Selector + Staggered Destination Gallery */}
      <section className="max-w-7xl mx-auto px-5 sm:px-8 py-16 space-y-12">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-6">
          <div>
            <SectionLabel>Our Collection</SectionLabel>
            <h2 className="font-editorial text-3xl sm:text-5xl text-[#30251F] mt-2">
              Curated Regions That Define the Art of Travel
            </h2>
          </div>

          <div className="flex items-center gap-4 overflow-x-auto pb-2">
            {STYLE_FILTERS.map((f) => {
              const active = activeFilter === f.value;
              return (
                <button
                  key={f.value}
                  onClick={() => setActiveFilter(f.value)}
                  className="flex flex-col items-center gap-2 shrink-0 group cursor-pointer"
                >
                  <div
                    className={`h-14 w-14 rounded-full overflow-hidden border-2 transition-all p-0.5 ${
                      active
                        ? "border-[#30251F] scale-105"
                        : "border-[#E6DDCF] opacity-80 group-hover:opacity-100"
                    }`}
                  >
                    <EditorialImage
                      src={f.img}
                      alt={f.label}
                      className="h-full w-full object-cover rounded-full"
                    />
                  </div>
                  <span
                    className={`text-xs ${
                      active ? "font-medium text-[#30251F]" : "text-[#75675A]"
                    }`}
                  >
                    {f.label}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {filteredDestinations.slice(0, 4).map((dest, idx) => (
            <Link
              key={dest.id}
              href={`/destinations?highlight=${encodeURIComponent(dest.name)}`}
              className={`group block rounded-2xl overflow-hidden border border-[#E6DDCF] bg-[#FFFCF5] transition-all duration-300 hover:shadow-[0_14px_36px_rgba(48,37,31,0.08)] ${
                idx % 2 === 1 ? "lg:translate-y-5" : ""
              }`}
            >
              <div className="h-56 overflow-hidden relative">
                <EditorialImage
                  src={getDestinationImage(dest.name, dest.image_url)}
                  alt={`${dest.name}, ${dest.state}`}
                  className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
                />
                <span className="absolute bottom-3 left-3 rounded-full bg-[#FFFCF5]/92 px-3 py-1 text-[11px] font-medium text-[#30251F]">
                  ~{formatINR(dest.avg_daily_budget_inr)} / day
                </span>
              </div>
              <div className="p-5">
                <p className="text-[11px] uppercase tracking-[0.14em] text-[#A77B55]">
                  {dest.state}
                </p>
                <h3 className="font-editorial text-xl text-[#30251F] mt-1">{dest.name}</h3>
                <p className="text-xs text-[#75675A] mt-1.5 line-clamp-2 leading-relaxed">
                  {dest.tagline}
                </p>
              </div>
            </Link>
          ))}
        </div>
      </section>

      {/* Editorial Statement with Inline Thumbs + Hindsight Proof */}
      <section className="max-w-7xl mx-auto px-5 sm:px-8 py-16 border-t border-[#E6DDCF]">
        <div className="grid lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6 space-y-6">
            <SectionLabel>Hindsight Digital Twin</SectionLabel>
            <h2 className="font-editorial text-3xl sm:text-5xl text-[#30251F] leading-[1.15]">
              A journey can change the{" "}
              <span className="inline-flex align-middle mx-1 h-9 w-16 rounded-full overflow-hidden border border-[#E6DDCF]">
                <EditorialImage
                  src={getDestinationImage("Ooty")}
                  alt="Ooty hills"
                  className="h-full w-full object-cover"
                />
              </span>{" "}
              way you experience the world.
            </h2>
            <p className="text-sm text-[#75675A] leading-relaxed max-w-lg">
              TripMind retains what actually worked — whether a 2-transfer train fatigued you, or
              a boutique stay 0.7 km from Botanical Gardens eliminated daily cab friction.
            </p>
            <div className="flex flex-wrap gap-3">
              <Link href="/intelligence">
                <Button variant="primary" size="md">
                  <Brain className="h-4 w-4" />
                  Explore Travel Twin
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              <Link href="/auth">
                <Button variant="outline" size="md">
                  Sign In / Create Account
                </Button>
              </Link>
            </div>
          </div>

          <div className="lg:col-span-6 grid sm:grid-cols-2 gap-4">
            <div className="rounded-2xl border border-[#E6DDCF] bg-[#FFFCF5] p-6 space-y-3">
              <span className="inline-block text-[10px] uppercase tracking-[0.16em] text-[#75675A] bg-[#F1EBDD] px-2.5 py-1 rounded-full">
                Trip #1 · Without Memory
              </span>
              <h3 className="font-editorial text-xl text-[#30251F]">Generic Baseline</h3>
              <p className="text-xs text-[#75675A] leading-relaxed">
                2-transfer rail itinerary, peripheral hotel requiring frequent hill cabs, and
                underestimated local transportation buffer.
              </p>
            </div>

            <div className="rounded-2xl border border-[#D6DAC9] bg-[#EEF0E6]/60 p-6 space-y-3">
              <span className="inline-block text-[10px] uppercase tracking-[0.16em] text-[#5B6647] bg-[#FFFCF5] px-2.5 py-1 rounded-full border border-[#D6DAC9]">
                Trip #2 · Hindsight Recalled
              </span>
              <h3 className="font-editorial text-xl text-[#30251F]">Adapted Intelligence</h3>
              <p className="text-xs text-[#30251F]/80 leading-relaxed">
                Single-transfer Kacheguda Express, central stay within 0.7 km of key trails, and
                calibrated +35% local transport reserve.
              </p>
            </div>

            <div className="sm:col-span-2 rounded-2xl border border-[#E6DDCF] bg-[#FFFCF5] p-5 flex items-center justify-between gap-4">
              <div className="flex items-center gap-3">
                <div className="h-10 w-10 rounded-full bg-[#F1EBDD] flex items-center justify-center text-[#A77B55]">
                  <ShieldCheck className="h-5 w-5" />
                </div>
                <div>
                  <p className="text-sm font-medium text-[#30251F]">
                    Deterministic Travel Reality Checker
                  </p>
                  <p className="text-xs text-[#75675A]">
                    Haversine distances, opening hours, pace limits & rail buffer checks
                  </p>
                </div>
              </div>
              <Link href="/reality-checker" className="text-xs font-medium text-[#A77B55] hover:text-[#30251F] shrink-0">
                Inspect →
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Dark Espresso Sanctuary Section & Footer */}
      <section className="bg-[#30251F] text-[#F8F4EA] pt-16 sm:pt-20">
        <div className="max-w-7xl mx-auto px-5 sm:px-8 space-y-12">
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
            <div>
              <p className="text-[11px] uppercase tracking-[0.2em] text-[#D8B491]">
                Curated Departure
              </p>
              <h2 className="font-editorial text-4xl sm:text-5xl text-[#FFFCF5] mt-2">
                Design Your Perfect Journey
              </h2>
            </div>
            <p className="text-xs sm:text-sm text-[#D7CBBF] max-w-sm leading-relaxed">
              Launch a personalized itinerary with multi-tier comparisons, group compromise tools,
              and real-time disruption rescue.
            </p>
          </div>

          <div className="relative rounded-3xl overflow-hidden border border-[#FFFCF5]/10">
            <div className="h-[380px] sm:h-[440px]">
              <EditorialImage
                src={EDITORIAL_IMAGERY.stoneSanctuary}
                alt="Warm architectural sanctuary retreat"
                className="h-full w-full object-cover"
              />
              <div className="absolute inset-0 bg-[#241B16]/35" />
            </div>

            <form
              onSubmit={handleSanctuaryLaunch}
              className="relative sm:absolute sm:left-8 sm:bottom-8 sm:w-[360px] bg-[#FFFCF5] text-[#30251F] rounded-2xl p-6 shadow-2xl space-y-4"
            >
              <div>
                <h3 className="font-editorial text-xl text-[#30251F]">Plan Your Escape</h3>
                <p className="text-xs text-[#75675A] mt-0.5">
                  Configure your next route in seconds
                </p>
              </div>
              <div className="space-y-3 text-xs">
                <div>
                  <label className="block text-[#75675A] mb-1">Destination</label>
                  <select
                    value={quickDest}
                    onChange={(e) => setQuickDest(e.target.value)}
                    className="w-full rounded-xl border border-[#E6DDCF] bg-[#F8F4EA] px-3 py-2 text-sm text-[#30251F]"
                  >
                    <option value="">Select destination...</option>
                    {["Ooty", "Udaipur", "Jaipur", "Munnar", "Goa", "Manali", "Hampi", "Pondicherry"].map(
                      (d) => (
                        <option key={d} value={d}>
                          {d}
                        </option>
                      )
                    )}
                  </select>
                </div>
                <div className="grid grid-cols-2 gap-2.5">
                  <div>
                    <label className="block text-[#75675A] mb-1">Duration</label>
                    <select
                      value={quickDays}
                      onChange={(e) => setQuickDays(Number(e.target.value))}
                      className="w-full rounded-xl border border-[#E6DDCF] bg-[#F8F4EA] px-3 py-2 text-sm text-[#30251F]"
                    >
                      {[3, 4, 5, 6, 7].map((n) => (
                        <option key={n} value={n}>
                          {n} Days
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[#75675A] mb-1">Pace</label>
                    <select
                      value={quickPace}
                      onChange={(e) => setQuickPace(e.target.value)}
                      className="w-full rounded-xl border border-[#E6DDCF] bg-[#F8F4EA] px-3 py-2 text-sm text-[#30251F]"
                    >
                      <option value="relaxed">Relaxed</option>
                      <option value="moderate">Moderate</option>
                      <option value="packed">Packed</option>
                    </select>
                  </div>
                </div>
              </div>
              <button
                type="submit"
                className="w-full py-2.5 rounded-full bg-[#30251F] text-[#F8F4EA] text-sm font-medium hover:bg-[#241B16] transition-colors cursor-pointer"
              >
                Open in AI Planner
              </button>
            </form>
          </div>

          <footer className="pt-8 pb-10 border-t border-[#FFFCF5]/12 space-y-8">
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-8 text-xs text-[#D7CBBF]">
              <div>
                <p className="font-editorial text-lg text-[#FFFCF5] mb-2">tripmind</p>
                <p className="leading-relaxed">
                  Exceptional journeys, grounded by deterministic verification and self-learning memory.
                </p>
              </div>
              <div className="space-y-2">
                <p className="uppercase tracking-[0.16em] text-[10px] text-[#D8B491]">Explore</p>
                <Link href="/destinations?view=intelligence" className="block hover:text-white">Destination Intelligence</Link>
                <Link href="/railways" className="block hover:text-white">Railway Intelligence</Link>
                <Link href="/map" className="block hover:text-white">Interactive Route Atlas</Link>
              </div>
              <div className="space-y-2">
                <p className="uppercase tracking-[0.16em] text-[10px] text-[#D8B491]">Intelligence</p>
                <Link href="/intelligence" className="block hover:text-white">Travel Digital Twin</Link>
                <Link href="/reality-checker" className="block hover:text-white">Reality Checker</Link>
                <Link href="/rescue" className="block hover:text-white">Rescue Centre</Link>
              </div>
              <div className="space-y-2">
                <p className="uppercase tracking-[0.16em] text-[10px] text-[#D8B491]">Workspace</p>
                <Link href="/dashboard" className="block hover:text-white">Personal Journal</Link>
                <Link href="/groups" className="block hover:text-white">Group Travel</Link>
                <Link href="/auth" className="block hover:text-white">Sign In / Register</Link>
              </div>
            </div>

            <div className="pt-4 overflow-hidden">
              <p className="font-editorial text-[64px] sm:text-[110px] lg:text-[148px] leading-[0.88] tracking-[-0.04em] text-[#F1EBDD]/90 select-none text-center">
                tripmind
              </p>
            </div>
          </footer>
        </div>
      </section>
    </div>
  );
}
