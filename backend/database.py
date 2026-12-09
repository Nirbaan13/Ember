"""
SQLite persistence layer for EMBER.

Stores:
- fields: North India farm parcels with Sentinel-2/1 satellite telemetry, landowner
  registration & phone number, AI burn predictions, call/permission status, and route queue flag.
- machines: Available harvesting/baling machinery units with depot coordinates and capacity.
- call_logs: Audit trail of calls made to landowners for permission.
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.ml_model import predictor

DB_PATH = Path(__file__).parent.parent / "ember.db"


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _make_parcel_polygon(lat: float, lng: float, acreage: float) -> list[list[float]]:
    """Create a realistic rectangular/trapezoidal farm parcel polygon around (lat, lng)."""
    # 1 acre ≈ 4047 m²; scale side length slightly for crisp map visibility
    side_deg_lat = 0.0014 + (acreage ** 0.5) * 0.00055
    side_deg_lng = side_deg_lat * 1.18
    return [
        [round(lat + side_deg_lat, 6), round(lng - side_deg_lng, 6)],
        [round(lat + side_deg_lat * 0.92, 6), round(lng + side_deg_lng, 6)],
        [round(lat - side_deg_lat, 6), round(lng + side_deg_lng * 0.94, 6)],
        [round(lat - side_deg_lat * 0.96, 6), round(lng - side_deg_lng, 6)],
    ]


SEED_FIELDS: list[dict[str, Any]] = [
    {
        "field_code": "PB-LDH-104",
        "khasra_no": "42//18/2",
        "farmer_name": "Harpreet Singh Gill",
        "phone": "+91 98142 74108",
        "village": "Dakha",
        "district": "Ludhiana",
        "lat": 30.8842,
        "lng": 75.6725,
        "acreage": 8.5,
        "crop_variety": "Pusa-44",
        "days_since_harvest": 3.4,
        "pre_harvest_ndvi": 0.78,
        "post_harvest_ndvi": 0.21,
        "ndmi_moisture": -0.18,
        "sar_vh_drop_db": 5.4,
        "temp_c": 31.2,
        "humidity_pct": 36.0,
        "wind_kmh": 10.5,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 6.0,
        "district_burn_rate": 0.79,
        "permission_status": "agreed",
        "in_route_queue": 1,
        "preferred_date": None,
        "call_notes": "Agreed to baler entry via north canal track after 7 AM.",
    },
    {
        "field_code": "PB-LDH-112",
        "khasra_no": "19//7/1",
        "farmer_name": "Gurinder Kaur Sandhu",
        "phone": "+91 98761 33092",
        "village": "Mullanpur",
        "district": "Ludhiana",
        "lat": 30.8485,
        "lng": 75.6980,
        "acreage": 6.0,
        "crop_variety": "Pusa-44",
        "days_since_harvest": 3.2,
        "pre_harvest_ndvi": 0.76,
        "post_harvest_ndvi": 0.23,
        "ndmi_moisture": -0.15,
        "sar_vh_drop_db": 4.9,
        "temp_c": 31.0,
        "humidity_pct": 38.0,
        "wind_kmh": 9.8,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 7.0,
        "district_burn_rate": 0.76,
        "permission_status": "uncontacted",
        "in_route_queue": 0,
        "preferred_date": None,
        "call_notes": "",
    },
    {
        "field_code": "PB-SGR-208",
        "khasra_no": "88//12",
        "farmer_name": "Baljinder Singh Dhaliwal",
        "phone": "+91 94170 61245",
        "village": "Ahmedgarh",
        "district": "Malerkotla",
        "lat": 30.6815,
        "lng": 75.8260,
        "acreage": 11.0,
        "crop_variety": "Pusa-44",
        "days_since_harvest": 3.6,
        "pre_harvest_ndvi": 0.81,
        "post_harvest_ndvi": 0.19,
        "ndmi_moisture": -0.21,
        "sar_vh_drop_db": 5.8,
        "temp_c": 31.6,
        "humidity_pct": 34.0,
        "wind_kmh": 11.2,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 5.0,
        "district_burn_rate": 0.84,
        "permission_status": "agreed",
        "in_route_queue": 1,
        "preferred_date": None,
        "call_notes": "Confirmed — wants field cleared before Friday wheat sowing.",
    },
    {
        "field_code": "PB-LDH-129",
        "khasra_no": "31//4/3",
        "farmer_name": "Sukhwinder Singh Grewal",
        "phone": "+91 98155 88219",
        "village": "Sahnewal",
        "district": "Ludhiana",
        "lat": 30.8440,
        "lng": 75.9785,
        "acreage": 7.5,
        "crop_variety": "PR-121",
        "days_since_harvest": 2.9,
        "pre_harvest_ndvi": 0.74,
        "post_harvest_ndvi": 0.24,
        "ndmi_moisture": -0.11,
        "sar_vh_drop_db": 4.6,
        "temp_c": 30.4,
        "humidity_pct": 41.0,
        "wind_kmh": 8.6,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 8.0,
        "district_burn_rate": 0.72,
        "permission_status": "agreed",
        "in_route_queue": 1,
        "preferred_date": None,
        "call_notes": "Gate near tubewell #3 is open.",
    },
    {
        "field_code": "PB-LDH-135",
        "khasra_no": "55//21",
        "farmer_name": "Manjit Singh Bains",
        "phone": "+91 98724 50914",
        "village": "Doraha",
        "district": "Ludhiana",
        "lat": 30.7930,
        "lng": 76.0240,
        "acreage": 9.0,
        "crop_variety": "Pusa-44",
        "days_since_harvest": 3.0,
        "pre_harvest_ndvi": 0.77,
        "post_harvest_ndvi": 0.22,
        "ndmi_moisture": -0.14,
        "sar_vh_drop_db": 5.1,
        "temp_c": 30.5,
        "humidity_pct": 40.0,
        "wind_kmh": 9.0,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 7.0,
        "district_burn_rate": 0.75,
        "permission_status": "uncontacted",
        "in_route_queue": 0,
        "preferred_date": None,
        "call_notes": "",
    },
    {
        "field_code": "PB-LDH-141",
        "khasra_no": "14//9/2",
        "farmer_name": "Kuldeep Singh Sidhu",
        "phone": "+91 99141 20384",
        "village": "Dehlon",
        "district": "Ludhiana",
        "lat": 30.7610,
        "lng": 75.8595,
        "acreage": 5.5,
        "crop_variety": "PR-126",
        "days_since_harvest": 3.3,
        "pre_harvest_ndvi": 0.75,
        "post_harvest_ndvi": 0.20,
        "ndmi_moisture": -0.16,
        "sar_vh_drop_db": 5.2,
        "temp_c": 31.1,
        "humidity_pct": 37.0,
        "wind_kmh": 10.0,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 6.0,
        "district_burn_rate": 0.78,
        "permission_status": "agreed",
        "in_route_queue": 1,
        "preferred_date": None,
        "call_notes": "Confirmed by son Jagdeep; stubble already raked in windrows.",
    },
    {
        "field_code": "PB-LDH-149",
        "khasra_no": "72//3",
        "farmer_name": "Paramjit Kaur Sekhon",
        "phone": "+91 98148 99412",
        "village": "Payal",
        "district": "Ludhiana",
        "lat": 30.7155,
        "lng": 76.0485,
        "acreage": 12.0,
        "crop_variety": "Pusa-44",
        "days_since_harvest": 2.4,
        "pre_harvest_ndvi": 0.79,
        "post_harvest_ndvi": 0.25,
        "ndmi_moisture": -0.07,
        "sar_vh_drop_db": 4.7,
        "temp_c": 29.8,
        "humidity_pct": 43.0,
        "wind_kmh": 8.1,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 10.0,
        "district_burn_rate": 0.71,
        "permission_status": "called",
        "in_route_queue": 0,
        "preferred_date": None,
        "call_notes": "Spoke briefly; asked to call back at 6 PM to confirm gate timing.",
    },
    {
        "field_code": "PB-LDH-156",
        "khasra_no": "27//16/1",
        "farmer_name": "Jaswant Singh Virk",
        "phone": "+91 94632 18750",
        "village": "Khanna",
        "district": "Ludhiana",
        "lat": 30.7065,
        "lng": 76.2180,
        "acreage": 10.5,
        "crop_variety": "PR-121",
        "days_since_harvest": 2.1,
        "pre_harvest_ndvi": 0.73,
        "post_harvest_ndvi": 0.26,
        "ndmi_moisture": -0.04,
        "sar_vh_drop_db": 4.3,
        "temp_c": 29.4,
        "humidity_pct": 45.0,
        "wind_kmh": 7.5,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 11.0,
        "district_burn_rate": 0.68,
        "permission_status": "agreed",
        "in_route_queue": 1,
        "preferred_date": None,
        "call_notes": "Agreed — clear anytime this week.",
    },
    {
        "field_code": "PB-LDH-162",
        "khasra_no": "61//8",
        "farmer_name": "Amandeep Singh Brar",
        "phone": "+91 98765 44120",
        "village": "Jagraon",
        "district": "Ludhiana",
        "lat": 30.7915,
        "lng": 75.4790,
        "acreage": 14.0,
        "crop_variety": "Pusa-44",
        "days_since_harvest": 3.5,
        "pre_harvest_ndvi": 0.80,
        "post_harvest_ndvi": 0.21,
        "ndmi_moisture": -0.17,
        "sar_vh_drop_db": 5.5,
        "temp_c": 31.4,
        "humidity_pct": 35.0,
        "wind_kmh": 11.0,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 6.0,
        "district_burn_rate": 0.81,
        "permission_status": "uncontacted",
        "in_route_queue": 0,
        "preferred_date": None,
        "call_notes": "",
    },
    {
        "field_code": "PB-LDH-168",
        "khasra_no": "9//14/2",
        "farmer_name": "Satnam Singh Cheema",
        "phone": "+91 98140 55871",
        "village": "Raikot",
        "district": "Ludhiana",
        "lat": 30.6540,
        "lng": 75.6020,
        "acreage": 8.0,
        "crop_variety": "PR-126",
        "days_since_harvest": 2.6,
        "pre_harvest_ndvi": 0.72,
        "post_harvest_ndvi": 0.24,
        "ndmi_moisture": -0.09,
        "sar_vh_drop_db": 4.5,
        "temp_c": 30.2,
        "humidity_pct": 42.0,
        "wind_kmh": 8.8,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 9.0,
        "district_burn_rate": 0.74,
        "permission_status": "agreed",
        "in_route_queue": 1,
        "preferred_date": None,
        "call_notes": "Agreed — paved village road up to field corner.",
    },
    {
        "field_code": "PB-LDH-174",
        "khasra_no": "37//2",
        "farmer_name": "Rajinder Singh Aulakh",
        "phone": "+91 97800 31942",
        "village": "Samrala",
        "district": "Ludhiana",
        "lat": 30.8365,
        "lng": 76.1915,
        "acreage": 6.5,
        "crop_variety": "PR-121",
        "days_since_harvest": 1.6,
        "pre_harvest_ndvi": 0.71,
        "post_harvest_ndvi": 0.29,
        "ndmi_moisture": 0.04,
        "sar_vh_drop_db": 3.8,
        "temp_c": 28.6,
        "humidity_pct": 51.0,
        "wind_kmh": 6.4,
        "rain_last_72h_mm": 4.0,
        "days_to_wheat_deadline": 15.0,
        "district_burn_rate": 0.62,
        "permission_status": "uncontacted",
        "in_route_queue": 0,
        "preferred_date": None,
        "call_notes": "",
    },
    {
        "field_code": "PB-SGR-219",
        "khasra_no": "48//11/1",
        "farmer_name": "Davinder Singh Mann",
        "phone": "+91 98722 77301",
        "village": "Dhuri",
        "district": "Sangrur",
        "lat": 30.3780,
        "lng": 75.8690,
        "acreage": 13.0,
        "crop_variety": "Pusa-44",
        "days_since_harvest": 3.7,
        "pre_harvest_ndvi": 0.80,
        "post_harvest_ndvi": 0.20,
        "ndmi_moisture": -0.19,
        "sar_vh_drop_db": 5.6,
        "temp_c": 31.8,
        "humidity_pct": 33.0,
        "wind_kmh": 10.8,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 5.0,
        "district_burn_rate": 0.86,
        "permission_status": "uncontacted",
        "in_route_queue": 0,
        "preferred_date": None,
        "call_notes": "",
    },
    {
        "field_code": "PB-LDH-181",
        "khasra_no": "22//6",
        "farmer_name": "Navjot Singh Kang",
        "phone": "+91 98146 62091",
        "village": "Machhiwara",
        "district": "Ludhiana",
        "lat": 30.9160,
        "lng": 76.1970,
        "acreage": 5.0,
        "crop_variety": "Basmati 1121",
        "days_since_harvest": 1.6,
        "pre_harvest_ndvi": 0.68,
        "post_harvest_ndvi": 0.31,
        "ndmi_moisture": 0.11,
        "sar_vh_drop_db": 3.1,
        "temp_c": 27.8,
        "humidity_pct": 56.0,
        "wind_kmh": 5.2,
        "rain_last_72h_mm": 8.0,
        "days_to_wheat_deadline": 19.0,
        "district_burn_rate": 0.45,
        "permission_status": "uncontacted",
        "in_route_queue": 0,
        "preferred_date": None,
        "call_notes": "",
    },
    {
        "field_code": "PB-LDH-190",
        "khasra_no": "64//15/2",
        "farmer_name": "Charanjit Singh Randhawa",
        "phone": "+91 98760 11904",
        "village": "Gill",
        "district": "Ludhiana",
        "lat": 30.8225,
        "lng": 75.8445,
        "acreage": 7.0,
        "crop_variety": "PR-126",
        "days_since_harvest": 3.2,
        "pre_harvest_ndvi": 0.74,
        "post_harvest_ndvi": 0.27,
        "ndmi_moisture": -0.02,
        "sar_vh_drop_db": 4.2,
        "temp_c": 29.6,
        "humidity_pct": 44.0,
        "wind_kmh": 7.9,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 12.0,
        "district_burn_rate": 0.69,
        "permission_status": "agreed",
        "in_route_queue": 1,
        "preferred_date": None,
        "call_notes": "Agreed — near Ludhiana-Malerkotla highway.",
    },
    # ── Haryana Paddy Belt (Karnal, Kurukshetra, Kaithal, Ambala, Fatehabad, Jind) ──
    {
        "field_code": "HR-KNL-301",
        "khasra_no": "34//11/2",
        "farmer_name": "Rajesh Kumar Hooda",
        "phone": "+91 98120 44812",
        "village": "Nilokheri",
        "district": "Karnal (HR)",
        "lat": 29.8320,
        "lng": 76.9240,
        "acreage": 10.0,
        "crop_variety": "PR-126",
        "days_since_harvest": 3.4,
        "pre_harvest_ndvi": 0.77,
        "post_harvest_ndvi": 0.22,
        "ndmi_moisture": -0.15,
        "sar_vh_drop_db": 5.0,
        "temp_c": 31.2,
        "humidity_pct": 37.0,
        "wind_kmh": 9.4,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 6.0,
        "district_burn_rate": 0.68,
        "permission_status": "agreed",
        "in_route_queue": 1,
        "preferred_date": None,
        "call_notes": "Agreed — direct entry off NH-44 service lane.",
    },
    {
        "field_code": "HR-KKR-308",
        "khasra_no": "18//6",
        "farmer_name": "Suresh Pal Chauhan",
        "phone": "+91 94162 81905",
        "village": "Pehowa",
        "district": "Kurukshetra (HR)",
        "lat": 29.9785,
        "lng": 76.5820,
        "acreage": 12.5,
        "crop_variety": "Pusa-44",
        "days_since_harvest": 3.5,
        "pre_harvest_ndvi": 0.79,
        "post_harvest_ndvi": 0.20,
        "ndmi_moisture": -0.17,
        "sar_vh_drop_db": 5.3,
        "temp_c": 31.5,
        "humidity_pct": 35.0,
        "wind_kmh": 10.1,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 5.0,
        "district_burn_rate": 0.72,
        "permission_status": "uncontacted",
        "in_route_queue": 0,
        "preferred_date": None,
        "call_notes": "",
    },
    {
        "field_code": "HR-KTL-315",
        "khasra_no": "51//9/1",
        "farmer_name": "Virender Singh Malik",
        "phone": "+91 98134 22790",
        "village": "Guhla Cheeka",
        "district": "Kaithal (HR)",
        "lat": 30.0360,
        "lng": 76.3480,
        "acreage": 11.5,
        "crop_variety": "Pusa-44",
        "days_since_harvest": 3.3,
        "pre_harvest_ndvi": 0.78,
        "post_harvest_ndvi": 0.21,
        "ndmi_moisture": -0.14,
        "sar_vh_drop_db": 4.9,
        "temp_c": 31.0,
        "humidity_pct": 38.0,
        "wind_kmh": 9.2,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 7.0,
        "district_burn_rate": 0.76,
        "permission_status": "agreed",
        "in_route_queue": 1,
        "preferred_date": None,
        "call_notes": "Agreed — clear anytime from Thursday morning.",
    },
    {
        "field_code": "HR-FTB-322",
        "khasra_no": "29//14",
        "farmer_name": "Mahender Singh Bishnoi",
        "phone": "+91 94160 53841",
        "village": "Tohana",
        "district": "Fatehabad (HR)",
        "lat": 29.7110,
        "lng": 75.9040,
        "acreage": 13.5,
        "crop_variety": "Pusa-44",
        "days_since_harvest": 3.6,
        "pre_harvest_ndvi": 0.80,
        "post_harvest_ndvi": 0.20,
        "ndmi_moisture": -0.18,
        "sar_vh_drop_db": 5.5,
        "temp_c": 32.0,
        "humidity_pct": 33.0,
        "wind_kmh": 10.6,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 5.0,
        "district_burn_rate": 0.79,
        "permission_status": "uncontacted",
        "in_route_queue": 0,
        "preferred_date": None,
        "call_notes": "",
    },
    {
        "field_code": "HR-AMB-329",
        "khasra_no": "12//4/2",
        "farmer_name": "Baldev Singh Saini",
        "phone": "+91 98126 70419",
        "village": "Shahabad",
        "district": "Kurukshetra (HR)",
        "lat": 30.1680,
        "lng": 76.8690,
        "acreage": 8.0,
        "crop_variety": "PR-121",
        "days_since_harvest": 2.3,
        "pre_harvest_ndvi": 0.74,
        "post_harvest_ndvi": 0.26,
        "ndmi_moisture": -0.05,
        "sar_vh_drop_db": 4.2,
        "temp_c": 29.6,
        "humidity_pct": 44.0,
        "wind_kmh": 7.8,
        "rain_last_72h_mm": 0.0,
        "days_to_wheat_deadline": 10.0,
        "district_burn_rate": 0.61,
        "permission_status": "agreed",
        "in_route_queue": 1,
        "preferred_date": None,
        "call_notes": "Agreed — near Shahabad Markanda sugar mill road.",
    },
]

SEED_MACHINES = [
    {
        "name": "Super SMS + Square Baler #1",
        "operator_name": "Ranjit Singh (Fleet Lead)",
        "depot_name": "Ludhiana Gill Road Hub (PB)",
        "depot_lat": 30.8620,
        "depot_lng": 75.8570,
        "acres_per_hour": 2.6,
        "shift_hours": 10.0,
        "travel_speed_kmh": 26.0,
        "setup_minutes": 20.0,
    },
    {
        "name": "Heavy Rake + Round Baler #2",
        "operator_name": "Mandeep Kumar",
        "depot_name": "Khanna GT Road Yard (PB)",
        "depot_lat": 30.7050,
        "depot_lng": 76.2210,
        "acres_per_hour": 3.1,
        "shift_hours": 10.5,
        "travel_speed_kmh": 28.0,
        "setup_minutes": 18.0,
    },
    {
        "name": "Super SMS + Square Baler #3",
        "operator_name": "Vikram Dahiya (Haryana Lead)",
        "depot_name": "Karnal NH-44 Hub (HR)",
        "depot_lat": 29.6857,
        "depot_lng": 76.9905,
        "acres_per_hour": 2.8,
        "shift_hours": 10.5,
        "travel_speed_kmh": 28.0,
        "setup_minutes": 18.0,
    },
]


def _build_ndvi_history(pre_ndvi: float, post_ndvi: float, days_since: float) -> list[dict[str, Any]]:
    """Create a 5-point Sentinel-2 NDVI trajectory showing greenery drop at harvest."""
    return [
        {"label": "-20d", "ndvi": round(min(0.86, pre_ndvi + 0.03), 2)},
        {"label": "-15d", "ndvi": round(pre_ndvi, 2)},
        {"label": "-10d", "ndvi": round(max(0.55, pre_ndvi - 0.04), 2)},
        {
            "label": f"-{max(1, int(round(days_since)))}d (Cut)",
            "ndvi": round(post_ndvi + 0.05, 2),
        },
        {"label": "Latest", "ndvi": round(post_ndvi, 2)},
    ]


def _compute_prediction_fields(row_data: dict[str, Any]) -> dict[str, Any]:
    ndvi_drop = round(
        float(row_data["pre_harvest_ndvi"]) - float(row_data["post_harvest_ndvi"]), 3
    )
    pred = predictor.predict(
        {
            "days_since_harvest": row_data["days_since_harvest"],
            "ndvi_drop": ndvi_drop,
            "post_harvest_ndvi": row_data["post_harvest_ndvi"],
            "ndmi_moisture": row_data["ndmi_moisture"],
            "sar_vh_drop_db": row_data["sar_vh_drop_db"],
            "temp_c": row_data["temp_c"],
            "humidity_pct": row_data["humidity_pct"],
            "wind_kmh": row_data["wind_kmh"],
            "rain_last_72h_mm": row_data["rain_last_72h_mm"],
            "days_to_wheat_deadline": row_data["days_to_wheat_deadline"],
            "district_burn_rate": row_data["district_burn_rate"],
            "acreage": row_data["acreage"],
        }
    )
    return {
        "ndvi_drop": ndvi_drop,
        "predicted_hours_to_burn": pred.predicted_hours_to_burn,
        "lower_bound_hours": pred.lower_bound_hours,
        "upper_bound_hours": pred.upper_bound_hours,
        "priority_score": pred.priority_score,
        "urgency_tier": pred.urgency_tier,
        "burn_probability_72h": pred.burn_probability_72h,
        "risk_drivers": json.dumps(pred.risk_drivers),
    }


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS fields (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            field_code TEXT UNIQUE NOT NULL,
            khasra_no TEXT NOT NULL,
            farmer_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            village TEXT NOT NULL,
            district TEXT NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            polygon_json TEXT NOT NULL,
            acreage REAL NOT NULL,
            crop_variety TEXT NOT NULL,
            days_since_harvest REAL NOT NULL,
            pre_harvest_ndvi REAL NOT NULL,
            post_harvest_ndvi REAL NOT NULL,
            ndvi_drop REAL NOT NULL,
            ndvi_history_json TEXT NOT NULL,
            ndmi_moisture REAL NOT NULL,
            sar_vh_drop_db REAL NOT NULL,
            temp_c REAL NOT NULL,
            humidity_pct REAL NOT NULL,
            wind_kmh REAL NOT NULL,
            rain_last_72h_mm REAL NOT NULL,
            days_to_wheat_deadline REAL NOT NULL,
            district_burn_rate REAL NOT NULL,
            predicted_hours_to_burn REAL NOT NULL,
            lower_bound_hours REAL NOT NULL,
            upper_bound_hours REAL NOT NULL,
            priority_score INTEGER NOT NULL,
            urgency_tier TEXT NOT NULL,
            burn_probability_72h REAL NOT NULL,
            risk_drivers TEXT NOT NULL,
            permission_status TEXT NOT NULL DEFAULT 'uncontacted',
            in_route_queue INTEGER NOT NULL DEFAULT 0,
            preferred_date TEXT,
            call_notes TEXT NOT NULL DEFAULT '',
            completed_at TEXT,
            updated_at TEXT NOT NULL
        )
        """
    )

    # Safe migration if upgrading an existing ember.db
    existing_cols = {r[1] for r in cur.execute("PRAGMA table_info(fields)").fetchall()}
    if "completed_at" not in existing_cols:
        cur.execute("ALTER TABLE fields ADD COLUMN completed_at TEXT")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS machines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            operator_name TEXT NOT NULL,
            depot_name TEXT NOT NULL,
            depot_lat REAL NOT NULL,
            depot_lng REAL NOT NULL,
            acres_per_hour REAL NOT NULL,
            shift_hours REAL NOT NULL,
            travel_speed_kmh REAL NOT NULL,
            setup_minutes REAL NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS call_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            field_id INTEGER NOT NULL,
            outcome TEXT NOT NULL,
            notes TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (field_id) REFERENCES fields(id)
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS published_routes (
            machine_id INTEGER PRIMARY KEY,
            machine_name TEXT NOT NULL,
            plan_json TEXT NOT NULL,
            published_at TEXT NOT NULL
        )
        """
    )

    # Seed if empty
    count = cur.execute("SELECT COUNT(*) FROM fields").fetchone()[0]
    if count == 0:
        now_iso = datetime.now(timezone.utc).isoformat()
        for f in SEED_FIELDS:
            pred_vals = _compute_prediction_fields(f)
            polygon = _make_parcel_polygon(f["lat"], f["lng"], f["acreage"])
            ndvi_hist = _build_ndvi_history(
                f["pre_harvest_ndvi"], f["post_harvest_ndvi"], f["days_since_harvest"]
            )
            cur.execute(
                """
                INSERT INTO fields (
                    field_code, khasra_no, farmer_name, phone, village, district,
                    lat, lng, polygon_json, acreage, crop_variety,
                    days_since_harvest, pre_harvest_ndvi, post_harvest_ndvi, ndvi_drop,
                    ndvi_history_json, ndmi_moisture, sar_vh_drop_db,
                    temp_c, humidity_pct, wind_kmh, rain_last_72h_mm,
                    days_to_wheat_deadline, district_burn_rate,
                    predicted_hours_to_burn, lower_bound_hours, upper_bound_hours,
                    priority_score, urgency_tier, burn_probability_72h, risk_drivers,
                    permission_status, in_route_queue, preferred_date, call_notes, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    f["field_code"],
                    f["khasra_no"],
                    f["farmer_name"],
                    f["phone"],
                    f["village"],
                    f["district"],
                    f["lat"],
                    f["lng"],
                    json.dumps(polygon),
                    f["acreage"],
                    f["crop_variety"],
                    f["days_since_harvest"],
                    f["pre_harvest_ndvi"],
                    f["post_harvest_ndvi"],
                    pred_vals["ndvi_drop"],
                    json.dumps(ndvi_hist),
                    f["ndmi_moisture"],
                    f["sar_vh_drop_db"],
                    f["temp_c"],
                    f["humidity_pct"],
                    f["wind_kmh"],
                    f["rain_last_72h_mm"],
                    f["days_to_wheat_deadline"],
                    f["district_burn_rate"],
                    pred_vals["predicted_hours_to_burn"],
                    pred_vals["lower_bound_hours"],
                    pred_vals["upper_bound_hours"],
                    pred_vals["priority_score"],
                    pred_vals["urgency_tier"],
                    pred_vals["burn_probability_72h"],
                    pred_vals["risk_drivers"],
                    f["permission_status"],
                    f["in_route_queue"],
                    f["preferred_date"],
                    f["call_notes"],
                    now_iso,
                ),
            )

    m_count = cur.execute("SELECT COUNT(*) FROM machines").fetchone()[0]
    if m_count == 0:
        for m in SEED_MACHINES:
            cur.execute(
                """
                INSERT INTO machines (
                    name, operator_name, depot_name, depot_lat, depot_lng,
                    acres_per_hour, shift_hours, travel_speed_kmh, setup_minutes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    m["name"],
                    m["operator_name"],
                    m["depot_name"],
                    m["depot_lat"],
                    m["depot_lng"],
                    m["acres_per_hour"],
                    m["shift_hours"],
                    m["travel_speed_kmh"],
                    m["setup_minutes"],
                ),
            )

    conn.commit()
    conn.close()


def _row_to_field(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["polygon"] = json.loads(d.pop("polygon_json"))
    d["ndvi_history"] = json.loads(d.pop("ndvi_history_json"))
    d["risk_drivers"] = json.loads(d["risk_drivers"])
    d["in_route_queue"] = bool(d["in_route_queue"])
    return d


def list_fields() -> list[dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM fields ORDER BY priority_score DESC, predicted_hours_to_burn ASC"
    ).fetchall()
    conn.close()
    return [_row_to_field(r) for r in rows]


def get_field(field_id: int) -> dict[str, Any] | None:
    conn = get_conn()
    row = conn.execute("SELECT * FROM fields WHERE id = ?", (field_id,)).fetchone()
    if not row:
        conn.close()
        return None
    logs = conn.execute(
        "SELECT * FROM call_logs WHERE field_id = ? ORDER BY id DESC LIMIT 10",
        (field_id,),
    ).fetchall()
    conn.close()
    field = _row_to_field(row)
    field["call_logs"] = [dict(l) for l in logs]
    return field


URGENCY_OVERRIDE_MAP = {
    "CRITICAL": (24.0, 96, "CRITICAL"),
    "HIGH": (60.0, 74, "HIGH"),
    "MEDIUM": (110.0, 42, "MEDIUM"),
    "LOW": (168.0, 18, "LOW"),
}


def update_field_permission(
    field_id: int,
    permission_status: str,
    in_route_queue: bool | None = None,
    preferred_date: str | None = None,
    call_notes: str | None = None,
    urgency_override: str | None = None,
) -> dict[str, Any] | None:
    conn = get_conn()
    row = conn.execute("SELECT * FROM fields WHERE id = ?", (field_id,)).fetchone()
    if not row:
        conn.close()
        return None

    now_iso = datetime.now(timezone.utc).isoformat()
    next_queue = (
        int(in_route_queue)
        if in_route_queue is not None
        else (1 if permission_status == "agreed" else 0)
    )
    next_notes = call_notes if call_notes is not None else row["call_notes"]
    next_pref = preferred_date if preferred_date is not None else row["preferred_date"]
    if next_pref == "":
        next_pref = None

    next_hours = float(row["predicted_hours_to_burn"])
    next_priority = int(row["priority_score"])
    next_tier = str(row["urgency_tier"])
    if urgency_override and urgency_override in URGENCY_OVERRIDE_MAP:
        next_hours, next_priority, next_tier = URGENCY_OVERRIDE_MAP[urgency_override]

    conn.execute(
        """
        UPDATE fields
        SET permission_status = ?, in_route_queue = ?, preferred_date = ?,
            call_notes = ?, predicted_hours_to_burn = ?, priority_score = ?,
            urgency_tier = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            permission_status,
            next_queue,
            next_pref,
            next_notes,
            next_hours,
            next_priority,
            next_tier,
            now_iso,
            field_id,
        ),
    )
    conn.execute(
        "INSERT INTO call_logs (field_id, outcome, notes, created_at) VALUES (?, ?, ?, ?)",
        (field_id, permission_status, next_notes or f"Status set to {permission_status}", now_iso),
    )
    conn.commit()
    conn.close()
    return get_field(field_id)


