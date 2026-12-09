/* EMBER | Operations Desk — Live Map, AI Burn Prediction, Landowner Call & Multi-Day Routing */

const state = {
  fields: [],
  machines: [],
  aiStatus: null,
  routePlan: null,
  publishedRoutes: [],
  activeView: "overview", // "overview" | "map" | "routes" | "driver" | "fleet" | "ai"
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
    nav_overview: "Overview",
    nav_map: "Live Map & Queue",
    nav_routes: "Route Optimizer",
    nav_fleet: "Fleet & Hubs",
    nav_ai: "AI & Satellites",
    hero_title: "From satellite harvest signals to confirmed field collection.",
    hero_desc:
      "EMBER watches ESA Sentinel-2 greenery drops across Punjab and Haryana, predicts how many hours remain before stubble burning, gives your team the registered landowner's phone number, and builds daily multi-stop routes straight into Google Maps.",
    sub_overview: "Review AI harvest signals, call landowners for entry permission, and dispatch daily routes.",
  },
  hi: {
    nav_overview: "अवलोकन",
    nav_map: "लाइव मैप व सूची",
    nav_routes: "रूट ऑप्टिमाइज़र",
    nav_fleet: "मशीन व हब",
    nav_ai: "AI व सैटेलाइट",
    hero_title: "सैटेलाइट कटाई संकेत से पक्की खेत कटाई और रूट प्लानिंग तक।",
    hero_desc:
      "EMBER पंजाब और हरियाणा में कटाई के बाद हरियाली में गिरावट देखता है, पराली जलने से पहले का समय अनुमानित करता है, किसान का फोन नंबर देता है और Google Maps के लिए दैनिक रूट बनाता है।",
    sub_overview: "AI प्राथमिकता देखें, किसान को कॉल करके अनुमति लें और दैनिक रूट भेजें।",
  },
  pa: {
    nav_overview: "ਸੰਖੇਪ",
    nav_map: "ਲਾਈਵ ਨਕਸ਼ਾ ਤੇ ਸੂਚੀ",
    nav_routes: "ਰੂਟ ਆਪਟੀਮਾਈਜ਼ਰ",
    nav_fleet: "ਮਸ਼ੀਨਾਂ ਤੇ ਹੱਬ",
    nav_ai: "AI ਅਤੇ ਸੈਟੇਲਾਈਟ",
    hero_title: "ਸੈਟੇਲਾਈਟ ਕਟਾਈ ਸੰਕੇਤ ਤੋਂ ਪੱਕੀ ਖੇਤ ਕਟਾਈ ਅਤੇ ਰੂਟ ਪਲਾਨਿੰਗ ਤੱਕ।",
    hero_desc:
      "EMBER ਪੰਜਾਬ ਅਤੇ ਹਰਿਆਣਾ ਵਿੱਚ ਕਟਾਈ ਤੋਂ ਬਾਅਦ ਹਰਿਆਲੀ ਦੀ ਗਿਰਾਵਟ ਵੇਖਦਾ ਹੈ, ਪਰਾਲੀ ਸੜਨ ਤੋਂ ਪਹਿਲਾਂ ਦਾ ਸਮਾਂ ਦੱਸਦਾ ਹੈ, ਕਿਸਾਨ ਦਾ ਫ਼ੋਨ ਨੰਬਰ ਦਿੰਦਾ ਹੈ ਅਤੇ Google Maps ਰੂਟ ਬਣਾਉਂਦਾ ਹੈ।",
    sub_overview: "AI ਤਰਜੀਹ ਵੇਖੋ, ਕਿਸਾਨ ਨੂੰ ਕਾਲ ਕਰਕੇ ਸਹਿਮਤੀ ਲਓ ਅਤੇ ਰੋਜ਼ਾਨਾ ਰੂਟ ਭੇਜੋ।",
  },
};

const VIEW_HEADERS = {
  overview: { crumb: "OVERVIEW", title: () => getTimeGreeting(), sub: "Review AI harvest signals, call landowners for entry permission, and dispatch daily routes." },
  map: { crumb: "LIVE MAP & PRIORITY", title: () => "Punjab & Haryana Satellite Priority Map", sub: "Click any farm polygon to view its NDVI drop, call the landowner, and add to your route queue." },
  routes: { crumb: "ROUTE OPTIMIZER", title: () => "Multi-Day Priority Route Planner", sub: "Algorithm assigns confirmed farms to optimal days and stop sequences, with direct Google Maps navigation." },
  driver: { crumb: "DRIVER · TODAY'S ROUTE", title: () => "Today's Route (Driver Phone View)", sub: "Tap once to start Google Maps turn-by-turn navigation for today's confirmed farms." },
  fleet: { crumb: "FLEET & HUBS", title: () => "Machinery Fleet & Regional Hubs", sub: "Active combine/baler units across Punjab and Haryana hubs." },
  ai: { crumb: "AI & SATELLITES", title: () => "AI Burn-Window Model & Satellite Pipeline", sub: "Evaluation matrix, feature importances, and zero-ongoing-cost satellite & routing stack." },
};

