"""
EMBER Multi-Day Priority-Aware Route & Schedule Optimizer.

Given a set of farmer-confirmed fields and a machinery unit (depot, work hours/day,
cutting speed in acres/hr, travel speed in km/hr):
1. Automatically assigns each confirmed field to the optimal day (Day 0, Day 1, Day 2...)
   so that urgent fields are cleared *before* their AI-predicted burn window, while
   respecting any farmer-requested earliest date and clustering geographically close farms.
2. Within each day, computes the optimal stop sequence (1 -> 2 -> 3 -> ...) using
   priority-weighted insertion + 2-opt local search to minimize driving distance while
   visiting critical burn-risk fields early.
3. Generates a direct multi-stop Google Maps turn-by-turn navigation URL for each day.
"""

from __future__ import annotations

import math
import os
from datetime import date, timedelta
from typing import Any
from urllib.parse import quote

import httpx

# Rural Punjab/Haryana road circuity multiplier over straight-line Haversine distance
ROAD_CIRCUITY_FACTOR = 1.28


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = (
        math.sin(dp / 2.0) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    )
    return 2.0 * r * math.asin(math.sqrt(a))


def estimated_road_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    return round(haversine_km(lat1, lng1, lat2, lng2) * ROAD_CIRCUITY_FACTOR, 2)


async def build_distance_matrix(
    points: list[tuple[float, float]]
) -> tuple[list[list[float]], str]:
    """
    Compute NxN road distance matrix (km) with ZERO paid cloud billing.
    Uses free OSRM (OpenStreetMap road network) when reachable, and falls back
    instantly to road-calibrated Haversine (1.28x rural Punjab circuity factor).
    """
    n = len(points)
    if 1 < n <= 25:
        # OSRM expects lng,lat pairs
        coords = ";".join(f"{lng:.6f},{lat:.6f}" for lat, lng in points)
        url = (
            f"https://router.project-osrm.org/table/v1/driving/{coords}"
            "?annotations=distance"
        )
        try:
            async with httpx.AsyncClient(timeout=4.5) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                data = resp.json()
                distances = data.get("distances")
                if data.get("code") == "Ok" and distances:
                    matrix = [[0.0] * n for _ in range(n)]
                    for i in range(n):
                        for j in range(n):
                            val = distances[i][j]
                            if i == j:
                                matrix[i][j] = 0.0
                            elif val is not None:
                                matrix[i][j] = round(float(val) / 1000.0, 2)
                            else:
                                matrix[i][j] = estimated_road_km(*points[i], *points[j])
                    return matrix, "OSRM Free OpenStreetMap Roads"
        except Exception:
            pass

    matrix = [
        [0.0 if i == j else estimated_road_km(*points[i], *points[j]) for j in range(n)]
        for i in range(n)
    ]
    return matrix, "Road-Calibrated Haversine (1.28x)"


def _route_distance(order: list[int], dist_matrix: list[list[float]]) -> float:
    """Total round-trip distance starting and ending at depot (index 0)."""
    if not order:
        return 0.0
    total = dist_matrix[0][order[0]]
    for a, b in zip(order, order[1:]):
        total += dist_matrix[a][b]
    total += dist_matrix[order[-1]][0]
    return total


def _two_opt_optimize(
    order: list[int],
    dist_matrix: list[list[float]],
    priorities: dict[int, float],
    priority_weight: float = 0.08,
) -> list[int]:
    """
    2-opt local search minimizing:
      total_distance_km + priority_weight * sum(position_index * priority_score)
    so stops follow a tight geographic loop while still visiting higher-priority farms earlier.
    """
    if len(order) <= 2:
        return order

    def cost(seq: list[int]) -> float:
        d = _route_distance(seq, dist_matrix)
        # Small urgency ordering term so critical farms appear earlier in the day
        p_pen = sum(idx * (priorities[node] / 100.0) for idx, node in enumerate(seq))
        return d + priority_weight * p_pen * 3.5

    best = list(order)
    best_cost = cost(best)
    improved = True
    while improved:
        improved = False
        for i in range(len(best) - 1):
            for j in range(i + 1, len(best)):
                candidate = best[:i] + best[i : j + 1][::-1] + best[j + 1 :]
                c = cost(candidate)
                if c + 1e-4 < best_cost:
                    best = candidate
                    best_cost = c
                    improved = True
    return best


def build_google_maps_url(
    depot: tuple[float, float], stops: list[tuple[float, float]]
) -> str:
    """
    Build a direct Google Maps multi-stop turn-by-turn navigation URL.
    Works on mobile & desktop without requiring an API key.
    """
    if not stops:
        return f"https://www.google.com/maps/search/?api=1&query={depot[0]:.6f},{depot[1]:.6f}"

    origin = f"{depot[0]:.6f},{depot[1]:.6f}"
    destination = f"{stops[-1][0]:.6f},{stops[-1][1]:.6f}"
    waypoints = "|".join(f"{lat:.6f},{lng:.6f}" for lat, lng in stops[:-1])

    url = (
        "https://www.google.com/maps/dir/?api=1"
        f"&origin={quote(origin)}"
        f"&destination={quote(destination)}"
        "&travelmode=driving"
    )
    if waypoints:
        url += f"&waypoints={quote(waypoints)}"
    return url


