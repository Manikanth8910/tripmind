"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, Bell, Brain, CheckCircle2, Server } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  SectionLabel,
  StatusNotice,
} from "@/components/ui/primitives";
import { apiRequest } from "@/lib/api";

interface DashboardFeed {
  active_disruptions: Array<{
    id: number;
    trip_id: number;
    title: string;
    disruption_type: string;
    severity: string;
    status: string;
    is_simulated: boolean;
  }>;
  memory_learning_updates: Array<{
    id: number;
    operation: string;
    query_or_summary: string;
    result_summary: string;
    source_mode: string;
    created_at: string;
  }>;
}

export default function NotificationsPage() {
  const [feed, setFeed] = useState<DashboardFeed | null>(null);
  const [integrations, setIntegrations] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<DashboardFeed>("/api/dashboard")
      .then(setFeed)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load alerts."));

    apiRequest<Record<string, unknown>>("/api/integrations/status", { auth: false })
      .then(setIntegrations)
      .catch(() => {});
  }, []);

  return (
    <AppShell
      title="Notifications & Intelligence Feed"
      subtitle="Active disruption alerts, Hindsight learning events & adapter provenance"
      requireAuth
    >
      <div className="space-y-6">
        {error && <StatusNotice type="error" message={error} />}

        <div className="grid lg:grid-cols-12 gap-6 items-start">
          {/* Active Disruption Alerts */}
          <Card className="lg:col-span-6">
            <CardHeader className="border-b border-[#E6DDCF]">
              <SectionLabel>Route & Disruption Alerts</SectionLabel>
              <h2 className="font-editorial text-2xl text-[#30251F] mt-1 flex items-center gap-2">
                <Bell className="h-4 w-4 text-[#A77B55]" />
                Active Alerts ({feed?.active_disruptions.length ?? 0})
              </h2>
            </CardHeader>
            <CardContent className="pt-5 space-y-3">
              {!feed ? (
                <p className="text-xs text-[#75675A]">Checking active journeys...</p>
              ) : feed.active_disruptions.length === 0 ? (
                <div className="p-6 rounded-2xl bg-[#EEF0E6]/70 border border-[#D6DAC9] flex items-center gap-3 text-xs text-[#454E35]">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  No unresolved disruption alerts across your active itineraries.
                </div>
              ) : (
                feed.active_disruptions.map((d) => (
                  <div
                    key={d.id}
                    className="p-4 rounded-xl bg-[#F7EFE4] border border-[#E6D3BC] flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <AlertTriangle className="h-3.5 w-3.5 text-[#9B6A3A]" />
                        <Badge variant="amber">{d.severity.toUpperCase()}</Badge>
                        <Badge variant="default">
                          {d.is_simulated ? "Simulated" : "Live"}
                        </Badge>
                      </div>
                      <p className="font-medium text-sm text-[#30251F]">{d.title}</p>
                    </div>
                    <Link href={`/rescue?disruptionId=${d.id}`} className="shrink-0">
                      <Button size="sm" variant="primary">
                        Review Recovery
                      </Button>
                    </Link>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          {/* Hindsight Learning Feed */}
          <Card className="lg:col-span-6">
            <CardHeader className="border-b border-[#E6DDCF]">
              <SectionLabel>Hindsight Operations</SectionLabel>
              <h2 className="font-editorial text-2xl text-[#30251F] mt-1 flex items-center gap-2">
                <Brain className="h-4 w-4 text-[#A77B55]" />
                Recent Learning Updates
              </h2>
            </CardHeader>
            <CardContent className="pt-5 space-y-3">
              {!feed || feed.memory_learning_updates.length === 0 ? (
                <p className="text-xs text-[#75675A]">
                  No learning updates yet. Visit Travel Digital Twin to run the Before/After demo.
                </p>
              ) : (
                feed.memory_learning_updates.map((ev) => (
                  <div
                    key={ev.id}
                    className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <Badge variant="espresso">{ev.operation}</Badge>
                      <span className="text-[11px] text-[#75675A]">{ev.source_mode}</span>
                    </div>
                    <p className="font-medium text-[#30251F]">{ev.result_summary}</p>
                  </div>
                ))
              )}
              <div className="pt-1">
                <Link
                  href="/intelligence?view=memory"
                  className="text-xs font-medium text-[#A77B55] hover:text-[#30251F]"
                >
                  Open Hindsight Memory Workbench →
                </Link>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Integration Adapter Status */}
        {integrations && (
          <Card>
            <CardHeader className="border-b border-[#D5C5AA]/75">
              <SectionLabel>System Provenance</SectionLabel>
              <h3 className="type-card-heading text-[#30251F] mt-1 flex items-center gap-2">
                <Server className="h-4 w-4 text-[#A77B55]" />
                Live vs Fallback Adapter Status
              </h3>
            </CardHeader>
            <CardContent className="pt-5 grid sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
              <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex justify-between items-center">
                <span className="text-[#75675A]">LLM Provider</span>
                <Badge variant="olive">{String(integrations.llm_mode)}</Badge>
              </div>
              <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex justify-between items-center">
                <span className="text-[#75675A]">Hindsight</span>
                <Badge variant="olive">{String(integrations.hindsight_mode)}</Badge>
              </div>
              <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex justify-between items-center">
                <span className="text-[#75675A]">Railways</span>
                <Badge variant="amber">{String(integrations.railway_mode)}</Badge>
              </div>
              <div className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 flex justify-between items-center">
                <span className="text-[#75675A]">Weather</span>
                <Badge variant="default">{String(integrations.weather_mode)}</Badge>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
