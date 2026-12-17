"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import "leaflet/dist/leaflet.css";
import type L from "leaflet";
import {
  MapPin,
  Navigation,
  Train,
  Plane,
  Hotel,
  Utensils,
  Sparkles,
  ArrowUpRight,
  LocateFixed,
  WifiOff,
} from "lucide-react";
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

export interface MultiRouteSegment {
  leg_index: number;
  from_name: string;
  to_name: string;
  from_lat: number;
  from_lon: number;
  to_lat: number;
  to_lon: number;
  distance_km: number;
  estimated_hours: number;
  mode_label?: string;
  is_return_leg?: boolean;
  is_estimate?: boolean;
}

export interface MultiStopMarker {
  id: string;
  stopNumber: number;
  destination: string;
  days?: number;
  lat: number;
  lon: number;
  highlights?: string[];
}

const DAY_COLORS = ["#5B6647", "#A77B55", "#8F4133", "#3C5366", "#6D546B"];

function pinPalette(category: string, day?: number): { bg: string; tag: string } {
  const c = category.toLowerCase();
  if (c === "hotel" || c === "stay" || c === "checkin") {
    return { bg: "#30251F", tag: "Stay" };
  }
  if (c === "train" || c === "flight" || c === "transit" || c === "gateway" || c === "station") {
    return { bg: "#3C5366", tag: "Transit" };
  }
  if (c === "food" || c === "restaurant") {
    return { bg: "#C07A3E", tag: "Dining" };
  }
  const idx = day && day > 0 ? (day - 1) % DAY_COLORS.length : 0;
  return { bg: DAY_COLORS[idx], tag: day ? `Day ${day}` : "Stop" };
}

