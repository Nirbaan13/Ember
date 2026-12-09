"""
Satellite & Weather Ingestion Layer for EMBER.

Integrates:
1. NASA FIRMS (VIIRS S-NPP / NOAA-20 375m active fire hotspots)
   - Free MAP_KEY from https://firms.modaps.eosdis.nasa.gov/api/area/
2. ESA Sentinel-2 L2A & Sentinel-1 GRD (NDVI greenery drop & SAR harvest detection)
   - Free Copernicus Data Space / Google Earth Engine
3. Open-Meteo Live Weather (Temperature, Humidity, Wind, 72h Rainfall — no key required)
"""

from __future__ import annotations

import csv
import io
import os
from datetime import datetime, timezone
from typing import Any

import httpx

# Punjab & Haryana paddy belt bounding box: west, south, east, north
NORTH_INDIA_BBOX = "74.5,29.3,77.2,31.8"


def get_integration_status() -> dict[str, Any]:
    """Report which external APIs are configured vs running in calibrated simulation mode."""
    return {
        "nasa_firms": {
            "configured": bool(os.getenv("NASA_FIRMS_MAP_KEY")),
            "source": "NASA FIRMS VIIRS 375m (S-NPP / NOAA-20)",
            "mode": "live" if os.getenv("NASA_FIRMS_MAP_KEY") else "calibrated_demo",
            "note": "Overpass window 1:30–3:30 PM IST; used for historical burn labels & live fire alerts.",
        },
        "esa_sentinel": {
            "configured": bool(
                os.getenv("SENTINEL_CLIENT_ID") or os.getenv("GEE_PROJECT_ID")
            ),
            "source": "ESA Sentinel-2 L2A (10m NDVI/NDMI) & Sentinel-1 SAR",
            "mode": (
                "live"
                if (os.getenv("SENTINEL_CLIENT_ID") or os.getenv("GEE_PROJECT_ID"))
                else "calibrated_demo"
            ),
            "note": "Detects paddy harvest cuts via sharp NDVI drop (>0.65 → <0.30) & SAR backscatter drop.",
        },
        "routing_maps": {
            "configured": True,
            "source": "OSRM OpenStreetMap Roads + Google Maps Navigation Redirect",
            "mode": "free_live",
            "note": "Zero cloud billing: real road distances via free OSRM and turn-by-turn navigation via direct Google Maps links.",
        },
    }


async def fetch_live_weather(lat: float = 30.901, lng: float = 75.857) -> dict[str, Any]:
    """
    Fetch current weather & 72h precipitation for Ludhiana/Punjab via Open-Meteo (free, no key).
    Falls back cleanly to calibrated Oct-Nov Punjab drying conditions if network is restricted.
    """
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lng}"
        "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation"
        "&daily=precipitation_sum&past_days=3&forecast_days=1"
    )
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()
            curr = data.get("current", {})
            daily_precip = data.get("daily", {}).get("precipitation_sum", [])
            rain_72h = float(sum(x or 0.0 for x in daily_precip[:3]))
            return {
                "source": "Open-Meteo Live",
                "temp_c": round(float(curr.get("temperature_2m", 29.0)), 1),
                "humidity_pct": round(float(curr.get("relative_humidity_2m", 42.0)), 1),
                "wind_kmh": round(float(curr.get("wind_speed_10m", 8.5)), 1),
                "rain_last_72h_mm": round(rain_72h, 1),
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
    except Exception:
        return {
            "source": "Calibrated Punjab Oct-Nov Baseline",
            "temp_c": 29.5,
            "humidity_pct": 41.0,
            "wind_kmh": 9.2,
            "rain_last_72h_mm": 0.0,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }


async def fetch_nasa_firms_hotspots(days: int = 2) -> dict[str, Any]:
    """
    Query NASA FIRMS VIIRS 375m active fire hotspots over North India if NASA_FIRMS_MAP_KEY is set.
    Otherwise returns realistic illustrative hotspots in the Punjab/Haryana paddy belt.
    """
    map_key = os.getenv("NASA_FIRMS_MAP_KEY", "").strip()
    if map_key:
        url = (
            f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
            f"{map_key}/VIIRS_SNPP_NRT/{NORTH_INDIA_BBOX}/{days}"
        )
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                reader = csv.DictReader(io.StringIO(resp.text))
                hotspots = []
                for idx, row in enumerate(reader):
                    if idx >= 40:
                        break
                    hotspots.append(
                        {
                            "id": f"FIRMS-{idx+1}",
                            "lat": float(row["latitude"]),
                            "lng": float(row["longitude"]),
                            "frp_mw": float(row.get("frp", 12.0) or 12.0),
                            "confidence": row.get("confidence", "nominal"),
                            "acq_date": row.get("acq_date", ""),
                            "acq_time_ist": row.get("acq_time", ""),
                            "satellite": "NASA VIIRS S-NPP",
                        }
                    )
                return {
                    "mode": "live",
                    "count": len(hotspots),
                    "hotspots": hotspots,
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                }
        except Exception:
            pass

    # Calibrated demo hotspots near Ludhiana / Sangrur / Patiala belt
    demo_hotspots = [
        {
            "id": "FIRMS-DEMO-1",
            "lat": 30.728,
            "lng": 75.792,
            "frp_mw": 24.6,
            "confidence": "high",
            "acq_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "acq_time_ist": "14:22 IST",
            "satellite": "NASA VIIRS S-NPP (Demo)",
        },
        {
            "id": "FIRMS-DEMO-2",
            "lat": 30.585,
            "lng": 75.884,
            "frp_mw": 18.2,
            "confidence": "nominal",
            "acq_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "acq_time_ist": "14:35 IST",
            "satellite": "NASA VIIRS NOAA-20 (Demo)",
        },
        {
            "id": "FIRMS-DEMO-3",
            "lat": 30.842,
            "lng": 76.105,
            "frp_mw": 31.4,
            "confidence": "high",
            "acq_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "acq_time_ist": "14:18 IST",
            "satellite": "NASA VIIRS S-NPP (Demo)",
        },
    ]
    return {
        "mode": "calibrated_demo",
        "count": len(demo_hotspots),
        "hotspots": demo_hotspots,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
