/* EMBER — Map-First Harvest Prediction, Landowner Outreach & Multi-Day Routing */

const state = {
  fields: [],
  machines: [],
  aiStatus: null,
  routePlan: null,
  activeView: "map", // "map" | "routes" | "ai"
  activeFilter: "all",
  searchQuery: "",
  selectedFieldId: null,
  selectedDayIdx: 0,
  showFirms: true,
  baseLayer: "sat",
  lang: "en",
};

const I18N = {
  en: {
    subtitle: "North India Harvest & Fleet AI · Punjab Belt",
    tab_map: "Map & Priority",
    tab_routes: "Route Optimizer",
    tab_ai: "AI & Satellites",
    kpi_critical: "Critical <48h",
    kpi_agreed: "Agreed",
    kpi_acres: "Tracked Acres",
    queue_title: "Predicted Burn Priority Queue",
    queue_desc: "Harvested fields ranked by AI time-to-burn. Click any farm to call landowner & schedule.",
    route_title: "Multi-Day Route Optimizer",
    route_desc: "Algorithm assigns confirmed farms to optimal days & stop order, then launches Google Maps.",
  },
  hi: {
    subtitle: "उत्तर भारत पराली कटाई एवं फ्लीट AI · पंजाब",
    tab_map: "मानचित्र व प्राथमिकता",
    tab_routes: "रूट ऑप्टिमाइज़र",
    tab_ai: "AI व सैटेलाइट",
    kpi_critical: "अति आवश्यक <48h",
    kpi_agreed: "सहमति प्राप्त",
    kpi_acres: "कुल एकड़",
    queue_title: "अनुमानित पराली प्राथमिकता सूची",
    queue_desc: "कटाई के बाद AI अनुमान के अनुसार खेतों की सूची। किसान को कॉल करने के लिए खेत चुनें।",
    route_title: "मल्टी-डे रूट ऑप्टिमाइज़र",
    route_desc: "एल्गोरिद्म हर खेत का दिन व क्रम तय करता है और Google Maps नेविगेशन खोलता है।",
  },
  pa: {
    subtitle: "ਉੱਤਰੀ ਭਾਰਤ ਪਰਾਲੀ ਕਟਾਈ ਤੇ ਫਲੀਟ AI · ਪੰਜਾਬ",
    tab_map: "ਨਕਸ਼ਾ ਅਤੇ ਤਰਜੀਹ",
    tab_routes: "ਰੂਟ ਆਪਟੀਮਾਈਜ਼ਰ",
    tab_ai: "AI ਅਤੇ ਸੈਟੇਲਾਈਟ",
    kpi_critical: "ਬਹੁਤ ਜ਼ਰੂਰੀ <48h",
    kpi_agreed: "ਸਹਿਮਤੀ ਮਿਲੀ",
    kpi_acres: "ਕੁੱਲ ਏਕੜ",
    queue_title: "ਅਨੁਮਾਨਿਤ ਪਰਾਲੀ ਤਰਜੀਹ ਸੂਚੀ",
    queue_desc: "AI ਅਨੁਮਾਨ ਅਨੁਸਾਰ ਕੱਟੇ ਖੇਤਾਂ ਦੀ ਸੂਚੀ। ਕਿਸਾਨ ਨੂੰ ਕਾਲ ਕਰਨ ਲਈ ਖੇਤ ਚੁਣੋ।",
    route_title: "ਮਲਟੀ-ਡੇ ਰੂਟ ਆਪਟੀਮਾਈਜ਼ਰ",
    route_desc: "ਐਲਗੋਰਿਦਮ ਹਰ ਖੇਤ ਦਾ ਦਿਨ ਅਤੇ ਕ੍ਰਮ ਤੈਅ ਕਰਦਾ ਹੈ ਅਤੇ Google Maps ਖੋਲ੍ਹਦਾ ਹੈ।",
  },
};

const TIER_COLORS = {
  CRITICAL: "#c83e2b",
  HIGH: "#c96f08",
  MEDIUM: "#2d6a4f",
  LOW: "#476878",
};

let map;
let satTiles;
let streetTiles;
let fieldsLayer;
let firmsLayer;
let routeLayer;

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.remove("show"), 2800);
}

function formatHours(h) {
  if (h < 48) return `${Math.round(h)}h`;
  return `${(h / 24).toFixed(1)}d (${Math.round(h)}h)`;
}

