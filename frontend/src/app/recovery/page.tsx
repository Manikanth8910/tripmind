"use client";

import React, { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AppShell } from "@/components/AppShell";

function RecoveryRedirect() {
  const router = useRouter();
  const searchParams = useSearchParams();

  useEffect(() => {
    const disruptionId = searchParams.get("disruptionId");
    router.replace(
      disruptionId
        ? `/rescue?disruptionId=${encodeURIComponent(disruptionId)}`
        : "/rescue"
    );
  }, [router, searchParams]);

  return (
    <div className="p-8 text-sm text-[#75675A]">
      Redirecting to Rescue Centre...
    </div>
  );
}

export default function RecoveryLegacyRedirectPage() {
  return (
    <AppShell
      title="Rescue Centre"
      subtitle="Consolidated disruption triage and side-by-side recovery comparison"
      requireAuth
    >
      <Suspense fallback={<div className="p-8 text-sm text-[#75675A]">Opening Rescue Centre...</div>}>
        <RecoveryRedirect />
      </Suspense>
    </AppShell>
  );
}
