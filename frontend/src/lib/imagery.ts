export const DESTINATION_IMAGES: Record<string, string> = {
  ooty: "https://images.unsplash.com/photo-1589136777351-fdc9c9cab193?auto=format&fit=crop&w=1400&q=80",
  jaipur: "https://images.unsplash.com/photo-1477587458883-47145ed94245?auto=format&fit=crop&w=1400&q=80",
  goa: "https://images.unsplash.com/photo-1512343879784-a960bf40e7f2?auto=format&fit=crop&w=1400&q=80",
  munnar: "https://images.unsplash.com/photo-1491497895121-1334fc14d8c9?auto=format&fit=crop&w=1400&q=80",
  manali: "https://images.unsplash.com/photo-1626621341517-bbf3d9990a23?auto=format&fit=crop&w=1400&q=80",
  hampi: "https://images.unsplash.com/photo-1587474260584-136574528ed5?auto=format&fit=crop&w=1400&q=80",
  udaipur: "https://images.unsplash.com/photo-1571586474585-eb06b013a79d?auto=format&fit=crop&w=1400&q=80",
  pondicherry: "https://images.unsplash.com/photo-1582510003544-4d00b7f74220?auto=format&fit=crop&w=1400&q=80",
  mysore: "https://images.unsplash.com/photo-1659126574791-13313aa424bd?auto=format&fit=crop&w=1400&q=80",
  coorg: "https://images.unsplash.com/photo-1596895111956-bf1cf0599ce5?auto=format&fit=crop&w=1400&q=80",
  varkala: "https://images.unsplash.com/photo-1610817201767-793a9130ce07?auto=format&fit=crop&w=1400&q=80",
  araku: "https://images.unsplash.com/photo-1506744038136-46273834b3fb?auto=format&fit=crop&w=1400&q=80",
  gokarna: "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?auto=format&fit=crop&w=1400&q=80",
  dandeli: "https://images.unsplash.com/photo-1501785888041-af3ef285b470?auto=format&fit=crop&w=1400&q=80",
  murudeshwar: "https://images.unsplash.com/photo-1582510003544-4d00b7f74220?auto=format&fit=crop&w=1400&q=80",
  murdeshwar: "https://images.unsplash.com/photo-1582510003544-4d00b7f74220?auto=format&fit=crop&w=1400&q=80",
  udupi: "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?auto=format&fit=crop&w=1400&q=80",
  chikmagalur: "https://images.unsplash.com/photo-1596895111956-bf1cf0599ce5?auto=format&fit=crop&w=1400&q=80",
};

export const EDITORIAL_IMAGERY = {
  heroCoastalVilla:
    "https://images.unsplash.com/photo-1582719508461-905c673771fd?auto=format&fit=crop&w=1600&q=85",
  boutiqueCourtyard:
    "https://images.unsplash.com/photo-1542314831-068cd1dbfeeb?auto=format&fit=crop&w=1400&q=85",
  stoneSanctuary:
    "https://images.unsplash.com/photo-1566073771259-6a8506099945?auto=format&fit=crop&w=1400&q=85",
  terraceHorizon:
    "https://images.unsplash.com/photo-1571896349842-33c89424de2d?auto=format&fit=crop&w=1400&q=85",
  alpineRidge:
    "https://images.unsplash.com/photo-1501785888041-af3ef285b470?auto=format&fit=crop&w=1400&q=85",
  valleyMist:
    "https://images.unsplash.com/photo-1506744038136-46273834b3fb?auto=format&fit=crop&w=1400&q=85",
};

export function getDestinationImage(
  destinationName?: string | null,
  explicitUrl?: string | null
): string {
  if (explicitUrl && explicitUrl.trim()) {
    return explicitUrl;
  }
  const key = (destinationName || "").trim().toLowerCase();
  for (const [slug, url] of Object.entries(DESTINATION_IMAGES)) {
    if (key.includes(slug)) return url;
  }
  return EDITORIAL_IMAGERY.alpineRidge;
}
