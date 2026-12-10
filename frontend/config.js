/**
 * EquityLens AI V2 — Frontend API Configuration
 * - Localhost: points to http://127.0.0.1:8000
 * - Direct container host (*.hf.space / *.onrender.com): uses same-origin ("")
 * - Vercel / Cloudflare Pages CDN: points to live Render Python backend
 */
window.EQUITYLENS_BACKEND_URL = window.EQUITYLENS_BACKEND_URL || "https://equitylens-ai.onrender.com";

window.EQUITYLENS_CONFIG = {
  API_BASE_URL:
    window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost"
      ? "http://127.0.0.1:8000"
      : window.location.hostname.endsWith(".hf.space") || window.location.hostname.endsWith(".onrender.com")
      ? ""
      : window.EQUITYLENS_BACKEND_URL,
};
