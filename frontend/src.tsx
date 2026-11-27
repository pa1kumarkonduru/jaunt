// @ts-nocheck
import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { MapContainer, Polyline, CircleMarker, TileLayer, useMap } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import '@fontsource/ibm-plex-sans/400.css';
import '@fontsource/ibm-plex-sans/500.css';
import '@fontsource/ibm-plex-sans/600.css';
import '@fontsource/ibm-plex-sans/700.css';
import '@fontsource/ibm-plex-mono/400.css';
import '@fontsource/ibm-plex-mono/500.css';
import '@fontsource/ibm-plex-mono/600.css';
import { API_BASE_URL, API_ENDPOINTS } from './config';
import './style.css';

const A = API_BASE_URL;
const TILE_PREFERENCE_KEY = 'jaunt.onlineMapTiles';
const OSM_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

class Boundary extends React.Component {
  state = { error: '' };
  static getDerivedStateFromError(error) {
    return { error: String(error) };
  }
  render() {
    return this.state.error ? (
      <main className="shell">
        <header className="brand-bar">
          <div className="brand-lockup">
            <h1 className="brand">JAUNT</h1>
            <p className="brand-sub">Map matching</p>
          </div>
        </header>
        <p className="error" style={{ margin: 16 }}>
          Dashboard error: {this.state.error}
        </p>
      </main>
    ) : (
      this.props.children
    );
  }
}

function Fit({ networkPoints, observationPoints, region, networkReady }) {
  const map = useMap();
  useEffect(() => {
    if (!networkReady) return;
    // Once a trace is loaded, frame the evidence rather than the whole regional
    // graph.  With no trace, retain the selected region's bundled-network view.
    const points = observationPoints.length ? observationPoints : networkPoints;
    if (points.length) map.fitBounds(points, { padding: [32, 32], maxZoom: 18 });
  }, [region, networkReady, JSON.stringify(networkPoints), JSON.stringify(observationPoints)]);
  return null;
}

function NetworkAttribution() {
  const map = useMap();
  useEffect(() => {
    map.attributionControl.addAttribution(OSM_ATTRIBUTION);
    return () => map.attributionControl.removeAttribution(OSM_ATTRIBUTION);
  }, [map]);
  return null;
}

