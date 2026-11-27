/** Client runtime configuration. Vite exposes VITE_* values at build time. */
const apiOrigin = import.meta.env.VITE_API_ORIGIN ?? 'http://localhost:8000';
const apiPrefix = import.meta.env.VITE_API_PREFIX ?? '/api';

export const API_BASE_URL = `${apiOrigin}${apiPrefix}`;

export const API_ENDPOINTS = {
  coverage: '/coverage',
  evaluate: '/evaluate',
  import: (format: 'csv' | 'gpx') => `/import/${format}`,
  match: '/match',
  regionGeometry: (region: string) => `/regions/${region}/geometry`,
  regions: '/regions',
  scenario: (scenarioId: string) => `/scenarios/${scenarioId}`,
  scenarios: '/scenarios',
} as const;