function statusLabel(field) {
  if (field.permission_status === "agreed") {
    return field.in_route_queue ? "Agreed · In Route" : "Agreed";
  }
  if (field.permission_status === "called") return "Callback Later";
  if (field.permission_status === "declined") return "Declined";
  return "Needs Call";
}

/* ── Map Initialization ── */
function initMap() {
  map = L.map("map", {
    center: [30.785, 75.86],
    zoom: 11,
    zoomControl: false,
  });

  L.control.zoom({ position: "bottomright" }).addTo(map);

  satTiles = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    {
      maxZoom: 18,
      attribution: "Tiles &copy; Esri · ESA Sentinel-2 &amp; NASA FIRMS Overlay",
    }
  ).addTo(map);

  streetTiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: "&copy; OpenStreetMap contributors",
  });

  fieldsLayer = L.layerGroup().addTo(map);
  firmsLayer = L.layerGroup().addTo(map);
  routeLayer = L.layerGroup().addTo(map);
}

function renderMapFields() {
  fieldsLayer.clearLayers();
  for (const f of state.fields) {
    const isQueued = f.permission_status === "agreed" && f.in_route_queue;
    const isSelected = f.id === state.selectedFieldId;
    const fillColor = isQueued ? "#1d4ed8" : (TIER_COLORS[f.urgency_tier] || "#2d6a4f");

    const poly = L.polygon(f.polygon, {
      color: isSelected ? "#ffffff" : fillColor,
      weight: isSelected ? 3.5 : 2,
      fillColor,
      fillOpacity: isSelected ? 0.62 : 0.42,
    });

    poly.bindTooltip(
      `<strong>${f.field_code} · ${f.farmer_name}</strong><br/>` +
        `${f.village} (${f.acreage} ac) · ~${formatHours(f.predicted_hours_to_burn)} to burn<br/>` +
        `Priority ${f.priority_score}/100 · ${statusLabel(f)}`,
      { sticky: true, direction: "top" }
    );

    poly.on("click", () => selectField(f.id, false));
    poly.addTo(fieldsLayer);

    // Center priority badge dot so parcels remain clearly clickable even when zoomed out
    const dot = L.circleMarker([f.lat, f.lng], {
      radius: isSelected ? 8 : 6,
      color: "#ffffff",
      weight: 2,
      fillColor,
      fillOpacity: 0.95,
    });
    dot.on("click", () => selectField(f.id, false));
    dot.addTo(fieldsLayer);
  }
}

function renderFirmsHotspots() {
  firmsLayer.clearLayers();
  if (!state.showFirms || !state.aiStatus?.nasa_firms?.hotspots) return;

  for (const h of state.aiStatus.nasa_firms.hotspots) {
    const marker = L.circleMarker([h.lat, h.lng], {
      radius: 9,
      color: "#ffedd5",
      weight: 2,
      fillColor: "#ea580c",
      fillOpacity: 0.88,
    });
    marker.bindTooltip(
      `<strong>NASA FIRMS Active Fire</strong><br/>` +
        `${h.satellite} · ${h.acq_time_ist}<br/>` +
        `FRP: ${h.frp_mw} MW (${h.confidence})`,
      { direction: "top" }
    );
    marker.addTo(firmsLayer);
  }
}

function renderRouteOverlay() {
  routeLayer.clearLayers();
  if (state.activeView !== "routes" || !state.routePlan || !state.routePlan.days.length) {
    return;
  }

  const day = state.routePlan.days[state.selectedDayIdx] || state.routePlan.days[0];
  if (!day) return;

  // Draw route path polyline
  const line = L.polyline(day.polyline, {
    color: "#2563eb",
    weight: 4,
    opacity: 0.92,
    dashArray: "8, 6",
  });
  line.addTo(routeLayer);

  // Depot marker
  const m = state.routePlan.machine;
  const depotIcon = L.divIcon({
    className: "",
    html: `<div class="depot-marker-pin">HUB: ${m.depot_name}</div>`,
    iconSize: [140, 24],
    iconAnchor: [70, 12],
  });
  L.marker([m.depot_lat, m.depot_lng], { icon: depotIcon }).addTo(routeLayer);

  // Numbered stop markers (1, 2, 3...)
  for (const stop of day.stops) {
    const icon = L.divIcon({
      className: "",
      html: `<div class="route-marker-pin">${stop.stop_number}</div>`,
      iconSize: [28, 28],
      iconAnchor: [14, 14],
    });
    const mk = L.marker([stop.lat, stop.lng], { icon });
    mk.bindTooltip(
      `<strong>Stop #${stop.stop_number}: ${stop.farmer_name}</strong><br/>` +
        `${stop.village} · ETA ${stop.eta} · ${stop.acreage} ac (${stop.cutting_minutes}m)`,
      { direction: "top" }
    );
    mk.on("click", () => selectField(stop.field_id, false));
    mk.addTo(routeLayer);
  }

  const bounds = L.latLngBounds(day.polyline);
  map.fitBounds(bounds, { padding: [55, 55], maxZoom: 12 });
}