const TIER_COLORS = {
  CRITICAL: "#c83e2b",
  HIGH: "#c96f08",
  MEDIUM: "#216342",
  LOW: "#446575",
};

let map;
let satTiles;
let streetTiles;
let fieldsLayer;
let firmsLayer;
let routeLayer;

function getTimeGreeting() {
  const hr = new Date().getHours();
  if (hr < 12) return "Good morning, Operations team";
  if (hr < 17) return "Good afternoon, Operations team";
  return "Good evening, Operations team";
}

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
    center: [30.38, 76.15],
    zoom: 9,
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
  if (!fieldsLayer) return;
  fieldsLayer.clearLayers();
  for (const f of state.fields) {
    const isQueued = f.permission_status === "agreed" && f.in_route_queue;
    const isSelected = f.id === state.selectedFieldId;
    const fillColor = isQueued ? "#1d4ed8" : (TIER_COLORS[f.urgency_tier] || "#216342");

    const poly = L.polygon(f.polygon, {
      color: isSelected ? "#ffffff" : fillColor,
      weight: isSelected ? 3.5 : 2,
      fillColor,
      fillOpacity: isSelected ? 0.65 : 0.44,
    });

    poly.bindTooltip(
      `<strong>${f.field_code} · ${f.farmer_name}</strong><br/>` +
        `${f.village}, ${f.district} (${f.acreage} ac) · ~${formatHours(f.predicted_hours_to_burn)} to burn<br/>` +
        `Priority ${f.priority_score}/100 · ${statusLabel(f)}`,
      { sticky: true, direction: "top" }
    );

    poly.on("click", () => selectField(f.id, false));
    poly.addTo(fieldsLayer);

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
  if (!firmsLayer) return;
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
      `<strong>NASA FIRMS Active Fire</strong><br/>${h.satellite} · ${h.acq_time_ist}<br/>FRP: ${h.frp_mw} MW`,
      { direction: "top" }
    );
    marker.addTo(firmsLayer);
  }
}

function renderRouteOverlay() {
  if (!routeLayer) return;
  routeLayer.clearLayers();
  if (state.activeView !== "routes" || !state.routePlan || !state.routePlan.days.length) return;

  const day = state.routePlan.days[state.selectedDayIdx] || state.routePlan.days[0];
  if (!day) return;

  L.polyline(day.polyline, {
    color: "#2563eb",
    weight: 4,
    opacity: 0.92,
    dashArray: "8, 6",
  }).addTo(routeLayer);

  const m = state.routePlan.machine;
  const depotIcon = L.divIcon({
    className: "",
    html: `<div class="depot-marker-pin">HUB: ${m.depot_name}</div>`,
    iconSize: [160, 24],
    iconAnchor: [80, 12],
  });
  L.marker([m.depot_lat, m.depot_lng], { icon: depotIcon }).addTo(routeLayer);

  for (const stop of day.stops) {
    const icon = L.divIcon({
      className: "",
      html: `<div class="route-marker-pin">${stop.stop_number}</div>`,
      iconSize: [28, 28],
      iconAnchor: [14, 14],
    });
    const mk = L.marker([stop.lat, stop.lng], { icon });
    mk.bindTooltip(
      `<strong>Stop #${stop.stop_number}: ${stop.farmer_name}</strong><br/>${stop.village} · ETA ${stop.eta} · ${stop.acreage} ac`,
      { direction: "top" }
    );
    mk.on("click", () => selectField(stop.field_id, false));
    mk.addTo(routeLayer);
  }

  map.fitBounds(L.latLngBounds(day.polyline), { padding: [55, 55], maxZoom: 12 });
}