def _format_clock(start_hour: float, offset_hours: float) -> str:
    total_mins = int(round((start_hour + offset_hours) * 60))
    hh = (total_mins // 60) % 24
    mm = total_mins % 60
    suffix = "AM" if hh < 12 else "PM"
    disp_h = hh % 12 or 12
    return f"{disp_h:02d}:{mm:02d} {suffix}"


async def optimize_multiday_schedule(
    fields: list[dict[str, Any]],
    machine: dict[str, Any],
    start_date: date | None = None,
    horizon_days: int = 5,
) -> dict[str, Any]:
    """
    Assign confirmed fields across days (automatically picking the best day for each field)
    and compute the optimal stop order per day.
    """
    if start_date is None:
        start_date = date.today() + timedelta(days=1)

    depot = (float(machine["depot_lat"]), float(machine["depot_lng"]))
    shift_hours = float(machine.get("shift_hours", 10.0))
    acres_per_hour = float(machine.get("acres_per_hour", 2.6))
    travel_kmh = float(machine.get("travel_speed_kmh", 26.0))
    setup_hours = float(machine.get("setup_minutes", 20.0)) / 60.0
    shift_start_hour = 7.0  # 07:00 AM

    if not fields:
        return {
            "machine": machine,
            "distance_source": "None",
            "days": [],
            "unscheduled": [],
            "summary": {
                "total_fields_scheduled": 0,
                "total_acres": 0.0,
                "total_distance_km": 0.0,
                "days_used": 0,
                "burn_risk_prevented_fields": 0,
            },
        }

    # Index 0 = depot, 1..N = fields
    points = [depot] + [(float(f["lat"]), float(f["lng"])) for f in fields]
    dist_matrix, distance_source = await build_distance_matrix(points)

    field_by_idx = {i + 1: f for i, f in enumerate(fields)}
    priorities = {i + 1: float(f["priority_score"]) for i, f in enumerate(fields)}

    def service_hours(idx: int) -> float:
        return (float(field_by_idx[idx]["acreage"]) / acres_per_hour) + setup_hours

    # Parse earliest allowed day offset (0 = start_date) from farmer's optional preferred_date
    earliest_day: dict[int, int] = {}
    deadline_day: dict[int, int] = {}
    for idx, f in field_by_idx.items():
        pref = f.get("preferred_date")
        if pref:
            try:
                pref_d = date.fromisoformat(str(pref)[:10])
                earliest_day[idx] = max(0, (pref_d - start_date).days)
            except ValueError:
                earliest_day[idx] = 0
        else:
            earliest_day[idx] = 0

        # Ideal day before predicted burn window expires
        burn_h = float(f.get("predicted_hours_to_burn", 96.0))
        deadline_day[idx] = max(0, int(burn_h // 24))

    # Sort fields by urgency: earliest burn deadline first, then highest priority score
    remaining = sorted(
        field_by_idx.keys(),
        key=lambda i: (
            max(earliest_day[i], deadline_day[i]),
            -priorities[i],
            -float(field_by_idx[i]["acreage"]),
        ),
    )

    # Day buckets: list of node indices assigned to each day
    day_buckets: list[list[int]] = [[] for _ in range(horizon_days)]
    unscheduled: list[dict[str, Any]] = []

    def day_total_hours(bucket: list[int]) -> float:
        if not bucket:
            return 0.0
        dist_km = _route_distance(bucket, dist_matrix)
        work_h = sum(service_hours(i) for i in bucket)
        return (dist_km / travel_kmh) + work_h

    # Assign each field to the best feasible day balancing burn deadline & geographic proximity
    for idx in remaining:
        min_d = earliest_day[idx]
        best_day = None
        best_score = float("inf")

        for d in range(min_d, horizon_days):
            # Test inserting idx at the cheapest position in day d
            bucket = day_buckets[d]
            best_pos = len(bucket)
            best_pos_dist = float("inf")
            for pos in range(len(bucket) + 1):
                cand = bucket[:pos] + [idx] + bucket[pos:]
                cand_dist = _route_distance(cand, dist_matrix)
                if cand_dist < best_pos_dist:
                    best_pos_dist = cand_dist
                    best_pos = pos

            cand_bucket = bucket[:best_pos] + [idx] + bucket[best_pos:]
            if day_total_hours(cand_bucket) > shift_hours:
                continue

            # Marginal distance added to this day
            prev_dist = _route_distance(bucket, dist_matrix)
            marginal_km = best_pos_dist - prev_dist

            # Strong penalty if scheduled AFTER predicted burn deadline
            late_days = max(0, d - deadline_day[idx])
            lateness_penalty = late_days * 120.0

            # Slight preference for earlier days for high-priority fields
            delay_penalty = d * (priorities[idx] / 100.0) * 14.0

            # Clustering reward: prefer joining a day that already has a nearby farm
            score = marginal_km + lateness_penalty + delay_penalty
            if score < best_score:
                best_score = score
                best_day = (d, best_pos)

        if best_day is not None:
            d, pos = best_day
            day_buckets[d].insert(pos, idx)
        else:
            unscheduled.append(field_by_idx[idx])

    # Optimize each non-empty day with 2-opt and build rich timeline & Google Maps URL
    days_output: list[dict[str, Any]] = []
    total_distance_km = 0.0
    total_acres = 0.0
    total_scheduled = 0
    burn_prevented = 0

    for d_idx, bucket in enumerate(day_buckets):
        if not bucket:
            continue

        optimized = _two_opt_optimize(bucket, dist_matrix, priorities)
        day_date = start_date + timedelta(days=d_idx)
        day_label = day_date.strftime("%a, %d %b")

        stops_out: list[dict[str, Any]] = []
        elapsed_h = 0.0
        prev_node = 0
        day_dist_km = 0.0
        day_acres = 0.0

        for stop_num, node in enumerate(optimized, start=1):
            f = field_by_idx[node]
            leg_km = dist_matrix[prev_node][node]
            travel_h = leg_km / travel_kmh
            elapsed_h += travel_h
            arrival_str = _format_clock(shift_start_hour, elapsed_h)

            cut_h = service_hours(node)
            elapsed_h += cut_h
            depart_str = _format_clock(shift_start_hour, elapsed_h)

            day_dist_km += leg_km
            day_acres += float(f["acreage"])

            # Check if cleared before predicted burn window
            hours_from_now = d_idx * 24.0 + elapsed_h + 6.0
            saved_before_burn = hours_from_now <= float(
                f.get("predicted_hours_to_burn", 96.0)
            )
            if saved_before_burn:
                burn_prevented += 1

            stops_out.append(
                {
                    "stop_number": stop_num,
                    "field_id": f["id"],
                    "field_code": f["field_code"],
                    "farmer_name": f["farmer_name"],
                    "phone": f["phone"],
                    "village": f["village"],
                    "district": f["district"],
                    "lat": float(f["lat"]),
                    "lng": float(f["lng"]),
                    "acreage": float(f["acreage"]),
                    "priority_score": int(f["priority_score"]),
                    "urgency_tier": f["urgency_tier"],
                    "predicted_hours_to_burn": float(f["predicted_hours_to_burn"]),
                    "leg_distance_km": round(leg_km, 1),
                    "travel_minutes": int(round(travel_h * 60)),
                    "cutting_minutes": int(round(cut_h * 60)),
                    "eta": arrival_str,
                    "etd": depart_str,
                    "cleared_before_burn": saved_before_burn,
                }
            )
            prev_node = node

        return_km = dist_matrix[prev_node][0]
        day_dist_km += return_km
        return_h = return_km / travel_kmh
        finish_str = _format_clock(shift_start_hour, elapsed_h + return_h)

        stop_coords = [(s["lat"], s["lng"]) for s in stops_out]
        gmaps_url = build_google_maps_url(depot, stop_coords)

        total_distance_km += day_dist_km
        total_acres += day_acres
        total_scheduled += len(stops_out)

        days_output.append(
            {
                "day_index": d_idx,
                "date": day_date.isoformat(),
                "day_label": day_label,
                "stops": stops_out,
                "stop_count": len(stops_out),
                "total_acres": round(day_acres, 1),
                "total_distance_km": round(day_dist_km, 1),
                "return_to_depot_km": round(return_km, 1),
                "shift_start": _format_clock(shift_start_hour, 0.0),
                "shift_end": finish_str,
                "utilization_pct": min(
                    100, int(round(((elapsed_h + return_h) / shift_hours) * 100))
                ),
                "google_maps_url": gmaps_url,
                "polyline": (
                    [[depot[0], depot[1]]]
                    + [[s["lat"], s["lng"]] for s in stops_out]
                    + [[depot[0], depot[1]]]
                ),
            }
        )

    return {
        "machine": machine,
        "distance_source": distance_source,
        "days": days_output,
        "unscheduled": unscheduled,
        "summary": {
            "total_fields_scheduled": total_scheduled,
            "total_acres": round(total_acres, 1),
            "total_distance_km": round(total_distance_km, 1),
            "days_used": len(days_output),
            "burn_risk_prevented_fields": burn_prevented,
        },
    }
