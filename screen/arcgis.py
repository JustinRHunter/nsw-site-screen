"""Small client for the NSW government ArcGIS REST services.

Standard library only. Every request is a POST so long lists of object ids
do not overflow the URL, and each one is retried with a pause because the
public servers drop connections under load.
"""
from __future__ import annotations

import json
import math
import time
import urllib.parse
import urllib.request

UA = "nsw-site-screen/0.1 (research screen; python-urllib)"
EARTH_RADIUS_M = 6371008.8

PLANNING = "https://mapprod3.environment.nsw.gov.au/arcgis/rest/services"
SPATIAL = "https://portal.spatial.nsw.gov.au/server/rest/services"

LAND_ZONING = f"{PLANNING}/Planning/EPI_Primary_Planning_Layers/MapServer/2"
LOTS = f"{SPATIAL}/NSW_Land_Parcel_Property_Theme/FeatureServer/8"


def query(layer_url: str, params: dict, tries: int = 5, timeout: int = 180) -> dict:
    """Run one query against a layer and return the parsed JSON."""
    data = urllib.parse.urlencode({**params, "f": "json"}).encode()
    last: Exception | None = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(
                f"{layer_url}/query", data=data, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                out = json.load(r)
            if "error" in out:
                raise RuntimeError(f"service error: {out['error']}")
            return out
        except Exception as e:  # network or service error: wait and retry
            last = e
            time.sleep(4 * (attempt + 1))
    raise RuntimeError(f"query failed after {tries} tries: {last}")


def object_ids(layer_url: str, where: str) -> list[int]:
    """All object ids matching a filter. Not capped by the page size."""
    out = query(layer_url, {"where": where, "returnIdsOnly": "true"})
    return sorted(out.get("objectIds") or [])


def chunks(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def ring_area_m2(ring: list[list[float]]) -> float:
    """Signed area of one closed ring of [longitude, latitude] points.

    Uses the spherical trapezoid formula, which is accurate to well under
    one percent for parcels and zones. The sign follows the ring direction,
    so adding the rings of a polygon subtracts its holes.
    """
    total = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        total += math.radians(x2 - x1) * (
            2 + math.sin(math.radians(y1)) + math.sin(math.radians(y2)))
    return total * EARTH_RADIUS_M * EARTH_RADIUS_M / 2


def polygon_area_ha(rings: list[list[list[float]]]) -> float:
    """Net area in hectares of a polygon given as ArcGIS rings."""
    return abs(sum(ring_area_m2(r) for r in rings)) / 10_000