/* ── Overview Page Rendering ── */
function renderOverview(summary) {
  document.getElementById("countAll").textContent = summary.total_fields;
  document.getElementById("countQueued").textContent = summary.in_route_queue_count;
  document.getElementById("countMachines").textContent = state.machines.length;

  document.getElementById("ovCritical").textContent = summary.critical_count;
  document.getElementById("ovAgreed").textContent = summary.agreed_count;
  document.getElementById("ovAcres").textContent = `${summary.total_acres} ac`;
  const clearedEl = document.getElementById("ovCleared");
  if (clearedEl) {
    clearedEl.textContent = summary.completed_count ?? 0;
    document.getElementById("ovClearedAcres").textContent = `${summary.completed_acres ?? 0} acres cut & verified`;
  }

  const urgentUncontacted = state.fields
    .filter((f) => f.permission_status === "uncontacted" || f.permission_status === "called")
    .slice(0, 6);

  const tbody = document.getElementById("ovUrgentRows");
  if (!urgentUncontacted.length) {
    tbody.innerHTML = `<tr><td colspan="4" style="text-align:center;color:var(--ink-muted);padding:18px">All tracked farms have been contacted!</td></tr>`;
    return;
  }

  tbody.innerHTML = urgentUncontacted
    .map(
      (f) => `
        <tr>
          <td>
            <strong>${f.farmer_name}</strong><br/>
            <span class="field-code">${f.field_code} · ${f.acreage} ac</span>
          </td>
          <td>${f.village}, ${f.district}</td>
          <td>
            <span class="badge ${f.urgency_tier}">${f.urgency_tier}</span>
            <span class="burn-eta" style="margin-left:5px">~${formatHours(f.predicted_hours_to_burn)}</span>
          </td>
          <td>
            <button class="btn btn-pine btn-sm ov-call-btn" data-id="${f.id}">Call &amp; Review →</button>
          </td>
        </tr>
      `
    )
    .join("");

  tbody.querySelectorAll(".ov-call-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.id);
      switchView("map");
      setTimeout(() => selectField(id, true), 120);
    });
  });
}

/* ── Priority Queue Rendering ── */
function getFilteredFields() {
  const q = state.searchQuery.trim().toLowerCase();
  return state.fields.filter((f) => {
    if (state.activeFilter === "CRITICAL" && f.urgency_tier !== "CRITICAL") return false;
    if (state.activeFilter === "uncontacted" && f.permission_status !== "uncontacted") return false;
    if (state.activeFilter === "agreed" && f.permission_status !== "agreed") return false;
    if (state.activeFilter === "PB" && !f.field_code.startsWith("PB")) return false;
    if (state.activeFilter === "HR" && !f.field_code.startsWith("HR")) return false;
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
    card.addEventListener("click", () => selectField(Number(card.dataset.id), true));
  });
}

/* ── Farm Detail & Permission Drawer ── */
function drawNdviChart(history) {
  const svg = document.getElementById("dNdviChart");
  if (!history || !history.length) { svg.innerHTML = ""; return; }
  const w = 340, h = 96, padL = 36, padR = 16, padT = 18, padB = 22;
  const plotW = w - padL - padR, plotH = h - padT - padB;

  const pts = history.map((pt, i) => ({
    x: padL + (i / (history.length - 1)) * plotW,
    y: padT + (1 - Math.min(1, Math.max(0, pt.ndvi))) * plotH,
    ...pt,
  }));

  const pathD = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");
  const areaD = `${pathD} L ${pts[pts.length - 1].x.toFixed(1)} ${(h - padB).toFixed(1)} L ${pts[0].x.toFixed(1)} ${(h - padB).toFixed(1)} Z`;

  svg.innerHTML = `
    <defs>
      <linearGradient id="ndviGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#216342" stop-opacity="0.30" />
        <stop offset="100%" stop-color="#c83e2b" stop-opacity="0.06" />
      </linearGradient>
    </defs>
    <line x1="${padL}" y1="${padT}" x2="${w - padR}" y2="${padT}" stroke="#e4e6dc" stroke-dasharray="3 3" />
    <line x1="${padL}" y1="${padT + plotH * 0.5}" x2="${w - padR}" y2="${padT + plotH * 0.5}" stroke="#e4e6dc" stroke-dasharray="3 3" />
    <line x1="${padL}" y1="${h - padB}" x2="${w - padR}" y2="${h - padB}" stroke="#cdd2c5" />
    <text x="4" y="${padT + 4}" font-size="9.5" fill="#758177" font-family="JetBrains Mono">1.0</text>
    <text x="4" y="${padT + plotH * 0.5 + 3}" font-size="9.5" fill="#758177" font-family="JetBrains Mono">0.5</text>
    <text x="4" y="${h - padB}" font-size="9.5" fill="#758177" font-family="JetBrains Mono">0.0</text>
    <path d="${areaD}" fill="url(#ndviGrad)" />
    <path d="${pathD}" fill="none" stroke="#173f2f" stroke-width="2.2" />
    ${pts
      .map((p) => {
        const fill = p.ndvi < 0.35 ? "#c83e2b" : "#173f2f";
        return `
          <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="4" fill="${fill}" stroke="#fff" stroke-width="1.5" />
          <text x="${p.x.toFixed(1)}" y="${(p.y - 7).toFixed(1)}" text-anchor="middle" font-size="9.5" font-weight="700" fill="${fill}" font-family="JetBrains Mono">${p.ndvi.toFixed(2)}</text>
          <text x="${p.x.toFixed(1)}" y="${h - 6}" text-anchor="middle" font-size="9" fill="#536459">${p.label}</text>
        `;
      })
      .join("")}
  `;
}

