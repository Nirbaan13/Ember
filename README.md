# EMBER — Predictive Stubble Harvest & Fleet Routing AI

**EMBER** is an operations platform for agricultural machinery owners and straw-collection fleet operators in North India (Punjab, Haryana, Western UP).

Instead of reacting after fields are already on fire—when NASA VIIRS/MODIS afternoon overpasses (2:00–5:00 PM IST) miss evening burns—EMBER detects **when a paddy field is harvested**, predicts **how many hours remain before it is likely to be burnt**, lets operators **call the registered landowner for entry permission**, and runs a **multi-day priority-aware routing algorithm** with one-click **Google Maps turn-by-turn navigation**.

---

## End-to-End Workflow

1. **Satellite Harvest Detection (ESA Sentinel-2 & Sentinel-1)**
   - Monitors North India paddy parcels for sharp **NDVI greenery drops** (`>0.65 → <0.30`), **NDMI moisture decline**, and cloud-penetrating **Sentinel-1 SAR backscatter drops**.
2. **AI Burn-Window Prediction (`backend/ml_model.py`)**
   - A Gradient Boosted Trees ensemble (`GradientBoostingRegressor` + 15th/85th quantile uncertainty bounds) trained on historical harvest-to-burn cycles predicts **`hours_until_burn`** and a **0–100 Priority Score** (`CRITICAL <48h`, `HIGH 48–96h`, `MEDIUM`, `LOW`).
   - Uses historical **NASA FIRMS VIIRS 375m** fire timestamps as training labels alongside weather drying conditions (temperature, humidity, wind, 72h rainfall) and wheat-sowing deadline pressure.
3. **Interactive Satellite Map & Landowner Outreach (`frontend/`)**
   - Machinery owners view fields color-coded by urgency on real satellite imagery.
   - Clicking any farm opens its AI burn prediction, Sentinel-2 NDVI drop chart, registered landowner name, Khasra #, and **phone number** (`tel:` call + copy).
   - After calling, the operator marks **Farmer Agreed — Add to Route Optimizer** (with optional earliest date or *Auto-Algorithm*).
4. **Multi-Day Priority Route Optimizer & Google Maps Redirect (`backend/router_algo.py`)**
   - Automatically assigns each agreed farm to the optimal day (`Day 1`, `Day 2`, ...) so urgent fields are cleared **before** their predicted burn window while clustering nearby farms together.
   - Orders daily stops (`1 → 2 → 3 → ...`) using priority-weighted insertion + 2-opt local search.
   - Generates a direct multi-stop **Google Maps Directions URL** for each day's exact stop sequence.

---

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` in your browser.

---

## Connecting Your Free Google Cloud / NASA / ESA Accounts

Copy `.env.example` to `.env` and add any keys you have (EMBER runs out-of-the-box with calibrated Punjab/Haryana data and direct Google Maps links even without keys):

| Service | Free Tier / Setup | Env Variable |
|---|---|---|
| **NASA FIRMS** (Live fire hotspots & historical burn labels) | Free MAP_KEY at [firms.modaps.eosdis.nasa.gov](https://firms.modaps.eosdis.nasa.gov/api/area/) | `NASA_FIRMS_MAP_KEY` |
| **Google Maps Platform** (Live road distance matrix) | Free monthly credit on Google Cloud Console (enable *Distance Matrix API*) | `GOOGLE_MAPS_API_KEY` |
| **ESA Copernicus / Sentinel-2** | Free account at [dataspace.copernicus.eu](https://dataspace.copernicus.eu/) | `SENTINEL_CLIENT_ID`, `SENTINEL_CLIENT_SECRET` |
| **Google Earth Engine** (Sentinel-2/1 NDVI batch processing) | Free non-commercial/research project on Google Cloud | `GEE_PROJECT_ID` |
| **Open-Meteo Weather** | Live Punjab/Haryana weather (no key required) | Built-in |