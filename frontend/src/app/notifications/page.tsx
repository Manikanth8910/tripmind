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
import { formatProviderSourceLabel } from "@/lib/utils";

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
  delayed_tickets?: Array<{
    id: number;
    trip_id: number | null;
    carrier_name: string;
    service_number: string;
    booking_ref: string;
    travel_date: string;
    delay_minutes: number;
    booking_status: string;
    delay_reason: string;
    delay_source: string;
    disruption_id: number | null;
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

  const [checkingDelays, setCheckingDelays] = useState(false);

  const loadFeed = () => {
    apiRequest<DashboardFeed>("/api/dashboard")
      .then(setFeed)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load alerts."));
  };

  useEffect(() => {
    loadFeed();

    apiRequest<Record<string, unknown>>("/api/integrations/status", { auth: false })
      .then(setIntegrations)
      .catch(() => {});
  }, []);

  const handleRunDelayCheck = async () => {
    setCheckingDelays(true);
    try {
      await apiRequest("/api/bookings/check-delays", { method: "POST" });
      loadFeed();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not scan ticket delays.");
    } finally {
      setCheckingDelays(false);
    }
  };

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
            <CardHeader className="border-b border-[#E6DDCF] flex flex-wrap items-center justify-between gap-2">
              <div>
                <SectionLabel>Route &amp; Ticket Delay Alerts</SectionLabel>
                <h2 className="font-editorial text-2xl text-[#30251F] mt-1 flex items-center gap-2">
                  <Bell className="h-4 w-4 text-[#A77B55]" />
                  Active Alerts ({(feed?.active_disruptions.length ?? 0) + (feed?.delayed_tickets?.length ?? 0)})
                </h2>
              </div>
              <Button size="sm" variant="outline" onClick={handleRunDelayCheck} disabled={checkingDelays}>
                {checkingDelays ? "Checking Tickets..." : "Check Ticket Delays"}
              </Button>
            </CardHeader>
            <CardContent className="pt-5 space-y-3">
              {(feed?.delayed_tickets || []).map((dt) => (
                <div
                  key={`delayed-ticket-${dt.id}`}
                  className="p-4 rounded-xl bg-[#F8EAE6] border border-[#E5C7C0] flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="rose">
                        {dt.booking_status === "cancelled" ? "CANCELLED" : `+${dt.delay_minutes}M DELAY`}
                      </Badge>
                      {dt.booking_ref && <Badge variant="default">PNR {dt.booking_ref}</Badge>}
                      <span className="text-[11px] text-[#75675A]">{dt.travel_date}</span>
                    </div>
                    <p className="font-medium text-sm text-[#30251F]">
                      {dt.carrier_name} {dt.service_number ? `(#${dt.service_number})` : ""}
                    </p>
                    {dt.delay_reason && <p className="text-[#7A3427]">{dt.delay_reason}</p>}
                  </div>
                  <Link
                    href={dt.disruption_id ? `/rescue?disruptionId=${dt.disruption_id}` : "/rescue"}
                    className="shrink-0"
                  >
                    <Button size="sm" variant="primary">
                      View Recovery
                    </Button>
                  </Link>
                </div>
              ))}
              {!feed ? (
                <p className="text-xs text-[#75675A]">Checking active journeys...</p>
              ) : feed.active_disruptions.length === 0 && (feed.delayed_tickets?.length ?? 0) === 0 ? (
                <div className="p-6 rounded-2xl bg-[#EEF0E6]/70 border border-[#D6DAC9] flex items-center gap-3 text-xs text-[#454E35]">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  No unresolved disruption or ticket delay alerts across your active itineraries.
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
                  No learning updates yet. Plan journeys and record feedback to evolve your Travel Digital Twin.
                </p>
              ) : (
                feed.memory_learning_updates.map((ev) => (
                  <div
                    key={ev.id}
                    className="p-3.5 rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/80 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <Badge variant="espresso">{ev.operation}</Badge>
                      <span className="text-[11px] text-[#75675A]">
                        {formatProviderSourceLabel(ev.source_mode)}
                      </span>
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