function selectField(fieldId, panMap = true) {
  state.selectedFieldId = fieldId;
  const f = state.fields.find((x) => x.id === fieldId);
  if (!f) return;

  if (panMap && map) map.flyTo([f.lat, f.lng], 12, { duration: 0.55 });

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
    `80% confidence: ${Math.round(f.lower_bound_hours)}–${Math.round(f.upper_bound_hours)} hrs · 72h risk ${Math.round(f.burn_probability_72h * 100)}%`;

  document.getElementById("dDrivers").innerHTML = f.risk_drivers.map((d) => `<li>${d}</li>`).join("");
  document.getElementById("dPhone").textContent = f.phone;
  document.getElementById("dOwnerSub").textContent = `Registered landowner · ${f.village} (${f.khasra_no})`;
  document.getElementById("dCallLink").href = `tel:${f.phone.replace(/\s+/g, "")}`;
  document.getElementById("dUrgencyOverride").value = "";
  document.getElementById("dPreferredDate").value = f.preferred_date || "";
  document.getElementById("dCallNotes").value = f.call_notes || "";

  document.getElementById("btnAgreeQueue").textContent =
    f.permission_status === "agreed" && f.in_route_queue
      ? "✓ Update Agreed Farm in Route Queue"
      : "✓ Farmer Agreed — Add to Route Optimizer";

  drawNdviChart(f.ndvi_history);
  document.getElementById("dCropAcre").textContent = `${f.acreage} acres · ${f.crop_variety}`;
  document.getElementById("dHarvestDays").textContent = `${f.days_since_harvest.toFixed(1)}d ago (-${f.ndvi_drop.toFixed(2)} NDVI)`;
  document.getElementById("dNdmi").textContent = `${f.ndmi_moisture.toFixed(2)} (SAR -${f.sar_vh_drop_db.toFixed(1)} dB)`;
  document.getElementById("dWeather").textContent = `${f.temp_c}°C · ${f.humidity_pct}% RH`;

  document.getElementById("detailDrawer").classList.remove("hidden");
  renderQueue();
  renderMapFields();
}

async function savePermission(status, inRouteQueue) {
  if (!state.selectedFieldId) return;
  try {
    const resp = await fetch(`/api/fields/${state.selectedFieldId}/permission`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        permission_status: status,
        in_route_queue: inRouteQueue,
        preferred_date: document.getElementById("dPreferredDate").value || null,
        call_notes: document.getElementById("dCallNotes").value.trim(),
        urgency_override: document.getElementById("dUrgencyOverride").value || null,
      }),
    });
    if (!resp.ok) throw new Error("Failed");
    await loadFields();
    selectField(state.selectedFieldId, false);
    if (status === "agreed") {
      showToast("Farmer agreed & added to Route Optimizer");
      await optimizeRoutes(false);
    } else if (status === "called") {
      showToast("Callback logged for landowner");
    } else {
      showToast("Marked declined & removed from route queue");
    }
  } catch {
    showToast("Could not save update");
  }
}

/* ── Route Optimizer & Fleet ── */
function renderMachines() {
  const sel = document.getElementById("machineSelect");
  sel.innerHTML = state.machines
    .map((m) => `<option value="${m.id}">${m.name} (${m.depot_name})</option>`)
    .join("");
  if (state.machines.length) {
    document.getElementById("shiftHoursInput").value = state.machines[0].shift_hours;
    document.getElementById("acresHrInput").value = state.machines[0].acres_per_hour;
  }

  const grid = document.getElementById("fleetGrid");
  grid.innerHTML = state.machines
    .map(
      (m) => `
        <article class="fleet-card">
          <div>
            <span class="field-code">HUB · ${m.depot_name}</span>
            <h3>${m.name}</h3>
            <div class="field-meta" style="margin:0">Operator: ${m.operator_name}</div>
          </div>
          <div class="kv-grid">
            <div class="kv-item"><small>Shift Capacity</small><strong>${m.shift_hours} hrs/day</strong></div>
            <div class="kv-item"><small>Cutting Speed</small><strong>${m.acres_per_hour} acres/hr</strong></div>
            <div class="kv-item"><small>Travel Speed</small><strong>${m.travel_speed_kmh} km/hr</strong></div>
            <div class="kv-item"><small>Hub Coordinates</small><strong>${m.depot_lat.toFixed(3)}°N, ${m.depot_lng.toFixed(3)}°E</strong></div>
          </div>
          <button class="btn btn-pine btn-sm fleet-plan-btn" data-machine-id="${m.id}">
            Plan Optimal Route for This Machine →
          </button>
        </article>
      `
    )
    .join("");

  grid.querySelectorAll(".fleet-plan-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mid = Number(btn.dataset.machineId);
      const m = state.machines.find((x) => x.id === mid);
      document.getElementById("machineSelect").value = String(mid);
      if (m) {
        document.getElementById("shiftHoursInput").value = m.shift_hours;
        document.getElementById("acresHrInput").value = m.acres_per_hour;
      }
      switchView("routes");
      optimizeRoutes(true);
    });
  });
}