function escapeHtml(text: string): string {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function categoryIcon(cat: string) {
  const c = cat.toLowerCase();
  if (c === "hotel" || c === "checkin" || c === "stay") return <Hotel className="h-3.5 w-3.5" />;
  if (c === "train" || c === "transit" || c === "gateway" || c === "station") {
    return <Train className="h-3.5 w-3.5" />;
  }
  if (c === "flight") return <Plane className="h-3.5 w-3.5" />;
  if (c === "food" || c === "restaurant") return <Utensils className="h-3.5 w-3.5" />;
  return <Sparkles className="h-3.5 w-3.5" />;
}

export function TravelMapCanvas({
  pins,
  originLabel,
  destinationLabel,
  mapProviderNote,
  routeSegments,
  stopMarkers,
}: {
  pins: MapPinPoint[];
  originLabel?: string;
  destinationLabel?: string;
  mapProviderNote?: string;
  routeSegments?: MultiRouteSegment[];
  stopMarkers?: MultiStopMarker[];
}) {
  const [selectedId, setSelectedId] = useState<string | null>(pins[0]?.id ?? null);
  const [tileOffline, setTileOffline] = useState(false);

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);
  const boundsRef = useRef<L.LatLngBounds | null>(null);
  const markerMapRef = useRef<Record<string, L.Marker>>({});

  const validPins = useMemo(
    () =>
      pins.filter(
        (p) => Number.isFinite(p.lat) && Number.isFinite(p.lon) && !(p.lat === 0 && p.lon === 0)
      ),
    [pins]
  );

  const validPinsRef = useRef<MapPinPoint[]>(validPins);
  validPinsRef.current = validPins;

  const pinsSignature = useMemo(
    () =>
      validPins
        .map((p) => `${p.id}:${p.lat.toFixed(5)},${p.lon.toFixed(5)}:${p.day ?? ""}:${p.label}`)
        .join("|") +
      "||" +
      (routeSegments || [])
        .map((s) => `${s.leg_index}:${s.from_name}->${s.to_name}:${s.distance_km}:${s.is_return_leg ? "R" : "F"}`)
        .join("|") +
      "||" +
      (stopMarkers || []).map((m) => `${m.stopNumber}:${m.destination}:${m.lat.toFixed(3)}`).join("|"),
    [validPins, routeSegments, stopMarkers]
  );

  const routeSegmentsRef = useRef<MultiRouteSegment[] | undefined>(routeSegments);
  routeSegmentsRef.current = routeSegments;
  const stopMarkersRef = useRef<MultiStopMarker[] | undefined>(stopMarkers);
  stopMarkersRef.current = stopMarkers;

  useEffect(() => {
    if (validPins.length > 0 && (!selectedId || !validPins.some((p) => p.id === selectedId))) {
      setSelectedId(validPins[0].id);
    }
  }, [validPins, selectedId]);

  useEffect(() => {
    let cancelled = false;

    const initMap = async () => {
      if (!mapContainerRef.current) return;
      const leaflet = (await import("leaflet")).default;
      if (cancelled || !mapContainerRef.current) return;

      const currentPins = validPinsRef.current;
      const container = mapContainerRef.current as HTMLDivElement & { _leaflet_id?: number };
      if (mapInstanceRef.current) {
        try {
          mapInstanceRef.current.stop();
          mapInstanceRef.current.off();
          mapInstanceRef.current.remove();
        } catch {
          // Ignore teardown errors on fast unmount
        }
        mapInstanceRef.current = null;
      }
      if (container._leaflet_id) {
        delete container._leaflet_id;
      }
      markerMapRef.current = {};

      const centerLat = currentPins.length
        ? currentPins.reduce((s, p) => s + p.lat, 0) / currentPins.length
        : 11.4102;
      const centerLon = currentPins.length
        ? currentPins.reduce((s, p) => s + p.lon, 0) / currentPins.length
        : 76.695;

      const map = leaflet.map(container, {
        zoomControl: true,
        scrollWheelZoom: false,
        attributionControl: true,
        zoomAnimation: false,
        fadeAnimation: false,
        markerZoomAnimation: false,
      }).setView([centerLat, centerLon], 13, { animate: false });
      mapInstanceRef.current = map;

      const tileLayer = leaflet.tileLayer(
        "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        {
          attribution:
            '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
          maxZoom: 19,
        }
      );

      let errCount = 0;
      tileLayer.on("tileerror", () => {
        errCount += 1;
        if (!cancelled && errCount >= 6) {
          setTileOffline(true);
        }
      });
      tileLayer.on("tileload", () => {
        if (!cancelled) setTileOffline(false);
      });
      tileLayer.addTo(map);

      // Group geolocated non-transit itinerary stops by day to render route polylines
      const byDay: Record<number, MapPinPoint[]> = {};
      for (const p of currentPins) {
        if (typeof p.day === "number" && p.day > 0) {
          if (!byDay[p.day]) byDay[p.day] = [];
          byDay[p.day].push(p);
        }
      }

      const stayPin = currentPins.find((p) => {
        const c = p.category.toLowerCase();
        return c === "hotel" || c === "stay" || c === "checkin";
      });

      Object.entries(byDay).forEach(([dayStr, dayPins]) => {
        const dayNum = Number(dayStr);
        const color = DAY_COLORS[(dayNum - 1) % DAY_COLORS.length];
        const coords: [number, number][] = [];
        if (stayPin && !dayPins.some((d) => d.id === stayPin.id)) {
          coords.push([stayPin.lat, stayPin.lon]);
        }
        dayPins.forEach((p) => coords.push([p.lat, p.lon]));
        if (coords.length >= 2) {
          leaflet
            .polyline(coords, {
              color,
              weight: 3,
              opacity: 0.72,
              dashArray: "7 6",
            })
            .addTo(map);
        }
      });

      const latLngs: [number, number][] = [];

      // Plot Multi-Destination Circuit Segments & Numbered Stop Pins when present
      const curSegs = routeSegmentsRef.current || [];
      const curStops = stopMarkersRef.current || [];

      if (curSegs.length > 0) {
        curSegs.forEach((seg) => {
          if (
            Number.isFinite(seg.from_lat) &&
            Number.isFinite(seg.from_lon) &&
            Number.isFinite(seg.to_lat) &&
            Number.isFinite(seg.to_lon)
          ) {
            const line = leaflet
              .polyline(
                [
                  [seg.from_lat, seg.from_lon],
                  [seg.to_lat, seg.to_lon],
                ],
                {
                  color: seg.is_return_leg ? "#A77B55" : "#30251F",
                  weight: seg.is_return_leg ? 2.6 : 3.5,
                  opacity: seg.is_return_leg ? 0.75 : 0.9,
                  dashArray: seg.is_return_leg ? "8 6" : undefined,
                }
              )
              .addTo(map);
            line.bindTooltip(
              `${escapeHtml(seg.from_name)} → ${escapeHtml(seg.to_name)}: ~${seg.distance_km} km · ~${seg.estimated_hours}h (est.)`,
              { sticky: true }
            );
            latLngs.push([seg.from_lat, seg.from_lon], [seg.to_lat, seg.to_lon]);
          }
        });

        // Origin marker on circuit route
        const firstSeg = curSegs[0];
        if (firstSeg && Number.isFinite(firstSeg.from_lat) && Number.isFinite(firstSeg.from_lon)) {
          const origIcon = leaflet.divIcon({
            className: "tripmind-leaflet-pin",
            html: `<div style="width:30px;height:30px;border-radius:9999px;background:#777A60;color:#FFFCF5;border:2px solid #FFFCF5;box-shadow:0 3px 10px rgba(48,37,31,0.3);display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;font-family:system-ui,sans-serif;">Start</div>`,
            iconSize: [30, 30],
            iconAnchor: [15, 15],
            popupAnchor: [0, -15],
          });
          leaflet
            .marker([firstSeg.from_lat, firstSeg.from_lon], { icon: origIcon })
            .addTo(map)
            .bindPopup(
              `<div style="font-family:system-ui,sans-serif;color:#30251F;"><strong>Starting Point: ${escapeHtml(firstSeg.from_name)}</strong></div>`
            );
        }
      }

      if (curStops.length > 0) {
        curStops.forEach((st) => {
          if (!Number.isFinite(st.lat) || !Number.isFinite(st.lon)) return;
          const stopIcon = leaflet.divIcon({
            className: "tripmind-leaflet-pin",
            html: `<div style="width:32px;height:32px;border-radius:9999px;background:#30251F;color:#FFFCF5;border:2.5px solid #A77B55;box-shadow:0 4px 12px rgba(48,37,31,0.36);display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;font-family:system-ui,sans-serif;">${st.stopNumber}</div>`,
            iconSize: [32, 32],
            iconAnchor: [16, 16],
            popupAnchor: [0, -16],
          });
          const hlText = (st.highlights || []).slice(0, 3).map(escapeHtml).join(" · ");
          const mk = leaflet.marker([st.lat, st.lon], { icon: stopIcon }).addTo(map);
          mk.bindPopup(
            `<div style="min-width:190px;font-family:system-ui,sans-serif;color:#30251F;">
              <div style="font-size:10px;text-transform:uppercase;letter-spacing:0.12em;color:#A77B55;font-weight:700;">Stop ${st.stopNumber}${st.days ? ` · ${st.days}D` : ""}</div>
              <div style="font-size:14px;font-weight:700;margin:2px 0 4px;">${escapeHtml(st.destination)}</div>
              ${hlText ? `<div style="font-size:11px;color:#5D534A;line-height:1.35;">${hlText}</div>` : ""}
            </div>`
          );
          latLngs.push([st.lat, st.lon]);
        });
      }

      currentPins.forEach((p, idx) => {
        const pal = pinPalette(p.category, p.day);
        const catLow = p.category.toLowerCase();
        const badgeText =
          catLow === "hotel" || catLow === "stay" || catLow === "checkin"
            ? "H"
            : catLow === "train" || catLow === "flight" || catLow === "gateway" || catLow === "station"
            ? "T"
            : catLow === "food" || catLow === "restaurant"
            ? "F"
            : String(idx + 1);

        const icon = leaflet.divIcon({
          className: "tripmind-leaflet-pin",
          html: `<div style="width:28px;height:28px;border-radius:9999px;background:${pal.bg};color:#FFFCF5;border:2px solid #FFFCF5;box-shadow:0 3px 10px rgba(48,37,31,0.28);display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;font-family:system-ui,sans-serif;">${escapeHtml(
            badgeText
          )}</div>`,
          iconSize: [28, 28],
          iconAnchor: [14, 14],
          popupAnchor: [0, -14],
        });

        const gmapsUrl = `https://www.google.com/maps/search/?api=1&query=${p.lat},${p.lon}`;
        const popupHtml = `
          <div style="min-width:190px;max-width:250px;font-family:system-ui,sans-serif;color:#30251F;">
            <div style="font-size:10px;text-transform:uppercase;letter-spacing:0.12em;color:#8D613A;font-weight:600;margin-bottom:2px;">
              ${escapeHtml(pal.tag)}${p.time ? ` &middot; ${escapeHtml(p.time)}` : ""}
            </div>
            <div style="font-size:13px;font-weight:700;line-height:1.25;margin-bottom:4px;">
              ${escapeHtml(p.label)}
            </div>
            ${
              p.notes
                ? `<div style="font-size:11px;color:#5D534A;line-height:1.35;margin-bottom:6px;">${escapeHtml(
                    p.notes.slice(0, 120)
                  )}</div>`
                : ""
            }
            <a href="${gmapsUrl}" target="_blank" rel="noreferrer" style="font-size:11px;color:#A77B55;font-weight:600;text-decoration:underline;">
              Open in Google Maps &nearr;
            </a>
          </div>
        `;

        const marker = leaflet.marker([p.lat, p.lon], { icon }).addTo(map);
        marker.bindPopup(popupHtml);
        marker.on("click", () => {
          setSelectedId(p.id);
        });

        markerMapRef.current[p.id] = marker;
        latLngs.push([p.lat, p.lon]);
      });

      if (latLngs.length > 1) {
        const bounds = leaflet.latLngBounds(latLngs);
        boundsRef.current = bounds;
        map.fitBounds(bounds, { padding: [38, 38], maxZoom: 14, animate: false });
      } else if (latLngs.length === 1) {
        boundsRef.current = null;
        map.setView(latLngs[0], 14, { animate: false });
      }
    };

    initMap();

    return () => {
      cancelled = true;
      if (mapInstanceRef.current) {
        try {
          mapInstanceRef.current.stop();
          mapInstanceRef.current.off();
          mapInstanceRef.current.remove();
        } catch {
          // Ignore teardown errors on unmount
        }
        mapInstanceRef.current = null;
      }
      markerMapRef.current = {};
    };
  }, [pinsSignature]);

  const activePin = validPins.find((p) => p.id === selectedId) || validPins[0] || null;

  const focusPin = (pin: MapPinPoint) => {
    setSelectedId(pin.id);
    const map = mapInstanceRef.current;
    const marker = markerMapRef.current[pin.id];
    if (map && marker) {
      map.setView([pin.lat, pin.lon], Math.max(map.getZoom(), 14), { animate: false });
      marker.openPopup();
    }
  };

  const handleFitBounds = () => {
    const map = mapInstanceRef.current;
    if (!map) return;
    if (boundsRef.current) {
      map.fitBounds(boundsRef.current, { padding: [38, 38], maxZoom: 14, animate: false });
    } else if (validPins[0]) {
      map.setView([validPins[0].lat, validPins[0].lon], 14, { animate: false });
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#75675A]">
        <div className="flex items-center gap-2">
          <Navigation className="h-3.5 w-3.5 text-[#A77B55]" />
          <span className="font-medium text-[#30251F]">
            {originLabel && destinationLabel
              ? `${originLabel} → ${destinationLabel}`
              : "Destination Spatial Map"}
          </span>
          <span className="text-[#918273]">·</span>
          <span>{validPins.length} geolocated stops</span>
        </div>
        <div className="flex items-center gap-2">
          {tileOffline && (
            <Badge variant="amber" className="text-[10px]">
              <WifiOff className="h-3 w-3 mr-1" /> Map tiles offline (pins active)
            </Badge>
          )}
          <Badge variant="default">
            {mapProviderNote || "Interactive OpenStreetMap"}
          </Badge>
          {validPins.length > 0 && (!routeSegments || routeSegments.length === 0) && (
            <button
              type="button"
              onClick={handleFitBounds}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full border border-[#D5C5AA] bg-[#FFFCF5] text-[#30251F] hover:bg-[#F1EBDD] transition-colors"
            >
              <LocateFixed className="h-3 w-3 text-[#A77B55]" />
              Fit All
            </button>
          )}
          {((routeSegments && routeSegments.length > 0) || (stopMarkers && stopMarkers.length > 0)) && (
            <button
              type="button"
              onClick={handleFitBounds}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full border border-[#D5C5AA] bg-[#FFFCF5] text-[#30251F] hover:bg-[#F1EBDD] transition-colors"
            >
              <LocateFixed className="h-3 w-3 text-[#A77B55]" />
              Fit Route
            </button>
          )}
        </div>
      </div>

      {/* Interactive Leaflet Map Container isolated from fixed modals */}
      <div className="relative isolate rounded-2xl border border-[#D5C5AA] bg-[#F8F4EA] overflow-hidden shadow-xs">
        <div
          ref={mapContainerRef}
          aria-label="Interactive OpenStreetMap Route Canvas"
          className="w-full h-[360px] z-0"
        />

        {validPins.length === 0 && (!routeSegments || routeSegments.length === 0) && (
          <div className="absolute inset-0 z-10 flex flex-col items-center justify-center bg-[#F8F4EA]/90 text-center px-6">
            <MapPin className="h-6 w-6 text-[#A77B55] mb-2" />
            <p className="text-sm font-medium text-[#30251F]">No geolocated pins for this filter</p>
            <p className="text-xs text-[#75675A] mt-1">
              Switch to All Days or add places with coordinates to plot the route polyline.
            </p>
          </div>
        )}

        {/* Compact Legend Overlay */}
        <div className="px-3.5 py-2.5 border-t border-[#E6DDCF] bg-[#FFFCF5] flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#5D534A]">
          <div className="flex flex-wrap items-center gap-3">
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#30251F]" /> Stay (H)
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#3C5366]" /> Rail / Transit (T)
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#5B6647]" /> Day 1 Route
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#A77B55]" /> Day 2 Route
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#8F4133]" /> Day 3+ Route
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[#C07A3E]" /> Food (F)
            </span>
          </div>
          <span className="text-[#75675A]">Click any marker or stop chip to fly &amp; inspect</span>
        </div>
      </div>

      {/* Multi-Destination Route Leg Breakdown Strip */}
      {routeSegments && routeSegments.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {routeSegments.map((seg) => (
            <div
              key={`${seg.leg_index}-${seg.from_name}-${seg.to_name}`}
              className={`px-3 py-1.5 rounded-xl border text-[11px] flex items-center gap-1.5 tabular-nums ${
                seg.is_return_leg
                  ? "bg-[#F1EBDD]/75 border-[#D5C5AA] text-[#75675A]"
                  : "bg-[#FFFCF5] border-[#D5C5AA] text-[#30251F]"
              }`}
            >
              <span className="font-semibold text-[#A77B55]">
                {seg.is_return_leg ? "Return" : `Leg ${seg.leg_index + 1}`}:
              </span>
              <span>
                {seg.from_name} → {seg.to_name}
              </span>
              <span className="text-[#75675A]">
                · ~{seg.distance_km} km · ~{seg.estimated_hours}h est.
              </span>
            </div>
          ))}
        </div>
      )}

      {/* Quick Stop Jump Strip */}
      {validPins.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {validPins.slice(0, 12).map((p, idx) => {
            const isSel = activePin?.id === p.id;
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => focusPin(p)}
                className={`px-2.5 py-1 rounded-full text-[11px] border transition-colors flex items-center gap-1.5 ${
                  isSel
                    ? "bg-[#30251F] text-[#FFFCF5] border-[#30251F]"
                    : "bg-[#FFFCF5] text-[#5D534A] border-[#D5C5AA] hover:border-[#A77B55]"
                }`}
              >
                <span className="font-semibold">{idx + 1}.</span>
                <span className="truncate max-w-[160px]">{p.label}</span>
              </button>
            );
          })}
        </div>
      )}

      {/* Active Pin Detail Bar */}
      {activePin && (
        <div className="p-3.5 rounded-xl bg-[#F8F4EA] border border-[#E6DDCF] flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <div className="p-2 rounded-lg bg-[#EAE0CE] text-[#30251F]">
              {categoryIcon(activePin.category)}
            </div>
            <div>
              <p className="text-sm font-medium text-[#30251F]">
                {activePin.label}
                {activePin.day ? ` · Day ${activePin.day}` : ""}
                {activePin.time ? ` (${activePin.time})` : ""}
              </p>
              <p className="text-xs text-[#75675A]">
                {activePin.notes || "Verified itinerary stop"} · Coordinates{" "}
                {activePin.lat.toFixed(4)}, {activePin.lon.toFixed(4)}
              </p>
            </div>
          </div>

          <a
            href={`https://www.google.com/maps/search/?api=1&query=${activePin.lat},${activePin.lon}`}
            target="_blank"
            rel="noreferrer"
            className="text-xs font-medium text-[#A77B55] hover:underline flex items-center gap-1"
          >
            Open in Google Maps <ArrowUpRight className="h-3.5 w-3.5" />
          </a>
        </div>
      )}
    </div>
  );
}
