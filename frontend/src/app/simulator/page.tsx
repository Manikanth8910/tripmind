"use client";

import React, { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AppShell } from "@/components/AppShell";

function SimulatorRedirect() {
  const router = useRouter();
  const searchParams = useSearchParams();

  useEffect(() => {
    const tripId = searchParams.get("tripId");
    if (tripId) {
      router.replace(`/trips/${encodeURIComponent(tripId)}#what-if`);
    } else {
      router.replace("/planner?tool=what-if");
    }
  }, [router, searchParams]);

  return (
    <div className="p-8 text-sm text-[#75675A]">
      Opening What-If Simulator inside Plan workspace...
    </div>
  );
}

export default function SimulatorLegacyRedirectPage() {
  return (
    <AppShell
      title="What-If Simulator"
      subtitle="What-If Scenario Simulation is now integrated directly into Plan & Itinerary"
      requireAuth
    >
      <Suspense fallback={<div className="p-8 text-sm text-[#75675A]">Opening planner simulator...</div>}>
        <SimulatorRedirect />
      </Suspense>
    </AppShell>
  );
}