async function optimizeRoutes(notify = true) {
  const params = new URLSearchParams({
    machine_id: String(document.getElementById("machineSelect").value || 1),
    shift_hours: String(document.getElementById("shiftHoursInput").value || 10),
    acres_per_hour: String(document.getElementById("acresHrInput").value || 2.6),
    horizon_days: "5",
  });
  try {
    const resp = await fetch(`/api/routes/optimize?${params.toString()}`);
    if (!resp.ok) throw new Error("Failed");
    state.routePlan = await resp.json();
    state.selectedDayIdx = 0;
    renderRoutePlan();
    renderRouteOverlay();
    if (notify) {
      showToast(`Scheduled ${state.routePlan.summary.total_fields_scheduled} farms across ${state.routePlan.summary.days_used} day(s)`);
    }
  } catch {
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
    wrapEl.innerHTML = `<div style="padding:20px;text-align:center;color:var(--ink-muted);font-size:13px">Mark farms as Agreed on the Map to schedule them here.</div>`;
    return;
  }

  document.getElementById("rsFields").textContent = `${plan.summary.total_fields_scheduled} farms`;
  document.getElementById("rsDist").textContent = `${plan.summary.total_distance_km} km`;
  document.getElementById("rsAcres").textContent = `${plan.summary.total_acres} ac`;

  tabsEl.innerHTML = plan.days
    .map(
      (d, idx) =>
        `<button class="day-tab ${idx === state.selectedDayIdx ? "active" : ""}" data-idx="${idx}">Day ${idx + 1} · ${d.day_label} (${d.stop_count})</button>`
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
  const waLines = [
    `EMBER Route — ${day.day_label} (${plan.machine.name})`,
    `Start: ${plan.machine.depot_name} at ${day.shift_start}`,
    ...day.stops.map(
      (s) => `${s.stop_number}. ${s.farmer_name} (${s.village}) - ${s.acreage} ac - ETA ${s.eta} - Tel: ${s.phone}`
    ),
    ``,
    `Open Full Turn-by-Turn Route in Google Maps:`,
    day.google_maps_url,
  ].join("\n");
  const waUrl = `https://wa.me/?text=${encodeURIComponent(waLines)}`;

  wrapEl.innerHTML = `
    <div class="day-banner">
      <div class="day-banner-row"><strong>${day.day_label} · ${day.shift_start} – ${day.shift_end}</strong><span>${day.utilization_pct}% shift</span></div>
      <div class="day-banner-row"><span>${day.total_acres} acres · ${day.total_distance_km} km</span><span>${plan.distance_source}</span></div>
      <a class="btn btn-route btn-sm" href="${day.google_maps_url}" target="_blank" rel="noopener noreferrer">Open Day ${state.selectedDayIdx + 1} in Google Maps ↗</a>
      <div class="action-row">
        <a class="btn btn-pine btn-sm" href="${waUrl}" target="_blank" rel="noopener noreferrer">Send to Driver (WhatsApp)</a>
        <button class="btn btn-outline btn-sm" id="copyGmapsBtn" type="button">Copy Maps Link</button>
      </div>
    </div>
    ${day.stops
      .map(
        (s) => `
          <div class="stop-card" data-field-id="${s.field_id}">
            <div class="stop-num">${s.stop_number}</div>
            <div>
              <div class="stop-title">${s.farmer_name} · ${s.village}</div>
              <div class="stop-sub">${s.field_code} · ${s.acreage} ac · ${s.phone}</div>
              <div class="stop-timing">
                <span>ETA ${s.eta}</span><span>Cut ${s.cutting_minutes}m</span><span>+${s.leg_distance_km} km</span>
              </div>
            </div>
          </div>
        `
      )
      .join("")}
  `;

  const copyBtn = document.getElementById("copyGmapsBtn");
  if (copyBtn) {
    copyBtn.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(day.google_maps_url); } catch {}
      showToast("Google Maps route link copied — paste to driver's phone!");
    });
  }

  wrapEl.querySelectorAll(".stop-card").forEach((card) => {
    card.addEventListener("click", () => selectField(Number(card.dataset.fieldId), true));
  });
}

