"""
EMBER FastAPI Backend Server.

Serves:
- REST API for fields, AI burn-window predictions, NASA FIRMS / ESA Sentinel sync,
  farmer call/permission updates, and multi-day priority route optimization.
- Static frontend UI from /frontend.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.database import (
    get_field,
    get_machine,
    import_farmers_csv,
    init_db,
    list_fields,
    list_machines,
    list_published_routes,
    mark_field_completed,
    refresh_predictions_with_weather,
    save_published_route,
    update_field_permission,
)
from backend.ml_model import predictor
from backend.router_algo import optimize_multiday_schedule
from backend.satellite import (
    fetch_live_weather,
    fetch_nasa_firms_hotspots,
    get_integration_status,
)

load_dotenv()

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"

app = FastAPI(
    title="EMBER — Predictive Stubble Harvest & Dispatch AI",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    init_db()


class PermissionUpdate(BaseModel):
    permission_status: str = Field(
        ..., pattern="^(uncontacted|called|agreed|declined)$"
    )
    in_route_queue: bool | None = None
    preferred_date: str | None = None
    call_notes: str | None = None
    urgency_override: str | None = Field(
        default=None, pattern="^(CRITICAL|HIGH|MEDIUM|LOW)$"
    )


class RouteOptimizeRequest(BaseModel):
    machine_id: int = 1
    field_ids: list[int] | None = None
    start_date: str | None = None
    horizon_days: int = Field(default=5, ge=1, le=10)
    shift_hours: float | None = Field(default=None, ge=4.0, le=16.0)
    acres_per_hour: float | None = Field(default=None, ge=0.8, le=8.0)


class CompletionUpdate(BaseModel):
    completed: bool = True


class CsvImportPayload(BaseModel):
    csv_text: str = Field(..., min_length=10)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "model": predictor.metrics.get("model_name")}


@app.get("/api/fields")
def api_list_fields() -> dict[str, Any]:
    fields = list_fields()
    return {
        "fields": fields,
        "summary": {
            "total_fields": len(fields),
            "critical_count": sum(1 for f in fields if f["urgency_tier"] == "CRITICAL"),
            "high_count": sum(1 for f in fields if f["urgency_tier"] == "HIGH"),
            "agreed_count": sum(
                1 for f in fields if f["permission_status"] == "agreed"
            ),
            "in_route_queue_count": sum(1 for f in fields if f["in_route_queue"]),
            "completed_count": sum(1 for f in fields if f.get("completed_at")),
            "completed_acres": round(
                sum(float(f["acreage"]) for f in fields if f.get("completed_at")), 1
            ),
            "total_acres": round(sum(float(f["acreage"]) for f in fields), 1),
        },
    }


@app.post("/api/fields/import-csv")
def api_import_farmers_csv(payload: CsvImportPayload) -> dict[str, Any]:
    try:
        return import_farmers_csv(payload.csv_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/fields/{field_id}")
def api_get_field(field_id: int) -> dict[str, Any]:
    field = get_field(field_id)
    if not field:
        raise HTTPException(status_code=404, detail="Field not found")
    return field


@app.patch("/api/fields/{field_id}/permission")
def api_update_permission(
    field_id: int, payload: PermissionUpdate
) -> dict[str, Any]:
    updated = update_field_permission(
        field_id=field_id,
        permission_status=payload.permission_status,
        in_route_queue=payload.in_route_queue,
        preferred_date=payload.preferred_date,
        call_notes=payload.call_notes,
        urgency_override=payload.urgency_override,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Field not found")
    return updated


@app.patch("/api/fields/{field_id}/complete")
def api_complete_field(field_id: int, payload: CompletionUpdate) -> dict[str, Any]:
    updated = mark_field_completed(field_id=field_id, completed=payload.completed)
    if not updated:
        raise HTTPException(status_code=404, detail="Field not found")
    return updated


@app.get("/api/machines")
def api_list_machines() -> dict[str, Any]:
    return {"machines": list_machines()}


@app.get("/api/routes/optimize")
async def api_optimize_routes_get(
    machine_id: int = 1,
    shift_hours: float | None = None,
    acres_per_hour: float | None = None,
    horizon_days: int = 5,
    start_date: str | None = None,
) -> dict[str, Any]:
    return await api_optimize_routes(
        RouteOptimizeRequest(
            machine_id=machine_id,
            shift_hours=shift_hours,
            acres_per_hour=acres_per_hour,
            horizon_days=horizon_days,
            start_date=start_date,
        )
    )


@app.post("/api/routes/optimize")
async def api_optimize_routes(payload: RouteOptimizeRequest) -> dict[str, Any]:
    machine = get_machine(payload.machine_id)
    if not machine:
        raise HTTPException(status_code=404, detail="Machine not found")

    if payload.shift_hours is not None:
        machine["shift_hours"] = payload.shift_hours
    if payload.acres_per_hour is not None:
        machine["acres_per_hour"] = payload.acres_per_hour

    all_fields = list_fields()
    if payload.field_ids is not None:
        selected = [f for f in all_fields if f["id"] in set(payload.field_ids)]
    else:
        selected = [
            f
            for f in all_fields
            if f["in_route_queue"] and f["permission_status"] == "agreed"
        ]

    start_d = (
        date.fromisoformat(payload.start_date)
        if payload.start_date
        else date.today() + timedelta(days=1)
    )

    plan = await optimize_multiday_schedule(
        fields=selected,
        machine=machine,
        start_date=start_d,
        horizon_days=payload.horizon_days,
    )
    return plan


@app.post("/api/routes/publish")
async def api_publish_route(payload: RouteOptimizeRequest) -> dict[str, Any]:
    """Optimize and save a route so drivers on phones can immediately open Today's Route."""
    plan = await api_optimize_routes(payload)
    saved = save_published_route(
        machine_id=int(plan["machine"]["id"]),
        machine_name=str(plan["machine"]["name"]),
        plan=plan,
    )
    return saved


@app.get("/api/routes/published")
async def api_list_published_routes() -> dict[str, Any]:
    """Return published routes for drivers; if none published yet, compute a live preview for Machine #1."""
    routes = list_published_routes()
    if not routes:
        default_plan = await api_optimize_routes(RouteOptimizeRequest(machine_id=1))
        routes = [
            {
                "machine_id": int(default_plan["machine"]["id"]),
                "machine_name": str(default_plan["machine"]["name"]),
                "published_at": "Auto-generated live schedule",
                "plan": default_plan,
            }
        ]
    return {"routes": routes}


@app.get("/api/ai/status")
async def api_ai_status() -> dict[str, Any]:
    weather = await fetch_live_weather()
    firms = await fetch_nasa_firms_hotspots()
    return {
        "model": predictor.metrics,
        "feature_importances": predictor.feature_importances,
        "integrations": get_integration_status(),
        "weather": weather,
        "nasa_firms": firms,
    }


@app.post("/api/ai/sync")
async def api_ai_sync() -> dict[str, Any]:
    weather = await fetch_live_weather()
    firms = await fetch_nasa_firms_hotspots()
    metrics = predictor.train()
    updated_count = refresh_predictions_with_weather(weather)
    return {
        "status": "synced",
        "fields_rescored": updated_count,
        "model": metrics,
        "weather": weather,
        "nasa_firms_count": firms["count"],
    }


# Serve static frontend
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")
