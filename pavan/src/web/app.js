/**
 * Jaunt Navigation — Interactive Comparison Dashboard
 * Dynamic OpenRouteService (ORS) + 3D Elevation-Aware Pedestrian Routing
 */

// Global State
let map;
let elevationChart;
let currentComparison = null;
let currentSingleRoute = null;
let crosshairMarker = null;

let originCoord = null;
let destCoord = null;
let pickingMode = null; // 'from' | 'to' | null
let surfaceLookupSequence = { origin: 0, destination: 0 };
let selectedBaselineOptions = null;
let scenarioSequence = 0;
let routeSequence = 0;
let preferElevated = true;
const endpointSearchControls = {};

// OSM names, geocoding labels and external directions are untrusted text.
function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[char]));
}

let routeLayers = {
  elevated: null,
  standard: null,
  markers: []
};

let appConfig = null;
let customOrsKey = localStorage.getItem('jaunt_ors_key') || '';

function createRouteRequestId() {
  return globalThis.crypto?.randomUUID?.() || `route-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
}

function logRouteTrace(step, details) {
  console.info(`[Jaunt route trace] ${step}`, details);
}

function validateRouteEndpoints() {
  const endpoints = [
    ['origin', originCoord],
    ['destination', destCoord],
  ];
  const issues = [];
  for (const [name, coord] of endpoints) {
    if (!coord || !Number.isFinite(coord.lat) || !Number.isFinite(coord.lon)) {
      issues.push(`${name} must have numeric latitude and longitude`);
    } else if (coord.lat < -90 || coord.lat > 90 || coord.lon < -180 || coord.lon > 180) {
      issues.push(`${name} is outside valid latitude/longitude bounds`);
    }
  }
  if (issues.length) {
    const coordinateOnly = (coord) => coord ? { lat: coord.lat, lon: coord.lon } : null;
    logRouteTrace('endpoint_validation_failed', {
      issues,
      origin: coordinateOnly(originCoord),
      destination: coordinateOnly(destCoord),
    });
    showRouteAlert(`Invalid route values: ${issues.join('; ')}`);
    return false;
  }
  logRouteTrace('endpoint_validation_passed', {
    origin: { lat: originCoord.lat, lon: originCoord.lon },
    destination: { lat: destCoord.lat, lon: destCoord.lon },
  });
  return true;
}

function formatApiError(detail) {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => {
      const path = Array.isArray(item.loc) ? item.loc.join('.') : 'request';
      return `${path}: ${item.msg || 'invalid value'}`;
    }).join('; ');
  }
  return detail ? JSON.stringify(detail) : 'Request failed';
}

function formatRouteApiFailure(status, detail, accessible) {
  const message = `HTTP ${status}: ${formatApiError(detail)}`;
  if (status === 503 && accessible && /step-free|step free/i.test(String(detail))) {
    return `${message} A step-free route needs a connected local path or a configured ORS API key; the public fallback cannot guarantee accessibility.`;
  }
  if (status === 503 && accessible && /no connected local walking route/i.test(String(detail))) {
    return `${message} Configure an ORS API key for live step-free routing beyond the loaded local graph.`;
  }
  if (status !== 422 || !/snap limit/i.test(String(detail)) || /selected surface/i.test(String(detail))) {
    return message;
  }
  if (accessible) {
    return `${message} This point is outside the loaded local graph. Step-free routing beyond it requires a configured ORS API key.`;
  }
  return `${message} This point is outside the loaded local graph. Switch the routing engine to OpenRouteService for broader coverage.`;
}

function markScenarioCustom(reason) {
  selectedBaselineOptions = null;
  scenarioSequence += 1;
  routeSequence += 1;
  const selected = document.querySelector('#scenario-buttons button[aria-selected="true"]');
  if (!selected) return;

  document.querySelectorAll('#scenario-buttons button').forEach((button) => {
    button.className = 'px-2.5 py-1 rounded-lg border font-medium transition text-xs whitespace-nowrap flex items-center gap-1.5 cursor-pointer bg-slate-700/70 hover:bg-slate-700 border-slate-600 text-slate-300';
    button.setAttribute('aria-selected', 'false');
  });
  document.getElementById('scenario-title').textContent = 'Custom Route';
  document.getElementById('scenario-category').textContent = 'Manual';
  document.getElementById('scenario-desc').textContent = 'Endpoints or routing options have been changed manually; benchmark scenario expectations no longer apply.';
  document.getElementById('diff-text').textContent = 'Auto resolves each endpoint against the loaded graph. Check route diagnostics for the selected surfaces and snap distances.';
  logRouteTrace('scenario_changed_to_custom', { reason });
}

function updateRoutingModeOptions() {
  const modeSelect = document.getElementById('select-mode');
  const accessibleControl = document.getElementById('check-accessible');
  const orsOption = Array.from(modeSelect.options).find((option) => option.value === 'openrouteservice');
  const notice = document.getElementById('routing-mode-notice');
  const orsKeyAvailable = Boolean(appConfig?.has_ors_key || customOrsKey.trim());
  const stepFreeNeedsKey = accessibleControl.checked && !orsKeyAvailable;

  orsOption.disabled = stepFreeNeedsKey;
  orsOption.textContent = stepFreeNeedsKey
    ? 'OpenRouteService (ORS key required for step-free)'
    : 'OpenRouteService (Live ORS)';

  if (stepFreeNeedsKey && modeSelect.value === 'openrouteservice') {
    modeSelect.value = 'elevation_aware';
    updateEngineBadge();
    showRouteAlert(
      'OpenRouteService step-free routing requires an API key. Switched to the local elevation-aware engine; it can route only where the loaded graph has a connected step-free path.',
      'info',
    );
  }

  if (notice) {
    notice.textContent = stepFreeNeedsKey
      ? 'OpenRouteService is unavailable for step-free routing without an API key. The local engine only covers connected step-free paths in the loaded graph.'
      : '';
    notice.classList.toggle('hidden', !stepFreeNeedsKey);
  }
}

function updateEngineBadge() {
  const mode = document.getElementById('select-mode').value;
  const badge = document.getElementById('active-engine-badge');
  if (mode === 'openrouteservice') {
    badge.textContent = 'OpenRouteService (Live ORS)';
    badge.className = 'text-[10px] px-2 py-0.5 rounded font-mono font-medium bg-emerald-500/20 text-emerald-300 border border-emerald-500/30';
  } else if (mode === 'elevation_aware') {
    badge.textContent = 'Elevation-Aware 3D';
    badge.className = 'text-[10px] px-2 py-0.5 rounded font-mono font-medium bg-indigo-500/20 text-indigo-300 border border-indigo-500/30';
  } else {
    badge.textContent = 'Standard 2D Baseline';
    badge.className = 'text-[10px] px-2 py-0.5 rounded font-mono font-medium bg-rose-500/20 text-rose-300 border border-rose-500/30';
  }
}

// Initialize Application on DOM Ready
document.addEventListener('DOMContentLoaded', async () => {
  await fetchConfig();
  initMap();
  initChart();
  initSurfaceControls();
  initFromToControls();
  initMobileTabs();
  fetchHealth();
  fetchScenarios();
  setupEventListeners();
});

// 0. Fetch Client Configuration (No hardcoded APIs)
async function fetchConfig() {
  try {
    const res = await fetch('/api/config');
    appConfig = await res.json();
    if (appConfig.has_ors_key) {
      console.log('Server reports ORS API key is configured in .env');
    }
  } catch (err) {
    console.warn('Could not load /api/config, using defaults:', err);
    appConfig = {
      map_tile_url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
      map_tile_attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      map_dark_tile_url: 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',
      map_dark_tile_attribution: 'Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ',
    };
  }
}

function initSurfaceControls() {
  for (const endpoint of ['origin', 'destination']) {
    const select = document.getElementById(`select-${endpoint}-surface`);
    select.replaceChildren(new Option('Select endpoint first', ''));
    select.disabled = true;
    select.addEventListener('change', () => {
      markScenarioCustom(`${endpoint} surface changed`);
      logRouteTrace('surface_selection_changed', {
        endpoint,
        requestedSurface: select.value || 'auto',
      });
    });
  }
}

// Load only surfaces that can snap this endpoint within the server's limit.
async function fetchAvailableSurfaces(endpoint, coord) {
  const select = document.getElementById(`select-${endpoint}-surface`);
  const lookupSequence = ++surfaceLookupSequence[endpoint];
  const previousSelection = select.value;
  if (!coord) {
    select.replaceChildren(new Option('Select endpoint first', ''));
    select.disabled = true;
    return;
  }

  select.replaceChildren(new Option('Loading nearby surfaces…', ''));
  select.disabled = true;
  const accessible = document.getElementById('check-accessible').checked;
  const query = new URLSearchParams({
    lat: String(coord.lat),
    lon: String(coord.lon),
    accessible: String(accessible),
  });
  try {
    const res = await fetch(`/api/surfaces/nearby?${query}`);
    if (!res.ok) throw new Error(`Surface lookup failed (${res.status})`);
    const data = await res.json();
    if (lookupSequence !== surfaceLookupSequence[endpoint]) return;

    select.replaceChildren(new Option('Auto (nearby network)', ''));
    for (const surface of data.surfaces) {
      const distance = surface.nearest_distance_meters;
      const option = new Option(
        surface.selectable
          ? `${surface.label} (${distance.toFixed(0)} m)`
          : distance === null
            ? `${surface.label} (no step-free nodes)`
            : `${surface.label} (${distance.toFixed(0)} m away — over ${data.max_snap_distance_meters} m)`,
        surface.id,
      );
      option.disabled = !surface.selectable;
      option.title = surface.selectable
        ? `Nearest mapped ${surface.label} node: ${distance.toFixed(1)} m away`
        : distance === null
          ? 'No nodes on this surface are available for the current accessibility setting.'
          : `Nearest mapped node is ${distance.toFixed(1)} m away; snap limit is ${data.max_snap_distance_meters} m.`;
      select.add(option);
    }
    const previousStillValid = data.surfaces.some(
      (surface) => surface.id === previousSelection && surface.selectable,
    );
    select.value = previousStillValid ? previousSelection : '';
    select.disabled = false;
    if (previousSelection && !previousStillValid) {
      logRouteTrace('surface_reset_to_auto', {
        endpoint,
        previousSelection,
        reason: 'surface is outside snap range or unavailable for accessibility setting',
      });
    }
  } catch (err) {
    if (lookupSequence !== surfaceLookupSequence[endpoint]) return;
    select.replaceChildren(new Option('Auto (nearby network)', ''));
    select.disabled = false;
    console.warn(`Could not load nearby ${endpoint} surfaces:`, err);
  }
}

// 1. Initialize Leaflet Map with Live OpenStreetMap Standard
function initMap() {
  map = L.map('map', {
    zoomControl: false,
  }).setView([40.7420, -74.0050], 14);

  L.control.zoom({ position: 'bottomright' }).addTo(map);

  // Basemaps dynamically loaded from server configuration
  const liveOsm = L.tileLayer(appConfig.map_tile_url, {
    attribution: appConfig.map_tile_attribution,
    maxZoom: 19
  });

  const darkCanvas = L.tileLayer(appConfig.map_dark_tile_url, {
    attribution: appConfig.map_dark_tile_attribution,
    maxZoom: 16
  });

  // Default to Live OpenStreetMap Full Map as requested
  liveOsm.addTo(map);

  L.control.layers({
    'Live OpenStreetMap (Full)': liveOsm,
    'Dark Theme (Canvas)': darkCanvas
  }, null, { position: 'topleft' }).addTo(map);

  // Map Click Handler for From / To Selection & Custom Routing
  map.on('click', (e) => {
    const clickCoord = {
      lat: Number(e.latlng.lat.toFixed(6)),
      lon: Number(e.latlng.lng.toFixed(6)),
      name: `Location (${e.latlng.lat.toFixed(4)}, ${e.latlng.lng.toFixed(4)})`
    };

    if (pickingMode === 'from') {
      setOrigin(clickCoord);
      resetPickingMode();
    } else if (pickingMode === 'to') {
      setDestination(clickCoord);
      resetPickingMode();
    } else {
      // Default interactive map clicking
      if (!originCoord) {
        setOrigin(clickCoord);
      } else if (!destCoord) {
        setDestination(clickCoord);
        triggerRouting();
      } else {
        // Reset and set new origin
        setOrigin(clickCoord);
        clearDestination();
      }
    }
  });

  // Invalidate size on container layout changes
  window.addEventListener('resize', () => {
    map.invalidateSize();
    if (elevationChart) elevationChart.resize();
  });
}

function setPickingMode(mode) {
  pickingMode = (pickingMode === mode) ? null : mode;
  const btnFrom = document.getElementById('btn-pick-from');
  const btnTo = document.getElementById('btn-pick-to');
  const prompt = document.getElementById('map-pick-prompt');
  const promptText = document.getElementById('map-pick-text');
  const mapEl = document.getElementById('map');

  if (btnFrom) {
    btnFrom.classList.toggle('bg-indigo-600', pickingMode === 'from');
    btnFrom.classList.toggle('text-white', pickingMode === 'from');
  }
  if (btnTo) {
    btnTo.classList.toggle('bg-indigo-600', pickingMode === 'to');
    btnTo.classList.toggle('text-white', pickingMode === 'to');
  }

  if (pickingMode) {
    if (prompt) {
      prompt.classList.remove('hidden');
      promptText.textContent = pickingMode === 'from'
        ? '📍 Click anywhere on map to set Origin (FROM)'
        : '📍 Click anywhere on map to set Destination (TO)';
    }
    if (mapEl) mapEl.style.cursor = 'crosshair';
  } else {
    if (prompt) prompt.classList.add('hidden');
    if (mapEl) mapEl.style.cursor = '';
  }
}

function resetPickingMode() {
  pickingMode = null;
  const btnFrom = document.getElementById('btn-pick-from');
  const btnTo = document.getElementById('btn-pick-to');
  const prompt = document.getElementById('map-pick-prompt');
  const mapEl = document.getElementById('map');

  if (btnFrom) {
    btnFrom.classList.remove('bg-indigo-600', 'text-white');
  }
  if (btnTo) {
    btnTo.classList.remove('bg-indigo-600', 'text-white');
  }
  if (prompt) prompt.classList.add('hidden');
  if (mapEl) mapEl.style.cursor = '';
}

function setOrigin(coord, { preserveSurface = false, preserveScenario = false } = {}) {
  endpointSearchControls.origin?.reset();
  originCoord = coord;
  if (!preserveSurface) document.getElementById('select-origin-surface').value = '';
  const surfacesReady = fetchAvailableSurfaces('origin', coord);
  if (!preserveScenario) markScenarioCustom('origin changed');
  logRouteTrace('endpoint_selected', {
    endpoint: 'origin',
    coordinate: { lat: coord.lat, lon: coord.lon },
    requestedSurface: document.getElementById('select-origin-surface').value || 'auto',
  });
  const input = document.getElementById('input-from');
  const badge = document.getElementById('from-coord-badge');
  const clearBtn = document.getElementById('btn-clear-from');
  if (input) input.value = coord.name || `${coord.lat.toFixed(4)}, ${coord.lon.toFixed(4)}`;
  if (badge) badge.textContent = `${coord.lat.toFixed(4)}, ${coord.lon.toFixed(4)}`;
  if (clearBtn) clearBtn.classList.remove('hidden');
  clearRouteAlert();
  refreshMapMarkers();
  return surfacesReady;
}

function clearOrigin() {
  endpointSearchControls.origin?.reset();
  originCoord = null;
  document.getElementById('select-origin-surface').value = '';
  fetchAvailableSurfaces('origin', null);
  markScenarioCustom('origin cleared');
  logRouteTrace('endpoint_cleared', { endpoint: 'origin' });
  const input = document.getElementById('input-from');
  const badge = document.getElementById('from-coord-badge');
  const clearBtn = document.getElementById('btn-clear-from');
  if (input) input.value = '';
  if (badge) badge.textContent = 'Select or click map';
  if (clearBtn) clearBtn.classList.add('hidden');
  refreshMapMarkers();
}

function setDestination(coord, { preserveSurface = false, preserveScenario = false } = {}) {
  endpointSearchControls.destination?.reset();
  destCoord = coord;
  if (!preserveSurface) document.getElementById('select-destination-surface').value = '';
  const surfacesReady = fetchAvailableSurfaces('destination', coord);
  if (!preserveScenario) markScenarioCustom('destination changed');
  logRouteTrace('endpoint_selected', {
    endpoint: 'destination',
    coordinate: { lat: coord.lat, lon: coord.lon },
    requestedSurface: document.getElementById('select-destination-surface').value || 'auto',
  });
  const input = document.getElementById('input-to');
  const badge = document.getElementById('to-coord-badge');
  const clearBtn = document.getElementById('btn-clear-to');
  if (input) input.value = coord.name || `${coord.lat.toFixed(4)}, ${coord.lon.toFixed(4)}`;
  if (badge) badge.textContent = `${coord.lat.toFixed(4)}, ${coord.lon.toFixed(4)}`;
  if (clearBtn) clearBtn.classList.remove('hidden');
  clearRouteAlert();
  refreshMapMarkers();
  return surfacesReady;
}

function clearDestination() {
  endpointSearchControls.destination?.reset();
  destCoord = null;
  document.getElementById('select-destination-surface').value = '';
  fetchAvailableSurfaces('destination', null);
  markScenarioCustom('destination cleared');
  logRouteTrace('endpoint_cleared', { endpoint: 'destination' });
  const input = document.getElementById('input-to');
  const badge = document.getElementById('to-coord-badge');
  const clearBtn = document.getElementById('btn-clear-to');
  if (input) input.value = '';
  if (badge) badge.textContent = 'Select or click map';
  if (clearBtn) clearBtn.classList.add('hidden');
  refreshMapMarkers();
}

function refreshMapMarkers() {
  routeLayers.markers.forEach(m => map.removeLayer(m));
  routeLayers.markers = [];

  if (originCoord) {
    const startMarker = L.circleMarker([originCoord.lat, originCoord.lon], {
      radius: 8,
      fillColor: '#10b981',
      color: '#ffffff',
      weight: 2.5,
      opacity: 1,
      fillOpacity: 1
    }).addTo(map).bindPopup(`<strong>Origin (FROM)</strong><br>${escapeHtml(originCoord.name || '')}`).openPopup();
    routeLayers.markers.push(startMarker);
  }

  if (destCoord) {
    const endMarker = L.circleMarker([destCoord.lat, destCoord.lon], {
      radius: 8,
      fillColor: '#ef4444',
      color: '#ffffff',
      weight: 2.5,
      opacity: 1,
      fillOpacity: 1
    }).addTo(map).bindPopup(`<strong>Destination (TO)</strong><br>${escapeHtml(destCoord.name || '')}`).openPopup();
    routeLayers.markers.push(endMarker);
  }
}

// 2. Initialize Chart.js Elevation Profile
function initChart() {
  const ctx = document.getElementById('elevationChart').getContext('2d');
  elevationChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: [],
      datasets: [
        {
          label: 'Elevation-aware (approximate surface height)',
          data: [],
          borderColor: '#6366f1', // Indigo
          backgroundColor: 'rgba(99, 102, 241, 0.15)',
          fill: true,
          borderWidth: 2.5,
          tension: 0,
          pointRadius: 0,
          pointHoverRadius: 5,
          pointHoverBackgroundColor: '#6366f1',
          pointHoverBorderColor: '#ffffff',
        },
        {
          label: '2D baseline (approximate ground height)',
          data: [],
          borderColor: '#f43f5e', // Rose
          borderDash: [5, 5],
          backgroundColor: 'transparent',
          fill: false,
          borderWidth: 2,
          tension: 0,
          pointRadius: 0,
          pointHoverRadius: 4,
          pointHoverBackgroundColor: '#f43f5e',
          pointHoverBorderColor: '#ffffff',
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: {
        mode: 'nearest',
        axis: 'x',
        intersect: false,
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: 'rgba(15, 23, 42, 0.95)',
          borderColor: 'rgba(51, 65, 85, 0.9)',
          borderWidth: 1,
          titleFont: { family: 'monospace', size: 11 },
          bodyFont: { family: 'monospace', size: 11 },
          padding: 8,
          callbacks: {
            title: (items) => `Distance: ${items[0].parsed.x.toFixed(0)} m`,
            label: (item) => `${item.dataset.label}: ${item.parsed.y.toFixed(1)} m`
          }
        }
      },
      scales: {
        x: {
          type: 'linear',
          title: { display: true, text: 'Distance along each route (m)', color: '#94a3b8' },
          grid: { color: 'rgba(51, 65, 85, 0.25)' },
          ticks: { color: '#94a3b8', font: { family: 'monospace', size: 10 }, maxTicksLimit: 8 }
        },
        y: {
          title: { display: true, text: 'Approximate elevation (m)', color: '#94a3b8', font: { size: 10 } },
          grid: { color: 'rgba(51, 65, 85, 0.25)' },
          ticks: { color: '#94a3b8', font: { family: 'monospace', size: 10 } }
        }
      },
      onHover: (event, chartElements) => {
        if (chartElements.length > 0) {
          const idx = chartElements[0].index;
          syncMapCrosshair(idx, chartElements[0].datasetIndex);
        }
      }
    }
  });
}

// 3. Synchronize Chart Hover with Map Marker
function syncMapCrosshair(index, datasetIndex = 0) {
  let coords = null;
  if (currentComparison && currentComparison.elevation_aware) {
    coords = (datasetIndex === 1 ? currentComparison.standard_2d : currentComparison.elevation_aware).geometry.coordinates;
  } else if (currentSingleRoute && currentSingleRoute.geometry) {
    coords = currentSingleRoute.geometry.coordinates;
  }
  if (!coords || index >= coords.length) return;

  const [lon, lat] = coords[index];

  if (!crosshairMarker) {
    const icon = L.divIcon({
      className: 'crosshair-marker',
      iconSize: [14, 14],
      iconAnchor: [7, 7]
    });
    crosshairMarker = L.marker([lat, lon], { icon }).addTo(map);
  } else {
    crosshairMarker.setLatLng([lat, lon]);
  }
}

// 4. Setup From/To Controls, Autocomplete, Clear Buttons, and Actions
function initFromToControls() {
  const inputFrom = document.getElementById('input-from');
  const inputTo = document.getElementById('input-to');
  const btnPickFrom = document.getElementById('btn-pick-from');
  const btnPickTo = document.getElementById('btn-pick-to');
  const btnClearFrom = document.getElementById('btn-clear-from');
  const btnClearTo = document.getElementById('btn-clear-to');
  const fromAuto = document.getElementById('from-autocomplete');
  const toAuto = document.getElementById('to-autocomplete');
  const btnCancelPick = document.getElementById('btn-cancel-pick');

  const btnCalc = document.getElementById('btn-calculate');
  const btnCompare = document.getElementById('btn-compare-action');
  const modeSelect = document.getElementById('select-mode');
  const accessibleControl = document.getElementById('check-accessible');
  const inputKey = document.getElementById('input-ors-key');
  const btnSaveKey = document.getElementById('btn-save-key');

  if (inputKey && customOrsKey) {
    inputKey.value = customOrsKey;
  }

  if (btnSaveKey) {
    btnSaveKey.onclick = () => {
      customOrsKey = (inputKey.value || '').trim();
      localStorage.setItem('jaunt_ors_key', customOrsKey);
      updateRoutingModeOptions();
      showRouteAlert('ORS API Key saved for this browser session.', 'info');
    };
  }

  // Cancel pick floating button
  if (btnCancelPick) {
    btnCancelPick.onclick = () => resetPickingMode();
  }

  // Pick on Map Toggles
  if (btnPickFrom) {
    btnPickFrom.onclick = () => setPickingMode('from');
  }

  if (btnPickTo) {
    btnPickTo.onclick = () => setPickingMode('to');
  }

  // Clear Buttons
  if (btnClearFrom) {
    btnClearFrom.onclick = () => clearOrigin();
  }
  if (btnClearTo) {
    btnClearTo.onclick = () => clearDestination();
  }

  // Geocoding Autocomplete for "From"
  endpointSearchControls.origin = setupAutocomplete(inputFrom, fromAuto, async (item) => {
    const coord = {
      lat: item.lat,
      lon: item.lon,
      name: item.display_name.split(',').slice(0, 2).join(',')
    };
    const ready = setOrigin(coord);
    map.panTo([item.lat, item.lon]);
    await ready;
    if (originCoord === coord) applySuggestedSurface('origin', item.surface);
  }, document.getElementById('btn-search-from'));

  // Geocoding Autocomplete for "To"
  endpointSearchControls.destination = setupAutocomplete(inputTo, toAuto, async (item) => {
    const coord = {
      lat: item.lat,
      lon: item.lon,
      name: item.display_name.split(',').slice(0, 2).join(',')
    };
    const ready = setDestination(coord);
    map.panTo([item.lat, item.lon]);
    await ready;
    if (destCoord === coord) applySuggestedSurface('destination', item.surface);
  }, document.getElementById('btn-search-to'));

  // Calculate Button
  if (btnCalc) {
    btnCalc.onclick = () => triggerRouting();
  }

  // Compare Button
  if (btnCompare) {
    btnCompare.onclick = () => triggerComparison();
  }

  // Mode change
  if (modeSelect) {
    modeSelect.onchange = (event) => {
      if (event.isTrusted) markScenarioCustom('routing engine changed');
      updateEngineBadge();
    };
  }

  if (accessibleControl) {
    accessibleControl.onchange = () => {
      markScenarioCustom('accessibility option changed');
      updateRoutingModeOptions();
      fetchAvailableSurfaces('origin', originCoord);
      fetchAvailableSurfaces('destination', destCoord);
    };
  }

  updateRoutingModeOptions();
}

// Mobile Tab Switcher (< 1024px)
function initMobileTabs() {
  const tabMap = document.getElementById('btn-tab-map');
  const tabPlan = document.getElementById('btn-tab-plan');
  const paneMap = document.getElementById('pane-map');
  const panePlan = document.getElementById('pane-plan');

  if (!tabMap || !tabPlan) return;

  tabMap.onclick = () => {
    tabMap.setAttribute('aria-selected', 'true');
    tabPlan.setAttribute('aria-selected', 'false');
    tabMap.className = 'flex-1 py-1.5 px-3 rounded-lg font-medium text-center transition bg-indigo-600 text-white shadow-sm flex items-center justify-center gap-1.5';
    tabPlan.className = 'flex-1 py-1.5 px-3 rounded-lg font-medium text-center transition bg-slate-700 text-slate-300 hover:text-white flex items-center justify-center gap-1.5';
    paneMap.classList.remove('hidden');
    panePlan.classList.add('hidden');
    map.invalidateSize();
    if (elevationChart) elevationChart.resize();
  };

  tabPlan.onclick = () => {
    tabPlan.setAttribute('aria-selected', 'true');
    tabMap.setAttribute('aria-selected', 'false');
    tabPlan.className = 'flex-1 py-1.5 px-3 rounded-lg font-medium text-center transition bg-indigo-600 text-white shadow-sm flex items-center justify-center gap-1.5';
    tabMap.className = 'flex-1 py-1.5 px-3 rounded-lg font-medium text-center transition bg-slate-700 text-slate-300 hover:text-white flex items-center justify-center gap-1.5';
    paneMap.classList.add('hidden');
    panePlan.classList.remove('hidden');
  };
}

function showRouteAlert(message, type = 'danger') {
  const alertEl = document.getElementById('route-alert');
  if (!alertEl) return;
  alertEl.classList.remove('hidden', 'bg-rose-500/20', 'border-rose-500/40', 'text-rose-200', 'bg-indigo-500/20', 'border-indigo-500/40', 'text-indigo-200');

  if (type === 'danger') {
    alertEl.classList.add('bg-rose-500/20', 'border-rose-500/40', 'text-rose-200');
  } else {
    alertEl.classList.add('bg-indigo-500/20', 'border-indigo-500/40', 'text-indigo-200');
  }
  alertEl.textContent = message;
}

function clearRouteAlert() {
  const alertEl = document.getElementById('route-alert');
  if (alertEl) alertEl.classList.add('hidden');
}

function applySuggestedSurface(endpoint, surface) {
  if (!surface) return;
  const select = document.getElementById(`select-${endpoint}-surface`);
  if (Array.from(select.options).some(option => option.value === surface && !option.disabled)) {
    select.value = surface;
  }
}

function setupAutocomplete(inputEl, dropdownEl, onSelect, searchButton) {
  let lookupSequence = 0;
  let activeIndex = -1;
  let debounceTimer = null;
  let controller = null;
  const endpoint = inputEl.id === 'input-from' ? 'origin' : 'destination';

  function closeDropdown() {
    dropdownEl.classList.add('hidden');
    inputEl.setAttribute('aria-expanded', 'false');
    inputEl.removeAttribute('aria-activedescendant');
    activeIndex = -1;
  }

  function reset() {
    lookupSequence += 1;
    clearTimeout(debounceTimer);
    controller?.abort();
    controller = null;
    searchButton.disabled = false;
    searchButton.textContent = 'Search';
    inputEl.setAttribute('aria-busy', 'false');
    closeDropdown();
    dropdownEl.replaceChildren();
  }

  function showStatus(message) {
    const status = document.createElement('div');
    status.className = 'px-3 py-2 text-slate-300';
    status.setAttribute('role', 'status');
    status.textContent = message;
    dropdownEl.replaceChildren(status);
    dropdownEl.classList.remove('hidden');
    inputEl.setAttribute('aria-expanded', 'true');
    activeIndex = -1;
  }

  function renderResults(items) {
    dropdownEl.replaceChildren();
    activeIndex = -1;
    items.forEach((item, index) => {
      const option = document.createElement('div');
      option.id = `${inputEl.id}-option-${index}`;
      option.className = 'px-3 py-2 hover:bg-slate-700 cursor-pointer text-slate-200 transition';
      option.setAttribute('role', 'option');
      option.setAttribute('aria-selected', 'false');
      const name = document.createElement('div');
      name.className = 'font-medium truncate text-xs';
      name.textContent = item.display_name.split(',')[0];
      const detail = document.createElement('div');
      detail.className = 'text-[10px] text-slate-400 truncate';
      detail.textContent = item.source === 'local_osm'
        ? `${item.display_name} · Mapped walking network`
        : item.display_name;
      option.append(name, detail);
      option.addEventListener('mousedown', event => event.preventDefault());
      option.onclick = () => {
        reset();
        onSelect(item);
      };
      dropdownEl.appendChild(option);
    });
    dropdownEl.classList.remove('hidden');
    inputEl.setAttribute('aria-expanded', 'true');
  }

  async function searchAddress(explicit = false) {
    const query = inputEl.value.trim();
    clearTimeout(debounceTimer);
    if (query.length < 2) {
      reset();
      showStatus('Type at least 2 characters to search.');
      return;
    }
    const sequence = ++lookupSequence;
    controller?.abort();
    controller = new AbortController();
    searchButton.disabled = explicit;
    searchButton.textContent = explicit ? 'Searching…' : 'Search';
    inputEl.setAttribute('aria-busy', 'true');
    showStatus(explicit ? 'Searching addresses…' : 'Searching nearby streets and landmarks…');
    try {
      // Only an explicit submission may use the optional public geocoder.
      const endpointUrl = explicit ? '/api/geocode' : '/api/places';
      const response = await fetch(`${endpointUrl}?q=${encodeURIComponent(query)}`, { signal: controller.signal });
      const data = await response.json();
      if (sequence !== lookupSequence) return;
      if (!response.ok) {
        throw new Error(typeof data.detail === 'string' ? data.detail : `Search returned HTTP ${response.status}`);
      }
      if (!Array.isArray(data)) throw new Error('Search returned an invalid response.');
      const items = data.filter(item => typeof item.display_name === 'string'
        && Number.isFinite(item.lat) && Number.isFinite(item.lon)
        && Math.abs(item.lat) <= 90 && Math.abs(item.lon) <= 180);
      if (items.length) {
        renderResults(items);
      } else {
        showStatus(explicit
          ? 'No matching addresses found. Try a street or landmark name, or pick a point on the map.'
          : 'No nearby matches. Press Enter or Search to look up this address.');
      }
    } catch (error) {
      if (sequence !== lookupSequence || error.name === 'AbortError') return;
      showStatus(explicit
        ? 'Address search is unavailable. Try a nearby street or landmark, or pick on the map.'
        : 'Nearby suggestions are unavailable. Press Enter or Search to retry.');
      console.warn('Place lookup failed:', error.message);
    } finally {
      if (sequence === lookupSequence) {
        searchButton.disabled = false;
        searchButton.textContent = 'Search';
        inputEl.setAttribute('aria-busy', 'false');
      }
    }
  }

  inputEl.addEventListener('input', () => {
    reset();
    // A new label must never route using the old selected coordinates.
    if (endpoint === 'origin') originCoord = null;
    else destCoord = null;
    document.getElementById(endpoint === 'origin' ? 'from-coord-badge' : 'to-coord-badge').textContent = 'Choose a suggestion or pick on map';
    document.getElementById(endpoint === 'origin' ? 'btn-clear-from' : 'btn-clear-to').classList.toggle('hidden', !inputEl.value);
    fetchAvailableSurfaces(endpoint, null);
    markScenarioCustom(`${endpoint} search edited`);
    refreshMapMarkers();
    if (inputEl.value.trim().length >= 2) {
      showStatus('Searching nearby streets and landmarks…');
      debounceTimer = setTimeout(() => searchAddress(false), 200);
    }
  });

  searchButton.onclick = () => searchAddress(true);
  inputEl.addEventListener('focus', () => {
    endpointSearchControls[endpoint === 'origin' ? 'destination' : 'origin']?.reset();
  });
  inputEl.addEventListener('keydown', event => {
    const items = dropdownEl.querySelectorAll('[role="option"]');
    const open = !dropdownEl.classList.contains('hidden') && items.length > 0;
    if (event.key === 'Escape' || event.key === 'Tab') {
      reset();
    } else if (open && (event.key === 'ArrowDown' || event.key === 'ArrowUp')) {
      event.preventDefault();
      activeIndex = event.key === 'ArrowDown'
        ? (activeIndex + 1) % items.length
        : (activeIndex < 0 ? items.length - 1 : (activeIndex - 1 + items.length) % items.length);
      items.forEach((item, index) => {
        item.classList.toggle('bg-slate-700', index === activeIndex);
        item.setAttribute('aria-selected', String(index === activeIndex));
      });
      inputEl.setAttribute('aria-activedescendant', items[activeIndex].id);
      items[activeIndex].scrollIntoView({ block: 'nearest' });
    } else if (event.key === 'Enter') {
      event.preventDefault();
      if (open && activeIndex >= 0) items[activeIndex].click();
      else searchAddress(true);
    }
  });

  document.addEventListener('click', event => {
    if (!inputEl.contains(event.target) && !dropdownEl.contains(event.target) && !searchButton.contains(event.target)) reset();
  });
  return { reset };
}

// 5. Trigger Single Route Calculation (ORS or 3D)
async function triggerRouting() {
  if (!originCoord || !destCoord) {
    logRouteTrace('route_request_blocked', {
      reason: 'missing_endpoint',
      originSelected: Boolean(originCoord),
      destinationSelected: Boolean(destCoord),
    });
    showRouteAlert('Please select both FROM (Origin) and TO (Destination) by searching or clicking on the map.');
    return;
  }
  if (!validateRouteEndpoints()) return;

  clearRouteAlert();
  let mode = document.getElementById('select-mode').value;
  const accessible = document.getElementById('check-accessible').checked;
  const originSurface = document.getElementById('select-origin-surface').value;
  const destinationSurface = document.getElementById('select-destination-surface').value;
  if (mode === 'openrouteservice' && (originSurface !== '' || destinationSurface !== '')) {
    mode = 'elevation_aware';
    document.getElementById('select-mode').value = mode;
    updateEngineBadge();
  }
  if (accessible && mode === 'openrouteservice' && !appConfig?.has_ors_key && !customOrsKey.trim()) {
    logRouteTrace('route_request_blocked', { reason: 'step_free_requires_ors_key', mode, accessible });
    showRouteAlert(
      'Step-free OpenRouteService routing requires an ORS API key. Enter and save a key, or turn off Step-Free to use the public walking router.',
      'info',
    );
    return;
  }
  const btnCalc = document.getElementById('btn-calculate');
  const requestId = createRouteRequestId();
  const sequence = ++routeSequence;
  const originalText = btnCalc.innerHTML;
  btnCalc.innerHTML = '<span>⏳ Computing Route...</span>';
  btnCalc.disabled = true;

  try {
    const payload = {
      origin: { lat: originCoord.lat, lon: originCoord.lon },
      destination: { lat: destCoord.lat, lon: destCoord.lon },
      mode: mode,
      accessible: accessible,
      prefer_elevated: preferElevated,
      origin_surface: originSurface === '' ? undefined : originSurface,
      destination_surface: destinationSurface === '' ? undefined : destinationSurface,
      ors_api_key: customOrsKey || undefined
    };

    logRouteTrace('route_request_sent', {
      requestId,
      mode,
      origin: payload.origin,
      destination: payload.destination,
      originSurface: payload.origin_surface || 'auto',
      destinationSurface: payload.destination_surface || 'auto',
      accessible,
    });

    const res = await fetch('/api/route', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Request-ID': requestId },
      body: JSON.stringify(payload)
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      const detail = formatApiError(err.detail);
      logRouteTrace('route_request_rejected', {
        requestId: res.headers.get('X-Request-ID') || requestId,
        status: res.status,
        detail,
      });
      throw new Error(formatRouteApiFailure(res.status, detail, accessible));
    }

    const data = await res.json();
    if (sequence !== routeSequence) return;
    logRouteTrace('route_request_completed', {
      requestId: res.headers.get('X-Request-ID') || requestId,
      engine: data.engine_used,
      distanceMeters: data.distance_meters,
      durationSeconds: data.duration_seconds,
    });
    currentSingleRoute = data;
    currentComparison = null;
    renderSingleRoute(data);
  } catch (err) {
    showRouteAlert(`Routing error: ${err.message}`);
    console.error('[Jaunt route trace] route_request_error', { requestId, error: err });
  } finally {
    btnCalc.innerHTML = originalText;
    btnCalc.disabled = false;
  }
}

// 6. Trigger Dual-Mode Comparison (3D vs 2D)
async function triggerComparison() {
  if (!originCoord || !destCoord) {
    logRouteTrace('compare_request_blocked', {
      reason: 'missing_endpoint',
      originSelected: Boolean(originCoord),
      destinationSelected: Boolean(destCoord),
    });
    showRouteAlert('Please select both FROM (Origin) and TO (Destination) by searching or clicking on the map.');
    return;
  }
  if (!validateRouteEndpoints()) return;

  clearRouteAlert();
  const accessible = document.getElementById('check-accessible').checked;
  const originSurface = document.getElementById('select-origin-surface').value;
  const destinationSurface = document.getElementById('select-destination-surface').value;
  const btnCompare = document.getElementById('btn-compare-action');
  const requestId = createRouteRequestId();
  const sequence = ++routeSequence;
  const originalText = btnCompare.innerHTML;
  btnCompare.innerHTML = '<span>Comparing...</span>';
  btnCompare.disabled = true;

  try {
    const payload = {
      origin: { lat: originCoord.lat, lon: originCoord.lon },
      destination: { lat: destCoord.lat, lon: destCoord.lon },
      accessible,
      prefer_elevated: preferElevated,
      origin_surface: originSurface === '' ? undefined : originSurface,
      destination_surface: destinationSurface === '' ? undefined : destinationSurface,
      baseline_options: selectedBaselineOptions || undefined,
    };
    logRouteTrace('compare_request_sent', {
      requestId,
      origin: payload.origin,
      destination: payload.destination,
      originSurface: payload.origin_surface || 'auto',
      destinationSurface: payload.destination_surface || 'auto',
      accessible,
    });
    const res = await fetch('/api/compare', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Request-ID': requestId },
      body: JSON.stringify(payload)
    });

    const data = await res.json().catch(() => ({}));
    if (sequence !== routeSequence) return;
    if (!res.ok) {
      const detail = formatApiError(data.detail);
      logRouteTrace('compare_request_rejected', {
        requestId: res.headers.get('X-Request-ID') || requestId,
        status: res.status,
        detail,
      });
      throw new Error(formatRouteApiFailure(res.status, detail, accessible));
    }
    logRouteTrace('compare_request_completed', {
      requestId: res.headers.get('X-Request-ID') || requestId,
      standard2dMeters: data.standard_2d?.distance_meters,
      elevationAwareMeters: data.elevation_aware?.distance_meters,
      summary: data.comparison_metrics?.summary,
    });
    currentComparison = data;
    currentSingleRoute = null;
    document.getElementById('active-engine-badge').textContent = 'Local OSM comparison';
    renderComparison(data);
  } catch (err) {
    showRouteAlert(`Comparison error: ${err.message}`);
    console.error('[Jaunt route trace] compare_request_error', { requestId, error: err });
  } finally {
    btnCompare.innerHTML = originalText;
    btnCompare.disabled = false;
  }
}

// 7. Render Single Route (ORS or 3D Elevation Route)
function renderSingleRoute(route) {
  // Clear previous layers
  if (routeLayers.elevated) map.removeLayer(routeLayers.elevated);
  if (routeLayers.standard) map.removeLayer(routeLayers.standard);

  const coords = route.geometry.coordinates.map(c => [c[1], c[0]]);
  routeLayers.elevated = L.polyline(coords, {
    color: '#6366f1',
    weight: 5,
    opacity: 0.95,
    lineCap: 'round'
  }).addTo(map);

  map.fitBounds(L.latLngBounds(coords), { padding: [40, 40] });
  refreshMapMarkers();

  // Add stairs / bridges markers
  if (route.segments) {
    route.segments.forEach(seg => {
      if ((seg.type === 'stairs' || seg.type === 'ramp' || seg.type === 'elevator' || seg.type === 'bridge') && seg.start_coord) {
        const lat = Array.isArray(seg.start_coord) ? seg.start_coord[1] : (seg.start_coord.lat || null);
        const lon = Array.isArray(seg.start_coord) ? seg.start_coord[0] : (seg.start_coord.lon || null);
        if (lat !== null && lon !== null) {
          const marker = L.circleMarker([lat, lon], {
            radius: seg.type === 'bridge' ? 7 : 5,
            fillColor: seg.type === 'bridge' ? '#3b82f6' : '#f59e0b',
            color: '#ffffff',
            weight: 2,
            opacity: 1,
            fillOpacity: 0.95
          }).addTo(map).bindPopup(`<strong>${escapeHtml(seg.name)}</strong><br>Type: ${escapeHtml(seg.type)}<br>Ascent: ${(seg.ascent || 0).toFixed(1)}m`);
          routeLayers.markers.push(marker);
        }
      }
    });
  }

  // Update Metrics
  updateMetricsDisplay(route);

  // Update Chart
  updateChart(route.elevation_profile, []);

  // Update Segments & Cues
  renderSegmentsTable(route.segments || []);
  renderNavigationCues(route.navigation_cues || []);

  // Update Active Engine Badge
  const badge = document.getElementById('active-engine-badge');
  badge.textContent = route.engine_used === 'openrouteservice' ? 'External walking provider' : 'Local OSM graph';
}

// 8. Render Dual Comparison (3D vs 2D)
function renderComparison(data) {
  const r3d = data.elevation_aware;
  const r2d = data.standard_2d;
  const metrics = data.comparison_metrics;

  // Clear previous layers
  if (routeLayers.elevated) map.removeLayer(routeLayers.elevated);
  if (routeLayers.standard) map.removeLayer(routeLayers.standard);

  const coords2d = r2d.geometry.coordinates.map(c => [c[1], c[0]]);
  routeLayers.standard = L.polyline(coords2d, {
    color: '#f43f5e',
    weight: 4,
    opacity: 0.8,
    dashArray: '6, 8',
    lineCap: 'round'
  }).addTo(map);

  const coords3d = r3d.geometry.coordinates.map(c => [c[1], c[0]]);
  routeLayers.elevated = L.polyline(coords3d, {
    color: '#6366f1',
    weight: 5,
    opacity: 0.95,
    lineCap: 'round'
  }).addTo(map);

  const bounds = L.latLngBounds([...coords3d, ...coords2d]);
  map.fitBounds(bounds, { padding: [40, 40] });
  refreshMapMarkers();

  // Add stairs / bridges markers
  if (r3d.segments) {
    r3d.segments.forEach(seg => {
      if ((seg.type === 'stairs' || seg.type === 'bridge') && seg.start_coord) {
        const lat = Array.isArray(seg.start_coord) ? seg.start_coord[1] : (seg.start_coord.lat || null);
        const lon = Array.isArray(seg.start_coord) ? seg.start_coord[0] : (seg.start_coord.lon || null);
        if (lat !== null && lon !== null) {
          const marker = L.circleMarker([lat, lon], {
            radius: seg.type === 'bridge' ? 7 : 5,
            fillColor: seg.type === 'bridge' ? '#3b82f6' : '#f59e0b',
            color: '#ffffff',
            weight: 2,
            opacity: 1,
            fillOpacity: 0.95
          }).addTo(map).bindPopup(`<strong>${escapeHtml(seg.name)}</strong><br>Type: ${escapeHtml(seg.type)}<br>Ascent: ${(seg.ascent || 0).toFixed(1)}m`);
          routeLayers.markers.push(marker);
        }
      }
    });
  }

  // Update Metrics
  updateMetricsDisplay(r3d);
  document.getElementById('diff-text').textContent = metrics.summary || 'Comparison between 3D structure-aware and 2D planar route.';

  // Update Chart
  updateChart(r3d.elevation_profile, r2d.elevation_profile);

  // Update Segments & Cues
  renderSegmentsTable(r3d.segments);
  renderNavigationCues(r3d.navigation_cues);
}

// 9. Update Metrics Cards
function updateMetricsDisplay(route) {
  // Bridges
  const bridgeCount = route.no_of_bridges || 0;
  document.getElementById('metric-bridges').textContent = bridgeCount > 0 ? `${bridgeCount} Bridge${bridgeCount > 1 ? 's' : ''}` : '0 Bridges';
  const bridgeNames = route.bridge_names && route.bridge_names.length > 0 ? route.bridge_names.join(', ') : 'None crossed';
  const bNameEl = document.getElementById('metric-bridges-names');
  bNameEl.textContent = bridgeNames;
  bNameEl.title = bridgeNames;

  // Steps / Stairs
  const stepsCount = route.no_of_steps || 0;
  const stairsCount = route.stairs_segments_count || 0;
  document.getElementById('metric-steps').textContent = stepsCount > 0 ? `${stepsCount} steps` : 'Step-Free';
  document.getElementById('metric-stairs-flights').textContent = stairsCount > 0 ? `${stairsCount} flight${stairsCount > 1 ? 's' : ''}` : '0 stairs';

  // Ascent & Descent
  document.getElementById('metric-ascent').textContent = `+${(route.total_ascent_meters || 0).toFixed(1)}m`;
  document.getElementById('metric-descent').textContent = `-${(route.total_descent_meters || 0).toFixed(1)}m descent`;

  // Distance & Duration
  const distKm = ((route.distance_meters || 0) / 1000).toFixed(2);
  document.getElementById('metric-distance').textContent = `${distKm} km`;
  const durMin = Math.round((route.duration_seconds || 0) / 60);
  document.getElementById('metric-duration').textContent = `${durMin} min walk`;
}

// 10. Update Chart Data
function updateChart(prof3d, prof2d) {
  elevationChart.data.labels = [];
  elevationChart.data.datasets[0].data = (prof3d || []).map(p => ({ x: p.distance, y: p.elevation }));
  elevationChart.data.datasets[1].data = (prof2d || []).map(p => ({ x: p.distance, y: p.elevation }));
  elevationChart.update();
}

// 11. Render Segments Table
function renderSegmentsTable(segments) {
  const tbody = document.getElementById('segments-table-body');
  tbody.innerHTML = '';

  if (!segments || segments.length === 0) {
    tbody.innerHTML = '<tr><td colspan="4" class="py-4 text-center text-slate-500 font-sans text-xs">No route calculated yet.</td></tr>';
    return;
  }

  segments.forEach(seg => {
    const tr = document.createElement('tr');
    tr.className = 'hover:bg-slate-800/40 transition';
    tr.innerHTML = `
      <td class="py-2.5 px-2.5">
        <span class="px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider badge-${escapeHtml(seg.type)}">
          ${escapeHtml(seg.type)}
        </span>
      </td>
      <td class="py-2.5 px-2.5 text-slate-200 font-sans font-medium text-xs">${escapeHtml(seg.name)}</td>
      <td class="py-2.5 px-2.5 text-right text-slate-300 font-mono text-xs font-tabular">${(seg.distance || 0).toFixed(0)}m</td>
      <td class="py-2.5 px-2.5 text-right font-mono text-xs font-tabular ${seg.ascent > 1.0 ? 'text-indigo-400 font-bold' : 'text-slate-400'}">
        ${seg.ascent > 0 ? `+${seg.ascent.toFixed(1)}m` : '0m'}
      </td>
    `;
    tbody.appendChild(tr);
  });
}

// 12. Render Navigation Cues with Speech Synthesis Preview
function renderNavigationCues(cues) {
  const container = document.getElementById('cues-list');
  container.innerHTML = '';

  if (!cues || cues.length === 0) {
    container.innerHTML = '<div class="text-center py-6 text-slate-500 text-xs font-sans">Calculate a route to view turn-by-turn and vertical navigation instructions.</div>';
    return;
  }

  cues.forEach(cue => {
    const div = document.createElement('div');
    div.className = 'bg-slate-800/90 border border-slate-700/80 rounded-lg p-2.5 text-xs flex items-start justify-between gap-3 shadow-sm hover:border-slate-600 transition';
    div.setAttribute('role', 'listitem');

    let icon = '🚶';
    let badgeClass = 'bg-slate-700 text-slate-300';

    if (cue.cue_type.includes('ascent')) {
      icon = '🪜';
      badgeClass = 'bg-amber-500/20 text-amber-300 border border-amber-500/30';
    } else if (cue.cue_type.includes('descent')) {
      icon = '↘️';
      badgeClass = 'bg-blue-500/20 text-blue-300 border border-blue-500/30';
    } else if (cue.cue_type.includes('elevated')) {
      icon = '🌉';
      badgeClass = 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/30';
    } else if (cue.cue_type.includes('underpass')) {
      icon = '🚇';
      badgeClass = 'bg-slate-600/30 text-slate-300 border border-slate-500/30';
    } else if (cue.cue_type === 'arrive') {
      icon = '📍';
      badgeClass = 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30';
    }

    div.innerHTML = `
      <div class="flex items-start gap-2.5">
        <span class="text-base select-none mt-0.5" aria-hidden="true">${icon}</span>
        <div>
          <div class="font-medium text-slate-100 leading-snug">${escapeHtml(cue.instruction)}</div>
          <div class="text-[10px] text-slate-400 font-mono mt-1 flex items-center gap-2">
            <span class="px-1.5 py-0.2 rounded uppercase text-[9px] font-bold ${badgeClass}">
              ${escapeHtml(cue.cue_type.replace(/_/g, ' '))}
            </span>
            ${cue.distance_to_next > 0 ? `<span class="font-tabular">in ${(cue.distance_to_next || 0).toFixed(0)}m</span>` : ''}
          </div>
        </div>
      </div>
      <button class="speak-btn text-[11px] px-2 py-1 rounded bg-slate-700/70 hover:bg-indigo-600 hover:text-white text-slate-300 border border-slate-600 transition flex items-center gap-1 font-sans shrink-0 active:scale-95" aria-label="Listen to instruction: ${escapeHtml(cue.instruction)}">
        <span>🔊</span> <span>Listen</span>
      </button>
    `;

    // Hook up Web Speech API with active feedback
    const btn = div.querySelector('.speak-btn');
    btn.onclick = () => speakInstruction(cue.instruction, btn);
    container.appendChild(div);
  });
}

function speakInstruction(text, btnEl) {
  if ('speechSynthesis' in window) {
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 1.0;
    utterance.pitch = 1.0;

    if (btnEl) {
      btnEl.innerHTML = '<span>🔊</span> <span>Speaking...</span>';
      btnEl.classList.add('bg-indigo-600', 'text-white');
      utterance.onend = () => {
        btnEl.innerHTML = '<span>🔊</span> <span>Listen</span>';
        btnEl.classList.remove('bg-indigo-600', 'text-white');
      };
      utterance.onerror = () => {
        btnEl.innerHTML = '<span>🔊</span> <span>Listen</span>';
        btnEl.classList.remove('bg-indigo-600', 'text-white');
      };
    }

    window.speechSynthesis.speak(utterance);
  } else {
    showRouteAlert('Web Speech API is not supported in this browser.', 'info');
  }
}

// 13. Fetch Health & Graph Status
async function fetchHealth() {
  try {
    const res = await fetch('/health');
    const data = await res.json();
    const statsEl = document.getElementById('graph-stats');
    statsEl.innerHTML = `
      <span class="w-2 h-2 rounded-full bg-emerald-400"></span>
      <span class="font-tabular">${data.graph.node_count.toLocaleString()} Nodes · ${data.graph.edge_count.toLocaleString()} Edges</span>
    `;
  } catch (err) {
    console.error('Error fetching health status:', err);
  }
}

// 14. Fetch Scenarios & Setup Buttons
async function fetchScenarios() {
  try {
    const res = await fetch('/api/scenarios');
    const scenarios = await res.json();
    const container = document.getElementById('scenario-buttons');
    container.innerHTML = '';

    scenarios.forEach((sc, idx) => {
      const btn = document.createElement('button');
      btn.setAttribute('role', 'tab');
      btn.setAttribute('aria-selected', idx === 0 ? 'true' : 'false');
      btn.className = `px-2.5 py-1 rounded-lg border font-medium transition text-xs whitespace-nowrap flex items-center gap-1.5 cursor-pointer ${
        idx === 0
          ? 'bg-indigo-600 border-indigo-500 text-white shadow-md shadow-indigo-600/30'
          : 'bg-slate-700/70 hover:bg-slate-700 border-slate-600 text-slate-300'
      }`;
      btn.textContent = sc.title.split(':')[1] || sc.title;
      btn.onclick = () => selectScenario(sc, btn);
      container.appendChild(btn);
    });

    if (scenarios.length > 0) {
      selectScenario(scenarios[0], container.firstChild);
    }
  } catch (err) {
    console.error('Error fetching scenarios:', err);
  }
}

// 15. Select Scenario and Auto-populate From/To
async function selectScenario(scenario, buttonEl) {
  const selection = ++scenarioSequence;
  routeSequence += 1;
  selectedBaselineOptions = scenario.baseline_options || null;
  preferElevated = scenario.prefer_elevated ?? true;
  document.querySelectorAll('#scenario-buttons button').forEach(b => {
    b.className = 'px-2.5 py-1 rounded-lg border font-medium transition text-xs whitespace-nowrap flex items-center gap-1.5 cursor-pointer bg-slate-700/70 hover:bg-slate-700 border-slate-600 text-slate-300';
    b.setAttribute('aria-selected', 'false');
  });
  if (buttonEl) {
    buttonEl.className = 'px-2.5 py-1 rounded-lg border font-medium transition text-xs whitespace-nowrap flex items-center gap-1.5 cursor-pointer bg-indigo-600 border-indigo-500 text-white shadow-md shadow-indigo-600/30';
    buttonEl.setAttribute('aria-selected', 'true');
  }

  // Update Scenario Card
  document.getElementById('scenario-title').textContent = scenario.title;
  document.getElementById('scenario-category').textContent = scenario.category;
  document.getElementById('scenario-desc').textContent = scenario.description;
  document.getElementById('diff-text').textContent = scenario.expected_difference;

  // Descriptive landmark names per benchmark scenario
  const scenarioNames = {
    scenario_1_highline_full: {
      from: 'High Line Southern Terminus (Gansevoort St)',
      to: 'High Line Northern Curve (W 30th St)'
    },
    scenario_2_highline_midentry: {
      from: 'Street Level (10th Ave & W 20th St)',
      to: 'High Line Deck (W 26th St)'
    },
    scenario_3_brooklyn_bridge: {
      from: 'Manhattan Approach (City Hall Park)',
      to: 'Brooklyn Terminus (Cadman Plaza / DUMBO)'
    },
    scenario_4_ground_avoidance: {
      from: '10th Ave & W 14th St (Street Level)',
      to: '10th Ave & W 28th St (Street Level)'
    },
    scenario_5_edge_case_accessibility: {
      from: 'Gansevoort St (Street Level)',
      to: 'Chelsea (Step-Free Street Route)'
    }
  };

  const names = scenarioNames[scenario.id] || {
    from: `Origin (${scenario.origin.lat.toFixed(4)}, ${scenario.origin.lon.toFixed(4)})`,
    to: `Destination (${scenario.destination.lat.toFixed(4)}, ${scenario.destination.lon.toFixed(4)})`
  };

  // Auto-configure accessibility mode for accessible scenarios
  const isAccessible = scenario.accessible ?? false;
  const checkAccessible = document.getElementById('check-accessible');
  if (checkAccessible) checkAccessible.checked = isAccessible;
  updateRoutingModeOptions();
  document.getElementById('select-origin-surface').value = '';
  document.getElementById('select-destination-surface').value = '';

  // Populate From and To fields
  const originReady = setOrigin({
    lat: scenario.origin.lat,
    lon: scenario.origin.lon,
    name: names.from
  }, { preserveSurface: true, preserveScenario: true });

  const destinationReady = setDestination({
    lat: scenario.destination.lat,
    lon: scenario.destination.lon,
    name: names.to
  }, { preserveSurface: true, preserveScenario: true });

  await Promise.all([originReady, destinationReady]);
  if (selection !== scenarioSequence) return;
  document.getElementById('select-origin-surface').value = scenario.origin_surface || '';
  document.getElementById('select-destination-surface').value = scenario.destination_surface || '';
  // Execute comparison after both endpoint-specific surface lookups complete.
  await triggerComparison();
}

// 16. Route Layer Toggles
function setupEventListeners() {
  const toggle3d = document.getElementById('toggle-3d');
  const toggle2d = document.getElementById('toggle-2d');

  toggle3d.addEventListener('change', () => {
    if (routeLayers.elevated) {
      if (toggle3d.checked) map.addLayer(routeLayers.elevated);
      else map.removeLayer(routeLayers.elevated);
    }
  });

  toggle2d.addEventListener('change', () => {
    if (routeLayers.standard) {
      if (toggle2d.checked) map.addLayer(routeLayers.standard);
      else map.removeLayer(routeLayers.standard);
    }
  });
}