/* ── AI & Satellites View ── */
function renderAiView() {
  const ai = state.aiStatus;
  if (!ai) return;
  const m = ai.model;

  document.getElementById("aiR2").textContent = `${m.cv5_r2_mean ?? m.r2_score} / ${m.r2_score}`;
  document.getElementById("aiMae").textContent = `±${m.mae_hours}h / ±${m.rmse_hours ?? "—"}h`;
  document.getElementById("aiCoverage").textContent = `${m.interval_coverage_pct ?? 85}% within 80% CI`;
  document.getElementById("aiCritF1").textContent = m.critical_f1 ?? "—";
  document.getElementById("aiCritPR").textContent = `Precision ${m.critical_precision ?? "—"} · Recall ${m.critical_recall ?? "—"}`;
  document.getElementById("aiWeatherTemp").textContent = `${ai.weather.temp_c}°C · ${ai.weather.humidity_pct}%`;
  document.getElementById("aiWeatherSource").textContent = ai.weather.source;

  if (m.confusion_matrix) {
    const { labels, matrix } = m.confusion_matrix;
    document.getElementById("confusionMatrixWrap").innerHTML = `
      <table class="cm-table">
        <thead>
          <tr><th>Actual \\ Pred</th>${labels.map((l) => `<th>${l}</th>`).join("")}</tr>
        </thead>
        <tbody>
          ${matrix
            .map(
              (row, i) =>
                `<tr><th>${labels[i]}</th>${row
                  .map((v, j) => `<td class="${i === j ? "cm-diag" : ""}">${v}</td>`)
                  .join("")}</tr>`
            )
            .join("")}
        </tbody>
      </table>
    `;
  }

  const entries = Object.entries(ai.feature_importances || {}).slice(0, 7);
  const maxImp = entries.length ? entries[0][1] : 1;
  document.getElementById("featureImportanceList").innerHTML = entries
    .map(
      ([name, val]) => `
        <div class="imp-row">
          <span class="imp-label">${name}</span>
          <div class="imp-bar-bg"><div class="imp-bar-fill" style="width:${Math.round((val / maxImp) * 100)}%"></div></div>
          <span class="imp-val">${(val * 100).toFixed(1)}%</span>
        </div>
      `
    )
    .join("");

  document.getElementById("integrationList").innerHTML = Object.values(ai.integrations || {})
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

/* ── Driver Today's Route (Phone View) ── */
async function publishCurrentRoute() {
  const payload = {
    machine_id: Number(document.getElementById("machineSelect").value || 1),
    shift_hours: Number(document.getElementById("shiftHoursInput").value || 10),
    acres_per_hour: Number(document.getElementById("acresHrInput").value || 2.6),
    horizon_days: 5,
  };
  try {
    const resp = await fetch("/api/routes/publish", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) throw new Error("Failed");
    await loadPublishedRoutes();
    showToast("Route published! Drivers can now open 'Today's Route' on their phone.");
  } catch {
    showToast("Could not publish route");
  }
}

async function loadPublishedRoutes() {
  try {
    const resp = await fetch("/api/routes/published");
    const data = await resp.json();
    state.publishedRoutes = data.routes || [];
    renderDriverView();
  } catch {}
}

function renderDriverView() {
  const rSel = document.getElementById("driverRouteSelect");
  const dSel = document.getElementById("driverDaySelect");
  const listEl = document.getElementById("drvStopsList");
  const goBtn = document.getElementById("drvGmapsBtn");
  if (!state.publishedRoutes.length) {
    listEl.innerHTML = `<div class="panel" style="text-align:center;color:var(--ink-muted)">No published route yet. Create & publish a route from Route Optimizer.</div>`;
    return;
  }

  const prevR = Number(rSel.value || 0);
  rSel.innerHTML = state.publishedRoutes
    .map((r, i) => `<option value="${i}">${r.machine_name}</option>`)
    .join("");
  const rIdx = prevR < state.publishedRoutes.length ? prevR : 0;
  rSel.value = String(rIdx);

  const rec = state.publishedRoutes[rIdx];
  const days = rec.plan.days || [];
  const prevD = Number(dSel.value || 0);
  dSel.innerHTML = days
    .map((d, i) => `<option value="${i}">Day ${i + 1} · ${d.day_label} (${d.stop_count} stops)</option>`)
    .join("");
  const dIdx = prevD < days.length ? prevD : 0;
  dSel.value = String(dIdx);

  const day = days[dIdx];
  if (!day) {
    listEl.innerHTML = `<div class="panel">No stops scheduled for this machine yet.</div>`;
    return;
  }

  document.getElementById("drvTitle").textContent = `${day.day_label} · ${day.stop_count} Farms (${day.total_acres} ac)`;
  document.getElementById("drvSub").textContent = `${rec.plan.machine.depot_name} · ${day.shift_start} – ${day.shift_end} · ${day.total_distance_km} km total`;
  goBtn.href = day.google_maps_url;

  const completedMap = new Map(state.fields.map((f) => [f.id, Boolean(f.completed_at)]));
  const doneCount = day.stops.filter((s) => completedMap.get(s.field_id)).length;
  const doneAcres = day.stops
    .filter((s) => completedMap.get(s.field_id))
    .reduce((sum, s) => sum + Number(s.acreage || 0), 0);

  const progEl = document.getElementById("drvProgress");
  if (progEl) {
    progEl.innerHTML = `<span>Today's Progress: ${doneCount} / ${day.stops.length} Farms Cut</span><span>${doneAcres.toFixed(1)} / ${day.total_acres} acres cleared</span>`;
  }

  listEl.innerHTML = day.stops
    .map((s) => {
      const isDone = completedMap.get(s.field_id);
      return `
        <article class="driver-stop-card ${isDone ? "done" : ""}">
          <div class="driver-stop-left">
            <div class="stop-num">${isDone ? "✓" : s.stop_number}</div>
            <div>
              <div class="stop-title">${s.farmer_name} · ${s.village}</div>
              <div class="stop-sub">${s.field_code} · ${s.acreage} acres · ETA ${s.eta} (${s.cutting_minutes}m)</div>
              <div class="stop-timing"><span>${s.phone}</span><span>+${s.leg_distance_km} km</span></div>
            </div>
          </div>
          <div class="driver-stop-actions">
            <a class="btn btn-ember btn-sm" href="tel:${s.phone.replace(/\s+/g, "")}">Call</a>
            <button class="btn ${isDone ? "btn-outline" : "btn-pine"} btn-sm drv-done-btn" data-id="${s.field_id}" data-done="${isDone ? "1" : "0"}">
              ${isDone ? "✓ Completed" : "Mark Cut Done"}
            </button>
          </div>
        </article>
      `;
    })
    .join("");

  listEl.querySelectorAll(".drv-done-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const fid = Number(btn.dataset.id);
      const nextDone = btn.dataset.done !== "1";
      try {
        const resp = await fetch(`/api/fields/${fid}/complete`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ completed: nextDone }),
        });
        if (!resp.ok) throw new Error("Failed");
        await loadFields();
        renderDriverView();
        showToast(nextDone ? "Field marked Cut & Cleared! Operations Desk updated." : "Marked back as pending");
      } catch {
        showToast("Could not update stop status");
      }
    });
  });
}

