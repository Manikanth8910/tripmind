"use client";

import React, { useMemo, useState } from "react";
import { MapPin, Navigation, Train, Plane, Hotel, Utensils, Sparkles, ArrowUpRight } from "lucide-react";
import { Badge } from "@/components/ui/primitives";

export interface MapPinPoint {
  id: string;
  label: string;
  category: string;
  lat: number;
  lon: number;
  day?: number;
  time?: string;
  notes?: string;
}

export function TravelMapCanvas({
  pins,
  originLabel,
  destinationLabel,
  mapProviderNote,
}: {
  pins: MapPinPoint[];
  originLabel?: string;
  destinationLabel?: string;
  mapProviderNote?: string;
}) {
  const [selectedId, setSelectedId] = useState<string | null>(pins[0]?.id ?? null);

  const projected = useMemo(() => {
    const valid = pins.filter(
      (p) => Number.isFinite(p.lat) && Number.isFinite(p.lon)
    );
    if (valid.length === 0) return [];
    const lats = valid.map((p) => p.lat);
    const lons = valid.map((p) => p.lon);
    const minLat = Math.min(...lats);
    const maxLat = Math.max(...lats);
    const minLon = Math.min(...lons);
    const maxLon = Math.max(...lons);
    const spanLat = Math.max(0.02, maxLat - minLat);
    const spanLon = Math.max(0.02, maxLon - minLon);

    return valid.map((p) => {
      const x = 10 + ((p.lon - minLon) / spanLon) * 80;
      const y = 86 - ((p.lat - minLat) / spanLat) * 72;
      return { ...p, x, y };
    });
  }, [pins]);

  const activePin =
    projected.find((p) => p.id === selectedId) || projected[0] || null;

  const pinColor = (cat: string) => {
    const c = cat.toLowerCase();
    if (c === "station" || c === "transit") return "bg-[#30251F] text-[#F8F4EA]";
    if (c === "airport") return "bg-[#4B3D35] text-[#F8F4EA]";
    if (c === "hotel" || c === "checkin") return "bg-[#A77B55] text-[#FFFCF5]";
    if (c === "food") return "bg-[#8F4133] text-[#FFFCF5]";
    return "bg-[#777A60] text-[#FFFCF5]";
  };

  const PinIcon = ({ cat }: { cat: string }) => {
    const c = cat.toLowerCase();
    if (c === "station" || c === "transit") return <Train className="h-3.5 w-3.5" />;
    if (c === "airport") return <Plane className="h-3.5 w-3.5" />;
    if (c === "hotel" || c === "checkin") return <Hotel className="h-3.5 w-3.5" />;
    if (c === "food") return <Utensils className="h-3.5 w-3.5" />;
    return <Sparkles className="h-3.5 w-3.5" />;
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs text-[#75675A]">
          <Navigation className="h-3.5 w-3.5 text-[#A77B55]" />
          <span className="font-medium text-[#30251F]">
            {originLabel ? `${originLabel} → ${destinationLabel}` : destinationLabel || "Itinerary Route Atlas"}
          </span>
        </div>
        <Badge variant="bronze">
          {mapProviderNote || "Interactive Coordinate Route Atlas"}
        </Badge>
      </div>

      <div className="relative h-[400px] w-full rounded-2xl border border-[#D5C5AA] bg-gradient-to-br from-[#F1EBDD] via-[#F8F4EA] to-[#EFE6D4] overflow-hidden">
        {/* Topographic atlas grid */}
        <svg
          className="absolute inset-0 h-full w-full pointer-events-none"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
        >
          <defs>
            <pattern id="atlas-grid" width="10" height="10" patternUnits="userSpaceOnUse">
              <path
                d="M 10 0 L 0 0 0 10"
                fill="none"
                stroke="#D6CBB8"
                strokeWidth="0.22"
                strokeOpacity="0.65"
              />
            </pattern>
          </defs>
          <rect width="100" height="100" fill="url(#atlas-grid)" />

          {/* Connecting route polyline */}
          {projected.length >= 2 && (
            <polyline
              fill="none"
              stroke="#A77B55"
              strokeWidth="0.6"
              strokeDasharray="1.8 1.3"
              points={projected.map((p) => `${p.x},${p.y}`).join(" ")}
            />
          )}
        </svg>

        {projected.length === 0 && (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-[#75675A] text-sm">
            <MapPin className="h-7 w-7 mb-2 opacity-40" />
            No geolocated stops selected yet.
          </div>
        )}

        {projected.map((pin, idx) => (
          <button
            key={pin.id}
            onClick={() => setSelectedId(pin.id)}
            style={{ left: `${pin.x}%`, top: `${pin.y}%` }}
            className={`absolute -translate-x-1/2 -translate-y-1/2 group cursor-pointer transition-transform duration-200 ${
              activePin?.id === pin.id ? "scale-115 z-20" : "hover:scale-110 z-10"
            }`}
            title={pin.label}
          >
            <div
              className={`flex items-center gap-1 rounded-full px-2.5 py-1 shadow-[0_4px_14px_rgba(48,37,31,0.18)] border border-[#FFFCF5] ${pinColor(
                pin.category
              )}`}
            >
              <PinIcon cat={pin.category} />
              <span className="text-[10px] font-semibold">{idx + 1}</span>
            </div>
          </button>
        ))}
      </div>

      {/* Legend + Active Stop Inspector */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 tabular-nums">
        <div className="flex flex-wrap items-center gap-3.5 text-xs text-[#75675A] bg-[#F1EBDD]/75 rounded-xl border border-[#D5C5AA] px-4 py-2.5">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#30251F]" /> Transit
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#A77B55]" /> Stay
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#777A60]" /> Attractions
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#8F4133]" /> Dining
          </span>
        </div>

        {activePin && (
          <div className="bg-[#30251F] text-[#FFFCF5] rounded-xl border border-[#30251F] px-4 py-2.5 flex items-center justify-between gap-3">
            <div className="min-w-0">
              <p className="text-xs font-medium text-[#FFFCF5] truncate">
                {activePin.label}
              </p>
              <p className="text-[11px] text-[#D7CBBF] truncate">
                {activePin.day ? `Day ${activePin.day} · ` : ""}
                {activePin.time ? `${activePin.time} · ` : ""}
                {activePin.lat.toFixed(4)}, {activePin.lon.toFixed(4)}
              </p>
            </div>
            <a
              href={`https://www.openstreetmap.org/?mlat=${activePin.lat}&mlon=${activePin.lon}#map=14/${activePin.lat}/${activePin.lon}`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-xs font-medium text-[#D8B491] hover:text-[#FFFCF5] shrink-0"
            >
              Open OSM <ArrowUpRight className="h-3.5 w-3.5" />
            </a>
          </div>
        )}
      </div>
    </div>
  );
}