def list_machines() -> list[dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM machines ORDER BY id ASC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_machine(machine_id: int) -> dict[str, Any] | None:
    conn = get_conn()
    row = conn.execute("SELECT * FROM machines WHERE id = ?", (machine_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def refresh_predictions_with_weather(weather: dict[str, Any]) -> int:
    """Re-score all fields using the latest weather and trained ML model."""
    conn = get_conn()
    rows = conn.execute("SELECT * FROM fields").fetchall()
    now_iso = datetime.now(timezone.utc).isoformat()
    updated = 0
    for r in rows:
        d = dict(r)
        # Blend live regional weather with micro-local parcel variance
        d["temp_c"] = round(0.6 * float(weather["temp_c"]) + 0.4 * float(d["temp_c"]), 1)
        d["humidity_pct"] = round(
            0.6 * float(weather["humidity_pct"]) + 0.4 * float(d["humidity_pct"]), 1
        )
        d["wind_kmh"] = round(
            0.6 * float(weather["wind_kmh"]) + 0.4 * float(d["wind_kmh"]), 1
        )
        d["rain_last_72h_mm"] = round(
            max(float(weather["rain_last_72h_mm"]), float(d["rain_last_72h_mm"]) * 0.5), 1
        )
        pred_vals = _compute_prediction_fields(d)
        conn.execute(
            """
            UPDATE fields
            SET temp_c = ?, humidity_pct = ?, wind_kmh = ?, rain_last_72h_mm = ?,
                predicted_hours_to_burn = ?, lower_bound_hours = ?, upper_bound_hours = ?,
                priority_score = ?, urgency_tier = ?, burn_probability_72h = ?,
                risk_drivers = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                d["temp_c"],
                d["humidity_pct"],
                d["wind_kmh"],
                d["rain_last_72h_mm"],
                pred_vals["predicted_hours_to_burn"],
                pred_vals["lower_bound_hours"],
                pred_vals["upper_bound_hours"],
                pred_vals["priority_score"],
                pred_vals["urgency_tier"],
                pred_vals["burn_probability_72h"],
                pred_vals["risk_drivers"],
                now_iso,
                d["id"],
            ),
        )
        updated += 1
    conn.commit()
    conn.close()
    return updated


def save_published_route(machine_id: int, machine_name: str, plan: dict[str, Any]) -> dict[str, Any]:
    """Persist an approved multi-day route so drivers on phones can immediately open Today's Route."""
    conn = get_conn()
    now_iso = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT INTO published_routes (machine_id, machine_name, plan_json, published_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(machine_id) DO UPDATE SET
            machine_name = excluded.machine_name,
            plan_json = excluded.plan_json,
            published_at = excluded.published_at
        """,
        (machine_id, machine_name, json.dumps(plan), now_iso),
    )
    conn.commit()
    conn.close()
    return {"machine_id": machine_id, "machine_name": machine_name, "published_at": now_iso, "plan": plan}


def list_published_routes() -> list[dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT machine_id, machine_name, plan_json, published_at FROM published_routes ORDER BY published_at DESC"
    ).fetchall()
    conn.close()
    return [
        {
            "machine_id": r["machine_id"],
            "machine_name": r["machine_name"],
            "published_at": r["published_at"],
            "plan": json.loads(r["plan_json"]),
        }
        for r in rows
    ]


def mark_field_completed(field_id: int, completed: bool = True) -> dict[str, Any] | None:
    """Mark a field as cut/cleared by the driver on their phone."""
    conn = get_conn()
    row = conn.execute("SELECT * FROM fields WHERE id = ?", (field_id,)).fetchone()
    if not row:
        conn.close()
        return None
    now_iso = datetime.now(timezone.utc).isoformat()
    comp_val = now_iso if completed else None
    conn.execute(
        "UPDATE fields SET completed_at = ?, updated_at = ? WHERE id = ?",
        (comp_val, now_iso, field_id),
    )
    conn.commit()
    conn.close()
    return get_field(field_id)


def import_farmers_csv(csv_text: str) -> dict[str, Any]:
    """
    Import a machinery company's real farmer list from CSV and score each parcel
    with the 16-feature AI burn-window predictor.

    Expected columns (case-insensitive):
      farmer_name, phone, village, district, lat, lng, acreage
    Optional columns:
      field_code, khasra_no, crop_variety, days_since_harvest, permission_status
    """
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        raise ValueError("CSV file is empty or missing header row.")

    conn = get_conn()
    now_iso = datetime.now(timezone.utc).isoformat()
    inserted = 0
    errors: list[str] = []

    for idx, raw in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        try:
            farmer_name = row.get("farmer_name") or row.get("name")
            phone = row.get("phone") or row.get("mobile") or "+91 98000 00000"
            village = row.get("village") or "Unknown"
            district = row.get("district") or "Punjab"
            lat = float(row["lat"])
            lng = float(row["lng"])
            acreage = float(row.get("acreage") or row.get("acres") or 6.0)
            if not farmer_name:
                raise ValueError("Missing farmer_name")

            prefix = "HR" if "hr" in district.lower() or "haryana" in district.lower() or lat < 30.25 else "PB"
            field_code = row.get("field_code") or f"{prefix}-CSV-{int(datetime.now(timezone.utc).timestamp()) % 10000}-{idx}"
            khasra_no = row.get("khasra_no") or f"{10 + idx}//{(idx % 19) + 1}"
            crop_variety = row.get("crop_variety") or "Pusa-44"
            days_since = float(row.get("days_since_harvest") or 2.8)
            perm = row.get("permission_status") or "uncontacted"
            if perm not in {"uncontacted", "called", "agreed", "declined"}:
                perm = "uncontacted"

            feat_row = {
                "days_since_harvest": days_since,
                "pre_harvest_ndvi": 0.76,
                "post_harvest_ndvi": 0.23,
                "ndmi_moisture": -0.12,
                "sar_vh_drop_db": 4.8,
                "temp_c": 30.5,
                "humidity_pct": 40.0,
                "wind_kmh": 8.8,
                "rain_last_72h_mm": 0.0,
                "days_to_wheat_deadline": 7.0,
                "district_burn_rate": 0.74,
                "acreage": acreage,
            }
            pred_vals = _compute_prediction_fields(feat_row)
            polygon = _make_parcel_polygon(lat, lng, acreage)
            ndvi_hist = _build_ndvi_history(0.76, 0.23, days_since)

            conn.execute(
                """
                INSERT OR REPLACE INTO fields (
                    field_code, khasra_no, farmer_name, phone, village, district,
                    lat, lng, polygon_json, acreage, crop_variety,
                    days_since_harvest, pre_harvest_ndvi, post_harvest_ndvi, ndvi_drop,
                    ndvi_history_json, ndmi_moisture, sar_vh_drop_db,
                    temp_c, humidity_pct, wind_kmh, rain_last_72h_mm,
                    days_to_wheat_deadline, district_burn_rate,
                    predicted_hours_to_burn, lower_bound_hours, upper_bound_hours,
                    priority_score, urgency_tier, burn_probability_72h, risk_drivers,
                    permission_status, in_route_queue, preferred_date, call_notes,
                    completed_at, updated_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    field_code, khasra_no, farmer_name, phone, village, district,
                    lat, lng, json.dumps(polygon), acreage, crop_variety,
                    days_since, 0.76, 0.23, pred_vals["ndvi_drop"],
                    json.dumps(ndvi_hist), -0.12, 4.8,
                    30.5, 40.0, 8.8, 0.0, 7.0, 0.74,
                    pred_vals["predicted_hours_to_burn"],
                    pred_vals["lower_bound_hours"],
                    pred_vals["upper_bound_hours"],
                    pred_vals["priority_score"],
                    pred_vals["urgency_tier"],
                    pred_vals["burn_probability_72h"],
                    pred_vals["risk_drivers"],
                    perm, 1 if perm == "agreed" else 0, None, "", None, now_iso,
                ),
            )
            inserted += 1
        except Exception as exc:
            errors.append(f"Row {idx}: {exc}")

    conn.commit()
    conn.close()
    return {"imported_count": inserted, "errors": errors[:10]}