/* ── CSV Farmer Import ── */
function downloadSampleCsv() {
  const sample = [
    "farmer_name,phone,village,district,khasra_no,lat,lng,acreage,crop_variety,days_since_harvest,permission_status",
    "Gurmukh Singh Gill,+91 98140 12345,Khanna,Ludhiana (PB),45//12,30.7120,76.2150,9.5,Pusa-44,3.4,agreed",
    "Rameshwar Dalal,+91 94161 54321,Gharaunda,Karnal (HR),21//8,29.5410,76.9680,11.0,PR-126,3.1,uncontacted",
  ].join("\n");
  const blob = new Blob([sample], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "ember_farmers_template.csv";
  a.click();
  URL.revokeObjectURL(url);
}

async function submitFarmerCsv() {
  const fileInput = document.getElementById("csvFileInput");
  const file = fileInput.files?.[0];
  if (!file) {
    showToast("Please choose a .csv file first");
    return;
  }
  const csvText = await file.text();
  try {
    const resp = await fetch("/api/fields/import-csv", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ csv_text: csvText }),
    });
    if (!resp.ok) throw new Error("Import failed");
    const res = await resp.json();
    document.getElementById("csvModal").classList.add("hidden-view");
    fileInput.value = "";
    await loadFields();
    showToast(`Imported & AI-scored ${res.imported_count} farmer parcels!`);
  } catch {
    showToast("CSV import failed — check column headers");
  }
}

