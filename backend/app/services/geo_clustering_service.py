from typing import Any
from app.services.geo_service import haversine_km


class GeoClusteringService:
    """
    Stage 6A — Geographical Clustering & Corridor Sequencing.
    Groups nearby verified attractions into coherent day circuits (~14 km clusters)
    so distant attractions are never combined illogically on the same day.
    """

    def cluster_attractions(
        self,
        ranked_attractions: list[dict[str, Any]],
        center_lat: float,
        center_lon: float,
        max_cluster_radius_km: float = 15.0,
    ) -> dict[str, Any]:
        # Separate food/shopping/non-sightseeing items cleanly; keep physical attractions/experiences
        sightseeing_candidates = [
            a
            for a in ranked_attractions
            if a.get("category") != "food"
        ]

        clusters: list[dict[str, Any]] = []
        unplaced: list[dict[str, Any]] = []

        for attr in sightseeing_candidates:
            lat = attr.get("lat")
            lon = attr.get("lon")
            if lat is None or lon is None:
                unplaced.append(attr)
                continue

            alat, alon = float(lat), float(lon)
            best_cluster = None
            best_dist = 1e9
            for cl in clusters:
                d = haversine_km(cl["centroid_lat"], cl["centroid_lon"], alat, alon)
                if d <= max_cluster_radius_km and d < best_dist:
                    best_dist = d
                    best_cluster = cl

            if best_cluster is not None:
                best_cluster["items"].append(attr)
                n = len(best_cluster["items"])
                best_cluster["centroid_lat"] = round(
                    sum(float(x["lat"]) for x in best_cluster["items"]) / n, 6
                )
                best_cluster["centroid_lon"] = round(
                    sum(float(x["lon"]) for x in best_cluster["items"]) / n, 6
                )
                best_cluster["avg_distance_from_center_km"] = round(
                    sum(float(x.get("distance_from_center_km") or 0.0) for x in best_cluster["items"]) / n,
                    1,
                )
            else:
                d_center = haversine_km(center_lat, center_lon, alat, alon)
                zone_label = (
                    "Central Circuit"
                    if d_center <= 12.0
                    else ("Regional Corridor" if d_center <= 35.0 else "Day-Trip Excursion")
                )
                clusters.append(
                    {
                        "cluster_id": len(clusters) + 1,
                        "label": f"{zone_label} · {attr['name']}",
                        "zone_type": zone_label.lower().replace(" ", "_").replace("-", "_"),
                        "centroid_lat": alat,
                        "centroid_lon": alon,
                        "avg_distance_from_center_km": d_center,
                        "items": [attr],
                    }
                )

        # Attach coordinate-less regional items at the END after verified-coord landmarks
        if unplaced:
            central = min(
                clusters,
                key=lambda c: c["avg_distance_from_center_km"],
                default=None,
            )
            if central is not None:
                central["items"].extend(unplaced)
            else:
                clusters.append(
                    {
                        "cluster_id": 1,
                        "label": "Central Circuit",
                        "zone_type": "central_circuit",
                        "centroid_lat": center_lat,
                        "centroid_lon": center_lon,
                        "avg_distance_from_center_km": 2.0,
                        "items": unplaced,
                    }
                )

        # Order stops inside each cluster by importance & compact routing, prioritizing geolocated flagship places
        for cl in clusters:
            cl["items"] = self._order_cluster_stops(cl["items"], center_lat, center_lon)
            cl["top_score"] = max((x.get("composite_rank_score", 0) for x in cl["items"]), default=0)
            cl["must_visit_count"] = sum(1 for x in cl["items"] if x.get("importance_tier") == "must_visit")
            top_names = [x["name"] for x in cl["items"][:2]]
            prefix = "Local Circuit" if cl["avg_distance_from_center_km"] <= 14 else "Corridor Circuit"
            cl["label"] = f"{prefix}: {' & '.join(top_names)}"

        # Prioritize flagship clusters with must-visit density and reasonable corridor distance
        clusters.sort(
            key=lambda c: (
                c["top_score"]
                + c.get("must_visit_count", 0) * 6.0
                - max(0.0, (c["avg_distance_from_center_km"] - 42.0) * 0.7)
            ),
            reverse=True,
        )

        return {
            "clusters": clusters,
            "cluster_count": len(clusters),
        }

    @staticmethod
    def _order_cluster_stops(
        items: list[dict[str, Any]],
        start_lat: float,
        start_lon: float,
    ) -> list[dict[str, Any]]:
        remaining = list(items)
        ordered: list[dict[str, Any]] = []
        curr_lat, curr_lon = start_lat, start_lon
        while remaining:
            best_idx = min(
                range(len(remaining)),
                key=lambda i: (
                    (
                        haversine_km(
                            curr_lat,
                            curr_lon,
                            float(remaining[i]["lat"]),
                            float(remaining[i]["lon"]),
                        )
                        if remaining[i].get("lat") is not None and remaining[i].get("lon") is not None
                        else 38.0
                    )
                    - float(remaining[i].get("composite_rank_score", 60.0)) * 0.14
                    - (5.0 if remaining[i].get("importance_tier") == "must_visit" else 0.0)
                ),
            )
            chosen = remaining.pop(best_idx)
            ordered.append(chosen)
            if chosen.get("lat") is not None and chosen.get("lon") is not None:
                curr_lat = float(chosen["lat"])
                curr_lon = float(chosen["lon"])
        return ordered


geo_clustering_service = GeoClusteringService()
