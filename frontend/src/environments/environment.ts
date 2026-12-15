// API base URL for the BOATCO2 backend.
//
// Deployed (Vercel): the frontend and backend share one origin and the
// backend is routed under /api (see vercel.json at the repository root),
// so no CORS configuration is needed in production.
// Local development: `ng serve` runs on localhost:4200 and the FastAPI
// backend on localhost:8000, so point there instead.
const isLocalDev =
  typeof window !== 'undefined' &&
  (window.location.hostname === 'localhost' ||
    window.location.hostname === '127.0.0.1') &&
  window.location.port === '4200';

export const environment = {
  apiBaseUrl: isLocalDev ? 'http://localhost:8000' : '/api',
};