/* ── View Switching ── */
function switchView(view) {
  state.activeView = view;
  document.querySelectorAll(".rail-btn, .mob-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === view);
  });

  const hdr = VIEW_HEADERS[view] || VIEW_HEADERS.overview;
  document.getElementById("crumbLabel").textContent = hdr.crumb;
  document.getElementById("pageGreeting").textContent = hdr.title();
  document.getElementById("pageSub").textContent = hdr.sub;

  document.getElementById("viewOverview").classList.toggle("active", view === "overview");
  document.getElementById("viewMapWorkspace").classList.toggle("active", view === "map" || view === "routes");
  document.getElementById("viewDriver").classList.toggle("active", view === "driver");
  document.getElementById("viewFleet").classList.toggle("active", view === "fleet");
  document.getElementById("viewAi").classList.toggle("active", view === "ai");

  document.getElementById("prioritySidebar").classList.toggle("hidden-view", view !== "map");
  document.getElementById("routeSidebar").classList.toggle("hidden-view", view !== "routes");

  if (view === "driver") {
    loadPublishedRoutes();
  }

  if (view === "map" || view === "routes") {
    if (!map) {
      initMap();
      renderMapFields();
      renderFirmsHotspots();
    }
    setTimeout(() => {
      map.invalidateSize();
      if (view === "routes") {
        document.getElementById("detailDrawer").classList.add("hidden");
        if (!state.routePlan) optimizeRoutes(false);
        else renderRouteOverlay();
      } else {
        routeLayer.clearLayers();
      }
    }, 60);
  }
}

function applyLanguage(lang) {
  state.lang = lang;
  const dict = I18N[lang] || I18N.en;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    if (dict[el.dataset.i18n]) el.textContent = dict[el.dataset.i18n];
  });
}

/* ── Load Data ── */
async function loadFields() {
  const resp = await fetch("/api/fields");
  const data = await resp.json();
  state.fields = data.fields;
  renderOverview(data.summary);
  renderQueue();
  renderMapFields();
}

async function loadMachines() {
  const resp = await fetch("/api/machines");
  const data = await resp.json();
  state.machines = data.machines;
  renderMachines();
}

async function loadAiStatus() {
  const resp = await fetch("/api/ai/status");
  state.aiStatus = await resp.json();
  renderFirmsHotspots();
  renderAiView();
}

/* ── Bind Events ── */
function bindEvents() {
  document.querySelectorAll(".rail-btn, .mob-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });
  document.getElementById("brandHome").addEventListener("click", (e) => {
    e.preventDefault();
    switchView("overview");
  });
  document.getElementById("heroOpenMap").addEventListener("click", () => switchView("map"));
  document.getElementById("heroOpenRoutes").addEventListener("click", () => switchView("routes"));
  document.getElementById("ovViewAllBtn").addEventListener("click", () => switchView("map"));

  document.getElementById("publishRouteBtn").addEventListener("click", () => publishCurrentRoute());
  document.getElementById("driverRouteSelect").addEventListener("change", () => renderDriverView());
  document.getElementById("driverDaySelect").addEventListener("change", () => renderDriverView());

  document.getElementById("openCsvModalBtn").addEventListener("click", () => {
    document.getElementById("csvModal").classList.remove("hidden-view");
  });
  document.getElementById("closeCsvModal").addEventListener("click", () => {
    document.getElementById("csvModal").classList.add("hidden-view");
  });
  document.getElementById("downloadSampleCsvBtn").addEventListener("click", () => downloadSampleCsv());
  document.getElementById("uploadCsvSubmitBtn").addEventListener("click", () => submitFarmerCsv());

  document.getElementById("langSelect").addEventListener("change", (e) => applyLanguage(e.target.value));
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
    try { await navigator.clipboard.writeText(phone); } catch {}
    showToast(`Copied ${phone}`);
  });

  document.getElementById("btnAgreeQueue").addEventListener("click", () => savePermission("agreed", true));
  document.getElementById("btnCallback").addEventListener("click", () => savePermission("called", false));
  document.getElementById("btnDeclined").addEventListener("click", () => savePermission("declined", false));

  document.getElementById("btnSatLayer").addEventListener("click", () => {
    if (map && state.baseLayer !== "sat") {
      map.removeLayer(streetTiles);
      satTiles.addTo(map);
      state.baseLayer = "sat";
      document.getElementById("btnSatLayer").classList.add("active");
      document.getElementById("btnStreetLayer").classList.remove("active");
    }
  });

  document.getElementById("btnStreetLayer").addEventListener("click", () => {
    if (map && state.baseLayer !== "street") {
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
    } catch {
      showToast("Sync failed");
    } finally {
      btn.disabled = false;
      btn.textContent = "Sync Satellites & Retrain AI";
    }
  });
}

async function boot() {
  document.getElementById("pageGreeting").textContent = getTimeGreeting();
  bindEvents();
  await loadMachines();
  await Promise.all([loadFields(), loadAiStatus()]);
}

boot();