function uniqueNetworkLines(lines) {
  const seen = new Set();
  return lines.filter((line) => {
    const forward = line.map(([lat, lon]) => `${lat.toFixed(6)},${lon.toFixed(6)}`).join(';');
    const reverse = line
      .slice()
      .reverse()
      .map(([lat, lon]) => `${lat.toFixed(6)},${lon.toFixed(6)}`)
      .join(';');
    const key = forward < reverse ? forward : reverse;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

async function responseJson(response) {
  const body = await response.json();
  if (!response.ok) throw Error(typeof body === 'string' ? body : JSON.stringify(body));
  return body;
}

function parseIntendedRoute(contents) {
  let document;
  try {
    document = JSON.parse(contents);
  } catch {
    throw Error('The intended route file must contain valid GeoJSON.');
  }
  const geometry = document?.type === 'Feature' ? document.geometry : document;
  if (geometry?.type !== 'LineString' || !Array.isArray(geometry.coordinates) || geometry.coordinates.length < 2) {
    throw Error('The intended route must be a GeoJSON LineString with at least two positions.');
  }

  const points = geometry.coordinates.map((position) => {
    if (!Array.isArray(position)) throw Error('Use [longitude, latitude] for each position.');
    const [longitude, latitude] = position;
    if (!Number.isFinite(longitude) || !Number.isFinite(latitude) || Math.abs(longitude) > 180 || Math.abs(latitude) > 90) {
      throw Error('Each route position must contain a valid longitude and latitude.');
    }
    return { longitude, latitude };
  });

  const start = points[0];
  if (!points.some(({ longitude, latitude }) => longitude !== start.longitude || latitude !== start.latitude)) {
    throw Error('The intended route needs at least two distinct positions.');
  }
  return points;
}

function RouteProgress({ report, observations }) {
  if (!report) return null;

  const latest = report.observations?.at(-1);
  const status = latest?.status ?? report.status;
  const backtracks = report.events?.filter((event) => event.type === 'BACKTRACK') ?? [];
  const labels = { AVAILABLE: 'On route', OFF_ROUTE: 'Off route', UNCERTAIN: 'Uncertain', UNAVAILABLE: 'Unavailable' };

  return (
    <section className="panel-section result-block route-progress" aria-label="Route progress" aria-live="polite">
      <div className="progress-heading">
        <p className="section-label">Route progress</p>
        <span className={`progress-status ${status.toLowerCase()}`}>{labels[status] ?? status}</span>
      </div>
      {status === 'AVAILABLE' && latest ? (
        <>
          <progress max={100} value={latest.completion_percent} aria-label="Intended route completed" />
          <div className="metrics">
            <div><small>Along route</small><strong>{latest.progress_m.toFixed(1)} <em>m</em></strong></div>
            <div><small>Remaining</small><strong>{latest.remaining_m.toFixed(1)} <em>m</em></strong></div>
          </div>
          <p className="result-note">{latest.completion_percent.toFixed(1)}% of the intended route.</p>
        </>
      ) : (
        <p className="result-note">
          {status === 'OFF_ROUTE' && latest?.offset_m != null
            ? `The latest matched point is ${latest.offset_m.toFixed(1)} m from the intended route.`
            : status === 'UNCERTAIN'
              ? 'The latest GPS reading was unmatched or followed a signal gap.'
              : report.reason}
        </p>
      )}
      {backtracks.length > 0 && (
        <details className="backtrack-events">
          <summary>{backtracks.length} backtrack {backtracks.length === 1 ? 'event' : 'events'}</summary>
          <ul>
            {backtracks.map((event) => (
              <li key={event.observation_index}>
                Reading {observations?.[event.observation_index]?.id ?? event.observation_index + 1}
                {' · '}{event.metres.toFixed(1)} m backward
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function Select({ label, children, ...props }) {
  return (
    <label className="field">
      <span>{label}</span>
      <div className="select">
        <select {...props}>{children}</select>
      </div>
    </label>
  );
}

function App() {
  const [scenarios, setScenarios] = useState([]);
  const [regions, setRegions] = useState([]);
  const [scenarioId, setScenarioId] = useState('noisy-walk');
  const [region, setRegion] = useState('singapore-cbd');
  const [algorithm, setAlgorithm] = useState('nearest');
  const [data, setData] = useState();
  const [result, setResult] = useState();
  const [evaluation, setEvaluation] = useState();
  const [error, setError] = useState('');
  const [tiles, setTiles] = useState(() => {
    try {
      const preference = window.localStorage.getItem(TILE_PREFERENCE_KEY);
      return preference === null ? true : preference === 'true';
    } catch {
      return true;
    }
  });
  const [tilesUnavailable, setTilesUnavailable] = useState(false);
  const [busy, setBusy] = useState(false);
  const [network, setNetwork] = useState({ region: '', lines: [] });
  const [networkLoading, setNetworkLoading] = useState(true);
  const [networkCoverage, setNetworkCoverage] = useState();
  const realObservations = data?.synthetic === false ? data.observations : undefined;

  useEffect(() => {
    fetch(A + API_ENDPOINTS.scenarios)
      .then(responseJson)
      .then(setScenarios)
      .catch((x) => setError(String(x)));
    fetch(A + API_ENDPOINTS.regions)
      .then(responseJson)
      .then(setRegions)
      .catch((x) => setError(String(x)));
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem(TILE_PREFERENCE_KEY, String(tiles));
    } catch {
      // A private browser session may deny storage; the default still keeps the map usable.
    }
    if (tiles) setTilesUnavailable(false);
  }, [tiles]);

  useEffect(() => {
    let active = true;
    setNetwork({ region: '', lines: [] });
    setNetworkLoading(true);
    fetch(A + API_ENDPOINTS.regionGeometry(region))
      .then(responseJson)
      .then((geo) => {
        if (!active) return;
        setNetwork({
          region,
          lines:
          geo.features.map((f) =>
            f.geometry.coordinates.map(([longitude, latitude]) => [latitude, longitude]),
          ),
        });
      })
      .catch(() => active && setNetwork({ region, lines: [] }))
      .finally(() => active && setNetworkLoading(false));
    return () => {
      active = false;
    };
  }, [region]);

  useEffect(() => {
    if (!realObservations) {
      setNetworkCoverage(undefined);
      return;
    }
    let active = true;
      fetch(A + API_ENDPOINTS.coverage, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ region, observations: realObservations }),
    })
      .then(responseJson)
      .then((report) => active && setNetworkCoverage(report))
      .catch((x) => active && setError(String(x)));
    return () => {
      active = false;
    };
  }, [region, realObservations]);

  const clearResults = () => {
    setResult(null);
    setEvaluation(null);
  };

  const loadScenario = async () => {
    try {
      setError('');
      const next = await responseJson(await fetch(A + API_ENDPOINTS.scenario(scenarioId)));
      setData(next);
      setRegion(next.region);
      clearResults();
    } catch (x) {
      setError(String(x));
    }
  };

  const upload = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      setBusy(true);
      setError('');
      const extension = file.name.toLowerCase().endsWith('.gpx')
        ? 'gpx'
        : file.name.toLowerCase().endsWith('.csv')
          ? 'csv'
          : null;
      if (!extension) throw Error('Choose a GPX or CSV file.');
      const form = new FormData();
      form.append('file', file);
      const imported = await responseJson(
        await fetch(A + API_ENDPOINTS.import(extension), { method: 'POST', body: form }),
      );
      const availableRegions = regions.length
        ? regions
        : await responseJson(await fetch(A + API_ENDPOINTS.regions));
      const coverageReports = await Promise.all(
        availableRegions.map(async ({ id }) => {
          try {
            return {
              id,
              report: await responseJson(
                await fetch(A + API_ENDPOINTS.coverage, {
                  method: 'POST',
                  headers: { 'content-type': 'application/json' },
                  body: JSON.stringify({ region: id, observations: imported.observations }),
                }),
              ),
            };
          } catch {
            return null;
          }
        }),
      );
      const bestCoverage = coverageReports
        .filter(Boolean)
        .reduce(
          (best, candidate) =>
            !best || candidate.report.within_network_count > best.report.within_network_count
              ? candidate
              : best,
          null,
        );
      const detectedRegion = bestCoverage?.report.within_network_count ? bestCoverage.id : region;
      setRegion(detectedRegion);
      setData({
        region: detectedRegion,
        observations: imported.observations,
        source_filename: imported.source_filename,
        synthetic: false,
        region_selection: bestCoverage?.report.within_network_count ? 'automatic' : 'manual',
      });
      setNetworkCoverage(bestCoverage?.id === detectedRegion ? bestCoverage.report : undefined);
      clearResults();
    } catch (x) {
      setError(String(x));
    } finally {
      setBusy(false);
      event.target.value = '';
    }
  };

  const attachIntendedRoute = async (event) => {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file || data?.synthetic !== false) return;

    try {
      setBusy(true);
      setError('');
      const intendedRoute = parseIntendedRoute(await file.text());
      setData((current) => current === data ? {
        ...current,
        intended_route: intendedRoute,
        intended_route_filename: file.name,
      } : current);
      clearResults();
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
      input.value = '';
    }
  };

  const removeIntendedRoute = () => {
    setData(({ intended_route, intended_route_filename, ...recording }) => recording);
    setError('');
    clearResults();
  };

  const run = async (requestedAlgorithm = algorithm) => {
    if (!data) return;
    try {
      setBusy(true);
      setError('');
      clearResults();
      const request = {
        region,
        observations: data.observations,
        intended_route: data.intended_route,
        algorithm: requestedAlgorithm,
      };
      const match = await responseJson(
        await fetch(A + API_ENDPOINTS.match, {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify(request),
        }),
      );
      setResult(match);
      if (data.reference_points) {
        const evaluated = await responseJson(
          await fetch(A + API_ENDPOINTS.evaluate, {
            method: 'POST',
            headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ ...request, reference_points: data.reference_points }),
          }),
        );
        setEvaluation(evaluated);
      }
    } catch (x) {
      setError(String(x));
    } finally {
      setBusy(false);
    }
  };

  const raw = data?.observations.map((x) => [x.latitude, x.longitude]) || [];
  const intendedRoute = data?.intended_route?.map(({ latitude, longitude }) => [latitude, longitude]) ?? [];
  const networkLines = network.region === region ? network.lines : [];
  const visualNetworkLines = uniqueNetworkLines(networkLines);
  const networkPoints = networkLines.flat();
  const syntheticRegionMismatch = data?.synthetic && data.region !== region;
  const matchedLines =
    result?.matched_geojson.geometry.coordinates.map((line) =>
      line.map(([longitude, latitude]) => [latitude, longitude]),
    ) || [];
  const metrics = evaluation?.algorithms?.[algorithm];
  const matched = result?.matches.filter((x) => x.status === 'MATCHED').length ?? 0;
  const unmatched = result?.matches.filter((x) => x.status === 'UNMATCHED').length ?? 0;
  const unmatchedMarkers = result?.matches
    .map((match, index) => ({ match, index }))
    .filter(({ match }) => match.status === 'UNMATCHED') ?? [];
  const matchedMarkers = result?.matches.filter((match) => match.status === 'MATCHED') ?? [];
  const waypointInterval = Math.max(1, Math.floor(matchedMarkers.length / 4));
  const routeWaypoints = matchedMarkers.filter(
    (_, index) => index === 0 || index === matchedMarkers.length - 1 || index % waypointInterval === 0,
  );
  const coverage = result ? Math.round((matched / (matched + unmatched || 1)) * 100) : 0;
  const fmt = (x) => (x == null ? '—' : typeof x === 'number' ? x.toFixed(2) : x);
  const sourceLabel =
    data?.synthetic === false
      ? 'Real-world upload'
      : data
        ? 'Synthetic OSM scenario'
        : 'No dataset loaded';
  const algoLabel =
    algorithm === 'nearest'
      ? 'nearest'
      : algorithm === 'hmm_uncertain'
        ? 'hmm_uncertain'
        : 'hmm';
  const isLowConfidence = result?.overall_classification === 'LOW';
  const selectRegion = (nextRegion) => {
    setRegion(nextRegion);
    clearResults();
    setNetworkCoverage(undefined);
    if (data?.synthetic && data.region !== nextRegion) {
      setData(null);
      setError(
        `The loaded synthetic scenario belongs to ${data.region}. It was cleared so the ${nextRegion} map is not mistaken for its location.`,
      );
    }
  };

  return (
    <main className="shell">
      <header className="brand-bar">
        <div className="brand-lockup">
          <h1 className="brand">JAUNT</h1>
          <p className="brand-sub">Pedestrian map matching</p>
        </div>
        <div className="brand-meta">
          <span className="meta-chip">{region}</span>
          <span className="meta-chip">{algoLabel}</span>
          <span className="meta-chip">
            <i className={`dot ${busy ? 'busy' : data ? 'ok' : ''}`}></i>
            {busy ? 'matching' : data ? 'ready' : 'idle'}
          </span>
        </div>
      </header>

      <div className="workspace">
        <aside className="panel" aria-label="Analysis controls">
          <div className="panel-scroll">
            <section className="panel-section">
              <p className="section-label">Synthetic</p>
              <Select
                label="Scenario"
                value={scenarioId}
                onChange={(e) => setScenarioId(e.target.value)}
              >
                {scenarios.map((x) => (
                  <option value={x.id} key={x.id}>
                    {x.label}
                  </option>
                ))}
              </Select>
              <div className="btn-row">
                <button className="secondary" onClick={loadScenario} disabled={busy}>
                  Load scenario
                </button>
              </div>
            </section>

            <section className="panel-section">
              <p className="section-label">Recording</p>
              <p className="hint">Import GPX or CSV up to 5 MiB.</p>
              <label className={`upload ${busy ? 'disabled' : ''}`}>
                Upload GPX / CSV
                <input
                  type="file"
                  accept=".gpx,.csv,application/gpx+xml,text/csv"
                  onChange={upload}
                  disabled={busy}
                />
              </label>
              {realObservations && (
                <div className="route-upload">
                  <label className={`upload ${busy ? 'disabled' : ''}`}>
                    {data.intended_route_filename ? 'Replace intended route' : 'Attach intended route'}
                    <input
                      type="file"
                      accept=".geojson,.json,application/geo+json,application/json"
                      aria-describedby="route-format"
                      onChange={attachIntendedRoute}
                      disabled={busy}
                    />
                  </label>
                  <p className="hint" id="route-format">Optional GeoJSON LineString in walking order.</p>
                  {data.intended_route_filename && (
                    <div className="route-file">
                      <span>{data.intended_route_filename}</span>
                      <button className="quiet" onClick={removeIntendedRoute} disabled={busy}>Remove route</button>
                    </div>
                  )}
                </div>
              )}
            </section>

            <section className="panel-section">
              <p className="section-label">Matcher</p>
              <Select label="OSM region" value={region} onChange={(e) => selectRegion(e.target.value)}>
                {regions.map((x) => (
                  <option value={x.id} key={x.id}>
                    {x.id}
                  </option>
                ))}
              </Select>
              <Select
                label="Algorithm"
                value={algorithm}
                onChange={(e) => setAlgorithm(e.target.value)}
              >
                <option value="nearest">nearest — default (honest baseline)</option>
                <option value="hmm_uncertain">hmm_uncertain — research mode (may abstain)</option>
                <option value="hmm">hmm — forced-match Viterbi (not default)</option>
              </Select>
              <label className="tiles">
                <input
                  type="checkbox"
                  checked={tiles}
                  onChange={(e) => setTiles(e.target.checked)}
                />
                <span>Online map tiles</span>
              </label>
              <button
                className={`primary ${busy ? 'busy' : ''}`}
                onClick={() => run()}
                disabled={!data || busy}
              >
                {busy ? 'Matching…' : 'Run matching'}
              </button>
            </section>

            <div className="source-status">
              <span className={data ? 'dot loaded' : 'dot'}></span>
              <div>
                <strong>{sourceLabel}</strong>
                <small>
                  {data?.synthetic === false && data.region_selection === 'automatic'
                    ? `${data.source_filename} · ${region} selected from GPS coverage.`
                    : data?.source_filename ??
                    (data
                      ? 'Reference route defined before GPS perturbation.'
                      : 'Load a scenario or import a recording to begin.')}
                </small>
              </div>
            </div>

            {error && <p className="error" role="alert">{error}</p>}
            {!result && data?.synthetic !== false && data && (
              <p className="notice synthetic">
                SYNTHETIC OSM · Reference route defined before GPS perturbation.
              </p>
            )}
            {!result && data?.synthetic === false && (
              <p className="notice">
                REAL UPLOAD · {data.source_filename} · Region: {region}. Dashboard accuracy metrics
                require a paired independent reference; use the annotated AMK evaluation package
                under data/real/ for route-distance and path-proxy edge metrics.
              </p>
            )}
            {syntheticRegionMismatch && (
              <p className="notice">
                The loaded synthetic scenario belongs to {data.region}; select its region or load a different dataset.
              </p>
            )}
            {networkCoverage?.outside_network_count > 0 && (
              <p className="coverage-warning" role="status">
                <strong>Coverage warning</strong>
                {` ${networkCoverage.outside_network_count} of ${networkCoverage.total_observations} observations have no nearby pedestrian candidate in ${region}. Select another OSM region or expect unmatched results.`}
              </p>
            )}

            <RouteProgress report={result?.route_progress} observations={result?.observations} />
            {result && (
              <section className="panel-section result-block" aria-label="Match result">
                <p className="section-label">Match result</p>
                <span className={'confidence ' + result.overall_classification.toLowerCase()}>
                  {result.overall_classification} confidence
                </span>
                <div className="metrics">
                  <div>
                    <small>Coverage</small>
                    <strong>{coverage}%</strong>
                  </div>
                  <div>
                    <small>Matched</small>
                    <strong>{matched}</strong>
                  </div>
                  <div>
                    <small>Unmatched</small>
                    <strong>{unmatched}</strong>
                  </div>
                  <div>
                    <small>Processing</small>
                    <strong>
                      {result.processing_ms} <em>ms</em>
                    </strong>
                  </div>
                  {metrics && (
                    <>
                      <div>
                        <small>Mean deviation</small>
                        <strong>
                          {fmt(metrics.mean_m)} <em>m</em>
                        </strong>
                      </div>
                      <div>
                        <small>P95 deviation</small>
                        <strong>
                          {fmt(metrics.p95_m)} <em>m</em>
                        </strong>
                      </div>
                    </>
                  )}
                </div>
                <p className="result-note">
                  {metrics
                    ? 'Reference-defined evaluation metrics shown.'
                    : 'Accuracy metrics require an independently defined reference route; they are not inferred from matcher output.'}
                </p>
                {data?.synthetic === false && algorithm === 'hmm' && (
                  <div className="comparison-prompt" role="status">
                    <p>
                      Baseline HMM forces a match on every observation with candidates. Prefer the
                      default nearest-edge baseline, or hmm_uncertain when abstention is useful.
                    </p>
                    <button
                      className="secondary"
                      onClick={() => {
                        setAlgorithm('nearest');
                        run('nearest');
                      }}
                      disabled={busy}
                    >
                      View nearest-edge (default)
                    </button>
                  </div>
                )}
              </section>
            )}
          </div>

          <div className="panel-foot">
            <button
              className="quiet"
              onClick={() => {
                setData(null);
                clearResults();
                setError('');
              }}
              disabled={busy}
            >
              Reset workspace
            </button>
            <div className="legend-mini" aria-hidden="true">
              <span>raw · ref · match</span>
            </div>
          </div>
        </aside>

        <section className={`map-stage ${busy ? 'matching' : ''}`} aria-label="Map view">
          <div className="map-overlay">
            <div className="map-caption">
              Observed · {isLowConfidence ? 'candidate path' : 'matched path'}
            </div>
            {networkLoading && <div className="network-loading">Loading {region} pedestrian network…</div>}
            {isLowConfidence && (
              <div className="candidate-warning" role="status">
                <strong>Low-confidence candidate</strong>
                <span>Not reliable for navigation</span>
              </div>
            )}
            {(!tiles || tilesUnavailable) && (
              <div className="offline-indicator" role="status">
                {tilesUnavailable ? 'Offline map · external tiles unavailable' : 'Offline map · bundled OSM network'}
              </div>
            )}
            <div className="legend">
              <span>
                <b className="net"></b>OSM network
              </span>
              <span>
                <b className="raw"></b>Raw GPS
              </span>
              <span>
                <b className="reference"></b>{realObservations && intendedRoute.length ? 'Intended route' : 'Reference'}
              </span>
              <span>
                <b className="matched"></b>{isLowConfidence ? 'Candidate' : 'Matched'}
              </span>
            </div>
          </div>
          <MapContainer
            center={raw[0] || [1.284, 103.852]}
            zoom={17}
            className="map"
          >
            <Fit
              networkPoints={networkPoints}
              observationPoints={realObservations && intendedRoute.length ? [...raw, ...intendedRoute] : raw}
              region={region}
              networkReady={!networkLoading}
            />
            <NetworkAttribution />
            {tiles && (
              <TileLayer
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                attribution={OSM_ATTRIBUTION}
                eventHandlers={{
                  tileerror: () => setTilesUnavailable(true),
                  tileload: () => setTilesUnavailable(false),
                }}
              />
            )}
            {visualNetworkLines.map((line, i) => (
              <Polyline
                positions={line}
                color="#64748b"
                weight={tiles ? 1 : 1.5}
                opacity={tiles ? 0.28 : 0.68}
                key={'network-' + i}
              />
            ))}
            <Polyline positions={raw} color="#e5484d" weight={3} opacity={0.88} />
            <Polyline
              positions={intendedRoute}
              color="#2f80ed"
              dashArray="2 10"
              weight={4}
              pathOptions={{ lineCap: 'round' }}
            />
            {matchedLines.map((line, i) => (
              <React.Fragment key={i}>
                <Polyline
                  positions={line}
                  color="#f4f6f8"
                  weight={isLowConfidence ? 9 : 10}
                  opacity={0.96}
                />
                <Polyline
                  positions={line}
                  color="#0f6b4f"
                  weight={isLowConfidence ? 3.5 : 4.5}
                  opacity={isLowConfidence ? 0.7 : 0.96}
                  dashArray={isLowConfidence ? '10 7' : undefined}
                />
              </React.Fragment>
            ))}
            {routeWaypoints.map((match, index) => (
              <CircleMarker
                key={`route-waypoint-${match.id}`}
                center={[match.latitude, match.longitude]}
                radius={index === 0 || index === routeWaypoints.length - 1 ? 8 : 7}
                pathOptions={{
                  color: '#f4f6f8',
                  weight: 3,
                  fillColor: '#94b66b',
                  fillOpacity: isLowConfidence ? 0.72 : 0.98,
                }}
              />
            ))}
            {unmatchedMarkers.map(({ match, index }) => (
              <CircleMarker
                key={match.id}
                center={raw[index]}
                radius={4}
                pathOptions={{
                  color: '#d4a017',
                  fillOpacity: 0.8,
                }}
              />
            ))}
          </MapContainer>
        </section>
      </div>
    </main>
  );
}

createRoot(document.getElementById('root')!).render(
  <Boundary>
    <App />
  </Boundary>,
);