/* ── Priority Queue Rendering ── */
function getFilteredFields() {
  const q = state.searchQuery.trim().toLowerCase();
  return state.fields.filter((f) => {
    if (state.activeFilter === "CRITICAL" && f.urgency_tier !== "CRITICAL") return false;
    if (state.activeFilter === "uncontacted" && f.permission_status !== "uncontacted") return false;
    if (state.activeFilter === "agreed" && f.permission_status !== "agreed") return false;
    if (q) {
      const hay = `${f.field_code} ${f.farmer_name} ${f.village} ${f.district} ${f.phone}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function renderQueue() {
  const list = document.getElementById("queueList");
  const filtered = getFilteredFields();

  if (!filtered.length) {
    list.innerHTML = `<div style="padding:20px;text-align:center;color:var(--ink-muted);font-size:13px">No farms match this filter.</div>`;
    return;
  }

  list.innerHTML = filtered
    .map((f) => {
      const selectedCls = f.id === state.selectedFieldId ? "selected" : "";
      const urgentCls = f.urgency_tier === "CRITICAL" ? "urgent" : "";
      return `
        <article class="field-card ${selectedCls}" data-id="${f.id}">
          <div class="field-card-top">
            <span class="field-code">${f.field_code} · P${f.priority_score}</span>
            <span class="badge ${f.urgency_tier}">${f.urgency_tier}</span>
          </div>
          <h3 class="field-title">${f.farmer_name}</h3>
          <p class="field-meta">${f.village}, ${f.district} · ${f.acreage} ac · ${f.crop_variety}</p>
          <div class="field-card-bottom">
            <span class="burn-eta ${urgentCls}">Burn ETA: ~${formatHours(f.predicted_hours_to_burn)}</span>
            <span class="status-tag ${f.permission_status}">${statusLabel(f)}</span>
          </div>
        </article>
      `;
    })
    .join("");

  list.querySelectorAll(".field-card").forEach((card) => {
    card.addEventListener("click", () => {
      selectField(Number(card.dataset.id), true);
    });
  });
}

function renderTopKpis(summary) {
  document.getElementById("countAll").textContent = summary.total_fields;
  document.getElementById("countQueued").textContent = summary.in_route_queue_count;
  document.getElementById("kpiCritical").textContent = summary.critical_count;
  document.getElementById("kpiAgreed").textContent = summary.agreed_count;
  document.getElementById("kpiAcres").textContent = `${summary.total_acres} ac`;
}

/* ── Farm Detail & Permission Drawer ── */
function drawNdviChart(history) {
  const svg = document.getElementById("dNdviChart");
  if (!history || !history.length) {
    svg.innerHTML = "";
    return;
  }
  const w = 340;
  const h = 96;
  const padL = 36;
  const padR = 16;
  const padT = 18;
  const padB = 22;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const pts = history.map((pt, i) => {
    const x = padL + (i / (history.length - 1)) * plotW;
    const y = padT + (1 - Math.min(1, Math.max(0, pt.ndvi))) * plotH;
    return { x, y, ...pt };
  });

  const pathD = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");
  const areaD = `${pathD} L ${pts[pts.length - 1].x.toFixed(1)} ${(h - padB).toFixed(1)} L ${pts[0].x.toFixed(1)} ${(h - padB).toFixed(1)} Z`;

  svg.innerHTML = `
    <defs>
      <linearGradient id="ndviGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#2d6a4f" stop-opacity="0.32" />
        <stop offset="100%" stop-color="#c83e2b" stop-opacity="0.06" />
      </linearGradient>
    </defs>
    <line x1="${padL}" y1="${padT}" x2="${w - padR}" y2="${padT}" stroke="#e2ddd2" stroke-dasharray="3 3" />
    <line x1="${padL}" y1="${padT + plotH * 0.5}" x2="${w - padR}" y2="${padT + plotH * 0.5}" stroke="#e2ddd2" stroke-dasharray="3 3" />
    <line x1="${padL}" y1="${h - padB}" x2="${w - padR}" y2="${h - padB}" stroke="#cfc8b8" />
    <text x="2" y="${padT + 4}" font-size="9" fill="#767d75" font-family="JetBrains Mono">1.0</text>
    <text x="2" y="${padT + plotH * 0.5 + 3}" font-size="9" fill="#767d75" font-family="JetBrains Mono">0.5</text>
    <text x="2" y="${h - padB}" font-size="9" fill="#767d75" font-family="JetBrains Mono">0.0</text>
    <path d="${areaD}" fill="url(#ndviGrad)" />
    <path d="${pathD}" fill="none" stroke="#1e6042" stroke-width="2.2" />
    ${pts
      .map((p, idx) => {
        const isLow = p.ndvi < 0.35;
        const fill = isLow ? "#c83e2b" : "#1e6042";
        return `
          <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="4" fill="${fill}" stroke="#fff" stroke-width="1.5" />
          <text x="${p.x.toFixed(1)}" y="${(p.y - 7).toFixed(1)}" text-anchor="middle" font-size="9.5" font-weight="700" fill="${fill}" font-family="JetBrains Mono">${p.ndvi.toFixed(2)}</text>
          <text x="${p.x.toFixed(1)}" y="${h - 6}" text-anchor="middle" font-size="9" fill="#525852">${p.label}</text>
        `;
      })
      .join("")}
  `;
}

function selectField(fieldId, panMap = true) {
  state.selectedFieldId = fieldId;
  const f = state.fields.find((x) => x.id === fieldId);
  if (!f) return;

  if (panMap && map) {
    map.flyTo([f.lat, f.lng], 13, { duration: 0.55 });
  }

  document.getElementById("dFieldCode").textContent = `${f.field_code} · Khasra ${f.khasra_no}`;
  document.getElementById("dFarmerName").textContent = f.farmer_name;
  document.getElementById("dLocation").textContent = `${f.village}, ${f.district} · ${f.lat.toFixed(4)}°N, ${f.lng.toFixed(4)}°E`;

  const predBox = document.getElementById("dPredBox");
  predBox.className = `ai-prediction-box ${f.urgency_tier}`;
  document.getElementById("dPredHours").textContent = `~${formatHours(f.predicted_hours_to_burn)}`;

  const badge = document.getElementById("dUrgencyBadge");
  badge.className = `badge ${f.urgency_tier}`;
  badge.textContent = `${f.urgency_tier} · P${f.priority_score}`;

  document.getElementById("dPredRange").textContent =
    `80% confidence window: ${Math.round(f.lower_bound_hours)}–${Math.round(f.upper_bound_hours)} hrs · 72h burn risk ${Math.round(f.burn_probability_72h * 100)}%`;

  document.getElementById("dDrivers").innerHTML = f.risk_drivers
    .map((d) => `<li>${d}</li>`)
    .join("");

  document.getElementById("dPhone").textContent = f.phone;
  document.getElementById("dOwnerSub").textContent = `Registered landowner · ${f.village} (${f.khasra_no})`;
  document.getElementById("dCallLink").href = `tel:${f.phone.replace(/\s+/g, "")}`;

  document.getElementById("dPreferredDate").value = f.preferred_date || "";
  document.getElementById("dCallNotes").value = f.call_notes || "";

  const agreeBtn = document.getElementById("btnAgreeQueue");
  if (f.permission_status === "agreed" && f.in_route_queue) {
    agreeBtn.textContent = "✓ Update Agreed Farm in Route Queue";
  } else {
    agreeBtn.textContent = "✓ Farmer Agreed — Add to Route Optimizer";
  }

  drawNdviChart(f.ndvi_history);
  document.getElementById("dCropAcre").textContent = `${f.acreage} acres · ${f.crop_variety}`;
  document.getElementById("dHarvestDays").textContent = `${f.days_since_harvest.toFixed(1)} days ago (-${f.ndvi_drop.toFixed(2)} NDVI)`;
  document.getElementById("dNdmi").textContent = `${f.ndmi_moisture.toFixed(2)} (SAR -${f.sar_vh_drop_db.toFixed(1)} dB)`;
  document.getElementById("dWeather").textContent = `${f.temp_c}°C · ${f.humidity_pct}% RH`;

  document.getElementById("detailDrawer").classList.remove("hidden");
  renderQueue();
  renderMapFields();
}

async function savePermission(status, inRouteQueue) {
  if (!state.selectedFieldId) return;
  const preferredDate = document.getElementById("dPreferredDate").value || null;
  const callNotes = document.getElementById("dCallNotes").value.trim();

  try {
    const resp = await fetch(`/api/fields/${state.selectedFieldId}/permission`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        permission_status: status,
        in_route_queue: inRouteQueue,
        preferred_date: preferredDate,
        call_notes: callNotes,
      }),
    });
    if (!resp.ok) throw new Error("Failed to update permission");

    await loadFields();
    selectField(state.selectedFieldId, false);

    if (status === "agreed") {
      showToast("Farmer permission saved & added to Route Optimizer");
      // Automatically refresh route plan in background
      await optimizeRoutes(false);
    } else if (status === "called") {
      showToast("Callback logged for landowner");
    } else {
      showToast("Marked as declined & removed from route queue");
    }
  } catch (err) {
    showToast("Error saving update");
    console.error(err);
  }
}

/* ── Route Optimizer ── */
function renderMachinesDropdown() {
  const sel = document.getElementById("machineSelect");
  sel.innerHTML = state.machines
    .map((m) => `<option value="${m.id}">${m.name} (${m.depot_name})</option>`)
    .join("");

  if (state.machines.length) {
    document.getElementById("shiftHoursInput").value = state.machines[0].shift_hours;
    document.getElementById("acresHrInput").value = state.machines[0].acres_per_hour;
  }
}

async function optimizeRoutes(notify = true) {
  const machineId = Number(document.getElementById("machineSelect").value || 1);
  const shiftHours = Number(document.getElementById("shiftHoursInput").value || 10);
  const acresPerHour = Number(document.getElementById("acresHrInput").value || 2.6);

  try {
    const params = new URLSearchParams({
      machine_id: String(machineId),
      shift_hours: String(shiftHours),
      acres_per_hour: String(acresPerHour),
      horizon_days: "5",
    });
    const resp = await fetch(`/api/routes/optimize?${params.toString()}`);
    if (!resp.ok) throw new Error("Route optimization failed");
    state.routePlan = await resp.json();
    state.selectedDayIdx = 0;
    renderRoutePlan();
    renderRouteOverlay();
    if (notify) {
      showToast(
        `Optimized ${state.routePlan.summary.total_fields_scheduled} farms across ${state.routePlan.summary.days_used} day(s)`
      );
    }
  } catch (err) {
    console.error(err);
    showToast("Could not optimize route");
  }
}

function renderRoutePlan() {
  const plan = state.routePlan;
  const tabsEl = document.getElementById("dayTabs");
  const wrapEl = document.getElementById("dayStopsWrap");

  if (!plan || !plan.days.length) {
    document.getElementById("rsFields").textContent = "0";
    document.getElementById("rsDist").textContent = "0 km";
    document.getElementById("rsAcres").textContent = "0 ac";
    tabsEl.innerHTML = "";
    wrapEl.innerHTML = `
      <div style="padding:20px;text-align:center;color:var(--ink-muted);font-size:13px">
        No agreed farms in the route queue yet. Click any farm on the map, call the landowner, and mark <strong>Farmer Agreed</strong>.
      </div>
    `;
    return;
  }

  document.getElementById("rsFields").textContent = `${plan.summary.total_fields_scheduled} farms`;
  document.getElementById("rsDist").textContent = `${plan.summary.total_distance_km} km`;
  document.getElementById("rsAcres").textContent = `${plan.summary.total_acres} ac`;

  tabsEl.innerHTML = plan.days
    .map(
      (d, idx) => `
        <button class="day-tab ${idx === state.selectedDayIdx ? "active" : ""}" data-idx="${idx}">
          Day ${idx + 1} · ${d.day_label} (${d.stop_count})
        </button>
      `
    )
    .join("");

  tabsEl.querySelectorAll(".day-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.selectedDayIdx = Number(btn.dataset.idx);
      renderRoutePlan();
      renderRouteOverlay();
    });
  });

  const day = plan.days[state.selectedDayIdx] || plan.days[0];
  wrapEl.innerHTML = `
    <div class="day-banner">
      <div class="day-banner-row">
        <strong>${day.day_label} · ${day.shift_start} – ${day.shift_end}</strong>
        <span>${day.utilization_pct}% shift load</span>
      </div>
      <div class="day-banner-row">
        <span>${day.total_acres} acres · ${day.total_distance_km} km round-trip</span>
        <span>${plan.distance_source}</span>
      </div>
      <a class="btn btn-route btn-sm" href="${day.google_maps_url}" target="_blank" rel="noopener noreferrer">
        Open Day ${state.selectedDayIdx + 1} Route in Google Maps ↗
      </a>
    </div>
    ${day.stops
      .map(
        (s) => `
          <div class="stop-card" data-field-id="${s.field_id}">
            <div class="stop-num">${s.stop_number}</div>
            <div class="stop-body">
              <div class="stop-title">${s.farmer_name} · ${s.village}</div>
              <div class="stop-sub">${s.field_code} · ${s.acreage} ac · ${s.phone}</div>
              <div class="stop-timing">
                <span>ETA ${s.eta}</span>
                <span>Cut ${s.cutting_minutes}m</span>
                <span>+${s.leg_distance_km} km</span>
                <span style="color:${s.cleared_before_burn ? "var(--forest)" : "var(--critical)"}">
                  ${s.cleared_before_burn ? "✓ Before Burn" : "⚠ Tight Window"}
                </span>
              </div>
            </div>
          </div>
        `
      )
      .join("")}
  `;

  wrapEl.querySelectorAll(".stop-card").forEach((card) => {
    card.addEventListener("click", () => {
      selectField(Number(card.dataset.fieldId), true);
    });
  });
}

/* ── AI & Satellites View ── */
function renderAiView() {
  const ai = state.aiStatus;
  if (!ai) return;

  document.getElementById("aiR2").textContent = ai.model.r2_score;
  document.getElementById("aiMae").textContent = `±${ai.model.mae_hours} hrs`;
  document.getElementById("aiSamples").textContent = ai.model.training_samples.toLocaleString();
  document.getElementById("aiWeatherTemp").textContent = `${ai.weather.temp_c}°C · ${ai.weather.humidity_pct}%`;
  document.getElementById("aiWeatherSource").textContent = ai.weather.source;

  const entries = Object.entries(ai.feature_importances || {}).slice(0, 8);
  const maxImp = entries.length ? entries[0][1] : 1;
  document.getElementById("featureImportanceList").innerHTML = entries
    .map(([name, val]) => {
      const pct = Math.round((val / maxImp) * 100);
      return `
        <div class="imp-row">
          <span class="imp-label">${name}</span>
          <div class="imp-bar-bg"><div class="imp-bar-fill" style="width:${pct}%"></div></div>
          <span class="imp-val">${(val * 100).toFixed(1)}%</span>
        </div>
      `;
    })
    .join("");

  const ints = ai.integrations || {};
  document.getElementById("integrationList").innerHTML = Object.values(ints)
    .map(
      (item) => `
        <div class="source-item">
          <div class="source-head">
            <strong style="font-size:13px">${item.source}</strong>
            <span class="source-pill ${item.configured ? "live" : ""}">${item.mode}</span>
          </div>
          <div style="font-size:12px;color:var(--ink-secondary)">${item.note}</div>
        </div>
      `
    )
    .join("");
}

/* ── View Switching & Language ── */
function switchView(view) {
  state.activeView = view;

  document.querySelectorAll(".nav-tab").forEach((t) => {
    t.classList.toggle("active", t.dataset.view === view);
  });

  document.getElementById("prioritySidebar").classList.toggle("hidden-view", view !== "map");
  document.getElementById("routeSidebar").classList.toggle("hidden-view", view !== "routes");
  document.getElementById("mapStage").classList.toggle("hidden-view", view === "ai");
  document.getElementById("aiView").classList.toggle("hidden-view", view !== "ai");

  if (view === "routes") {
    document.getElementById("detailDrawer").classList.add("hidden");
    if (!state.routePlan) {
      optimizeRoutes(false);
    } else {
      renderRouteOverlay();
    }
  } else if (view === "map") {
    routeLayer.clearLayers();
  }

  if (view !== "ai" && map) {
    setTimeout(() => map.invalidateSize(), 60);
  }
}

function applyLanguage(lang) {
  state.lang = lang;
  const dict = I18N[lang] || I18N.en;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.dataset.i18n;
    if (dict[key]) el.textContent = dict[key];
  });
}

/* ── Data Loading ── */
async function loadFields() {
  const resp = await fetch("/api/fields");
  const data = await resp.json();
  state.fields = data.fields;
  renderTopKpis(data.summary);
  renderQueue();
  renderMapFields();
}

async function loadMachines() {
  const resp = await fetch("/api/machines");
  const data = await resp.json();
  state.machines = data.machines;
  renderMachinesDropdown();
}

async function loadAiStatus() {
  const resp = await fetch("/api/ai/status");
  state.aiStatus = await resp.json();
  renderFirmsHotspots();
  renderAiView();
}

/* ── Event Bindings ── */
function bindEvents() {
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  document.getElementById("langSelect").addEventListener("change", (e) => {
    applyLanguage(e.target.value);
  });

  document.getElementById("fieldSearch").addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    renderQueue();
  });

  document.querySelectorAll("#filterPills .pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll("#filterPills .pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      state.activeFilter = pill.dataset.filter;
      renderQueue();
    });
  });

  document.getElementById("closeDrawerBtn").addEventListener("click", () => {
    document.getElementById("detailDrawer").classList.add("hidden");
    state.selectedFieldId = null;
    renderQueue();
    renderMapFields();
  });

  document.getElementById("dCopyPhoneBtn").addEventListener("click", async () => {
    const phone = document.getElementById("dPhone").textContent;
    try {
      await navigator.clipboard.writeText(phone);
      showToast(`Copied ${phone}`);
    } catch {
      showToast(phone);
    }
  });

  document.getElementById("btnAgreeQueue").addEventListener("click", () => savePermission("agreed", true));
  document.getElementById("btnCallback").addEventListener("click", () => savePermission("called", false));
  document.getElementById("btnDeclined").addEventListener("click", () => savePermission("declined", false));

  document.getElementById("btnSatLayer").addEventListener("click", () => {
    if (state.baseLayer !== "sat") {
      map.removeLayer(streetTiles);
      satTiles.addTo(map);
      state.baseLayer = "sat";
      document.getElementById("btnSatLayer").classList.add("active");
      document.getElementById("btnStreetLayer").classList.remove("active");
    }
  });

  document.getElementById("btnStreetLayer").addEventListener("click", () => {
    if (state.baseLayer !== "street") {
      map.removeLayer(satTiles);
      streetTiles.addTo(map);
      state.baseLayer = "street";
      document.getElementById("btnStreetLayer").classList.add("active");
      document.getElementById("btnSatLayer").classList.remove("active");
    }
  });

  document.getElementById("btnFirmsLayer").addEventListener("click", () => {
    state.showFirms = !state.showFirms;
    document.getElementById("btnFirmsLayer").classList.toggle("active", state.showFirms);
    renderFirmsHotspots();
  });

  document.getElementById("machineSelect").addEventListener("change", (e) => {
    const m = state.machines.find((x) => x.id === Number(e.target.value));
    if (m) {
      document.getElementById("shiftHoursInput").value = m.shift_hours;
      document.getElementById("acresHrInput").value = m.acres_per_hour;
    }
  });

  document.getElementById("runOptimizeBtn").addEventListener("click", () => optimizeRoutes(true));

  document.getElementById("syncAiBtn").addEventListener("click", async () => {
    const btn = document.getElementById("syncAiBtn");
    btn.disabled = true;
    btn.textContent = "Syncing & Retraining...";
    try {
      const resp = await fetch("/api/ai/sync", { method: "POST" });
      const data = await resp.json();
      await Promise.all([loadFields(), loadAiStatus()]);
      showToast(`Rescored ${data.fields_rescored} farms (R² ${data.model.r2_score})`);
    } catch (err) {
      showToast("Sync failed");
      console.error(err);
    } finally {
      btn.disabled = false;
      btn.textContent = "Sync Satellites & Retrain AI";
    }
  });
}

/* ── Boot ── */
async function boot() {
  initMap();
  bindEvents();
  await Promise.all([loadFields(), loadMachines(), loadAiStatus()]);
}

boot();
